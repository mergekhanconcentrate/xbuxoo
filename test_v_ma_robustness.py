# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Focused V/MA robustness review using only existing project data/results."""

import csv
import hashlib
from importlib.metadata import version
from io import StringIO
import json
from pathlib import Path
import platform
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from statsmodels.stats.multitest import multipletests
from statsmodels.tsa.stattools import coint

from test_candidate_pairs import read_pair_csv, run_adf


PROJECT_ROOT = Path(__file__).resolve().parent
RESULTS_DIR = PROJECT_ROOT / "results"
SCREENING_PATH = RESULTS_DIR / "candidate_pair_cointegration_summary.csv"
PRICE_PATH = PROJECT_ROOT / "data" / "v_ma_prices.csv"
METADATA_PATH = PROJECT_ROOT / "data" / "v_ma_prices.metadata.json"
REPORT_PATH = RESULTS_DIR / "v_ma_robustness_report.txt"
ADJUSTMENT_PATH = RESULTS_DIR / "multiple_testing_adjustment.csv"
NORMALIZED_PATH = RESULTS_DIR / "v_ma_normalized_prices.png"
SPREAD_PATH = RESULTS_DIR / "v_ma_spread.png"
ALPHA = 0.05
PAIRS = ("V/MA", "XOM/CVX", "HD/LOW", "UPS/FDX")
METHODS = (("bonferroni", "Bonferroni"), ("holm", "Holm"), ("fdr_bh", "Benjamini-Hochberg FDR"))


def load_inputs():
    # 只读取已有 screening；本脚本不下载数据，也不加载 token。
    screening_bytes = SCREENING_PATH.read_bytes()
    screening = list(csv.DictReader(StringIO(screening_bytes.decode("utf-8"))))
    if tuple(row["pair"] for row in screening) != PAIRS:
        raise ValueError("Screening must contain exactly the four pre-specified pairs in order.")
    for row in screening:
        if row["status"] != "ok" or row["pair"] != f"{row['asset_1']}/{row['asset_2']}":
            raise ValueError("Incomplete screening or inconsistent regression direction.")
        pvalue = float(row["engle_granger_pvalue"])
        if not np.isfinite(pvalue) or not 0 <= pvalue <= 1:
            raise ValueError("Screening p-values must be finite and between zero and one.")

    source_bytes = PRICE_PATH.read_bytes()
    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    if metadata.get("source") != "Tiingo EOD" or metadata.get("price_field") != "adjClose" or metadata.get("assets") != ["V", "MA"]:
        raise ValueError("V/MA cache provenance is inconsistent.")
    if metadata.get("sha256") != source_hash or screening[0]["source_sha256"] != source_hash:
        raise ValueError("V/MA CSV SHA-256 does not match metadata and saved screening.")
    prices = read_pair_csv(source_bytes, ("V", "MA"))
    if (len(prices) != int(screening[0]["observations"])
            or str(prices.index.min().date()) != screening[0]["start_date"]
            or str(prices.index.max().date()) != screening[0]["end_date"]):
        raise ValueError("V/MA sample does not match saved screening.")
    return screening, prices, hashlib.sha256(screening_bytes).hexdigest(), source_hash


def adjust_screening(screening):
    pvalues = np.array([float(row["engle_granger_pvalue"]) for row in screening])
    adjusted_rows = [
        {"pair": pair, "family_size": len(PAIRS), "alpha": ALPHA,
         "raw_pvalue": float(pvalue), "nominal_reject_at_5pct": bool(pvalue < ALPHA)}
        for pair, pvalue in zip(PAIRS, pvalues)
    ]
    for method, _ in METHODS:
        reject, adjusted, _, _ = multipletests(pvalues, alpha=ALPHA, method=method, is_sorted=False)
        for row, pvalue, decision in zip(adjusted_rows, adjusted, reject):
            row[f"{method}_adjusted_pvalue"] = float(pvalue)
            row[f"{method}_reject_at_5pct"] = bool(decision)
    return adjusted_rows


def engle_granger(logs, dependent, regressor, label):
    statistic, pvalue, critical = coint(logs[dependent], logs[regressor], trend="c", autolag="aic")
    if not np.isfinite([statistic, pvalue, *critical]).all():
        raise ValueError("Non-finite Engle-Granger output.")
    result = {
        "label": label, "statistic": float(statistic), "pvalue": float(pvalue),
        "critical": [float(value) for value in critical], "reject": bool(pvalue < ALPHA),
        "observations": len(logs), "start_date": str(logs.index.min().date()),
        "end_date": str(logs.index.max().date()),
    }
    lines = [
        label,
        f"Convention: log({dependent}_t) = alpha + beta * log({regressor}_t) + residual_t",
        f"Date range: {result['start_date']} through {result['end_date']}",
        f"Aligned observations: {result['observations']}",
        "H0: The two log-price series are not cointegrated.",
        f"Engle-Granger statistic: {result['statistic']}", f"MacKinnon p-value: {result['pvalue']}",
        *[f"Critical value {level}: {value}" for level, value in zip(("1%", "5%", "10%"), result["critical"])],
        "Nominal 5% interpretation: " + (
            "Reject the no-cointegration null hypothesis." if result["reject"]
            else "Fail to reject the no-cointegration null hypothesis."
        ),
    ]
    return result, lines


def subperiod_diagnostics(logs, label):
    lines = [f"Exploratory integration-order diagnostics: {label}"]
    compatible = True
    for asset in ("V", "MA"):
        level, level_lines = run_adf(f"{label}: log_{asset} level", logs[asset])
        difference, difference_lines = run_adf(f"{label}: Delta log_{asset}", logs[asset].diff().iloc[1:])
        asset_compatible = not level["reject"] and difference["reject"]
        compatible = compatible and asset_compatible
        lines.extend(["", *level_lines, "", *difference_lines,
                      f"{asset}: I(1)-compatible ADF pattern at nominal 5%: {asset_compatible} (diagnostic only)."])
    return compatible, lines


def plot_relationship(prices, spread):
    normalized = prices.div(prices.iloc[0]).mul(100)
    figure, axis = plt.subplots(figsize=(12, 6), layout="constrained")
    for asset in ("V", "MA"):
        axis.plot(normalized.index, normalized[asset], label=asset, linewidth=1.4)
    axis.set(title="V/MA adjusted prices | exploratory view", xlabel="Date",
             ylabel="Normalized adjusted price (first observation = 100)")
    axis.legend()
    axis.grid(True, alpha=0.25)
    figure.savefig(NORMALIZED_PATH, dpi=150)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(12, 6), layout="constrained")
    axis.plot(prices.index, spread, linewidth=1.1, label="Full-sample OLS residual")
    axis.axhline(0, color="0.4", linewidth=0.8, linestyle="--", label="Zero residual")
    axis.set(title="V/MA residual spread | exploratory full-sample OLS only",
             xlabel="Date", ylabel="log(V) - alpha - beta * log(MA)")
    axis.legend()
    axis.grid(True, alpha=0.25)
    figure.savefig(SPREAD_PATH, dpi=150)
    plt.close(figure)


def main():
    screening, prices, screening_hash, source_hash = load_inputs()
    logs = np.log(prices)
    # split 在检验之前按 observation count 固定；不扫描或优化 split dates。
    split_index = len(prices) // 2
    halves = (("First chronological half", logs.iloc[:split_index]),
              ("Second chronological half", logs.iloc[split_index:]))
    lines = [
        "Project Signal - Focused V/MA Robustness Review",
        f"Python: {platform.python_version()}",
        "Packages: " + ", ".join(f"{name}=={version(name)}" for name in ("numpy", "pandas", "scipy", "statsmodels", "matplotlib")),
        "Screening source: results/candidate_pair_cointegration_summary.csv",
        f"Screening SHA-256: {screening_hash}",
        "Prices: data/v_ma_prices.csv (existing aligned Tiingo adjusted-close data)",
        f"Price SHA-256: {source_hash}",
        "Validation passed: provenance, hash, sample, ordered/unique dates, finite/missing-free positive prices.",
        "Only saved screening p-values are adjusted; other candidate tests are not rerun.",
        'Engle-Granger configuration throughout: trend="c", autolag="aic", maxlag=None, method="aeg".',
        'ADF diagnostics: regression="c", autolag="AIC", maxlag=None.',
        "ADF H0: The tested series contains a unit root. Diagnostics do not prove integration order.",
        "All orientation/subperiod decisions below are nominal 5% robustness diagnostics.",
        "",
        "Multiple-testing adjustment: four original candidate hypotheses, alpha=0.05",
        "Bonferroni and Holm target family-wise error; BH targets false discovery rate.",
    ]
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        adjusted = adjust_screening(screening)
        for row in adjusted:
            lines.extend(["", f"Pair: {row['pair']}", f"Raw p-value: {row['raw_pvalue']}",
                          f"Nominal reject at 5%: {row['nominal_reject_at_5pct']}"])
            for method, name in METHODS:
                lines.extend([f"{name} adjusted p-value: {row[f'{method}_adjusted_pvalue']}",
                              f"{name} adjusted reject at 5%: {row[f'{method}_reject_at_5pct']}"])

        forward, forward_lines = engle_granger(logs, "V", "MA", "Full sample: V on MA")
        reverse, reverse_lines = engle_granger(logs, "MA", "V", "Full sample: MA on V")
        if not np.allclose([forward["statistic"], forward["pvalue"]],
                           [float(screening[0]["engle_granger_statistic"]), float(screening[0]["engle_granger_pvalue"])],
                           atol=1e-12, rtol=0):
            raise ValueError("Original orientation does not reproduce saved screening.")
        lines.extend(["", "Direction sensitivity (finite-sample robustness diagnostic)",
                      "Engle-Granger is not perfectly symmetric in finite samples; no direction is selected by its p-value.",
                      "", *forward_lines, "", *reverse_lines])

        lines.extend(["", "Exploratory time stability",
                      f"Fixed split rule: first floor(N/2) observations vs remaining observations; split index={split_index}.",
                      "First differences are calculated within each half; no return crosses the split."])
        subperiods = []
        for label, half in halves:
            compatible, diagnostic_lines = subperiod_diagnostics(half, label)
            result, result_lines = engle_granger(half, "V", "MA", label)
            result["i1_compatible"] = compatible
            subperiods.append(result)
            lines.extend(["", *result_lines, "", *diagnostic_lines])

        design = np.column_stack((np.ones(len(logs)), logs["MA"].to_numpy()))
        coefficients, _, rank, _ = np.linalg.lstsq(design, logs["V"].to_numpy(), rcond=None)
        if rank != 2:
            raise ValueError("Exploratory OLS design is rank deficient.")
        alpha, beta = [float(value) for value in coefficients]
        spread = logs["V"].to_numpy() - design @ coefficients
        if not np.isfinite(spread).all() or not np.isclose(spread.mean(), 0.0, atol=1e-10, rtol=0):
            raise ValueError("Invalid full-sample OLS residuals.")
        lines.extend(["", "Exploratory full-sample OLS only",
                      "log(V_t) = alpha + beta * log(MA_t) + residual_t",
                      f"Alpha: {alpha}", f"Beta: {beta}", f"Residual mean: {float(spread.mean())}",
                      "Beta is a log-log elasticity, not automatically an executable share hedge ratio.",
                      "Full-sample fitting uses future observations relative to historical dates.",
                      "No rolling statistics, Z-scores or trading thresholds are calculated."])
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        plot_relationship(prices, spread)

    lines.extend(["", "Methodological caveats:",
                  "- The adjustment family is exactly the four pre-specified screening hypotheses; KO/PEP history is retained outside this family.",
                  "- These adjustments do not account for the wider research search, subsequent direction checks or subperiod diagnostics.",
                  "- Bonferroni/Holm control family-wise error under arbitrary dependence when input p-values are valid.",
                  "- Standard BH FDR control assumes independence or appropriate positive dependence; this assumption is not established here.",
                  "- V/MA was chosen for review after screening; this is not independent confirmation or out-of-sample validation.",
                  "- Shorter subperiods reduce test power. Different significance outcomes do not establish a structural break or parameter stability.",
                  "- The chronological split is descriptive, not optimized and not an independent strategy-selection rule.",
                  "- ADF patterns only support an I(1) working assumption; failure to reject does not establish the null as true.",
                  "- Cointegration evidence does not establish economic significance, executable positions or profitability.",
                  "- Adjusted-price histories for surviving firms do not eliminate survivorship/selection effects.",
                  "Methods reference: https://www.statsmodels.org/stable/generated/statsmodels.stats.multitest.multipletests.html",
                  "", "Warnings: " + (" | ".join(f"{item.category.__name__}: {item.message}" for item in captured) or "none."),
                  "", "Created outputs:",
                  "- results/multiple_testing_adjustment.csv",
                  "- results/v_ma_normalized_prices.png",
                  "- results/v_ma_spread.png",
                  "- results/v_ma_robustness_report.txt",
                  "", "Evidence classification (no strategy-progression decision):",
                  f"V/MA nominal 5% significance: {adjusted[0]['nominal_reject_at_5pct']} (raw p-value {adjusted[0]['raw_pvalue']})."])
    for method, name in METHODS:
        lines.append(f"V/MA survives {name} at 5%: {adjusted[0][f'{method}_reject_at_5pct']} (adjusted p-value {adjusted[0][f'{method}_adjusted_pvalue']}).")
    if forward["reject"] and reverse["reject"]:
        lines.append("Both orientations give broadly consistent nominal rejection; this does not establish adjusted significance or select a preferred direction.")
    elif forward["reject"] != reverse["reject"]:
        lines.append("Nominal conclusions differ by orientation, indicating direction sensitivity; neither direction is selected based on its p-value.")
    else:
        lines.append("Neither orientation rejects at nominal 5%; directional agreement does not establish cointegration.")
    if all(result["reject"] for result in subperiods):
        lines.append("Both halves reject at nominal 5%, providing descriptive consistency across halves, not proof of structural or parameter stability.")
    elif any(result["reject"] for result in subperiods):
        rejecting = next(result["label"] for result in subperiods if result["reject"])
        lines.append(f"Only {rejecting.lower()} rejects at nominal 5%; evidence is uneven across periods and stability is not established.")
    else:
        lines.append("Neither half rejects at nominal 5%; full-sample rejection is not reproduced within either half, and time stability is not established.")
    lines.append("Subperiod power/sample effects prevent treating this comparison alone as proof of a structural break or concentration of a true relationship.")
    if not all(result["i1_compatible"] for result in subperiods):
        lines.append("At least one half lacks the requested I(1)-compatible diagnostic pattern; its Engle-Granger inference needs additional caution.")
    lines.append("Review the robustness evidence before deciding whether to proceed to spread standardization/Z-score construction; no such next step is implemented.")

    with ADJUSTMENT_PATH.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(adjusted[0]))
        writer.writeheader()
        writer.writerows(adjusted)
    report = "\n".join(lines) + "\n"
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
