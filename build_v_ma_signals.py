# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Frozen, causal V/MA development signals; no returns or performance."""

import hashlib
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

from test_candidate_pairs import read_pair_csv


PROJECT_ROOT = Path(__file__).resolve().parent
SPEC_PATH = PROJECT_ROOT / "STRATEGY_SPEC_VMA.md"
PRICE_PATH = PROJECT_ROOT / "data" / "v_ma_prices.csv"
METADATA_PATH = PROJECT_ROOT / "data" / "v_ma_prices.metadata.json"
OUTPUT_PATH = PROJECT_ROOT / "data" / "v_ma_signals_development.csv"
PLOT_PATH = PROJECT_ROOT / "results" / "v_ma_development_zscore.png"
REPORT_PATH = PROJECT_ROOT / "results" / "v_ma_signal_generation_report.txt"
DEVELOPMENT_PRICE_SHA256 = "fad8435aa808cb11d76b131c341aacfede0d3168a4034b2fafcdbbb44b173670"
FLAT = "FLAT"
LONG_V = "LONG_V_SHORT_MA"
SHORT_V = "SHORT_V_LONG_MA"


def load_inputs():
    spec_bytes = SPEC_PATH.read_bytes()
    blocks = re.findall(r"```json\s*(.*?)\s*```", spec_bytes.decode("utf-8"), re.DOTALL)
    if len(blocks) != 1:
        raise ValueError("The frozen specification must contain one JSON configuration block.")
    config = json.loads(blocks[0])
    required = {
        "spec_version": "VMA_SIGNAL_V1", "assets": ["V", "MA"],
        "development_start": "2015-01-02", "development_end": "2025-12-31",
        "ols_window": 252, "spread_window": 60, "std_ddof": 1,
        "entry_abs_z": 2.0, "exit_abs_z": 0.5,
        "max_holding_observations": 20, "entry_long_notional": 1.0,
        "entry_short_notional": -1.0, "execution_lag_observations": 1,
    }
    if config != required:
        raise ValueError("Configuration differs from the frozen VMA_SIGNAL_V1 specification.")

    # 固定 development snapshot：不下载数据、不加载 .env、不访问 token。
    source_bytes = PRICE_PATH.read_bytes()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    if source_hash != DEVELOPMENT_PRICE_SHA256:
        raise ValueError("Input is not the frozen 2015-2025 development snapshot; refusing to parse changed data.")
    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    if (metadata.get("sha256") != source_hash or metadata.get("source") != "Tiingo EOD"
            or metadata.get("price_field") != "adjClose" or metadata.get("assets") != ["V", "MA"]):
        raise ValueError("Development CSV provenance does not match metadata.")
    prices = read_pair_csv(source_bytes, ("V", "MA"))
    if (str(prices.index[0].date()) != config["development_start"]
            or str(prices.index[-1].date()) != config["development_end"]
            or (prices.index.year >= 2026).any()):
        raise ValueError("Only the fixed 2015-2025 development sample is allowed.")
    return prices, config, source_hash, hashlib.sha256(spec_bytes).hexdigest()


def build_features(prices, config):
    result = prices.copy()
    result["log_V"] = np.log(prices["V"])
    result["log_MA"] = np.log(prices["MA"])
    n = len(result)
    window = config["ols_window"]
    alpha = np.full(n, np.nan)
    beta = np.full(n, np.nan)
    window_starts = [pd.NaT] * n
    window_ends = [pd.NaT] * n
    y = result["log_V"].to_numpy()
    x = result["log_MA"].to_numpy()
    for i in range(window, n):
        # Python slice [i-window:i] 排除 i；coefficients 只使用 <= t-1 的 252 条数据。
        design = np.column_stack((np.ones(window), x[i-window:i]))
        coefficients, _, rank, _ = np.linalg.lstsq(design, y[i-window:i], rcond=None)
        if rank != 2 or not np.isfinite(coefficients).all():
            raise ValueError(f"Invalid prior-window OLS at {result.index[i].date()}.")
        alpha[i], beta[i] = coefficients
        window_starts[i] = result.index[i-window]
        window_ends[i] = result.index[i-1]
    result["alpha"] = alpha
    result["beta"] = beta
    result["spread"] = result["log_V"] - (result["alpha"] + result["beta"] * result["log_MA"])

    # 每个历史 spread 保留其当时可用的 coefficients；60 条包含当日，不含未来。
    standardization = result["spread"].rolling(
        config["spread_window"], min_periods=config["spread_window"], center=False
    )
    result["spread_mean_60"] = standardization.mean()
    result["spread_std_60"] = standardization.std(ddof=config["std_ddof"])
    valid_std = result["spread_std_60"].where(result["spread_std_60"] > 0)
    result["zscore"] = (result["spread"] - result["spread_mean_60"]) / valid_std
    result["zscore"] = result["zscore"].where(np.isfinite(result["zscore"]))
    result["ols_window_start"] = pd.to_datetime(window_starts)
    result["ols_window_end"] = pd.to_datetime(window_ends)
    return result


def apply_state_machine(zscores, config):
    state = FLAT
    entry_index = None
    next_trade_id = 0
    active_trade_id = 0
    records = []
    for i, zscore in enumerate(zscores):
        entry_flag = False
        exit_flag = False
        exit_reason = ""
        age = i - entry_index if entry_index is not None else 0
        row_trade_id = active_trade_id
        v_entry_notional = 0.0
        ma_entry_notional = 0.0
        z_valid = np.isfinite(zscore)
        if state != FLAT:
            # Exit 优先；该分支不会在同一天重新 entry 或直接 reverse。
            if z_valid and abs(zscore) <= config["exit_abs_z"]:
                exit_reason = "MEAN_REVERSION"
            elif age >= config["max_holding_observations"]:
                exit_reason = "MAX_HOLDING"
            if exit_reason:
                exit_flag = True
                state = FLAT
                entry_index = None
                active_trade_id = 0
        elif z_valid and abs(zscore) >= config["entry_abs_z"]:
            state = SHORT_V if zscore >= config["entry_abs_z"] else LONG_V
            entry_flag = True
            entry_index = i
            next_trade_id += 1
            active_trade_id = next_trade_id
            row_trade_id = active_trade_id
            age = 0
            v_entry_notional = config["entry_long_notional"] if state == LONG_V else config["entry_short_notional"]
            ma_entry_notional = config["entry_short_notional"] if state == LONG_V else config["entry_long_notional"]
        records.append({
            "position_state": state, "entry_flag": entry_flag, "exit_flag": exit_flag,
            "exit_reason": exit_reason, "holding_observations": age, "trade_id": row_trade_id,
            "V_entry_notional": v_entry_notional, "MA_entry_notional": ma_entry_notional,
        })
    return pd.DataFrame(records)


def generate_signals(prices, config):
    result = build_features(prices, config)
    states = apply_state_machine(result["zscore"].to_numpy(), config)
    states.index = result.index
    return pd.concat([result, states], axis=1)


def verify_integrity(prices, signals, config):
    n = len(signals)
    window = config["ols_window"]
    first_z_index = window + config["spread_window"] - 1
    assert signals["beta"].first_valid_index() == prices.index[window]
    assert signals["zscore"].first_valid_index() == prices.index[first_z_index]
    assert signals["beta"].iloc[:window].isna().all()
    assert signals["zscore"].iloc[:first_z_index].isna().all()
    assert (signals["ols_window_end"].iloc[window:].to_numpy() < signals.index[window:].to_numpy()).all()
    assert np.array_equal(signals["ols_window_end"].iloc[window:].to_numpy(), prices.index[window-1:-1].to_numpy())
    assert np.array_equal(signals["ols_window_start"].iloc[window:].to_numpy(), prices.index[:n-window].to_numpy())

    # 用独立 centered-covariance 公式核验 prior-only OLS；不读取 i 之后的数据。
    checkpoints = sorted({window, first_z_index, n // 2, n - 1})
    for i in checkpoints:
        past = np.log(prices.iloc[i-window:i])
        x = past["MA"].to_numpy()
        y = past["V"].to_numpy()
        centered_x = x - x.mean()
        independent_beta = np.dot(centered_x, y - y.mean()) / np.dot(centered_x, centered_x)
        independent_alpha = y.mean() - independent_beta * x.mean()
        np.testing.assert_allclose(
            signals.iloc[i][["alpha", "beta"]].to_numpy(dtype=float),
            [independent_alpha, independent_beta], rtol=1e-10, atol=1e-12,
        )
        if i >= first_z_index:
            past_spreads = signals["spread"].iloc[i-config["spread_window"]+1:i+1].to_numpy()
            mean, std = past_spreads.mean(), past_spreads.std(ddof=1)
            np.testing.assert_allclose(
                signals.iloc[i][["spread_mean_60", "spread_std_60", "zscore"]].to_numpy(dtype=float),
                [mean, std, (past_spreads[-1] - mean) / std], rtol=1e-10, atol=1e-12,
            )

    # 截去未来观察值后，整个 prefix 的 features 与 states 必须不变。
    for i in checkpoints[:-1]:
        prefix_signals = generate_signals(prices.iloc[:i+1], config)
        pd.testing.assert_frame_equal(signals.iloc[:i+1], prefix_signals, check_exact=True)

    # 合成 Z-score 仅为边界逻辑测试，不是 market data，不进入 development 输出。
    boundary = apply_state_machine([np.nan, 2.0, -2.0, 0.5, -2.0, 2.0, -0.5], config)
    assert boundary["position_state"].tolist() == [FLAT, SHORT_V, SHORT_V, FLAT, LONG_V, LONG_V, FLAT]
    assert boundary["entry_flag"].sum() == 2 and boundary["exit_flag"].sum() == 2
    timed = apply_state_machine([2.0] * 22, config)
    assert timed.loc[20, "exit_reason"] == "MAX_HOLDING" and timed.loc[20, "holding_observations"] == 20
    assert timed.loc[:19, "exit_flag"].sum() == 0
    assert not timed.loc[20, "entry_flag"] and timed.loc[21, "entry_flag"]
    simultaneous = apply_state_machine([2.0] * 20 + [0.5], config)
    assert simultaneous.loc[20, "exit_reason"] == "MEAN_REVERSION"
    missing_z = apply_state_machine([2.0] + [np.nan] * 20, config)
    assert missing_z.loc[20, "exit_reason"] == "MAX_HOLDING"
    assert not (signals["entry_flag"] & signals["exit_flag"]).any()
    assert signals["holding_observations"].max() <= config["max_holding_observations"]
    assert signals["entry_flag"].sum() - signals["exit_flag"].sum() == int(signals["position_state"].iloc[-1] != FLAT)
    entries = signals.loc[signals["entry_flag"]]
    assert (entries["V_entry_notional"] + entries["MA_entry_notional"]).eq(0).all()
    assert entries["V_entry_notional"].abs().eq(1).all()
    assert prices.index.min() == pd.Timestamp(config["development_start"])
    assert prices.index.max() == pd.Timestamp(config["development_end"])
    assert not (prices.index.year >= 2026).any()
    return [
        "PASS: all beta/alpha windows contain exactly 252 prior observations and end at t-1.",
        "PASS: independent centered-covariance OLS checks agree at four development checkpoints.",
        "PASS: 60-spread mean/std (ddof=1), including t, agree with independent calculations.",
        "PASS: exact historical-prefix invariance of features and position states at three cutoffs.",
        "PASS: inclusive entry/exit thresholds, both entry directions, no same-date reversal/re-entry, 20-observation timeout and exit priority.",
        "PASS: equal-dollar entry notionals, completed/open state accounting, and warm-up handling.",
        "PASS: no 2026 market observations loaded; only the frozen 2015-2025 CSV was parsed.",
        "PASS: one frozen specification was used; no parameter search, threshold optimization or profitability calculation.",
    ]


def plot_zscore(signals, config):
    figure, axis = plt.subplots(figsize=(12, 6), layout="constrained")
    axis.plot(signals.index, signals["zscore"], color="tab:blue", linewidth=1, label="Development Z-score")
    for sign in (1, -1):
        axis.axhline(sign * config["entry_abs_z"], color="tab:red", linestyle="--", linewidth=1,
                     label="Entry reference: +/-2.0" if sign == 1 else None)
        axis.axhline(sign * config["exit_abs_z"], color="tab:orange", linestyle=":", linewidth=1,
                     label="Exit reference: +/-0.5" if sign == 1 else None)
    axis.axhline(0, color="0.4", linewidth=0.8, label="Zero")
    axis.set(title="V/MA Development Z-score | Frozen Signal Specification",
             xlabel="Date (2015-2025 development sample)", ylabel="Z-score (60 observations, ddof=1)")
    axis.set_xlim(signals.index[0], signals.index[-1])
    axis.legend(loc="upper left", ncol=2, fontsize=9)
    axis.grid(True, alpha=0.2)
    figure.savefig(PLOT_PATH, dpi=150)
    plt.close(figure)


def main():
    prices, config, source_hash, spec_hash = load_inputs()
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        signals = generate_signals(prices, config)
        integrity = verify_integrity(prices, signals, config)
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        PLOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        signals.to_csv(OUTPUT_PATH, date_format="%Y-%m-%d", index_label="Date")
        plot_zscore(signals, config)

    entry_rows = signals.loc[signals["entry_flag"]]
    lines = [
        "Project Signal - Frozen V/MA Development Signal Generation",
        f"Specification: {config['spec_version']} (STRATEGY_SPEC_VMA.md)",
        f"Specification SHA-256: {spec_hash}",
        f"Source SHA-256: {source_hash}",
        f"Script SHA-256: {hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}",
        f"Python: {platform.python_version()}",
        "Packages: " + ", ".join(f"{name}=={version(name)}" for name in ("numpy", "pandas", "matplotlib")),
        f"Development sample: {prices.index[0].date()} through {prices.index[-1].date()}; observations={len(prices)}",
        "V/MA is the primary exploratory candidate, not a claim of confirmed/stable cointegration.",
        "Frozen parameters: prior 252 observations for OLS; 60 causal spreads including today; ddof=1.",
        "Entry |z| >= 2.0; exit |z| <= 0.5; maximum holding = 20 subsequent observations.",
        "Mean-reversion exit takes priority; no same-date re-entry, direct reversal, pyramiding or stop-loss.",
        "At entry: +$1 long notional and -$1 short notional; beta is not a share ratio.",
        "States are close-of-day decisions; later execution uses the next observation's close, not today's close.",
        "No fills, returns, P&L, Sharpe ratio, drawdown or transaction costs are calculated.",
        "",
        f"First valid rolling beta date: {signals['beta'].first_valid_index().date()}",
        f"First valid Z-score date: {signals['zscore'].first_valid_index().date()}",
        f"Valid rolling beta observations: {signals['beta'].notna().sum()}",
        f"Valid Z-score observations: {signals['zscore'].notna().sum()}",
        f"Total entry signals: {int(signals['entry_flag'].sum())}",
        f"Total completed trades implied by state machine: {int(signals['exit_flag'].sum())}",
        f"LONG_V_SHORT_MA entries: {int(entry_rows['position_state'].eq(LONG_V).sum())}",
        f"SHORT_V_LONG_MA entries: {int(entry_rows['position_state'].eq(SHORT_V).sum())}",
        f"Mean-reversion threshold exits: {int(signals['exit_reason'].eq('MEAN_REVERSION').sum())}",
        f"20-observation maximum-holding exits: {int(signals['exit_reason'].eq('MAX_HOLDING').sum())}",
        f"Unclosed development state-machine entries: {int(signals['entry_flag'].sum() - signals['exit_flag'].sum())}",
        f"Final development position state: {signals['position_state'].iloc[-1]}",
        "", "Research-integrity checks:", *integrity,
        "", "Limitations:",
        "- Counts describe signal-state events only; they are not performance evidence or executed trades.",
        "- Including today's spread in standardization requires after-close signal availability.",
        "- Rolling coefficients vary, so equal-dollar positions need not replicate the statistical spread.",
        "- Causality is relative to this adjusted-price snapshot; point-in-time vendor vintages and unbiased pair selection are not established.",
        "- Prior multiple-testing failures, overlapping-window dependence and beta instability remain in the research history.",
        "- Warm-up feature NaNs are intentional; unavailable Z-scores do not generate entries.",
        "- No forced end-of-sample exit; the future OOS decision state starts FLAT with development feature history retained.",
        "", "Warnings/errors:",
        *( [f"{item.category.__name__}: {item.message}" for item in captured] if captured else ["None during signal generation, verification or plotting."] ),
        "", "Files created:",
        "- STRATEGY_SPEC_VMA.md",
        "- build_v_ma_signals.py",
        "- data/v_ma_signals_development.csv",
        "- results/v_ma_development_zscore.png",
        "- results/v_ma_signal_generation_report.txt",
        "", "Next step (not performed): acquire previously unseen 2026 V/MA data and conduct an out-of-sample backtest without changing the frozen specification.",
    ]
    report = "\n".join(lines) + "\n"
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
