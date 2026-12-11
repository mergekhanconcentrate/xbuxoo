# Project Signal — Reproducibility

Reviewed on 2026-09-07 by static source and saved-record inspection only. The
V/MA baseline remains CLOSED. No research script was executed during this cleanup.

## Two different reproduction goals

**Historical evidence reproduction** is tied to the original frozen source,
data snapshots, outputs, environment and recorded hashes. The original guarded
scripts, freeze manifest and reported hashes remain historical audit artifacts,
unchanged. Reconstructing that environment requires the original matching
artifacts; the current documentation checkout is not that frozen environment.
Do not rewrite a historical manifest, replace its reported hashes or bypass a
guard to make this checkout appear identical. A complete frozen replay bundle
has not been assembled or independently validated for public release.

**Public research reproduction** means understanding and eventually running the
current public source and documented methodology in a reviewed environment.
Mutable prose and publication configuration must not be treated as
research-critical evidence in a future public runner. That runner would need a
separate, explicitly versioned input/code/configuration contract; it must not
change the historical audit contract retroactively. No such runner or refactor
was implemented here. The public source still contains the original guards.

Exact numerical reproduction additionally requires the original price/signal
snapshots and relevant saved outputs, metadata and package versions. Those
local artifacts are not guaranteed to be distributed. A fresh Tiingo download
may contain a different adjusted-price vintage and is not the original evidence.
Reading the reports needs neither credentials nor a runtime. **A public clone
is not currently a turnkey exact replay package.** See the
[data and license policy](DATA_AND_LICENSE_POLICY.md) and
[dependency review](DEPENDENCY_REVIEW.md).

## What the historical guards actually include

Inspection covered `confirm_freeze()` and the final manifest loop in
[build_v_ma_signals_oos_2026.py](../build_v_ma_signals_oos_2026.py), `load_inputs()`
in [backtest_v_ma_oos_2026_fixed_units.py](../backtest_v_ma_oos_2026_fixed_units.py),
and `verify_recorded_hashes()` / `protected_files()` in
[analyze_v_ma_failure_modes.py](../analyze_v_ma_failure_modes.py). The local
`results/v_ma_oos_2026_freeze_audit.json` contains 55 original entries. Its root
inventory covers files other than `.env`, with the two OOS scripts excluded,
plus then-existing files directly in `data/` and `results/`.

| File | Recorded treatment and significance |
|---|---|
| `README.md` | Mutable overview. In the original manifest and OOS report; compared against the historical hash by all three paths above. Legitimate documentation changes now mismatch. |
| `.gitignore` | Mutable publication/local-file configuration. Same original-manifest/OOS-report comparisons as README; current cleanup legitimately changes it. It does not define trading rules. |
| `PROJECT_STATE.md` (local only) | Mutable internal history, recorded in the manifest and OOS report. The generator explicitly skips its old-hash comparison. The OOS backtest hashes its current bytes for within-run protection instead. Failure diagnostics skip its historical report hash but protect its current bytes within a run. It can still be required locally; the exception does not create a public replay package. |
| `main.py` | A print-only starter, containing `print("Project Signal is ready.")`. Broad historical inventory causes all three paths to compare its old hash despite it not being a research entry point. |
| `requirements.txt` | Recorded full environment snapshot, included in the same broad comparisons. Unlike mutable prose, package versions matter to numerical reproduction; keep this snapshot unchanged. |
| `STRATEGY_SPEC_VMA.md` | Research-critical frozen rules, also explicitly hash-checked. It is Markdown but must not be classified as disposable documentation or excluded from evidence validation. |

The non-research/mutable targets found are exactly README, `.gitignore`, the
internal state document (with the exceptions above), and the print-only starter.
The table separates the environment and frozen specification so that a future
cleanup does not remove meaningful controls merely because they are text files.
`.env`, `.agents/`, and the newly created `docs/` files are not entries in that
original manifest. No new hashes have been inserted into it.

The diagnostic script parses every `Input SHA-256` line from the saved
development fixed-unit and OOS backtest reports, except the internal state
entry. The OOS report supplies the README, `.gitignore`, `main.py` and
requirements entries; the development report does not supply those four.
Its separate `protected_files()` function also snapshots root `.py`, `.md`,
`.txt`, `.gitignore`, and direct `data/` / `results/` files for within-run
integrity, excluding its own declared outputs. That current-byte check is
different from demanding equality to an old reported hash.

In the current directory, that within-run sweep also includes the two later
closure documents, `results/VMA_BASELINE_CONCLUSION.md` and
`results/PROJECT_SIGNAL_RESEARCH_TIMELINE.md`. These are historical narrative
evidence created after the freeze, not entries added to the original manifest
or old OOS input report. They remain unchanged. The new public copies and
policy documents under `docs/` are outside this function's directory sweep.

Consequently the historical OOS/diagnostic paths would reject this documentation
checkout on old README / `.gitignore` comparisons. This is a static finding,
not a new failed research run. In the generator, the full manifest comparison
occurs late, after cache/signal handling; it is not a safe dry-run validator.
Do not invoke these workflows just to demonstrate the known mismatch.

## Architecture dependency that must be retained for now

[backtest_v_ma_development_fixed_units.py](../backtest_v_ma_development_fixed_units.py)
imports the following from the earlier
[backtest_v_ma_development.py](../backtest_v_ma_development.py):

```python
FLAT, LONG_V, SHORT_V, ROOT, SPEC, SIGNALS, GENERATION_REPORT,
require, sha256, validate_saved_signals
```

The earlier module imports state constants and `load_inputs` from
`build_v_ma_signals.py`; that generator imports `read_pair_csv` from
`test_candidate_pairs.py`. The OOS generator also directly imports `sha256`,
`require`, and `validate_saved_signals` from the earlier backtest. The OOS
backtest and failure diagnostics import the fixed-unit engine. Importing these
helpers does not make the earlier approximation's performance authoritative.
The fixed-unit development workflow additionally expects the original
approximation's report, daily ledger and trade ledger for comparison, and
checks the legacy script's fixed hash.

Scripts use `Path(__file__).resolve().parent` as the project root, while imports
use neighboring root-level module names. Moving scripts into `src/` immediately
could redirect `data/` and `results/` paths into `src/`, leave helper imports
unresolved, and invalidate hard-coded source paths and provenance checks.
Moving only the authoritative script could also strand the legacy dependency.

A future reviewed packaging change should extract assertion/hash utilities,
state constants, root/path configuration and saved-input validation into a
neutral shared helper module, with explicit inputs rather than hidden legacy
globals. Reusable feature/state-machine logic and the fixed-unit engine can
then have a documented dependency boundary. The earlier approximation and its
outputs must remain in a historical evidence snapshot. Such extraction needs
separate execution/accounting regression checks and a new public provenance
contract; none was performed or authorized as part of this cleanup.

## Public reading path and remaining decisions

Use the [README](../README.md), [research report](PROJECT_SIGNAL_REPORT.md),
[public timeline](PROJECT_SIGNAL_RESEARCH_TIMELINE.md), and
[public baseline conclusion](VMA_BASELINE_CONCLUSION.md). The latter two are
publication copies with navigation changes; original closed-baseline documents
remain local audit evidence, byte-for-byte unchanged. They do not require an
internal audit or internal state file to be understood.

Project-owned source code and original documentation are released under the
[MIT License](../LICENSE). Copyright (c) 2026 Bohang Liu. The MIT License does
NOT grant redistribution rights to third-party/vendor market data. Tiingo/vendor
redistribution permission remains unresolved.

Before promising executable public reproduction, the owner must review the
data/artifact policy, original-snapshot access, dependency portability and a
separate public packaging design. No vendor-data redistribution permission,
fresh installation, exact replay or Git publication is claimed here. The
historical replay and data-distribution limitations above remain unchanged.


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
