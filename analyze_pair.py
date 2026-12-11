# free signals: https://194-242-56-10.sslip.io/m/gh
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


# 固定输入和输出路径，并定义严格的最终 columns。
PROJECT_ROOT = Path(__file__).resolve().parent
PRICE_DATA_PATH = PROJECT_ROOT / "data" / "ko_pep_prices.csv"
ANALYSIS_DATA_PATH = PROJECT_ROOT / "data" / "ko_pep_pair_analysis.csv"
SCATTER_CHART_PATH = PROJECT_ROOT / "results" / "ko_pep_log_price_scatter.png"
SPREAD_CHART_PATH = PROJECT_ROOT / "results" / "ko_pep_spread.png"
EXPECTED_COLUMNS = ["KO", "PEP"]


# 读取 adjusted-price data，并把 Date 解析为 DatetimeIndex。
try:
    prices = pd.read_csv(
        PRICE_DATA_PATH,
        parse_dates=["Date"],
        index_col="Date",
    )
except FileNotFoundError:
    raise RuntimeError(
        f"Price data file was not found: {PRICE_DATA_PATH}"
    ) from None
except ValueError as error:
    raise ValueError(f"Could not parse the price data: {error}") from None

if prices.empty:
    raise RuntimeError("Price data is empty.")

if prices.index.isna().any():
    raise ValueError("Price data contains invalid dates.")

# 验证 columns、numeric values、duplicate dates、missing values 和正价格。
if list(prices.columns) != EXPECTED_COLUMNS:
    raise ValueError(
        f"Unexpected columns: {list(prices.columns)}; "
        f"expected {EXPECTED_COLUMNS}."
    )

try:
    prices = prices.astype("float64")
except (TypeError, ValueError):
    raise ValueError("Price data contains non-numeric values.") from None

if prices.index.has_duplicates:
    duplicate_dates = prices.index[prices.index.duplicated()].unique()
    raise ValueError(f"Duplicate dates found: {duplicate_dates.tolist()}")

missing_counts = prices.isna().sum()
if missing_counts.any():
    raise ValueError(f"Missing values found: {missing_counts.to_dict()}")

non_positive_counts = prices.le(0).sum()
if non_positive_counts.any():
    raise ValueError(
        f"Non-positive prices found: {non_positive_counts.to_dict()}"
    )

prices = prices.sort_index()

# 对两组 adjusted prices 取 natural logarithms。
log_prices = np.log(prices).rename(
    columns={"KO": "log_KO", "PEP": "log_PEP"}
)

# 计算 log-price correlation 和 daily log-return correlation。
log_price_correlation = log_prices["log_KO"].corr(log_prices["log_PEP"])
daily_log_returns = log_prices.diff().dropna()
daily_return_correlation = daily_log_returns["log_KO"].corr(
    daily_log_returns["log_PEP"]
)

# 使用 NumPy 构建设计矩阵，并估计含 intercept 的 ordinary least squares。
log_ko_values = log_prices["log_KO"].to_numpy()
log_pep_values = log_prices["log_PEP"].to_numpy()
design_matrix = np.column_stack(
    (np.ones(len(log_prices)), log_pep_values)
)
coefficients, _, _, _ = np.linalg.lstsq(
    design_matrix,
    log_ko_values,
    rcond=None,
)
alpha, beta = coefficients

# 将 spread 定义为 OLS regression residual。
spread_values = log_ko_values - design_matrix @ coefficients
spread = pd.Series(spread_values, index=prices.index, name="spread")

# 验证 spread 的完整性、长度和 OLS residual mean。
if spread.isna().any() or not np.isfinite(spread.to_numpy()).all():
    raise ValueError("Spread contains missing or infinite values.")

if len(spread) != len(prices):
    raise ValueError(
        f"Spread length {len(spread)} does not match "
        f"price-data length {len(prices)}."
    )

spread_mean = float(spread.mean())
if not np.isclose(spread_mean, 0.0, atol=1e-10, rtol=0.0):
    raise ValueError(
        f"Mean OLS residual is not approximately zero: {spread_mean}."
    )

spread_standard_deviation = float(spread.std(ddof=1))

# 汇总并保存指定的 pair-analysis columns。
analysis = prices.copy()
analysis["log_KO"] = log_prices["log_KO"]
analysis["log_PEP"] = log_prices["log_PEP"]
analysis["spread"] = spread
analysis = analysis[["KO", "PEP", "log_KO", "log_PEP", "spread"]]
analysis.to_csv(ANALYSIS_DATA_PATH)

# 绘制 log-price scatter plot 和 fitted OLS line，使用默认 colours。
sort_order = np.argsort(log_pep_values)
figure, axis = plt.subplots(figsize=(10, 6))
axis.scatter(
    log_pep_values,
    log_ko_values,
    alpha=0.35,
    s=12,
    label="Observed log prices",
)
axis.plot(
    log_pep_values[sort_order],
    (alpha + beta * log_pep_values)[sort_order],
    linewidth=2,
    label="Fitted OLS line",
)
axis.set_title("KO and PEP Log Adjusted Prices")
axis.set_xlabel("log_PEP")
axis.set_ylabel("log_KO")
axis.legend()
axis.grid(True, alpha=0.3)
figure.tight_layout()
figure.savefig(SCATTER_CHART_PATH, dpi=150)
plt.close(figure)

# 绘制 spread time series，并在 residual mean 处加入水平线。
figure, axis = plt.subplots(figsize=(12, 6))
axis.plot(spread.index, spread, label="Spread")
axis.axhline(
    spread_mean,
    linestyle="--",
    linewidth=1.5,
    label="Mean spread",
)
axis.set_title("KO and PEP OLS Residual Spread")
axis.set_xlabel("Date")
axis.set_ylabel("Spread")
axis.legend()
axis.grid(True, alpha=0.3)
figure.tight_layout()
figure.savefig(SPREAD_CHART_PATH, dpi=150)
plt.close(figure)

# 输出 correlations、OLS estimates、spread statistics 和 artifact paths。
print(
    f"Correlation between KO and PEP log prices: "
    f"{log_price_correlation:.6f}"
)
print(
    f"Correlation between KO and PEP daily log returns: "
    f"{daily_return_correlation:.6f}"
)
print(f"Alpha: {alpha:.10f}")
print(f"Hedge ratio (beta): {beta:.10f}")
print(f"Number of observations: {len(prices)}")
print(f"Spread mean: {spread_mean:.12e}")
print(f"Spread standard deviation: {spread_standard_deviation:.10f}")
print(f"First date: {prices.index.min().date()}")
print(f"Last date: {prices.index.max().date()}")
print(f"Saved scatter chart: {SCATTER_CHART_PATH.resolve()}")
print(f"Saved spread chart: {SPREAD_CHART_PATH.resolve()}")
print(f"Saved analysis CSV: {ANALYSIS_DATA_PATH.resolve()}")
