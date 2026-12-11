# V/MA — Frozen Exploratory Signal Specification v1

Frozen on 2026-09-05, before generating development signals and before
downloading, loading, or inspecting any 2026 market observations in this task.
All model parameters below are fixed using only the 2015-01-02 through
2025-12-31 development sample and the user's pre-specified choices. They must
not be changed after viewing 2026 out-of-sample data without declaring a new
research specification and a new validation design.

## Research status

V/MA is retained by explicit user decision as the **primary exploratory trading
candidate**. This is not a claim of confirmed or stable cointegration:

- Nominal full-sample Engle-Granger p-value: `0.012626135739634736`.
- Four-pair Bonferroni, Holm, and BH adjusted p-values:
  `0.05050454295853894`; none rejects at 5%.
- Rolling diagnostics reject nominally in 66/72 windows, with interruptions.
- Rolling beta changes materially; a single full-sample coefficient is not the
  signal model. The user pre-specifies daily rolling estimation instead.

The prior negative/mixed evidence, including KO/PEP as a failed candidate,
remains in PROJECT_STATE.md. This specification establishes no profitability.

## Frozen parameters

This JSON block is the configuration consumed by `build_v_ma_signals.py`.

```json
{
  "spec_version": "VMA_SIGNAL_V1",
  "assets": ["V", "MA"],
  "development_start": "2015-01-02",
  "development_end": "2025-12-31",
  "ols_window": 252,
  "spread_window": 60,
  "std_ddof": 1,
  "entry_abs_z": 2.0,
  "exit_abs_z": 0.5,
  "max_holding_observations": 20,
  "entry_long_notional": 1.0,
  "entry_short_notional": -1.0,
  "execution_lag_observations": 1
}
```

There is one model and one parameter set. No window/threshold optimization,
stop-loss, pair switching, or alternative sizing comparison is performed.

## Data and rolling OLS

- Use only the existing aligned Tiingo daily `adjClose` snapshot in
  `data/v_ma_prices.csv`, dated 2015-01-02 through 2025-12-31.
- Source SHA-256:
  `fad8435aa808cb11d76b131c341aacfede0d3168a4034b2fafcdbbb44b173670`.
- Reject malformed/unordered/duplicate dates, missing/non-finite values, or
  non-positive prices. Verify source provenance. Do not fill missing prices,
  fetch new data, or access credentials.
- Apply natural logarithms to both prices.
- For chronological observation index `i`, estimate the intercept and slope
  using exactly rows `[i-252, i)`: the prior 252 observations, ending at `t-1`.
- The first 252 observations have no alpha, beta, or spread. Do not backfill.
- A rank-deficient or non-finite regression is an error, not a signal.

For the signal at date `t`, the coefficients minimize OLS residuals using only
the prior 252 observations:

`log(V_s) = alpha_t + beta_t * log(MA_s) + residual_s`, for `s = t-252,...,t-1`.

Today's prices **must not enter today's coefficient estimation**.

## Spread and Z-score

At the close of date `t`:

`predicted_log_V_t = alpha_t + beta_t * log(MA_t)`

`spread_t = log(V_t) - predicted_log_V_t`

Standardize using the **60 most recent causal spread observations, including
today's spread**: `spread[t-59],...,spread[t]`. Each historical spread retains
the coefficients originally available for its own date; do not recompute those
historical spreads with today's beta.

`spread_mean_60_t = mean(spread[t-59:t])`

`spread_std_60_t = sample_std(spread[t-59:t], ddof=1)`

`z_t = (spread_t - spread_mean_60_t) / spread_std_60_t`

Require all 60 spread observations. Thus the earliest possible valid Z-score
is observation index `252 + 60 - 1 = 311` (zero-based). Use no centered window,
future observations, backfill, or full-sample normalization. If the sample
standard deviation is zero/non-finite, Z-score is unavailable and no new entry
is allowed; the maximum-holding exit remains active for an existing position.

## Frozen state machine

`position_state` is the target state **after processing the close-of-date-t
signal**, not a claim that a fill occurred at that same close. Allowed states:
`FLAT`, `LONG_V_SHORT_MA`, `SHORT_V_LONG_MA`.

Initialize `FLAT`. Permit only one pair position, with no pyramiding.

If FLAT and Z-score is valid:

- `z_t >= +2.0`: enter `SHORT_V_LONG_MA` (V relatively rich, MA the long leg).
- `z_t <= -2.0`: enter `LONG_V_SHORT_MA` (V relatively cheap, MA the short leg).
- Otherwise stay FLAT. Equality is included; a threshold crossing from the
  previous day is not required.

If a position is open:

1. Exit to FLAT when Z-score is valid and `abs(z_t) <= 0.5`.
2. Otherwise exit to FLAT when `i - entry_signal_index >= 20` observations.
3. Otherwise retain the existing state, including when Z-score is unavailable.

Mean-reversion exit has priority when both exit conditions hold on the same
date, so every exit is counted once. Holding age is zero on the entry-signal
date; a maximum-holding exit occurs on the twentieth subsequent observation.
An exit row records that age even though its resulting state is FLAT.

Do not reverse directly or re-enter on an exit date. A later date can enter
again if its Z-score meets the entry rule. Do not force an end-of-sample exit:
an unmatched entry remains an open diagnostic state, not a completed trade.

`entry_flag` and `exit_flag` refer to state-machine events; a "completed trade"
in this task means an entry followed by an exit decision, not executed fills
or a profitable transaction.

## Signal availability and later execution

These signals use the current adjusted close and become available only after
that close. Freeze a one-observation lag for the later daily-close research
backtest: a decision at close `t` is scheduled for execution at the next
trading observation's close `t+1`. No same-close fills are permitted.

The identical lag applies to entries and exits, so a decision-state age of
20 corresponds to 20 close-to-close holding intervals under that later fill
convention. No execution prices, fills, P&L, returns, costs, Sharpe ratios, or
drawdowns are computed in this task.

## Position sizing

At entry allocate **+$1 notional to the long leg and -$1 to the short leg**:

| State | V entry notional | MA entry notional |
| --- | --- | --- |
| LONG_V_SHORT_MA | +1 | -1 |
| SHORT_V_LONG_MA | -1 | +1 |

This is dollar-neutral **at entry**, with $2 gross exposure. It is a research
simplification, not a beta-neutral replication of the fitted spread. Do not
interpret log-log beta as a share ratio. In a later implementation, units are
set from entry notionals and entry fills and held until exit; no automatic
daily notional rebalancing is implied by the state labels.

Later robustness work may compare beta-adjusted/hedge-ratio-based sizing, but
no alternative sizing is tested now or substituted into this frozen baseline.

## Development boundary and future out-of-sample boundary

The current script must reject any input containing dates outside the fixed
development interval; it has no download path. No 2026 market data is accessed.
Retain full 2015-2025 feature history for warming up future 2026 rolling
features; do not erase or refit historical causal spreads with future beta.

For the future 2026 out-of-sample portfolio, initialize the decision state FLAT
and reset holding age/trade IDs at the development boundary. Do not import an
unfilled 2025 order or a 2025 position. The first possible out-of-sample
decision uses the first 2026 close and executes, under the frozen convention,
at the following trading observation's close. This rule is fixed now; it is
not chosen after inspecting 2026 data.

The next research step is to acquire previously unseen 2026 V/MA data and
conduct an out-of-sample backtest without changing this frozen specification.
That step is not executed in this task. The causality checks apply to the
supplied adjusted-price snapshot; they do not establish point-in-time vendor
data vintages, eliminate selection bias, or guarantee future profitability.

## Required verification and outputs

- Audit OLS start/end dates and verify coefficients independently from prior
  data; end date must be strictly earlier than the signal date.
- Verify historical-prefix invariance of features and state-machine outputs.
- Independently verify the 60-spread mean/sample standard deviation and Z-score.
- Check inclusive thresholds, entry directions, exit priority, no same-date
  re-entry/reversal, and exactly 20 subsequent observations for time exits.
- Verify no 2026 prices and no parameter search/optimization.
- Save `data/v_ma_signals_development.csv`, the development Z-score plot, and
  a signal-generation report containing counts, hashes, and integrity checks.


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
