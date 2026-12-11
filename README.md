> 📈 **free trading signals — daily picks** — [subscribe here](https://194-242-56-10.sslip.io/m/gh)

# Project Signal

Project Signal is a quantitative-finance research and learning project focused on cointegration-based pairs trading. It takes an economic hypothesis through statistical testing, a frozen trading specification, explicit execution accounting, and a separate out-of-sample evaluation.

**The V/MA baseline is CLOSED as a negative-result research case.** The frozen implementation lost money during development; its four-trade 2026 OOS sample is too small to support a reliable profitability conclusion. No robust implementable alpha was established for this baseline.

Begin with the [full research report](docs/PROJECT_SIGNAL_REPORT.md), [baseline conclusion](docs/VMA_BASELINE_CONCLUSION.md) or [research timeline](docs/PROJECT_SIGNAL_RESEARCH_TIMELINE.md). For public-package limitations and remaining owner decisions, see [reproducibility](docs/REPRODUCIBILITY.md), [data/license policy](docs/DATA_AND_LICENSE_POLICY.md) and [dependency review](docs/DEPENDENCY_REVIEW.md).

## Research Question

Can an economically justified pair that shows evidence of a long-run statistical relationship be turned into a robust implementable mean-reversion strategy?

## Research Philosophy

This is a research and learning project, not a claim of a deployable trading product. Profitability was not forced by tuning the reported baseline or by removing losing trades. Negative results are valid. Reproducibility, explicit assumptions and out-of-sample discipline are central: failed candidates, implementation corrections and unfavorable results remain part of the record.

## Workflow

Economic rationale → data acquisition → log transformation → correlation → OLS
→ residual spread → ADF diagnostics → Engle-Granger cointegration → candidate
screening → multiple-testing review → rolling stability → frozen trading
specification → development backtest → transaction costs → sequential 2026 OOS
→ failure-mode diagnostics.

Each step answers a different question. Statistical evidence motivated further investigation; it did not automatically authorize a strategy or establish profit.

## Key Findings

- KO/PEP failed formal Engle-Granger testing: p = 0.8337447283705479.
- Four additional economically justified pairs were pre-specified: V/MA, XOM/CVX, HD/LOW and UPS/FDX. Unsuccessful results were retained.
- V/MA was the strongest nominal candidate, with p = 0.012626135739634736. Its Bonferroni, Holm and Benjamini-Hochberg adjusted p-values were all 0.05050454295853894; none rejected at 5%.
- Rolling evidence was substantial but imperfect: 66/72 overlapping windows rejected nominally, with interruptions and time-varying beta.
- The frozen V/MA implementation was unprofitable in development before transaction costs; the modeled costs worsened performance.
- High win frequency was offset by larger losing trades. Exit-reason and direction groups are retrospective descriptions, not causal findings.
- The first 2026 OOS evaluation has only four completed trades and is insufficient for strong inference. Development and OOS remain separate.
- Cointegration evidence did not translate into robust implementable alpha under this baseline. This is not a conclusion about all pairs-trading methods.

## Main Development Results

Authoritative **next-close, fixed-unit** results for 2015-01-02–2025-12-31:

| Scenario | Cumulative Return | Sharpe | Maximum Drawdown |
|---|---:|---:|---:|
| Gross | −3.1484% | −0.0627 | −9.3970% |
| 5 bps | −8.1051% | −0.1954 | −12.1981% |
| 10 bps | −12.8128% | −0.3276 | −14.9152% |

There were **52 completed development trades**, a **59.6% gross win rate**,
an average winner of approximately **+0.84%**, and an average loser of
approximately **−1.37%**. Final development classification: **C — observed
unprofitable implementation**.

Sharpe is annualised with rf=0 and 252 observations/year, including FLAT periods.
Costs are per dollar actually traded. The original daily-weight approximation
is an audit artifact; it is not the source of this table. Exact values and
accounting conventions are in the
[authoritative development report](results/v_ma_development_fixed_units_report.txt).

![Development completed-trade P&L, retaining all 52 trades](results/v_ma_trade_pnl_sequence_development.png)

## 2026 Sequential OOS

The saved OOS snapshot covers **2026-01-02 through 2026-09-04**, with **170
observations** and **4 completed trades: 3 winners and 1 loser**. Gross cumulative
return was approximately **−0.176%**; net returns were approximately **−0.572%**
at 5 bps and **−0.967%** at 10 bps. There was no terminal open trade.

The strategy was frozen before first 2026 data exposure. Prior history supplied
causal warm-up, while the OOS portfolio began independently FLAT at equity 1.
Final classification: **D — insufficient evidence**. This short sample is not
combined with development into one estimate, and it does not demonstrate
improvement or reliable future profitability.

![All four OOS trades under the same three cost scenarios](results/v_ma_trade_returns_oos_2026.png)

Source: [authoritative OOS report](results/v_ma_oos_2026_backtest_report.txt).

## Methods

| Method | Meaning in this project |
|---|---|
| OLS | Fits an intercept and slope relating one natural-log price to the other. Full-sample fits were exploratory. |
| Residual spread | The difference between observed log price and its regression prediction; it is not automatically executable portfolio P&L. |
| ADF | Tests a unit-root null on levels, differences or exploratory residuals. Failure to reject is not proof of a unit root. |
| Engle-Granger | Tests the no-cointegration null while accounting for the estimated first-stage relationship, under an I(1) working assumption. |
| Rolling OLS | Estimates V-on-MA coefficients from exactly 252 prior observations, excluding today's prices. |
| Z-score | Standardizes the current causal spread using 60 spreads through today, with sample standard deviation (ddof=1). |
| Next-close execution | A decision at close t fills at the next available close t+1, not the same close. |
| Fixed-unit backtest | At entry, each leg has magnitude 0.5 of pre-cost equity; units remain unchanged until exit. Cash and holdings reconcile to equity. |
| Transaction-cost sensitivity | Compares 0, 5 and 10 bps charged only on actual entry/exit traded notional, with each scenario's own equity. |
| OOS validation | Applies unchanged rules sequentially to the separately acquired 2026 sample; later decisions may use earlier observations, never future ones. |

The [frozen specification](STRATEGY_SPEC_VMA.md) also fixes entry at `abs(z) >= 2`,
mean-reversion exit at `abs(z) <= 0.5` and a maximum holding of 20 subsequent
observations. No MAX_HOLDING trade or trading direction was removed.

## Research Lessons

- Correlation ≠ cointegration.
- Cointegration ≠ profitability.
- Nominal significance ≠ robust significance after multiplicity review.
- High win rate ≠ positive expected return.
- Implementation details and transaction costs matter.
- Negative findings are valid findings when the evidence and assumptions are preserved.

## Limitations

The candidate family is small and economically selected; multiple testing and
survivorship/selection effects remain relevant. Beta varies, and heavily
overlapping rolling windows do not establish independent evidence or structural
stability. Equal-dollar holdings do not replicate a beta-weighted log spread.

Adjusted daily closes, synthetic fractional units, available shorting and
next-close fills are assumptions. Intraday execution, borrow availability/fees,
financing, market impact, taxes and margin/auction feasibility are not modeled.
Point-in-time adjusted-price vintages and cross-vintage corporate-action
consistency are unverified. Four OOS trades cannot support strong inference.
Retrospective failure-mode groups do not justify tuning the closed baseline.

## Repository Guide

The current layout is flat: research scripts are at the root and saved outputs
are under `results/`. A future structure may separate `src/`, `data/`,
`results/`, `figures/` and `docs/`; no files have been moved.

| Files | Role |
|---|---|
| [STRATEGY_SPEC_VMA.md](STRATEGY_SPEC_VMA.md) | Frozen baseline rules and causal/execution conventions. |
| [docs/PROJECT_SIGNAL_REPORT.md](docs/PROJECT_SIGNAL_REPORT.md) | Full narrative of the completed study and its separate sample conclusions. |
| [reproducibility](docs/REPRODUCIBILITY.md), [data/license policy](docs/DATA_AND_LICENSE_POLICY.md), [dependency review](docs/DEPENDENCY_REVIEW.md) | Historical versus public reproduction, unresolved owner decisions and inspected dependencies. |
| [download_data_tiingo.py](download_data_tiingo.py) | Working Tiingo acquisition path; requires local credentials and performs network access when run. |
| [analyze_pair.py](analyze_pair.py), [test_stationarity.py](test_stationarity.py), [test_cointegration.py](test_cointegration.py) | Original KO/PEP exploration, residual ADF and formal testing. |
| [test_candidate_pairs.py](test_candidate_pairs.py), [test_v_ma_robustness.py](test_v_ma_robustness.py), [analyze_v_ma_rolling_stability.py](analyze_v_ma_rolling_stability.py) | Pre-specified screening and subsequent descriptive robustness review. |
| [build_v_ma_signals.py](build_v_ma_signals.py), [backtest_v_ma_development_fixed_units.py](backtest_v_ma_development_fixed_units.py) | Frozen development signals and authoritative execution/accounting. |
| [build_v_ma_signals_oos_2026.py](build_v_ma_signals_oos_2026.py), [backtest_v_ma_oos_2026_fixed_units.py](backtest_v_ma_oos_2026_fixed_units.py) | First OOS snapshot, causal signals and shared fixed-unit engine. |
| [analyze_v_ma_failure_modes.py](analyze_v_ma_failure_modes.py) | Diagnostics from existing ledgers, retaining development/OOS separation. |
| [backtest_v_ma_development.py](backtest_v_ma_development.py) | Earlier approximation retained for audit; also supplies helpers imported by the authoritative engine. |
| [candidate summary](results/candidate_pair_cointegration_summary.csv), [adjusted p-values](results/multiple_testing_adjustment.csv) | Compact saved statistical evidence, including failed candidates. |
| [baseline conclusion](docs/VMA_BASELINE_CONCLUSION.md), [timeline](docs/PROJECT_SIGNAL_RESEARCH_TIMELINE.md), [diagnostics](results/v_ma_failure_mode_diagnostics.txt) | Public copies of the closed conclusion/history and exact failure-mode results. |

## Reproducibility

The recorded research environment is **Python 3.13.14** on Windows with
PowerShell 7.x (`pwsh`). [requirements.txt](requirements.txt) pins the recorded
environment, including NumPy, pandas, statsmodels, SciPy and Matplotlib. It is
an environment snapshot, not a claim of a minimal or independently retested
installation on every platform.

For a **fresh** local environment, setup is:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The existing research environment should be reused rather than recreated.
These setup commands were not run during documentation preparation.

**Tiingo EOD `adjClose` is the working data source.** Download scripts load
`TIINGO_API_TOKEN` from the environment or a local `.env` file via python-dotenv.
Keep the credential in that local file; never commit or print API tokens.
Reading the saved public reports does not require credentials. The Yahoo
downloader is historical fallback code, not the source of the reported baseline.

Exact historical numerical replay requires the original saved snapshots;
fresh vendor downloads may differ. Historical provenance and current public
reproducibility are distinct. See the
[reproducibility notes](docs/REPRODUCIBILITY.md) for the detailed treatment.

The baseline remains CLOSED. Any future strategy modification must be a NEW,
separately pre-specified research extension. Review the cleaned public package,
finalize the data/public artifact policy, then decide whether to reorganize
files and initialize Git. No publication has occurred.

## License and Market Data

Project-owned source code and original documentation are released under the
[MIT License](LICENSE). Copyright (c) 2026 Bohang Liu.

The MIT License does **not** grant rights to third-party/vendor market data.
Tiingo-derived and raw price datasets remain excluded from the public repository
unless redistribution rights are separately established. See the
[data and license policy](docs/DATA_AND_LICENSE_POLICY.md) for details.


---

**📡 free trading signals — daily picks** → https://194-242-56-10.sslip.io/m/gh
