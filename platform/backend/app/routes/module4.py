"""Tab 4 - Autonomous Experiment: saved Module 4 v2.0 results, shown read-only.

4.1 uncertainty model for each Forward model (Hybrid Ensemble, Large, Wide, Basic DNN: 5 seeds + conformal calibration),
4.3 next design of experiments (DOE) batch, 4.4 simulated closed loop and 4.5 feedback -> retraining
(dry run with synthetic data). 4.3 - 4.5 were run with the Hybrid Ensemble.
The DOE batch is screened with the Module 3 core (Passed / Failed), the same as the Validation tab.
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pandas as pd
from fastapi import APIRouter
from fastapi.responses import FileResponse, Response

from ..core.session import summary
from ..pipeline import module3 as m3
from ..pipeline import m3batch
from .common import clean_json, require, sess

router = APIRouter(prefix="/api/v1/m4", tags=["autonomous experiment"])
ROOT = (Path(__file__).resolve().parents[2] / "module4_results").resolve()
MODELS = ("Hybrid", "Large", "Wide", "Basic")
NAMES = {"Hybrid": "Hybrid Ensemble", "Large": "Large DNN", "Wide": "Wide DNN", "Basic": "Basic DNN"}
PLAN = "Hybrid"          # model of the planner study
TARGETS = ("bending_strength_MPa", "loi_pct", "afs_fn")
TEMPLATE_RULES = [
    "Keep candidate_id (the DOE identifier) exactly as written; it links each result to its recipe.",
    "Use replicate_id 1, 2, 3 ... for extra replicates of the same recipe (one row per replicate).",
    "recipe_as_made_matches_request: write True only if the batch was made exactly as requested; "
    "otherwise False and describe the difference in notes.",
    "Never change the three missing-data flags (calcium stearate, coating temperature, factory process).",
    "For a recipe you rejected or did not make, leave the result columns empty and give the reason in notes.",
    "Enter Bending Strength (BS) in MPa, Loss on Ignition (LOI) in % and AFS Grain Fineness Number (AFS GFN) "
    "without units in the cells, and list the test methods used (e.g. AFS 3306, AFS 5100, AFS 1105 + 1106).",
]


def _safe(rel: str) -> Path:
    p = (ROOT / rel).resolve()
    require(str(p).startswith(str(ROOT)) and p.is_file(), "File not found.", 404)
    return p


def _csv(rel: str) -> pd.DataFrame:
    return pd.read_csv(_safe(rel))


def _rows(df: pd.DataFrame, limit: int | None = None):
    d = df if limit is None else df.head(limit)
    return json.loads(d.to_json(orient="records", double_precision=8))


def _txt(rel: str) -> str:
    return _safe(rel).read_text(encoding="utf-8", errors="replace")


def _exists(rel: str) -> bool:
    return (ROOT / rel).is_file()


def doe_validation(tag: str = "default", model: str = PLAN) -> list[dict]:
    d = f"4.3_Next_DOE/{model}/{tag}"
    batch = _csv(f"{d}/Tables/02_next_doe_batch.csv")
    req = json.loads(_txt(f"{d}/run_config.json")).get("request") or {}
    return m3batch.overview(m3batch.doe_rows(batch, {t: req.get(t) for t in TARGETS}), "Candidate DOE ID")


@router.get("/doe-detail")
def doe_detail(doe_id: str, tag: str = "default", model: str = PLAN):
    d = f"4.3_Next_DOE/{model}/{tag}"
    batch = _csv(f"{d}/Tables/02_next_doe_batch.csv")
    req = json.loads(_txt(f"{d}/run_config.json")).get("request") or {}
    rows = [r for r in m3batch.doe_rows(batch, {t: req.get(t) for t in TARGETS}) if r["candidate_id"] == doe_id]
    require(bool(rows), "Unknown Candidate Recipe ID.", 404)
    return clean_json(m3batch.detail(rows[0]))


@router.get("/overview")
def overview():
    reg = json.loads(_txt("model_registry.json"))
    allm = _csv("4.1_Uncertainty/00_all_models_summary.csv")
    doe = _csv(f"4.3_Next_DOE/{PLAN}/default/Tables/02_next_doe_batch.csv")
    strat = _csv(f"4.4_Simulated_Loop/{PLAN}/Tables/03_strategy_summary.csv")
    val = doe_validation()
    scenarios = []
    for d in sorted((ROOT / "4.3_Next_DOE" / PLAN).iterdir()):
        if d.is_dir() and (d / "run_config.json").exists():
            c = json.loads((d / "run_config.json").read_text())
            scenarios.append({"tag": d.name, "request": c.get("request"), "k_bo": c.get("k_bo"),
                              "k_explore": c.get("k_explore")})
    return clean_json({
        "registry": reg, "models": _rows(allm), "names": NAMES, "doe_model": PLAN,
        "key": {"best_next_doe_p_hit": float(doe.p_hit.max()), "doe_n": int(len(doe)),
                "doe_pass": sum(v["pass"] for v in val), "strategies": _rows(strat)},
        "scenarios": scenarios,
        "summaries": {"4.1": _txt("4.1_Uncertainty/00_all_models_summary.txt"),
                      "4.3": _txt(f"4.3_Next_DOE/{PLAN}/default/run_summary.txt"),
                      "4.4": _txt(f"4.4_Simulated_Loop/{PLAN}/run_summary.txt"),
                      "4.5": _txt(f"4.5_Feedback_Retrain/{PLAN}/dry_run/run_summary.txt")},
    })


@router.get("/section/{step}")
def section(step: str, tag: str = "default", model: str = PLAN):
    if step == "4.1":
        require(model in MODELS, "Unknown model.", 404)
        b = f"4.1_Uncertainty/{model}"
        return clean_json({
            "model": model, "point_metrics": _rows(_csv(f"{b}/Tables/02_point_prediction_metrics.csv")),
            "member_metrics": _rows(_csv(f"{b}/Tables/01_member_test_metrics.csv")),
            "coverage": _rows(_csv(f"{b}/Tables/03_uncertainty_method_comparison.csv")),
            "nll": _rows(_csv(f"{b}/Tables/04_test_nll.csv")),
            "test_predictions": _rows(_csv(f"{b}/Tables/05_test_predictions_with_intervals.csv")),
            "config": json.loads(_txt(f"{b}/run_config.json")),
            "graphs": [f"{b}/Graphs/01_coverage_nominal_vs_test.png", f"{b}/Graphs/02_test_predictions_90pct_intervals.png",
                       f"{b}/Graphs/03_sigma_vs_abs_error_test.png"],
            "summary": _txt(f"{b}/run_summary.txt"), "all_models": _rows(_csv("4.1_Uncertainty/00_all_models_summary.csv"))})
    if step == "4.3":
        d = f"4.3_Next_DOE/{PLAN}/{tag}"
        require((ROOT / d).is_dir(), "Unknown DOE scenario.", 404)
        tmpl = next((p.name for p in (ROOT / d).glob("lab_feedback_template_*.csv")), None)
        return clean_json({"tag": tag, "model": PLAN, "batch": _rows(_csv(f"{d}/Tables/02_next_doe_batch.csv")),
                           "pool_top": _rows(_csv(f"{d}/Tables/01_pool_top200_by_EI.csv"), 200),
                           "existing": _rows(_csv(f"{d}/Tables/03_existing_recipes_meeting_request.csv")),
                           "config": json.loads(_txt(f"{d}/run_config.json")),
                           "graphs": [f"{d}/Graphs/01_batch_in_property_space.png"],
                           "template": f"{d}/{tmpl}" if tmpl else None,
                           "template_rows": _rows(_csv(f"{d}/{tmpl}")) if tmpl else [],
                           "template_rules": TEMPLATE_RULES,
                           "validation": doe_validation(tag),
                           "table": dict(zip(("cols", "rows"), doe_table(tag))),
                           "checks": [{"key": k, "title": t, "description": x} for k, t, x in m3.CHECKS],
                           "profile_rule": m3.PROFILES["doe"]["label"],
                           "summary": _txt(f"{d}/run_summary.txt")})
    if step == "4.4":
        b = f"4.4_Simulated_Loop/{PLAN}"
        return clean_json({"model": PLAN, "strategy": _rows(_csv(f"{b}/Tables/03_strategy_summary.csv")),
                           "curves": _rows(_csv(f"{b}/Tables/02_learning_curves_mean_std.csv")),
                           "graphs": [f"{b}/Graphs/01_learning_curves_module2_request.png",
                                      f"{b}/Graphs/01_learning_curves_rare_request.png"],
                           "config": json.loads(_txt(f"{b}/run_config.json")), "summary": _txt(f"{b}/run_summary.txt")})
    if step == "4.5":
        b = f"4.5_Feedback_Retrain/{PLAN}/dry_run/"
        return clean_json({"model": PLAN, "audit": _rows(_csv(b + "Tables/01_prediction_audit.csv")),
                           "synthetic": _rows(_csv(b + "feedback_sandbox/DRY_RUN_synthetic_results.csv")),
                           "api_example": json.loads(_txt("4.0_API_Examples/4.5_ingest_feedback_dry_run.json")),
                           "summary": _txt(b + "run_summary.txt")})
    require(False, "Unknown step.", 404)


@router.get("/doe-validation.csv")
def doe_validation_csv(tag: str = "default"):
    df = m3batch.table(doe_validation(tag))
    return Response(df.to_csv(index=False).encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="Candidate_DOE_Validation_Passed_Failed_{tag}.csv"'})


SEC_NAMES = {"ID": "Candidate DOE", "A": "A · Composition", "B": "B · Process", "C": "C · Predicted Properties"}
PURPOSE = {"BO_PROB_HIT": "Most likely to hit the target (Bayesian Optimization)",
           "EXPLORE_MAX_UNCERTAINTY": "Exploration: where the model is least sure"}
LABEL = {"resin_pct": "Resin Content [% of sand]", "hexa_pct_of_resin": "Hexamine Curing Agent (Hexa) [% of resin]",
         "organic_content_pct": "Organic Content [% of sand]", "additive_pct_of_resin": "Additive [% of resin]",
         "ca_stearate_pct": "Calcium Stearate (Ca-stearate) [%]", "coating_temp_C": "Coating Temperature [°C]",
         "mixing_capacity_kg": "Mixer Capacity [kg]", "cooling_water_pct": "Cooling Water [%]",
         "total_liquid_pct": "Total Liquid [%]", "stca_mixing_time_s": "ST-CA Mixing Time [s]",
         "stca_mixing_stages": "ST-CA Mixing Stages [1 or 2]"}
PROP = {"bending_strength_MPa": "Bending Strength [MPa]", "loi_pct": "Loss on Ignition (LOI) [%]",
        "afs_fn": "American Foundry Society Grain Fineness Number (AFS GFN) [dimensionless]"}
RESIN = {"novolac": "Novolac Phenolic Resin", "resole": "Resole Phenolic Resin", "novolac_resole_blend": "Novolac–Resole Blend",
         "phenolic_furan": "Phenolic–Furan Resin"}
SAND = {"silica": "Silica Sand", "silica_slag_ceramic_blend": "Silica–Slag–Ceramic Blend",
        "synthetic_spherical": "Synthetic Spherical Sand", "reclaimed": "Reclaimed Sand"}


def doe_table(tag: str):
    """All Candidate DOE recipes: (section, header) columns and one dict per candidate DOE recipe."""
    d = f"4.3_Next_DOE/{PLAN}/{tag}"
    require((ROOT / d).is_dir(), "Unknown DOE scenario.", 404)
    batch = _csv(f"{d}/Tables/02_next_doe_batch.csv")
    req = json.loads(_txt(f"{d}/run_config.json")).get("request") or {}
    val = {v["id"]: v["decision"] for v in doe_validation(tag)}
    fam = lambda r, pre: next((k[len(pre):] for k in r.index if k.startswith(pre) and r[k] == 1), "")  # noqa: E731
    cols = [("ID", "Priority"), ("ID", "Candidate DOE ID"), ("ID", "Purpose"), ("ID", "Parent Formulation ID"),
            ("ID", "Validation (Module 3 software check)"), ("A", "Sand Family"), ("A", "Resin Family")]
    cols += [("A", LABEL[k]) for k in ("resin_pct", "hexa_pct_of_resin", "organic_content_pct", "additive_pct_of_resin", "ca_stearate_pct")]
    cols += [("B", LABEL[k]) for k in ("coating_temp_C", "mixing_capacity_kg", "cooling_water_pct", "total_liquid_pct",
                                         "stca_mixing_time_s", "stca_mixing_stages")]
    for t in TARGETS:
        cols += [("C", f"Requested {PROP[t]}"), ("C", f"Predicted {PROP[t]} (ensemble mean)"),
                 ("C", f"90 % Prediction Interval Low, {PROP[t]}"), ("C", f"90 % Prediction Interval High, {PROP[t]}")]
    cols += [("C", "Probability of Hitting All Targets, P(hit)"), ("C", "Expected Improvement (EI)"), ("C", "Uncertainty Score")]
    rows = []
    for _, r in batch.iterrows():
        row = {"Priority": int(r.doe_priority), "Candidate DOE ID": r.doe_id, "Purpose": PURPOSE.get(r.purpose, r.purpose),
               "Parent Formulation ID": r.parent_formulation_id, "Validation (Module 3 software check)": val.get(r.doe_id, ""),
               "Sand Family": SAND.get(fam(r, "sand_family_"), ""), "Resin Family": RESIN.get(fam(r, "resin_family_"), ""),
               "Probability of Hitting All Targets, P(hit)": r.p_hit, "Expected Improvement (EI)": r.expected_improvement,
               "Uncertainty Score": r.uncertainty_score}
        row.update({LABEL[k]: r[k] for k in LABEL})
        for t in TARGETS:
            row.update({f"Requested {PROP[t]}": req.get(t), f"Predicted {PROP[t]} (ensemble mean)": r[f"{t}_pred_mean"],
                        f"90 % Prediction Interval Low, {PROP[t]}": r[f"{t}_pi90_low"],
                        f"90 % Prediction Interval High, {PROP[t]}": r[f"{t}_pi90_high"]})
        rows.append(row)
    return cols, rows


@router.get("/doe-candidates.{fmt}")
def doe_candidates(fmt: str, tag: str = "default"):
    """All Candidate DOE recipes in one file: Composition, Process and Predicted Properties (colour-separated in Excel)."""
    from ..core import sectioned
    require(fmt in ("csv", "xlsx"), "Use csv or xlsx.", 404)
    cols, rows = doe_table(tag)
    name = f"All_Candidate_DOE_Recipes_{tag}"
    if fmt == "csv":
        df = sectioned.to_csv_frame(cols, rows, SEC_NAMES)
        return Response(df.to_csv(index=False).encode("utf-8-sig"), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        p = sectioned.write_xlsx(Path(tmp) / f"{name}.xlsx", [("All Candidate DOE Recipes", cols, rows)], SEC_NAMES,
                                 "All Candidate DOE Recipes (Next Experiments)",
                                 f"Scenario: {tag}  |  {NAMES[PLAN]}  |  Predicted properties are model values with calibrated 90 % "
                                 "prediction interval, not laboratory results  |  approved for laboratory: No",
                                 {"Priority": "0", "ST-CA Mixing Stages [1 or 2]": "0"})
        data = p.read_bytes()
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


@router.get("/file")
def file(path: str):
    p = _safe(path)
    media = {".png": "image/png", ".csv": "text/csv", ".json": "application/json", ".txt": "text/plain"}.get(
        p.suffix, "application/octet-stream")
    return FileResponse(p, media_type=media, filename=p.name if p.suffix != ".png" else None)


@router.get("/download-all")
def download_all():
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(ROOT.rglob("*")):
            if p.is_file():
                zf.write(p, f"autonomous_experiment_results/{p.relative_to(ROOT)}")
    return Response(mem.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="autonomous_experiment_results.zip"'})


@router.post("/{sid}/ack")
def ack(sid: str):
    s = sess(sid)
    require(summary(s)["capabilities"]["protocol_done"], "Complete the Validation Protocol step first.")
    s.a.setdefault("autonomous", {})["reviewed"] = True
    s.note("Autonomous experiment results reviewed")
    return {"state": summary(s)}
