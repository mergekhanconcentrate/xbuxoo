# Project Signal — Full Research Report

Documentation prepared on 2026-09-07 from existing saved results. The frozen
V/MA baseline was closed on 2026-09-06. No statistical calculation, signal
generation, backtest or market-data download was performed to write this report.
Percentages in summary tables are rounded; linked outputs retain full precision.

## 1. Introduction

Project Signal is a research and learning project examining whether economic
similarity and a statistical relationship between two assets can support a
specified mean-reversion strategy. The project followed the full research loop:
economic rationale, data validation, statistical diagnostics, specification,
execution/accounting, costs, separate OOS evaluation and failure analysis.

The completed V/MA baseline is a negative-result case. Its development
implementation was unprofitable, and its 2026 OOS sample has too few trades for
reliable inference. Unsuccessful candidates and an initial implementation
approximation remain recorded rather than being discarded.

## 2. Research Question

Can an economically justified pair with evidence of a long-run statistical
relationship be converted into a robust implementable mean-reversion strategy?

There are three distinct questions: whether the businesses justify studying a
pair, whether prices show statistical evidence of cointegration, and whether
specified positions earn returns after execution and costs. A positive answer
to an earlier question does not settle the later questions. “Implementable”
here means explicit daily-close execution and accounting assumptions, not
demonstrated live-trading feasibility.

## 3. Data

The working source is **Tiingo EOD adjusted close (`adjClose`)**. Yahoo Finance
was tried earlier but encountered persistent rate limiting; its downloader is
retained as historical fallback code. No source substitution was made to force
the reported findings.

| Evaluation | Assets | Actual dates | Aligned observations |
|---|---|---|---:|
| Initial study | KO/PEP | 2015-01-02–2025-12-31 | 2,766 |
| Four-pair screening | V/MA, XOM/CVX, HD/LOW, UPS/FDX | 2015-01-02–2025-12-31, each pair | 2,766 per pair |
| Frozen V/MA development | V/MA | 2015-01-02–2025-12-31 | 2,766 |
| First V/MA sequential OOS | V/MA | 2026-01-02–2026-09-04 | 170 |

Prices were aligned on common dates and validated for ordered/unique dates,
missing or infinite values and strictly positive prices. Natural logarithms
were used for statistical modeling. No future dates were fabricated.

The OOS access record begins on **2026-09-06**, after the frozen strategy was
verified. Existing pre-2026 observations supplied causal warm-up. The recorded
project workflow shows the strategy was frozen before first 2026 data access.

Saved snapshots and checksums support provenance, but adjusted-price histories
are not verified point-in-time vintages. Later vendor downloads may differ.
The public-data and cache decisions are documented in the
[data and license policy](DATA_AND_LICENSE_POLICY.md).

Sources: [KO/PEP data/test record](../results/ko_pep_cointegration_results.txt),
[candidate summary](../results/candidate_pair_cointegration_summary.csv),
[OOS report](../results/v_ma_oos_2026_backtest_report.txt).

## 4. Statistical Methodology

OLS with an intercept fits the relationship
`log(asset_1_t) = alpha + beta * log(asset_2_t) + residual_t`.
The residual is the statistical spread. The log-log beta describes an
elasticity; it is not automatically a share hedge ratio.

ADF diagnostics used `adfuller(series, regression="c", autolag="AIC")` on
individual log-price levels and first differences. Their null is a unit root.
The observed level/difference patterns supported an I(1) working assumption,
without proving integration order. An ordinary ADF on an estimated residual
was treated as exploratory, not formal cointegration inference.

Formal Engle-Granger tests used
`coint(log_asset_1, log_asset_2, trend="c", autolag="aic")`.
The null is **no cointegration**. The test accounts for the estimated
first-stage relationship and reports MacKinnon p-values/critical values.
The nominal decision threshold was 5%; failure to reject does not prove
absence of cointegration.

The four screening p-values were subsequently adjusted using
`statsmodels.stats.multitest.multipletests`, with alpha 0.05 and Bonferroni,
Holm and Benjamini-Hochberg methods. The adjustment family is exactly those
four candidates. It does not encompass every earlier or later diagnostic;
standard BH assumptions about dependence are not established for this study.

Full-sample OLS and rolling cointegration diagnostics were exploratory. The
later trading specification used causal prior-window coefficients instead
of fitting historical decisions with future observations.

## 5. KO/PEP Initial Study

KO and PEP supplied an initial hypothesis based on related beverage businesses.
Price plots, correlation, log-price OLS and residual analysis motivated testing,
but economic similarity and co-movement did not establish stationarity.

The formal Engle-Granger statistic was **−1.286592825608307**, with MacKinnon
p-value **0.8337447283705479**. The no-cointegration null was not rejected at
5%. Individual-series ADF diagnostics were compatible with an I(1) working
assumption, but that did not rescue the pair-level result.

KO/PEP remains a failed candidate and did not proceed to strategy construction.
Its evidence was retained before the research moved to a new pre-specified
candidate family.

Source: [formal KO/PEP results](../results/ko_pep_cointegration_results.txt).

## 6. Candidate Pair Screening

The four additional pairs were specified for economic reasons before their
screening tests, not selected from a large search for favorable historical
p-values. The order below preserves the original candidate list.

| Pair | Economic rationale | Engle-Granger statistic | Raw p-value | Nominal 5% rejection? |
|---|---|---:|---:|---|
| V/MA | Global payment networks with similar business models | −3.823054805800019 | 0.012626135739634736 | Yes |
| XOM/CVX | Integrated oil majors exposed to commodity/macro drivers | −1.5090202195818534 | 0.7577169693609 | No |
| HD/LOW | Home-improvement retailers with related demand | −2.938346881767311 | 0.12559735688309787 | No |
| UPS/FDX | Parcel-delivery and logistics competitors | −1.2911966365904708 | 0.8323762944364801 | No |

Only V/MA rejected nominally. All four datasets and test results were retained;
there were no candidate data-access failures in the recorded screening run.
The result identified an exploratory candidate for review, not a confirmed
trading relationship.

Source: [screening summary](../results/candidate_pair_cointegration_summary.csv)
and [full diagnostics](../results/candidate_pair_cointegration_report.txt).

## 7. V/MA Robustness Analysis

For V/MA, Bonferroni, Holm and BH all produced adjusted p-value
**0.05050454295853894**. None rejected at 5%. The raw p-value must not be
substituted for an adjusted result, or the adjusted value rounded into rejection.

Direction sensitivity was broadly consistent only at the nominal level:

| Full-sample direction | Statistic | MacKinnon p-value |
|---|---:|---:|
| V on MA | −3.823054805800019 | 0.012626135739634736 |
| MA on V | −3.8224392133823186 | 0.012650206257432727 |

Engle-Granger is not perfectly symmetric in finite samples. Neither direction
was chosen simply for its smaller p-value.

A fixed chronological split produced uneven nominal evidence:

| Half | Dates | Observations | Statistic | p-value | Nominal 5% rejection? |
|---|---|---:|---:|---:|---|
| First | 2015-01-02–2020-06-30 | 1,383 | −3.0031483082475763 | 0.10945904165302711 | No |
| Second | 2020-07-01–2025-12-31 | 1,383 | −4.625061668174055 | 0.000757333779969127 | Yes |

Both halves had I(1)-compatible individual-series ADF patterns. Different
subperiod decisions do not by themselves prove a structural break; shorter
samples also change statistical power. Exploratory full-sample OLS had alpha
**0.47237456366812747** and beta **0.8375798645837697**; these were not used as
constant coefficients for historical trading decisions.

Rolling diagnostics used 72 complete **1,260-observation windows**, advanced by
**21 observations**. There were **66/72 nominal rejections**, with interruptions;
beta ranged from **0.778673328192077** to **0.9835797821004921**. Adjacent windows
overlapped by 98.333333%, so these were dependent diagnostics, not 66 independent
confirmations. The descriptive stability classification was intermittent/unstable
evidence, qualified by persistent nominal evidence within blocks.

The user retained V/MA as the primary exploratory trading candidate while
preserving the multiplicity and stability caveats.

Sources: [robustness report](../results/v_ma_robustness_report.txt),
[all adjusted results](../results/multiple_testing_adjustment.csv),
[rolling report](../results/v_ma_rolling_stability_report.txt).

## 8. Frozen Trading Specification

VMA_SIGNAL_V1 was frozen on 2026-09-05 before first 2026 data exposure. It uses
V-on-MA natural-log OLS over exactly **252 prior observations**, ending at t−1.
Today's spread retains today's causal coefficients; each historical spread
retains the coefficients originally available for its date.

The Z-score uses the most recent **60 causal spreads through t**, with `ddof=1`.
Entry occurs at `abs(z) >= 2`: positive z means short V/long MA, negative z means
long V/short MA. An open trade exits at `abs(z) <= 0.5`, or otherwise after
**20 subsequent observations**. Mean-reversion exit takes priority when both
conditions hold. There is one position at a time, no direct reversal, and no
same-date exit/re-entry.

Signals formed at close t execute at the next available close t+1. Initial
long/short notionals are +0.5/−0.5 of each scenario's own pre-entry-cost equity.
Units then remain fixed until the exit execution close. No terminal forced
liquidation or hypothetical future exit cost is introduced.

The first valid development beta was dated 2016-01-04 and first valid Z-score
2016-03-30. These warm-up requirements were not bypassed. All parameters, both
directions and MAX_HOLDING trades remain part of the closed baseline.

Sources: [frozen specification](../STRATEGY_SPEC_VMA.md),
[signal-generation record](../results/v_ma_signal_generation_report.txt).

## 9. Development Backtest

An initial daily-weight/one-row-attribution approximation differed from the
frozen next-close/fixed-unit convention. It was preserved as an audit trail,
then corrected before first OOS access. The corrected version is authoritative
because it implements the specification, not because it improves performance.

The engine maintains cash, equity and fixed units. At each close, existing
holdings first earn price-change P&L; only then is the previous close's decision
executed. New entry units earn their first interval from execution close t+1
to t+2. Exit holdings earn through the exit close before liquidation. Unit,
cash, cost, endpoint-price and trade/daily equity reconciliations passed in the
recorded evaluation.

| Development metric | Gross | 5 bps | 10 bps |
|---|---:|---:|---:|
| Cumulative return | −3.148408% | −8.105145% | −12.812840% |
| Annualised return | −0.291133% | −0.767396% | −1.241863% |
| Annualised volatility | 3.608698% | 3.608450% | 3.614657% |
| Annualised Sharpe, rf=0 | −0.062725 | −0.195416 | −0.327606 |
| Maximum drawdown | −9.397021% | −12.198063% | −14.915220% |

There were **52 completed trades**, no terminal open trade, 28 long-V/short-MA
entries and 24 short-V/long-MA entries. Mean holding was **13.923076923076923**
intervals, median **19**. Invested exposure was **724/2,766 observations**.
Gross win rate was **59.615385%**.

Annualisation uses 2,765 observed intervals, including warm-up/FLAT periods,
252 observations/year and rf=0. These are descriptive development results.
Final classification is **C: observed unprofitable implementation**.

Source: [authoritative development report](../results/v_ma_development_fixed_units_report.txt).

## 10. Transaction-Cost Analysis

The fixed scenarios charge **0, 5 or 10 bps per dollar actually traded**, only
when units change. There are no daily rebalancing fees. Each scenario sizes
later entries from its own equity, so aggregate units and dollar turnover can
differ even though the signal/execution sequence is identical.

| Development cost scenario | Actual cash charges | Gross-to-Net cumulative equity drag |
|---|---:|---:|
| 5 bps | 0.049641633 | 0.049567372 |
| 10 bps | 0.096767320 | 0.096644315 |

Amounts are initial-capital units. Equity drag includes both cash charges and
the difference in later before-cost P&L from cost-dependent sizing. It should
not be assumed to equal the sum of fees exactly. Ledger-sum versus final-equity
differences at about 1e−15 are floating-point summation, not revised returns.

Because development gross P&L was already negative, describing costs as a
fraction of “profits consumed” would mislead. Absolute charges and additional
equity loss are more useful. Borrow, financing, market impact and taxes were
not added to these scenarios; the three cost levels are sensitivity assumptions,
not an empirically calibrated complete friction model.

Source: [saved cost attribution](../results/v_ma_failure_mode_diagnostics.txt).

## 11. 2026 Sequential Out-of-Sample Evaluation

The first OOS sample is **2026-01-02–2026-09-04: 170 observations and four
completed trades**, with three winners, one loser and no terminal open trade.
The portfolio started FLAT at equity 1 and inherited no 2025 position or pending
order. Pre-2026 history was causal warm-up; later 2026 decisions could use earlier
2026 observations, never future observations or performance-based retuning.

| OOS metric | Gross | 5 bps | 10 bps |
|---|---:|---:|---:|
| Observed cumulative return | −0.175591% | −0.571886% | −0.967001% |
| Annualised Sharpe, rf=0 | −0.038436 | −0.174987 | −0.311436 |
| Maximum drawdown | −4.509638% | −4.511886% | −4.514136% |

Annualised statistics from 169 observed intervals are fragile descriptions,
not forecasts. The observed cumulative return and the small trade count take
priority in interpreting this partial-year snapshot.

| Executed entry → exit, 2026 | Direction | Exit reason | Holding intervals | Gross trade return |
|---|---|---|---:|---:|
| 01-06 → 01-09 | Short V / long MA | MEAN_REVERSION | 3 | +0.750733% |
| 01-14 → 01-27 | Long V / short MA | MEAN_REVERSION | 8 | +1.820953% |
| 02-02 → 02-12 | Long V / short MA | MEAN_REVERSION | 8 | +1.165066% |
| 04-24 → 05-22 | Short V / long MA | MAX_HOLDING | 20 | −3.812020% |

The fourth trade's gross dollar loss of **0.039561346** offset the other three
trades' combined gain of **0.037805439**. Gross OOS win rate was 75%, yet total
gross P&L was negative. The 5/10-bps actual costs were **0.004037043 / 0.008062077**;
corresponding cumulative equity drags were **0.003962957 / 0.007914107**.

Final OOS classification is **D: insufficient evidence**. One observed losing
trade cannot establish a general tail distribution or reliable subgroup effect.
This sample is not pooled with development or described as an improvement on it.

Sources: [OOS report](../results/v_ma_oos_2026_backtest_report.txt),
[four-trade diagnostic report](../results/v_ma_failure_mode_diagnostics.txt).

## 12. Failure-Mode Diagnostics

The diagnostics read the authoritative saved ledgers, signal-date Z-scores and
adjusted-close price paths. Gross MFE and signed MAE are the maximum/minimum
fixed-unit cumulative P&L divided by entry equity, from entry execution close
(zero) through exit execution close. They are not invented intraday extremes.

Development contained **31 gross winners and 21 losers**. Average winner was
**+0.841233%**, average loser **−1.373670%**, and payoff ratio **0.612398**.
Total positive gross dollar P&L was **0.250418770**, less than gross loss
magnitude **0.281902851**. High win frequency was offset by larger losses.

| Development group | Trades | Gross win rate | Mean gross return | Gross P&L contribution |
|---|---:|---:|---:|---:|
| MEAN_REVERSION | 26 | 88.461538% | +0.737796% | +0.184037960 |
| MAX_HOLDING | 26 | 30.769231% | −0.844290% | −0.215522041 |
| LONG_V_SHORT_MA | 28 | 53.571429% | −0.311669% | −0.086494675 |
| SHORT_V_LONG_MA | 24 | 66.666667% | +0.248245% | +0.055010594 |

The exit groups form one partition; the direction groups form another. They
must not be added together as four disjoint portfolios. Dollar contributions
retain original equity sizing and add back within each partition.

MAX_HOLDING contained **92.674568%** of development gross loss magnitude;
long-V/short-MA contained **62.907287%**. These are ex-post groupings, not evidence
that the time rule caused loss or that one direction should be removed.
The worst five losing trades supplied **42.708012%** of losses; **seven** were
required to reach 50%. Loss concentration was material, but the worst five
did not constitute a majority.

In the separate OOS sample, the sole loser accounts for all observed losses
by construction. Its Gross MAE was **−4.164404%**, and MFE **+0.361538%**.
These four episodes are inadequate for reliable generalization. No trade,
direction or maximum-holding outcome was excluded or resimulated.

Source: [failure-mode report](../results/v_ma_failure_mode_diagnostics.txt),
[public reproducibility notes](REPRODUCIBILITY.md). Detailed diagnostic ledgers
remain local pending the owner's publication/data policy.

## 13. Discussion

The statistical relationship did not translate into robust implementable alpha
under the frozen baseline. Weak economic performance was present before costs;
cost assumptions made it worse. This connects the statistical and implementation
stages without treating a low p-value as a portfolio-return forecast.

Correlation is not cointegration; cointegration is not profitability; nominal
significance is not robust significance after multiplicity review. High win rate
does not establish positive expected return. Execution timing, fixed-unit sizing,
costs and payoff asymmetry materially affect interpretation.

The original approximation and its correction demonstrate why implementation
details must be reconciled to a written specification. Preserving the poorer
authoritative result supports research integrity. OOS discipline is valuable,
but it does not make four trades a large sample. Negative findings are valid
outcomes of a completed research loop.

## 14. Limitations

- Only a small economically selected candidate family was studied, with
  surviving-firm selection and a multiple-testing issue. Adjustments did not
  cover the entire history of exploration and follow-up diagnostics.
- Engle-Granger depends on integration assumptions, direction, deterministic
  terms and lag selection. ADF diagnostics do not prove I(1).
- Beta varied over time; overlapping rolling tests and differing half-sample
  p-values are not a formal structural-break or parameter-stability test.
- Full-sample exploratory residuals and equal-dollar executed positions are
  different objects. Regression beta is not a literal share hedge ratio.
- Adjusted daily closes do not establish executable intraday/auction prices.
  Fractional synthetic units, short availability and next-close fills are assumptions.
- Borrow availability/fees, financing, market impact, taxes, margin constraints
  and auction feasibility are not modeled; cash earns zero.
- Point-in-time adjusted-price vintages and consistency across saved vintages
  are unverified.
- The partial-year OOS sample has only four completed trades; subgroup and
  tail inferences are especially weak. Sharpe scaling has no serial-correlation
  correction or confidence interval here.
- Retrospective diagnostics explain recorded outcomes descriptively; they do
  not justify tuning parameters, excluding time exits or selecting a direction.
- Public replay is not yet turnkey: data distribution and historical hash/path
  dependencies require the [reproducibility review](REPRODUCIBILITY.md).

## 15. Conclusion

**V/MA baseline study CLOSED.** Development classification remains **C: observed
unprofitable implementation**. The 2026 OOS classification remains **D: insufficient
evidence**. The baseline did not establish robust implementable alpha, while
the OOS sample is too small for a reliable profitability conclusion and has
not supplied positive performance evidence.

This does not prove that pairs trading generally fails or that future expected
returns must be negative. No parameter change is justified from the retrospective
diagnostics. Any future modification must be a NEW, separately pre-specified
research extension, not a correction selected to improve this baseline's result.

The [public baseline conclusion](VMA_BASELINE_CONCLUSION.md) and
[public timeline](PROJECT_SIGNAL_RESEARCH_TIMELINE.md) preserve the closed
research findings while providing public navigation. Their original historical
documents remain unchanged locally. Review [reproducibility](REPRODUCIBILITY.md),
the [data/license policy](DATA_AND_LICENSE_POLICY.md) and
[dependencies](DEPENDENCY_REVIEW.md), then choose the final public package before
reorganisation, Git initialization or publication. None occurred in this task.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
