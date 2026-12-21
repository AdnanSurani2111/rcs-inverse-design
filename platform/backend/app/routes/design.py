"""Tab 2 - AI Inverse Design: one selected Forward and Reverse model pair (Hybrid Ensemble, Large, Wide or Basic DNN)."""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from ..core.session import summary
from ..pipeline import module3 as m3
from ..pipeline import optimize_v3 as opt
from .common import clean_json, require, sess

router = APIRouter(prefix="/api/v1/design", tags=["inverse design"])
BACKEND = Path(__file__).resolve().parents[2]
TIMEOUT_S = 900
DEFAULT_TARGETS = {"bending_strength_MPa": 6.5, "loi_pct": 3.0, "afs_fn": 60.0}
FORM = ["resin_pct", "hexa_pct_of_resin", "organic_content_pct", "additive_pct_of_resin", "ca_stearate_pct"]
PROC = ["coating_temp_C", "mixing_capacity_kg", "cooling_water_pct", "total_liquid_pct", "stca_mixing_time_s",
        "stca_mixing_stages"]
PROFILE_LABEL = {"Factory": "Factory", "Literature_A": "Literature A", "Literature_B": "Literature B",
                 "Literature_C": "Literature C"}


def _ready(s):
    st = summary(s)
    require(st["capabilities"]["data_done"],
            "Finish Data Standardization first (clean, merge and select at least one target property).")
    return st


def _diag(model: str) -> dict:
    """Saved test-set parity data and training curve of one Forward model."""
    base = opt.MODEL_DIR / model / "Tables"
    tp = pd.read_csv(base / "test_predictions.csv")
    hist = pd.read_csv(base / "training_history.csv")
    prof = pd.read_csv(base / "metrics_by_profile.csv")
    parity = {t: [{"actual": float(a), "predicted": float(p), "profile": str(g)}
                  for a, p, g in zip(tp[f"actual_{t}"], tp[f"predicted_{t}"], tp["data_profile"])] for t in opt.TARGETS}
    return {"parity": parity, "history": hist.to_dict(orient="records"),
            "by_profile": prof[prof.split.eq("test")].to_dict(orient="records")}


@router.get("/{sid}/setup")
def setup(sid: str):
    s = sess(sid)
    _ready(s)
    perf = opt.performance()
    tr = opt.train_only()
    ranges = opt.target_ranges()
    targets = [{"target": t, "min": ranges[t][0], "max": ranges[t][1], "median": float(tr[t].median()),
                "mean": float(tr[t].mean()), "sd": float(tr[t].std()), "default": DEFAULT_TARGETS[t]}
               for t in opt.TARGETS]
    profiles = [{"profile": p, "label": PROFILE_LABEL[p], "flags": list(f),
                 "train_rows": int(np.all(tr[list(opt.FLAGS)].to_numpy(int) == np.array(f), axis=1).sum())}
                for p, f in opt.PROFILES.items()]
    return clean_json({"models": perf["rows"], "best": perf["best"], "r2_min": perf["r2_min"], "others": perf["others"],
                       "names": opt.MODEL_NAMES, "targets": targets, "n_choices": list(opt.RECIPE_CHOICES),
                       "seeds": list(opt.REVERSE_SEEDS), "profiles": profiles, "train_rows": int(len(tr)),
                       "selected_in_data_step": s.a.get("targets", []), "last": _light(s.a.get("design"))})


@router.get("/{sid}/diagnostics/{model}")
def diagnostics(sid: str, model: str):
    sess(sid)
    require(model in opt.MODELS, "Unknown model.", 404)
    return clean_json(_diag(model))


class RunReq(BaseModel):
    model: str
    targets: Dict[str, float]
    n_recipes: int = 10
    reverse_seed: int = 42
    sand_batch_kg: float = 100.0


def _light(d):
    if not d:
        return None
    return {k: d[k] for k in ("model", "model_name", "targets", "n_requested", "n_returned", "created_at")}


def _spawn(out: Path):
    env = dict(os.environ)
    for v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[v] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    log = open(out / "_worker_output.log", "w", encoding="utf-8")
    return subprocess.Popen([sys.executable, "-X", "faulthandler", "-m", "app.pipeline.design_worker", str(out)],
                            cwd=str(BACKEND), env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=flags), log


def _run(s, body: RunReq, desired: dict):
    job = s.job
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = s.workdir / "design" / f"{body.model}_Request_{stamp}"
    req = {"model": body.model, "targets": desired, "n_recipes": body.n_recipes,
           "reverse_seed": body.reverse_seed, "sand_batch_kg": body.sand_batch_kg}
    try:
        for attempt in (1, 2):
            if out.exists():
                shutil.rmtree(out, ignore_errors=True)
            out.mkdir(parents=True, exist_ok=True)
            (out / "_request.json").write_text(json.dumps(req), encoding="utf-8")
            proc, log = _spawn(out)
            t_start = time.time()
            while proc.poll() is None:
                time.sleep(0.5)
                try:
                    pr = json.loads((out / "_progress.json").read_text(encoding="utf-8"))
                    job["fraction"], job["progress"] = pr["fraction"], pr["progress"]
                except (OSError, ValueError, KeyError):
                    pass
                if time.time() - t_start > TIMEOUT_S:
                    proc.kill()
                    break
            log.close()
            if (out / "_result.json").exists():
                design = json.loads((out / "_result.json").read_text(encoding="utf-8"))
                design["seconds"] = round(time.time() - job["t0"], 1)
                s.a["design"] = design
                s.a["design_dir"] = str(out)
                s.a["design_runs"] = s.a.get("design_runs", 0) + 1
                s.invalidate_after("design")
                s.note(f"AI Inverse Design ({design['model_name']}): {design['n_returned']} candidate recipes recommended, "
                       f"{design['n_pareto']} Pareto, {design['validation_pass']} pass validation")
                job.update(status="done", progress="finished", fraction=1.0, seconds=design["seconds"])
                return
            if (out / "_error.json").exists():
                err = json.loads((out / "_error.json").read_text(encoding="utf-8"))
                if err.get("expected"):
                    job.update(status="error", error=err["error"])
                    s.note(f"Recipe recommendation: {err['error']}")
                    return
                detail = err["error"]
            else:
                tail = ""
                for name in ("_crash.log", "_worker_output.log"):
                    try:
                        tail += (out / name).read_text(encoding="utf-8", errors="replace")[-1500:]
                    except OSError:
                        pass
                detail = (f"the calculation process stopped unexpectedly (exit code {proc.returncode}). "
                          + (tail.strip()[-1500:] if tail.strip() else ""))
            s.note(f"Recipe recommendation attempt {attempt} failed: {detail[:300]}")
            if attempt == 1:
                job.update(progress="The calculation stopped unexpectedly - restarting it once ...", fraction=0.0)
                continue
            job.update(status="error", trace=detail,
                       error="The recommendation calculation stopped twice on this computer. The server is still "
                             "running. Please send run.log and this file for analysis: "
                             f"{out / '_crash.log'}")
    except Exception as e:  # noqa: BLE001
        job.update(status="error", error=f"The recommendation could not start: {e}",
                   trace=traceback.format_exc()[-2000:])
        s.note(f"Recipe recommendation failed: {e}")


@router.post("/{sid}/run")
def run(sid: str, body: RunReq):
    s = sess(sid)
    _ready(s)
    fields = {}
    require(body.model in opt.MODELS, "Choose Hybrid Ensemble, Large DNN, Wide DNN or Basic DNN.", 422)
    ranges = opt.target_ranges()
    for t in opt.TARGETS:
        v = body.targets.get(t)
        lo, hi = ranges[t]
        if v is None:
            fields[t] = "Required: enter a target value."
        elif not (lo <= float(v) <= hi):
            fields[t] = f"Out of range: enter a value between {lo:g} and {hi:g} (training data range)."
    if not (1 <= body.sand_batch_kg <= 100000):
        fields["sand_batch_kg"] = "Sand batch must be between 1 and 100,000 kg."
    if fields:
        raise HTTPException(status_code=422, detail={"message": "Please correct the highlighted fields.",
                                                     "fields": fields})
    require(body.n_recipes in opt.RECIPE_CHOICES, f"Number of recipes must be one of {list(opt.RECIPE_CHOICES)}.", 422)
    require(body.reverse_seed in opt.REVERSE_SEEDS, "Unknown reverse-model seed.", 422)
    with s.lock:
        require(s.job is None or s.job.get("status") != "running", "Please wait: a calculation is already running.")
        s.job = {"id": f"design-{int(time.time())}", "kind": "design", "status": "running", "model": body.model,
                 "progress": "starting", "fraction": 0.0, "steps": [], "t0": time.time()}
    desired = {t: float(body.targets[t]) for t in opt.TARGETS}
    threading.Thread(target=_run, args=(s, body, desired), daemon=True).start()
    return {"job": s.job, "state": summary(s)}


@router.get("/{sid}/job")
def job(sid: str):
    s = sess(sid)
    j = dict(s.job) if s.job else None
    if j:
        j["elapsed"] = round(time.time() - j["t0"], 1)
    return clean_json({"job": j, "state": summary(s)})


@router.get("/{sid}/result")
def result(sid: str):
    s = sess(sid)
    require(s.a.get("design") is not None, "No candidate recipe recommendation yet: click Recommend Candidate Recipes first.", 404)
    return s.a["design"]


def _frames(s):
    from pathlib import Path
    d = Path(s.a["design_dir"])
    return d, pd.read_csv(d / "L_BFGS_B_Recipes.csv"), pd.read_csv(d / "Pareto_Recipes.csv")


def _decisions(s) -> dict:
    return {r["recipe_id"]: (r.get("validation") or {}).get("decision", "") for r in s.a["design"]["recipes"]}


@router.get("/{sid}/export/{kind}")
def export(sid: str, kind: str, sand_batch_kg: float = 100.0):
    s = sess(sid)
    require(s.a.get("design") is not None, "No candidate recipe recommendation yet: click Recommend Candidate Recipes first.", 404)
    folder, dfa, dfp = _frames(s)
    model = s.a["design"]["model"]
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    require(1 <= sand_batch_kg <= 100000, "Sand batch must be between 1 and 100,000 kg.", 422)
    if kind == "manufacturing":
        buf = io.BytesIO()
        tmp = folder / f"_tmp_{stamp}.xlsx"
        opt.write_manufacturing_xlsx(tmp, dfa, dfp, sand_batch_kg)
        data = tmp.read_bytes()
        tmp.unlink(missing_ok=True)
        buf.write(data)
        return Response(buf.getvalue(),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition":
                                 f'attachment; filename="All_Recommended_Candidate_Recipes_{model}_{stamp}.xlsx"'})
    if kind in ("lbfgsb", "pareto", "all"):
        df = opt.manufacturing_table(dfp if kind == "pareto" else dfa, sand_batch_kg, True)
        name = "Pareto_Candidate_Recipes" if kind == "pareto" else "All_Recommended_Candidate_Recipes"
        return Response(df.to_csv(index=False).encode("utf-8-sig"), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{name}_{model}_{stamp}.csv"'})
    if kind == "zip":
        mem = io.BytesIO()
        with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(folder.rglob("*")):
                if p.is_file() and not p.name.startswith("_"):
                    zf.write(p, f"{folder.name}/{p.relative_to(folder)}")
        return Response(mem.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{folder.name}.zip"'})
    if kind == "file":
        raise HTTPException(status_code=400, detail="Use /file?path=")
    require(False, "Unknown export.", 404)


@router.get("/{sid}/file")
def file(sid: str, path: str):
    s = sess(sid)
    require(s.a.get("design") is not None, "No candidate recipe recommendation yet: click Recommend Candidate Recipes first.", 404)
    folder, _, _ = _frames(s)
    p = (folder / path).resolve()
    require(str(p).startswith(str(folder.resolve())) and p.is_file(), "File not found.", 404)
    media = {".csv": "text/csv", ".json": "application/json",
             ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}.get(p.suffix,
                                                                                               "application/octet-stream")
    return Response(p.read_bytes(), media_type=media, headers={"Content-Disposition": f'attachment; filename="{p.name}"'})
