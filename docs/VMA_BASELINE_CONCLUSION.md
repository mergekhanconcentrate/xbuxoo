# V/MA Frozen Baseline — Negative-Result Research Case

Closed on 2026-09-06. This summary reads the saved authoritative evidence;
it introduces no new statistical test, backtest, market data or strategy variant.
Displayed percentages and ratios are rounded; linked reports retain full precision.

## Research Question

Can an economically justified V/MA pair with evidence of cointegration be
converted into a simple, implementable mean-reversion pairs-trading strategy?

Here, “implementable” means explicitly specified execution and accounting under
the research assumptions below; live trading feasibility has not been established.

## Pair Selection

KO/PEP was initially explored, but its formal Engle-Granger test failed to reject
no cointegration at 5% (`p = 0.8337447283705479`). It remains a failed candidate.
Four additional pairs were pre-specified on economic grounds: V/MA (payment
networks), XOM/CVX (integrated oil majors), HD/LOW (home-improvement retailers)
and UPS/FDX (parcel delivery/logistics).

Only V/MA rejected the no-cointegration null at nominal 5%
(`p = 0.012626135739634736`). Its Bonferroni, Holm and Benjamini-Hochberg adjusted
p-values were all `0.05050454295853894`; none rejected at family alpha 0.05.
Exploratory rolling diagnostics rejected nominally in 66 of 72 overlapping
windows, with interruptions and changing beta. This was substantial but imperfect,
time-varying evidence, not proven stable cointegration or independent confirmation.

Sources: [KO/PEP formal test](../results/ko_pep_cointegration_results.txt),
[candidate screening](../results/candidate_pair_cointegration_summary.csv),
[multiple-testing review](../results/multiple_testing_adjustment.csv),
[rolling stability](../results/v_ma_rolling_stability_report.txt).

## Frozen Strategy

The [VMA_SIGNAL_V1 specification](../STRATEGY_SPEC_VMA.md) was frozen before the
first 2026 data exposure. The authoritative implementation uses:

- Natural-log V-on-MA OLS with an intercept, fitted to **252 prior observations**,
  excluding the current signal date.
- A **60-observation Z-score**, using causal spreads through the current close
  and sample standard deviation (`ddof=1`).
- Entry at `abs(z) >= 2`; mean-reversion exit at `abs(z) <= 0.5`; otherwise exit
  after **20 subsequent observations**. One position at a time; no direct reversal.
- Signal at close t, execution at the **next available close t+1**. Entry begins
  earning price-change P&L over t+1 to t+2; exit earns through its execution close.
- Equal-dollar initial sizing: long notional `+0.5 × pre-entry-cost equity` and
  short notional `−0.5 × pre-entry-cost equity`. **Units remain fixed until exit.**
- Independent Gross, **5 bps** and **10 bps per dollar actually traded** scenarios.
  Costs occur when units change, with no daily rebalancing or forced terminal exit.

The original daily-weight approximation remains an audit trail. The corrected
next-close/fixed-unit implementation is authoritative because it matches the
frozen convention, regardless of its less favorable results.

## Development Results

The 2015-01-02–2025-12-31 sample contains 2,766 observations and **52 completed
trades**, with no terminal open trade. This is development-sample evidence only.

| Metric | Gross | Net 5 bps | Net 10 bps |
|---|---:|---:|---:|
| Cumulative return | −3.148408% | −8.105145% | −12.812840% |
| Annualised Sharpe, rf=0 | −0.062725 | −0.195416 | −0.327606 |
| Maximum drawdown | −9.397021% | −12.198063% | −14.915220% |

Gross win rate was **59.615385%**. Sharpe uses all observed daily intervals,
including FLAT periods, with 252-observation annualisation. Final classification:
**C — evidence of unprofitable implementation in the observed development sample**.

Source: [authoritative fixed-unit development report](../results/v_ma_development_fixed_units_report.txt).

## Failure-Mode Diagnostics

There were **31 gross winners and 21 losers**. Average winner was **+0.841233%**;
average loser was **−1.373670%**; the payoff ratio was **0.612398**.
**High win frequency was offset by larger losing trades.**

| Development exit group | Trades | Gross win rate | Average gross return | Gross P&L contribution* |
|---|---:|---:|---:|---:|
| MEAN_REVERSION | 26 | 88.461538% | +0.737796% | +0.184037960 |
| MAX_HOLDING | 26 | 30.769231% | −0.844290% | −0.215522041 |

*Additive dollar P&L in initial-equity units, retaining the original scenario
sizing; these contributions are not sums of trade percentage returns.

MAX_HOLDING exits accounted for **92.674568%** of gross loss magnitude.
The five worst losing trades contributed **42.708012%** of gross losses;
seven trades were needed to reach 50%. These are **ex-post descriptive groupings**,
not evidence that the maximum-holding rule caused losses. No time-exit trade or
trading direction was removed.

Actual 5/10-bps charges totaled **0.049641633 / 0.096767320** in initial-capital
units. Gross-to-Net equity drag was **0.049567372 / 0.096644315**; it also reflects
cost-dependent sizing of later trades. Costs worsened an already negative gross
result. Ratios to the absolute gross loss are not fractions of positive profits
consumed and should not displace these absolute amounts.

Source: [failure-mode diagnostics](../results/v_ma_failure_mode_diagnostics.txt), including
adjusted-close MFE/MAE, direction analysis and full-precision attribution.

## 2026 Sequential OOS

The separately evaluated OOS snapshot covers **2026-01-02–2026-09-04**:
**170 observations, four completed trades, three winners and one loser**,
with no terminal open trade. The portfolio started independently FLAT at equity 1;
pre-2026 prices supplied causal warm-up only. Parameters remained frozen.

| Observed OOS cumulative return | Gross | Net 5 bps | Net 10 bps |
|---|---:|---:|---:|
| 2026-01-02–2026-09-04 | −0.175591% | −0.571886% | −0.967001% |

The fourth trade, short V/long MA from execution on 2026-04-24 to 2026-05-22,
exited at maximum holding and returned **−3.812020% gross**. Its dollar loss
of **0.039561346** exceeded the other three trades' combined gain of
**0.037805439**, despite a 75% win rate.

Final OOS classification: **D — insufficient evidence because only four trades
are available**. The negative observation is retained, but reliable profitability
or subgroup inference is unavailable. Development and OOS are not pooled into a
single performance estimate, and the shorter sample does not establish improvement.

Source: [authoritative 2026 OOS report](../results/v_ma_oos_2026_backtest_report.txt) and
[four-trade diagnostic report](../results/v_ma_failure_mode_diagnostics.txt).

## Main Finding

The statistical relationship did not translate into robust implementable alpha
under the frozen baseline strategy. The development implementation was
unprofitable before transaction costs; the modeled costs worsened performance,
while further practical frictions remain unmodeled.

The 2026 OOS sample is too small for a reliable profitability conclusion and has
not provided positive performance evidence. These findings concern this frozen
V/MA baseline and its observed samples. They do not establish that pairs trading
in general cannot work or that future expected returns must be negative.

## Research Lessons

- Correlation is not cointegration; cointegration is not profitability.
- Nominal statistical significance can disappear after multiple-testing adjustment.
- High win rate does not imply positive expected return: payoff asymmetry matters.
- Execution timing and fixed-unit accounting materially affect a backtest.
- Transaction costs can worsen an economically weak strategy; gross performance
  must also stand on its own.
- Out-of-sample separation is essential, and a small OOS sample remains small.
- Negative results are valid research outcomes when assumptions, evidence and
  implementation history remain reproducible.

## Limitations

The study examined a small economically selected candidate family, with
selection/survivorship effects and a multiple-testing issue. Beta varied over
time; overlapping rolling diagnostics did not establish structural stability.
Equal-dollar units do not replicate the beta-weighted statistical spread.

Execution and excursions use adjusted daily closes, not intraday executable
prices. Fractional synthetic units and next-close fills are assumptions;
borrow availability and financing are not modeled, nor are market impact,
taxes or margin/auction feasibility. Point-in-time adjusted-price vintages and
cross-vintage corporate-action consistency are unverified. The four-trade 2026
OOS sample sharply limits inference, and retrospective loss groupings are not
causal tests or independent strategy-selection evidence.

## Baseline Status

**V/MA baseline study CLOSED.**

No parameter change is justified from the retrospective diagnostics. Any future
modification must be treated as a **NEW, separately specified research extension**,
rather than a correction to this baseline.

The frozen specification, original approximation, authoritative code, saved
data/ledgers and negative results remain intact. Closure is a documentation
decision, not a new evaluation or a claim of live-trading validation. The
[research timeline](PROJECT_SIGNAL_RESEARCH_TIMELINE.md) explains how the evidence
led here. No future research option has been implemented.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
