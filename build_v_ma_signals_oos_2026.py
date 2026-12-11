# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""First sequential 2026 V/MA evaluation: frozen development logic, Tiingo EOD.

The freeze audit is written before the first 2026 request. Existing development
artifacts are immutable. Successful 2026 snapshots are cached, never refreshed
silently. No token, authenticated request, or raw error response is printed.
"""

from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import time
import warnings

import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv

from build_v_ma_signals import build_features, apply_state_machine, load_inputs
from backtest_v_ma_development import sha256, require, validate_saved_signals
from backtest_v_ma_development_fixed_units import SCENARIOS


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
AUDIT = RESULTS / "v_ma_oos_2026_freeze_audit.json"
PRICE = DATA / "v_ma_prices_oos_2026.csv"
PRICE_META = DATA / "v_ma_prices_oos_2026.metadata.json"
SIGNALS = DATA / "v_ma_signals_oos_2026.csv"
SIGNAL_META = DATA / "v_ma_signals_oos_2026.metadata.json"
REPORT = RESULTS / "v_ma_oos_2026_signal_report.txt"
SPEC_HASH = "bb880d89a1934f2f5eb01dcff29f5732bb19a49fae33bf8bec4e10683be4fbea"
GENERATOR_HASH = "d6024c8dd8adbf02152802f2aba3f062a84459097af3b7c4bafe22087095dda9"
ENGINE_HASH = "18d5c81992b149dec5c5a0ac1a6e519ed24286c1c35d24f64ae321e243a5b5a6"
START = "2026-01-01"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def confirm_freeze(config):
    require(sha256(ROOT / "STRATEGY_SPEC_VMA.md") == SPEC_HASH, "Frozen specification changed.")
    require(sha256(ROOT / "build_v_ma_signals.py") == GENERATOR_HASH, "Development signal logic changed.")
    require(sha256(ROOT / "backtest_v_ma_development_fixed_units.py") == ENGINE_HASH, "Authoritative execution logic changed.")
    require(SCENARIOS == (("gross", 0.0), ("net_5bps", 0.0005), ("net_10bps", 0.001)), "Cost scenarios changed.")
    if AUDIT.exists():
        audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        require(audit["spec_sha256"] == SPEC_HASH and audit["generator_sha256"] == GENERATOR_HASH
                and audit["engine_sha256"] == ENGINE_HASH and audit["signal_parameters"] == config,
                "Existing freeze audit mismatch.")
    else:
        # No OOS file is read before creating this record.
        require(not PRICE.exists() and not PRICE_META.exists() and not SIGNALS.exists(),
                "OOS files predate freeze audit; manual chronology review required.")
        files = [p for p in ROOT.iterdir() if p.is_file() and p.name != ".env"]
        files += [p for folder in (DATA, RESULTS) for p in folder.iterdir() if p.is_file()]
        audit = {
            "verified_at_utc": utc_now(), "spec_sha256": SPEC_HASH,
            "generator_sha256": GENERATOR_HASH, "engine_sha256": ENGINE_HASH,
            "signal_parameters": config, "cost_scenarios": dict(SCENARIOS),
            "execution": "signal close t; execute close t+1; fixed units; each leg 0.5 * own pre-cost equity",
            "oos_initial_state": "FLAT; equity 1; reset trade IDs; no inherited 2025 order or position",
            "prior_2026_use": "Project history records no 2026 market data in pair selection or parameter setting.",
            "original_file_hashes": [{"Path": str(p.relative_to(ROOT)), "Hash": sha256(p)} for p in files
                                     if p.name not in ("build_v_ma_signals_oos_2026.py", "backtest_v_ma_oos_2026_fixed_units.py")],
        }
        with AUDIT.open("x", encoding="utf-8") as out:
            json.dump(audit, out, indent=2)
            out.write("\n")
    print("FREEZE CONFIRMED before 2026 price loading: unchanged VMA_SIGNAL_V1, 252/60/ddof1, entry2/exit0.5/hold20, next-close/fixed units, 0/5/10 bps.", flush=True)
    return audit


def validate_oos_prices(prices, assets, end):
    require(not prices.empty and list(prices.columns) == list(assets), "Empty data or incorrect asset columns.")
    idx = prices.index
    require(isinstance(idx, pd.DatetimeIndex) and not idx.isna().any() and idx.is_unique,
            "Invalid/missing/duplicate OOS dates.")
    require(idx.is_monotonic_increasing and idx.tz is None and idx.equals(idx.normalize()),
            "OOS dates must be ordered, timezone-free daily dates.")
    require(idx.min() >= pd.Timestamp(START) and idx.max() <= pd.Timestamp(end)
            and (idx.year == 2026).all(), "Price date outside completed 2026 cutoff.")
    prices = prices.astype(float)
    require(np.isfinite(prices.to_numpy()).all() and prices.gt(0).all().all(),
            "Missing, infinite, non-numeric or non-positive adjusted close.")
    return prices


def read_oos_csv(path, end):
    data = pd.read_csv(path, float_precision="round_trip")
    data.index = pd.DatetimeIndex(pd.to_datetime(data.pop("Date"), format="%Y-%m-%d", errors="raise"))
    data.index.name = "Date"
    return validate_oos_prices(data, ("V", "MA"), end)


def fetch_asset(ticker, token, end, metadata):
    """Same Tiingo endpoint/header, timeout and bounded retry as candidate pipeline."""
    raw_path = DATA / f"{ticker.lower()}_oos_2026_tiingo_raw.json"
    if raw_path.exists():
        recorded = metadata.get("raw_sources", {}).get(ticker)
        if recorded:
            require(sha256(raw_path) == recorded["sha256"], f"{ticker}: raw cache checksum mismatch.")
        records = json.loads(raw_path.read_text(encoding="utf-8"))
    else:
        endpoint = f"https://api.tiingo.com/tiingo/daily/{ticker}/prices"
        for attempt in (1, 2):
            try:
                with requests.get(endpoint,
                                  headers={"Accept": "application/json", "Authorization": f"Token {token}"},
                                  params={"startDate": START, "endDate": end, "format": "json"},
                                  timeout=(10, 30), allow_redirects=False) as response:
                    status = response.status_code
                    if status == 200:
                        try:
                            records = response.json()
                        except ValueError:
                            raise ValueError(f"{ticker}: Tiingo returned invalid JSON.") from None
                        break
                    failure = f"{ticker}: Tiingo HTTP {status}; attempt {attempt}."
                    retryable = status == 429 or status >= 500
            except requests.RequestException as error:
                failure = f"{ticker}: Tiingo {type(error).__name__}; attempt {attempt}."
                retryable = True
            metadata["warnings"].append(failure)
            if attempt == 2 or not retryable:
                raise ValueError(failure)
            time.sleep(2)
    require(isinstance(records, list) and len(records) > 0, f"{ticker}: no Tiingo records; no substitute data used.")
    require(all(isinstance(row, dict) and "date" in row and "adjClose" in row for row in records),
            f"{ticker}: records require date and adjClose.")
    dates = pd.DatetimeIndex(pd.to_datetime([r["date"] for r in records], utc=True, errors="raise")).tz_convert(None)
    prices = pd.DataFrame({ticker: [r["adjClose"] for r in records]}, index=dates)
    prices.index.name = "Date"
    if not prices.index.is_monotonic_increasing:
        metadata["warnings"].append(f"{ticker}: source dates sorted chronologically before validation.")
        prices = prices.sort_index()
    prices = validate_oos_prices(prices, (ticker,), end)
    if not raw_path.exists():
        # Only validated successful market-data records; never error bodies or credentials.
        with raw_path.open("x", encoding="utf-8") as out:
            json.dump(records, out, indent=2, allow_nan=False)
            out.write("\n")
    metadata.setdefault("raw_sources", {})[ticker] = {"path": str(raw_path.relative_to(ROOT)), "sha256": sha256(raw_path)}
    write_json(PRICE_META, metadata)
    return prices


def load_or_acquire(audit):
    if PRICE_META.exists():
        metadata = json.loads(PRICE_META.read_text(encoding="utf-8"))
        require(metadata["source"] == "Tiingo EOD" and metadata["price_field"] == "adjClose"
                and metadata["requested_start_date"] == START, "OOS metadata provenance mismatch.")
        require(metadata.get("freeze_audit_sha256") == sha256(AUDIT)
                and metadata["first_data_access_utc"] > audit["verified_at_utc"],
                "OOS cache chronology/freeze provenance mismatch.")
        if metadata.get("status") == "complete":
            require(PRICE.exists() and sha256(PRICE) == metadata["sha256"], "OOS cache checksum mismatch.")
            return read_oos_csv(PRICE, metadata["requested_end_date"]), metadata
    else:
        local_now = pd.Timestamp.now(tz="America/New_York")
        # This first run is Sunday 2026-09-06. A pre-close date is excluded;
        # Tiingo determines which completed trading dates actually have records.
        cutoff = local_now.date() if local_now.hour >= 16 else local_now.date() - timedelta(days=1)
        cutoff = min(cutoff, datetime(2026, 12, 31).date())
        require(str(cutoff) >= START, "No completed 2026 interval yet.")
        metadata = {
            "source": "Tiingo EOD", "price_field": "adjClose", "assets": ["V", "MA"],
            "requested_start_date": START, "requested_end_date": str(cutoff),
            "first_data_access_utc": utc_now(), "freeze_audit_path": str(AUDIT.relative_to(ROOT)),
            "freeze_audit_sha256": sha256(AUDIT), "status": "requesting", "warnings": [],
        }
        require(metadata["first_data_access_utc"] > audit["verified_at_utc"], "Freeze did not precede first request.")
        write_json(PRICE_META, metadata)  # Timestamp first attempted exposure before the request.
    require(metadata.get("freeze_audit_sha256") == sha256(AUDIT), "Freeze record changed since OOS request.")
    load_dotenv(ROOT / ".env")
    token = os.getenv("TIINGO_API_TOKEN")
    require(bool(token), "TIINGO_API_TOKEN unavailable; no substitute data.")
    try:
        individual = [fetch_asset(ticker, token, metadata["requested_end_date"], metadata) for ticker in ("V", "MA")]
        prices = pd.concat(individual, axis=1, join="inner").sort_index()
        prices = validate_oos_prices(prices, ("V", "MA"), metadata["requested_end_date"])
        metadata["alignment"] = {
            ticker: {"observations_before_alignment": len(frame), "start_date": str(frame.index[0].date()),
                     "end_date": str(frame.index[-1].date()), "dates_excluded_by_inner_join": len(frame) - len(prices)}
            for ticker, frame in zip(("V", "MA"), individual)
        }
        if any(item["dates_excluded_by_inner_join"] for item in metadata["alignment"].values()):
            metadata["warnings"].append("Non-common dates excluded by inner join; no prices filled/interpolated.")
        payload = prices.to_csv(index_label="Date", date_format="%Y-%m-%d", lineterminator="\n").encode("utf-8")
        if PRICE.exists():
            require(PRICE.read_bytes() == payload, "Existing aligned OOS file differs; refusing overwrite.")
        else:
            PRICE.write_bytes(payload)
        metadata.update(status="complete", sha256=sha256(PRICE), observations=len(prices),
                        start_date=str(prices.index[0].date()), end_date=str(prices.index[-1].date()),
                        retrieval_completed_utc=utc_now(),
                        validation={"ordered": True, "duplicates": 0, "missing_values": 0, "infinite_values": 0, "non_positive_prices": 0})
        metadata.pop("error", None)
        write_json(PRICE_META, metadata)
        return read_oos_csv(PRICE, metadata["requested_end_date"]), metadata
    except (ValueError, TypeError, OSError) as error:
        metadata["status"] = "failed"
        # Errors raised above contain only validation labels / ticker / HTTP code.
        metadata["error"] = str(error)
        write_json(PRICE_META, metadata)
        raise


def oos_states(features):
    states = apply_state_machine(features["zscore"].to_numpy(), FROZEN_CONFIG)
    states.index = features.index
    return pd.concat([features, states], axis=1).assign(sample="OOS_2026")


def main():
    global FROZEN_CONFIG
    development, FROZEN_CONFIG, development_hash, _ = load_inputs()
    saved_development = validate_saved_signals()
    audit = confirm_freeze(FROZEN_CONFIG)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        prices, metadata = load_or_acquire(audit)
        joined = pd.concat([development, prices])
        require(joined.index.is_unique and joined.index.is_monotonic_increasing, "Warm-up/OOS boundary dates overlap.")
        features = build_features(joined, FROZEN_CONFIG)  # Exact original causal 252/60 logic.
        # Future OOS values cannot alter any prior development feature.
        pd.testing.assert_frame_equal(features.loc[development.index], saved_development[features.columns],
                                      check_exact=True)
        oos_features = features.loc[prices.index]
        require(np.isfinite(oos_features.select_dtypes(include="number").to_numpy()).all(), "OOS feature missing/non-finite.")
        signals = oos_states(oos_features)  # Reset FLAT/age/IDs; no 2025 position/order inherited.
        for i in sorted({0, len(prices) // 2, len(prices) - 1}):
            cutoff = len(development) + i + 1
            prefix = build_features(joined.iloc[:cutoff], FROZEN_CONFIG).loc[prices.index[:i+1]]
            pd.testing.assert_frame_equal(signals.iloc[:i+1], oos_states(prefix), check_exact=True)
        require((signals["ols_window_end"].to_numpy() < signals.index.to_numpy()).all(), "OLS includes signal-date/future price.")
        for date in prices.index:
            i = joined.index.get_loc(date)
            require(signals.loc[date, "ols_window_start"] == joined.index[i-252]
                    and signals.loc[date, "ols_window_end"] == joined.index[i-1], "Incorrect prior-only window bounds.")
        signals.to_csv(SIGNALS, index_label="Date", date_format="%Y-%m-%d")
        signal_metadata = {
            "signal_sha256": sha256(SIGNALS), "source_sha256": sha256(PRICE),
            "price_metadata_path": str(PRICE_META.relative_to(ROOT)), "freeze_audit_path": str(AUDIT.relative_to(ROOT)),
            "first_data_access_utc": metadata["first_data_access_utc"], "development_source_sha256": development_hash,
            "observations": len(signals), "start_date": str(signals.index[0].date()), "end_date": str(signals.index[-1].date()),
            "signal_parameters": FROZEN_CONFIG, "initial_state": "FLAT", "sample": "OOS_2026",
            "script_sha256": sha256(Path(__file__)), "generated_at_utc": utc_now(),
            "checks": ["development features exactly unchanged", "exact historical-prefix invariance at first/middle/last OOS rows",
                       "all OLS windows exactly 252 prior observations", "same original 60-spread standardization and state machine"],
        }
        write_json(SIGNAL_META, signal_metadata)
    for record in audit["original_file_hashes"]:
        if Path(record["Path"]).name == "PROJECT_STATE.md":
            continue  # Research history is updated after completion; data/code/results remain immutable.
        require(sha256(ROOT / record["Path"]) == record["Hash"], "An original development artifact changed.")
    notes = metadata["warnings"] + [f"{item.category.__name__}: {item.message}" for item in caught]
    lines = ["Project Signal - Frozen V/MA Sequential OOS Signal Generation",
             f"Freeze confirmed UTC: {audit['verified_at_utc']}", f"First 2026 data request/access UTC: {metadata['first_data_access_utc']}",
             f"Actual OOS dates: {metadata['start_date']} through {metadata['end_date']}; aligned observations={len(prices)}",
             f"Requested completed-date cutoff: {metadata['requested_end_date']}",
             "Data validation PASS: ordered unique aligned dates; no missing/infinite/non-positive prices; no interpolation.",
             "PASS: unchanged frozen signal parameters, next-close/fixed-unit/cost conventions confirmed before data exposure.",
             "PASS: exact original build_features and apply_state_machine functions reused; no strategy refactor.",
             "PASS: development features unchanged and historical-prefix invariance verified; all OLS windows end at t-1.",
             "PASS: OOS state starts FLAT with reset age/IDs; pre-2026 data only warm up causal features.",
             f"Entry signals: {int(signals['entry_flag'].sum())}; exit signals: {int(signals['exit_flag'].sum())}",
             "Warnings: " + ("; ".join(notes) if notes else "None."),
             "Limits: current adjusted-price snapshots are not point-in-time vendor vintages; no parameter tuning or additional pair.",
             "Saved raw Tiingo records, aligned prices/provenance, OOS signals/provenance, and pre-access freeze audit."]
    report = "\n".join(lines) + "\n"
    REPORT.write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
