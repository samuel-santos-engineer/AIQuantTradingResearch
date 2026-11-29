# Release 2.0 WP01 evaluation contract

> **Architecture transition (effective upon merge):** The frozen synthetic experiment and historical evidence remain intact as Stage A. Stage B uses shared historical data, offline OHLC-only ML predictions and Release 1.17 financial simulation. Separate Azure promotion is superseded by consolidated acceptance; local Linux qualification remains required. See [unified architecture](https://github.com/samuel-santos-engineer/AIQuantTradingResearch/blob/main/docs/governance/QUANTITATIVE_RESEARCH_LAB_ARCHITECTURE.md) and [implementation roadmap](https://github.com/samuel-santos-engineer/AIQuantTradingResearch/blob/main/docs/roadmap/QUANTITATIVE_RESEARCH_IMPLEMENTATION_ROADMAP.md). No deployment or other PR merge is authorized.


Proposed freeze for owner acceptance under [issue #481](https://github.com/samuel-santos-engineer/AIQuantTradingResearch/issues/481). Experiment ID `aiq-synthetic-direction-v1`. This contract selects one candidate and fixes the protocol before the holdout is evaluated. See [implementation authority](IMPLEMENTATION_AUTHORITY.md) for the separate gates.

## Hypothesis and source

Evaluate whether eight causal observations available at a simulated hourly close can predict strictly higher next-hour close better than a training-prior baseline and a past-direction baseline. Compare all three on the same temporal holdout. Accuracy is the primary direction metric, with balanced accuracy and probability scores providing context. The candidate exceeds both baselines only when its exact correct-count is strictly greater than each baseline on the common test slice. Equal counts are ties. Report the result even if a baseline wins or all methods tie. This experiment covers one deterministic BTC-like generator and one window. It cannot establish real-market or investment performance.

Use the existing Linux C# `immutable-handoff` output, specifically `1h-90D.json` and the adjacent `manifest.json`. The shorthand “generated1h-90D.json” in [WORK_PACKAGES.md](WORK_PACKAGES.md) refers to this exact member. The source is the fixed `btc-like-simulation` window, `1h`/`90D`, with 2,160 visible candles from `2026-07-03T00:00:00Z` inclusive through `2026-10-01T00:00:00Z` exclusive.

| Provenance field | Accepted value |
|---|---|
| Manifest schema / generator / seed | `aiq-chart-handoff-candidate-v4` / `aiq-synthetic-ohlcv-v1` / `114` |
| Manifest SHA-256 | `0c7b3a415d551dde753382c741f581d8aab4683880228bcfd904e53a0823cf84` |
| Selected member bytes / SHA-256 | `967484` / `7da286b98089c5a3524f32dbda2b4c8a8b96320680ae7a766a5f6a13900472b2` |
| Dataset fingerprint | `5b187d5bea1fd202077c33713855f9c0518446ce6a8864a5249daa0e7e45dc29` |
| Window fingerprint | `0346dcb017ad45a4867d34d458db777d02215843f1a555ef7038bf9b80140d9e` |
| Indicator versions | `aiq-ta-v1` and `aiq-atr-wilder-v1` |
| Warmup / calculation count | `250` / `2410`, calculation starts `2026-06-22T14:00:00Z` |

Read from the fixed source mount inside an isolated Linux/amd64 runner. Reject symlinks in the root, ancestors or input files, nonregular inputs, unsafe ownership/write modes and file replacement during read. Inputs must be root-owned with no group/other write permission and presented read-only to a non-root evaluator. Check 8 KiB manifest and 1 MiB member read caps, manifest digest before parsing, exact existing 12-member manifest inventory and order, and the selected member length and digest before parsing. The evaluator reads only the two required files. The chart's independent acceptance still checks its full bundle. The pinned manifest and member are verified over stored bytes including the final LF.

Reject duplicate JSON keys, unknown or missing fields, nonfinite or malformed values, and wrong identity, count, schema or timestamps. Follow the existing C# payload field set and Python fixed-decimal transport rules for all rows. Require the existing simulation label, full source coverage start `2025-10-26T00:00:00Z`, exclusive end above, `publicRuntimeVerified=false`, strictly hourly UTC starts, positive prices, coherent OHLC and nonnegative activity. No hidden rows enter Python. Use the C# values as emitted. Any source, hash, generator, or indicator change requires a new approved experiment revision.

## Features, label and temporal purge

Ordered input columns for `featureVersion=aiq-direction-features-v1`:

| Column | C# JSON member | Units before scaling |
|---|---|---|
| 1 | `close` | Illustrative price units |
| 2 | `volume` | Illustrative activity units |
| 3 | `sma20` | Illustrative price units |
| 4 | `ema20` | Illustrative price units |
| 5 | `rsi14` | RSI points on [0, 100] |
| 6 | `macd` | Illustrative price units |
| 7 | `macdHistogram` | Illustrative price units |
| 8 | `atr14` | Illustrative price units |

Read fixed decimals exactly for comparisons, then convert feature values to finite float64 in column order. Feed the emitted levels directly to the scaler. No engineered returns, recomputed indicators, imputation, row reordering or feature selection. A candle timestamp is its opening time. Features for row `t` first become available at its close, one hour later. For `labelVersion=aiq-next-close-up-v1`, compare transported closes exactly. Set `y=1` if `close[t+1] > close[t]`, otherwise `y=0`. The outcome becomes available at the next candle's close, two hours after the feature row's timestamp.

For `splitVersion=aiq-utc-60-20-20-purge-v1`, assign each candle by opening UTC, preserve order, then remove the last feature row of each split. The target's opening instant must be inside the same half-open slice. Its closing instant may equal the exclusive split boundary.

| Partition | Half-open UTC dates at midnight | Zero-based candle indices | Eligible feature indices | Eligible count |
|---|---|---|---|---:|
| `train` | 2026-07-03 to 2026-08-26 | 0–1295 | 0–1294 | 1295 |
| `validation` | 2026-08-26 to 2026-09-13 | 1296–1727 | 1296–1726 | 431 |
| `test` | 2026-09-13 to 2026-10-01 | 1728–2159 | 1728–2158 | 431 |

Purged indices are 1295, 1727 and 2159. Causal indicators may carry state from earlier candles across a split boundary. No split borrows an outcome or future-derived input from another split. Validation and test never affect fitted parameters or thresholds.

## Candidate and two comparators

- **`logistic`** uses `StandardScaler(copy=True, with_mean=True, with_std=True)` fitted once on the eligible training rows only. Use its population variance and unit scale for constant columns. Fit one scikit-learn `LogisticRegression` on the scaled training rows with `solver="lbfgs"`, `C=1.0`, `l1_ratio=0.0` (L2), `dual=False`, `tol=1e-8`, `fit_intercept=True`, `intercept_scaling=1`, `class_weight=None`, `random_state=114`, `max_iter=200`, `verbose=0`, `warm_start=False`, `n_jobs=None`. Omit the deprecated `penalty` parameter in the pinned 1.9 API. Read the probability for `classes_ == 1`. Declare invalid a one-class training slice, unexpected class order, any convergence warning, an iteration count at the cap, or any nonfinite parameter, transform or prediction. No retry with changed settings.
- **`trainPrior`** uses the exact fraction of positive training labels as the constant probability of class 1. Validation and test class counts have no influence.
- **`pastDirection`** uses probability 1 when `close[t] > close[t-1]`, otherwise probability 0. Use the immediately preceding visible candle, including across a boundary when it is already closed. The first visible row uses probability 0. This rule requires no training and keeps all 1,295 eligible training rows available to the candidate.

All methods predict class 1 only when probability is strictly greater than 0.5. Ties, including a flat past direction, predict class 0. Compare the locked candidate and comparators on validation and test. There is no refit on train plus validation, search, calibration, model tournament or score threshold for acceptance.

## Metrics and repeatability

For each method and evaluation slice, publish counts `tn`, `fp`, `fn`, `tp` with actual class as row and predicted class as column in class order [0, 1]. Publish slice support for each actual class. Accuracy is `(tn + tp) / n`. Balanced accuracy is `(tn / (tn + fp) + tp / (tp + fn)) / 2` when both classes occur. For a one-class evaluation slice use null and reason `ONE_CLASS` for balanced accuracy only. An empty slice is an invalid experiment.

For binary log loss use the sample mean of `-[y ln(q) + (1-y) ln(1-q)]` with `q=min(1-1e-15,max(1e-15,p))`. Use natural logs. Brier score is the sample mean of `(p-y)^2` on the unclipped probabilities. Use float64 and `math.fsum` in chronological order for probability metric sums. Accuracy, Brier and defined balanced accuracy are in [0, 1]. Log loss is nonnegative, finite and at most 35. Omit ROC-AUC and all other scores in v1.

Lock evaluator/test revisions, source digests, configuration, Linux/amd64 execution image, existing build pins and limits before opening the holdout. Use `requirements-linux.lock` with scikit-learn 1.9.0, NumPy 2.5.1, SciPy 1.18.1 and threadpoolctl 3.7.0. Run the first scored holdout and one predeclared clean reproducibility run with identical inputs. Require exact ordered split IDs, labels, hard predictions, confusion counts, null states, and canonical report bytes. Compare defined unrounded metrics with absolute tolerance `1e-10` and zero relative tolerance. Compare floats in bounded private qualification evidence only. Record agreement, counts and maximum observed difference, without publishing per-row arrays. A tolerance pass alone cannot excuse differing report bytes. Failed runs are retained as evidence. Any revised experiment or extra scored run requires owner disposition. A separately approved integration rebuild can reproduce the locked bytes against the accepted digest without reopening analysis or changing experiment identity.

## Report format and trust boundary

The single report is `ml-evaluation.json`, schema `aiq-synthetic-ml-report-v1`. The complete JSON object has exactly these keys. Objects in the table have exactly the listed members. Strict JSON integers exclude booleans. IDs and hashes are strings, counts are integers, and labels and time boundaries are frozen values.

| Object or value | Required contents |
|---|---|
| Root identity | `schema`, `experimentId`, `featureVersion`, `labelVersion`, `splitVersion`, `features` (the eight exact ordered JSON member names) |
| `source` | `instrument`, `interval`, `range`, `generatorVersion`, `seed`, `manifestSha256`, `memberSha256`, `datasetFingerprint`, `windowFingerprint`, `calculationVersion`, `atrCalculationVersion`, `visibleCount`, `warmup` |
| `provenance` | `experimentSourceCommit` (full lowercase 40-hex locked integration commit), `platform` (literal `linux/amd64`), `python` (exact CPython X.Y.Z from the pinned image), `numpy`, `scipy`, `scikitLearn`, `threadpoolctl` (exact release strings above), `pythonBaseDigest` (existing Dockerfile Python base pin with `sha256:` prefix) |
| `model` | `scaler` (literal `standard-scaler-v1`), `candidate` (literal `logistic`), `solver` (literal `lbfgs`), `regularization` (literal `l2`), `c` (string `1.0`), `maxIter` (200), `tol` (string `1e-8`), `seed` (114), `threads` (1) |
| `splits` | Exactly `train`, `validation`, `test`. Each has `startUtc`, `endExclusiveUtc` (second precision `YYYY-MM-DDTHH:MM:SSZ`), `candleCount`, `eligibleCount`, `negativeCount`, `positiveCount`. Supports sum to the eligible count and train has both classes. |
| `results` | Exactly `validation` and `test`. Each maps `logistic`, `trainPrior`, `pastDirection` to one method object. |
| Method object | `tn`, `fp`, `fn`, `tp`, `accuracy`, `balancedAccuracy`, `balancedAccuracyReason`, `logLoss`, `brier`. Confusion counts are nonnegative, with `tn+fp` and `fn+tp` equal to slice supports. Reason is null when balanced accuracy is defined and `ONE_CLASS` otherwise. |

Serialize keys in ascending ASCII order at every depth with compact separators, ASCII escaping, UTF-8 without BOM and exactly one final LF. Metrics are strings with exactly six fractional digits, using round-half-to-even on the shortest round-trip decimal of the computed float64, with zero rendered `0.000000`. The only null metric permitted is balanced accuracy under the stated rule. Reject unknown keys, invalid supports, noncanonical encodings or values outside the formulas' domains. Recompute accuracy and defined balanced accuracy from counts for validation and compare canonical strings. Maximum report size is 262,144 bytes inclusive. SHA-256 hashes all canonical bytes including LF. The detached hash artifact `ml-evaluation.sha256` is exactly 64 lowercase hex characters and LF.

WP02-C captures the accepted report digest and locked commit/pin evidence outside the JSON. WP03-B pins the accepted report digest as a literal in the image recipe and verifies the reproduced report against it before copying either file. In the final image both assets are regular read-only root-owned files under the fixed code-adjacent `_immutable_ml_evaluation` directory. The reader checks that directory and its ancestry, the detached digest and the bounded report bytes before decoding. The root-owned immutable image and build-time literal digest form the trust boundary. A reader digest derived from the report itself provides no acceptance evidence. No runtime overrides, secrets, host paths, timestamps, per-row examples, predictions, weights or model artifacts in the report.

## Invocation and limits

Future authorized Linux build/qualification uses the fixed CLI below from a read-only import root containing `python/evaluation`. The runner provides only the accepted input mount and a fresh private output directory. The commit value is fixed by the WP02-C run record. It identifies the accepted evaluator/test revision and remains stable across later integration builds.

```bash
python -m python.evaluation.synthetic_ml_evaluation \
  --source /input/immutable-chart \
  --output /output/ml-evaluation.json \
  --experiment-source-commit "$AIQ_EXPERIMENT_SOURCE_COMMIT"
```

Disable network during evaluation. Bound the runner to one CPU, 512 MiB memory, no added swap, 60 seconds elapsed and 30 seconds cumulative CPU for evaluation. Before imports set `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`, `BLIS_NUM_THREADS` and `NUMEXPR_NUM_THREADS` to 1. Apply `threadpool_limits(limits=1)` and verify loaded BLAS/OpenMP pools before fitting and after inference. Use one single-process fit with no subprocesses, counting resource use for the full evaluator process. Use enforced CPU/memory ceilings and a host timeout that terminates the run. Stop before the holdout if enforcement or measurement is unavailable. Capture observed high-water memory, wall and CPU time, thread counts and process outcome outside the report.

Exit 0 only after successful validation, fit, evaluation, and atomic promotion of a complete bounded report to a previously absent output path. Exit 2 for usage/wrong location, 3 for source/provenance or data rejection, 4 for fit/convergence/metric failure, 5 for output failure. Enforced host termination has a nonzero runner exit and invalidates the entire output directory, even if a complete file was staged. On any failure retain a bounded reason and discard staging. No fallback report, partial JSON, raw rows, probability arrays, or fitted state on stdout/stderr.

## Presentation

Use the heading “Synthetic ML evaluation” and the disclosure “Synthetic simulation evaluation — not real market data or trading advice.” Show the fixed 1h/90D window, validation and holdout results for all three methods, class supports, split timing, method definitions and the one-class reason when present. Explain generator-specific temporal structure and the single synthetic sample. Use an always-visible compact section with no binary expander or training controls. Chart selector state changes leave the report's identity and contents stable. Unavailable state displays “Synthetic ML evaluation unavailable” and no result values. The synthetic chart, controls, System Health and existing API behavior remain independent of this section. No model is shipped or executed by the presentation process.
