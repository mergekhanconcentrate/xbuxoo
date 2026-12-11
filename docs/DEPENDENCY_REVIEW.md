# Project Signal — Dependency Review

Static review on 2026-09-07 of imports in all 16 root Python scripts, including
public research candidates and retained historical utilities. No module was
imported/executed for this review. No packages were installed or upgraded and no
environment was created. [requirements.txt](../requirements.txt) remains the
unchanged recorded full environment snapshot, not a newly validated minimal
requirements file. The recorded runtime is Python 3.13.14 on Windows.

## Main Tiingo / statistics / backtest pipeline

| Distribution (recorded version) | Actual use |
|---|---|
| `numpy==2.5.1` | Log transformations, regression/array accounting and numerical validation across analysis, signals and backtest scripts. |
| `pandas==3.0.5` | CSV/date alignment, time series, saved signals and daily/trade ledgers; also required through helper imports. |
| `statsmodels==0.14.6` | ADF and Engle-Granger in stationarity/formal/screening/robustness/rolling scripts; `multipletests` in the robustness review. |
| `matplotlib==3.11.1` | Exploratory, signal, performance and diagnostic plots; imported by the shared backtest modules as well. |
| `requests==2.34.2` | Tiingo HTTP acquisition in `download_data_tiingo.py`, `test_candidate_pairs.py`, and `build_v_ma_signals_oos_2026.py`. |
| `python-dotenv==1.2.2` (`dotenv` import) | Local/environment credential loading in those three acquisition-capable scripts. No credential is needed merely to read public reports. |
| `scipy==1.18.0` | Statistical runtime dependency of statsmodels; no direct `import scipy` was found. Several statistical scripts explicitly query `version("scipy")` for their environment reports, so SciPy distribution metadata is also expected. |

The execution modules import the signal generator, which imports
`test_candidate_pairs`. Thus even a local-only workflow can require requests,
python-dotenv and statsmodels to be installed through module imports without
making a network request. A future minimal manifest must cover this actual
import graph, not just the imports visible in the chosen entry-point file.

The inspected public pipeline includes `download_data_tiingo.py`,
`analyze_pair.py`, `test_stationarity.py`, `test_cointegration.py`,
`test_candidate_pairs.py`, `test_v_ma_robustness.py`,
`analyze_v_ma_rolling_stability.py`, `build_v_ma_signals.py`,
`backtest_v_ma_development.py`, `backtest_v_ma_development_fixed_units.py`,
`build_v_ma_signals_oos_2026.py`, `backtest_v_ma_oos_2026_fixed_units.py`,
and `analyze_v_ma_failure_modes.py`. The earlier approximate backtest is a
required helper provider as well as historical source; do not omit it from a
source package without a separately reviewed extraction.

## Historical/fallback functionality and other recorded packages

`yfinance==1.5.2` is directly imported only by `download_data_yfinance.py`.
That script also uses pandas, but Yahoo is not the data source for the reported
Tiingo baseline. `visualize_prices.py` uses pandas and matplotlib;
`main.py` only prints a readiness message and has no imports.

The remaining distributions in the full snapshot are:

```text
beautifulsoup4, certifi, cffi, charset-normalizer, contourpy, curl_cffi,
cycler, fonttools, idna, kiwisolver, markdown-it-py, mdurl, multitasking,
packaging, patsy, peewee, pillow, platformdirs, protobuf, pycparser,
Pygments, pyparsing, python-dateutil, pytz, rich, six, soupsieve,
typing_extensions, tzdata, urllib3, websockets
```

No direct imports of these distributions' usual modules were found in the
root research scripts. They must not all be called unused or fallback-only:
some support core libraries transitively, while others may support historical
downloaders or environment tooling. This static source review does not resolve
their installed dependency ownership. Only yfinance's direct fallback-only
use is established here; no package removal is proposed from guesswork.

Standard-library imports (`pathlib`, `hashlib`, `csv`, `json`, `datetime`, `io`,
`os`, `platform`, `re`, `time`, `warnings`, `random`, `importlib.metadata`) do not
need separate pip requirements.

## Future portability work — not implemented

A separately reviewed minimal requirements file would be useful: declare core
direct requirements and any explicitly queried metadata requirement, and make
the historical Yahoo downloader an optional dependency group. Preserve the
full snapshot alongside it. Check transitive resolution, supported Python/OS
versions and imports in an isolated environment before claiming portability.
No alternative version pins or new environment file were created here.

Installation alone cannot fix missing local snapshots or historical guards
that hash mutable documentation. See [reproducibility](REPRODUCIBILITY.md) for
the exact helper/path and evidence-contract constraints, and the
[data/license policy](DATA_AND_LICENSE_POLICY.md) for unresolved owner decisions.
