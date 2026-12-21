"""Server-side workflow session.

One session = one engineer working through the five tabs. The server is the single source of
truth for what has been completed; the GUI locks tabs from ``state.capabilities`` and the routes
refuse requests whose prerequisites are missing, so a page refresh can never unlock a tab early.

Workflow and gates
  1 Data Standardization  factory upload+clean (mandatory) -> optional literature upload+clean
                          -> merge/impute -> >= 1 target property selected            => data_done
  2 AI Inverse Design     needs data_done; one successful design run                    => reverse_done
  3 Validation Protocol   needs reverse_done; protocol (3.1+3.2) generated and >= 1
                          feedback record (3.3) saved for it                           => protocol_done
  4 Autonomous Experiment needs protocol_done; results reviewed (Next pressed)          => autonomous_done
  5 Dashboard             needs autonomous_done
Changing an upstream input clears everything downstream of it.
"""
from __future__ import annotations

import shutil
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

_STORAGE_ROOT: Path = Path(__file__).resolve().parents[2] / "storage"
_STORAGE_ROOT.mkdir(parents=True, exist_ok=True)

# Order of downstream artefacts, used for invalidation
STAGES = ["factory_raw", "factory_clean", "literature_raw", "literature_clean", "merged",
          "targets", "design", "protocol", "autonomous"]


@dataclass
class Session:
    id: str
    workdir: Path
    a: Dict[str, Any] = field(default_factory=dict)     # artefacts
    log: List[str] = field(default_factory=list)
    job: Optional[Dict[str, Any]] = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def note(self, text: str) -> None:
        self.log.append(f"{datetime.now().strftime('%H:%M:%S')}  {text}")
        self.log = self.log[-300:]

    def clear(self, *keys: str) -> None:
        for k in keys:
            self.a.pop(k, None)

    def invalidate_after(self, stage: str) -> None:
        """Remove every artefact that depends on ``stage``."""
        deps = {
            "factory_raw": ["factory_clean", "literature_clean", "merged", "targets", "design", "protocol", "autonomous"],
            "factory_clean": ["literature_clean", "merged", "targets", "design", "protocol", "autonomous"],
            "literature_raw": ["literature_clean", "merged", "targets", "design", "protocol", "autonomous"],
            "literature_clean": ["merged", "targets", "design", "protocol", "autonomous"],
            "merged": ["design", "protocol", "autonomous"],
            "targets": ["design", "protocol", "autonomous"],
            "design": ["protocol", "autonomous"],
            "protocol": ["autonomous"],
        }[stage]
        self.clear(*deps)


_LOCK = threading.Lock()
_SESSIONS: Dict[str, Session] = {}


def create_session() -> Session:
    sid = uuid.uuid4().hex[:12]
    workdir = _STORAGE_ROOT / sid
    workdir.mkdir(parents=True, exist_ok=True)
    s = Session(id=sid, workdir=workdir)
    with _LOCK:
        _SESSIONS[sid] = s
    s.note("Session started")
    return s


def get_session(sid: str) -> Session:
    s = _SESSIONS.get(sid)
    if s is None:
        raise KeyError(sid)
    return s


def drop_session(sid: str) -> None:
    with _LOCK:
        s = _SESSIONS.pop(sid, None)
    if s:
        shutil.rmtree(s.workdir, ignore_errors=True)


def _file_info(info: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not info:
        return None
    return {k: v for k, v in info.items() if k in ("name", "rows", "cols", "uploaded_at")}


def summary(s: Session) -> Dict[str, Any]:
    a = s.a
    fac_raw, fac_clean = a.get("factory_raw"), a.get("factory_clean")
    lit_raw, lit_clean = a.get("literature_raw"), a.get("literature_clean")
    merged = a.get("merged")
    targets = a.get("targets") or []
    design = a.get("design")
    protocol = a.get("protocol")
    lit_ok = (lit_raw is None) or (lit_clean is not None)
    merged_ok = merged is not None and merged.get("literature_included") == (lit_raw is not None) and lit_ok
    data_done = bool(fac_clean and merged_ok and len(targets) >= 1)
    reverse_done = bool(data_done and design and design.get("n_returned", 0) > 0)
    fb = (protocol or {}).get("feedback", [])
    protocol_done = bool(reverse_done and protocol and len(fb) >= 1)
    autonomous_done = bool(protocol_done and a.get("autonomous", {}).get("reviewed"))
    caps = {
        "data_done": data_done, "reverse_done": reverse_done, "protocol_done": protocol_done,
        "autonomous_done": autonomous_done,
    }
    return {
        "id": s.id,
        "data": {
            "factory": {"uploaded": fac_raw is not None, "file": _file_info(fac_raw),
                        "valid": bool(fac_raw and fac_raw.get("validation", {}).get("ok")),
                        "cleaned": fac_clean is not None,
                        "clean_rows": fac_clean.get("rows") if fac_clean else None},
            "literature": {"uploaded": lit_raw is not None, "file": _file_info(lit_raw),
                           "valid": bool(lit_raw and lit_raw.get("validation", {}).get("ok")),
                           "quality_file": _file_info(a.get("literature_quality")),
                           "cleaned": lit_clean is not None,
                           "clean_rows": lit_clean.get("rows") if lit_clean else None},
            "merged": merged_ok, "merge_stale": bool(merged) and not merged_ok,
            "merged_rows": merged.get("summary", {}).get("formulations_final") if merged else None,
            "targets": targets,
        },
        "reverse": {"runs": a.get("design_runs", 0),
                    "n_recipes": design.get("n_returned") if design else 0,
                    "variant": design.get("variant") if design else None,
                    "pareto_best": design.get("pareto_best") if design else None},
        "protocol": {"generated": protocol is not None,
                     "recipe_id": (protocol or {}).get("recipe_id"),
                     "protocol_id": (protocol or {}).get("p31", {}).get("protocol_id"),
                     "feedback": len(fb)},
        "autonomous": {"reviewed": bool(a.get("autonomous", {}).get("reviewed"))},
        "capabilities": caps,
        "job": ({k: v for k, v in s.job.items() if k not in ("result",)} if s.job else None),
        "log_tail": s.log[-60:],
    }
