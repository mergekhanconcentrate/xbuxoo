# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Evaluate only the four pre-specified candidate pairs with Tiingo prices."""

import csv
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import time
import warnings

import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv
from statsmodels.tsa.stattools import adfuller, coint


PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"
SUMMARY_PATH = RESULTS_DIR / "candidate_pair_cointegration_summary.csv"
REPORT_PATH = RESULTS_DIR / "candidate_pair_cointegration_report.txt"
START_DATE = "2015-01-01"
END_DATE = "2025-12-31"
SIGNIFICANCE_LEVEL = 0.05
MAX_ATTEMPTS = 2

# 在获取数据和检验前固定名单、顺序、economic rationale 和 regression direction。
CANDIDATES = (
    ("V", "MA", "Dominant global payment networks with highly similar business models."),
    ("XOM", "CVX", "Large US integrated oil majors exposed to similar commodity and macro drivers."),
    ("HD", "LOW", "Dominant US home-improvement retailers with closely related demand drivers."),
    ("UPS", "FDX", "Major US parcel-delivery and logistics competitors."),
)
SUMMARY_COLUMNS = (
    "pair", "asset_1", "asset_2", "economic_rationale", "observations",
    "start_date", "end_date", "engle_granger_statistic", "engle_granger_pvalue",
    "critical_value_1pct", "critical_value_5pct", "critical_value_10pct",
    "reject_no_cointegration_at_5pct", "status", "error", "warnings",
    "price_file", "source_sha256",
)


class CandidateDataError(ValueError):
    """A safe error message containing no credentials or raw API responses."""


def validate_prices(prices: pd.DataFrame, assets: tuple[str, ...]) -> pd.DataFrame:
    if prices.empty:
        raise CandidateDataError("No price observations available in the requested interval.")
    if list(prices.columns) != list(assets):
        raise CandidateDataError("Required asset columns are missing or out of order.")
    if not isinstance(prices.index, pd.DatetimeIndex) or prices.index.isna().any():
        raise CandidateDataError("Missing or invalid dates.")
    if prices.index.has_duplicates:
        raise CandidateDataError("Duplicate dates.")
    if not prices.index.is_monotonic_increasing:
        raise CandidateDataError("Dates are not ordered from earliest to latest.")
    if prices.index.tz is not None or not prices.index.equals(prices.index.normalize()):
        raise CandidateDataError("Expected timezone-free daily dates at midnight.")
    if prices.index.min() < pd.Timestamp(START_DATE) or prices.index.max() > pd.Timestamp(END_DATE):
        raise CandidateDataError("Dates outside the pre-specified sample interval.")
    try:
        prices = prices.astype("float64")
    except (TypeError, ValueError):
        raise CandidateDataError("Non-numeric adjusted-close prices.") from None
    if prices.isna().any().any():
        raise CandidateDataError("Missing adjusted-close prices.")
    if not np.isfinite(prices.to_numpy()).all():
        raise CandidateDataError("Infinite adjusted-close prices.")
    if prices.le(0).any().any():
        raise CandidateDataError("Adjusted-close prices must all be positive.")
    return prices


def download_asset(ticker: str, token: str | None, notes: list[str]) -> pd.DataFrame:
    if not token:
        raise CandidateDataError("TIINGO_API_TOKEN is unavailable; no replacement data used.")
    endpoint = f"https://api.tiingo.com/tiingo/daily/{ticker}/prices"
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            # token 仅进入 authorization header；禁止打印 request/response 或异常正文。
            with requests.get(
                endpoint,
                headers={"Accept": "application/json", "Authorization": f"Token {token}"},
                params={"startDate": START_DATE, "endDate": END_DATE, "format": "json"},
                timeout=(10, 30),
                allow_redirects=False,
            ) as response:
                status = response.status_code
                if status == 200:
                    try:
                        records = response.json()
                    except ValueError:
                        raise CandidateDataError(f"{ticker}: Tiingo returned invalid JSON.") from None
                    break
                failure = f"{ticker}: Tiingo HTTP status {status} (attempt {attempt})."
                retryable = status == 429 or status >= 500
        except requests.RequestException as error:
            failure = f"{ticker}: Tiingo request failed ({type(error).__name__}, attempt {attempt})."
            retryable = True
        notes.append(failure)
        if attempt == MAX_ATTEMPTS or not retryable:
            raise CandidateDataError(failure)
        time.sleep(2)

    if not isinstance(records, list) or not records:
        raise CandidateDataError(f"{ticker}: Tiingo returned no price records.")
    if any(not isinstance(row, dict) or "date" not in row or "adjClose" not in row for row in records):
        raise CandidateDataError(f"{ticker}: Tiingo records require date and adjClose.")
    try:
        dates = pd.DatetimeIndex(pd.to_datetime(
            [row["date"] for row in records], utc=True, errors="raise"
        )).tz_convert(None)
    except (TypeError, ValueError):
        raise CandidateDataError(f"{ticker}: invalid Tiingo dates.") from None
    if dates.isna().any():
        raise CandidateDataError(f"{ticker}: missing Tiingo dates.")
    prices = pd.DataFrame({ticker: [row["adjClose"] for row in records]}, index=dates)
    prices.index.name = "Date"
    prices = prices.loc[(prices.index >= START_DATE) & (prices.index <= END_DATE)].sort_index()
    return validate_prices(prices, (ticker,))


def read_pair_csv(source_bytes: bytes, assets: tuple[str, str]) -> pd.DataFrame:
    try:
        data = pd.read_csv(BytesIO(source_bytes), float_precision="round_trip")
        if list(data.columns) != ["Date", *assets]:
            raise CandidateDataError("Cached CSV must contain Date and the two specified assets.")
        dates = pd.DatetimeIndex(pd.to_datetime(data.pop("Date"), format="%Y-%m-%d", errors="raise"))
        data.index = dates
        data.index.name = "Date"
    except (TypeError, ValueError) as error:
        if isinstance(error, CandidateDataError):
            raise
        raise CandidateDataError("Cached CSV contains invalid dates or malformed data.") from None
    return validate_prices(data, assets)


def load_or_download_pair(assets: tuple[str, str], token: str | None, notes: list[str]):
    stem = "_".join(asset.lower() for asset in assets)
    path = DATA_DIR / f"{stem}_prices.csv"
    metadata_path = DATA_DIR / f"{stem}_prices.metadata.json"
    expected = {
        "source": "Tiingo EOD", "price_field": "adjClose", "assets": list(assets),
        "requested_start_date": START_DATE, "requested_end_date": END_DATE,
    }
    if path.exists() or metadata_path.exists():
        if not path.exists() or not metadata_path.exists():
            raise CandidateDataError("Incomplete CSV/metadata cache; existing files were not overwritten.")
        source_bytes = path.read_bytes()
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeError):
            raise CandidateDataError("Invalid cache metadata; existing files were not overwritten.") from None
        if not isinstance(metadata, dict) or any(metadata.get(key) != value for key, value in expected.items()):
            raise CandidateDataError("Cache provenance does not match the requested Tiingo dataset.")
        if metadata.get("sha256") != hashlib.sha256(source_bytes).hexdigest():
            raise CandidateDataError("Cache SHA-256 mismatch; existing files were not overwritten.")
        prices = read_pair_csv(source_bytes, assets)
        return prices, path, metadata, "validated local Tiingo cache"

    individual = [download_asset(asset, token, notes) for asset in assets]
    prices = pd.concat(individual, axis=1, join="inner").sort_index()
    prices = validate_prices(prices, assets)
    alignment = {
        asset: {
            "observations_before_alignment": len(series),
            "start_date": str(series.index.min().date()),
            "end_date": str(series.index.max().date()),
            "dates_excluded_by_inner_join": len(series) - len(prices),
        }
        for asset, series in zip(assets, individual)
    }
    # CSV 与 metadata 不含 credentials；只有验证通过后才写入新文件。
    source_bytes = prices.to_csv(date_format="%Y-%m-%d", lineterminator="\n").encode("utf-8")
    metadata = {
        **expected, "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "sha256": hashlib.sha256(source_bytes).hexdigest(), "alignment": alignment,
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as output:
        output.write(source_bytes)
    with metadata_path.open("x", encoding="utf-8") as output:
        json.dump(metadata, output, indent=2)
        output.write("\n")
    # 新下载与后续 cache run 使用完全相同的 CSV parsing。
    return read_pair_csv(source_bytes, assets), path, metadata, "downloaded from Tiingo"


def run_adf(label: str, series: pd.Series) -> tuple[dict, list[str]]:
    statistic, pvalue, lags, nobs, critical, _ = adfuller(series, regression="c", autolag="AIC")
    reject = bool(pvalue < SIGNIFICANCE_LEVEL)
    result = {"statistic": float(statistic), "pvalue": float(pvalue), "reject": reject}
    lines = [
        f"ADF diagnostic: {label}", f"ADF statistic: {float(statistic)}",
        f"p-value: {float(pvalue)}", f"Lags used: {lags}", f"Observations used: {nobs}",
        *[f"Critical value {level}: {float(critical[level])}" for level in ("1%", "5%", "10%")],
        "5% diagnostic interpretation: " + (
            "Reject the unit-root null hypothesis." if reject
            else "Fail to reject the unit-root null hypothesis."
        ),
    ]
    if pvalue == 0.0:
        lines.append("p-value 0.0 is a numerical result, not an exact zero probability.")
    return result, lines


def evaluate_pair(asset_1: str, asset_2: str, rationale: str, token: str | None):
    pair = f"{asset_1}/{asset_2}"
    row = dict.fromkeys(SUMMARY_COLUMNS)
    row.update(pair=pair, asset_1=asset_1, asset_2=asset_2, economic_rationale=rationale)
    lines = [f"Pair: {pair}", f"Economic rationale (pre-specified): {rationale}"]
    notes = []
    captured = []
    phase = "data"
    try:
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            prices, path, metadata, mode = load_or_download_pair((asset_1, asset_2), token, notes)
            row.update(
                observations=len(prices), start_date=str(prices.index.min().date()),
                end_date=str(prices.index.max().date()),
                price_file=path.relative_to(PROJECT_ROOT).as_posix(), source_sha256=metadata["sha256"],
            )
            lines.extend([
                f"Data mode: {mode}", f"Price file: {row['price_file']}",
                f"Source SHA-256: {row['source_sha256']}",
                f"Retrieved at UTC: {metadata.get('retrieved_at_utc', 'unavailable')}",
                f"Aligned observations: {len(prices)}",
                f"Date range: {row['start_date']} through {row['end_date']}",
                "Validation passed: ordered daily dates; no duplicates, missing or infinite values; positive prices.",
                "Alignment details: " + json.dumps(metadata.get("alignment", {}), sort_keys=True),
            ])
            if row["start_date"] > "2015-01-02" or row["end_date"] < END_DATE:
                notes.append("Aligned sample is shorter than the original KO/PEP trading-date span; interpret coverage differences.")
            for asset, detail in metadata.get("alignment", {}).items():
                if detail.get("dates_excluded_by_inner_join", 0):
                    notes.append(f"{asset}: {detail['dates_excluded_by_inner_join']} dates excluded by inner join.")

            phase = "analysis"
            logs = np.log(prices)
            diagnostics = {}
            for asset in (asset_1, asset_2):
                diagnostics[asset] = []
                for label, series in (
                    (f"log_{asset} level", logs[asset]),
                    (f"Delta log_{asset}", logs[asset].diff().iloc[1:]),
                ):
                    result, diagnostic_lines = run_adf(label, series)
                    diagnostics[asset].append(result)
                    lines.extend(["", *diagnostic_lines])
            for asset, (level, difference) in diagnostics.items():
                if level["reject"] or not difference["reject"]:
                    notes.append(f"{asset}: ADF diagnostics do not show the usual I(1)-consistent pattern; Engle-Granger assumptions need review.")

            statistic, pvalue, critical = coint(logs[asset_1], logs[asset_2], trend="c", autolag="aic")
            if not np.isfinite([statistic, pvalue, *critical]).all():
                raise ValueError("Non-finite Engle-Granger output.")
            row.update(
                engle_granger_statistic=float(statistic), engle_granger_pvalue=float(pvalue),
                critical_value_1pct=float(critical[0]), critical_value_5pct=float(critical[1]),
                critical_value_10pct=float(critical[2]),
                reject_no_cointegration_at_5pct=bool(pvalue < SIGNIFICANCE_LEVEL), status="ok", error="",
            )
            lines.extend([
                "", "Formal Engle-Granger test",
                f"Convention: log({asset_1}_t) = alpha + beta * log({asset_2}_t) + residual_t",
                "H0: The two log-price series are not cointegrated.",
                f"Engle-Granger statistic: {float(statistic)}", f"MacKinnon p-value: {float(pvalue)}",
                *[f"Critical value {level}: {float(value)}" for level, value in zip(("1%", "5%", "10%"), critical)],
                "5% interpretation: " + (
                    "Reject the no-cointegration null hypothesis." if pvalue < SIGNIFICANCE_LEVEL
                    else "Fail to reject the no-cointegration null hypothesis."
                ),
            ])
    except Exception as error:
        # API exceptions 在 download_asset 中转成安全信息；其他异常仅记录 class。
        message = str(error) if isinstance(error, CandidateDataError) else f"{phase} failed ({type(error).__name__}); no result substituted."
        row.update(status=f"{phase}_error", error=message)
        lines.extend(["", f"Status: {row['status']}", f"Error: {message}", "Uncomputed test fields remain blank, not False or zero."])
    notes.extend(f"{item.category.__name__}: {item.message}" for item in captured)
    row["warnings"] = " | ".join(notes)
    lines.extend(["", "Warnings/notes: " + (row["warnings"] or "none.")])
    return row, lines


def main() -> int:
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    token = os.getenv("TIINGO_API_TOKEN")
    lines = [
        "Project Signal - Pre-specified Candidate Pair Cointegration Report",
        f"Requested sample: {START_DATE} through {END_DATE} (inclusive)",
        "Fixed order and directions: V/MA, XOM/CVX, HD/LOW, UPS/FDX.",
        "Economic rationales were specified before testing; results are not ranked.",
        f"Python: {platform.python_version()}",
        "Packages: " + ", ".join(f"{name}=={version(name)}" for name in ("numpy", "pandas", "scipy", "statsmodels", "requests", "python-dotenv")),
        'ADF diagnostics: regression="c", autolag="AIC", maxlag=None (default).',
        "ADF H0: The tested series contains a unit root. These are diagnostics, not proof of integration order.",
        'Engle-Granger: coint(log_asset_1, log_asset_2, trend="c", autolag="aic").',
        "Engle-Granger defaults: method='aeg', maxlag=None.",
        "Significance level: nominal 5%, unadjusted for multiple testing.",
        "Tiingo source: https://www.tiingo.com/documentation/end-of-day",
        "Price field: adjClose. Only common dates are used; no filling or interpolation.",
        "",
        "Methodological caveats:",
        "- Four pre-specified comparisons still introduce multiple-testing risk; the wider research history also includes KO/PEP.",
        "- No multiplicity correction is applied to the requested nominal 5% decisions.",
        "- ADF diagnostics have limited power; Engle-Granger assumes I(1) inputs.",
        "- Failure to reject does not prove no cointegration; rejection does not prove profitability.",
        "- Full-sample results depend on direction, deterministic terms, lags, sample coverage and structural stability.",
        "- Current adjusted data and surviving companies do not form a point-in-time universe or out-of-sample validation.",
        "- KO/PEP remains the first formally tested, failed candidate; no Z-scores or backtests follow from this run.",
    ]
    rows = []
    for asset_1, asset_2, rationale in CANDIDATES:
        print(f"Evaluating pre-specified pair {asset_1}/{asset_2}...", flush=True)
        row, pair_lines = evaluate_pair(asset_1, asset_2, rationale, token)
        rows.append(row)
        lines.extend(["", "=" * 72, *pair_lines])
        print(f"{row['pair']}: status={row['status']}, statistic={row['engle_granger_statistic']}, p-value={row['engle_granger_pvalue']}, reject_at_5pct={row['reject_no_cointegration_at_5pct']}", flush=True)
        if row["error"]:
            print(f"Error: {row['error']}", flush=True)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with SUMMARY_PATH.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Saved results/candidate_pair_cointegration_summary.csv", flush=True)
    print("Saved results/candidate_pair_cointegration_report.txt", flush=True)
    return 0 if all(row["status"] == "ok" for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
