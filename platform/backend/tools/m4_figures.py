"""Redraw the Module 4 result figures with complete names, units and axis labels.

Run once after module4_results is updated (needs matplotlib; not needed by the GUI at run time):
    python tools/m4_figures.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "module4_results"
REF = ROOT / "models_v4" / "reference_391_formulations.csv"

T = ["bending_strength_MPa", "loi_pct", "afs_fn"]
NAME = {"bending_strength_MPa": "Bending Strength [MPa]", "loi_pct": "Loss on Ignition (LOI) [%]",
        "afs_fn": "American Foundry Society Grain Fineness Number (AFS GFN) [dimensionless]"}
SHORT = NAME
MODEL = {"Hybrid": "Hybrid Ensemble", "Basic": "Basic DNN", "Large": "Large DNN", "Wide": "Wide DNN"}
METHOD = {
    "Ensemble + normalised conformal (SELECTED)": "Deep Neural Network (DNN) ensemble + normalised conformal prediction (selected)",
    "Ensemble raw Gaussian (uncalibrated)": "DNN ensemble, raw Gaussian interval (not calibrated)",
    "Module 2 single model + constant conformal": "Single DNN (AI Inverse Design model) + constant-width conformal prediction",
}
STRAT = {"random": ("Random selection", "#6b7280"), "uncertainty": ("Uncertainty sampling", "#f97316"),
         "bo": ("Bayesian Optimization (BO)", "#dc2626"), "hybrid": ("Hybrid (BO + uncertainty sampling)", "#2563eb")}
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "Liberation Serif", "DejaVu Serif"], "font.size": 12, "axes.titlesize": 12, "axes.labelsize": 11, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.3, "savefig.dpi": 200})


def wrap(s: str, n: int = 46) -> str:
    out, line = [], ""
    for w in s.split():
        if len(line) + len(w) + 1 > n:
            out.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    return "\n".join(out + [line])


def save(fig, path: Path):
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    print("wrote", path.relative_to(ROOT))


def uncertainty(model: str):
    d = M4 / "4.1_Uncertainty" / model
    cmp_ = pd.read_csv(d / "Tables" / "03_uncertainty_method_comparison.csv")
    pred = pd.read_csv(d / "Tables" / "05_test_predictions_with_intervals.csv")
    n = len(pred)
    m = MODEL[model]
    # 01 coverage
    fig, ax = plt.subplots(1, 3, figsize=(18, 6.2))
    cols = {"Ensemble + normalised conformal (SELECTED)": "#1f77b4", "Ensemble raw Gaussian (uncalibrated)": "#ff7f0e",
            "Module 2 single model + constant conformal": "#2ca02c"}
    for a, t in zip(ax, T):
        for meth, c in cols.items():
            s = cmp_[(cmp_.method == meth) & (cmp_.target == t)].sort_values("nominal_coverage")
            a.plot(s.nominal_coverage, s.test_coverage, "o-", color=c, label=wrap(METHOD[meth], 52))
        a.plot([0.6, 1.0], [0.6, 1.0], "k--", lw=1.2, label="Ideal calibration (test coverage = nominal coverage)")
        a.set_title(wrap(f"{m}: {NAME[t]}", 50))
        a.set_xlabel("Nominal coverage of the prediction interval [fraction]")
        a.set_ylabel(f"Test coverage [fraction] (n = {n} test formulations)")
    h, l = ax[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, fontsize=10, frameon=False, bbox_to_anchor=(0.5, -0.08))
    save(fig, d / "Graphs" / "01_coverage_nominal_vs_test.png")
    # 02 test predictions with 90 % interval
    fig, ax = plt.subplots(1, 3, figsize=(18, 6.2))
    for a, t in zip(ax, T):
        pr = pred[pred[f"{t}_actual"].notna()]
        x, y = pr[f"{t}_actual"], pr[f"{t}_pred_mean"]
        lo, hi, ins = pr[f"{t}_pi90_low"], pr[f"{t}_pi90_high"], pr[f"{t}_inside_pi90"].astype(bool)
        a.vlines(x, lo, hi, color="#9ca3af", lw=1.2, label="Calibrated 90 % prediction interval (PI)")
        a.scatter(x[ins], y[ins], s=26, color="#1f77b4", zorder=3, label="Measured value inside the 90 % PI")
        a.scatter(x[~ins], y[~ins], s=26, color="#dc2626", zorder=3, label="Measured value outside the 90 % PI")
        lim = [min(x.min(), lo.min()), max(x.max(), hi.max())]
        a.plot(lim, lim, "k--", lw=1.2, label="Ideal prediction (predicted = measured)")
        a.set_title(wrap(f"{m}: {NAME[t]} — coverage {100 * ins.mean():.0f} %", 50))
        a.set_xlabel(wrap(f"Measured {SHORT[t]}", 55))
        a.set_ylabel(wrap(f"Predicted {SHORT[t]} (ensemble mean)", 45))
    h, l = ax[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, fontsize=10, frameon=False, bbox_to_anchor=(0.5, -0.06))
    save(fig, d / "Graphs" / "02_test_predictions_90pct_intervals.png")
    # 03 sigma vs abs error
    fig, ax = plt.subplots(1, 3, figsize=(18, 5.8))
    for a, t in zip(ax, T):
        err = (pred[f"{t}_actual"] - pred[f"{t}_pred_mean"]).abs()
        a.scatter(pred[f"{t}_calibrated_sigma"], err, s=26, color="#1f77b4", label="Test formulation")
        rho = cmp_[(cmp_.method == "Ensemble + normalised conformal (SELECTED)") & (cmp_.target == t)].spearman_sigma_vs_abs_error.iloc[0]
        a.set_title(wrap(f"{m}: {NAME[t]} — Spearman correlation ρ = {rho:.2f}", 50))
        a.set_xlabel(wrap(f"Calibrated standard deviation σ of the prediction, {SHORT[t]}", 55))
        a.set_ylabel(wrap(f"Absolute prediction error |measured − predicted|, {SHORT[t]}", 45))
    save(fig, d / "Graphs" / "03_sigma_vs_abs_error_test.png")


def doe(tag: str):
    d = M4 / "4.3_Next_DOE" / "Hybrid" / tag
    pool = pd.read_csv(d / "Tables" / "01_pool_top200_by_EI.csv")
    batch = pd.read_csv(d / "Tables" / "02_next_doe_batch.csv")
    req = json.loads((d / "run_config.json").read_text())["request"]
    ref = pd.read_csv(REF)
    pairs = [(T[0], T[1]), (T[0], T[2]), (T[1], T[2])]
    fig, ax = plt.subplots(1, 3, figsize=(18, 6.2))
    bo = batch[batch.purpose.str.startswith("BO")]
    ex = batch[~batch.purpose.str.startswith("BO")]
    for a, (x, y) in zip(ax, pairs):
        a.scatter(ref[x], ref[y], s=12, color="#9ca3af", alpha=0.7, label="Measured formulations (corrected data, 391)")
        a.scatter(pool[f"{x}_pred_mean"], pool[f"{y}_pred_mean"], s=10, color="#1f77b4", alpha=0.35,
                  label="Top 200 candidate recipes of the pool (predicted, Hybrid Ensemble)")
        a.scatter(bo[f"{x}_pred_mean"], bo[f"{y}_pred_mean"], s=190, marker="*", color="#ec4899", edgecolor="k", zorder=4,
                  label="Candidate DOE recipe: Bayesian Optimization (BO), probability of hit")
        a.scatter(ex[f"{x}_pred_mean"], ex[f"{y}_pred_mean"], s=120, marker="D", color="#f59e0b", edgecolor="k", zorder=4,
                  label="Candidate DOE recipe: exploration (largest uncertainty)")
        a.scatter([req[x]], [req[y]], s=260, marker="+", color="#16a34a", linewidths=2.5, zorder=5, label="Requested (desired) property values")
        a.set_xlabel(wrap(SHORT[x], 55))
        a.set_ylabel(wrap(SHORT[y], 45))
        a.set_title(wrap(f"{SHORT[y]} vs {SHORT[x]}", 55))
    h, l = ax[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=3, fontsize=10, frameon=False, bbox_to_anchor=(0.5, -0.1))
    fig.suptitle(f"Next experiments (Design of Experiments, DOE) in the property space — Hybrid Ensemble, scenario “{tag}”", y=1.02)
    save(fig, d / "Graphs" / "01_batch_in_property_space.png")


def loop():
    d = M4 / "4.4_Simulated_Loop" / "Hybrid"
    lc = pd.read_csv(d / "Tables" / "02_learning_curves_mean_std.csv")
    cfg = json.loads((d / "run_config.json").read_text())
    panels = [(f"test_r2_{t}", f"Test coefficient of determination (R²), {SHORT[t].split(' [')[0]}", (-0.2, 1.0)) for t in T] + [
        ("test_min_r2", "Test coefficient of determination (R²), worst of the three properties", (-0.2, 1.0)),
        ("test_mean_sigma_norm", "Mean calibrated standard deviation σ on the test set [training SD units]", None),
        ("hits_acquired", "New recipes meeting the request acquired [count]", None)]
    for req, rv in cfg["requests"].items():
        sub = lc[lc.request == req]
        fig, ax = plt.subplots(2, 3, figsize=(19, 10))
        for a, (col, ttl, ylim) in zip(ax.flat, panels):
            for s, (lab, c) in STRAT.items():
                q = sub[sub.strategy == s].sort_values("n_labelled")
                a.plot(q.n_labelled, q[f"{col}_mean"], "o-", ms=3.5, color=c, label=lab)
                a.fill_between(q.n_labelled, q[f"{col}_mean"] - q[f"{col}_std"], q[f"{col}_mean"] + q[f"{col}_std"], color=c, alpha=0.12)
            if col.startswith("test_") and "r2" in col:
                a.axhline(0.88, color="k", ls="--", lw=1, label="R² = 0.88 reference")
            if ylim:
                a.set_ylim(*ylim)
            a.set_title(wrap(ttl, 55))
            a.set_xlabel("Number of labelled recipes (initial 20 + 6 per round)")
            a.set_ylabel(wrap(ttl.split(",")[0] if "R²" in ttl else ttl, 40))
        h, l = ax[0, 0].get_legend_handles_labels()
        fig.legend(h, l, loc="lower center", ncol=5, fontsize=11, frameon=False, bbox_to_anchor=(0.5, -0.04))
        name = "request of the AI Inverse Design module" if req == "module2_request" else "rare request (few matching recipes)"
        vals = ", ".join(f"{SHORT[t].split(' [')[0]} = {v:g}" for t, v in rv.items())
        fig.suptitle(wrap(f"Simulated closed loop, Hybrid Ensemble — {name}: {vals} (5 replicates, mean ± 1 standard deviation)", 140), y=1.03)
        save(fig, d / "Graphs" / f"01_learning_curves_{req}.png")


if __name__ == "__main__":
    for m in ("Hybrid", "Large", "Wide", "Basic"):
        uncertainty(m)
    for tag in ("default",):
        doe(tag)
    loop()
