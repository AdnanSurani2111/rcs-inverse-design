"""Data Standardization pipeline: factory + literature -> cleaned, imputed, merged dataset.

This is a direct port of the project's two reference scripts:

  * ``combine_factory_literature.py``   (row-wise join, factory first, same 33 columns)
  * ``clean_impute_missforest.py``      (D3 cleaning rules A1-A6, MissForest imputation,
                                         hidden-value method check, averaging of identical
                                         literature recipes into formulations)

The GUI splits the reference flow into user-visible steps:

  1. Factory   : upload -> preview -> clean        (mandatory)
  2. Literature: upload -> preview -> clean        (optional)
  3. Merge     : join cleaned sets -> MissForest (literature gaps are filled with help from
                 the factory rows) -> average identical literature recipes -> final dataset

Rule A1 (keep High / Medium extraction quality) needs the raw patent-extraction file
(``literature_rcs_dataset.csv``). It is an optional upload; without it A1 is skipped and the
log says so explicitly.
"""
from __future__ import annotations

import io
import json
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.experimental import enable_iterative_imputer  # noqa: F401
from sklearn.impute import IterativeImputer, KNNImputer
from sklearn.metrics import mean_absolute_error, r2_score

# --------------------------------------------------------------------------------------
# Settings (identical to clean_impute_missforest.py)
# --------------------------------------------------------------------------------------
TARGETS = ["bending_strength_MPa", "loi_pct", "afs_fn"]
META = ["formulation_id", "source_factory", "source_literature", "source_provenance",
        "replicate_count", "factory_row_count", "literature_row_count"]
PHYSICAL_LIMITS: Dict[str, Tuple[float, float]] = {
    "resin_pct": (0.3, 10), "hexa_pct_of_resin": (0, 40), "additive_pct_of_resin": (0, 400),
    "ca_stearate_pct": (0, 1), "coating_temp_C": (50, 300), "mixing_capacity_kg": (100, 2000),
    "cooling_water_pct": (0, 5), "total_liquid_pct": (0, 5), "stca_mixing_time_s": (0, 60),
    "stca_mixing_stages": (1, 2), "bending_strength_MPa": (0.3, 25), "loi_pct": (0.2, 10),
    "afs_fn": (20, 200), "sand_sphericity": (0.5, 1), "novolac_share": (0, 1), "bisphenol_share": (0, 1),
    "raw_sand_gfn": (20, 200),
}
KEEP_LIT_QUALITY = ["High", "Medium"]
EXTRA_LIT_PROPS = ["tensile_hot_MPa", "tensile_cold_MPa", "flow_seconds"]
OUTLIER_K_REMOVE = 3.0
OUTLIER_K_REPORT = 1.5
PROCESS_COLS = ["mixing_capacity_kg", "cooling_water_pct", "total_liquid_pct",
                "stca_mixing_time_s", "stca_mixing_stages"]
COMPONENTS = ["resin_pct", "hexa_pct_of_resin", "organic_content_pct", "additive_pct_of_resin",
              "ca_stearate_pct", "ca_stearate_missing", "has_additive", "resin_family_novolac",
              "resin_family_resole", "resin_family_novolac_resole_blend",
              "resin_family_phenolic_furan", "sand_family_silica",
              "sand_family_silica_slag_ceramic_blend", "sand_family_synthetic_spherical",
              "sand_family_reclaimed"]
RESIN_ONEHOT = [c for c in COMPONENTS if c.startswith("resin_family_")]
SAND_ONEHOT = [c for c in COMPONENTS if c.startswith("sand_family_")]
SEED = 42
TREES, MAX_ITER = 200, 10
MASK_SHARE, MASK_REPEATS, KNN_K = 0.20, 3, 5
ORGANIC_TOL = 0.01

LABELS = {"bending_strength_MPa": "Bending Strength [MPa]", "loi_pct": "Loss on Ignition (LOI) [%]",
          "afs_fn": "American Foundry Society Grain Fineness Number (AFS GFN)"}


class DataError(ValueError):
    """User-facing validation error (message is shown in the GUI)."""


# --------------------------------------------------------------------------------------
# Reading + schema validation
# --------------------------------------------------------------------------------------
def read_table(path: Path) -> pd.DataFrame:
    ext = path.suffix.lower()
    if ext == ".xlsx":
        df = pd.read_excel(path)
    elif ext == ".csv":
        df = pd.read_csv(path, encoding="utf-8-sig")
    else:
        raise DataError(f"Unsupported file type '{ext}'. Upload a .csv or .xlsx file (save older .xls files as .xlsx first).")
    df.columns = [str(c).strip() for c in df.columns]
    if df.empty:
        raise DataError("The file contains no data rows.")
    return df


def numeric_cols(df: pd.DataFrame) -> List[str]:
    return [c for c in df.columns if c not in META and pd.api.types.is_numeric_dtype(df[c])]


def expected_columns() -> List[str]:
    from ..core.schema import all_columns
    return all_columns()


def validate(df: pd.DataFrame, kind: str, reference_cols: Optional[List[str]] = None) -> Dict[str, Any]:
    """Structural checks shown on the preview card. ``errors`` block cleaning, ``warnings`` don't."""
    errors: List[str] = []
    warnings: List[str] = []
    exp = reference_cols or expected_columns()
    from ..core.schema import DESCRIPTOR_FEATURES
    absent = [c for c in DESCRIPTOR_FEATURES if c not in df.columns]
    missing = [c for c in exp if c not in df.columns and c not in DESCRIPTOR_FEATURES]
    if absent and len(absent) < len(DESCRIPTOR_FEATURES):
        warnings.append("Material descriptor columns not in the file get the value of an ordinary recipe: "
                        + ", ".join(absent))
    extra = [c for c in df.columns if c not in exp]
    if missing:
        errors.append(f"Missing required columns: {', '.join(missing)}")
    if extra:
        warnings.append(f"Extra columns will be ignored: {', '.join(extra)}")

    non_numeric = []
    for c in exp:
        if c in df.columns and c not in ("formulation_id", "source_provenance"):
            if not pd.api.types.is_numeric_dtype(df[c]):
                coerced = pd.to_numeric(df[c], errors="coerce")
                bad = int((coerced.isna() & df[c].notna()).sum())
                if bad:
                    non_numeric.append(f"{c} ({bad} cells)")
    if non_numeric:
        errors.append("Non-numeric values in numeric columns: " + "; ".join(non_numeric))

    if "source_provenance" in df.columns:
        vals = sorted(df["source_provenance"].dropna().astype(str).unique().tolist())
        if any(v != kind for v in vals):
            msg = (f"source_provenance should be '{kind}' for every row in the {kind} file; "
                   f"found {vals}.")
            errors.append(msg)
    if "formulation_id" in df.columns:
        dup = int(df["formulation_id"].duplicated().sum())
        if dup:
            errors.append(f"{dup} duplicated formulation_id value(s).")
        if df["formulation_id"].isna().any():
            errors.append("Some rows have an empty formulation_id.")

    def onehot_bad(cols):
        present = [c for c in cols if c in df.columns]
        if len(present) != len(cols):
            return 0
        s = df[present].apply(pd.to_numeric, errors="coerce").sum(axis=1)
        return int((s.round(6) != 1).sum())
    r_bad, s_bad = onehot_bad(RESIN_ONEHOT), onehot_bad(SAND_ONEHOT)
    if r_bad:
        warnings.append(f"{r_bad} row(s) where the resin-family one-hot columns do not sum to 1.")
    if s_bad:
        warnings.append(f"{s_bad} row(s) where the sand-family one-hot columns do not sum to 1.")

    org_bad = 0
    if {"resin_pct", "hexa_pct_of_resin", "organic_content_pct"} <= set(df.columns):
        r = pd.to_numeric(df["resin_pct"], errors="coerce")
        h = pd.to_numeric(df["hexa_pct_of_resin"], errors="coerce")
        o = pd.to_numeric(df["organic_content_pct"], errors="coerce")
        calc = r * (1 + h / 100)
        m = o.notna() & calc.notna()
        org_bad = int(((o[m] - calc[m]).abs() > ORGANIC_TOL * np.maximum(1, calc[m].abs())).sum())
        if org_bad:
            warnings.append(f"{org_bad} row(s) where organic_content_pct differs from "
                            "resin_pct x (1 + hexa_pct_of_resin/100); it is recomputed during cleaning.")

    limit_rows = []
    for c, (lo, hi) in PHYSICAL_LIMITS.items():
        if c in df.columns:
            v = pd.to_numeric(df[c], errors="coerce")
            n = int((v.notna() & ~v.between(lo, hi)).sum())
            if n:
                limit_rows.append({"column": c, "outside": n, "limits": f"{lo} - {hi}"})
    if limit_rows:
        warnings.append(f"{sum(r['outside'] for r in limit_rows)} value(s) outside physical limits "
                        "(they are set empty during cleaning).")

    miss = df.isna().sum()
    missing_cells = [{"column": c, "missing": int(miss[c]),
                      "missing_pct": round(float(miss[c]) / len(df) * 100, 2)}
                     for c in df.columns if miss[c] > 0]
    tgt_present = [t for t in TARGETS if t in df.columns]
    if not tgt_present:
        errors.append("No property (target) columns found: expected at least one of "
                      + ", ".join(TARGETS))
    return {
        "kind": kind, "rows": int(len(df)), "cols": int(df.shape[1]),
        "expected_cols": len(exp), "missing_columns": missing, "extra_columns": extra,
        "errors": errors, "warnings": warnings, "ok": not errors,
        "missing_cells": missing_cells, "total_missing": int(miss.sum()),
        "physical_limit_violations": limit_rows, "organic_identity_mismatch": org_bad,
        "onehot_violations": {"resin_family": r_bad, "sand_family": s_bad},
    }


def add_descriptors(df: pd.DataFrame) -> pd.DataFrame:
    """Optional material descriptors: missing columns and empty cells get the value of an ordinary recipe."""
    from ..core.schema import DESCRIPTOR_DEFAULTS, RAW_SAND_GFN_FILL
    df = df.copy()
    for c, v in DESCRIPTOR_DEFAULTS.items():
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(v) if c in df else v
    nov = pd.to_numeric(df["resin_family_novolac"], errors="coerce").fillna(0)
    df["novolac_share"] = pd.to_numeric(df["novolac_share"], errors="coerce").fillna(nov) if "novolac_share" in df else nov
    raw = pd.to_numeric(df["raw_sand_gfn"], errors="coerce") if "raw_sand_gfn" in df else pd.Series(np.nan, index=df.index)
    flag = pd.to_numeric(df["raw_sand_gfn_missing"], errors="coerce").fillna(0) if "raw_sand_gfn_missing" in df else 0
    df["raw_sand_gfn_missing"] = ((raw.isna()) | (flag == 1)).astype(int)
    df["raw_sand_gfn"] = raw.fillna(RAW_SAND_GFN_FILL)
    return df


def coerce(df: pd.DataFrame) -> pd.DataFrame:
    df = add_descriptors(df)[expected_columns()].copy()
    for c in df.columns:
        if c not in ("formulation_id", "source_provenance"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df["formulation_id"] = df["formulation_id"].astype(str)
    df["source_provenance"] = df["source_provenance"].astype(str)
    return df


# --------------------------------------------------------------------------------------
# STEP 1a - factory cleaning
# --------------------------------------------------------------------------------------
def clean_factory(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Factory rows are already D3 formulations: the reference keeps them unchanged.
    The GUI still runs and reports the same integrity checks so the engineer can see them."""
    df = coerce(df)
    log = [("rows read", len(df), "factory")]
    removed: List[Dict[str, Any]] = []

    n = len(df)
    df = df[~df.drop(columns=["formulation_id"]).duplicated(keep="first")].copy()
    log.append(("F1 exact duplicate rows removed", n - len(df), f"{len(df)} left"))

    n_bad = 0
    for c, (lo, hi) in PHYSICAL_LIMITS.items():
        bad = df[c].notna() & ~df[c].between(lo, hi)
        for i in df.index[bad]:
            removed.append({"formulation_id": df.at[i, "formulation_id"], "column": c,
                            "value": df.at[i, c], "reason": f"outside physical limits {lo}-{hi}"})
        n_bad += int(bad.sum())
        df.loc[bad, c] = np.nan
    log.append(("F2 values outside physical limits set empty", n_bad, ""))

    calc = df["resin_pct"] * (1 + df["hexa_pct_of_resin"] / 100)
    mism = int(((df["organic_content_pct"] - calc).abs() > ORGANIC_TOL * np.maximum(1, calc.abs())).sum())
    df["organic_content_pct"] = calc.where(calc.notna(), df["organic_content_pct"])
    log.append(("F3 organic content recomputed (resin x (1 + hexa/100))", mism, "rows that changed"))

    n = len(df)
    df = df[df[TARGETS].notna().any(axis=1)].copy()
    log.append(("F4 rows with no property value removed", n - len(df), f"{len(df)} left"))
    log.append(("rows after cleaning", len(df), "factory"))
    return (df.reset_index(drop=True), pd.DataFrame(log, columns=["step", "count", "note"]),
            pd.DataFrame(removed))


# --------------------------------------------------------------------------------------
# STEP 1b - literature cleaning (rules A1-A6 of the reference script)
# --------------------------------------------------------------------------------------
def iqr_flag(s: pd.Series, k: float) -> pd.Series:
    s = s.dropna()
    if len(s) < 8 or s.nunique() < 8:      # too few different values for a meaningful range
        return pd.Series(False, index=s.index)
    q1, q3 = s.quantile(0.25), s.quantile(0.75)
    if q3 - q1 == 0:
        return pd.Series(False, index=s.index)
    return (s < q1 - k * (q3 - q1)) | (s > q3 + k * (q3 - q1))


def clean_literature(lit: pd.DataFrame, factory_clean: pd.DataFrame,
                     raw_quality: Optional[pd.DataFrame] = None):
    lit = coerce(lit)
    log = [("rows read", len(lit), "literature")]
    removed: List[Dict[str, Any]] = []
    have_raw = raw_quality is not None
    props = list(TARGETS)

    if have_raw:
        need = ["lit_id", "source_id", "quality_status", "resin_type", "additive_type",
                "sand_type", "tensile_strength_MPa", "tensile_test_type", "flow_seconds"]
        miss = [c for c in need if c not in raw_quality.columns]
        if miss:
            raise DataError("The extraction-quality file is missing columns: " + ", ".join(miss))
        info = raw_quality[need].rename(columns={"lit_id": "formulation_id"})
        info["formulation_id"] = info["formulation_id"].astype(str)
        lit = lit.merge(info, on="formulation_id", how="left")
        if lit["quality_status"].isna().any():
            raise DataError(f"{int(lit.quality_status.isna().sum())} literature rows were not found "
                            "in the extraction-quality file (matched on formulation_id = lit_id).")
        lit["tensile_hot_MPa"] = np.where(lit.tensile_test_type == "hot", lit.tensile_strength_MPa, np.nan)
        lit["tensile_cold_MPa"] = np.where(lit.tensile_test_type == "cold", lit.tensile_strength_MPa, np.nan)
        props = TARGETS + EXTRA_LIT_PROPS
        n = len(lit)
        lit = lit[lit.quality_status.isin(KEEP_LIT_QUALITY)].copy()
        log.append(("A1 low-quality literature rows removed", n - len(lit),
                    f"kept {KEEP_LIT_QUALITY}; {len(lit)} left"))
    else:
        log.append(("A1 low-quality literature rows removed", 0,
                    "SKIPPED - no extraction-quality file uploaded"))

    n = len(lit)
    lit = lit[lit.resin_pct.notna() & lit.hexa_pct_of_resin.notna()].copy()
    log.append(("A2 rows without resin % or hexamine % removed", n - len(lit), f"{len(lit)} left"))

    n_bad = 0
    for c, (lo, hi) in PHYSICAL_LIMITS.items():
        if c in PROCESS_COLS:
            continue
        bad = lit[c].notna() & ~lit[c].between(lo, hi)
        for i in lit.index[bad]:
            removed.append({"formulation_id": lit.at[i, "formulation_id"], "column": c,
                            "value": lit.at[i, c], "reason": f"outside physical limits {lo}-{hi}"})
        n_bad += int(bad.sum())
        lit.loc[bad, c] = np.nan
    log.append(("A3 values outside physical limits set empty", n_bad, ""))

    if have_raw:
        key = ["source_id", "resin_pct", "hexa_pct_of_resin", "resin_type", "additive_type",
               "sand_type"] + props
        n = len(lit)
        lit = lit[~lit.duplicated(subset=key, keep="first")].copy()
        log.append(("A4 duplicate samples removed", n - len(lit),
                    f"{len(lit)} left; same patent, recipe, resin / additive / sand type and results"))
    else:
        # Without the patent id two identical rows may be independent results from different
        # patents, so they are kept here and averaged into one formulation at the merge step.
        log.append(("A4 duplicate samples removed", 0,
                    "SKIPPED - needs the patent id from the extraction-quality file; identical "
                    "recipes are averaged at the merge step instead"))

    n_out = 0
    for c in props:
        m = iqr_flag(lit[c], OUTLIER_K_REMOVE)
        for i in m.index[m]:
            removed.append({"formulation_id": lit.at[i, "formulation_id"], "column": c,
                            "value": lit.at[i, c], "reason": f"extreme outlier (IQR x {OUTLIER_K_REMOVE})"})
        n_out += int(m.sum())
        lit.loc[m.index[m], c] = np.nan
    log.append((f"A5 extreme outliers (IQR x {OUTLIER_K_REMOVE}) set empty", n_out, "per property"))

    n = len(lit)
    lit = lit[lit[props].notna().any(axis=1)].copy()
    log.append(("A6 rows with no property left removed", n - len(lit), f"{len(lit)} left"))

    lit["organic_content_pct"] = lit["resin_pct"] * (1 + lit["hexa_pct_of_resin"] / 100)
    lit["ca_stearate_missing"] = lit["ca_stearate_pct"].isna().astype(int)
    lit["coating_temp_missing"] = lit["coating_temp_C"].isna().astype(int)
    for c in PROCESS_COLS:   # LIT_PROCESS_FILL = "factory_median" (as D3)
        lit[c] = float(factory_clean[c].median())
    log.append(("Process columns set to the factory median (as D3)", len(lit),
                ", ".join(PROCESS_COLS)))
    out = lit[expected_columns()].reset_index(drop=True)
    log.append(("rows after cleaning", len(out), "literature"))
    return out, pd.DataFrame(log, columns=["step", "count", "note"]), pd.DataFrame(removed)


# --------------------------------------------------------------------------------------
# STEP 2 - outliers
# --------------------------------------------------------------------------------------
def iqr_bounds(s: pd.Series, k: float):
    q1, q3 = s.quantile(0.25), s.quantile(0.75)
    return q1 - k * (q3 - q1), q3 + k * (q3 - q1)


def outlier_table(df: pd.DataFrame, label: str) -> pd.DataFrame:
    rows = []
    for c in numeric_cols(df):
        if set(df[c].dropna().unique()) <= {0, 1}:
            continue
        for src in ("factory", "literature"):
            s = df.loc[df.source_provenance == src, c].dropna()
            if len(s) < 8 or s.nunique() < 3:
                continue
            r = {"data": label, "column": c, "source": src, "n": len(s)}
            for k in (OUTLIER_K_REPORT, OUTLIER_K_REMOVE):
                lo, hi = iqr_bounds(s, k)
                r[f"outliers_IQRx{k}"] = int(((s < lo) | (s > hi)).sum())
                r[f"fence_IQRx{k}"] = f"{lo:.3g} - {hi:.3g}"
            rows.append(r)
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------------------
# STEP 3 - MissForest + comparison methods
# --------------------------------------------------------------------------------------
def matrix(df):
    return df[numeric_cols(df)].astype(float)


def post(X: pd.DataFrame) -> pd.DataFrame:
    for c, (lo, hi) in PHYSICAL_LIMITS.items():
        if c in X:
            X[c] = X[c].clip(lo, hi)
    if "stca_mixing_stages" in X:
        X["stca_mixing_stages"] = X["stca_mixing_stages"].round()
    return X


def missforest(X: pd.DataFrame) -> pd.DataFrame:
    est = ExtraTreesRegressor(n_estimators=TREES, min_samples_leaf=2, max_features=0.6,
                              n_jobs=-1, random_state=SEED)
    imp = IterativeImputer(estimator=est, max_iter=MAX_ITER, initial_strategy="median",
                           skip_complete=True, random_state=SEED, tol=1e-3)
    return post(pd.DataFrame(imp.fit_transform(X.values), columns=X.columns, index=X.index))


def knn(X: pd.DataFrame) -> pd.DataFrame:
    mu, sd = X.mean(), X.std().replace(0, 1).fillna(1)
    filled = KNNImputer(n_neighbors=KNN_K, weights="distance").fit_transform(((X - mu) / sd).values)
    return post(pd.DataFrame(filled, columns=X.columns, index=X.index) * sd + mu)


def median(X: pd.DataFrame) -> pd.DataFrame:
    return post(X.fillna(X.median()))


def hidden_value_check(df: pd.DataFrame, progress=None) -> pd.DataFrame:
    X0 = matrix(df)
    rng = np.random.default_rng(SEED)
    cols = [c for c in X0.columns if X0[c].isna().any() and X0[c].notna().sum() >= 20
            and X0[c].nunique() > 2]
    rec = []
    if not cols:
        return pd.DataFrame(columns=["method", "column", "rows", "cells", "MAE", "MAE_%_of_mean", "R2"])
    for rep in range(MASK_REPEATS):
        X, hidden = X0.copy(), {}
        for c in cols:
            idx = X.index[X[c].notna()]
            hidden[c] = rng.choice(idx, size=int(round(len(idx) * MASK_SHARE)), replace=False)
            X.loc[hidden[c], c] = np.nan
        for name, fn in [("MissForest", missforest), ("KNN", knn), ("median", median)]:
            F = fn(X)
            for c, h in hidden.items():
                for i in h:
                    rec.append({"method": name, "column": c, "source": df.at[i, "source_provenance"],
                                "true": X0.at[i, c], "imputed": F.at[i, c]})
        if progress:
            progress(f"hidden-value check repeat {rep + 1}/{MASK_REPEATS}")
    rec = pd.DataFrame(rec)
    out = []
    for (m, c, s), g in pd.concat([rec, rec.assign(source="all")]).groupby(["method", "column", "source"]):
        yt, yp = g["true"].values, g["imputed"].values
        out.append({"method": m, "column": c, "rows": s, "cells": len(g),
                    "MAE": round(mean_absolute_error(yt, yp), 4),
                    "MAE_%_of_mean": round(mean_absolute_error(yt, yp) / max(abs(yt.mean()), 1e-9) * 100, 2),
                    "R2": round(r2_score(yt, yp), 3) if len(g) > 2 and np.var(yt) > 0 else np.nan})
    return pd.DataFrame(out)


# --------------------------------------------------------------------------------------
# STEP 4 - average identical literature recipes
# --------------------------------------------------------------------------------------
def formulation_key(df: pd.DataFrame) -> pd.Series:
    from ..core.schema import DESCRIPTOR_FEATURES
    k = df[COMPONENTS + ["coating_temp_C"] + DESCRIPTOR_FEATURES].astype(float).round(4).fillna(-999.0).map(repr)
    return df["source_provenance"] + "|" + k.agg("|".join, axis=1)


def aggregate(cleaned: pd.DataFrame, imputed: pd.DataFrame, flags: pd.DataFrame):
    fac = imputed[imputed.source_provenance == "factory"]
    lit_mask = (imputed.source_provenance == "literature").values
    if not lit_mask.any():
        final = fac.copy().reset_index(drop=True)
        fflags = flags.copy().reset_index(drop=True)
        return _finalize_types(final), fflags
    lit = imputed[lit_mask].copy()
    lit["_key"] = formulation_key(cleaned[lit_mask]).values
    num = numeric_cols(imputed)
    g = lit.groupby("_key", sort=False)
    agg = g[num].mean()
    for c in ["ca_stearate_missing", "coating_temp_missing", "factory_process_missing", "has_additive"]:
        agg[c] = g[c].max()
    agg["source_factory"], agg["source_literature"], agg["source_provenance"] = 0, 1, "literature"
    agg["literature_row_count"] = g.size()
    agg["factory_row_count"] = 0
    agg["replicate_count"] = agg["literature_row_count"]
    agg = agg.reset_index(drop=True)
    agg["formulation_id"] = [f"F_{len(fac) + i + 1:04d}" for i in range(len(agg))]
    final = pd.concat([fac, agg[imputed.columns]], ignore_index=True)

    fl = flags.drop(columns="formulation_id")[lit_mask].copy()
    fl["_key"] = lit["_key"].values
    fl = fl.groupby("_key", sort=False).max().reset_index(drop=True)
    fflags = pd.concat([flags.drop(columns="formulation_id")[~lit_mask].reset_index(drop=True), fl],
                       ignore_index=True)
    fflags.insert(0, "formulation_id", final["formulation_id"])
    return _finalize_types(final), fflags


def _finalize_types(final: pd.DataFrame) -> pd.DataFrame:
    final = final.copy()
    final["stca_mixing_stages"] = final["stca_mixing_stages"].round().astype(int)
    for c in [c for c in final.columns if c.endswith("_missing")
              or c.startswith(("resin_family_", "sand_family_"))]:
        final[c] = final[c].round().astype(int)
    for c in ["source_factory", "source_literature", "replicate_count", "factory_row_count",
              "literature_row_count", "has_additive"]:
        final[c] = final[c].round().astype(int)
    return final


def compare_with_reference(final: pd.DataFrame, ref: Optional[pd.DataFrame]) -> Optional[pd.DataFrame]:
    """Reference check against the project's D3 dataset (matched on never-filled components)."""
    if ref is None:
        return None
    fixed = [c for c in COMPONENTS if c not in ("ca_stearate_pct", "additive_pct_of_resin")]

    def mk(d):
        return d["source_provenance"] + "|" + d[fixed].astype(float).round(4).map(repr).agg("|".join, axis=1)
    a = final.assign(_k=mk(final).values)
    b = ref.assign(_k=mk(ref).values)
    uniq = set(a._k[~a._k.duplicated(keep=False)]) & set(b._k[~b._k.duplicated(keep=False)])
    a, b = a[a._k.isin(uniq)].set_index("_k"), b[b._k.isin(uniq)].set_index("_k")
    common = a.index.intersection(b.index)
    if len(common) == 0:
        return None
    rows = []
    for c in TARGETS + ["coating_temp_C", "ca_stearate_pct", "additive_pct_of_resin"]:
        for s in ("factory", "literature"):
            ck = [k for k in common if k.startswith(s)]
            if not ck:
                continue
            x, y = a.loc[ck, c].astype(float), b.loc[ck, c].astype(float)
            rows.append({"column": c, "source": s, "matched": len(ck),
                         "new_mean": round(x.mean(), 4), "reference_mean": round(y.mean(), 4),
                         "identical_values": int(np.isclose(x, y, atol=1e-6).sum()),
                         "mean_abs_diff": round(float((x - y).abs().mean()), 4),
                         "correlation": (round(float(x.corr(y)), 3)
                                         if x.std() > 0 and y.std() > 0 else None)})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------------------
# Chart data (JSON for the GUI; replaces the reference PNG figures with interactive charts)
# --------------------------------------------------------------------------------------
def _hist(values: pd.Series, bins: np.ndarray) -> List[int]:
    v = values.dropna().astype(float).values
    if len(v) == 0:
        return [0] * (len(bins) - 1)
    h, _ = np.histogram(v, bins=bins)
    return h.astype(int).tolist()


def _box(s: pd.Series) -> Optional[Dict[str, float]]:
    s = s.dropna().astype(float)
    if len(s) == 0:
        return None
    q1, med, q3 = s.quantile([0.25, 0.5, 0.75]).tolist()
    iqr = q3 - q1
    lo_f, hi_f = q1 - OUTLIER_K_REPORT * iqr, q3 + OUTLIER_K_REPORT * iqr
    inside = s[(s >= lo_f) & (s <= hi_f)]
    out = s[(s < lo_f) | (s > hi_f)]
    return {"n": int(len(s)), "min": float(s.min()), "max": float(s.max()),
            "q1": float(q1), "median": float(med), "q3": float(q3),
            "whisker_low": float(inside.min()) if len(inside) else float(q1),
            "whisker_high": float(inside.max()) if len(inside) else float(q3),
            "outliers": [round(float(x), 4) for x in out.values[:200]], "n_outliers": int(len(out))}


def _r(x, nd=4):
    try:
        if x is None or (isinstance(x, float) and not np.isfinite(x)):
            return None
        return round(float(x), nd)
    except Exception:
        return None


def chart_data(raw: pd.DataFrame, cleaned: pd.DataFrame, rows_imp: pd.DataFrame,
               final: pd.DataFrame, flags: pd.DataFrame, check: pd.DataFrame) -> Dict[str, Any]:
    miss_cols = [c for c in numeric_cols(cleaned) if cleaned[c].isna().any()]
    raw_miss = [c for c in numeric_cols(raw) if raw[c].isna().any()]
    all_miss = list(dict.fromkeys(raw_miss + miss_cols))
    missing_pct = [{"column": c,
                    "raw_pct": _r(raw[c].isna().mean() * 100, 2),
                    "cleaned_pct": _r(cleaned[c].isna().mean() * 100, 2) if c in cleaned else None,
                    "after_pct": 0.0,
                    "raw_cells": int(raw[c].isna().sum()),
                    "cleaned_cells": int(cleaned[c].isna().sum()) if c in cleaned else 0}
                   for c in all_miss]

    known_vs_imputed = []
    for c in miss_cols:
        col_flag = f"{c}_imputed"
        if col_flag not in flags:
            continue
        lo, hi = float(rows_imp[c].min()), float(rows_imp[c].max())
        bins = np.linspace(lo, hi + 1e-9, 21)
        known = rows_imp.loc[flags[col_flag].values == 0, c]
        filled = rows_imp.loc[flags[col_flag].values == 1, c]
        known_vs_imputed.append({
            "column": c, "n_known": int(known.notna().sum()), "n_imputed": int(len(filled)),
            "bins": [{"x": _r((bins[i] + bins[i + 1]) / 2, 4),
                      "label": f"{bins[i]:.3g}-{bins[i + 1]:.3g}",
                      "known": k, "imputed": f}
                     for i, (k, f) in enumerate(zip(_hist(known, bins), _hist(filled, bins)))]})

    targets_before_after = []
    for t in [t for t in TARGETS if t in final.columns]:
        lo = float(np.nanmin([cleaned[t].min(), rows_imp[t].min()]))
        hi = float(np.nanmax([cleaned[t].max(), rows_imp[t].max()]))
        bins = np.linspace(lo, hi + 1e-9, 21)
        entry = {"target": t, "label": LABELS.get(t, t), "panels": []}
        for d, lab in ((cleaned, "before imputation"), (rows_imp, "after imputation")):
            fac = _hist(d.loc[d.source_provenance == "factory", t], bins)
            lit = _hist(d.loc[d.source_provenance == "literature", t], bins)
            entry["panels"].append({
                "stage": lab,
                "n_factory": int(d.loc[d.source_provenance == "factory", t].notna().sum()),
                "n_literature": int(d.loc[d.source_provenance == "literature", t].notna().sum()),
                "bins": [{"x": _r((bins[i] + bins[i + 1]) / 2, 3), "factory": a, "literature": b}
                         for i, (a, b) in enumerate(zip(fac, lit))]})
        targets_before_after.append(entry)

    stat_cols = [c for c in miss_cols if c != "stca_mixing_stages"]
    mean_sd = []
    for c in stat_cols:
        rng_ = float(rows_imp[c].max() - rows_imp[c].min()) or 1.0
        mn = float(rows_imp[c].min())
        mean_sd.append({"column": c,
                        "before_mean": _r((cleaned[c].mean() - mn) / rng_),
                        "before_sd": _r(cleaned[c].std() / rng_),
                        "after_mean": _r((rows_imp[c].mean() - mn) / rng_),
                        "after_sd": _r(rows_imp[c].std() / rng_),
                        "before_mean_raw": _r(cleaned[c].mean()), "after_mean_raw": _r(rows_imp[c].mean()),
                        "before_sd_raw": _r(cleaned[c].std()), "after_sd_raw": _r(rows_imp[c].std())})

    cc = [c for c in numeric_cols(rows_imp) if rows_imp[c].nunique() > 2]
    corr_before = cleaned[cc].corr().round(3)
    corr_after = rows_imp[cc].corr().round(3)
    correlation = {"columns": cc,
                   "before": [[_r(v, 3) for v in row] for row in corr_before.values.tolist()],
                   "after": [[_r(v, 3) for v in row] for row in corr_after.values.tolist()]}

    ocols = [c for c in TARGETS + ["resin_pct", "hexa_pct_of_resin", "additive_pct_of_resin",
                                   "coating_temp_C", "ca_stearate_pct"] if c in rows_imp]
    boxplots = []
    for c in ocols:
        boxplots.append({"column": c, "groups": [
            {"group": "factory before", **(_box(cleaned.loc[cleaned.source_provenance == "factory", c]) or {})},
            {"group": "literature before", **(_box(cleaned.loc[cleaned.source_provenance == "literature", c]) or {})},
            {"group": "factory after", **(_box(rows_imp.loc[rows_imp.source_provenance == "factory", c]) or {})},
            {"group": "literature after", **(_box(rows_imp.loc[rows_imp.source_provenance == "literature", c]) or {})},
        ]})

    method_check = []
    if check is not None and len(check):
        a = check[check.rows == "all"].pivot(index="column", columns="method", values="MAE_%_of_mean")
        for col, row in a.iterrows():
            vals = {m: _r(row.get(m), 2) for m in ("MissForest", "KNN", "median")}
            best = min((k for k, v in vals.items() if v is not None), key=lambda k: vals[k], default=None)
            method_check.append({"column": col, **vals, "best": best})

    cells_filled = [{"column": c.replace("_imputed", ""), "cells": int(flags[c].sum())}
                    for c in flags.columns if c.endswith("_imputed")]
    return {"missing_pct": missing_pct, "known_vs_imputed": known_vs_imputed,
            "targets_before_after": targets_before_after, "mean_sd": mean_sd,
            "correlation": correlation, "boxplots": boxplots, "method_check": method_check,
            "cells_filled": cells_filled}


# --------------------------------------------------------------------------------------
# Orchestration: merge + impute + aggregate + report
# --------------------------------------------------------------------------------------
def df_records(df: Optional[pd.DataFrame], limit: Optional[int] = None) -> List[Dict[str, Any]]:
    if df is None or len(df) == 0:
        return []
    d = df if limit is None else df.head(limit)
    d = d.replace([np.inf, -np.inf], np.nan).astype(object).where(d.notna(), None)
    return json.loads(d.to_json(orient="records", double_precision=10))


def merge_and_impute(factory_clean: pd.DataFrame, factory_raw: pd.DataFrame,
                     lit_clean: Optional[pd.DataFrame], lit_raw: Optional[pd.DataFrame],
                     out_dir: Path, run_method_check: bool = True,
                     reference: Optional[pd.DataFrame] = None, progress=None) -> Dict[str, Any]:
    t0 = time.time()
    data_dir, tab_dir = out_dir / "data", out_dir / "tables"
    for d in (data_dir, tab_dir):
        d.mkdir(parents=True, exist_ok=True)

    raw_parts = [coerce(factory_raw)] + ([coerce(lit_raw)] if lit_raw is not None else [])
    raw = pd.concat(raw_parts, ignore_index=True)                          # combine_factory_literature.py
    raw.to_csv(data_dir / "combined_factory_literature.csv", index=False, encoding="utf-8-sig")
    cleaned = pd.concat([factory_clean] + ([lit_clean] if lit_clean is not None else []),
                        ignore_index=True)
    cleaned.to_csv(data_dir / "combined_clean_before_imputation.csv", index=False, encoding="utf-8-sig")

    out_before = outlier_table(cleaned, "before imputation")
    X = matrix(cleaned)
    any_missing = bool(X.isna().any().any())
    check = None
    if any_missing and run_method_check:
        if progress:
            progress("hidden-value method check (MissForest vs KNN vs median)")
        check = hidden_value_check(cleaned, progress)
    if progress:
        progress("MissForest imputation")
    F = missforest(X) if any_missing else X.copy()

    rows_imp = cleaned.copy()
    flags = pd.DataFrame({"formulation_id": cleaned.formulation_id})
    for c in X.columns:
        miss = cleaned[c].isna()
        if miss.any():
            flags[f"{c}_imputed"] = miss.astype(int)
            rows_imp.loc[miss, c] = F.loc[miss, c]
    rows_imp["stca_mixing_stages"] = rows_imp["stca_mixing_stages"].round().astype(int)
    rows_imp["organic_content_pct"] = rows_imp["resin_pct"] * (1 + rows_imp["hexa_pct_of_resin"] / 100)
    if not rows_imp[numeric_cols(rows_imp)].notna().all().all():
        raise DataError("Imputation left empty cells; please check the input data.")
    rows_imp.to_csv(data_dir / "combined_rows_imputed.csv", index=False, encoding="utf-8-sig")

    if progress:
        progress("averaging identical literature recipes into formulations")
    final, fflags = aggregate(cleaned, rows_imp, flags)
    final.to_csv(data_dir / "combined_clean_imputed.csv", index=False, encoding="utf-8-sig")
    fflags.to_csv(data_dir / "imputation_flags.csv", index=False, encoding="utf-8-sig")
    out_after = outlier_table(final, "after imputation")
    comparison = compare_with_reference(final, reference)

    stats = []
    for c in [c for c in numeric_cols(cleaned) if cleaned[c].isna().any()]:
        for src in ("factory", "literature", "all"):
            m = (cleaned.source_provenance == src) if src != "all" else pd.Series(True, index=cleaned.index)
            if not m.any():
                continue
            b, a = cleaned.loc[m, c], rows_imp.loc[m, c]
            stats.append({"column": c, "rows": src, "known_before": int(b.notna().sum()),
                          "filled": int(b.isna().sum()), "mean_before": _r(b.mean()),
                          "mean_after": _r(a.mean()), "sd_before": _r(b.std()), "sd_after": _r(a.std()),
                          "min_after": _r(a.min()), "max_after": _r(a.max())})
    stats = pd.DataFrame(stats)
    best = pd.DataFrame()
    if check is not None and len(check):
        best = check[check.rows == "all"].pivot(index="column", columns="method", values="MAE_%_of_mean")
        best["best"] = best.idxmin(axis=1)
        best = best.reset_index()
    cells_filled = (flags.drop(columns="formulation_id").sum().rename("cells_filled").reset_index()
                    .rename(columns={"index": "column"}))

    charts = chart_data(raw, cleaned, rows_imp, final, flags, check)
    elapsed = time.time() - t0
    n_fac = int((final.source_provenance == "factory").sum())
    n_lit = int((final.source_provenance == "literature").sum())
    summary = {
        "rows_raw": int(len(raw)), "rows_cleaned": int(len(cleaned)),
        "rows_imputed_rowlevel": int(len(rows_imp)), "formulations_final": int(len(final)),
        "factory_formulations": n_fac, "literature_formulations": n_lit,
        "literature_rows_before_averaging": int((rows_imp.source_provenance == "literature").sum()),
        "cells_filled": int(flags.drop(columns="formulation_id").sum().sum()),
        "empty_cells_raw": int(raw.isna().sum().sum()),
        "empty_cells_cleaned": int(cleaned[numeric_cols(cleaned)].isna().sum().sum()),
        "empty_cells_final": int(final[numeric_cols(final)].isna().sum().sum()),
        "columns": int(final.shape[1]), "method_check_run": check is not None,
        "literature_included": lit_clean is not None, "seconds": round(elapsed, 1),
    }
    return {"final": final, "flags": fflags, "rows_imp": rows_imp, "cleaned": cleaned, "raw": raw,
            "outliers": pd.concat([out_before, out_after], ignore_index=True), "stats": stats,
            "check": check, "best": best, "cells_filled": cells_filled,
            "comparison": comparison, "charts": charts, "summary": summary}


def write_report_xlsx(path: Path, fac_log: pd.DataFrame, lit_log: Optional[pd.DataFrame],
                      fac_removed: pd.DataFrame, lit_removed: Optional[pd.DataFrame],
                      res: Dict[str, Any]) -> None:
    log = pd.concat([fac_log.assign(dataset="factory")] +
                    ([lit_log.assign(dataset="literature")] if lit_log is not None else []),
                    ignore_index=True)[["dataset", "step", "count", "note"]]
    removed = pd.concat([d for d in (fac_removed, lit_removed) if d is not None and len(d)],
                        ignore_index=True) if any(d is not None and len(d) for d in (fac_removed, lit_removed)) \
        else pd.DataFrame({"note": ["none"]})
    with pd.ExcelWriter(path) as xw:
        log.to_excel(xw, sheet_name="data_cleaning_results", index=False)
        removed.to_excel(xw, sheet_name="values_set_empty", index=False)
        res["outliers"].to_excel(xw, sheet_name="outliers", index=False)
        (res["stats"] if len(res["stats"]) else pd.DataFrame({"note": ["no missing values"]})) \
            .to_excel(xw, sheet_name="before_after_statistics", index=False)
        if res["check"] is not None:
            res["check"].to_excel(xw, sheet_name="imputation_check", index=False)
            res["best"].to_excel(xw, sheet_name="imputation_best_method", index=False)
        res["cells_filled"].to_excel(xw, sheet_name="cells_filled", index=False)
        if res["comparison"] is not None:
            res["comparison"].to_excel(xw, sheet_name="comparison_with_reference", index=False)


def build_zip(files: Dict[str, Path]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for arcname, p in files.items():
            if p is not None and Path(p).exists():
                zf.write(p, arcname)
    return buf.getvalue()


# --------------------------------------------------------------------------------------
# Target-property candidates
# --------------------------------------------------------------------------------------
def target_candidates(df: pd.DataFrame, modelled: List[str]) -> List[Dict[str, Any]]:
    """Every numeric, non-input, non-metadata column is a candidate property."""
    from ..core.schema import INPUT_FEATURES
    out = []
    for c in df.columns:
        if c in META or c in INPUT_FEATURES or not pd.api.types.is_numeric_dtype(df[c]):
            continue
        s = df[c].dropna()
        out.append({"column": c, "label": LABELS.get(c, c),
                    "unit": {"bending_strength_MPa": "MPa", "loi_pct": "%", "afs_fn": "dimensionless"}.get(c, ""),
                    "n": int(len(s)), "min": _r(s.min()), "max": _r(s.max()), "mean": _r(s.mean()),
                    "has_model": c in modelled})
    return out
