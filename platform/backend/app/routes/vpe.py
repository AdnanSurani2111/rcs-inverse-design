"""Tab 3 - Validation Protocol Engine (3.1 protocol, 3.2 standards, 3.3 feedback)."""
from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from ..core.session import summary
from ..pipeline import module3 as m3
from ..pipeline import m3batch
from ..pipeline import vpe
from .common import require, sess

router = APIRouter(prefix="/api/v1/vpe", tags=["validation protocol"])


def _design(s):
    st = summary(s)
    require(st["capabilities"]["reverse_done"], "Run AI Inverse Design first.")
    return s.a["design"]


@router.get("/{sid}/candidates")
def candidates(sid: str):
    s = sess(sid)
    d = _design(s)
    out = [{"recipe_id": r["recipe_id"], "pareto_best": r["pareto_best"], "pareto_optimal": r["pareto_optimal"],
            "family": r["family"], "predicted": r["predicted"], "error": r["error"],
            "all_within": r["all_within"], "novelty": r["novelty"], "source_profile": r.get("source_profile"),
            "pareto_rank": r.get("pareto_rank"), "pareto_selected": r.get("pareto_selected"),
            "resin_family": r.get("resin_family"), "sand": r.get("sand"), "features": r.get("features"),
            "forward_recheck": r.get("forward_recheck"), "rank": r.get("rank"),
            "validation": _with_reviews(d, r.get("validation") or {}),
            "reviews": (d.get("reviews") or {}).get(r["recipe_id"], [])} for r in d["recipes"]]
    passing = [c["recipe_id"] for c in out if (c.get("validation") or {}).get("pass")]
    default = d["pareto_best"] if d["pareto_best"] in passing else (passing[0] if passing else d["pareto_best"])
    return {"candidates": out, "default": default, "targets": d["targets"], "variant": d["variant"],
            "model_name": d.get("model_name"), "protocol": s.a.get("protocol"),
            "review_checks": REVIEW_CHECKS, "decisions": DECISIONS}


class GenerateReq(BaseModel):
    recipe_id: str
    sand_batch_mass_g: float = 1000
    replicate_count: int = 3
    mix_minutes: float = 5
    conditioning_C: float = 25
    conditioning_hours: float = 24


@router.post("/{sid}/generate")
def generate(sid: str, body: GenerateReq):
    s = sess(sid)
    d = _design(s)
    rec = next((r for r in d["recipes"] if r["recipe_id"] == body.recipe_id), None)
    require(rec is not None, "Select a Candidate Recipe ID from the recommended candidate recipes.", 422)
    cand = {**rec, "targets": d["targets"], "variant": d["variant"]}
    try:
        p31 = vpe.generate_31(cand, body.model_dump())
    except vpe.VPEError as e:
        raise HTTPException(status_code=422, detail=str(e))
    p32 = vpe.generate_32(p31)
    old = s.a.get("protocol")
    keep_fb = old["feedback"] if old and old.get("p31", {}).get("protocol_id") == p31["protocol_id"] else []
    s.a["protocol"] = {"recipe_id": rec["recipe_id"], "p31": p31, "p32": p32, "settings": body.model_dump(),
                       "feedback": keep_fb}
    s.invalidate_after("protocol")
    s.note(f"Protocol {p31['protocol_id']} generated (3.1 + 3.2)")
    return {"protocol": s.a["protocol"], "txt31": vpe.render_31_txt(p31), "txt32": vpe.render_32_txt(p32),
            "mapping_rows": vpe.mapping_rows(p32), "state": summary(s)}


DECISIONS = {"REVISION_REQUIRED": "Request changes", "REJECTED": "Reject this revision",
             "APPROVED": "Approve for laboratory"}
REVIEW_CHECKS = {"safe": "Local safety requirements and operator readiness verified",
                 "equip": "Material specifications and equipment readiness verified",
                 "methods": "Test methods comparable with historical target definitions",
                 "upstream": "I have independently reviewed Module 2 pending physical/material and process-dependency approvals"}


def _with_reviews(d: dict, v: dict) -> dict:
    """Apply the latest expert decision of a candidate recipe to its Module 3 overview row."""
    reviews = (d.get("reviews") or {}).get(v["id"]) or []
    if not reviews:
        return v
    last = reviews[-1]
    row = dict(v["row"])
    row["Expert review"] = DECISIONS[last["decision"]].replace("Approve for laboratory", "Approved")
    row["Lab release"] = "Released" if last["decision"] == "APPROVED" and v["pass"] else "Not released"
    return {**v, "row": row}


class ReviewReq(BaseModel):
    recipe_id: str
    reviewer: str
    decision: str
    reason: str = ""
    safe: bool = False
    equip: bool = False
    methods: bool = False
    upstream: bool = False


@router.post("/{sid}/review")
def review(sid: str, body: ReviewReq):
    """Expert Review Form (3.3): record one expert decision for a candidate recipe."""
    s = sess(sid)
    d = _design(s)
    rec = next((r for r in d["recipes"] if r["recipe_id"] == body.recipe_id), None)
    require(rec is not None, "Select a Candidate Recipe ID from the recommended candidate recipes.", 422)
    require(body.decision in DECISIONS, "Choose a decision.", 422)
    require(body.reviewer.strip() != "", "Reviewer name is required.", 422)
    if body.decision != "APPROVED":
        require(body.reason.strip() != "", "Reason / recommendations are mandatory for rejection or revision.", 422)
    if body.decision == "APPROVED":
        blockers = []
        if not rec["validation"]["pass"]:
            blockers.append("The automatic check (3.1 Protocol + 3.2 Standard mapping) has not passed for this candidate recipe.")
        blockers += [f"Not confirmed: {t}" for k, t in REVIEW_CHECKS.items() if not getattr(body, k)]
        require(not blockers, "Approval is not possible yet: " + " | ".join(blockers), 422)
    entry = {**body.model_dump(), "decision_label": DECISIONS[body.decision],
             "timestamp": datetime.now().isoformat(timespec="seconds")}
    d.setdefault("reviews", {}).setdefault(body.recipe_id, []).append(entry)
    s.note(f"Expert review for {body.recipe_id}: {DECISIONS[body.decision]} by {body.reviewer}")
    return {"reviews": d["reviews"][body.recipe_id], "validation": _with_reviews(d, rec["validation"])}


@router.get("/{sid}/m3detail")
def m3detail(sid: str, recipe_id: str):
    """Module 3 protocol (3.1) and standard mapping (3.2) for one candidate recipe."""
    s = sess(sid)
    d = _design(s)
    rec = next((r for r in d["recipes"] if r["recipe_id"] == recipe_id), None)
    require(rec is not None, "Select a Candidate Recipe ID from the recommended candidate recipes.", 422)
    row = m3batch.module3_row(rec["recipe_id"], rec["features"], rec["predicted"], d["targets"])
    return m3batch.detail(row)


@router.get("/{sid}/validation.csv")
def validation_csv(sid: str):
    s = sess(sid)
    d = _design(s)
    df = m3batch.table([_with_reviews(d, r["validation"]) for r in d["recipes"]])
    return Response(df.to_csv(index=False).encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="Candidate_Recipe_Validation_Passed_Failed.csv"'})


@router.get("/{sid}/protocol")
def protocol(sid: str):
    s = sess(sid)
    p = s.a.get("protocol")
    require(p is not None, "No protocol generated yet.", 404)
    return {"protocol": p, "txt31": vpe.render_31_txt(p["p31"]), "txt32": vpe.render_32_txt(p["p32"]),
            "mapping_rows": vpe.mapping_rows(p["p32"])}


class FeedbackReq(BaseModel):
    protocol_id: str
    sample_id: str = ""
    operator: str = ""
    test_date: str = ""
    replicate_no: Optional[Any] = None
    equipment_id: Optional[str] = None
    mode: str = "DEMO_ASSUMED"
    measurements: Dict[str, Any] = {}
    method_notes: Optional[str] = ""
    comments: Optional[str] = ""


@router.post("/{sid}/feedback")
def feedback(sid: str, body: FeedbackReq):
    s = sess(sid)
    p = s.a.get("protocol")
    require(p is not None, "Generate the protocol (3.1 Protocol) first.")
    try:
        rec = vpe.submit_33(p["p31"], body.model_dump())
    except vpe.VPEFieldError as e:
        raise HTTPException(status_code=422, detail={"message": str(e), "fields": e.fields})
    except vpe.VPEError as e:
        raise HTTPException(status_code=422, detail=str(e))
    p["feedback"].append(rec)
    s.invalidate_after("protocol")
    s.note(f"Feedback {rec['feedback_id']} saved for sample {rec['sample_id']} (MAPE {rec['mean_absolute_percentage_error_pct']} %)")
    return {"record": rec, "feedback": p["feedback"], "state": summary(s)}


@router.delete("/{sid}/feedback/{fid}")
def delete_feedback(sid: str, fid: str):
    s = sess(sid)
    p = s.a.get("protocol")
    require(p is not None, "No protocol.", 404)
    n = len(p["feedback"])
    p["feedback"] = [r for r in p["feedback"] if r["feedback_id"] != fid]
    require(len(p["feedback"]) < n, "Record not found.", 404)
    s.invalidate_after("protocol")
    s.note(f"Feedback {fid} deleted")
    return {"feedback": p["feedback"], "state": summary(s)}


def _files(p) -> Dict[str, bytes]:
    p31, p32 = p["p31"], p["p32"]
    cid = p31["candidate_id"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["property", "mapped_property", "standard_body", "designation", "role",
                                        "status", "source", "approval_status"])
    w.writeheader()
    for r in vpe.mapping_rows(p32):
        w.writerow(r)
    files = {
        f"3_1/VPE-3.1-{cid}.json": json.dumps(p31, indent=2, ensure_ascii=False).encode(),
        f"3_1/VPE-3.1-{cid}.txt": vpe.render_31_txt(p31).encode(),
        f"3_1/VPE-3.1-{cid}_weighing.csv": vpe.weighing_csv(p31).encode("utf-8"),
        f"3_2/VPE-3.2-{cid}_standards_mapping.json": json.dumps(p32, indent=2, ensure_ascii=False).encode(),
        f"3_2/VPE-3.2-{cid}_standards_mapping.csv": ("﻿" + buf.getvalue()).encode("utf-8"),
        f"3_2/VPE-3.2-{cid}_standards_mapping.txt": vpe.render_32_txt(p32).encode(),
        f"3_2/VPE-3.2-{cid}_integrated_protocol.json": json.dumps(vpe.integrated(p31, p32), indent=2, ensure_ascii=False).encode(),
        "3_3/feedback_summary.csv": vpe.summary_csv(p["feedback"]).encode("utf-8"),
    }
    for r in p["feedback"]:
        files[f"3_3/records/{r['feedback_id']}.json"] = json.dumps(r, indent=2, ensure_ascii=False).encode()
    return files


@router.get("/{sid}/download/{kind}")
def download(sid: str, kind: str):
    s = sess(sid)
    p = s.a.get("protocol")
    require(p is not None, "No protocol generated yet.", 404)
    files = _files(p)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    if kind == "all":
        mem = io.BytesIO()
        with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, data in files.items():
                zf.writestr(f"validation_protocol_outputs/{name}", data)
        return Response(mem.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="validation_protocol_outputs_{stamp}.zip"'})
    match = {
        "p31_json": ".json", "p31_txt": ".txt", "weighing_csv": "_weighing.csv",
        "p32_json": "_standards_mapping.json", "p32_csv": "_standards_mapping.csv", "p32_txt": "_standards_mapping.txt",
        "integrated_json": "_integrated_protocol.json", "feedback_csv": "feedback_summary.csv",
    }
    require(kind in match, "Unknown file.", 404)
    prefix = {"p31_json": "3_1/", "p31_txt": "3_1/", "weighing_csv": "3_1/", "feedback_csv": "3_3/"}.get(kind, "3_2/")
    name = next(n for n in files if n.startswith(prefix) and n.endswith(match[kind])
                and (kind != "p31_json" or "weighing" not in n))
    media = "application/json" if name.endswith(".json") else ("text/csv" if name.endswith(".csv") else "text/plain")
    return Response(files[name], media_type=media + "; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name.split("/")[-1]}"'})
