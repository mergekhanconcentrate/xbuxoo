# Project Signal — Research Timeline

Baseline closed on 2026-09-06. This is an explanation of completed research,
using the saved evidence; no stage below represents a newly rerun analysis.

See the [README](../README.md) and [reproducibility notes](REPRODUCIBILITY.md).

Economic rationale → KO/PEP exploration → OLS → ADF → formal Engle-Granger
failure → pre-specified screening → V/MA → multiple-testing review → rolling
stability → frozen signals → corrected fixed-unit implementation → authoritative
development results → sequential 2026 OOS → failure-mode diagnostics → closure.

| Stage | Question | Tool or research method | What was learned | Why the next step followed |
|---|---|---|---|---|
| 1. Economic rationale — initial stage | Which businesses have a plausible common economic exposure? | Business-model comparison; KO/PEP as the initial beverage pair. | Economic similarity supplied a hypothesis, not a trading edge. | Examine whether the price history supported further investigation. |
| 2. KO/PEP exploration — initial stage | How did their adjusted-price paths move together? | Tiingo daily adjusted-close data, validation, normalized plots and correlation. | Co-movement was an exploratory observation; correlation could not establish a stationary relationship. | Specify a regression and inspect its residual. |
| 3. OLS — initial stage | Can one log-price be related to the other? | Exploratory full-sample log(KO) on log(PEP), with intercept. | A fitted spread was available; model fit alone did not establish stationarity. | Investigate unit-root behavior. |
| 4. ADF — through 2026-09-05 | Does the residual look stationary, and are the inputs compatible with I(1)? | Exploratory residual ADF; individual log-level/first-difference ADF diagnostics. | Integration diagnostics supported a working assumption, not proof; ordinary residual ADF was not formal cointegration inference. | Use an Engle-Granger test accounting for the estimated regression. |
| 5. Formal KO/PEP failure — 2026-09-05 | Can no cointegration be rejected? | Engle-Granger with constant and AIC lag selection. | p = 0.8337447283705479: fail to reject at 5%. KO/PEP remained a failed candidate. | Reassess using a small, economically justified candidate set specified before testing. |
| 6. Candidate screening — 2026-09-05 | Which of four pre-specified relationships warrants review? | V/MA, XOM/CVX, HD/LOW and UPS/FDX; aligned 2015–2025 data, ADF diagnostics and Engle-Granger. | Only V/MA rejected nominally at 5%; all unsuccessful results were retained. | Review V/MA without treating a screening result as confirmation. |
| 7. V/MA candidate — 2026-09-05 | Is nominal evidence sufficiently robust for further exploration? | Payment-network rationale, bidirectional Engle-Granger and a fixed chronological split. | Both full-sample directions rejected nominally, but the first half did not and the second half did. | Examine multiplicity and stability before deciding how to proceed. |
| 8. Multiple-testing review — 2026-09-05 | Does V/MA remain significant after four candidate tests? | Bonferroni, Holm and Benjamini-Hochberg applied to saved p-values. | Raw p = 0.012626135739634736; all adjusted p-values = 0.05050454295853894. None rejected at 5%. | Retain uncertainty and investigate time variation descriptively; no confirmation was claimed. |
| 9. Rolling stability — 2026-09-05 | How consistent is the relationship through time? | 72 overlapping 1,260-observation windows, advanced by 21 observations; rolling Engle-Granger and beta. | 66/72 nominal rejections, with interruptions and changing beta; overlapping tests were dependent. | The user explicitly retained V/MA for an exploratory rolling model, without asserting stable cointegration. |
| 10. Frozen signal specification — 2026-09-05 | Can one causal baseline be specified before OOS exposure? | VMA_SIGNAL_V1: prior-252 OLS, 60-spread standardization, fixed entry/exit/holding rules and causality checks. | A reproducible decision process and future execution/boundary conventions were frozen. | Evaluate precisely that implementation, preserving the specification. |
| 11. Corrected fixed-unit implementation — 2026-09-06 | Does the initial backtest match next-close execution and fixed units? | Explicit unit/cash accounting, lag and entry/exit reconciliation; correction of the earlier daily-weight approximation. | Timing and sizing differed in the approximation. The corrected engine matched the frozen convention; original outputs were retained. | Treat the corrected implementation as authoritative and interpret its development results. |
| 12. Authoritative development results — 2026-09-06 | Did the frozen implementation earn money in development? | Saved fixed-unit gross/5-bps/10-bps reports; 52 completed trades. | Cumulative returns were −3.148408%, −8.105145% and −12.812840%; classification C, observed unprofitability. | Test the unchanged baseline on separately acquired 2026 observations rather than tune it to development performance. |
| 13. Sequential 2026 OOS — 2026-09-06 | What happens when the frozen rules are applied sequentially beyond development? | Pre-exposure freeze audit, causal historical warm-up, independent FLAT portfolio and the same fixed-unit engine. | 170 observations, 2026-01-02–2026-09-04; four trades and negative gross/net returns. Classification D, insufficient evidence. | Diagnose the recorded outcomes without pooling samples or changing rules. |
| 14. Failure-mode diagnostics — 2026-09-06 | Why can frequent wins coexist with losses? | Separate ledger-based winner/loser, exit/direction, adjusted-close MFE/MAE, concentration and cost attribution. | Larger losers offset frequent winners; development losses clustered in time-exit outcomes, and costs worsened performance. OOS had only one loser. | Preserve these as ex-post descriptions and formally document the negative baseline outcome. |
| 15. Baseline conclusion — 2026-09-06 | What does the completed research loop support? | Cross-check saved reports; preserve evidence and record classifications/limitations. | This baseline did not establish robust implementable alpha. Development remains C; OOS remains D. V/MA baseline CLOSED. | Any further work requires a separate decision: final documentation/GitHub, or a NEW pre-specified extension. Neither option was implemented here. |

Stages 7–8 were parts of the same focused robustness review, not independent
confirmations. An initial approximate development backtest preceded the
correction in stage 11; stage 12 describes the authoritative corrected results,
not a parameter search or a newly independent sample.

The hypotheses, implementations and conclusions are different steps. Economic
similarity motivated testing; statistical diagnostics did not prove a tradable
edge; realistic accounting changed the measured result; and the small OOS
sample did not become stronger evidence by being placed beside development.
No MAX_HOLDING trades or trading direction were removed.

Evidence: [baseline conclusion and source links](VMA_BASELINE_CONCLUSION.md),
[development report](../results/v_ma_development_fixed_units_report.txt),
[OOS report](../results/v_ma_oos_2026_backtest_report.txt),
[failure-mode diagnostics](../results/v_ma_failure_mode_diagnostics.txt),
[full research report](PROJECT_SIGNAL_REPORT.md).


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
