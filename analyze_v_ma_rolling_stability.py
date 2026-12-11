# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Exploratory V/MA rolling stability diagnostics; no strategy construction."""

import csv
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint

from test_candidate_pairs import read_pair_csv


PROJECT_ROOT = Path(__file__).resolve().parent
PRICE_PATH = PROJECT_ROOT / "data" / "v_ma_prices.csv"
METADATA_PATH = PROJECT_ROOT / "data" / "v_ma_prices.metadata.json"
RESULTS_DIR = PROJECT_ROOT / "results"
CSV_PATH = RESULTS_DIR / "v_ma_rolling_stability.csv"
REPORT_PATH = RESULTS_DIR / "v_ma_rolling_stability_report.txt"
PVALUE_PLOT_PATH = RESULTS_DIR / "v_ma_rolling_cointegration_pvalue.png"
BETA_PLOT_PATH = RESULTS_DIR / "v_ma_rolling_beta.png"

# 1260 observations 约为 5 trading years，21 observations 约为 1 trading month。
# 两个数值由用户为 exploratory stability analysis 预先指定，不按结果优化。
WINDOW = 1260
STEP = 21
NOMINAL_LEVEL = 0.05


def load_prices():
    source_bytes = PRICE_PATH.read_bytes()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    if (metadata.get("source") != "Tiingo EOD"
            or metadata.get("price_field") != "adjClose"
            or metadata.get("assets") != ["V", "MA"]
            or metadata.get("sha256") != source_hash):
        raise ValueError("Existing V/MA CSV provenance or SHA-256 does not match metadata.")
    # 复用现有 date / numeric / missing / duplicate / finite / positive 验证。
    prices = read_pair_csv(source_bytes, ("V", "MA"))
    if len(prices) < WINDOW:
        raise ValueError(f"At least {WINDOW} observations are required for a complete rolling window.")
    return prices, source_hash


def calculate_windows(prices):
    logs = np.log(prices)
    rows = []
    warning_messages = []
    # Anchor 在最早 observation；不追加 off-grid final window，以保持固定 step。
    for start in range(0, len(prices) - WINDOW + 1, STEP):
        window = logs.iloc[start:start + WINDOW]
        window_start = str(window.index[0].date())
        window_end = str(window.index[-1].date())
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            design = np.column_stack((np.ones(WINDOW), window["MA"].to_numpy()))
            coefficients, _, rank, _ = np.linalg.lstsq(design, window["V"].to_numpy(), rcond=None)
            if rank != 2 or not np.isfinite(coefficients).all():
                raise ValueError(f"Invalid OLS estimate for {window_start} through {window_end}.")
            residuals = window["V"].to_numpy() - design @ coefficients
            if not np.isfinite(residuals).all() or not np.isclose(residuals.mean(), 0.0, atol=1e-10, rtol=0):
                raise ValueError(f"Invalid OLS residuals for {window_start} through {window_end}.")
            statistic, pvalue, critical = coint(
                window["V"], window["MA"], trend="c", autolag="aic"
            )
            if not np.isfinite([statistic, pvalue, *critical]).all() or not 0 <= pvalue <= 1:
                raise ValueError(f"Invalid Engle-Granger output for {window_start} through {window_end}.")
        warning_messages.extend(
            f"{window_start} through {window_end}: {item.category.__name__}: {item.message}"
            for item in captured
        )
        rows.append({
            "window_start": window_start,
            "window_end": window_end,
            "observations": len(window),
            "alpha": float(coefficients[0]),
            "beta": float(coefficients[1]),
            "engle_granger_statistic": float(statistic),
            "engle_granger_pvalue": float(pvalue),
            "critical_value_5pct": float(critical[1]),
            "reject_no_cointegration_at_nominal_5pct": bool(pvalue < NOMINAL_LEVEL),
        })
    return rows, warning_messages


def consecutive_runs(rows):
    # 相邻 evaluation dates 的相同 nominal 判断分组；不是 regime/break detection。
    runs = []
    for index, row in enumerate(rows):
        decision = row["reject_no_cointegration_at_nominal_5pct"]
        if not runs or runs[-1]["reject"] != decision:
            runs.append({"reject": decision, "first": index, "last": index, "count": 1})
        else:
            runs[-1]["last"] = index
            runs[-1]["count"] += 1
    return runs


def classify_evidence(runs):
    # 仅给实际 observed run pattern 一个描述性标签；不设 trading rule 或优化 cutoffs。
    if len(runs) == 1:
        if runs[0]["reject"]:
            return "A. broadly stable evidence across time", "Every evaluated window is below nominal 0.05; this describes persistence, not confirmed stability."
        return "D. little evidence across most windows", "No evaluated window is below nominal 0.05."
    significant_runs = [run for run in runs if run["reject"]]
    if len(significant_runs) == 1 and runs[-1]["reject"]:
        return "B. evidence concentrated mainly in recent windows", "Only the final consecutive block is below nominal 0.05; earlier evaluated windows are not."
    return (
        "C. intermittent / unstable evidence",
        "Nominal rejection occurs in separate blocks with interruptions; the category does not mean most windows lack evidence or that a structural break is proven.",
    )


def create_figures(rows):
    ends = pd.to_datetime([row["window_end"] for row in rows])
    pvalues = [row["engle_granger_pvalue"] for row in rows]
    betas = [row["beta"] for row in rows]

    figure, axis = plt.subplots(figsize=(12, 6), layout="constrained")
    axis.plot(ends, pvalues, linewidth=1.5, marker="o", markersize=3, label="V-on-MA rolling p-value")
    axis.axhline(NOMINAL_LEVEL, color="0.4", linestyle="--", linewidth=1, label="Nominal 0.05 reference")
    axis.set(title="Exploratory Rolling Engle-Granger Diagnostic",
             xlabel="Window end date (1260 observations; step = 21)",
             ylabel="MacKinnon p-value")
    axis.set_ylim(bottom=0, top=min(1.0, max(0.1, max(pvalues) * 1.12)))
    axis.legend()
    axis.grid(True, alpha=0.25)
    figure.savefig(PVALUE_PLOT_PATH, dpi=150)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(12, 6), layout="constrained")
    axis.plot(ends, betas, linewidth=1.5, marker="o", markersize=3, label="OLS beta: log(V) on log(MA)")
    axis.set(title="V/MA Rolling OLS Beta | Exploratory Stability Diagnostic",
             xlabel="Window end date (1260 observations; step = 21)",
             ylabel="Log-log OLS beta (elasticity)")
    axis.legend()
    axis.grid(True, alpha=0.25)
    figure.savefig(BETA_PLOT_PATH, dpi=150)
    plt.close(figure)


def build_report(prices, source_hash, rows, warning_messages):
    pvalues = np.array([row["engle_granger_pvalue"] for row in rows])
    betas = np.array([row["beta"] for row in rows])
    decisions = pvalues < NOMINAL_LEVEL
    runs = consecutive_runs(rows)
    significant_count = int(decisions.sum())
    significant_runs = [run for run in runs if run["reject"]]
    longest_significant_run = max((run["count"] for run in significant_runs), default=0)
    trailing_significant_run = runs[-1]["count"] if runs[-1]["reject"] else 0
    first_significant = next((row["window_end"] for row in rows if row["reject_no_cointegration_at_nominal_5pct"]), None)
    classification, interpretation = classify_evidence(runs)
    first, last = rows[0], rows[-1]
    trailing_observations = len(prices) - ((len(rows) - 1) * STEP + WINDOW)
    lines = [
        "Project Signal - V/MA Exploratory Rolling Stability Report",
        f"Python: {platform.python_version()}",
        "Packages: " + ", ".join(f"{name}=={version(name)}" for name in ("numpy", "pandas", "scipy", "statsmodels", "matplotlib")),
        "Source: existing aligned Tiingo adjClose data (data/v_ma_prices.csv)",
        f"Source SHA-256: {source_hash}",
        f"Source sample: {prices.index.min().date()} through {prices.index.max().date()}; observations={len(prices)}",
        "Validation passed: provenance/hash, parsed ordered daily dates, no duplicates/missing/infinite values, positive prices.",
        "",
        "Methodology (exploratory only):",
        "Natural logarithms; log(V_t) = alpha + beta * log(MA_t) + residual_t.",
        "OLS with intercept is refitted independently within each rolling window using NumPy.",
        f"Pre-specified window: {WINDOW} observations (approximately five trading years).",
        f"Pre-specified step: {STEP} observations (approximately one trading month).",
        "The first window starts at the first observation; subsequent starts advance by exactly 21 observations.",
        "Only complete windows on this fixed grid are evaluated; no off-grid final window is added.",
        f"Source observations after the last evaluated window: {trailing_observations}.",
        f"Adjacent windows share {WINDOW - STEP} observations ({(WINDOW - STEP) / WINDOW:.6%} overlap).",
        'Engle-Granger: coint(log_V, log_MA, trend="c", autolag="aic"); maxlag=None and method="aeg" defaults.',
        "H0: log_V and log_MA are not cointegrated.",
        "Nominal reference level: 5%; reject indicator means raw p-value < 0.05 only.",
        "No multiple-testing correction across rolling windows is performed.",
        "Window length, step, dates and specification are not optimized against results.",
        "",
        "Summary statistics:",
        f"Total rolling windows: {len(rows)}",
        f"First rolling window: {first['window_start']} through {first['window_end']}; observations={first['observations']}",
        f"Last rolling window: {last['window_start']} through {last['window_end']}; observations={last['observations']}",
        f"Minimum p-value: {float(pvalues.min())}",
        f"Maximum p-value: {float(pvalues.max())}",
        f"Median p-value: {float(np.median(pvalues))}",
        f"Windows with nominal p < 0.05: {significant_count} / {len(rows)}",
        f"Proportion with nominal p < 0.05: {float(decisions.mean())} ({decisions.mean():.6%})",
        f"First window end date with nominal p < 0.05: {first_significant or 'none'}",
        f"Longest consecutive block with nominal p < 0.05: {longest_significant_run} evaluated windows",
        f"Final consecutive block with nominal p < 0.05: {trailing_significant_run} evaluated windows",
        f"Minimum beta: {float(betas.min())}",
        f"Maximum beta: {float(betas.max())}",
        f"Median beta: {float(np.median(betas))}",
        f"First-window beta: {first['beta']}",
        f"Last-window beta: {last['beta']}",
        f"Beta range width: {float(betas.max() - betas.min())}",
        "",
        "Chronology of consecutive nominal decisions (window END dates, not proven regimes):",
    ]
    for run in runs:
        label = "p < 0.05" if run["reject"] else "p >= 0.05"
        lines.append(f"{rows[run['first']]['window_end']} through {rows[run['last']]['window_end']}: {label}; {run['count']} consecutive evaluated windows.")

    lines.extend([
        "", "Descriptive interpretation:",
        interpretation,
        f"There are {len(significant_runs)} consecutive blocks below nominal 0.05 and {len(runs) - 1} changes of nominal decision.",
        f"Nominal rejection occurs in {significant_count} of {len(rows)} windows, including the final {trailing_significant_run} consecutive evaluations; persistence within these blocks must be distinguished from the interruptions.",
        f"Rolling beta varies from {float(betas.min())} to {float(betas.max())}, with median {float(np.median(betas))}.",
        f"Beta moves from {first['beta']} in the first window to {last['beta']} in the last; net change={last['beta'] - first['beta']}.",
        "This coefficient path describes variation in the fitted elasticity; it is not a formal parameter-stability test.",
        "Each window refits alpha and beta; recurring low p-values do not establish one constant full-period relationship or hedge coefficient.",
        "No structural-break date is inferred from the minimum p-value, and no historical trading period is selected.",
        "", "Methodological caveats:",
        "- Rolling windows overlap heavily; their p-values and fitted coefficients are dependent.",
        "- Repeated p < 0.05 does not constitute independent repeated evidence or confirmed cointegration regimes.",
        "- The fraction below 0.05 is descriptive, not a probability of true cointegration or a trading success rate.",
        "- This is exploratory analysis selected after screening, not independent confirmation or out-of-sample validation.",
        "- Engle-Granger assumes I(1) inputs; earlier level/difference diagnostics do not prove this assumption for every window.",
        "- Statistical power, deterministic terms, AIC lag selection and window composition affect p-values.",
        "- Nominal decisions and beta variation alone do not prove a structural break or its date.",
        "- This analysis must not be used to retroactively choose a profitable historical period.",
        "- Full-sample and rolling evidence do not establish future profitability; beta is not automatically a share hedge ratio.",
        "- The prior four-pair adjustments remain unchanged; this diagnostic does not override their failure to reject at 5%.",
        "- No Z-scores, trading signals, backtests, strategy thresholds or new pairs are produced.",
        "", "Warnings/errors:",
        *(warning_messages if warning_messages else ["None during statistical calculation or plotting."]),
        "", "Files generated:",
        "- results/v_ma_rolling_stability.csv",
        "- results/v_ma_rolling_cointegration_pvalue.png",
        "- results/v_ma_rolling_beta.png",
        "- results/v_ma_rolling_stability_report.txt",
        "", "Final descriptive classification:",
        classification,
        interpretation,
        f"Read this label alongside the {significant_count}/{len(rows)} nominal rejections, the final {trailing_significant_run}-window block, and the changing beta; it does not erase persistent nominal evidence within blocks.",
        "The category describes the observed run pattern, not a formal statistical decision or proof of stability.",
        "Review this evidence before deciding whether V/MA should continue as an exploratory trading candidate or another pre-specified economically justified pair should be considered; neither decision is implemented.",
    ])
    return "\n".join(lines) + "\n"


def main():
    prices, source_hash = load_prices()
    rows, warning_messages = calculate_windows(prices)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with warnings.catch_warnings(record=True) as plot_warnings:
        warnings.simplefilter("always")
        create_figures(rows)
    warning_messages.extend(f"Plotting: {item.category.__name__}: {item.message}" for item in plot_warnings)
    report = build_report(prices, source_hash, rows, warning_messages)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
