# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Authoritative development implementation of frozen next-close/fixed-unit V/MA.

Only saved 2015-2025 signals/prices are loaded. No signals are regenerated,
no strategy parameter is varied, and legacy backtest artifacts are read-only.
"""

from importlib.metadata import version
from pathlib import Path
import platform
import re
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from backtest_v_ma_development import (
    FLAT, LONG_V, SHORT_V, ROOT, SPEC, SIGNALS, GENERATION_REPORT,
    require, sha256, validate_saved_signals,
)


RESULTS = ROOT / "results"
SCENARIOS = (("gross", 0.0), ("net_5bps", 0.0005), ("net_10bps", 0.001))
DIRECTIONS = {LONG_V: np.array([1.0, -1.0]), SHORT_V: np.array([-1.0, 1.0])}
LEGACY_SCRIPT = ROOT / "backtest_v_ma_development.py"
LEGACY_SCRIPT_HASH = "cfcdc1508aba37b98aad9657274b226f3382ba7161b489e219fb681254b28a45"
OLD_REPORT = RESULTS / "v_ma_development_backtest_report.txt"
OLD_DAILY = RESULTS / "v_ma_development_backtest.csv"
OLD_TRADES = RESULTS / "v_ma_development_trades.csv"
OUTPUTS = (
    "v_ma_development_fixed_units_backtest.csv",
    "v_ma_development_fixed_units_trades.csv",
    "v_ma_development_fixed_units_report.txt",
    "v_ma_development_fixed_units_equity_curve.png",
    "v_ma_development_fixed_units_drawdown.png",
)


def simulate(signals, scenario, cost_rate):
    """Mark old units to today's close, then execute yesterday's order."""
    prices = signals[["V", "MA"]].to_numpy()
    equity, cash = 1.0, 1.0
    units = np.zeros(2)
    state, active = FLAT, None
    rows, trades = [], []
    for i, date in enumerate(signals.index):
        prior_equity, before_units, before_state = equity, units.copy(), state
        price = prices[i]
        pnl = float(np.dot(before_units, price - prices[i-1])) if i else 0.0
        pre_execution_equity = prior_equity + pnl
        require(np.isfinite(pre_execution_equity) and pre_execution_equity > 0,
                f"Non-positive/non-finite equity at {date.date()}; no discretionary liquidation rule added.")
        before_id = active["trade_id"] if active is not None else 0
        order = signals.iloc[i-1] if i else None
        action = "NONE"
        if order is not None and bool(order["entry_flag"]):
            require(state == FLAT and active is None and not units.any(), "Entry while already invested.")
            state, action = order["position_state"], "ENTRY"
            # Entry equity is marked to execution close BEFORE charging entry cost.
            units = DIRECTIONS[state] * (0.5 * pre_execution_equity) / price
            active = {
                "scenario": scenario, "trade_id": int(order["trade_id"]), "direction": state,
                "entry_signal_date": signals.index[i-1], "entry_execution_date": date,
                "entry_index": i, "entry_equity_before_cost": pre_execution_equity,
                "entry_price_V": price[0], "entry_price_MA": price[1],
                "shares_V": units[0], "shares_MA": units[1],
            }
        elif order is not None and bool(order["exit_flag"]):
            require(state != FLAT and active is not None, "Exit while FLAT.")
            require(int(order["trade_id"]) == active["trade_id"], "Exit trade ID mismatch.")
            # before_units already earned P&L THROUGH the exit execution close.
            units, state, action = np.zeros(2), FLAT, "EXIT"

        traded_units = units - before_units
        traded_notional = float(np.dot(np.abs(traded_units), price))
        cost = cost_rate * traded_notional
        equity = pre_execution_equity - cost
        cash -= float(np.dot(traded_units, price)) + cost
        require(np.isfinite(equity) and equity > 0, "Non-positive/non-finite post-cost equity.")
        np.testing.assert_allclose(equity, cash + np.dot(units, price), rtol=1e-12, atol=1e-14)
        if action == "ENTRY":
            active["entry_cost"] = cost
            active["entry_notional_traded"] = traded_notional
            active["entry_equity_after_cost"] = equity
        elif action == "EXIT":
            entry_index = active.pop("entry_index")
            closed = dict(active)
            closed.update({
                "exit_signal_date": signals.index[i-1], "exit_execution_date": date,
                "first_pnl_date": signals.index[entry_index+1], "last_pnl_date": date,
                "exit_price_V": price[0], "exit_price_MA": price[1],
                "holding_observations": i - entry_index, "exit_reason": order["exit_reason"],
                "exit_notional_traded": traded_notional, "exit_cost": cost,
                "total_cost": active["entry_cost"] + cost,
                "total_dollar_turnover": active["entry_notional_traded"] + traded_notional,
                "exit_equity_after_cost": equity,
                "trade_pnl_before_cost": float(np.dot(
                    np.array([active["shares_V"], active["shares_MA"]]),
                    price - np.array([active["entry_price_V"], active["entry_price_MA"]]))),
                "trade_return": equity / active["entry_equity_before_cost"] - 1,
            })
            require(closed["holding_observations"] == int(order["holding_observations"]) <= 20,
                    "Executed holding length differs from frozen signal age.")
            closed["trade_pnl_after_cost"] = closed["trade_pnl_before_cost"] - closed["total_cost"]
            trades.append(closed)
            active = None
        rows.append({
            "Date": date, "return_position_state": before_state,
            "executed_position_state": state, "execution_action": action,
            "execution_signal_date": signals.index[i-1] if action != "NONE" else pd.NaT,
            "trade_id_before_close": before_id, "trade_id_after_close": active["trade_id"] if active else 0,
            "shares_V_before_close": before_units[0], "shares_MA_before_close": before_units[1],
            "shares_V_after_close": units[0], "shares_MA_after_close": units[1],
            "equity_previous_close": prior_equity, "equity_before_execution": pre_execution_equity,
            "pnl_before_cost": pnl, "dollar_turnover": traded_notional,
            "transaction_cost": cost, "cash_after_close": cash,
            "portfolio_return": (pnl - cost) / prior_equity, "equity": equity,
        })
    daily = pd.DataFrame(rows).set_index("Date")
    daily["drawdown"] = daily["equity"] / daily["equity"].cummax().clip(lower=1.0) - 1
    return daily, pd.DataFrame(trades), int(active is not None)


def verify_scenario(signals, daily, trades, open_trades, cost_rate):
    """Reconcile units, fills, cash, endpoint P&L, costs and compounded equity."""
    state = signals["position_state"]
    require(daily["executed_position_state"].tolist() == state.shift(1, fill_value=FLAT).tolist(),
            "End-of-close positions do not follow next-close execution.")
    require(daily["return_position_state"].tolist() == state.shift(2, fill_value=FLAT).tolist(),
            "P&L-earning positions do not follow next-close execution.")
    action = pd.Series("NONE", index=signals.index)
    action.loc[signals["entry_flag"].shift(1, fill_value=False)] = "ENTRY"
    action.loc[signals["exit_flag"].shift(1, fill_value=False)] = "EXIT"
    require(action.equals(daily["execution_action"]), "Execution action dates differ from saved signals.")
    before = daily[["shares_V_before_close", "shares_MA_before_close"]].to_numpy()
    after = daily[["shares_V_after_close", "shares_MA_after_close"]].to_numpy()
    np.testing.assert_array_equal(before[1:], after[:-1])
    np.testing.assert_array_equal(before[action.eq("NONE")], after[action.eq("NONE")])
    require(daily.loc[action.eq("NONE"), "dollar_turnover"].eq(0).all(), "Turnover without traded units.")
    require(daily.loc[action.eq("NONE"), "transaction_cost"].eq(0).all(), "Cost during unchanged holdings.")
    require(daily.loc[action.eq("ENTRY"), "pnl_before_cost"].eq(0).all(), "New entry earned P&L at its execution close.")
    price_deltas = signals[["V", "MA"]].diff().iloc[1:].to_numpy()
    np.testing.assert_allclose(daily["pnl_before_cost"].iloc[1:], (before[1:] * price_deltas).sum(axis=1),
                               rtol=1e-12, atol=1e-14)
    np.testing.assert_allclose(daily["dollar_turnover"], (np.abs(after - before) * signals[["V", "MA"]]).sum(axis=1),
                               rtol=1e-12, atol=1e-14)
    np.testing.assert_allclose(daily["transaction_cost"], daily["dollar_turnover"] * cost_rate, rtol=1e-12, atol=1e-14)
    np.testing.assert_allclose((1 + daily["portfolio_return"]).cumprod(), daily["equity"], rtol=1e-12, atol=1e-14)
    np.testing.assert_allclose(daily["equity"], 1 + (daily["pnl_before_cost"] - daily["transaction_cost"]).cumsum(),
                               rtol=1e-12, atol=1e-14)
    for trade in trades.itertuples():
        block = daily.loc[trade.entry_execution_date:trade.exit_execution_date]
        units = np.array([trade.shares_V, trade.shares_MA])
        np.testing.assert_array_equal(block[["shares_V_after_close", "shares_MA_after_close"]].iloc[:-1].to_numpy(),
                                      np.tile(units, (len(block) - 1, 1)))
        np.testing.assert_array_equal(block[["shares_V_before_close", "shares_MA_before_close"]].iloc[1:].to_numpy(),
                                      np.tile(units, (len(block) - 1, 1)))
        np.testing.assert_allclose(np.abs(units) * [trade.entry_price_V, trade.entry_price_MA],
                                   np.repeat(0.5 * trade.entry_equity_before_cost, 2), rtol=1e-12, atol=1e-14)
        for saved, calculated in (
            (trade.trade_pnl_before_cost, block["pnl_before_cost"].sum()),
            (trade.total_cost, block["transaction_cost"].sum()),
            (trade.total_dollar_turnover, block["dollar_turnover"].sum()),
            (trade.trade_return, trade.trade_pnl_after_cost / trade.entry_equity_before_cost),
            (1 + trade.trade_return, (1 + block["portfolio_return"]).prod()),
        ):
            np.testing.assert_allclose(saved, calculated, rtol=1e-11, atol=1e-13)
    require(len(trades) == int(signals["exit_flag"].iloc[:-1].sum()), "Completed-trade count mismatch.")
    require(len(trades) + open_trades == int(signals["entry_flag"].iloc[:-1].sum()), "Executed-entry count mismatch.")
    if open_trades == 0:
        np.testing.assert_allclose((1 + trades["trade_return"]).prod(), daily["equity"].iloc[-1], rtol=1e-12, atol=1e-14)
        np.testing.assert_allclose(trades["total_cost"].sum(), daily["transaction_cost"].sum(), rtol=1e-12, atol=1e-14)
        require(int(daily["return_position_state"].ne(FLAT).sum()) == trades["holding_observations"].sum(),
                "Invested intervals do not equal completed holding intervals.")


def performance_metrics(daily, trades, open_trades):
    returns = daily["portfolio_return"].iloc[1:]
    final_equity = float(daily["equity"].iloc[-1])
    std = float(returns.std(ddof=1))
    return {
        "cumulative_return": final_equity - 1,
        "annualised_return": final_equity ** (252 / len(returns)) - 1,
        "annualised_volatility": float(std * np.sqrt(252)),
        "annualised_sharpe_rf0": float(returns.mean() / std * np.sqrt(252)) if std > 0 else None,
        "maximum_drawdown": float(daily["drawdown"].min()),
        "completed_trades": len(trades), "open_trades": open_trades,
        "long_V_short_MA_trades": int(trades["direction"].eq(LONG_V).sum()),
        "short_V_long_MA_trades": int(trades["direction"].eq(SHORT_V).sum()),
        "trade_win_rate": float(trades["trade_return"].gt(0).mean()),
        "average_trade_return": float(trades["trade_return"].mean()),
        "median_trade_return": float(trades["trade_return"].median()),
        "best_trade_return": float(trades["trade_return"].max()),
        "worst_trade_return": float(trades["trade_return"].min()),
        "average_holding_observations": float(trades["holding_observations"].mean()),
        "median_holding_observations": float(trades["holding_observations"].median()),
        "invested_observations": int(daily["return_position_state"].ne(FLAT).sum()),
        "invested_fraction_all_development_rows": float(daily["return_position_state"].ne(FLAT).mean()),
        "invested_fraction_observed_return_intervals": float(daily["return_position_state"].iloc[1:].ne(FLAT).mean()),
        "total_dollar_turnover": float(daily["dollar_turnover"].sum()),
        "total_transaction_cost": float(daily["transaction_cost"].sum()),
    }


def compare_saved_legacy(signals, metrics):
    """Read prior results for reconciliation; never rerun the old strategy."""
    text = OLD_REPORT.read_text(encoding="utf-8")
    old_daily = pd.read_csv(OLD_DAILY, float_precision="round_trip")
    old_trades = pd.read_csv(OLD_TRADES, float_precision="round_trip")
    require(old_daily["Date"].tolist() == signals.index.strftime("%Y-%m-%d").tolist(), "Legacy dates differ.")
    np.testing.assert_array_equal(old_daily[["V", "MA"]].to_numpy(), signals[["V", "MA"]].to_numpy())
    old_metrics = {}
    comparison = {}
    for scenario, _ in SCENARIOS:
        match = re.search(rf"\[{scenario}\]\n(.*?)(?:\n\n)", text, re.DOTALL)
        require(match is not None, "Legacy report section missing.")
        old = {name: float(value) for name, value in (line.split(": ", 1) for line in match.group(1).splitlines())}
        column = "gross_equity" if scenario == "gross" else scenario.replace("net_", "net_equity_")
        np.testing.assert_allclose(old["cumulative_return"], old_daily[column].iloc[-1] - 1, rtol=1e-12, atol=1e-14)
        old_metrics[scenario] = old
        old_drag = old_metrics["gross"]["cumulative_return"] - old["cumulative_return"]
        new_drag = metrics["gross"]["cumulative_return"] - metrics[scenario]["cumulative_return"]
        comparison[scenario] = {
            "old_cumulative_return": old["cumulative_return"],
            "corrected_cumulative_return": metrics[scenario]["cumulative_return"],
            "cumulative_return_difference": metrics[scenario]["cumulative_return"] - old["cumulative_return"],
            "old_sharpe": old["annualised_sharpe_rf0"],
            "corrected_sharpe": metrics[scenario]["annualised_sharpe_rf0"],
            "sharpe_difference": metrics[scenario]["annualised_sharpe_rf0"] - old["annualised_sharpe_rf0"],
            "old_cost_impact_gross_minus_net_cumulative": old_drag,
            "corrected_cost_impact_gross_minus_net_cumulative": new_drag,
            "cost_impact_difference": new_drag - old_drag,
            "old_completed_trades": len(old_trades),
            "corrected_completed_trades": metrics[scenario]["completed_trades"],
            "completed_trade_count_difference": metrics[scenario]["completed_trades"] - len(old_trades),
        }
    return comparison


def plot_scenarios(dailies):
    styles = (("gross", "Gross (0 bps)", "tab:blue"), ("net_5bps", "Net (5 bps)", "tab:orange"),
              ("net_10bps", "Net (10 bps)", "tab:red"))
    for column, filename, ylabel in (("equity", OUTPUTS[3], "Portfolio equity (initial = 1)"),
                                     ("drawdown", OUTPUTS[4], "Drawdown (%)")):
        fig, axis = plt.subplots(figsize=(12, 6), layout="constrained")
        for scenario, label, color in styles:
            daily = dailies[scenario]
            axis.plot(daily.index, daily[column] * (100 if column == "drawdown" else 1),
                      label=label, color=color, linewidth=1.2)
        axis.axhline(0 if column == "drawdown" else 1, color="0.5", linewidth=0.7, linestyle="--")
        axis.set(title=f"V/MA DEVELOPMENT-SAMPLE {column.title()} | Next-close execution; fixed units",
                 xlabel="2015-2025 development sample (includes FLAT warm-up)", ylabel=ylabel)
        axis.set_xlim(daily.index[0], daily.index[-1])
        axis.legend(loc="best", fontsize=9)
        axis.grid(True, alpha=0.2)
        fig.savefig(RESULTS / filename, dpi=150)
        plt.close(fig)


def make_report(signals, metrics, comparison, input_hashes, captured):
    lines = [
        "Project Signal - Authoritative V/MA Fixed-Unit Development Backtest",
        "THIS IS DEVELOPMENT-SAMPLE PERFORMANCE; NOT OUT-OF-SAMPLE EVIDENCE.",
        "V/MA was selected and studied using 2015-2025 data. No outcome proves alpha or future profitability.",
        "Authority is determined by conformity with the frozen specification, not by which implementation performs better.", "",
        "Frozen-specification audit:",
        "STRATEGY_SPEC_VMA.md / VMA_SIGNAL_V1 explicitly specifies next-close execution and fixed units until exit.",
        "No specification clarification/edit was necessary; its original bytes and parameters remain unchanged.",
        "Signal at close t -> execute at close t+1 -> keep units fixed until the next-close execution of the exit signal.",
        "Entry at close t+1 earns no price-change P&L on t+1; first P&L is from t+1 to t+2. Entry cost is paid at t+1.",
        "Exit signal at t keeps units through the t+1 close, including that interval's P&L, then liquidates and pays exit cost.",
        "Execution implementation details recorded for this correction before any 2026 market-data inspection, not selected using performance:",
        "- Each cost scenario has its own equity path, initially 1.0, and sizes each new trade from its own pre-entry equity.",
        "- Mark existing holdings to today's adjusted close first. At entry, each leg's notional magnitude is 0.5 * equity BEFORE entry costs.",
        "- units = signed entry notional / execution-date adjusted close; fractional adjusted-price research units remain fixed.",
        "- Charge actual traded notional = sum(abs(change in units) * execution close) times exactly 0, 0.0005 or 0.001.",
        "- Units are not reduced after charging entry cost. Consequently gross exposure relative to post-cost equity can initially exceed one slightly.",
        "- Exit notional uses the unchanged units and actual exit adjusted closes; it need not equal entry notional.",
        "- Daily P&L = prior-close units dot today's adjusted-price changes; equity = prior equity + P&L - execution costs.",
        "- Cash is tracked independently: cash -= traded units dot execution prices + costs; equity = cash + units dot prices.",
        "- Daily return = (P&L-cost)/prior-close equity. Trade return = exit equity after costs / entry equity before costs - 1.",
        "- No daily rebalancing, forced sample-end liquidation, extra costs, signal regeneration or performance-driven choices.", "",
        f"Sample: {signals.index[0].date()} through {signals.index[-1].date()}; observations={len(signals)}; return_intervals={len(signals)-1}.",
        "Parameters unchanged: V/MA; prior 252 OLS observations; 60-spread Z-score ddof=1; entry |z|>=2; exit |z|<=0.5; max holding 20.",
        "Metrics use all N-1 price intervals, including FLAT/warm-up; 252 observations/year; rf=0; sample volatility ddof=1.",
        "Cumulative return = ending equity - 1; annualised return = ending equity**(252/(N-1))-1.",
        "Annualised volatility = std(daily_return)*sqrt(252); Sharpe = mean(daily_return)/std(daily_return)*sqrt(252).",
        "Drawdown = equity/running_peak-1 with initial peak=1; maximum drawdown is the negative minimum.",
        "Holding length = exit execution index - entry execution index. Invested fraction counts intervals entered with nonzero units / all development rows.",
        "The alternate denominator N-1 observed return intervals is also reported explicitly; it does not change any position or performance calculation.",
        "Dollar turnover and costs use normalized portfolio capital units (initial=1), not target-weight changes or real dollar claims.",
        "Trade win means strictly positive return. Trade return includes both actual entry and exit cost deductions.", "",
        "Corrected metrics (returns/fractions in decimal units; Sharpe unitless):",
    ]
    for scenario, _ in SCENARIOS:
        lines.extend([f"[{scenario}]", *(f"{key}: {value!r}" for key, value in metrics[scenario].items()), ""])
    lines.extend(["Old approximation versus authoritative correction (difference = corrected minus old):",
                  "Cost impact = gross cumulative return minus scenario net cumulative return; it includes compounding and cost-induced future sizing effects.",
                  "Multiply return/cost-impact differences by 100 to express percentage points; Sharpe differences are not percentage points."])
    for scenario, _ in SCENARIOS:
        lines.extend([f"[comparison_{scenario}]", *(f"{key}: {value!r}" for key, value in comparison[scenario].items()), ""])
    lines.extend([
        "Mechanical explanation: the corrected model earns P&L one interval later at entry and retains the final interval through the next-close exit.",
        "Fixed units cause exposures/weights to drift; there is no daily return compounding by reset +/-0.5 weights inside a trade.",
        "Cost scenarios resize the NEXT trade from their own remaining equity, and costs use actual entry/exit notional.",
        "The old target-weight turnover total (104) is not directly comparable to corrected dollar turnover. Compare cumulative cost drag in common return units instead.",
        "No performance-based choice was made; no separate timing-only/sizing-only or alternative-parameter variants were tested.", "",
        "Integrity checks:",
        "PASS: existing signal/price validation reused in read-only mode; frozen specification, generator and signal hashes match; no signals regenerated.",
        "PASS: every execution action uses the previous observation's signal; P&L uses units established before the current price interval.",
        "PASS: every trade retains identical units between entry and exit; no non-execution turnover or transaction costs.",
        "PASS: independent cash/holdings equity, endpoint-price P&L, daily returns, trade returns and costs reconcile.",
        "PASS: holding lengths, trade IDs, entry/exit counts and invested intervals reconcile with frozen signals.",
        "PASS: original approximation is read from saved outputs only; old scripts/outputs and all other pre-existing inputs remain unchanged.",
        "PASS: no 2026 market data accessed; no network/token use; no changed parameters, optimization or additional pair.", "",
        "Research limitations:",
        "- Development selection/data snooping, failed multiplicity adjustments and changing beta remain; this is not OOS validation.",
        "- Adjusted-close prices define synthetic adjusted-price units, not literal raw exchange shares. Point-in-time adjustment vintages are not established.",
        "- Next-close fills are research assumptions; auction access, fill feasibility and intraday execution are not simulated.",
        "- Fixed 0/5/10 bps are cost sensitivity assumptions, not broker cost estimates. No borrow fees/availability, financing, taxes or market impact.",
        "- Cash earns zero; no leverage/margin-call model or forced terminal exit. Non-positive equity would stop this script rather than invent a rule.",
        "- Fixed-unit gross/net exposure drifts; entry dollar neutrality does not ensure neutrality later or beta neutrality.",
        "- Sharpe uses sqrt(252) scaling without serial-correlation adjustment or confidence intervals. No result proves alpha.", "",
        "Reproducibility:", f"Python: {platform.python_version()}",
        "Packages: " + ", ".join(f"{name}=={version(name)}" for name in ("numpy", "pandas", "matplotlib")),
        f"New script SHA-256: {sha256(Path(__file__))}",
        *(f"Input SHA-256 {path.relative_to(ROOT).as_posix()}: {digest}" for path, digest in input_hashes.items()), "",
        "Warnings/errors:", *([f"{w.category.__name__}: {w.message}" for w in captured] if captured else ["None during input validation, simulation, accounting checks or plotting."]),
        "Specification audit: timing/fixed-units intent was explicit; no ambiguity required editing STRATEGY_SPEC_VMA.md.",
        "Terminal state: " + ", ".join(f"{key} open_trades={value['open_trades']}" for key, value in metrics.items()), "",
        "Created files:", "- backtest_v_ma_development_fixed_units.py", *(f"- results/{name}" for name in OUTPUTS),
        "Daily CSV has one row per date and scenario-prefixed accounting columns; trade CSV has one row per trade per scenario.", "",
        "Next approved research step (not performed): acquire previously unseen 2026 V/MA data and run the frozen strategy as a true out-of-sample evaluation, without changing any specification based on either development backtest.",
    ])
    return "\n".join(lines) + "\n"


def main():
    require(sha256(LEGACY_SCRIPT) == LEGACY_SCRIPT_HASH, "Legacy validator/implementation changed; review required.")
    protected = (SPEC, SIGNALS, ROOT / "build_v_ma_signals.py", ROOT / "data" / "v_ma_prices.csv",
                 ROOT / "data" / "v_ma_prices.metadata.json", GENERATION_REPORT, LEGACY_SCRIPT,
                 OLD_REPORT, OLD_DAILY, OLD_TRADES, RESULTS / "v_ma_development_equity_curve.png",
                 RESULTS / "v_ma_development_drawdown.png")
    input_hashes = {path: sha256(path) for path in protected}
    dailies, ledgers, metrics = {}, {}, {}
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        signals = validate_saved_signals()
        for scenario, cost_rate in SCENARIOS:
            daily, trades, open_trades = simulate(signals, scenario, cost_rate)
            verify_scenario(signals, daily, trades, open_trades, cost_rate)
            dailies[scenario], ledgers[scenario] = daily, trades
            metrics[scenario] = performance_metrics(daily, trades, open_trades)
        comparison = compare_saved_legacy(signals, metrics)
        common = ["return_position_state", "executed_position_state", "execution_action", "execution_signal_date",
                  "trade_id_before_close", "trade_id_after_close"]
        for scenario, _ in SCENARIOS:
            pd.testing.assert_frame_equal(dailies["gross"][common], dailies[scenario][common], check_exact=True)
        combined = signals[["V", "MA", "position_state", "entry_flag", "exit_flag"]].rename(columns={"position_state": "signal_position_state"})
        combined = combined.join(dailies["gross"][common])
        for scenario, _ in SCENARIOS:
            combined = combined.join(dailies[scenario].drop(columns=common).add_prefix(scenario + "_"))
        combined.to_csv(RESULTS / OUTPUTS[0], index_label="Date", date_format="%Y-%m-%d")
        pd.concat(ledgers.values(), ignore_index=True).to_csv(RESULTS / OUTPUTS[1], index=False, date_format="%Y-%m-%d")
        plot_scenarios(dailies)
    require(all(sha256(path) == digest for path, digest in input_hashes.items()), "Pre-existing input/output was modified.")
    report = make_report(signals, metrics, comparison, input_hashes, captured)
    (RESULTS / OUTPUTS[2]).write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
