"""Recipe validation (PASS / FAIL) - the four software checks of the recipe-validation module.

1. Physically valid       one-hot families, non-negative amounts, 0/1 flags, 1-2 mixing stages,
                          organic-content equation, additive indicator, liquid balance.
2. Inside training data   valid source profile (Factory / Literature A, B, C) with the stored
                          filled-in values, measured values inside the original-data boundaries,
                          resin-family chemistry (novolac needs hexamine, resole none, ...) and
                          resin-sand combinations that exist in the original data.
3. Reaches the targets    predicted properties close enough to the requested values.
4. Test standards mapped  AFS 3306 (bending), AFS 5100 (LOI), AFS 1105 + 1106 (grain fineness);
                          Korean Industrial Standards (KS), International Organization for
                          Standardization (ISO) and ASTM International (ASTM) documents are supporting
                          sieve specifications only or have no direct method.

The rules, limits and wording follow the validation module's engine (``screen_recipe``,
``family_checks`` and ``target_check``). A PASS is a software decision only: approved_for_lab stays
False until an expert and the laboratory approve the recipe.
"""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

REF_PATH = Path(__file__).resolve().parents[2] / "models_v4" / "reference_391_formulations.csv"
TARGETS = ["bending_strength_MPa", "loi_pct", "afs_fn"]
RESIN_FLAGS = ["resin_family_novolac", "resin_family_resole", "resin_family_novolac_resole_blend",
               "resin_family_phenolic_furan"]
SAND_FLAGS = ["sand_family_silica", "sand_family_silica_slag_ceramic_blend", "sand_family_synthetic_spherical",
              "sand_family_reclaimed"]
IMPUTATION_FLAGS = {
    "ca_stearate_missing": ("ca_stearate_pct",),
    "coating_temp_missing": ("coating_temp_C",),
    "factory_process_missing": ("mixing_capacity_kg", "cooling_water_pct", "total_liquid_pct", "stca_mixing_time_s",
                                "stca_mixing_stages"),
}
FLAG_ORDER = ("ca_stearate_missing", "coating_temp_missing", "factory_process_missing")
SOURCE_PROFILES = {"Factory": (1, 1, 0), "Literature_A": (0, 0, 1), "Literature_B": (1, 0, 1),
                   "Literature_C": (0, 1, 1)}
RANGE_CHECKED = ("resin_pct", "hexa_pct_of_resin", "additive_pct_of_resin", "ca_stearate_pct", "coating_temp_C",
                 "mixing_capacity_kg", "cooling_water_pct", "total_liquid_pct", "stca_mixing_time_s")
FILL_TOLERANCE = 1e-4
EDGE_FIELDS = ("resin_pct", "hexa_pct_of_resin", "additive_pct_of_resin", "ca_stearate_pct", "coating_temp_C",
               "total_liquid_pct", "stca_mixing_time_s")
# Tolerance profiles: AI Inverse Design recipes (optimizer output) vs next-experiment (DOE) recipes.
PROFILES = {
    "reverse": {"boundary_fraction": 0.05, "target_sd_fraction": 0.5, "target_pct": None,
                "label": "AI Inverse Design recipe: boundaries ± 5 % of the data span; target reached within half a "
                         "standard deviation of that property in the original data."},
    "doe": {"boundary_fraction": 0.02, "target_sd_fraction": None, "target_pct": 5.0,
            "label": "Next-experiment (DOE) recipe: boundaries ± 2 % of the data span; target reached within ± 5 %."},
}
NAMES = {"bending_strength_MPa": "Bending Strength [MPa]", "loi_pct": "Loss on Ignition (LOI) [%]",
         "afs_fn": "American Foundry Society Grain Fineness Number (AFS GFN)"}
FIELD = {
    "resin_pct": "Resin content (% of sand)", "hexa_pct_of_resin": "Hexamine (Hexa) curing agent (% of resin)",
    "organic_content_pct": "Organic content (% of sand)", "additive_pct_of_resin": "Additive (% of resin)",
    "ca_stearate_pct": "Calcium stearate (%)", "coating_temp_C": "Coating temperature (°C)",
    "mixing_capacity_kg": "Mixer capacity (kg)", "cooling_water_pct": "Cooling water (%)",
    "total_liquid_pct": "Total liquid (%)", "stca_mixing_time_s": "ST-CA mixing time (s)",
    "stca_mixing_stages": "ST-CA mixing stages", "has_additive": "Additive used (0/1)",
    "ca_stearate_missing": "Calcium stearate not recorded (flag)", "coating_temp_missing": "Coating temperature not recorded (flag)",
    "factory_process_missing": "Factory process not recorded (flag)",
}
FAMILY = {
    "novolac": ("Novolac phenolic resin", "Required — hexamine is the curing agent."),
    "resole": ("Resole phenolic resin", "Not used — resole is self-curing."),
    "novolac_resole_blend": ("Novolac–resole blend", "Reduced amount — only for the novolac part."),
    "phenolic_furan": ("Phenolic–furan resin", "Not used."),
}
SAND = {"silica": "Silica sand", "silica_slag_ceramic_blend": "Silica–slag–ceramic blend",
        "synthetic_spherical": "Synthetic spherical sand", "reclaimed": "Reclaimed sand"}
LOW_DATA_ROWS = 10

STANDARDS = [
    {"property": "bending_strength_MPa", "name": NAMES["bending_strength_MPa"], "body": "AFS",
     "designation": "AFS 3306-11-S", "title": "Transverse Strength, 1/4 in. x 1 in. x 4 in., Shell",
     "role": "Primary method candidate (shell resin-coated sand)",
     "preparation": "Specimens by AFS 3310-19-S (dump and strike-off) or AFS 3311-19-S (blown)",
     "note": "Confirm the historical bending value is room-temperature transverse strength (not hot strength).",
     "evidence": "https://www.afsinc.org/product/mold-core-test-handbook-5th-edition",
     "ks": ("Not available", "No direct Korean Industrial Standards method for resin-coated sand bending strength."),
     "iso": ("Not available", "ISO 178 checked and rejected: flexural properties of plastics, not foundry sand."),
     "astm": ("Not available", "ASTM D790 checked and rejected: flexural properties of plastics, not foundry sand.")},
    {"property": "loi_pct", "name": NAMES["loi_pct"], "body": "AFS", "designation": "AFS 5100-12-S",
     "title": "Loss on Ignition (LOI)", "role": "Primary method candidate",
     "preparation": "Sample fired at 982 °C (1800 °F); weight change = organic binder burned off",
     "note": "The full controlled method supplies sample preparation, timing and weighing.",
     "evidence": "https://www.afsinc.org/e-learning/sand-testing",
     "ks": ("Not available", "No direct Korean Industrial Standards method identified."),
     "iso": ("Not available", "No direct ISO method identified."),
     "astm": ("Not available", "ASTM D2974 checked and rejected: peat and organic soils, different material.")},
    {"property": "afs_fn", "name": NAMES["afs_fn"], "body": "AFS", "designation": "AFS 1105-12-S + AFS 1106-12-S",
     "title": "Sieve Analysis and Grain Fineness Number (AFS GFN)", "role": "Primary method pair candidate",
     "preparation": "AFS 1105 sieve analysis of dry sand, then AFS 1106 GFN calculation (multipliers)",
     "note": "KS / ISO / ASTM sieve documents specify the sieves only, not the fineness-number test.",
     "evidence": "https://www.afsinc.org/e-learning/sand-testing",
     "ks": ("Supporting only", "KS A 5101-1 — test sieves of metal wire cloth (equipment specification)."),
     "iso": ("Supporting only", "ISO 3310-1:2016 — test sieves of metal wire cloth (equipment specification)."),
     "astm": ("Supporting only", "ASTM E11-24 — woven wire test sieve cloth and test sieves (equipment specification).")},
]

CHECKS = [
    ("physical", "Physically valid", "Recipe structure, amounts, flags, organic-content equation and liquid balance."),
    ("training", "Inside the training data", "Source profile, original-data boundaries and resin-family chemistry."),
    ("targets", "Reaches the requested targets", "Predicted properties are close enough to the requested values."),
    ("standards", "Test standards mapped", "AFS 3306 (bending), AFS 5100 (LOI), AFS 1105 + 1106 (grain fineness)."),
]

_ref: dict = {}


def _num(v):
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def reference() -> pd.DataFrame:
    if "df" not in _ref:
        _ref["df"] = pd.read_csv(REF_PATH)
    return _ref["df"]


def _ref_rules():
    if "rules" in _ref:
        return _ref["rules"]
    ref = reference()
    field_flag = {f: flag for flag, fields in IMPUTATION_FLAGS.items() for f in fields}
    bounds = {}
    for col in RANGE_CHECKED:
        rows = ref
        flag = field_flag.get(col)
        if flag:
            rows = ref[pd.to_numeric(ref[flag], errors="coerce") == 0]
        s = pd.to_numeric(rows[col], errors="coerce").dropna()
        span_all = pd.to_numeric(ref[col], errors="coerce").dropna()
        bounds[col] = {"min": float(s.min()), "max": float(s.max()),
                       "span": float(span_all.max() - span_all.min()),
                       "basis": "measured rows only" if flag else "all rows"}
    fills = {}
    for flag, fields in IMPUTATION_FLAGS.items():
        imp = ref[pd.to_numeric(ref[flag], errors="coerce") == 1]
        for f in fields:
            vals = sorted(set(pd.to_numeric(imp[f], errors="coerce").dropna().round(10)))
            if vals:
                fills[f] = vals
    d = ref.copy()
    d["_resin"] = d[RESIN_FLAGS].idxmax(axis=1).str.removeprefix("resin_family_")
    d["_sand"] = d[SAND_FLAGS].idxmax(axis=1).str.removeprefix("sand_family_")
    fam = {}
    for f, rows in d.groupby("_resin"):
        h = pd.to_numeric(rows.hexa_pct_of_resin, errors="coerce").dropna()
        fam[f] = {"rows": int(len(rows)), "hexa_min": float(h.min()), "hexa_max": float(h.max()),
                  "sands": sorted(set(rows["_sand"]))}
    hexa_all = pd.to_numeric(ref.hexa_pct_of_resin, errors="coerce").dropna()
    sd = {t: float(pd.to_numeric(ref[t], errors="coerce").std()) for t in TARGETS}
    _ref["rules"] = {"bounds": bounds, "fills": fills, "families": fam,
                     "hexa_span": float(hexa_all.max() - hexa_all.min()), "target_sd": sd}
    return _ref["rules"]


def _issue(check: str, category: str, text: str) -> dict:
    return {"check": check, "category": category, "text": text}


def screen(recipe: dict, desired: dict, predicted: dict, kind: str = "reverse", audit: dict | None = None) -> dict:
    """Run the four checks on one recipe (all model inputs) and return PASS / FAIL details."""
    prof = PROFILES[kind]
    rules = _ref_rules()
    r = recipe
    issues, notes = [], []
    # 1 - physically valid --------------------------------------------------------------
    for label, flags in (("Resin", RESIN_FLAGS), ("Sand", SAND_FLAGS)):
        bits = [_num(r.get(k)) for k in flags]
        if any(b not in (0, 1) for b in bits) or sum(b or 0 for b in bits) != 1:
            issues.append(_issue("physical", "Recipe structure",
                                 f"{label} family one-hot flags must have exactly one active category."))
    for k in ("resin_pct", "hexa_pct_of_resin", "organic_content_pct", "additive_pct_of_resin", "ca_stearate_pct",
              "coating_temp_C", "mixing_capacity_kg", "cooling_water_pct", "total_liquid_pct", "stca_mixing_time_s"):
        v = _num(r.get(k))
        if v is None or v < 0:
            issues.append(_issue("physical", "Recipe structure", f"{FIELD[k]} must be a finite non-negative number."))
    for k in ("has_additive", *FLAG_ORDER):
        if _num(r.get(k)) not in (0, 1):
            issues.append(_issue("physical", "Recipe structure", f"{FIELD[k]} must be 0 or 1."))
    if _num(r.get("stca_mixing_stages")) not in (1, 2):
        issues.append(_issue("physical", "Recipe structure", "ST-CA mixing stages must be 1 or 2."))
    resin, hexa, organic = _num(r.get("resin_pct")), _num(r.get("hexa_pct_of_resin")), _num(r.get("organic_content_pct"))
    if None not in (resin, hexa, organic):
        derived = resin * (1 + hexa / 100)
        if abs(derived - organic) > 0.005:
            issues.append(_issue("physical", "Recipe structure",
                                 f"Organic-content equation failed: reported {organic:.5f} %, calculated "
                                 f"resin × (1 + hexamine/100) = {derived:.5f} %."))
    add, ind = _num(r.get("additive_pct_of_resin")), _num(r.get("has_additive"))
    if add is not None and ind in (0, 1) and int(add > 0) != ind:
        issues.append(_issue("physical", "Recipe structure", "Additive indicator disagrees with the additive percentage."))
    cool, total = _num(r.get("cooling_water_pct")), _num(r.get("total_liquid_pct"))
    if cool is not None and total is not None and cool > total + 1e-6:
        issues.append(_issue("physical", "Recipe structure",
                             f"Liquid balance failed: cooling water {cool:.4g} % exceeds total liquid {total:.4g} %."))
    # 2 - inside the training data --------------------------------------------------------
    audit = audit or {}
    for key, msg in (("optimization_converged", "The optimizer did not converge for this recipe."),
                     ("train_supported_discrete_combo", "Material-category combination is outside the training support."),
                     ("train_nn_p95_support_pass", "Recipe is outside the nearest-neighbour training support.")):
        if audit.get(key) is False:
            issues.append(_issue("training", "Outside data boundary", msg))
    flags = tuple(_num(r.get(f)) for f in FLAG_ORDER)
    imputed = set()
    profile = None
    if all(f in (0, 1) for f in flags):
        flags = tuple(int(f) for f in flags)
        profile = next((n for n, c in SOURCE_PROFILES.items() if c == flags), None)
        if profile is None:
            issues.append(_issue("training", "Flag / source profile",
                                 f"Missing-data flag combination (calcium stearate–temperature–process) = "
                                 f"{flags[0]}-{flags[1]}-{flags[2]} matches no source profile of the original data."))
        for flag, fields in IMPUTATION_FLAGS.items():
            if _num(r.get(flag)) != 1:
                continue
            for f in fields:
                imputed.add(f)
                allowed, v = rules["fills"].get(f), _num(r.get(f))
                if allowed and v is not None and not any(abs(v - a) <= FILL_TOLERANCE for a in allowed):
                    issues.append(_issue("training", "Flag / source profile",
                                         f"{FIELD[f]} = {v:.6g} but it is marked 'not recorded': the stored "
                                         f"filled-in value must be {' or '.join(f'{a:.6g}' for a in allowed)}."))
    for k in RANGE_CHECKED:
        if k in imputed:
            continue
        v, b = _num(r.get(k)), rules["bounds"].get(k)
        if v is None or not b:
            continue
        tol = b["span"] * prof["boundary_fraction"]
        if not (b["min"] - tol - 1e-7 <= v <= b["max"] + tol + 1e-7):
            issues.append(_issue("training", "Outside data boundary",
                                 f"{FIELD[k]} = {v:.4g} is outside the original-data boundary "
                                 f"[{b['min']:.4g}, {b['max']:.4g}] ± {tol:.3g} ({b['basis']})."))
        elif (k in EDGE_FIELDS and v > 0 and b["max"] > b["min"]
              and (v - b["min"] <= 0.02 * b["span"] or b["max"] - v <= 0.02 * b["span"])):
            edge = "lowest" if v - b["min"] <= 0.02 * b["span"] else "highest"
            notes.append(f"Needs a closer look: {FIELD[k]} = {v:.4g} is at the {edge} edge of the original data "
                         f"[{b['min']:.4g}, {b['max']:.4g}], where few recipes support the prediction.")
    fam = next((f.removeprefix("resin_family_") for f in RESIN_FLAGS if _num(r.get(f)) == 1), None)
    sand = next((f.removeprefix("sand_family_") for f in SAND_FLAGS if _num(r.get(f)) == 1), None)
    if fam:
        rule = rules["families"].get(fam)
        name, role = FAMILY.get(fam, (fam, ""))
        if rule is None:
            issues.append(_issue("training", "Resin-family chemistry",
                                 f"Resin family {name} does not occur in the original data."))
        else:
            notes.append(f"Resin family: {name} — {rule['rows']} recipes in the original data.")
            if rule["rows"] < LOW_DATA_ROWS:
                notes.append(f"Low data support: only {rule['rows']} original recipes for {name}.")
            tol = rules["hexa_span"] * prof["boundary_fraction"]
            if hexa is not None and not (rule["hexa_min"] - tol - 1e-7 <= hexa <= rule["hexa_max"] + tol + 1e-7):
                lim = (f"{rule['hexa_min']:.4g}" if abs(rule["hexa_max"] - rule["hexa_min"]) < 1e-9
                       else f"{rule['hexa_min']:.4g} – {rule['hexa_max']:.4g}")
                issues.append(_issue("training", "Resin-family chemistry",
                                     f"Hexamine (Hexa) = {hexa:.4g} % of resin breaks the {name} protocol: the "
                                     f"original data uses {lim} % hexamine (± {tol:.2g}) for this family. {role}"))
            if sand and sand not in rule["sands"]:
                issues.append(_issue("training", "Resin-family chemistry",
                                     f"Resin–sand combination {name} + {SAND.get(sand, sand)} never occurs in the "
                                     f"original data (recorded only with: "
                                     f"{', '.join(SAND.get(x, x) for x in rule['sands'])})."))
    if add is not None and add > 100:
        notes.append(f"Needs a closer look: additive = {add:.4g} % of resin, i.e. more additive than resin. "
                     "Confirm the additive basis and identity before any laboratory trial.")
    if imputed:
        notes.append("Filled-in values (" + ", ".join(FIELD[f] for f in sorted(imputed)) + ") follow the source "
                     "profile the model learned; they are not real settings — the laboratory decides them.")
    # 3 - reaches the targets --------------------------------------------------------------
    target_rows = []
    for t in TARGETS:
        d, p = _num((desired or {}).get(t)), _num((predicted or {}).get(t))
        row = {"property": t, "name": NAMES[t], "requested": d, "predicted": p, "difference": None,
               "allowed": None, "pass": None}
        if d is None or p is None or d == 0:
            target_rows.append(row)
            continue
        diff = abs(p - d)
        row["difference"] = diff
        if prof["target_sd_fraction"]:
            lim = rules["target_sd"][t] * prof["target_sd_fraction"]
            row.update(allowed=lim, allowed_text=f"± {lim:.3g} (half the spread of the original data)", ok=diff <= lim)
        else:
            lim = abs(d) * prof["target_pct"] / 100
            row.update(allowed=lim, allowed_text=f"± {prof['target_pct']:g} % (± {lim:.3g})", ok=diff <= lim)
        row["pass"] = bool(row.pop("ok"))
        if not row["pass"]:
            issues.append(_issue("targets", "Target missed",
                                 f"{NAMES[t]}: predicted {p:.4g} vs requested {d:.4g} = {diff:.3g} off "
                                 f"(allowed {row['allowed_text']})."))
        target_rows.append(row)
    if add is not None and add > 0:
        notes.append("An additive is used: its identity / grade is decided at the company / laboratory stage.")
    checks = {}
    for key, title, desc in CHECKS:
        found = [i for i in issues if i["check"] == key]
        checks[key] = {"title": title, "description": desc, "pass": not found, "issues": found}
    checks["standards"]["note"] = "Mapped by software from official public sources; expert verification pending."
    passed = all(c["pass"] for c in checks.values())
    return {"pass": passed, "decision": "PASS" if passed else "FAIL", "source_profile": profile,
            "resin_family": fam, "sand_family": sand, "checks": checks, "issues": issues, "notes": notes,
            "targets": target_rows, "approved_for_lab": False}


FEATURES = ["resin_pct", "hexa_pct_of_resin", "organic_content_pct", "additive_pct_of_resin", "ca_stearate_pct",
            "ca_stearate_missing", "has_additive", *RESIN_FLAGS, *SAND_FLAGS, "coating_temp_C", "coating_temp_missing",
            "mixing_capacity_kg", "cooling_water_pct", "total_liquid_pct", "stca_mixing_time_s", "stca_mixing_stages",
            "factory_process_missing"]


def screen_frame(df: pd.DataFrame, kind: str, id_col: str, desired: dict | None = None,
                 predicted_cols: dict | None = None) -> list[dict]:
    """Screen every row of a recipe table (reverse-design output or DOE batch)."""
    out = []
    for _, row in df.iterrows():
        rec = {c: row.get(c) for c in FEATURES}
        des = desired or {t: row.get(f"desired_{t}") for t in TARGETS}
        pc = predicted_cols or {t: f"predicted_{t}" for t in TARGETS}
        pred = {t: row.get(pc[t]) for t in TARGETS}
        audit = {k: (bool(row[k]) if k in row and pd.notna(row[k]) else None)
                 for k in ("optimization_converged", "train_supported_discrete_combo", "train_nn_p95_support_pass")}
        res = screen(rec, des, pred, kind, audit)
        res["id"] = str(row[id_col])
        out.append(res)
    return out


def summary_rows(results: list[dict]) -> pd.DataFrame:
    rows = []
    for r in results:
        rows.append({"recipe_id": r["id"], "decision": r["decision"],
                     **{f"{k}_check": ("PASS" if c["pass"] else "FAIL") for k, c in r["checks"].items()},
                     "failure_categories": ", ".join(dict.fromkeys(i["category"] for i in r["issues"])),
                     "reasons": " | ".join(i["text"] for i in r["issues"]),
                     "notes": " | ".join(r["notes"]), "approved_for_lab": False})
    return pd.DataFrame(rows)
