"""Descriptive development backtest of saved VMA_SIGNAL_V1 signals only.

The user's 2026-09-06 one-row attribution and constant-weight formulas govern
this report. They differ from the frozen document's next-close fills and
fixed-units convention; the document and saved signals are never rewritten.
"""

import hashlib
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
import platform
import re
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from build_v_ma_signals import FLAT, LONG_V, SHORT_V, load_inputs


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
SIGNALS = ROOT / "data" / "v_ma_signals_development.csv"
SPEC = ROOT / "STRATEGY_SPEC_VMA.md"
GENERATION_REPORT = RESULTS / "v_ma_signal_generation_report.txt"
FROZEN_SPEC_HASH = "bb880d89a1934f2f5eb01dcff29f5732bb19a49fae33bf8bec4e10683be4fbea"
FROZEN_SIGNAL_HASH = "d5316ae8b35223bd3d742a7170584c1f28a3759210706fb021f01142782bd294"
FROZEN_GENERATOR_HASH = "d6024c8dd8adbf02152802f2aba3f062a84459097af3b7c4bafe22087095dda9"
SCENARIOS = (("gross", 0.0), ("net_5bps", 0.0005), ("net_10bps", 0.001))
WEIGHTS = {FLAT: (0.0, 0.0), LONG_V: (0.5, -0.5), SHORT_V: (-0.5, 0.5)}
OUTPUTS = (
    "v_ma_development_backtest.csv", "v_ma_development_trades.csv",
    "v_ma_development_equity_curve.png", "v_ma_development_drawdown.png",
    "v_ma_development_backtest_report.txt",
)
METHODOLOGICAL_WARNINGS = (
    "EXECUTION CONVENTION DIFFERENCE: the requested one-row shift attributes the t-to-t+1 return to decision t. "
    "The frozen document instead schedules a fill at close t+1, whose first earned close-to-close return would end at t+2. "
    "This run follows the explicit current-task formula, not a literal simulation of those frozen fills. "
    "After-close information combined with attribution from that same close is an execution approximation, not verified achievable execution.",
    "SIZING CONVENTION DIFFERENCE: the requested fixed daily +/-0.5 weights do not implement the frozen document's fixed units between entry and exit. "
    "Turnover is exactly the requested change in target weights; it omits trading required to offset weight drift. "
    "No second execution model or sizing alternative was tested, and the frozen document remains unchanged.",
)


def require(condition, message):
    if not bool(condition):
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_saved_signals():
    """Audit saved features and transitions, without regenerating signals."""
    require(sha256(SPEC) == FROZEN_SPEC_HASH, "Frozen specification bytes changed.")
    require(sha256(ROOT / "build_v_ma_signals.py") == FROZEN_GENERATOR_HASH,
            "Signal-generation implementation changed; review before evaluating.")
    signal_bytes = SIGNALS.read_bytes()
    require(hashlib.sha256(signal_bytes).hexdigest() == FROZEN_SIGNAL_HASH,
            "Saved development signals changed; refusing to parse a different snapshot.")
    prices, config, _, spec_hash = load_inputs()  # Local snapshot only; no download/token use.
    require(spec_hash == FROZEN_SPEC_HASH, "Unexpected specification hash.")
    signals = pd.read_csv(BytesIO(signal_bytes), float_precision="round_trip")
    signals.index = pd.DatetimeIndex(pd.to_datetime(signals.pop("Date"), format="%Y-%m-%d", errors="raise"))
    signals.index.name = "Date"
    require(signals.index.equals(prices.index), "Signal/price dates do not match.")
    require(len(signals) == 2766 and signals.index.is_unique and signals.index.is_monotonic_increasing,
            "Invalid development row count/order/uniqueness.")
    require(signals.index.min() == pd.Timestamp("2015-01-02")
            and signals.index.max() == pd.Timestamp("2025-12-31")
            and not (signals.index.year >= 2026).any(), "Only 2015-2025 observations are allowed.")
    for name in ("ols_window_start", "ols_window_end"):
        signals[name] = pd.to_datetime(signals[name], format="%Y-%m-%d", errors="raise")
    signals["exit_reason"] = signals["exit_reason"].fillna("")
    pd.testing.assert_frame_equal(signals[["V", "MA"]], prices, check_exact=True)
    numeric = signals.select_dtypes(include="number")
    require(not np.isinf(numeric.to_numpy()).any(), "Infinite values in signal CSV.")
    for name in ("entry_flag", "exit_flag"):
        require(pd.api.types.is_bool_dtype(signals[name]) and not signals[name].isna().any(),
                f"Invalid boolean field: {name}.")
    require(signals["position_state"].isin(WEIGHTS).all(), "Unknown position state.")
    for asset in ("V", "MA"):
        np.testing.assert_allclose(signals[f"log_{asset}"], np.log(prices[asset]), rtol=1e-13, atol=1e-14)

    window = config["ols_window"]
    first_z = window + config["spread_window"] - 1
    for name in ("alpha", "beta", "spread", "ols_window_start", "ols_window_end"):
        require(signals[name].iloc[:window].isna().all() and signals[name].iloc[window:].notna().all(),
                f"Incorrect rolling OLS warm-up for {name}.")
    for name in ("spread_mean_60", "spread_std_60", "zscore"):
        require(signals[name].iloc[:first_z].isna().all() and signals[name].iloc[first_z:].notna().all(),
                f"Incorrect standardization warm-up for {name}.")
    require(signals["ols_window_start"].iloc[window:].tolist() == list(prices.index[:-window]),
            "OLS window starts are inconsistent.")
    require(signals["ols_window_end"].iloc[window:].tolist() == list(prices.index[window-1:-1]),
            "OLS windows do not end at t-1.")
    # Independent covariance formula checks saved prior-only coefficients;
    # this audit does not run the signal generator or write a replacement file.
    for i in (window, first_z, len(signals) // 2, len(signals) - 1):
        x = signals["log_MA"].iloc[i-window:i].to_numpy()
        y = signals["log_V"].iloc[i-window:i].to_numpy()
        dx = x - x.mean()
        beta = np.dot(dx, y - y.mean()) / np.dot(dx, dx)
        np.testing.assert_allclose(signals.iloc[i][["alpha", "beta"]].to_numpy(dtype=float),
                                   [y.mean() - beta * x.mean(), beta], rtol=1e-10, atol=1e-12)
    np.testing.assert_allclose(signals["spread"], signals["log_V"] - (
        signals["alpha"] + signals["beta"] * signals["log_MA"]), rtol=1e-11, atol=1e-13, equal_nan=True)
    rolling = signals["spread"].rolling(config["spread_window"], min_periods=config["spread_window"])
    for name, expected in (("spread_mean_60", rolling.mean()), ("spread_std_60", rolling.std(ddof=1))):
        np.testing.assert_allclose(signals[name], expected, rtol=1e-10, atol=1e-13, equal_nan=True)
    require(signals["spread_std_60"].iloc[first_z:].gt(0).all(), "Non-positive spread standard deviation.")
    np.testing.assert_allclose(signals["zscore"], (signals["spread"] - signals["spread_mean_60"])
                               / signals["spread_std_60"], rtol=1e-10, atol=1e-12, equal_nan=True)

    previous, entry_index, active_id, total_entries = FLAT, None, 0, 0
    for i, row in enumerate(signals.itertuples()):
        state, entry, exit_, reason = previous, False, False, ""
        age = i - entry_index if entry_index is not None else 0
        row_id = active_id
        if previous != FLAT:
            if np.isfinite(row.zscore) and abs(row.zscore) <= config["exit_abs_z"]:
                reason = "MEAN_REVERSION"
            elif age >= config["max_holding_observations"]:
                reason = "MAX_HOLDING"
            if reason:
                state, exit_, entry_index, active_id = FLAT, True, None, 0
        elif np.isfinite(row.zscore) and abs(row.zscore) >= config["entry_abs_z"]:
            state = SHORT_V if row.zscore >= config["entry_abs_z"] else LONG_V
            total_entries += 1
            active_id = row_id = total_entries
            entry, entry_index, age = True, i, 0
        require((row.position_state, row.entry_flag, row.exit_flag, row.exit_reason,
                 row.holding_observations, row.trade_id) == (state, entry, exit_, reason, age, row_id),
                f"Saved state-machine inconsistency at {row.Index.date()}.")
        notionals = tuple(2 * weight for weight in WEIGHTS[state]) if entry else (0.0, 0.0)
        require((row.V_entry_notional, row.MA_entry_notional) == notionals, "Entry notional mismatch.")
        previous = state
    report = GENERATION_REPORT.read_text(encoding="utf-8")
    for label, count in (
        ("Total entry signals", signals["entry_flag"].sum()),
        ("Total completed trades implied by state machine", signals["exit_flag"].sum()),
        ("LONG_V_SHORT_MA entries", (signals["entry_flag"] & signals["position_state"].eq(LONG_V)).sum()),
        ("SHORT_V_LONG_MA entries", (signals["entry_flag"] & signals["position_state"].eq(SHORT_V)).sum()),
    ):
        match = re.search(rf"^{re.escape(label)}: (\d+)$", report, re.MULTILINE)
        require(match is not None and int(match.group(1)) == count, f"Generation-report mismatch: {label}.")
    return signals


def calculate_daily(signals):
    daily = signals[["V", "MA"]].copy()
    for asset in ("V", "MA"):
        daily[f"return_{asset}"] = signals[asset] / signals[asset].shift(1) - 1
    daily["signal_position_state"] = signals["position_state"]
    # Weights depend only on the PREVIOUS saved decision, not today's return.
    daily["executed_position_state"] = signals["position_state"].shift(1, fill_value=FLAT)
    daily["position_decision_date"] = pd.Series(signals.index, index=signals.index).shift(1)
    for j, asset in enumerate(("V", "MA")):
        daily[f"weight_{asset}"] = daily["executed_position_state"].map({s: w[j] for s, w in WEIGHTS.items()})
    weights = daily[["weight_V", "weight_MA"]]
    daily["absolute_gross_exposure"] = weights.abs().sum(axis=1)
    daily["turnover"] = (weights - weights.shift(1, fill_value=0.0)).abs().sum(axis=1)
    daily["gross_return"] = daily["weight_V"] * daily["return_V"] + daily["weight_MA"] * daily["return_MA"]
    # First asset returns are undefined; initial FLAT portfolio equity is 1.
    daily.iloc[0, daily.columns.get_loc("gross_return")] = 0.0
    for key, rate in SCENARIOS:
        if key != "gross":
            suffix = key.removeprefix("net_")
            daily[f"cost_{suffix}"] = daily["turnover"] * rate
            daily[f"net_return_{suffix}"] = daily["gross_return"] - daily[f"cost_{suffix}"]
        returns = daily[return_column(key)]
        require(np.isfinite(returns).all() and (returns > -1).all(), "Invalid portfolio return for compounding.")
        equity = (1 + returns).cumprod()
        daily[equity_column(key)] = equity
        daily[drawdown_column(key)] = equity / equity.cummax().clip(lower=1.0) - 1
    return daily


def return_column(key):
    return "gross_return" if key == "gross" else key.replace("net_", "net_return_")


def equity_column(key):
    return "gross_equity" if key == "gross" else key.replace("net_", "net_equity_")


def drawdown_column(key):
    return "gross_drawdown" if key == "gross" else key.replace("net_", "net_drawdown_")


def reconstruct_trades(signals, daily):
    records, start, direction = [], None, FLAT
    for i, state in enumerate(daily["executed_position_state"]):
        if state != FLAT and start is None:
            start, direction = i, state
        elif state != FLAT:
            require(state == direction, "Unexpected direct reversal.")
        elif start is not None:
            # Active return rows are [start, i); first-flat row i books exit cost.
            block = daily.iloc[start:i+1]
            entry_signal, exit_signal = signals.iloc[start-1], signals.iloc[i-1]
            require(entry_signal["entry_flag"] and exit_signal["exit_flag"], "Trade boundary/flag mismatch.")
            require(i - start == exit_signal["holding_observations"] <= 20, "Holding interval mismatch.")
            require(block["turnover"].sum() == 2.0, "A completed trade must have unit entry and exit turnover.")
            row = {
                "trade_id": int(entry_signal["trade_id"]), "direction": direction,
                "entry_signal_date": signals.index[start-1], "exit_signal_date": signals.index[i-1],
                "approx_entry_close_date": daily.index[start-1], "approx_exit_close_date": daily.index[i-1],
                "first_return_date": daily.index[start], "last_return_date": daily.index[i-1],
                "entry_cost_date": daily.index[start], "exit_cost_date": daily.index[i],
                "holding_observations": i - start, "exit_reason": exit_signal["exit_reason"],
                "turnover": float(block["turnover"].sum()),
            }
            for key, rate in SCENARIOS:
                row[f"{key}_trade_return"] = float((1 + block[return_column(key)]).prod() - 1)
                row[f"{key}_cost_sum"] = float(block["turnover"].sum() * rate)
            records.append(row)
            start, direction = None, FLAT
    # Keep an unmatched terminal position marked open; do not force liquidation.
    return pd.DataFrame(records), int(start is not None)


def summarize(daily, trades, open_trades):
    metrics = {}
    for key, _ in SCENARIOS:
        returns = daily[return_column(key)].iloc[1:]  # N-1 observed price intervals, including FLAT/warm-up.
        equity_end = float(daily[equity_column(key)].iloc[-1])
        std = float(returns.std(ddof=1))
        trade_returns = trades[f"{key}_trade_return"]
        metrics[key] = {
            "cumulative_return": equity_end - 1,
            "annualised_return": equity_end ** (252 / len(returns)) - 1,
            "annualised_volatility": float(std * np.sqrt(252)),
            "annualised_sharpe_rf0": float(returns.mean() / std * np.sqrt(252)) if std > 0 else None,
            "maximum_drawdown": float(daily[drawdown_column(key)].min()),
            "trade_win_rate": float((trade_returns > 0).mean()),
            "average_trade_return": float(trade_returns.mean()),
            "median_trade_return": float(trade_returns.median()),
            "best_trade_return": float(trade_returns.max()),
            "worst_trade_return": float(trade_returns.min()),
        }
    exposure = daily["absolute_gross_exposure"]
    diagnostics = {
        "development_observations": len(daily), "return_intervals": len(daily) - 1,
        "completed_trades": len(trades), "open_trades": open_trades,
        "long_V_short_MA_trades": int(trades["direction"].eq(LONG_V).sum()),
        "short_V_long_MA_trades": int(trades["direction"].eq(SHORT_V).sum()),
        "average_holding_observations": float(trades["holding_observations"].mean()),
        "median_holding_observations": float(trades["holding_observations"].median()),
        "mean_reversion_exits": int(trades["exit_reason"].eq("MEAN_REVERSION").sum()),
        "maximum_holding_exits": int(trades["exit_reason"].eq("MAX_HOLDING").sum()),
        "invested_observations": int(exposure.gt(0).sum()),
        "flat_observations": int(exposure.eq(0).sum()),
        "invested_fraction": float(exposure.gt(0).mean()),
        "flat_fraction": float(exposure.eq(0).mean()),
        "average_absolute_gross_exposure": float(exposure.mean()),
        "total_turnover": float(daily["turnover"].sum()),
        "total_cost_5bps_return_units": float(daily["cost_5bps"].sum()),
        "total_cost_10bps_return_units": float(daily["cost_10bps"].sum()),
    }
    return metrics, diagnostics


def verify_accounting(signals, daily, trades, open_trades):
    require(daily["executed_position_state"].tolist() == [FLAT] + signals["position_state"].iloc[:-1].tolist(),
            "Positions must be shifted by exactly one observation.")
    require((daily["position_decision_date"].iloc[1:].to_numpy() < daily.index[1:].to_numpy()).all(),
            "A return-earning position must use an earlier decision date.")
    require(daily[["return_V", "return_MA"]].iloc[0].isna().all(), "First asset returns must remain undefined.")
    require(np.isfinite(daily[["return_V", "return_MA"]].iloc[1:].to_numpy()).all(), "Invalid asset returns.")
    require((daily["weight_V"] + daily["weight_MA"]).eq(0).all(), "Non-neutral target weights.")
    require(daily["absolute_gross_exposure"].isin([0.0, 1.0]).all(), "Invalid gross exposure.")
    for i in np.flatnonzero(signals["entry_flag"].to_numpy()):
        require(daily["executed_position_state"].iloc[i] == FLAT, "Entry received same-row return.")
        if i + 1 < len(daily):
            require(daily["executed_position_state"].iloc[i+1] == signals["position_state"].iloc[i], "Entry lag mismatch.")
    for i in np.flatnonzero(signals["exit_flag"].to_numpy()):
        require(daily["executed_position_state"].iloc[i] != FLAT, "Exit removed already-earned same-row return.")
        if i + 1 < len(daily):
            require(daily["executed_position_state"].iloc[i+1] == FLAT, "Exit lag mismatch.")
    for row in trades.itertuples():
        block = daily.loc[row.first_return_date:row.exit_cost_date]
        require(block.iloc[0]["turnover"] == 1 and block.iloc[-1]["turnover"] == 1,
                "Entry/exit turnover missing.")
        require(block.iloc[-1]["gross_return"] == 0, "Exit-cost row unexpectedly earns asset return.")
        # Independently compound only exposed gross returns, then the first-flat exit charge.
        for key, rate in SCENARIOS:
            factor = 1.0
            for j, gross_return in enumerate(block["gross_return"].iloc[:-1]):
                factor *= 1 + gross_return - (rate if j == 0 else 0.0)
            factor *= 1 - rate
            np.testing.assert_allclose(factor - 1, getattr(row, f"{key}_trade_return"), rtol=1e-12, atol=1e-14)
    require(len(trades) == int(signals["exit_flag"].iloc[:-1].sum()), "Completed signal/backtest counts differ.")
    require(len(trades) + open_trades == int(signals["entry_flag"].iloc[:-1].sum()), "Entry accounting mismatch.")
    if not open_trades:
        require(daily["turnover"].sum() == 2 * len(trades), "Aggregate round-trip turnover mismatch.")
        require(daily["absolute_gross_exposure"].sum() == trades["holding_observations"].sum(), "Holding/exposure mismatch.")
        for key, _ in SCENARIOS:
            np.testing.assert_allclose((1 + trades[f"{key}_trade_return"]).prod(),
                                       daily[equity_column(key)].iloc[-1], rtol=1e-12, atol=1e-14)
    require((daily["net_equity_10bps"] <= daily["net_equity_5bps"] + 1e-14).all()
            and (daily["net_equity_5bps"] <= daily["gross_equity"] + 1e-14).all(), "Cost scenario ordering failed.")


def plot_results(daily):
    styles = (("gross", "Gross (0 bps)", "tab:blue"),
              ("net_5bps", "Net (5 bps / turnover)", "tab:orange"),
              ("net_10bps", "Net (10 bps / turnover)", "tab:red"))
    for drawdown, filename in ((False, OUTPUTS[2]), (True, OUTPUTS[3])):
        figure, axis = plt.subplots(figsize=(12, 6), layout="constrained")
        for key, label, color in styles:
            column = drawdown_column(key) if drawdown else equity_column(key)
            axis.plot(daily.index, daily[column] * (100 if drawdown else 1), label=label, color=color, linewidth=1.2)
        axis.axhline(0 if drawdown else 1, color="0.5", linewidth=0.7, linestyle="--")
        axis.set(title="V/MA DEVELOPMENT-SAMPLE " + ("Drawdown" if drawdown else "Equity")
                 + " | One-row attribution; fixed target weights",
                 xlabel="2015-2025 development sample (includes FLAT warm-up)",
                 ylabel="Drawdown (%)" if drawdown else "Equity (initial = 1)")
        axis.set_xlim(daily.index[0], daily.index[-1])
        axis.legend(loc="best", fontsize=9)
        axis.grid(True, alpha=0.2)
        figure.savefig(RESULTS / filename, dpi=150)
        plt.close(figure)


def make_report(daily, metrics, diagnostics, input_hashes, captured):
    lines = [
        "Project Signal - V/MA Development Backtest",
        "THIS IS DEVELOPMENT-SAMPLE PERFORMANCE.",
        "Not out-of-sample evidence: V/MA was selected and studied using 2015-2025 data.",
        "No result is proof of alpha, stable cointegration or future profitability.", "",
        "Specification reference: STRATEGY_SPEC_VMA.md / VMA_SIGNAL_V1 (unchanged).",
        "Signal file reused and audited; no signal regeneration or parameter change.",
        "Signal parameters: prior 252 OLS observations; 60-spread Z-score, ddof=1; entry |z|>=2; exit |z|<=0.5; max holding 20.",
        f"Sample: {daily.index[0].date()} through {daily.index[-1].date()}; {len(daily)} observations.",
        "Execution and sizing assumptions (current-task instructions):",
        "return_t = price_t / price_(t-1) - 1; return_t uses the saved position decision at t-1.",
        "executed_position_state is a return-attribution state, not evidence of actual fills.",
        "FLAT: (0,0); LONG_V_SHORT_MA: (+0.5,-0.5); SHORT_V_LONG_MA: (-0.5,+0.5).",
        "gross_return_t = weight_V,t * return_V,t + weight_MA,t * return_MA,t.",
        "Close-to-close research approximation; no intraday execution is modeled.",
        *METHODOLOGICAL_WARNINGS, "",
        "Cost assumptions: exactly 0, 5 and 10 bps per dollar of target-weight turnover.",
        "turnover_t = abs(weight_V,t-weight_V,t-1) + abs(weight_MA,t-weight_MA,t-1); initial prior weights are zero.",
        "net_return_t = gross_return_t - turnover_t * cost_rate; no estimated/optimized costs.",
        "Metrics use all N-1=2765 price intervals, including FLAT and warm-up observations; 252 observations/year; risk-free rate=0.",
        "Initial asset returns remain NaN; initial FLAT portfolio return is 0 and equity is 1. This initial row is excluded from annualization.",
        "Cumulative return = product(1+r)-1; annualised return = final_equity**(252/(N-1))-1.",
        "Annualised volatility = sample_std(r,ddof=1)*sqrt(252); Sharpe = mean(r)/sample_std(r)*sqrt(252).",
        "Drawdown = equity/running_peak-1, including initial equity 1; maximum drawdown is the minimum (negative) value.",
        "Trade holding length counts exposed close-to-close return intervals. Entry cost is booked on the first exposed row; exit cost on the first subsequent FLAT row.",
        "Trade return compounds every daily scenario return from first exposed row through exit-cost row inclusive. Win means strictly positive return.",
        "No forced terminal liquidation; no final alignment loss in this completed sample (all 52 signal trades have aligned exits).", "",
        "Performance and trade metrics (returns/fractions in decimal units):",
    ]
    for key, _ in SCENARIOS:
        lines.extend([f"[{key}]", *(f"{name}: {value!r}" for name, value in metrics[key].items()), ""])
    lines.extend(["Trade / exposure / turnover diagnostics:", *(f"{name}: {value!r}" for name, value in diagnostics.items()),
        "Exposure fractions use all 2766 development rows. Turnover/cost sums are normalized return units, not dollar amounts or compounded performance drag.", "",
        "Integrity checks:",
        "PASS: frozen specification, generator, price snapshot and saved signal SHA-256 provenance validated before analysis.",
        "PASS: saved logs, OLS audit dates/coefficients, spread standardization, state transitions and generation-report counts verified without regenerating signals.",
        "PASS: positions earning return_t use exactly the saved decision at t-1; all entry/exit alignment boundaries checked.",
        "PASS: completed-trade entry and exit costs reconcile to the daily series; compounded trade factors reconcile to scenario equity.",
        "PASS: holdings, directions, trade counts, invested intervals, turnover and cost ordering cross-checked.",
        "PASS: no 2026 market data accessed; no downloads, credentials, parameter/threshold optimization or alternative strategy test.",
        "PASS: source files and STRATEGY_SPEC_VMA.md retained their original hashes after execution.", "",
        "Limitations:",
        "- Development selection/data snooping and prior mixed cointegration evidence remain; this is not OOS validation.",
        "- One-row attribution and daily fixed weights are current-task approximations differing from the unchanged frozen execution/units prose, as explained above.",
        "- Target-weight turnover omits drift rebalancing; 5/10 bps assumptions are not actual broker execution cost estimates.",
        "- No taxes, borrow fees/availability, market impact, financing, explicit slippage or intraday execution model.",
        "- Current adjusted-price histories are not point-in-time vendor vintages; corporate-action adjustments and survivor selection remain limitations.",
        "- Sharpe uses 252 scaling, rf=0 and sample volatility; no serial-correlation adjustment, confidence interval or alpha test.",
        "- Flat cash earns zero; equity is a compounded normalized research index, not broker-account accounting.",
        "- No strategy was changed in response to positive or negative performance.", "",
        "Reproducibility:", f"Python: {platform.python_version()}",
        "Packages: " + ", ".join(f"{name}=={version(name)}" for name in ("numpy", "pandas", "matplotlib")),
        f"Backtest script SHA-256: {sha256(Path(__file__))}",
        *(f"Input SHA-256 {path.relative_to(ROOT).as_posix()}: {digest}" for path, digest in input_hashes.items()), "",
        "Runtime warnings/errors:",
        *([f"{w.category.__name__}: {w.message}" for w in captured] if captured else ["None."]),
        "Methodological warnings: two execution/sizing convention differences explicitly recorded above.", "",
        "Created files:", "- backtest_v_ma_development.py", *(f"- results/{name}" for name in OUTPUTS), "",
        "Next approved step (not performed): acquire previously unseen 2026 V/MA market data and run a true out-of-sample evaluation without modifying the strategy based on development performance.",
        "The original specification remains frozen; this descriptive approximation does not silently replace its execution/units convention.",
    ])
    return "\n".join(lines) + "\n"


def main():
    inputs = (SPEC, SIGNALS, ROOT / "build_v_ma_signals.py", ROOT / "data" / "v_ma_prices.csv",
              ROOT / "data" / "v_ma_prices.metadata.json", GENERATION_REPORT)
    input_hashes = {path: sha256(path) for path in inputs}
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        signals = validate_saved_signals()
        daily = calculate_daily(signals)
        trades, open_trades = reconstruct_trades(signals, daily)
        verify_accounting(signals, daily, trades, open_trades)
        metrics, diagnostics = summarize(daily, trades, open_trades)
        # Write only this task's outputs after numerical/integrity checks pass.
        RESULTS.mkdir(exist_ok=True)
        daily.to_csv(RESULTS / OUTPUTS[0], index_label="Date", date_format="%Y-%m-%d")
        trades.to_csv(RESULTS / OUTPUTS[1], index=False, date_format="%Y-%m-%d")
        plot_results(daily)
    require(all(sha256(path) == digest for path, digest in input_hashes.items()), "A source file changed during execution.")
    report = make_report(daily, metrics, diagnostics, input_hashes, captured)
    (RESULTS / OUTPUTS[4]).write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
