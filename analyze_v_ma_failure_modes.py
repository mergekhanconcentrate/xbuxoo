"""Descriptive diagnostics of saved fixed-unit trades; no simulation or data fetch.

Development and OOS remain separate. Prices, signals, ledgers, daily accounting,
strategy code and the specification are read-only inputs.
"""

from importlib.metadata import version
from pathlib import Path
import json
import platform
import re
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import backtest_v_ma_development_fixed_units as engine


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
OUTPUTS = (
    "v_ma_failure_mode_diagnostics.txt",
    "v_ma_trade_diagnostics_development.csv",
    "v_ma_trade_diagnostics_oos_2026.csv",
    "v_ma_trade_return_distribution_development.png",
    "v_ma_trade_pnl_sequence_development.png",
    "v_ma_trade_returns_oos_2026.png",
)
SAMPLES = {
    "development": {
        "prices": "data/v_ma_prices.csv",
        "signals": "data/v_ma_signals_development.csv",
        "daily": "results/v_ma_development_fixed_units_backtest.csv",
        "trades": "results/v_ma_development_fixed_units_trades.csv",
        "report": "results/v_ma_development_fixed_units_report.txt",
        "start": "2015-01-02", "end": "2025-12-31", "observations": 2766,
        "completed": 52,
    },
    "oos_2026": {
        "prices": "data/v_ma_prices_oos_2026.csv",
        "signals": "data/v_ma_signals_oos_2026.csv",
        "daily": "results/v_ma_oos_2026_backtest.csv",
        "trades": "results/v_ma_oos_2026_trades.csv",
        "report": "results/v_ma_oos_2026_backtest_report.txt",
        "start": "2026-01-02", "end": "2026-09-04", "observations": 170,
        "completed": 4,
    },
}
COMMON = ["return_position_state", "executed_position_state", "execution_action",
          "execution_signal_date", "trade_id_before_close", "trade_id_after_close"]
DATES = ["entry_signal_date", "entry_execution_date", "exit_signal_date",
         "exit_execution_date", "first_pnl_date", "last_pnl_date"]
IDENTITY = ["trade_id", *DATES, "direction", "exit_reason", "holding_observations"]
require, sha256 = engine.require, engine.sha256


def protected_files():
    paths = {path for path in ROOT.iterdir() if path.is_file()
             and (path.suffix in (".py", ".md", ".txt") or path.name == ".gitignore")}
    paths.update(path for folder in (ROOT / "data", RESULTS)
                 for path in folder.iterdir() if path.is_file())
    return {path: sha256(path) for path in sorted(paths)
            if path not in {RESULTS / name for name in OUTPUTS}}


def read_timeseries(path):
    frame = pd.read_csv(path, float_precision="round_trip")
    require("Date" in frame, f"Missing Date: {path.name}")
    frame["Date"] = pd.to_datetime(frame["Date"], format="%Y-%m-%d", errors="raise")
    require(frame["Date"].notna().all() and frame["Date"].is_unique,
            f"Missing/duplicate date: {path.name}")
    require(frame["Date"].is_monotonic_increasing, f"Unordered dates: {path.name}")
    return frame.set_index("Date")


def verify_recorded_hashes():
    require(sha256(ROOT / "STRATEGY_SPEC_VMA.md") ==
            "bb880d89a1934f2f5eb01dcff29f5732bb19a49fae33bf8bec4e10683be4fbea",
            "Frozen specification changed.")
    require(sha256(ROOT / "backtest_v_ma_development_fixed_units.py") ==
            "18d5c81992b149dec5c5a0ac1a6e519ed24286c1c35d24f64ae321e243a5b5a6",
            "Authoritative fixed-unit engine changed.")
    # State evolves after successful research; historical reports retain its old hash.
    for sample in SAMPLES.values():
        text = (ROOT / sample["report"]).read_text(encoding="utf-8")
        for name, digest in re.findall(r"^Input SHA-256 (.+): ([a-f0-9]{64})$", text, re.MULTILINE):
            if name != "PROJECT_STATE.md":
                require(sha256(ROOT / name) == digest, f"Historical input changed: {name}")


def load_sample(name):
    config = SAMPLES[name]
    prices, signals, saved_daily = [read_timeseries(ROOT / config[key])
                                   for key in ("prices", "signals", "daily")]
    require(len(prices) == config["observations"], "Unexpected saved sample size.")
    require(str(prices.index[0].date()) == config["start"] and
            str(prices.index[-1].date()) == config["end"], "Saved sample dates changed.")
    for frame in (prices, signals, saved_daily):
        require(frame.index.equals(prices.index), "Source/signal/daily dates differ.")
        require({"V", "MA"}.issubset(frame.columns), "Missing V/MA prices.")
        require(np.isfinite(frame[["V", "MA"]]).all().all() and
                frame[["V", "MA"]].gt(0).all().all(), "Invalid prices.")
        np.testing.assert_array_equal(frame[["V", "MA"]], prices[["V", "MA"]])
    require(signals[["entry_flag", "exit_flag"]].dtypes.eq(bool).all(), "Invalid event flags.")
    require(signals["position_state"].notna().all(), "Missing position state.")
    pd.testing.assert_series_equal(signals["position_state"],
                                   saved_daily["signal_position_state"], check_names=False)
    require(not np.isinf(signals["zscore"].to_numpy()).any(), "Infinite saved Z-score.")
    trades = pd.read_csv(ROOT / config["trades"], float_precision="round_trip")
    required = set(IDENTITY + ["scenario", "trade_return", "trade_pnl_before_cost",
                              "trade_pnl_after_cost", "total_cost", "total_dollar_turnover",
                              "entry_equity_before_cost", "shares_V", "shares_MA"])
    require(required.issubset(trades.columns), "Incomplete authoritative ledger schema.")
    require(not trades.duplicated(["scenario", "trade_id"]).any(), "Duplicate trade IDs.")
    require(trades[list(required)].notna().all().all(), "Missing completed-trade field.")
    require(np.isfinite(trades[list(required)].select_dtypes(include="number")).all().all(),
            "Invalid completed-ledger number (unused OPEN-only fields may be blank).")
    for column in DATES:
        trades[column] = pd.to_datetime(trades[column], format="%Y-%m-%d", errors="raise")
    if "trade_status" in trades:
        require(trades["trade_status"].eq("COMPLETED").all(),
                "Snapshot now includes open trades; do not silently count them as completed.")
    require(set(trades["scenario"]) == {key for key, _ in engine.SCENARIOS}, "Scenario mismatch.")
    require(set(trades["exit_reason"]) <= {"MEAN_REVERSION", "MAX_HOLDING"}, "Unknown exit reason.")
    dailies, ledgers = {}, {}
    for scenario, cost in engine.SCENARIOS:
        ledger = trades.loc[trades["scenario"].eq(scenario)].reset_index(drop=True)
        require(len(ledger) == config["completed"] and ledger["trade_id"].is_monotonic_increasing,
                "Unexpected completed trade count/order.")
        daily = saved_daily[COMMON].join(saved_daily.filter(regex=f"^{scenario}_").rename(
            columns=lambda column: column.removeprefix(scenario + "_")))
        daily["execution_signal_date"] = pd.to_datetime(daily["execution_signal_date"],
                                                        format="%Y-%m-%d", errors="raise")
        require(np.isfinite(daily.select_dtypes(include="number")).all().all(), "Invalid daily accounting.")
        require(daily["executed_position_state"].iloc[-1] == engine.FLAT, "Unexpected terminal open position.")
        engine.verify_scenario(signals, daily, ledger, 0, cost)
        np.testing.assert_allclose(ledger["trade_pnl_after_cost"].sum(), daily["equity"].iloc[-1]-1,
                                   rtol=1e-11, atol=1e-13)
        np.testing.assert_allclose(daily["cash_after_close"] + (
            daily[["shares_V_after_close", "shares_MA_after_close"]].to_numpy()
            * prices[["V", "MA"]].to_numpy()).sum(axis=1), daily["equity"], rtol=1e-12, atol=1e-14)
        if ledgers:
            pd.testing.assert_frame_equal(ledgers["gross"][IDENTITY], ledger[IDENTITY], check_exact=True)
        dailies[scenario], ledgers[scenario] = daily, ledger
    return prices, signals, dailies, ledgers


def trade_diagnostics(name, prices, signals, dailies, ledgers):
    records = []
    for i, trade in ledgers["gross"].iterrows():
        entry, exit_ = trade["entry_execution_date"], trade["exit_execution_date"]
        entry_i, exit_i = prices.index.get_loc(entry), prices.index.get_loc(exit_)
        require(prices.index[entry_i-1] == trade["entry_signal_date"] and
                prices.index[exit_i-1] == trade["exit_signal_date"], "Ledger violates next-close execution.")
        require(exit_i-entry_i == trade["holding_observations"], "Incorrect holding interval.")
        require(trade["first_pnl_date"] == prices.index[entry_i+1] and
                trade["last_pnl_date"] == exit_, "First/last earned interval differs from ledger.")
        require(signals.at[trade["entry_signal_date"], "entry_flag"] and
                signals.at[trade["exit_signal_date"], "exit_flag"], "Missing saved event.")
        require(signals.at[trade["entry_signal_date"], "position_state"] == trade["direction"] and
                signals.at[trade["exit_signal_date"], "exit_reason"] == trade["exit_reason"],
                "Ledger direction/exit reason differs from saved signal.")
        row = {"sample": name, **trade[IDENTITY].to_dict(),
               "entry_zscore": float(signals.at[trade["entry_signal_date"], "zscore"]),
               "exit_zscore": float(signals.at[trade["exit_signal_date"], "zscore"])}
        require(np.isfinite(row["entry_zscore"]), "Entry Z-score unavailable.")
        block_prices = prices.loc[entry:exit_, ["V", "MA"]]
        for scenario, _ in engine.SCENARIOS:
            item = ledgers[scenario].iloc[i]
            np.testing.assert_array_equal(item[["entry_price_V", "entry_price_MA"]].to_numpy(dtype=float),
                                           block_prices.iloc[0].to_numpy())
            np.testing.assert_array_equal(item[["exit_price_V", "exit_price_MA"]].to_numpy(dtype=float),
                                           block_prices.iloc[-1].to_numpy())
            units = item[["shares_V", "shares_MA"]].to_numpy(dtype=float)
            path = (block_prices.to_numpy()-block_prices.iloc[0].to_numpy()) @ units
            np.testing.assert_allclose(path, dailies[scenario].loc[entry:exit_, "pnl_before_cost"].cumsum(),
                                       rtol=1e-11, atol=1e-13)
            np.testing.assert_allclose(path[-1], item["trade_pnl_before_cost"], rtol=1e-11, atol=1e-13)
            row[f"{scenario}_trade_return"] = float(item["trade_return"])
            row[f"{scenario}_entry_equity"] = float(item["entry_equity_before_cost"])
            row[f"{scenario}_pnl_before_cost"] = float(item["trade_pnl_before_cost"])
            row[f"{scenario}_pnl_after_cost"] = float(item["trade_pnl_after_cost"])
            row[f"{scenario}_total_cost"] = float(item["total_cost"])
            if scenario == "gross":
                excursion = path / item["entry_equity_before_cost"]
                row.update(gross_MFE=float(excursion.max()), gross_MAE=float(excursion.min()),
                           gross_MFE_pnl=float(path.max()), gross_MAE_pnl=float(path.min()),
                           MFE_date=block_prices.index[int(excursion.argmax())],
                           MAE_date=block_prices.index[int(excursion.argmin())])
                require(row["gross_MAE"] <= 0 <= row["gross_MFE"], "Entry baseline missing from excursion.")
                require(row["gross_MAE"]-1e-13 <= item["trade_return"] <= row["gross_MFE"]+1e-13,
                        "Realized gross return outside excursion range.")
        records.append(row)
    return pd.DataFrame(records)


def ratio(numerator, denominator):
    return float(numerator/denominator) if denominator != 0 else None


def asymmetry(frame, scenario):
    returns = frame[f"{scenario}_trade_return"]
    wins, losses = returns[returns.gt(0)], returns[returns.lt(0)]
    return {"winning_trades": len(wins), "losing_trades": len(losses), "zero_return_trades": int(returns.eq(0).sum()),
            "win_rate": float(returns.gt(0).mean()),
            "average_winner": float(wins.mean()) if len(wins) else None,
            "median_winner": float(wins.median()) if len(wins) else None,
            "average_loser": float(losses.mean()) if len(losses) else None,
            "median_loser": float(losses.median()) if len(losses) else None,
            "payoff_ratio": ratio(wins.mean(), abs(losses.mean())) if len(wins) and len(losses) else None,
            "largest_winner": float(wins.max()) if len(wins) else None,
            "largest_loser": float(losses.min()) if len(losses) else None}


def grouped(frame, column):
    rows = []
    for group, block in frame.groupby(column, sort=True):
        row = {column: group, "trade_count": len(block),
               "average_holding_observations": float(block["holding_observations"].mean()),
               "average_gross_MAE": float(block["gross_MAE"].mean()),
               "average_gross_MFE": float(block["gross_MFE"].mean())}
        losses = block.loc[block["gross_pnl_after_cost"].lt(0), "gross_pnl_after_cost"]
        total_losses = -frame.loc[frame["gross_pnl_after_cost"].lt(0), "gross_pnl_after_cost"].sum()
        row["gross_loss_magnitude"] = float(-losses.sum())
        row["share_of_total_gross_losses"] = ratio(-losses.sum(), total_losses)
        for scenario, _ in engine.SCENARIOS:
            returns = block[f"{scenario}_trade_return"]
            row.update({f"{scenario}_win_rate": float(returns.gt(0).mean()),
                        f"{scenario}_average_return": float(returns.mean()),
                        f"{scenario}_median_return": float(returns.median()),
                        f"{scenario}_pnl_contribution": float(block[f"{scenario}_pnl_after_cost"].sum())})
            np.testing.assert_allclose(block[f"{scenario}_pnl_after_cost"],
                block[f"{scenario}_trade_return"]*block[f"{scenario}_entry_equity"], rtol=1e-11, atol=1e-13)
        rows.append(row)
    for scenario, _ in engine.SCENARIOS:
        np.testing.assert_allclose(sum(row[f"{scenario}_pnl_contribution"] for row in rows),
            frame[f"{scenario}_pnl_after_cost"].sum(), rtol=1e-11, atol=1e-13)
    return rows


def concentration(frame):
    pnl = frame.set_index("trade_id")["gross_pnl_after_cost"]
    losses = pnl[pnl.lt(0)].sort_values()
    winners = pnl[pnl.gt(0)].sort_values(ascending=False)
    best = pnl.sort_values(ascending=False).head(5)
    worst = losses.head(5)
    loss_total = float(-losses.sum())
    required = int(np.searchsorted((-losses).cumsum(), 0.5*loss_total)+1) if len(losses) else 0
    return {"net_gross_pnl": float(pnl.sum()), "total_positive_gross_pnl": float(winners.sum()),
            "total_gross_loss_magnitude": loss_total,
            "best_up_to_5_trade_ids_by_pnl": [int(i) for i in best.index],
            "best_up_to_5_pnl": float(best.sum()),
            "best_up_to_5_share_of_signed_total_gross_pnl": ratio(best.sum(), pnl.sum()),
            "best_up_to_5_winners_share_of_positive_gross_pnl": ratio(winners.head(5).sum(), winners.sum()),
            "worst_up_to_5_losing_trade_ids_by_pnl": [int(i) for i in worst.index],
            "worst_up_to_5_gross_loss_magnitude": float(-worst.sum()),
            "worst_up_to_5_share_of_total_gross_loss": ratio(-worst.sum(), loss_total),
            "trades_to_account_for_50pct_gross_losses": required,
            "trade_ids_to_account_for_50pct_gross_losses": [int(i) for i in losses.index[:required]],
            "completed_trade_return_std_ddof1": {
                scenario: float(frame[f"{scenario}_trade_return"].std(ddof=1)) if len(frame)>1 else None
                for scenario, _ in engine.SCENARIOS}}


def cost_attribution(frame):
    gross_pnl = float(frame["gross_pnl_after_cost"].sum())
    summary = {"gross_cumulative_completed_trade_pnl": gross_pnl}
    for scenario in ("net_5bps", "net_10bps"):
        actual_cost = float(frame[f"{scenario}_total_cost"].sum())
        net_pnl = float(frame[f"{scenario}_pnl_after_cost"].sum())
        scenario_before_cost = float(frame[f"{scenario}_pnl_before_cost"].sum())
        sizing_effect = gross_pnl-scenario_before_cost
        drag = gross_pnl-net_pnl
        np.testing.assert_allclose(drag, actual_cost+sizing_effect, rtol=1e-11, atol=1e-13)
        summary[scenario] = {"actual_transaction_costs": actual_cost,
            "net_cumulative_completed_trade_pnl": net_pnl,
            "cumulative_equity_drag_vs_gross": drag,
            "cost_dependent_sizing_pnl_difference": sizing_effect,
            "actual_costs_pct_of_abs_gross_result": 100*ratio(actual_cost, abs(gross_pnl)) if gross_pnl else None,
            "equity_drag_pct_of_abs_gross_result": 100*ratio(drag, abs(gross_pnl)) if gross_pnl else None}
    return summary


def make_figures(frames):
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    development = frames["development"]
    returns = development["gross_trade_return"].to_numpy()*100
    bins = np.histogram_bin_edges(returns, bins="sturges")
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5), sharex=True, sharey=True, layout="constrained")
    for axis, (scenario, _), label, color in zip(axes, engine.SCENARIOS,
            ("Gross", "Net 5 bps", "Net 10 bps"), ("#2878b5", "#d28a22", "#b84444")):
        # Common descriptive bins span all scenarios, including cost-shifted tails.
        all_returns = np.concatenate([development[f"{s}_trade_return"].to_numpy()*100
                                      for s, _ in engine.SCENARIOS])
        edges = np.linspace(all_returns.min(), all_returns.max(), len(bins))
        axis.hist(development[f"{scenario}_trade_return"]*100, bins=edges, color=color, edgecolor="white")
        axis.axvline(0, color="black", linewidth=0.8)
        axis.set(title=label, xlabel="Completed-trade return (%)")
        axis.grid(axis="y", alpha=0.2)
    axes[0].set_ylabel("Trade count")
    fig.suptitle("V/MA development | 52 frozen fixed-unit trades | Descriptive only")
    fig.savefig(RESULTS / OUTPUTS[3], dpi=160)
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(11, 4.8), layout="constrained")
    sequence = development["gross_pnl_after_cost"].cumsum()
    axis.plot(np.arange(len(sequence)+1), np.r_[0, sequence], color="#2878b5", linewidth=1.8)
    axis.scatter(np.arange(1, len(sequence)+1), sequence,
                 c=np.where(development["gross_pnl_after_cost"].ge(0), "#2878b5", "#b84444"), s=18)
    axis.axhline(0, color="black", linewidth=0.8)
    axis.set(title="V/MA development | Cumulative gross completed-trade P&L",
             xlabel="Completed trade number, original chronological order",
             ylabel="Cumulative P&L (initial equity = 1)")
    axis.grid(alpha=0.2)
    fig.savefig(RESULTS / OUTPUTS[4], dpi=160)
    plt.close(fig)

    oos = frames["oos_2026"]
    fig, axis = plt.subplots(figsize=(11, 5.3), layout="constrained")
    x = np.arange(len(oos))
    for i, ((scenario, _), label, color) in enumerate(zip(engine.SCENARIOS,
            ("Gross", "Net 5 bps", "Net 10 bps"), ("#2878b5", "#d28a22", "#b84444"))):
        bars = axis.bar(x+(i-1)*0.25, oos[f"{scenario}_trade_return"]*100,
                        width=0.24, label=label, color=color)
        axis.bar_label(bars, fmt="%.3f", fontsize=9, padding=3)
    labels = [f"Trade {int(row.trade_id)}\n{row.entry_execution_date:%m-%d} to {row.exit_execution_date:%m-%d}\n"
              + ("Long V / short MA" if row.direction == engine.LONG_V else "Short V / long MA")
              for row in oos.itertuples()]
    axis.set_xticks(x, labels)
    axis.set(title="V/MA 2026 OOS | All four completed trades | Insufficient for reliable inference",
             ylabel="Completed-trade return (%)")
    axis.axhline(0, color="black", linewidth=0.8)
    axis.legend(loc="lower left", ncol=3)
    axis.margins(y=0.2)
    axis.grid(axis="y", alpha=0.2)
    fig.savefig(RESULTS / OUTPUTS[5], dpi=160)
    plt.close(fig)


def interpretation(name, summary):
    a = summary["winner_loser"]["gross"]
    tails, costs = summary["tail_concentration"], summary["transaction_cost_attribution"]
    exits = {row["exit_reason"]: row for row in summary["exit_reason"]}
    directions = {row["direction"]: row for row in summary["direction"]}
    mr, mh = exits["MEAN_REVERSION"], exits["MAX_HOLDING"]
    lv, sv = directions[engine.LONG_V], directions[engine.SHORT_V]
    return [
        f"[{name}: descriptive answers]",
        f"1. Win/loss asymmetry: {a['winning_trades']} winners versus {a['losing_trades']} losers; "
        f"average winner {a['average_winner']!r}, average loser {a['average_loser']!r}, payoff ratio {a['payoff_ratio']!r}. "
        f"Positive gross dollar P&L totals {tails['total_positive_gross_pnl']!r}, below gross loss magnitude "
        f"{tails['total_gross_loss_magnitude']!r}. Higher win frequency is offset by loss size. "
        "Trade returns use each trade's entry equity; dollar contributions, not an unweighted return sum, reconcile portfolio P&L.",
        f"2. Exit reasons: maximum-holding exits contribute {mh['gross_pnl_contribution']!r} net gross P&L and "
        f"{mh['share_of_total_gross_losses']!r} of all gross loss magnitude. Mean-reversion exits contribute "
        f"{mr['gross_pnl_contribution']!r} and {mr['share_of_total_gross_losses']!r} of gross losses. "
        "This is grouping by realized outcomes, not a causal effect of the 20-observation rule or a rule-change recommendation.",
        f"3. Direction: LONG_V_SHORT_MA contributes {lv['gross_pnl_contribution']!r} with "
        f"{lv['share_of_total_gross_losses']!r} of gross losses; SHORT_V_LONG_MA contributes "
        f"{sv['gross_pnl_contribution']!r} with {sv['share_of_total_gross_losses']!r} of gross losses. "
        "Unequal counts and market periods limit comparison; neither direction is selected or removed.",
        f"4. Loss concentration: the worst up-to-five losing trades account for "
        f"{tails['worst_up_to_5_share_of_total_gross_loss']!r} of gross loss magnitude; "
        f"{tails['trades_to_account_for_50pct_gross_losses']} trades reach 50%. "
        "These are retrospective concentration diagnostics, not a fitted tail model or a counterfactual with losses removed.",
        f"5. Transaction costs: actual charges are {costs['net_5bps']['actual_transaction_costs']!r} / "
        f"{costs['net_10bps']['actual_transaction_costs']!r}; gross-to-net cumulative equity drag is "
        f"{costs['net_5bps']['cumulative_equity_drag_vs_gross']!r} / "
        f"{costs['net_10bps']['cumulative_equity_drag_vs_gross']!r} at 5/10 bps. "
        "Costs worsen already negative gross P&L. Ratios to its absolute magnitude are not a fraction of profits consumed.",
        "6. OOS reliability: only four completed OOS trades exist, including one loser. "
        "No reliable out-of-sample profitability, tail-distribution or subgroup inference is available. "
        "Development observations must not be pooled with them to increase apparent evidence.",
        f"Classification: {summary['classification']}", "",
    ]


def make_report(summaries, frames, protected, captured):
    lines = [
        "Project Signal - Frozen V/MA Failure-Mode Diagnostics",
        "DESCRIPTIVE POST-EVALUATION ANALYSIS; DEVELOPMENT AND OOS ARE SEPARATE.",
        "No new data, simulation, signal calculation, parameter search, alternative strategy, sizing rule or pair.",
        "The authoritative saved fixed-unit ledgers and daily accounting are the sole performance sources.", "",
        "Definitions and denominators:",
        "- Dates refer separately to signal closes and next-close executions. Z-scores are read on signal dates, not regenerated.",
        "- Gross path at adjusted close s: [q_V*(V_s-V_entry)+q_MA*(MA_s-MA_entry)] / pre-entry-cost equity.",
        "- The path includes the entry close (zero) through the exit execution close immediately before liquidation, inclusive.",
        "- MFE is the maximum of that path (>=0); MAE is the signed minimum (<=0). First extrema dates break ties.",
        "- MFE/MAE are GROSS fixed-unit adjusted-close excursions, not intraday extremes. No unobserved prices are invented.",
        "- Returns, MFE/MAE and shares are decimal fractions unless explicitly named pct. Return dispersion uses ddof=1.",
        "- P&L and actual costs are normalized initial-capital units. Contribution sums original scenario dollar P&L, retaining each scenario's equity sizing.",
        "- Win/loss groups use strictly positive/negative completed-trade returns; exact zero returns are reported separately.",
        "  Membership can change with costs, so conditional average winners/losers and payoff ratios need not change monotonically across costs.",
        "- Exit/direction tables show gross and both net win rates, averages, medians and additive P&L contributions; excursions remain gross.",
        "- Best/worst concentration ranks actual GROSS DOLLAR contributions, not percentage returns; no trading selection follows this ranking.",
        "- Requested best-five share = sum of largest min(5,N) gross P&Ls / SIGNED net sum of all gross P&Ls.",
        "  A negative/near-zero denominator makes this share economically misleading. OOS has four trades, so its literal share is mechanically 1.",
        "  A separate top-five-winners / total-positive-gross-P&L share is supplied; these denominators must not be conflated.",
        "- Worst-five loss share divides absolute losses of up to five losing trades by absolute losses of all losing trades.",
        "- Trades to 50% losses uses ascending gross dollar P&L among losers; no trades are deleted or resimulated.",
        "- Actual costs are cash charges at entries/exits. Gross-to-net equity drag also includes changed later equity sizing.",
        "  Equity drag = actual costs + (gross-scenario before-cost P&L - cost-scenario before-cost P&L).",
        "- Both costs / abs(gross total P&L) and equity drag / abs(gross total P&L) are disclosed as percentages.",
        "  These are unstable when gross P&L is near zero and do not represent consumption of positive profits when gross P&L is negative.", "",
        "- Diagnostic totals sum saved ledger P&L. Differences from saved final-equity subtraction at roughly 1e-15 are floating-point summation, not revised performance.", "",
    ]
    for name, summary in summaries.items():
        lines.extend(interpretation(name, summary))
    lines.extend(["Full numerical diagnostics (separate sample objects; no pooled estimate):",
                  "BEGIN_DIAGNOSTIC_SUMMARY_JSON", json.dumps(summaries, indent=2, allow_nan=False),
                  "END_DIAGNOSTIC_SUMMARY_JSON", "", "All four OOS trades (returns/excursions in decimals):"])
    cols = ["trade_id", "entry_signal_date", "entry_execution_date", "exit_signal_date", "exit_execution_date",
            "direction", "exit_reason", "holding_observations", "entry_zscore", "exit_zscore",
            "gross_trade_return", "net_5bps_trade_return", "net_10bps_trade_return", "gross_MAE", "gross_MFE"]
    lines.extend([frames["oos_2026"][cols].to_csv(index=False, date_format="%Y-%m-%d"),
        "Validation:",
        "PASS: ordered/unique/aligned dates, finite positive prices, completed ledger schema, trade identities and saved signal dates.",
        "PASS: unchanged authoritative engine.verify_scenario validated saved daily accounting for both samples and all three costs; simulate was never called.",
        "PASS: fixed units, next-close fills, holding periods, actual-only costs, cash/equity, and original cumulative performance reconcile.",
        "PASS: every excursion path reconciles to authoritative daily P&L cumsum and its ledger endpoint.",
        "PASS: exit/direction contributions add back to original P&L; cost impact reconciles including cost-dependent sizing.",
        "PASS: 52 development and four OOS completed trades matched across costs. Neither saved sample has a terminal open trade.",
        "PASS: CSV round trips preserve exact stored trade returns/diagnostic values; all protected files retained their hashes.", "",
        "Methodological caveats:",
        "- These groups, excursions and rankings are descriptive after observing outcomes; no causal explanation or future predictive significance is established.",
        "- Four OOS trades cannot support reliable subgroup comparisons or generalization. One loss supplies all observed OOS losses by construction.",
        "- A high win rate alone ignores payoff asymmetry, trade sizing, compounding and costs. Completed-trade P&L sequence excludes within-trade drawdowns.",
        "- Mean reversion of a rolling log-price residual is not identical to profit on equal-dollar fixed units; beta and spread definitions differ from executable sizing.",
        "- Adjusted-close excursions miss intraday extrema; synthetic fractional units, short availability and next-close fills remain assumptions.",
        "- Borrow fees, financing, taxes, market impact and margin/auction feasibility remain unmodeled; no new fee model was added.",
        "- Prior pair selection, adjusted multiplicity non-significance and beta instability remain relevant; historical adjustments lack verified point-in-time vintages.",
        "- Development classification C describes loss in the observed implementation/sample, not proof of negative expected future returns.",
        "- OOS classification D does not hide its negative gross/net outcome. No robust profitable implementation is established.", "",
        "Reproducibility:", f"Python: {platform.python_version()}",
        "Packages: " + ", ".join(f"{name}=={version(name)}" for name in ("numpy", "pandas", "matplotlib")),
        *(f"Input SHA-256 {path.relative_to(ROOT).as_posix()}: {digest}" for path, digest in protected.items()), "",
        "Warnings/errors:", *([f"{item.category.__name__}: {item.message}" for item in captured] if captured else ["None during diagnostic validation, computation, CSV reconciliation or plotting."]), "",
        "Created files:", "- analyze_v_ma_failure_modes.py", *("- results/" + name for name in OUTPUTS), "",
        "Next approved research step: Review the diagnostic evidence and decide whether to close the V/MA study as a negative-result research case, continue collecting future OOS observations, or begin a separately pre-specified next research extension.",
        "None of those choices was implemented. The frozen strategy and all previous evaluation artifacts are unchanged.",
    ])
    return "\n".join(lines) + "\n"


def main():
    frames, summaries = {}, {}
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        protected = protected_files()
        verify_recorded_hashes()
        for name in SAMPLES:
            prices, signals, dailies, ledgers = load_sample(name)
            frame = trade_diagnostics(name, prices, signals, dailies, ledgers)
            frames[name] = frame
            costs = cost_attribution(frame)
            require(costs["gross_cumulative_completed_trade_pnl"] < 0 and
                    all(costs[key]["net_cumulative_completed_trade_pnl"] < 0 for key in ("net_5bps", "net_10bps")),
                    "Historical performance changed; review data instead of changing the diagnostic interpretation.")
            summaries[name] = {
                "sample_start": SAMPLES[name]["start"], "sample_end": SAMPLES[name]["end"],
                "observations": len(prices), "completed_trades": len(frame), "terminal_open_trades": 0,
                "winner_loser": {scenario: asymmetry(frame, scenario) for scenario, _ in engine.SCENARIOS},
                "exit_reason": grouped(frame, "exit_reason"), "direction": grouped(frame, "direction"),
                "tail_concentration": concentration(frame), "transaction_cost_attribution": costs,
                "classification": "C. evidence of unprofitable implementation (observed development sample only)"
                    if name == "development" else "D. insufficient evidence (four completed OOS trades)",
            }
        RESULTS.mkdir(exist_ok=True)
        for name, output in zip(SAMPLES, OUTPUTS[1:3]):
            frame = frames[name]
            frame.to_csv(RESULTS / output, index=False, date_format="%Y-%m-%d")
            restored = pd.read_csv(RESULTS / output, float_precision="round_trip")
            for column in [*DATES, "MFE_date", "MAE_date"]:
                restored[column] = pd.to_datetime(restored[column], format="%Y-%m-%d", errors="raise")
            pd.testing.assert_frame_equal(frame, restored, check_exact=True)
        make_figures(frames)
        require(all(sha256(path) == digest for path, digest in protected.items()), "An existing artifact changed.")
    report = make_report(summaries, frames, protected, captured)
    (RESULTS / OUTPUTS[0]).write_text(report, encoding="utf-8")
    for name, summary in summaries.items():
        print("\n".join(interpretation(name, summary)))
    print("PASS: all six requested outputs created; saved CSVs round-trip exactly; protected artifacts unchanged.")
    print(f"Runtime warnings: {len(captured)}")
    print(f"Full report: results/{OUTPUTS[0]}")


if __name__ == "__main__":
    main()
