# free signals: https://194-242-56-10.sslip.io/m/gh
"""Sequential 2026 OOS evaluation using the unchanged authoritative engine.

Only saved, provenance-checked inputs are read. There is no download path,
parameter search, development rerun, or terminal liquidation in this wrapper.
"""

from datetime import datetime
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import backtest_v_ma_development_fixed_units as engine
from build_v_ma_signals import apply_state_machine


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
SIGNALS = ROOT / "data/v_ma_signals_oos_2026.csv"
METADATA = ROOT / "data/v_ma_signals_oos_2026.metadata.json"
PRICES = ROOT / "data/v_ma_prices_oos_2026.csv"
DEVELOPMENT_REPORT = RESULTS / "v_ma_development_fixed_units_report.txt"
FROZEN_HASHES = {
    "spec_sha256": ("STRATEGY_SPEC_VMA.md", "bb880d89a1934f2f5eb01dcff29f5732bb19a49fae33bf8bec4e10683be4fbea"),
    "generator_sha256": ("build_v_ma_signals.py", "d6024c8dd8adbf02152802f2aba3f062a84459097af3b7c4bafe22087095dda9"),
    "engine_sha256": ("backtest_v_ma_development_fixed_units.py", "18d5c81992b149dec5c5a0ac1a6e519ed24286c1c35d24f64ae321e243a5b5a6"),
}
OUTPUTS = (
    "v_ma_oos_2026_backtest.csv", "v_ma_oos_2026_trades.csv",
    "v_ma_oos_2026_backtest_report.txt", "v_ma_oos_2026_equity_curve.png",
    "v_ma_oos_2026_drawdown.png",
)
TRADE_COLUMNS = [
    "scenario", "trade_id", "direction", "entry_signal_date", "entry_execution_date",
    "entry_equity_before_cost", "entry_price_V", "entry_price_MA", "shares_V", "shares_MA",
    "entry_cost", "entry_notional_traded", "entry_equity_after_cost",
    "exit_signal_date", "exit_execution_date", "first_pnl_date", "last_pnl_date",
    "exit_price_V", "exit_price_MA", "holding_observations", "exit_reason",
    "exit_notional_traded", "exit_cost", "total_cost", "total_dollar_turnover",
    "exit_equity_after_cost", "trade_pnl_before_cost", "trade_return", "trade_pnl_after_cost",
]
require, sha256 = engine.require, engine.sha256


def project_path(value):
    path = (ROOT / value).resolve()
    require(path.is_relative_to(ROOT), "Provenance path is outside the project.")
    return path


def utc_timestamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(result.tzinfo is not None, "Audit timestamp must include its UTC offset.")
    return result


def load_inputs():
    """Fail closed on changed frozen inputs or inconsistent saved provenance."""
    metadata = json.loads(METADATA.read_text(encoding="utf-8"))
    audit_path = project_path(metadata["freeze_audit_path"])
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    price_metadata_path = project_path(metadata["price_metadata_path"])
    price_metadata = json.loads(price_metadata_path.read_text(encoding="utf-8"))
    for key, (filename, digest) in FROZEN_HASHES.items():
        require(sha256(ROOT / filename) == digest == audit[key], f"Frozen {key} differs.")
    require(sha256(engine.LEGACY_SCRIPT) == engine.LEGACY_SCRIPT_HASH, "Imported legacy helper changed.")
    config = json.loads(re.search(r"```json\s*(.*?)\s*```", (ROOT / "STRATEGY_SPEC_VMA.md").read_text(encoding="utf-8"), re.DOTALL).group(1))
    require(config == metadata["signal_parameters"] == audit["signal_parameters"], "Frozen configuration mismatch.")
    require(engine.SCENARIOS == (("gross", 0.0), ("net_5bps", 0.0005), ("net_10bps", 0.001)), "Cost scenarios changed.")
    require(dict(engine.SCENARIOS) == audit["cost_scenarios"], "Frozen cost audit differs.")
    require(utc_timestamp(audit["verified_at_utc"]) < utc_timestamp(metadata["first_data_access_utc"]),
            "Freeze confirmation does not precede first OOS data access.")
    require(metadata["first_data_access_utc"] == price_metadata["first_data_access_utc"], "First-access timestamps differ.")
    require(sha256(SIGNALS) == metadata["signal_sha256"], "Saved OOS signal hash differs.")
    require(sha256(PRICES) == metadata["source_sha256"] == price_metadata["sha256"], "OOS price hash differs.")
    require(price_metadata["source"] == "Tiingo EOD" and price_metadata["price_field"] == "adjClose"
            and price_metadata["status"] == "complete", "OOS adjusted-price provenance incomplete.")
    require(sha256(audit_path) == price_metadata["freeze_audit_sha256"], "Freeze audit provenance changed.")
    require(sha256(ROOT / "build_v_ma_signals_oos_2026.py") == metadata["script_sha256"], "OOS generator changed since saved signals.")
    require(sha256(ROOT / "data/v_ma_prices.csv") == metadata["development_source_sha256"], "Historical warm-up changed.")
    protected = {}
    for item in audit["original_file_hashes"]:
        path = project_path(item["Path"])
        digest = item["Hash"].lower()
        # The user explicitly requires this evolving research log to be updated
        # after success. Keep it read-only here without making later reruns fail.
        if path == ROOT / "PROJECT_STATE.md":
            protected[path] = sha256(path)
            continue
        require(sha256(path) == digest, f"Pre-existing artifact changed: {path.relative_to(ROOT)}")
        protected[path] = digest
    for path in (METADATA, audit_path, price_metadata_path, SIGNALS, PRICES, DEVELOPMENT_REPORT,
                 ROOT / "build_v_ma_signals_oos_2026.py", Path(__file__)):
        protected[path] = sha256(path)
    for raw_source in price_metadata.get("raw_sources", {}).values():
        path = project_path(raw_source["path"])
        require(sha256(path) == raw_source["sha256"], "Saved Tiingo raw-response hash differs.")
        protected[path] = raw_source["sha256"]

    signals = pd.read_csv(SIGNALS, float_precision="round_trip", keep_default_na=True)
    needed = {"Date", "V", "MA", "log_V", "log_MA", "alpha", "beta", "spread", "spread_mean_60",
              "spread_std_60", "zscore", "position_state", "entry_flag", "exit_flag", "exit_reason",
              "holding_observations", "trade_id", "V_entry_notional", "MA_entry_notional",
              "ols_window_start", "ols_window_end", "sample"}
    require(needed <= set(signals.columns), "OOS signal columns are incomplete.")
    dates = pd.to_datetime(signals.pop("Date"), format="%Y-%m-%d", errors="raise")
    signals.index = pd.DatetimeIndex(dates, name="Date")
    require(len(signals) > 0 and not dates.isna().any(), "OOS sample is empty or has invalid dates.")
    require(signals.index.is_monotonic_increasing and not signals.index.has_duplicates, "OOS dates unordered/duplicated.")
    require((signals.index.year == 2026).all(), "Backtest rows must belong only to 2026.")
    require(signals["sample"].eq("OOS_2026").all(), "OOS sample labels differ.")
    require(len(signals) == metadata["observations"] == price_metadata["observations"], "Observation counts differ.")
    for key, date in (("start_date", signals.index[0]), ("end_date", signals.index[-1])):
        require(date.strftime("%Y-%m-%d") == metadata[key] == price_metadata[key], f"Actual {key} differs.")
    prices = pd.read_csv(PRICES, float_precision="round_trip")
    require(prices["Date"].tolist() == signals.index.strftime("%Y-%m-%d").tolist(), "Price/signal dates differ.")
    np.testing.assert_array_equal(prices[["V", "MA"]].to_numpy(), signals[["V", "MA"]].to_numpy())
    price_values = signals[["V", "MA"]].to_numpy(dtype=float)
    require(np.isfinite(price_values).all() and (price_values > 0).all(), "Invalid OOS prices.")
    numeric = ["log_V", "log_MA", "alpha", "beta", "spread", "spread_mean_60", "spread_std_60", "zscore"]
    require(not np.isinf(signals[numeric].to_numpy(dtype=float)).any(), "Infinite OOS feature value.")
    require(signals[["log_V", "log_MA", "alpha", "beta", "spread"]].notna().all().all(), "Warm-up features missing.")
    np.testing.assert_allclose(signals[["log_V", "log_MA"]], np.log(price_values), rtol=1e-13, atol=1e-14)
    np.testing.assert_allclose(signals["spread"], signals["log_V"] - signals["alpha"] - signals["beta"] * signals["log_MA"], rtol=1e-11, atol=1e-13)
    for column in ("entry_flag", "exit_flag"):
        require(signals[column].astype(str).isin(["True", "False"]).all(), "Malformed Boolean signal flag.")
        signals[column] = signals[column].astype(str).eq("True")
    signals["exit_reason"] = signals["exit_reason"].fillna("")
    expected_states = apply_state_machine(signals["zscore"].to_numpy(), config)
    expected_states.index = signals.index
    pd.testing.assert_frame_equal(signals[expected_states.columns], expected_states, check_dtype=False, check_exact=True)
    for column in ("ols_window_start", "ols_window_end"):
        signals[column] = pd.to_datetime(signals[column], format="%Y-%m-%d", errors="raise")
    require(signals["ols_window_end"].lt(signals.index.to_series()).all(), "Regression includes today's or a future date.")
    require(signals["ols_window_start"].lt(signals["ols_window_end"]).all(), "Invalid regression window bounds.")
    return signals, metadata, price_metadata, protected


def complete_ledger_schema(trades):
    """The unchanged engine returns no columns when no trade has closed yet."""
    return trades.reindex(columns=TRADE_COLUMNS)


def terminal_open_record(signals, daily, scenario, open_count):
    if not open_count:
        return None
    last = daily.iloc[-1]
    trade_id = int(last["trade_id_after_close"])
    entries = daily.index[daily["execution_action"].eq("ENTRY") & daily["trade_id_after_close"].eq(trade_id)]
    require(len(entries) == 1, "Terminal open trade does not have exactly one entry.")
    entry_date = entries[0]
    entry = daily.loc[entry_date]
    entry_index = signals.index.get_loc(entry_date)
    block = daily.loc[entry_date:]
    units = entry[["shares_V_after_close", "shares_MA_after_close"]].to_numpy(dtype=float)
    np.testing.assert_array_equal(block[["shares_V_after_close", "shares_MA_after_close"]], np.tile(units, (len(block), 1)))
    require(block["execution_action"].iloc[1:].eq("NONE").all(), "Open trade has a later execution.")
    np.testing.assert_allclose(np.abs(units) * signals.loc[entry_date, ["V", "MA"]].to_numpy(dtype=float),
                               np.repeat(0.5 * entry["equity_before_execution"], 2), rtol=1e-12, atol=1e-14)
    pnl = float(np.dot(units, signals[["V", "MA"]].iloc[-1].to_numpy() - signals.loc[entry_date, ["V", "MA"]].to_numpy(dtype=float)))
    cost = float(block["transaction_cost"].sum())
    np.testing.assert_allclose(pnl, block["pnl_before_cost"].sum(), rtol=1e-12, atol=1e-14)
    np.testing.assert_allclose(cost, entry["transaction_cost"], rtol=1e-12, atol=1e-14)
    mtm_return = float(last["equity"] / entry["equity_before_execution"] - 1)
    np.testing.assert_allclose(mtm_return, (pnl - cost) / entry["equity_before_execution"], rtol=1e-12, atol=1e-14)
    return {
        "scenario": scenario, "trade_id": trade_id, "direction": last["executed_position_state"],
        "trade_status": "OPEN", "entry_signal_date": entry["execution_signal_date"],
        "entry_execution_date": entry_date, "entry_equity_before_cost": entry["equity_before_execution"],
        "entry_price_V": signals.at[entry_date, "V"], "entry_price_MA": signals.at[entry_date, "MA"],
        "shares_V": units[0], "shares_MA": units[1], "entry_cost": cost,
        "entry_notional_traded": entry["dollar_turnover"], "entry_equity_after_cost": entry["equity"],
        "first_pnl_date": signals.index[entry_index + 1] if entry_index + 1 < len(signals) else pd.NaT,
        "last_pnl_date": signals.index[-1] if entry_index + 1 < len(signals) else pd.NaT,
        "holding_observations": len(signals) - 1 - entry_index,
        "total_cost": cost, "total_dollar_turnover": float(block["dollar_turnover"].sum()),
        "trade_pnl_before_cost": pnl, "trade_pnl_after_cost": pnl - cost,
        "mark_to_market_date": signals.index[-1], "mark_to_market_equity": last["equity"],
        "mark_to_market_return": mtm_return,
        "pending_exit_signal": bool(signals["exit_flag"].iloc[-1]),
    }


def verify_with_open(signals, daily, completed, open_count, cost_rate, open_record):
    engine.verify_scenario(signals, daily, completed, open_count, cost_rate)
    price_values = signals[["V", "MA"]].to_numpy()
    units_after = daily[["shares_V_after_close", "shares_MA_after_close"]].to_numpy()
    np.testing.assert_allclose(daily["cash_after_close"] + (units_after * price_values).sum(axis=1),
                               daily["equity"], rtol=1e-12, atol=1e-14)
    np.testing.assert_allclose(daily["cash_after_close"], 1 - (
        ((units_after - daily[["shares_V_before_close", "shares_MA_before_close"]].to_numpy()) * price_values).sum(axis=1)
        + daily["transaction_cost"].to_numpy()).cumsum(), rtol=1e-12, atol=1e-14)
    for column, daily_column in (("total_cost", "transaction_cost"), ("total_dollar_turnover", "dollar_turnover"),
                                  ("trade_pnl_before_cost", "pnl_before_cost")):
        open_value = open_record[column] if open_record else 0.0
        np.testing.assert_allclose(completed[column].sum() + open_value, daily[daily_column].sum(), rtol=1e-11, atol=1e-13)
    open_return = open_record["mark_to_market_return"] if open_record else 0.0
    np.testing.assert_allclose((1 + completed["trade_return"]).prod() * (1 + open_return), daily["equity"].iloc[-1], rtol=1e-11, atol=1e-13)
    held = completed["holding_observations"].sum() + (open_record["holding_observations"] if open_record else 0)
    require(held == daily["return_position_state"].ne(engine.FLAT).sum(), "Open/completed holding reconciliation failed.")
    require(daily["equity"].iloc[0] == 1.0 and daily["executed_position_state"].iloc[0] == engine.FLAT,
            "OOS portfolio did not initialize independently at equity 1 and FLAT.")


def performance_metrics(signals, daily, completed, open_count):
    returns = daily["portfolio_return"].iloc[1:]
    final_equity = float(daily["equity"].iloc[-1])
    std = float(returns.std(ddof=1)) if len(returns) >= 2 else None
    entries = daily["execution_action"].eq("ENTRY")
    invested = daily["return_position_state"].ne(engine.FLAT)
    trades = completed["trade_return"]
    return {
        "cumulative_return": final_equity - 1,
        "annualised_return": final_equity ** (252 / len(returns)) - 1 if len(returns) else None,
        "annualised_volatility": float(std * np.sqrt(252)) if std is not None else None,
        "annualised_sharpe_rf0": float(returns.mean() / std * np.sqrt(252)) if std is not None and std > 0 else None,
        "maximum_drawdown": float(daily["drawdown"].min()),
        "completed_trades": len(completed), "open_trades": open_count,
        "executed_entries": int(entries.sum()),
        "long_V_short_MA_entries": int((entries & daily["executed_position_state"].eq(engine.LONG_V)).sum()),
        "short_V_long_MA_entries": int((entries & daily["executed_position_state"].eq(engine.SHORT_V)).sum()),
        "pending_unexecuted_entry": int(signals["entry_flag"].iloc[-1]),
        "pending_unexecuted_exit": int(signals["exit_flag"].iloc[-1]),
        "trade_win_rate": float(trades.gt(0).mean()) if len(trades) else None,
        "average_trade_return": float(trades.mean()) if len(trades) else None,
        "median_trade_return": float(trades.median()) if len(trades) else None,
        "best_trade_return": float(trades.max()) if len(trades) else None,
        "worst_trade_return": float(trades.min()) if len(trades) else None,
        "average_holding_observations": float(completed["holding_observations"].mean()) if len(completed) else None,
        "median_holding_observations": float(completed["holding_observations"].median()) if len(completed) else None,
        "invested_observations": int(invested.sum()),
        "invested_fraction_all_oos_rows": float(invested.mean()),
        "flat_fraction_all_oos_rows": float((~invested).mean()),
        "invested_fraction_observed_return_intervals": float(invested.iloc[1:].mean()) if len(returns) else None,
        "total_dollar_turnover": float(daily["dollar_turnover"].sum()),
        "total_transaction_cost": float(daily["transaction_cost"].sum()),
    }


def development_comparison(metrics):
    text = DEVELOPMENT_REPORT.read_text(encoding="utf-8")
    rows = []
    mapping = [(key, key) for key in ("cumulative_return", "annualised_sharpe_rf0", "maximum_drawdown",
                                    "trade_win_rate", "average_trade_return", "completed_trades")]
    mapping.append(("invested_fraction_all_development_rows", "invested_fraction_all_oos_rows"))
    for scenario, _ in engine.SCENARIOS:
        match = re.search(rf"\[{scenario}\]\n(.*?)(?:\n\n)", text, re.DOTALL)
        require(match is not None, "Authoritative development report section missing.")
        development = dict(line.split(": ", 1) for line in match.group(1).splitlines())
        for development_key, oos_key in mapping:
            rows.append({"scenario": scenario, "metric": oos_key.replace("_all_oos_rows", "_all_sample_rows"),
                         "development_2015_2025": float(development[development_key]), "oos_2026": metrics[scenario][oos_key]})
    return rows


def classification(signals, metrics):
    # This is only conservative report language, never an executable strategy rule.
    if len(signals) < 126 or metrics["gross"]["completed_trades"] < 10:
        return "D. too few OOS trades / too little data for meaningful interpretation"
    net_returns = [metrics[scenario]["cumulative_return"] for scenario in ("net_5bps", "net_10bps")]
    if all(value < 0 for value in net_returns):
        return "C. preliminary OOS evidence consistent with continued strategy failure"
    if all(value > 0 for value in net_returns):
        return "A. preliminary OOS evidence broadly consistent with positive strategy performance"
    return "B. preliminary OOS evidence approximately neutral"


def plot_scenarios(dailies):
    styles = (("gross", "Gross (0 bps)", "tab:blue"), ("net_5bps", "Net (5 bps)", "tab:orange"),
              ("net_10bps", "Net (10 bps)", "tab:red"))
    for column, filename, ylabel in (("equity", OUTPUTS[3], "Portfolio equity (initial = 1)"),
                                     ("drawdown", OUTPUTS[4], "Drawdown (%)")):
        fig, axis = plt.subplots(figsize=(12, 6), layout="constrained")
        for scenario, label, color in styles:
            daily = dailies[scenario]
            axis.plot(daily.index, daily[column] * (100 if column == "drawdown" else 1),
                      label=label, color=color, linewidth=1.3, marker="." if len(daily) < 3 else None)
        axis.axhline(0 if column == "drawdown" else 1, color="0.5", linewidth=0.7, linestyle="--")
        axis.set(title=f"V/MA 2026 sequential OOS {column.title()} | Frozen next-close / fixed units",
                 xlabel="Observed 2026 sample only; preliminary partial-year evaluation", ylabel=ylabel)
        if len(daily) > 1:
            axis.set_xlim(daily.index[0], daily.index[-1])
        axis.legend(loc="best", fontsize=9)
        axis.grid(True, alpha=0.2)
        fig.savefig(RESULTS / filename, dpi=150)
        plt.close(fig)


def formatted(value):
    return "N/A" if value is None or (isinstance(value, float) and not np.isfinite(value)) else str(value)


def make_report(signals, metadata, price_metadata, metrics, open_records, comparison, protected, captured):
    lines = [
        "Project Signal - First Sequential V/MA 2026 OOS Fixed-Unit Evaluation",
        "FROZEN STRATEGY; PARTIAL-YEAR OOS PERFORMANCE; NO PARAMETER OPTIMIZATION.",
        f"First OOS data access (UTC): {metadata['first_data_access_utc']}",
        f"Actual sample: {signals.index[0].date()} through {signals.index[-1].date()}; observations={len(signals)}; return_intervals={len(signals)-1}.",
        f"Requested source end date: {price_metadata['requested_end_date']}; no future/unavailable rows fabricated.",
        "Data validation: ordered and unique aligned dates; finite, positive V/MA prices; no missing prices; price and signal hashes matched.",
        "Freeze: VMA_SIGNAL_V1 and original specification/generator/authoritative-engine bytes verified before first 2026 exposure.",
        "Prior research records and the freeze manifest establish that earlier pair selection and parameter setting used only 2015-2025 data.",
        "This audit relies on the recorded local research history; it cannot prove absence of unrecorded external human data exposure.",
        "Parameters unchanged: V/MA; natural logs; prior 252 OLS observations; 60 causal spreads including today; ddof=1; entry |z|>=2; exit |z|<=0.5; maximum holding 20.",
        "Execution uses the unchanged authoritative development simulate function, not the earlier approximation.",
        "Close-t decision executes at next available close t+1; entry first earns price-change P&L from t+1 to t+2.",
        "Exit holdings earn P&L through the next-close exit. Fixed units never rebalance within a trade.",
        "Each scenario starts independently FLAT at equity=1; no 2025 position or pending order is imported.",
        "Entry long/short notional = +/-0.5 * each scenario's pre-entry-cost equity; units remain fixed through exit.",
        "Costs = 0/0.0005/0.001 times sum(abs(actual unit changes) * current adjusted close), only when units trade.",
        "No forced terminal liquidation or hypothetical future exit costs. Pending last-date decisions have not executed.", "",
        "Metric conventions (returns/fractions in decimals; Sharpe unitless):",
        "Cumulative return = final equity - 1; includes open-trade mark-to-market and costs actually paid.",
        "Annualised return = final_equity**(252/(N-1))-1; volatility = sample_std(daily_return, ddof=1)*sqrt(252).",
        "Sharpe = mean(daily_return)/sample_std(daily_return)*sqrt(252), rf=0. Undefined metrics are N/A.",
        "All N-1 observed intervals include FLAT intervals. Annualised short-sample statistics are fragile, not forecasts.",
        "Maximum drawdown is the minimum equity/running_peak-1; initial running peak=1.",
        "Trade metrics and holding summaries use COMPLETED executions only, never open or pending orders.",
        "Invested fraction counts observations beginning with nonzero units / all N OOS rows; the N-1 denominator is also disclosed.",
        "Turnover/cost amounts are normalized initial-capital units, not target-weight turnover.", "",
    ]
    for scenario, _ in engine.SCENARIOS:
        lines.extend([f"[{scenario}]", *(f"{key}: {formatted(value)}" for key, value in metrics[scenario].items()), ""])
    lines.append("Terminal OPEN trades (excluded from completed-trade statistics):")
    for scenario, record in open_records.items():
        lines.append(f"[{scenario}_open]")
        lines.extend([f"{key}: {formatted(value)}" for key, value in record.items()] if record else ["None."])
    lines.extend(["", "Development versus OOS comparison (unequal sample lengths; no improvement claim):",
                  "scenario | metric | development_2015_2025 | oos_2026"])
    lines.extend(" | ".join(formatted(row[key]) for key in ("scenario", "metric", "development_2015_2025", "oos_2026")) for row in comparison)
    lines.extend([
        "", "Integrity audit:",
        "PASS: unchanged specification, signal generator, authoritative engine and frozen parameters; freeze timestamp precedes first data access.",
        "PASS: saved OOS provenance and price/signal hashes; original FLAT state machine reproduced directly from saved causal OOS Z-scores.",
        "PASS: OLS audit window ends precede signal dates; upstream signal generation verifies warm-up and historical-prefix causality without future rows.",
        "PASS: execution state follows one-row signal lag; P&L uses previously established units and two-row decision-state lag.",
        "PASS: fixed entry units and +/-0.5 entry notionals; no costs or turnover on unchanged units.",
        "PASS: independent cash/holdings, endpoint-price P&L, returns, cost and turnover reconciliations, including terminal open trades.",
        "PASS: completed plus open trades reconcile with executed entries; pending final orders are never fabricated executions.",
        "PASS: scenario actions match; each scenario sizes using its own equity; development and other pre-existing artifacts remain unchanged.",
        "PASS: no threshold/window/sizing changes, optimization, extra pair or alternative strategy tested.", "",
        "Methodological caveats:",
        "- This is the first sequential OOS sample under the documented freeze; later OOS data may causally update rolling estimates but never strategy parameters.",
        "- Partial-year data and few trades support only preliminary description. Annualisation magnifies short-sample noise; no alpha or improvement is established.",
        "- Candidate selection, multiplicity-adjusted non-significance and rolling beta instability remain part of the research record.",
        "- Historical warm-up and OOS prices use saved adjusted-close snapshots; point-in-time adjustment vintages and cross-vintage corporate-action consistency are not established.",
        "- Adjusted-price units are synthetic research units; fills at the next close, fractional units and short availability are assumptions.",
        "- Borrow fees, financing, taxes, market impact and auction/fill feasibility are not modeled; cash earns zero.",
        "- Entry dollar neutrality drifts under fixed units and is not beta neutrality. No leverage/margin-call or discretionary liquidation rule is added.",
        "- No terminal forced close means final equity can contain unrealized P&L and a future exit cost has not yet been paid.",
        "- Sharpe sqrt(252) scaling has no serial-correlation correction or confidence interval. Different sample lengths limit development/OOS comparisons.", "",
        "Research classification: " + classification(signals, metrics),
        "The reporting convention treats fewer than 10 completed trades or fewer than 126 observations as insufficient. This is a conservative descriptive judgment, not a trading threshold or model selection rule.",
        "The classification does not override the small-sample limitation or authorize changing the strategy.", "",
        "Reproducibility:", f"Python: {platform.python_version()}",
        "Packages: " + ", ".join(f"{name}=={version(name)}" for name in ("numpy", "pandas", "matplotlib")),
        *(f"Input SHA-256 {path.relative_to(ROOT).as_posix()}: {digest}" for path, digest in protected.items()), "",
        "Warnings/errors:",
        *([f"{item.category.__name__}: {item.message}" for item in captured] if captured else ["None during backtest input validation, execution, reconciliation or plotting."]),
        "Source warnings: " + json.dumps(price_metadata.get("warnings", []), ensure_ascii=True), "",
        "Created files:", "- backtest_v_ma_oos_2026_fixed_units.py", *(f"- results/{name}" for name in OUTPUTS),
        "Trade CSV includes COMPLETED and OPEN rows; OPEN exit fields/completed trade_return are blank, with separate mark-to-market fields.", "",
        "Next approved research step: interpret this 2026 OOS result before deciding on any further robustness analysis or additional strategy research. No variant implemented.",
    ])
    return "\n".join(lines) + "\n"


def main():
    dailies, metrics, ledgers, open_records = {}, {}, {}, {}
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        signals, metadata, price_metadata, protected = load_inputs()
        for scenario, cost_rate in engine.SCENARIOS:
            daily, completed, open_count = engine.simulate(signals, scenario, cost_rate)
            completed = complete_ledger_schema(completed)
            open_record = terminal_open_record(signals, daily, scenario, open_count)
            verify_with_open(signals, daily, completed, open_count, cost_rate, open_record)
            dailies[scenario] = daily
            metrics[scenario] = performance_metrics(signals, daily, completed, open_count)
            open_records[scenario] = open_record
            ledger_records = completed.assign(trade_status="COMPLETED").to_dict("records")
            if open_record:
                ledger_records.append(open_record)
            extra = ["trade_status", "mark_to_market_date", "mark_to_market_equity", "mark_to_market_return", "pending_exit_signal"]
            ledgers[scenario] = pd.DataFrame(ledger_records, columns=TRADE_COLUMNS + extra)
        comparison = development_comparison(metrics)
        common = ["return_position_state", "executed_position_state", "execution_action", "execution_signal_date",
                  "trade_id_before_close", "trade_id_after_close"]
        for scenario, _ in engine.SCENARIOS:
            pd.testing.assert_frame_equal(dailies["gross"][common], dailies[scenario][common], check_exact=True)
        combined = signals[["V", "MA", "sample", "position_state", "entry_flag", "exit_flag"]].rename(columns={"position_state": "signal_position_state"})
        combined = combined.join(dailies["gross"][common])
        for scenario, _ in engine.SCENARIOS:
            combined = combined.join(dailies[scenario].drop(columns=common).add_prefix(scenario + "_"))
        RESULTS.mkdir(exist_ok=True)
        combined.to_csv(RESULTS / OUTPUTS[0], index_label="Date", date_format="%Y-%m-%d")
        # All scenarios have identical ledger schema, including zero-trade cases.
        records = [row for ledger in ledgers.values() for row in ledger.to_dict("records")]
        pd.DataFrame(records, columns=ledgers["gross"].columns).to_csv(RESULTS / OUTPUTS[1], index=False, date_format="%Y-%m-%d")
        plot_scenarios(dailies)
    require(all(sha256(path) == digest for path, digest in protected.items()), "Pre-existing input/output changed during OOS evaluation.")
    report = make_report(signals, metadata, price_metadata, metrics, open_records, comparison, protected, captured)
    (RESULTS / OUTPUTS[2]).write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
