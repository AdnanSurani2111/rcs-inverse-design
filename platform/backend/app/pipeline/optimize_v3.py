"""AI Inverse Design - single-model paired Forward/Reverse optimisation (Part 11 method).

* Hybrid Ensemble (five joint networks and a ridge regression for bending strength), Large DNN, Wide DNN or
  Basic DNN as Forward model, each with its own Reverse network. Only the selected model is loaded and run.
* Train data ONLY (234 formulations of the corrected dataset) define bounds, discrete
  combinations, nearest-neighbour support and target ranges.
* All four source profiles (Factory, Literature A/B/C) are searched in every request.
* Reverse DNN -> initial recipe; multi-start L-BFGS-B with the matching Forward DNN; quality-gated,
  source-balanced selection; epsilon-binned Pareto subset of the selected recipes.

All models are stored as NumPy weights, so no deep-learning library is needed at run time.
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import pandas as pd

from . import part11_core as p11
from .part11_core import (CONTINUOUS, DISCRETE, FEATURES, FILL, FLAG_OF, FLAGS, FORWARD_CONTINUOUS, PROFILES,
                          RESIN, SAND, TARGETS, DenseSurrogate, EnsembleSurrogate, TrainSupport, active_bounds,
                          choose_source_balanced_qualified, export_six_module4_csvs, forward_transform,
                          module4_objective_table, normalize_recipe, objective_function_definitions,
                          optimize_one, optimizer_objective_components, pareto_front_ranks, pareto_keep,
                          quality_loss, reforward_saved_recipes, require, restore_train_support, result_frame,
                          select_anchor, validity, within_profile_pareto)

MODEL_DIR = Path(__file__).resolve().parents[2] / "models_v4"
MODELS = ("Hybrid", "Large", "Wide", "Basic")
MODEL_NAMES = {"Hybrid": "Hybrid Ensemble", "Large": "Large DNN", "Wide": "Wide DNN", "Basic": "Basic DNN"}
REVERSE_SEEDS = (42, 52, 62, 72, 82)
RECIPE_CHOICES = (10, 20, 30)
DEFAULTS = dict(weights=(1.0, 1.0, 1.0), maxiter=140, min_separation=0.18, nn_support_multiplier=1.0,
                regularization=0.002, support_penalty=80.0, max_target_sd_error=1.0, pareto_epsilon=0.05)
R2_MIN = 0.88


class OptimizationError(RuntimeError):
    pass


class Scaler:
    """Numerically identical stand-in for a fitted sklearn StandardScaler (mean_ / scale_)."""

    def __init__(self, d: dict):
        self.mean_ = np.asarray(d["mean"], dtype=np.float64)
        self.scale_ = np.asarray(d["scale"], dtype=np.float64)
        self.feature_names_in_ = np.asarray(d.get("features") or [], dtype=object)
        self.n_features_in_ = len(self.mean_)
        self.with_mean = self.with_std = True


# ------------------------------------------------------------------ loading
_cache: dict = {}


def train_only() -> pd.DataFrame:
    if "train" not in _cache:
        t = pd.read_csv(MODEL_DIR / "train_only.csv", dtype={"formulation_id": str})
        require(len(t) == 234 and t.formulation_id.is_unique, "Train data must hold exactly 234 unique formulations.")
        require(t[list(RESIN)].sum(axis=1).eq(1).all() and t[list(SAND)].sum(axis=1).eq(1).all(),
                "Train one-hot columns are invalid.")
        require(np.allclose(t.organic_content_pct, t.resin_pct * (1 + t.hexa_pct_of_resin / 100), atol=1e-5),
                "Train organic-content equation changed.")
        for c, v in FILL.items():
            m = t[FLAG_OF[c]].eq(1)
            require(np.allclose(t.loc[m, c].to_numpy(float), v, rtol=0, atol=1e-7), f"{c}: Train fill value changed.")
        _cache["train"] = t
    return _cache["train"]


def target_ranges() -> dict:
    t = train_only()
    return {k: (float(t[k].min()), float(t[k].max())) for k in TARGETS}


def forward_surrogate(model: str) -> DenseSurrogate:
    key = ("fwd", model)
    if key not in _cache:
        require(model in MODELS, f"Unknown model {model}.")
        d = MODEL_DIR / model
        pj = json.loads((d / "forward_preprocessor.json").read_text(encoding="utf-8"))
        require(pj.get("preprocessing_policy") == p11.POLICY, "Forward preprocessing policy mismatch.")
        require(pj.get("input_features") == list(FEATURES) and pj.get("continuous_inputs") == list(FORWARD_CONTINUOUS),
                "Forward feature order mismatch.")
        prep = dict(pj)
        prep["input_scaler"] = Scaler(pj["input_scaler"])
        prep["target_scaler"] = Scaler(pj["target_scaler"])
        if model == "Hybrid":
            w = np.load(d / "hybrid_weights.npz")
            members = [DenseSurrogate([(w[f"m{u}_W{i}"], w[f"m{u}_b{i}"], "relu" if i < 2 else "linear")
                                       for i in range(3)], prep) for u in range(int(w["n_members"][0]))]
            ridge = {k: w["ridge_" + k] for k in ("m", "s", "k", "coef", "weight")} | {"icpt": float(w["ridge_icpt"][0])}
            _cache[key] = EnsembleSurrogate(members, prep, ridge)
            return _cache[key]
        w = np.load(d / "forward_weights.npz")
        layers = [(w[f"W{i}"].astype(np.float64), w[f"b{i}"].astype(np.float64), str(w[f"act{i}"][0]))
                  for i in range(int(w["n_layers"][0]))]
        require(layers[0][0].shape[0] == p11.NF and layers[-1][0].shape[1] == 3, "Forward network has the wrong size.")
        _cache[key] = DenseSurrogate(layers=layers, preprocessor=prep)
    return _cache[key]


class ReverseNet:
    """14-head Reverse DNN (shared Dense trunk + heads), evaluated in float32 like Keras."""

    def __init__(self, model: str, seed: int):
        d = MODEL_DIR / model
        w = np.load(d / f"reverse_seed_{seed}.npz")
        self.shared = [(w[f"shared{i}_W"].astype(np.float32), w[f"shared{i}_b"].astype(np.float32))
                       for i in range(int(w["n_shared"][0]))]
        self.heads = {str(h): (w[f"head_{h}_W"].astype(np.float32), w[f"head_{h}_b"].astype(np.float32),
                               str(w[f"head_{h}_act"][0])) for h in w["heads"]}
        pj = json.loads((d / f"reverse_preprocessor_seed_{seed}.json").read_text(encoding="utf-8"))
        require(pj.get("forward_feature_order") == list(FEATURES), "Reverse feature order mismatch.")
        require(pj.get("property_inputs") == list(TARGETS), "Reverse property input order mismatch.")
        require({k: tuple(v) for k, v in pj["valid_source_profiles"].items()} == PROFILES, "Reverse profiles changed.")
        require(pj.get("filled_source_encodings") == FILL, "Reverse fill encodings changed.")
        require(int(pj.get("seed", -1)) == seed, "Reverse checkpoint seed differs.")
        self.prep = dict(pj)
        self.prep["property_input_scaler"] = Scaler(pj["property_input_scaler"])
        self.prep["continuous_output_scalers"] = {c: Scaler(s) for c, s in pj["continuous_output_scalers"].items()}
        require(set(self.prep["continuous_output_scalers"]) == set(CONTINUOUS), "Reverse head scalers changed.")

    def predict(self, x: np.ndarray) -> dict:
        h = np.asarray(x, np.float32)
        for W, b in self.shared:
            h = np.maximum(h @ W + b, 0)
        out = {}
        for name, (W, b, act) in self.heads.items():
            z = h @ W + b
            if act == "sigmoid":
                z = 1 / (1 + np.exp(-z))
            elif act == "softmax":
                z = np.exp(z - z.max(axis=1, keepdims=True))
                z = z / z.sum(axis=1, keepdims=True)
            out[name] = z.astype(np.float32)
        return out


def reverse_initial(net: ReverseNet, requested) -> tuple[dict, dict]:
    """Same decoding as Part 11 reverse_initial()."""
    prep = net.prep
    x = p11.saved_scaler_transform(prep["property_input_scaler"], np.array(requested, float).reshape(1, 3))
    outputs = net.predict(x.astype("float32"))
    expected = {"cont_" + c for c in CONTINUOUS} | {"has_additive", "resin_family", "sand_family", "mixing_capacity",
                                                     "mixing_stages", "source_profile"}
    require(set(outputs) == expected, "Wrong Reverse heads.")
    numeric = {c: float(p11.saved_scaler_inverse(prep["continuous_output_scalers"][c],
                                                 np.asarray(outputs["cont_" + c], float).reshape(1, 1))[0, 0])
               for c in CONTINUOUS}
    chosen = {
        "has_additive": int(float(outputs["has_additive"].reshape(-1)[0]) >= .5),
        "resin": int(outputs["resin_family"].reshape(1, 4).argmax(axis=1)[0]),
        "sand": int(outputs["sand_family"].reshape(1, 4).argmax(axis=1)[0]),
        "mixing_capacity_kg": float(np.array([450., 500.])[np.argmax(outputs["mixing_capacity"])]),
        "stca_mixing_stages": int(np.array([1, 2])[np.argmax(outputs["mixing_stages"])]),
        "profile": list(PROFILES)[int(np.argmax(outputs["source_profile"]))],
    }
    return numeric, chosen


# ------------------------------------------------------------------ model performance
def performance() -> dict:
    """Saved Forward test-set R2 per model (Final Output 3) and the recommended model."""
    if "perf" in _cache:
        return _cache["perf"]
    rows = []
    for m in MODELS:
        mp = pd.read_csv(MODEL_DIR / m / "Tables" / "model_performance.csv")
        allsrc = mp[mp.source.astype(str).str.upper().eq("ALL")]
        per = {}
        for split in ("train", "validation", "test"):
            sub = allsrc[allsrc.split.eq(split)]
            per[split] = {r.target: {"r2": float(r.r2), "rmse": float(r.rmse), "mae": float(r.mae), "n": int(r.n_samples)}
                          for r in sub.itertuples()}
        test = per["test"]
        avg = float(np.mean([test[t]["r2"] for t in TARGETS]))
        cfg = json.loads((MODEL_DIR / m / "forward_model_config.json").read_text(encoding="utf-8"))
        arch = cfg.get("architecture", {})
        rows.append({"model": m, "name": MODEL_NAMES[m], "avg_test_r2": avg,
                     "qualifies": all(test[t]["r2"] >= R2_MIN for t in TARGETS),
                     "per_split": per, "hidden_layers": arch.get("hidden_layers") or arch.get("hidden_units"),
                     "architecture": arch})
    # The recommendation rests on ten repeats of five-fold cross-validation over all 391 formulations.
    cv = pd.read_csv(MODEL_DIR / "cross_validation.csv")
    cv = cv[cv.protocol.eq("cv")].set_index("model")
    key = {"Hybrid": "Hybrid ensemble", "Large": "Large network", "Wide": "Wide network", "Basic": "Basic network"}
    short = dict(zip(TARGETS, ("BS", "LOI", "GFN")))
    for r in rows:
        c = cv.loc[key[r["model"]]]
        r["cv"] = {t: {"r2": float(c["r2_" + k]), "rmse": float(c["rmse_" + k]), "mae": float(c["mae_" + k])}
                   for t, k in short.items()}
        r["avg_cv_r2"] = float(c["r2_mean"])
        r["qualifies"] = r["qualifies"] and r["avg_cv_r2"] >= R2_MIN
    ok = [r for r in rows if r["qualifies"]]
    best = max(ok, key=lambda r: r["avg_cv_r2"])["model"] if ok else None
    others = [{"model": m, "avg_cv_r2": float(cv.loc[k, "r2_mean"]),
               "cv": {t: {"r2": float(cv.loc[k, "r2_" + q]), "rmse": float(cv.loc[k, "rmse_" + q]),
                          "mae": float(cv.loc[k, "mae_" + q])} for t, q in short.items()}}
              for m, k in (("Gradient Boosting", "GB"), ("Random Forest", "RF"), ("Support Vector Regression", "SVR"),
                           ("Ridge Regression", "Ridge"), ("Nearest Neighbors", "KNN"))]
    _cache["perf"] = {"rows": rows, "best": best, "r2_min": R2_MIN, "others": others}
    return _cache["perf"]


# ------------------------------------------------------------------ main request
def run_request(model: str, desired_props: dict, n_recipes: int, out_dir: Path, reverse_seed: int = 42,
                progress: Optional[Callable[[float, str], None]] = None, **overrides) -> dict:
    """Part 11 main() for ONE model pair. Writes every output file into ``out_dir``."""
    cfg = {**DEFAULTS, **overrides}
    require(model in MODELS, f"Model must be one of {MODELS}.")
    require(n_recipes in RECIPE_CHOICES, f"Number of recipes must be one of {RECIPE_CHOICES}.")
    require(reverse_seed in REVERSE_SEEDS, f"Reverse seed must be one of {REVERSE_SEEDS}.")
    train = train_only()
    rng_t = target_ranges()
    desired = np.array([float(desired_props[t]) for t in TARGETS], float)
    for t, v in zip(TARGETS, desired):
        lo, hi = rng_t[t]
        require(math.isfinite(v) and lo <= v <= hi, f"{t} = {v:g} is outside the training range [{lo:g}, {hi:g}].")
    target_min = train[list(TARGETS)].min().to_numpy(float)
    target_max = train[list(TARGETS)].max().to_numpy(float)
    say = progress or (lambda f, m: None)
    say(0.01, f"Loading {MODEL_NAMES[model]} (Forward + Reverse, seed {reverse_seed}) ...")
    surrogate = forward_surrogate(model)
    fprep = surrogate.preprocessor
    rnet = ReverseNet(model, reverse_seed)
    numeric, preferred = reverse_initial(rnet, desired)
    weights = np.array(cfg["weights"], float)
    tstd = np.asarray(fprep["target_scaler"].scale_, float)
    max_starts = 10 * n_recipes + 60
    rng = np.random.default_rng(20261110 + reverse_seed)
    candidates, rejections, attempts, seen_pools, profile_states = [], {}, [], [], {}
    successes = repaired_count = 0
    for profile_number, (profile, flag_triplet) in enumerate(PROFILES.items()):
        profile_train = train.loc[np.all(train[list(FLAGS)].to_numpy(int) == np.array(flag_triplet), axis=1)
                                  ].reset_index(drop=True)
        local_starts = max_starts // len(PROFILES) + (profile_number < max_starts % len(PROFILES))
        require(len(profile_train) >= 3, f"{profile}: only {len(profile_train)} Train rows.")
        support = TrainSupport(profile_train, fprep, cfg["nn_support_multiplier"])
        anchor = select_anchor(profile_train, preferred)
        base = normalize_recipe({c: anchor[c] for c in FEATURES}, profile)
        base["source_profile"] = profile
        base_bounds = active_bounds(profile_train, base)
        xrev = {c: float(np.clip(numeric[c], *base_bounds[c])) for c in base_bounds}
        anchor_groups = profile_train.drop_duplicates(subset=list(DISCRETE)).reset_index(drop=True)
        profile_states[profile] = {"train": profile_train, "support": support, "anchor": anchor, "base": base,
                                   "base_bounds": base_bounds, "xrev": xrev, "starts": local_starts,
                                   "candidate_count": 0, "converged_starts": 0, "support_repaired_starts": 0,
                                   "skipped_reason": None}
        for local_attempt in range(local_starts):
            global_attempt = len(attempts) + 1
            if global_attempt % 5 == 1:
                say(0.03 + 0.9 * global_attempt / max_starts,
                    f"Optimising {profile.replace('_', ' ')} start {local_attempt + 1}/{local_starts} "
                    f"(overall {global_attempt}/{max_starts})")
            if local_attempt == 0:
                anch, origin = anchor, "reverse_initial"
            elif local_attempt <= len(anchor_groups):
                anch, origin = anchor_groups.iloc[local_attempt - 1], "train_supported_discrete_anchor"
            else:
                anch, origin = profile_train.iloc[int(rng.integers(len(profile_train)))], "train_anchored_multistart"
            row = normalize_recipe({c: anch[c] for c in FEATURES}, profile)
            row["source_profile"] = profile
            bounds = active_bounds(profile_train, row)
            for c, (lo, hi) in bounds.items():
                rev = float(np.clip(numeric[c], lo, hi))
                tr = float(row[c])
                if local_attempt == 0:
                    val = rev
                elif local_attempt % 4 == 0:
                    val = tr
                elif local_attempt % 4 == 1:
                    val = 0.8 * rev + 0.2 * tr
                elif local_attempt % 4 == 2:
                    val = 0.25 * rev + 0.75 * tr
                else:
                    val = tr + rng.normal(0, 0.12 * (hi - lo))
                row[c] = float(np.clip(val, lo, hi))
            row = normalize_recipe(row, profile)
            start_pred = surrogate.infer([row[c] for c in FEATURES])
            diagnostic = {"start_number": global_attempt, "source_profile": profile, "source_flags": str(flag_triplet),
                          "local_start_number": local_attempt + 1, "start_type": origin,
                          "initial_target_loss": quality_loss(start_pred, desired, tstd, weights)}
            try:
                opt, pred, score, converged = optimize_one(row, profile, bounds, surrogate, desired, tstd, weights,
                                                           cfg["regularization"], cfg["maxiter"], support,
                                                           cfg["support_penalty"])
                successes += int(converged)
                profile_states[profile]["converged_starts"] += int(converged)
                original_score = score
                raw_components = optimizer_objective_components(opt, row, bounds, support, surrogate, desired, tstd,
                                                                weights, cfg["regularization"], cfg["support_penalty"],
                                                                predicted=pred)
                opt, repaired_fraction, projected = restore_train_support(opt, {c: anch[c] for c in FEATURES},
                                                                          profile, support)
                repaired_count += int(projected)
                profile_states[profile]["support_repaired_starts"] += int(projected)
                if projected:
                    pred = surrogate.infer([opt[c] for c in FEATURES])
                    score = quality_loss(pred, desired, tstd, weights)
                ok, why, dist = validity(opt, profile, profile_train, support, bounds)
                final_components = optimizer_objective_components(opt, row, bounds, support, surrogate, desired, tstd,
                                                                  weights, cfg["regularization"],
                                                                  cfg["support_penalty"], predicted=pred)
                require(np.isclose(final_components["objective_target_matching_weighted_squared"], score,
                                   rtol=1e-8, atol=1e-8), "Objective decomposition differs from target score.")
            except Exception as exc:  # noqa: BLE001 - recorded per start exactly like Part 11
                why = "exception_" + type(exc).__name__
                diagnostic.update({"raw_optimizer_target_loss": np.nan, "final_target_loss": np.nan,
                                   "support_repaired": False, "accepted": False, "reason": why})
                attempts.append(diagnostic)
                rejections[why] = rejections.get(why, 0) + 1
                continue
            diagnostic.update({"raw_optimizer_target_loss": original_score, "final_target_loss": score,
                               "support_repaired": projected,
                               "objective_l_bfgs_b_total_raw": raw_components["objective_l_bfgs_b_total"],
                               "objective_l_bfgs_b_total_after_repair": final_components["objective_l_bfgs_b_total"]})
            if not ok:
                diagnostic.update({"accepted": False, "reason": why})
                attempts.append(diagnostic)
                rejections[why] = rejections.get(why, 0) + 1
                continue
            new = np.array([opt[c] for c in FEATURES], float)
            new_scaled = forward_transform(new.reshape(1, p11.NF), fprep).ravel().astype(float)
            if seen_pools and min(np.linalg.norm(new_scaled - v) for v in seen_pools) < 0.005:
                diagnostic.update({"accepted": False, "reason": "near_duplicate_pool"})
                attempts.append(diagnostic)
                rejections["near_duplicate_pool"] = rejections.get("near_duplicate_pool", 0) + 1
                continue
            seen_pools.append(new_scaled)
            diagnostic.update({"accepted": True, "reason": "pass"})
            attempts.append(diagnostic)
            profile_states[profile]["candidate_count"] += 1
            candidates.append({"row": opt, "source_profile": profile, "support": support, "y": pred, "score": score,
                               "distance": dist, "converged": converged, "attempt": global_attempt, "origin": origin,
                               "support_projected": projected, "support_repair_fraction": repaired_fraction,
                               "raw_l_bfgs_b_score": original_score, "scaled": new_scaled,
                               "objective_components": final_components, "raw_objective_components": raw_components})
    if not candidates:
        raise OptimizationError("No training-supported recipe was found for any source profile. "
                                "Try target values closer to the middle of the training range.")
    say(0.94, "Selecting source-balanced, quality-checked recipes and the Pareto subset ...")
    candidates.sort(key=lambda r: (r["score"], r["distance"]))
    selected, selection_stats = choose_source_balanced_qualified(
        candidates, desired, tstd, n_recipes, cfg["min_separation"], cfg["max_target_sd_error"], target_min,
        target_max, require_converged=True)
    if not selected:
        raise OptimizationError(
            "No recipe reached every requested property within 1 training standard deviation. "
            "Try a different combination of targets (the requested combination may not exist in the training data).")
    rows = []
    for j, item in enumerate(selected, 1):
        r, p, profile = item["row"], item["y"], item["source_profile"]
        entry = {"recipe_id": f"{model.upper()}_LBFGSB_{j:03d}", "model_type": model, "forward_model": model,
                 "reverse_model": model, "reverse_seed": reverse_seed, "source_profile": profile,
                 "source_encoding_not_measured": True, "experimentally_validated": False,
                 "train_supported_discrete_combo": True, "train_nn_p95_support_pass": True,
                 "train_nn_distance_standardized": item["distance"],
                 "train_nn_p95_threshold": item["support"].threshold,
                 "optimization_converged": item["converged"],
                 "train_support_projection_applied": item["support_projected"],
                 "support_repair_fraction": item["support_repair_fraction"],
                 "raw_optimizer_weighted_squared_error": item["raw_l_bfgs_b_score"],
                 "start_number": item["attempt"], "start_type": item["origin"],
                 "weighted_normalized_squared_error": item["score"],
                 "max_property_train_sd_error": item["max_property_train_sd_error"],
                 "quality_gate_limit_train_sd": cfg["max_target_sd_error"],
                 "passes_predicted_train_range": item["passes_predicted_train_range"],
                 "passes_per_property_quality_gate": item["passes_per_property_quality_gate"],
                 "passes_convergence_gate": item["passes_convergence_gate"],
                 "objective_l_bfgs_b_total_before_support_repair":
                     item["raw_objective_components"]["objective_l_bfgs_b_total"],
                 **item["objective_components"], **{c: float(r[c]) for c in FEATURES}}
        for z, t in enumerate(TARGETS):
            entry["predicted_" + t] = float(p[z])
            entry["error_" + t] = float(p[z] - desired[z])
            entry["abs_normalized_" + t] = float(abs(p[z] - desired[z]) / tstd[z])
        rows.append(entry)
    eps = cfg["pareto_epsilon"]
    pareto = pareto_keep(rows, eps)
    local_pareto = within_profile_pareto(rows, eps)
    for entry, rank in zip(rows, pareto_front_ranks(rows, eps)):
        entry["pareto_front_rank_global"] = int(rank)
        entry["pareto_global_front_1"] = bool(rank == 1)
        entry["pareto_dominated_alternative"] = bool(rank > 1)
        entry["pareto_within_source_front_1"] = entry["recipe_id"] in {r["recipe_id"] for r in local_pareto}
    alternatives = sorted([r for r in rows if r["pareto_front_rank_global"] > 1],
                          key=lambda x: (x["pareto_front_rank_global"], x["weighted_normalized_squared_error"]))
    by_id = {r["recipe_id"]: r for r in rows}
    pareto = [by_id[r["recipe_id"]] for r in pareto]
    local_pareto = [by_id[r["recipe_id"]] for r in local_pareto]
    say(0.97, "Re-checking every recipe with the Forward model and writing the output files ...")
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    dfa, dfp = result_frame(rows, desired), result_frame(pareto, desired)
    dflocal = result_frame(local_pareto, desired)
    dfalt = result_frame(alternatives, desired) if alternatives else dfa.iloc[:0].copy()
    require(dfa["passes_predicted_train_range"].eq(True).all(), "Predicted property outside Train range.")
    require(dfa["passes_per_property_quality_gate"].eq(True).all(), "Quality gate violated.")
    require(dfa["optimization_converged"].eq(True).all(), "Non-converged recipe reached the output.")
    fa = reforward_saved_recipes(dfa, surrogate, "L-BFGS-B")
    fp = reforward_saved_recipes(dfp, surrogate, "Pareto")
    for df, fw in ((dfa, fa), (dfp, fp)):
        for k, t in enumerate(TARGETS):
            df["forward_recheck_" + t] = fw[:, k]
    six = export_six_module4_csvs(folder, dfa, dfp, tstd, weights)
    dfa.to_csv(folder / "L_BFGS_B_Recipes.csv", index=False)
    dfp.to_csv(folder / "Pareto_Recipes.csv", index=False)
    dflocal.to_csv(folder / "Pareto_Within_Profile_Recipes.csv", index=False)
    dfa.sort_values(["pareto_front_rank_global", "weighted_normalized_squared_error"]).to_csv(
        folder / "Pareto_All_Front_Rankings.csv", index=False)
    dfalt.to_csv(folder / "Pareto_Dominated_Ranked_Alternatives.csv", index=False)
    m4a = module4_objective_table(dfa, tstd, weights, target_min, target_max)
    m4a.to_csv(folder / "Module4_LBFGSB_Objective_Function.csv", index=False)
    module4_objective_table(dfp, tstd, weights, target_min, target_max).to_csv(
        folder / "Module4_Pareto_Objective_Function.csv", index=False)
    module4_objective_table(dflocal, tstd, weights, target_min, target_max).to_csv(
        folder / "Module4_Pareto_Within_Source_Objectives.csv", index=False)
    m4a.sort_values(["pareto_front_rank_global", "weighted_normalized_squared_error"]).to_csv(
        folder / "Module4_Pareto_All_Front_Ranks_Objectives.csv", index=False)
    (module4_objective_table(dfalt, tstd, weights, target_min, target_max) if len(dfalt) else m4a.iloc[:0]).to_csv(
        folder / "Module4_Pareto_Ranked_Alternatives_Objectives.csv", index=False)
    objective_function_definitions(weights, tstd, target_min, target_max, eps, cfg["regularization"],
                                   cfg["support_penalty"], cfg["max_target_sd_error"]).to_csv(
        folder / "Module4_Objective_Function_Definitions.csv", index=False)
    comp = dfa[["recipe_id", "source_profile", "max_property_train_sd_error", "weighted_normalized_squared_error",
                *["predicted_" + t for t in TARGETS], *["abs_normalized_" + t for t in TARGETS]]].copy()
    comp["pareto_selected"] = comp.recipe_id.isin(dfp.recipe_id)
    comp["within_profile_pareto_selected"] = comp.recipe_id.isin(dflocal.recipe_id)
    comp.to_csv(folder / "Recommendation_Comparison.csv", index=False)
    bounds_report, initials, raw_initial_rows = [], [], []
    for profile, ps in profile_states.items():
        ptr, base, xrev = ps["train"], ps["base"], ps["xrev"]
        for additive_state in (0, 1):
            supporting = ptr.loc[ptr.has_additive.eq(additive_state)]
            if supporting.empty:
                continue
            example = dict(base)
            example["has_additive"] = additive_state
            if additive_state == 1:
                example["additive_pct_of_resin"] = float(supporting.iloc[0]["additive_pct_of_resin"])
            for c, (lo, hi) in active_bounds(ptr, example).items():
                bounds_report.append({"source_profile": profile, "has_additive": additive_state, "feature": c,
                                      "train_profile_min": lo, "train_profile_max": hi})
        initial = dict(base)
        initial.update(xrev)
        initial = normalize_recipe(initial, profile)
        initials.append({"reverse_predicted_source_profile": preferred["profile"],
                         "optimization_source_profile": profile, "joint_discrete_anchor_from_train": True,
                         **{c: initial[c] for c in FEATURES}})
        for c in CONTINUOUS:
            raw_initial_rows.append({"source_profile": profile, "feature": c,
                                     "reverse_raw_predicted": float(numeric[c]),
                                     "initial_clipped_to_train_profile": xrev.get(c, np.nan),
                                     "source_missing_flag": FLAG_OF.get(c, ""),
                                     "source_filled_encoding": FILL.get(c, np.nan)})
    pd.DataFrame(bounds_report).to_csv(folder / "Train_Only_Optimization_Bounds.csv", index=False)
    pd.DataFrame(initials).to_csv(folder / "Reverse_Initial_Recipe.csv", index=False)
    pd.DataFrame(raw_initial_rows).to_csv(folder / "Reverse_Initial_Predictions.csv", index=False)
    profile_report = []
    for profile in PROFILES:
        ps = profile_states[profile]
        profile_report.append({"source_profile": profile, **dict(zip(FLAGS, PROFILES[profile])),
                               "train_rows": len(ps["train"]), "starts_run": ps["starts"],
                               "candidate_pool_count": ps["candidate_count"],
                               "selected_l_bfgs_b_count": sum(r["source_profile"] == profile for r in rows),
                               "pareto_selected_count": sum(r["source_profile"] == profile for r in pareto),
                               "within_profile_pareto_count": sum(r["source_profile"] == profile for r in local_pareto),
                               **selection_stats[profile], "quality_gate_limit_train_sd": cfg["max_target_sd_error"],
                               "skipped_reason": ""})
    pd.DataFrame(profile_report).to_csv(folder / "Profile_Search_Summary.csv", index=False)
    pd.DataFrame(profile_report).to_csv(folder / "Profile_Quality_Summary.csv", index=False)
    qual = {it["attempt"]: it for it in candidates}
    sel_starts = {it["attempt"] for it in selected}
    for a in attempts:
        it = qual.get(a["start_number"])
        a["quality_gate_pass"] = bool(it and it["passes_target_quality_gate"])
        a["predicted_train_range_pass"] = bool(it and it["passes_predicted_train_range"])
        a["convergence_quality_pass"] = bool(it and it["passes_convergence_gate"])
        a["selected_for_option_a"] = a["start_number"] in sel_starts
    diag = pd.DataFrame(attempts)
    diag.to_csv(folder / "Optimization_Attempt_Diagnostics.csv", index=False)
    report = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "run": "Single model-paired L-BFGS-B followed by subset-only Pareto",
        "module4_6_csv_folder": "Module4_6_CSVs", "module4_6_csv_files": sorted(p.name for p in six.glob("*.csv")),
        "model_type": model, "model_name": MODEL_NAMES[model], "matching_forward_model": model,
        "matching_reverse_model": model, "reverse_seed": reverse_seed, "flag_profile": "ALL_SUPPORTED",
        "flags_by_profile": {k: list(v) for k, v in PROFILES.items()},
        "requested_desired_properties": dict(zip(TARGETS, map(float, desired))),
        "requested_recipe_count": n_recipes, "created_l_bfgs_b_recipe_count": len(rows),
        "created_pareto_recipe_count": len(pareto), "created_within_profile_pareto_recipe_count": len(local_pareto),
        "pareto_dominated_ranks_available": sorted({int(x["pareto_front_rank_global"]) for x in rows}),
        "Train_target_min": dict(zip(TARGETS, map(float, target_min))),
        "Train_target_max": dict(zip(TARGETS, map(float, target_max))),
        "max_target_sd_error_each_property": cfg["max_target_sd_error"],
        "number_of_optimization_starts": max_starts, "valid_candidate_pool": len(candidates),
        "optimizer_converged_starts": successes, "support_repaired_candidate_starts": repaired_count,
        "rejection_counts": rejections, "train_rows_used": int(len(train)),
        "profile_train_rows": {p: int(len(ps["train"])) for p, ps in profile_states.items()},
        "calibration_rows_used": 0, "validation_rows_used": 0, "test_rows_used": 0,
        "reverse_predicted_source_profile": preferred["profile"],
        "weights": list(map(float, weights)), "target_train_stdev": list(map(float, tstd)),
        "pareto_epsilon_train_sd": eps, "min_recipe_separation_standardized": cfg["min_separation"],
        "nearest_neighbor_support_threshold_by_profile": {p: float(ps["support"].threshold)
                                                          for p, ps in profile_states.items()},
        "warning": "These are model-predicted formulations, NOT laboratory-verified recipes.",
    }
    (folder / "Request_Summary.json").write_text(json.dumps(report, indent=2, default=p11.json_value),
                                                 encoding="utf-8")
    say(1.0, "Done")
    return {"summary": report, "lbfgsb": dfa, "pareto": dfp, "within_profile": dflocal, "profiles": profile_report,
            "attempts": diag, "bounds": pd.DataFrame(bounds_report), "folder": folder,
            "reverse_initial": {"numeric": numeric, "preferred": preferred}}


# ------------------------------------------------------------------ candidate-recipe workbook / CSV
# One table for every exported candidate-recipe file. Section A = Composition, B = Process,
# C = Properties. Names are the complete names of frontend/src/labels.ts (app/core/labels.py).
from ..core import labels as L  # noqa: E402

SECTION_NAMES = {"ID": "Candidate Recipe", "A": "A · Composition", "B": "B · Process", "C": "C · Properties"}


def family_name(row, cols) -> str:
    vals = [float(row[c]) for c in cols]
    return cols[int(np.argmax(vals))].split("_family_", 1)[1]


def ranked(df: pd.DataFrame) -> pd.DataFrame:
    """Rank 1 = best: Pareto front first, then the smallest weighted normalised error."""
    out = df.sort_values(["pareto_front_rank_global", "weighted_normalized_squared_error"]).reset_index(drop=True)
    out.insert(0, "candidate_rank", np.arange(1, len(out) + 1))
    return out


def _columns():
    """(section, header, value(row, sand_kg), excel formula(col-letter map, row number) or None, number format)."""
    resin_kg = lambda r, s: s * r.resin_pct / 100  # noqa: E731
    cols = [
        ("ID", L.RANK, lambda r, s: int(r.candidate_rank), None, "0"),
        ("ID", L.CANDIDATE_ID, lambda r, s: r.recipe_id, None, None),
        ("ID", "Source Profile", lambda r, s: L.PROFILE_NAMES.get(r.source_profile, r.source_profile), None, None),
        ("ID", "Pareto Front Rank", lambda r, s: int(r.pareto_front_rank_global), None, "0"),
        ("A", "Sand Family", lambda r, s: L.SAND_NAMES.get(family_name(r, SAND), family_name(r, SAND)), None, None),
        ("A", "Sand Batch [kg]", lambda r, s: float(s), None, "0.##"),
        ("A", "Resin Family", lambda r, s: L.RESIN_NAMES.get(family_name(r, RESIN), family_name(r, RESIN)), None, None),
        ("A", L.label("resin_pct"), lambda r, s: r.resin_pct, None, "0.0000"),
        ("A", "Resin [kg]", resin_kg, lambda c, n: f"={c['Sand Batch [kg]']}{n}*{c[L.label('resin_pct')]}{n}/100",
         "0.0000"),
        ("A", L.label("hexa_pct_of_resin"), lambda r, s: r.hexa_pct_of_resin, None, "0.0000"),
        ("A", "Hexamine Curing Agent (Hexa) [kg]", lambda r, s: resin_kg(r, s) * r.hexa_pct_of_resin / 100,
         lambda c, n: f"={c['Resin [kg]']}{n}*{c[L.label('hexa_pct_of_resin')]}{n}/100", "0.0000"),
        ("A", L.label("organic_content_pct"), lambda r, s: r.resin_pct * (1 + r.hexa_pct_of_resin / 100),
         lambda c, n: f"={c[L.label('resin_pct')]}{n}*(1+{c[L.label('hexa_pct_of_resin')]}{n}/100)", "0.0000"),
        ("A", L.label("additive_pct_of_resin"), lambda r, s: r.additive_pct_of_resin, None, "0.0000"),
        ("A", "Additive [kg]", lambda r, s: resin_kg(r, s) * r.additive_pct_of_resin / 100,
         lambda c, n: f"={c['Resin [kg]']}{n}*{c[L.label('additive_pct_of_resin')]}{n}/100", "0.0000"),
        ("A", L.label("ca_stearate_pct"), lambda r, s: r.ca_stearate_pct, None, "0.0000"),
        ("A", L.label("raw_sand_gfn"), lambda r, s: r.raw_sand_gfn if r.raw_sand_gfn_missing < .5 else "not stated", None, "0.0"),
        ("A", L.label("sand_sphericity"), lambda r, s: r.sand_sphericity, None, "0.00"),
        ("A", L.label("novolac_share"), lambda r, s: r.novolac_share, None, "0.00"),
        ("A", "Additive Type", lambda r, s: L.additive_type(r), None, None),
    ]
    for k in ("coating_temp_C", "mixing_capacity_kg", "cooling_water_pct", "total_liquid_pct",
              "stca_mixing_time_s", "stca_mixing_stages"):
        cols.append(("B", L.label(k), (lambda k: lambda r, s: (int(r[k]) if k == "stca_mixing_stages" else r[k]))(k),
                     None, "0" if k == "stca_mixing_stages" else "0.0000"))
    for t in TARGETS:
        unit = L.PROPS[t][2]
        u = f" [{unit}]" if unit != "dimensionless" else ""
        des, pre = f"Desired {L.name_of(t)}{u}", f"Predicted {L.name_of(t)}{u}"
        cols += [("C", des, (lambda t: lambda r, s: r[f"desired_{t}"])(t), None, "0.0000"),
                 ("C", pre, (lambda t: lambda r, s: r[f"forward_recheck_{t}"])(t), None, "0.0000"),
                 ("C", f"Difference {L.name_of(t)}{u}",
                  (lambda t: lambda r, s: abs(r[f"forward_recheck_{t}"] - r[f"desired_{t}"]))(t),
                  (lambda des, pre: lambda c, n: f"=ABS({c[pre]}{n}-{c[des]}{n})")(des, pre), "0.0000")]
    return cols


def manufacturing_table(df: pd.DataFrame, sand_batch_kg: float = 100.0, sections: bool = False,
                        validation: dict | None = None) -> pd.DataFrame:
    """All candidate recipes, ranked; Composition / Process / Properties in one table.

    ``sections=True`` prefixes every header with its section (used for CSV files, which cannot
    carry colours). ``validation`` maps Candidate Recipe ID → "Passed" / "Failed"."""
    df = ranked(df) if "candidate_rank" not in df else df
    cols = _columns()
    rows = []
    for _, r in df.iterrows():
        row = {}
        for sec, h, fn, _, _ in cols:
            row[f"{SECTION_NAMES[sec]} | {h}" if sections and sec != "ID" else h] = fn(r, sand_batch_kg)
            if h == "Pareto Front Rank" and validation is not None:
                row["Validation (Module 3 software check)"] = validation.get(r.recipe_id, "")
        rows.append(row)
    return pd.DataFrame(rows)


def write_manufacturing_xlsx(path: Path, dfa: pd.DataFrame, dfp: pd.DataFrame, sand_batch_kg: float = 100.0,
                             validation: dict | None = None) -> Path:
    """Workbook "All Recommended Candidate Recipes": one ranked sheet with colour-separated sections."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    thin = Side(style="thin", color="D8E0EB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    head = {"ID": "334155", "A": "1E5F69", "B": "7C513A", "C": "5B497E"}
    sub = {"ID": "E2E8F0", "A": "DDF0F0", "B": "F4E6DB", "C": "EDE7F6"}
    body = {"ID": ("FFFFFF", "F5F8FB"), "A": ("F2FAFA", "E8F5F5"), "B": ("FBF5F0", "F6ECE4"),
            "C": ("F8F5FC", "F1ECF8")}
    pass_fill = {"Passed": ("DCFCE7", "166534"), "Failed": ("FEE2E2", "991B1B")}
    cols = _columns()
    if validation is not None:
        cols.insert(4, ("ID", "Validation (Module 3 software check)",
                        lambda r, s: validation.get(r.recipe_id, ""), None, None))
    for k, (frame, title) in enumerate(((dfa, "All Candidate Recipes"), (dfp, "Pareto Candidate Recipes"))):
        frame = ranked(frame)
        ws = wb.active if k == 0 else wb.create_sheet()
        ws.title = title
        ws.sheet_view.showGridLines = False
        letters = {h: get_column_letter(j) for j, (_, h, _, _, _) in enumerate(cols, 1)}
        last = get_column_letter(len(cols))
        ws.merge_cells(f"A1:{last}1")
        ws["A1"] = f"ALL RECOMMENDED CANDIDATE RECIPES  |  {title.upper()}  |  {len(frame)} CANDIDATE RECIPES"
        ws["A1"].font = Font(bold=True, size=15, color="FFFFFF")
        ws["A1"].fill = PatternFill("solid", fgColor="263750")
        ws.row_dimensions[1].height = 35
        ws.merge_cells(f"A2:{last}2")
        ws["A2"] = (f"Sand batch: {sand_batch_kg:g} kg  |  Rank 1 = best (Pareto front first, then smallest error)  |  "
                    "C · Properties: desired value vs Forward model recheck; Difference = absolute difference  |  "
                    "Model predictions, not laboratory results")
        ws["A2"].font = Font(size=10, color="67788D")
        # section header row (row 4) with merged cells per section
        start = 1
        for j in range(1, len(cols) + 1):
            if j == len(cols) or cols[j][0] != cols[j - 1][0]:
                sec = cols[j - 1][0]
                a, b = get_column_letter(start), get_column_letter(j)
                if a != b:
                    ws.merge_cells(f"{a}4:{b}4")
                c = ws[f"{a}4"]
                c.value = SECTION_NAMES[sec].upper()
                c.font = Font(bold=True, size=11, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor=head[sec])
                c.alignment = Alignment(horizontal="center", vertical="center")
                start = j + 1
        ws.row_dimensions[4].height = 27
        for j, (sec, h, _, _, _) in enumerate(cols, 1):
            c = ws.cell(row=5, column=j, value=h)
            c.fill = PatternFill("solid", fgColor=sub[sec])
            c.font = Font(bold=True, size=10, color="24364D")
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
            ws.column_dimensions[get_column_letter(j)].width = 9 if h == L.RANK else 22 if sec == "ID" else 18
        ws.row_dimensions[5].height = 60
        for i, (_, r) in enumerate(frame.iterrows()):
            n = i + 6
            for j, (sec, h, fn, formula, fmt) in enumerate(cols, 1):
                v = formula(letters, n) if formula else fn(r, sand_batch_kg)
                c = ws.cell(row=n, column=j, value=(float(v) if isinstance(v, (np.floating, float)) else v))
                c.fill = PatternFill("solid", fgColor=body[sec][i % 2])
                c.border = border
                c.font = Font(size=10, color="24364D")
                if str(v) in pass_fill:
                    bg, fg = pass_fill[str(v)]
                    c.fill = PatternFill("solid", fgColor=bg)
                    c.font = Font(size=10, bold=True, color=fg)
                if isinstance(v, str) and not v.startswith("="):
                    c.alignment = Alignment(horizontal="left")
                else:
                    c.alignment = Alignment(horizontal="right")
                    if fmt:
                        c.number_format = fmt
        ws.freeze_panes = "C6"
        ws.auto_filter.ref = f"A5:{last}{len(frame) + 5}"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)
    return path
