"""Tab 1 - Data Standardization: factory (mandatory) + literature (optional) -> merged dataset."""
from __future__ import annotations

import threading
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from ..core.session import Session, summary
from ..pipeline import datastd as ds
from ..pipeline.optimize_v3 import TARGETS as MODEL_TARGETS
from .common import clean_json, require, sess

router = APIRouter(prefix="/api/v1/ds", tags=["data standardization"])
KINDS = ("factory", "literature")
MAX_BYTES = 50 * 1024 * 1024
REFERENCE_D3 = Path(__file__).resolve().parents[2] / "models_v4" / "reference_391_formulations.csv"

DOWNLOADS = {
    "factory_clean.csv": "factory_clean.csv",
    "literature_clean.csv": "literature_clean.csv",
    "combined_factory_literature.csv": "out/data/combined_factory_literature.csv",
    "combined_clean_before_imputation.csv": "out/data/combined_clean_before_imputation.csv",
    "combined_rows_imputed.csv": "out/data/combined_rows_imputed.csv",
    "combined_clean_imputed.csv": "out/data/combined_clean_imputed.csv",
    "imputation_flags.csv": "out/data/imputation_flags.csv",
    "cleaning_imputation_report.xlsx": "out/tables/cleaning_imputation_report.xlsx",
}


def _pkl(s: Session, name: str) -> Path:
    return s.workdir / f"{name}.pkl"


def _df(s: Session, name: str) -> pd.DataFrame:
    p = _pkl(s, name)
    require(p.exists(), f"'{name}' is not available yet.")
    return pd.read_pickle(p)


async def _save_upload(s: Session, file: UploadFile, tag: str) -> pd.DataFrame:
    name = Path(file.filename or "upload.csv").name
    require(Path(name).suffix.lower() in (".csv", ".xlsx"),
            "Unsupported file type. Upload a .csv or .xlsx file (save older .xls files as .xlsx first).", 400)
    data = await file.read()
    require(len(data) > 0, "The uploaded file is empty.", 400)
    require(len(data) <= MAX_BYTES, "File is larger than 50 MB.", 400)
    tmp = s.workdir / f"__upload_{tag}{Path(name).suffix.lower()}"
    tmp.write_bytes(data)
    try:
        return ds.read_table(tmp)
    except ds.DataError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:  # unreadable file
        raise HTTPException(status_code=400, detail=f"Could not read '{name}': {e}")
    finally:
        tmp.unlink(missing_ok=True)


def _page(df: pd.DataFrame, page: int, page_size: int):
    page_size = max(5, min(page_size, 500))
    total = len(df)
    pages = max(1, (total + page_size - 1) // page_size)
    page = max(1, min(page, pages))
    chunk = df.iloc[(page - 1) * page_size: page * page_size]
    return {"total": total, "page": page, "page_size": page_size, "columns": list(df.columns),
            "rows": ds.df_records(chunk)}


# ------------------------------------------------------------------------------------------
# Upload / remove
# ------------------------------------------------------------------------------------------
@router.post("/{sid}/upload/{kind}")
async def upload(sid: str, kind: str, file: UploadFile = File(...)):
    s = sess(sid)
    require(kind in KINDS + ("quality",), "Unknown upload slot.", 404)
    require(s.job is None or s.job.get("status") != "running", "Please wait: a merge is running.")
    if kind == "literature":
        require(s.a.get("factory_clean") is not None,
                "Clean the factory data first: literature cleaning uses the cleaned factory data.")
    if kind == "quality":
        require(s.a.get("literature_raw") is not None, "Upload the literature data first.")
    df = await _save_upload(s, file, kind)
    info = {"name": Path(file.filename or "").name, "rows": int(len(df)), "cols": int(df.shape[1]),
            "uploaded_at": datetime.now().isoformat(timespec="seconds")}
    if kind == "quality":
        need = ["lit_id", "source_id", "quality_status", "resin_type", "additive_type", "sand_type",
                "tensile_strength_MPa", "tensile_test_type", "flow_seconds"]
        miss = [c for c in need if c not in df.columns]
        require(not miss, "This is not the literature extraction-quality file; missing columns: " + ", ".join(miss), 400)
        df.to_pickle(_pkl(s, "literature_quality"))
        s.a["literature_quality"] = info
        s.invalidate_after("literature_raw")
        s.note(f"Literature extraction-quality file uploaded: {info['name']}")
        return clean_json({"file": info, "state": summary(s)})

    ref_cols = None
    if kind == "literature":
        ref_cols = list(_df(s, "factory_raw").columns)
        ref_cols = [c for c in ds.expected_columns() if c in ref_cols] or None
    report = ds.validate(df, kind, ref_cols)
    df.to_pickle(_pkl(s, f"{kind}_raw"))
    info["validation"] = report
    s.a[f"{kind}_raw"] = info
    s.invalidate_after(f"{kind}_raw")
    if kind == "factory":
        s.clear("literature_raw", "literature_quality")
    s.note(f"{kind.capitalize()} data uploaded: {info['name']} ({info['rows']} x {info['cols']})"
           + ("" if report["ok"] else " - validation errors"))
    return clean_json({"file": info, "validation": report, "preview": _page(df, 1, 25), "state": summary(s)})


@router.delete("/{sid}/upload/{kind}")
def remove(sid: str, kind: str):
    s = sess(sid)
    require(kind in KINDS + ("quality",), "Unknown upload slot.", 404)
    require(s.job is None or s.job.get("status") != "running", "Please wait: a merge is running.")
    if kind == "quality":
        s.clear("literature_quality")
        s.invalidate_after("literature_raw")
    elif kind == "literature":
        s.clear("literature_raw", "literature_quality")
        s.invalidate_after("literature_raw")
    else:
        s.clear("factory_raw", "literature_raw", "literature_quality")
        s.invalidate_after("factory_raw")
    s.note(f"{kind.capitalize()} file removed")
    return {"state": summary(s)}


@router.get("/{sid}/preview/{name}")
def preview(sid: str, name: str, page: int = 1, page_size: int = 25):
    s = sess(sid)
    allowed = {"factory_raw", "factory_clean", "literature_raw", "literature_clean", "final"}
    require(name in allowed, "Unknown dataset.", 404)
    return clean_json(_page(_df(s, name), page, page_size))


# ------------------------------------------------------------------------------------------
# Cleaning
# ------------------------------------------------------------------------------------------
def _missing_compare(before: pd.DataFrame, after: pd.DataFrame):
    cols = [c for c in before.columns if before[c].isna().any() or (c in after and after[c].isna().any())]
    return [{"column": c, "before": int(before[c].isna().sum()), "after": int(after[c].isna().sum()) if c in after else None}
            for c in cols]


@router.post("/{sid}/clean/{kind}")
def clean(sid: str, kind: str):
    s = sess(sid)
    require(kind in KINDS, "Unknown dataset.", 404)
    info = s.a.get(f"{kind}_raw")
    require(info is not None, f"Upload the {kind} data first.")
    require(info["validation"]["ok"], f"The {kind} file has validation errors; fix the file and upload it again.")
    raw = _df(s, f"{kind}_raw")
    t0 = time.time()
    try:
        if kind == "factory":
            out, log, removed = ds.clean_factory(raw)
        else:
            fac = _df(s, "factory_clean")
            q = pd.read_pickle(_pkl(s, "literature_quality")) if s.a.get("literature_quality") else None
            out, log, removed = ds.clean_literature(raw, fac, q)
    except ds.DataError as e:
        raise HTTPException(status_code=400, detail=str(e))
    require(len(out) > 0, f"No {kind} rows are left after cleaning; please check the file.", 400)
    out.to_pickle(_pkl(s, f"{kind}_clean"))
    out.to_csv(s.workdir / f"{kind}_clean.csv", index=False, encoding="utf-8-sig")
    log.to_pickle(_pkl(s, f"{kind}_log"))
    removed.to_pickle(_pkl(s, f"{kind}_removed"))
    res = {"rows_before": int(len(raw)), "rows": int(len(out)), "cols": int(out.shape[1]),
           "missing_before": int(raw.isna().sum().sum()), "missing_after": int(out.isna().sum().sum()),
           "log": ds.df_records(log), "removed": ds.df_records(removed),
           "missing_by_column": _missing_compare(ds.coerce(raw), out),
           "seconds": round(time.time() - t0, 2)}
    s.a[f"{kind}_clean"] = res
    s.invalidate_after(f"{kind}_clean")
    s.note(f"{kind.capitalize()} data cleaned: {res['rows_before']} -> {res['rows']} rows")
    return clean_json({"result": res, "preview": _page(out, 1, 25), "state": summary(s)})


@router.get("/{sid}/clean/{kind}")
def clean_result(sid: str, kind: str):
    s = sess(sid)
    require(kind in KINDS, "Unknown dataset.", 404)
    res = s.a.get(f"{kind}_clean")
    require(res is not None, f"The {kind} data has not been cleaned yet.", 404)
    return clean_json({"result": res})


# ------------------------------------------------------------------------------------------
# Merge (background job: ~30-60 s with the method check)
# ------------------------------------------------------------------------------------------
class MergeReq(BaseModel):
    method_check: bool = True


def _run_merge(s: Session, method_check: bool) -> None:
    job = s.job
    try:
        def progress(msg: str):
            job["progress"] = msg
            job["steps"].append({"t": round(time.time() - job["t0"], 1), "msg": msg})

        fac_raw, fac_clean = _df(s, "factory_raw"), _df(s, "factory_clean")
        lit_raw = _df(s, "literature_raw") if s.a.get("literature_raw") else None
        lit_clean = _df(s, "literature_clean") if s.a.get("literature_clean") else None
        ref = pd.read_csv(REFERENCE_D3) if REFERENCE_D3.exists() else None
        progress("joining cleaned factory and literature rows")
        res = ds.merge_and_impute(fac_clean, fac_raw, lit_clean, lit_raw, s.workdir / "out",
                                  run_method_check=method_check, reference=ref, progress=progress)
        progress("writing report workbook")
        lit_log = _df(s, "literature_log") if lit_clean is not None else None
        lit_rem = _df(s, "literature_removed") if lit_clean is not None else None
        ds.write_report_xlsx(s.workdir / "out" / "tables" / "cleaning_imputation_report.xlsx",
                             _df(s, "factory_log"), lit_log, _df(s, "factory_removed"), lit_rem, res)
        res["final"].to_pickle(_pkl(s, "final"))
        report = {
            "summary": res["summary"], "charts": res["charts"],
            "outliers": ds.df_records(res["outliers"]), "stats": ds.df_records(res["stats"]),
            "best_method": ds.df_records(res["best"]), "cells_filled": ds.df_records(res["cells_filled"]),
            "comparison": ds.df_records(res["comparison"]) if res["comparison"] is not None else [],
            "factory_log": ds.df_records(_df(s, "factory_log")),
            "literature_log": ds.df_records(lit_log) if lit_log is not None else [],
            "removed": ds.df_records(pd.concat([d for d in (_df(s, "factory_removed"), lit_rem)
                                                if d is not None and len(d)], ignore_index=True))
            if any(d is not None and len(d) for d in (_df(s, "factory_removed"), lit_rem)) else [],
        }
        s.a["merged"] = {"summary": res["summary"], "literature_included": lit_clean is not None,
                         "report": clean_json(report)}
        s.invalidate_after("merged")
        # keep previously selected targets if they still exist in the merged data
        if s.a.get("targets"):
            s.a["targets"] = [t for t in s.a["targets"] if t in res["final"].columns]
        s.note(f"Merged dataset ready: {res['summary']['formulations_final']} formulations "
               f"({res['summary']['cells_filled']} cells filled by MissForest)")
        job.update(status="done", progress="finished", seconds=round(time.time() - job["t0"], 1))
    except Exception as e:  # report to the GUI
        job.update(status="error", error=str(e), trace=traceback.format_exc()[-2000:])
        s.note(f"Merge failed: {e}")


@router.post("/{sid}/merge")
def merge(sid: str, body: MergeReq):
    s = sess(sid)
    require(s.a.get("factory_clean") is not None, "Clean the factory data first.")
    if s.a.get("literature_raw") is not None:
        require(s.a.get("literature_clean") is not None,
                "Clean the uploaded literature data first, or remove it to continue with factory data only.")
    with s.lock:
        require(s.job is None or s.job.get("status") != "running", "A merge is already running.")
        s.job = {"id": f"merge-{int(time.time())}", "kind": "merge", "status": "running",
                 "progress": "starting", "steps": [], "t0": time.time(), "method_check": body.method_check}
    s.clear("merged", "targets")
    s.invalidate_after("merged")
    threading.Thread(target=_run_merge, args=(s, body.method_check), daemon=True).start()
    return {"job": s.job, "state": summary(s)}


@router.get("/{sid}/job")
def job(sid: str):
    s = sess(sid)
    j = dict(s.job) if s.job else None
    if j:
        j["elapsed"] = round(time.time() - j["t0"], 1)
    return clean_json({"job": j, "state": summary(s)})


@router.get("/{sid}/report")
def report(sid: str):
    s = sess(sid)
    m = s.a.get("merged")
    require(m is not None, "Merge the cleaned data first.", 404)
    return m["report"]


# ------------------------------------------------------------------------------------------
# Target properties
# ------------------------------------------------------------------------------------------
@router.get("/{sid}/targets")
def target_candidates(sid: str):
    s = sess(sid)
    require(s.a.get("merged") is not None, "Merge the cleaned data first.", 404)
    final = _df(s, "final")
    modelled = list(MODEL_TARGETS)
    return clean_json({"candidates": ds.target_candidates(final, modelled), "selected": s.a.get("targets", []),
                       "modelled": modelled})


class TargetsReq(BaseModel):
    targets: List[str]


@router.put("/{sid}/targets")
def set_targets(sid: str, body: TargetsReq):
    s = sess(sid)
    require(s.a.get("merged") is not None, "Merge the cleaned data first.")
    sel = list(dict.fromkeys(body.targets))
    require(len(sel) >= 1, "Select at least one target property.", 422)
    final = _df(s, "final")
    modelled = list(MODEL_TARGETS)
    bad = [t for t in sel if t not in final.columns]
    require(not bad, f"Not in the dataset: {', '.join(bad)}", 422)
    nomodel = [t for t in sel if t not in modelled]
    require(not nomodel, "No trained forward model exists for: " + ", ".join(nomodel)
            + ". The bundled models predict " + ", ".join(modelled) + ".", 422)
    if sel != s.a.get("targets"):
        s.a["targets"] = sel
        s.invalidate_after("targets")
        s.note("Target properties selected: " + ", ".join(sel))
    return {"state": summary(s)}


# ------------------------------------------------------------------------------------------
# Downloads
# ------------------------------------------------------------------------------------------
@router.get("/{sid}/download/{name}")
def download(sid: str, name: str):
    s = sess(sid)
    require(name in DOWNLOADS, "Unknown file.", 404)
    p = s.workdir / DOWNLOADS[name]
    require(p.exists(), "This file is not available yet.", 404)
    media = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
             if name.endswith(".xlsx") else "text/csv")
    return FileResponse(p, media_type=media, filename=name)


@router.get("/{sid}/download-all")
def download_all(sid: str):
    s = sess(sid)
    require(s.a.get("merged") is not None, "Merge the cleaned data first.", 404)
    files = {}
    for name, rel in DOWNLOADS.items():
        p = s.workdir / rel
        if p.exists():
            folder = "tables" if name.endswith(".xlsx") else ("cleaned_inputs" if name in ("factory_clean.csv", "literature_clean.csv") else "data")
            files[f"data_standardization_outputs/{folder}/{name}"] = p
    blob = ds.build_zip(files)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    return Response(blob, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="data_standardization_outputs_{stamp}.zip"'})
