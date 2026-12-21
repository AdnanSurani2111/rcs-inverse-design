"""Tab 5 - Dashboard: everything a materials engineer wants on one page."""
from __future__ import annotations

import pandas as pd
from fastapi import APIRouter

from ..core.schema import INPUT_FEATURES
from ..core.session import summary
from ..pipeline import optimize_v3 as opt
from . import module4
from .common import clean_json, require, sess

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])
CONT = ["resin_pct", "hexa_pct_of_resin", "organic_content_pct", "additive_pct_of_resin", "ca_stearate_pct",
        "coating_temp_C", "mixing_capacity_kg", "cooling_water_pct", "total_liquid_pct", "stca_mixing_time_s",
        "stca_mixing_stages"]


@router.get("/{sid}")
def dashboard(sid: str):
    s = sess(sid)
    st = summary(s)
    require(st["capabilities"]["autonomous_done"], "Complete the Autonomous Experiment step first.")
    final = pd.read_pickle(s.workdir / "final.pkl")
    sel = s.a["targets"]
    all_t = list(opt.TARGETS)
    merged = s.a["merged"]

    prop_stats = []
    for t in all_t:
        for src in ("factory", "literature", "all"):
            col = final[t] if src == "all" else final.loc[final.source_provenance == src, t]
            col = col.dropna()
            if len(col):
                prop_stats.append({"target": t, "source": src,
                                   "n": int(len(col)), "mean": round(float(col.mean()), 3), "sd": round(float(col.std()), 3),
                                   "min": round(float(col.min()), 3), "p25": round(float(col.quantile(.25)), 3),
                                   "median": round(float(col.median()), 3), "p75": round(float(col.quantile(.75)), 3),
                                   "max": round(float(col.max()), 3)})
    fac = final[final.source_provenance == "factory"]
    drivers = []
    for t in sel:
        r = fac[[c for c in CONT if fac[c].nunique() > 1] + [t]].corr()[t].drop(t).dropna()
        top = r.reindex(r.abs().sort_values(ascending=False).index).head(6)
        drivers.append({"target": t,
                        "items": [{"feature": f, "r": round(float(v), 3)} for f, v in top.items()]})
    window = []
    for c in CONT:
        col = fac[c]
        window.append({"feature": c, "min": round(float(col.min()), 4), "median": round(float(col.median()), 4),
                       "max": round(float(col.max()), 4), "recorded": not (c in ("ca_stearate_pct", "coating_temp_C"))})
    tr = opt.train_only()
    families = []
    for p, flags in opt.PROFILES.items():
        rows = tr[(tr[list(opt.FLAGS)].to_numpy(int) == flags).all(axis=1)]
        families.append({"id": p, "label": p.replace("_", " "), "n": int(len(rows)),
                         **{f"{t}_mean": round(float(rows[t].mean()), 3) for t in all_t}})
    scatter = final[[*all_t, "source_provenance"]].rename(columns={"source_provenance": "source"})
    design = s.a["design"]
    prot = s.a["protocol"]
    # Final recommended candidate recipe = the one taken to the Validation Protocol Engine.
    best = next((r for r in design["recipes"] if r["recipe_id"] == prot["recipe_id"]), None) or \
        next((r for r in design["recipes"] if r["recipe_id"] == design["pareto_best"]), None)
    if best:
        best = {k: best.get(k) for k in ("recipe_id", "family", "source_profile", "sand", "resin_family", "features",
                                         "predicted", "forward_recheck", "error", "quantities_kg", "pareto_rank",
                                         "rank")} | {"decision": best["validation"]["decision"]}
    fb = prot["feedback"]
    m4 = module4.overview()
    return clean_json({
        "state": st,
        "dataset": {"summary": merged["summary"], "targets": sel, "property_stats": prop_stats,
                    "drivers": drivers, "process_window": window, "families": families,
                    "scatter": scatter.to_dict(orient="records"),
                    "cleaning_steps": len(merged["report"]["factory_log"]) + len(merged["report"]["literature_log"]),
                    "values_set_empty": len(merged["report"]["removed"])},
        "models": opt.performance(),
        "design": {"model": design["model"], "model_name": design["model_name"], "variant": design["variant"],
                   "targets": design["targets"], "n_requested": design["n_requested"],
                   "n_returned": design["n_returned"], "n_pareto": design["n_pareto"],
                   "validation_pass": design["validation_pass"], "train_sd": design["train_sd"],
                   "best": best, "profiles": design["profiles"],
                   "recipes": [{"recipe_id": r["recipe_id"], "predicted": r["predicted"], "error": r["error"],
                                "source_profile": r["source_profile"], "pareto_rank": r["pareto_rank"],
                                "pareto_selected": r["pareto_selected"], "decision": r["validation"]["decision"], "rank": r.get("rank"),
                                "max_sd_error": r["max_sd_error"], "features": r["features"], "sand": r["sand"],
                                "resin_family": r["resin_family"], "forward_recheck": r["forward_recheck"]} for r in design["recipes"]],
                   "sand_batch_kg": design.get("sand_batch_kg", 100)},
        "protocol": {"protocol_id": prot["p31"]["protocol_id"], "recipe_id": prot["recipe_id"],
                     "status": prot["p31"]["status"], "issues": prot["p31"]["recipe_review_issues"],
                     "weighing": prot["p31"]["illustrative_weighing_table"],
                     "standards": {"coverage": prot["p32"]["property_name_coverage"],
                                   "direct": prot["p32"]["direct_method_candidate_coverage"]},
                     "feedback": fb},
        "module4": m4,
    })
