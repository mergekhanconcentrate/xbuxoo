# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller


# 固定输入路径，确保只读取现有 pair-analysis CSV。
PROJECT_ROOT = Path(__file__).resolve().parent
ANALYSIS_DATA_PATH = PROJECT_ROOT / "data" / "ko_pep_pair_analysis.csv"


# 读取 analysis data，并把 Date 解析为 DatetimeIndex。
try:
    analysis = pd.read_csv(
        ANALYSIS_DATA_PATH,
        parse_dates=["Date"],
        index_col="Date",
    )
except FileNotFoundError:
    raise RuntimeError(
        f"Pair-analysis data file was not found: {ANALYSIS_DATA_PATH}"
    ) from None
except ValueError as error:
    raise ValueError(f"Could not parse the pair-analysis data: {error}") from None

if analysis.empty:
    raise RuntimeError("Pair-analysis data is empty.")

if analysis.index.isna().any():
    raise ValueError("Pair-analysis data contains invalid dates.")

# 确认 spread column 存在，并转换为 numeric series。
if "spread" not in analysis.columns:
    raise ValueError("Pair-analysis data does not contain a spread column.")

try:
    spread = analysis["spread"].astype("float64")
except (TypeError, ValueError):
    raise ValueError("Spread contains non-numeric values.") from None

# ADF test 前验证 spread 不含 missing 或 infinite values。
if spread.isna().any():
    raise ValueError("Spread contains missing values.")

if not np.isfinite(spread.to_numpy()).all():
    raise ValueError("Spread contains infinite values.")

# 使用 constant regression 和 AIC autolag 运行 Augmented Dickey-Fuller test。
(
    adf_statistic,
    p_value,
    lags_used,
    observations_used,
    critical_values,
    _,
) = adfuller(spread, regression="c", autolag="AIC")

# 输出 test statistics、critical values 和 5% significance-level interpretation。
print(f"ADF statistic: {adf_statistic:.10f}")
print(f"p-value: {p_value:.10f}")
print(f"Lags used: {lags_used}")
print(f"Observations used: {observations_used}")
print("Critical values:")
print(f"1%: {critical_values['1%']:.10f}")
print(f"5%: {critical_values['5%']:.10f}")
print(f"10%: {critical_values['10%']:.10f}")

if p_value < 0.05:
    print("Reject the unit-root null hypothesis at the 5% level.")
else:
    print("Fail to reject the unit-root null hypothesis at the 5% level.")
