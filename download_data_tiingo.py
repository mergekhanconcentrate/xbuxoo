import os
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv


# 固定项目路径、股票、日期范围和 Tiingo End-of-Day API endpoint。
PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = PROJECT_ROOT / "data" / "ko_pep_prices.csv"
TICKERS = ["KO", "PEP"]
START_DATE = "2015-01-01"
END_DATE = "2026-01-01"
TIINGO_API_URL = "https://api.tiingo.com/tiingo/daily"


# 从 .env 加载 token；token 只用于 authorization header，绝不打印或写入 URL。
load_dotenv(PROJECT_ROOT / ".env")
api_token = os.getenv("TIINGO_API_TOKEN")

if not api_token:
    raise RuntimeError(
        "TIINGO_API_TOKEN is missing from the environment or .env file."
    )


# 为单个 ticker 下载并验证 Tiingo adjusted-close records。
def download_ticker(ticker: str, token: str) -> pd.Series:
    print(f"Downloading {ticker} from Tiingo...")

    endpoint = f"{TIINGO_API_URL}/{ticker}/prices"
    headers = {
        "Accept": "application/json",
        "Authorization": f"Token {token}",
    }
    params = {
        "startDate": START_DATE,
        "endDate": END_DATE,
        "format": "json",
    }

    try:
        response = requests.get(
            endpoint,
            headers=headers,
            params=params,
            timeout=30,
        )
    except requests.RequestException as error:
        raise RuntimeError(
            f"Tiingo request failed for {ticker}: "
            f"{type(error).__name__}: {error}"
        ) from None

    # 只报告安全的 HTTP status，不输出 response body 或 authenticated request。
    if response.status_code != 200:
        raise RuntimeError(
            f"Tiingo request failed for {ticker} "
            f"with HTTP status {response.status_code}."
        )

    try:
        records = response.json()
    except ValueError:
        raise RuntimeError(f"Tiingo returned invalid JSON for {ticker}.") from None

    if not isinstance(records, list) or not records:
        raise RuntimeError(f"Tiingo returned no price data for {ticker}.")

    # 每条记录都必须同时包含 date 和 adjClose；raw close 不参与处理。
    dates = []
    adjusted_closes = []

    for row_number, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise RuntimeError(
                f"Tiingo returned an invalid record for {ticker} "
                f"at row {row_number}."
            )
        if "date" not in record or not record["date"]:
            raise RuntimeError(
                f"Tiingo data for {ticker} is missing date "
                f"at row {row_number}."
            )
        if "adjClose" not in record or record["adjClose"] is None:
            raise RuntimeError(
                f"Tiingo data for {ticker} is missing adjClose "
                f"at row {row_number}."
            )

        dates.append(record["date"])
        adjusted_closes.append(record["adjClose"])

    # 把日期转成无时区的 DatetimeIndex，并把 adjusted close 转成数值。
    date_index = pd.to_datetime(dates, utc=True, errors="coerce")
    if date_index.isna().any():
        raise RuntimeError(f"Tiingo returned an invalid date for {ticker}.")

    date_index = date_index.tz_convert(None)
    date_index.name = "Date"

    numeric_prices = pd.to_numeric(adjusted_closes, errors="coerce")
    if pd.isna(numeric_prices).any():
        raise RuntimeError(
            f"Tiingo returned an invalid adjClose value for {ticker}."
        )

    series = pd.Series(
        numeric_prices,
        index=date_index,
        name=ticker,
        dtype="float64",
    ).sort_index()

    if series.index.has_duplicates:
        duplicate_dates = series.index[series.index.duplicated()].unique()
        raise ValueError(
            f"Duplicate dates found for {ticker}: {duplicate_dates.tolist()}"
        )

    return series


# 分别下载 KO 和 PEP，再使用 inner join 仅保留双方共有的交易日。
ko_prices = download_ticker("KO", api_token)
pep_prices = download_ticker("PEP", api_token)
prices = pd.concat([ko_prices, pep_prices], axis=1, join="inner").sort_index()

# 将最终数据严格限制在指定的左闭右开日期区间。
start_timestamp = pd.Timestamp(START_DATE)
end_timestamp = pd.Timestamp(END_DATE)
prices = prices.loc[
    (prices.index >= start_timestamp) & (prices.index < end_timestamp)
]

# 保存前执行 duplicate dates、columns、missing values 和空数据验证。
if prices.index.has_duplicates:
    duplicate_dates = prices.index[prices.index.duplicated()].unique()
    raise ValueError(f"Duplicate dates found: {duplicate_dates.tolist()}")

if list(prices.columns) != TICKERS:
    raise ValueError(
        f"Unexpected final columns: {list(prices.columns)}; expected {TICKERS}."
    )

prices = prices.dropna(how="any")

if prices.empty:
    raise RuntimeError(
        "No complete common KO and PEP observations remain after validation."
    )

# 只有两只股票都成功下载并通过全部验证后，才覆盖目标 CSV。
prices.to_csv(OUTPUT_PATH)

# 输出数据预览和 validation summary，不输出任何 authentication information。
print(prices.head())
print(f"\nNumber of observations: {len(prices)}")
print(f"First date: {prices.index.min().date()}")
print(f"Last date: {prices.index.max().date()}")
print("Missing values:")
print(prices.isna().sum())
print(f"Saved CSV: {OUTPUT_PATH.resolve()}")
print("Data source: Tiingo adjusted close")
