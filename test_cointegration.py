# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Run KO/PEP integration-order diagnostics and formal cointegration testing."""

import hashlib
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
import platform
import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller, coint


PROJECT_ROOT = Path(__file__).resolve().parent
PRICE_DATA_PATH = PROJECT_ROOT / "data" / "ko_pep_prices.csv"
RESULTS_PATH = PROJECT_ROOT / "results" / "ko_pep_cointegration_results.txt"
SIGNIFICANCE_LEVEL = 0.05


def load_prices(path: Path) -> tuple[pd.DataFrame, str]:
    # 从同一份 bytes 计算 SHA-256 并读取数据；不写入 source CSV。
    source_bytes = path.read_bytes()
    data = pd.read_csv(BytesIO(source_bytes))
    if data.empty:
        raise ValueError("Price data is empty.")

    missing_columns = {"Date", "KO", "PEP"} - set(data.columns)
    if missing_columns:
        raise ValueError(f"Missing required columns: {sorted(missing_columns)}.")

    try:
        dates = pd.DatetimeIndex(
            pd.to_datetime(data["Date"], format="%Y-%m-%d", errors="raise"),
            name="Date",
        )
    except (TypeError, ValueError) as error:
        raise ValueError(f"Could not parse Date values: {error}") from None
    if dates.isna().any():
        raise ValueError("Price data contains missing or invalid dates.")
    if dates.has_duplicates:
        raise ValueError("Price data contains duplicate dates.")
    if not dates.is_monotonic_increasing:
        raise ValueError("Price dates must be ordered from earliest to latest.")

    try:
        prices = data[["KO", "PEP"]].astype("float64")
    except (TypeError, ValueError):
        raise ValueError("KO or PEP contains non-numeric prices.") from None
    prices.index = dates
    if prices.isna().any().any():
        raise ValueError("Price data contains missing values.")
    if not np.isfinite(prices.to_numpy()).all():
        raise ValueError("Price data contains infinite values.")
    if prices.le(0).any().any():
        raise ValueError("All KO and PEP prices must be positive.")

    return prices, hashlib.sha256(source_bytes).hexdigest()


def adf_diagnostic(label: str, series: pd.Series) -> list[str]:
    statistic, p_value, lags, observations, critical_values, _ = adfuller(
        series, regression="c", autolag="AIC"
    )
    interpretation = (
        "Reject the unit-root null hypothesis at the 5% level."
        if p_value < SIGNIFICANCE_LEVEL
        else "Fail to reject the unit-root null hypothesis at the 5% level."
    )
    lines = [
        f"ADF diagnostic: {label}",
        f"ADF statistic: {float(statistic)}",
        f"p-value: {float(p_value)}",
        f"Lags used: {lags}",
        f"Observations used: {observations}",
        "Critical values:",
        *[f"  {level}: {float(critical_values[level])}" for level in ("1%", "5%", "10%")],
        f"5% diagnostic interpretation: {interpretation}",
    ]
    if p_value == 0.0:
        lines.append(
            "A reported p-value of 0.0 is a numerical result, not an exact zero probability."
        )
    return lines


def main() -> None:
    prices, source_hash = load_prices(PRICE_DATA_PATH)
    # 使用 natural logarithms；first differences 只移除差分产生的第一项。
    log_KO = np.log(prices["KO"])
    log_PEP = np.log(prices["PEP"])
    lines = [
        "Project Signal - KO/PEP Cointegration Results",
        "Source: existing Tiingo EOD adjusted-close CSV (data/ko_pep_prices.csv)",
        f"Source SHA-256: {source_hash}",
        f"Python: {platform.python_version()}",
        "Packages: " + ", ".join(
            f"{name}=={version(name)}" for name in ("numpy", "pandas", "scipy", "statsmodels")
        ),
        f"Date range: {prices.index.min().date()} through {prices.index.max().date()}",
        f"Number of observations: {len(prices)}",
        "Validation: dates parsed and ordered; KO/PEP present; no duplicate dates,",
        "missing values or infinite values; all prices positive.",
        "Transformation: natural logarithms; first differences use consecutive observations.",
        "Significance level: 5% (0.05)",
        "",
        "Individual-series ADF diagnostics (not formal cointegration tests)",
        'Configuration: regression="c", autolag="AIC", maxlag=None (library default)',
        "H0 for each ADF diagnostic: the tested series contains a unit root.",
    ]

    # 收集并在 terminal 和结果文件中报告统计调用产生的所有 warnings。
    with warnings.catch_warnings(record=True) as captured_warnings:
        warnings.simplefilter("always")
        for label, series in (
            ("log_KO level", log_KO),
            ("first difference of log_KO (Delta log_KO)", log_KO.diff().iloc[1:]),
            ("log_PEP level", log_PEP),
            ("first difference of log_PEP (Delta log_PEP)", log_PEP.diff().iloc[1:]),
        ):
            lines.extend(["", *adf_diagnostic(label, series)])

        # 保持 KO 为 dependent variable、PEP 为 regressor 的项目约定。
        statistic, p_value, critical_values = coint(
            log_KO, log_PEP, trend="c", autolag="aic"
        )

    interpretation = (
        "Reject the no-cointegration null hypothesis at the 5% level."
        if p_value < SIGNIFICANCE_LEVEL
        else "Fail to reject the no-cointegration null hypothesis at the 5% level."
    )
    lines.extend([
        "",
        "Formal Engle-Granger cointegration test",
        "Convention: log(KO_t) = alpha + beta * log(PEP_t) + residual_t",
        'Configuration: coint(log_KO, log_PEP, trend="c", autolag="aic")',
        "Defaults: method='aeg', maxlag=None",
        "H0: log_KO and log_PEP are not cointegrated.",
        f"Engle-Granger test statistic: {float(statistic)}",
        f"MacKinnon p-value: {float(p_value)}",
        "Critical values:",
        *[f"  {level}: {float(value)}" for level, value in zip(("1%", "5%", "10%"), critical_values)],
        f"5% interpretation: {interpretation}",
        "",
        "Methodological caveats:",
        "- ADF diagnostics have limited power; they do not prove the integration order.",
        "- Engle-Granger inference assumes I(1) inputs and accounts for estimated residuals.",
        "- Failure to reject does not prove no cointegration exists.",
        "- Results depend on sample, deterministic terms, lag selection and structural stability.",
        "- This is full-sample inference; it is not out-of-sample validation.",
        "- Correlation does not imply cointegration; rejection would not prove profitability.",
        "- The log-log beta is an elasticity, not automatically an executable share hedge ratio.",
        "",
    ])
    if captured_warnings:
        lines.append("Warnings during statistical tests:")
        lines.extend(
            f"- {item.category.__name__}: {item.message}" for item in captured_warnings
        )
    else:
        lines.append("Warnings during statistical tests: none.")

    lines.append("Results file: results/ko_pep_cointegration_results.txt")
    report = "\n".join(lines) + "\n"
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
