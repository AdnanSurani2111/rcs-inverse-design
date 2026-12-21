"""One AI Inverse Design request, run in its OWN Python process (see design_worker.py).

Running the optimiser outside the web-server process means a crash of the numerical libraries
(seen on some Windows PCs) can never stop the server: the request is retried once and, if it still
fails, the GUI shows the error while the server keeps running.
"""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import module3 as m3
from . import m3batch
from . import optimize_v3 as opt

FILLED_BY = {c: f for c, f in opt.FLAG_OF.items()}
PROFILE_LABEL = {"Factory": "Factory", "Literature_A": "Literature A", "Literature_B": "Literature B",
                 "Literature_C": "Literature C"}


def _recipe_dict(r: pd.Series, desired: dict, sand_kg: float, pareto_ids: set, best: str | None,
                 validation: dict) -> dict:
    f = {c: float(r[c]) for c in opt.FEATURES}
    resin_kg = sand_kg * f["resin_pct"] / 100
    filled = [c for c, flag in FILLED_BY.items() if int(f[flag]) == 1]
    return {
        "recipe_id": r.recipe_id, "source_profile": r.source_profile,
        "family": PROFILE_LABEL[r.source_profile],
        "additive_type": opt.L.additive_type(r),
        "sand": opt.family_name(r, opt.SAND), "resin_family": opt.family_name(r, opt.RESIN),
        "features": f, "filled_fields": filled,
        "predicted": {t: float(r[f"predicted_{t}"]) for t in opt.TARGETS},
        "forward_recheck": {t: float(r[f"forward_recheck_{t}"]) for t in opt.TARGETS},
        "error": {t: float(r[f"error_{t}"]) for t in opt.TARGETS},
        "abs_norm_error": {t: float(r[f"abs_normalized_{t}"]) for t in opt.TARGETS},
        "max_sd_error": float(r.max_property_train_sd_error),
        "score": float(r.weighted_normalized_squared_error),
        "objective": {k: float(r[k]) for k in r.index if k.startswith("objective_")},
        "pareto_rank": int(r.pareto_front_rank_global), "pareto_optimal": int(r.pareto_front_rank_global) == 1,
        "pareto_selected": r.recipe_id in pareto_ids, "pareto_best": r.recipe_id == best,
        "within_profile_pareto": bool(r.pareto_within_source_front_1),
        "nn_distance": float(r.train_nn_distance_standardized), "nn_threshold": float(r.train_nn_p95_threshold),
        "support_repaired": bool(r.train_support_projection_applied), "start_type": r.start_type,
        "start_number": int(r.start_number), "converged": bool(r.optimization_converged),
        "all_within": bool(r.passes_per_property_quality_gate), "novelty": None,
        "quantities_kg": {"sand": sand_kg, "resin": resin_kg, "hexa": resin_kg * f["hexa_pct_of_resin"] / 100,
                          "additive": resin_kg * f["additive_pct_of_resin"] / 100},
        "validation": validation,
    }



def compute(req: dict, out: Path, progress) -> dict:
    """Optimise, write every output file into ``out`` and return the GUI result dictionary."""
    t0 = time.time()
    model, desired = req["model"], {t: float(req["targets"][t]) for t in opt.TARGETS}
    sand = float(req["sand_batch_kg"])
    res = opt.run_request(model, desired, int(req["n_recipes"]), out, int(req["reverse_seed"]), progress=progress)
    dfa, dfp = res["lbfgsb"], res["pareto"]
    m3rows = [m3batch.module3_row(str(r["recipe_id"]), r, {t: r.get(f"predicted_{t}") for t in opt.TARGETS}, desired,
                                  {k: r.get(k) for k in ("optimization_converged", "train_supported_discrete_combo",
                                                         "train_nn_p95_support_pass") if k in r})
              for r in dfa.to_dict(orient="records")]
    val = m3batch.overview(m3rows)
    m3batch.table(val).to_csv(out / "Candidate_Recipe_Validation_Passed_Failed.csv", index=False, encoding="utf-8-sig")
    vmap = {v["id"]: v for v in val}
    opt.write_manufacturing_xlsx(out / "All_Recommended_Candidate_Recipes.xlsx", dfa, dfp, sand)
    opt.manufacturing_table(dfa, sand, True).to_csv(out / "All_Recommended_Candidate_Recipes.csv",
                                                               index=False, encoding="utf-8-sig")
    rank = dict(zip(opt.ranked(dfa).recipe_id, opt.ranked(dfa).candidate_rank))
    pareto_ids = set(dfp.recipe_id)
    best = dfp.sort_values(["weighted_normalized_squared_error"]).recipe_id.iloc[0] if len(dfp) else None
    recipes = [{**_recipe_dict(r, desired, sand, pareto_ids, best, vmap[r.recipe_id]), "rank": int(rank[r.recipe_id])}
               for _, r in dfa.iterrows()]
    recipes.sort(key=lambda x: x["rank"])
    att, sm = res["attempts"], res["summary"]
    return {
        "model": model, "model_name": opt.MODEL_NAMES[model], "variant": model,
        "reverse_seed": int(req["reverse_seed"]), "targets": desired, "n_requested": int(req["n_recipes"]),
        "n_returned": len(recipes), "n_pareto": len(dfp), "pareto_ids": sorted(pareto_ids), "pareto_best": best,
        "sand_batch_kg": sand, "recipes": recipes, "profiles": res["profiles"],
        "attempts": att[["start_number", "source_profile", "start_type", "initial_target_loss",
                         "final_target_loss", "accepted", "reason", "selected_for_option_a"]].to_dict(orient="records"),
        "rejections": sm["rejection_counts"], "n_starts": sm["number_of_optimization_starts"],
        "n_converged": sm["optimizer_converged_starts"], "n_pool": sm["valid_candidate_pool"],
        "n_repaired": sm["support_repaired_candidate_starts"],
        "bounds": res["bounds"].to_dict(orient="records"),
        "reverse_initial": res["reverse_initial"], "train_min": sm["Train_target_min"],
        "train_max": sm["Train_target_max"], "train_sd": dict(zip(opt.TARGETS, sm["target_train_stdev"])),
        "nn_thresholds": sm["nearest_neighbor_support_threshold_by_profile"],
        "validation_pass": sum(v["pass"] for v in val), "best_rank_id": recipes[0]["recipe_id"] if recipes else None, "folder": str(out.name),
        "files": sorted(str(p.relative_to(out)).replace("\\", "/") for p in out.rglob("*")
                        if p.is_file() and not p.name.startswith("_")),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "seconds": round(time.time() - t0, 1), "tolerances": {}, "n_all_within": len(recipes),
        "existing_meeting_request": [],
    }
