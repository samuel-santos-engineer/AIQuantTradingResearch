# Release 2.0 WP01 evaluation contract

> **Architecture transition (upon owner approval and merge):** This contract governs Stage A and retains its frozen synthetic protocol and strict v1 reader identity. The [Stage B roadmap](../../QUANTITATIVE_RESEARCH_IMPLEMENTATION_ROADMAP.md#release-20) proposes a separate historical experiment, schema and handoff, subject to separate owner authority.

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

Lock runner/evaluator/package/test blobs, the integration commit, source digests, configuration, Linux/amd64 execution image and configuration identity, existing build pins and limits before opening the holdout. Use `requirements-linux.lock` with scikit-learn 1.9.0, NumPy 2.5.1, SciPy 1.18.1 and threadpoolctl 3.7.0. Run the first scored holdout and one predeclared clean reproducibility run with identical inputs. Require exact ordered split IDs, labels, hard predictions, supports, confusion counts, null states and reasons, and original canonical report bytes. Compare defined unrounded metrics with absolute tolerance `1e-10` and zero relative tolerance. Compare floats in bounded private qualification evidence only. Record agreement, counts and maximum observed difference, without publishing per-row arrays. A tolerance pass alone cannot excuse differing report bytes. Retain sanitized facts about failed runs under the private transfer and disposal rules below. Any revised experiment or extra scored run requires owner disposition. A separately approved integration rebuild can reproduce the locked bytes against the accepted digest without reopening analysis or changing experiment identity.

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

The original evaluator CLI remains unchanged. Use it from a read-only import root containing `python/evaluation` for separately authorized #487 offline build reproduction with the same locked integration commit and accepted report digest.

```bash
python -m python.evaluation.synthetic_ml_evaluation \
  --source /input/immutable-chart \
  --output /output/ml-evaluation.json \
  --experiment-source-commit "$AIQ_EXPERIMENT_SOURCE_COMMIT"
```

Disable network during evaluation. Bound the runner to one CPU, 512 MiB memory, no added swap, 60 seconds elapsed and 30 seconds cumulative CPU for evaluation. Before imports set `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`, `BLIS_NUM_THREADS` and `NUMEXPR_NUM_THREADS` to 1. Apply `threadpool_limits(limits=1)` and verify loaded BLAS/OpenMP pools before fitting and after inference. Use one single-process fit with no subprocesses, counting resource use for the full evaluator process. Use enforced CPU/memory ceilings and a host timeout that terminates the run. Stop before the holdout if enforcement or measurement is unavailable. Capture observed high-water memory, wall and CPU time, thread counts and process outcome outside the report.

For the original evaluator CLI, exit 0 only after successful validation, fit, evaluation, and atomic promotion of a complete bounded report to a previously absent output path. Exit 2 for usage/wrong location, 3 for source/provenance or data rejection, 4 for fit/convergence/metric failure, 5 for output failure. Enforced host termination has a nonzero runner exit and invalidates the entire output directory, even if a complete file was staged. On any failure retain a bounded reason and discard staging. No fallback report, partial JSON, raw rows, probability arrays, or fitted state on stdout/stderr.

### WP02-C dedicated qualification entry point

Use the following entry point only for separately authorized #486 qualification.

```bash
python -I -B /qualification/synthetic_ml_qualification.py evaluate \
  --source /input/immutable-chart \
  --output /output/ml-evaluation.json \
  --experiment-source-commit "$AIQ_EXPERIMENT_SOURCE_COMMIT"
```

Stage the reviewed `eng/qualification/release-2.0/synthetic_ml_qualification.py` at the fixed read-only runner path and the accepted package at the read-only `/evaluation/python/evaluation` path. Pin the exact runner blob and the accepted package (`7c9f6883e63d6c44caf8e9cc5d5bc5a12ebfec46`), evaluator (`f3bf1b8b8c0496f3d55403f65496a83390f02b7c`) and test (`49161f9f2c210b717f93b5be81ff8123eac34bd9`) blobs. Any evaluator revision requires separate review. The supervisor supplies the fixed mounts and a private preassigned slot (1 or 2) with its own distinct 32-character lowercase hex nonce.

In evaluate mode only, resolve `/evaluation/python/evaluation/__init__.py` and `/evaluation/python/evaluation/synthetic_ml_evaluation.py` directly. Require a read-only staging tree with no symlinks in either path or its ancestry and regular source files at the exact paths. Read both sources and verify their exact pinned Git blob identities before executing either source. Reject unexpected preloaded modules under the `python` namespace. Using standard-library import machinery, create the `python` namespace package with its sole search location at `/evaluation/python`, create the `python.evaluation` package with its sole search location at `/evaluation/python/evaluation`, and load `python.evaluation.synthetic_ml_evaluation` by its qualified name. Set the module specs and parent package links and register the modules before executing their verified source bytes. Preserve `-I -B` and verify both modules' origins and identities again after import. Use no current-directory, PYTHONPATH, environment-driven or alternate-source fallback. Missing or mismatched staging, a symlink, an unexpected module or origin, or attempted fallback fails before numerical imports or fit. Comparator mode does not load the package or evaluator.

After independent runner and fixture acceptance and owner-controlled integration, recheck composition and have the owner lock the full merged integration commit containing the accepted blobs. Record that commit, the separate blob IDs and the approved runtime, image/configuration and source pins. Both scored slots and any authorized later reproduction use that same full lowercase 40-hex commit in the argument and report provenance. Qualification rejects any other commit.

Use a no-abbreviation parser and the accepted CLI's argument checks, rejection order and exception boundaries. Validate fixed paths and fresh private output before checking runtime and input. Preserve usage exit 2, source/runtime exit 3, split/evaluation/canonical encoding exit 4 and output/private transfer exit 5. Unexpected failures exit nonzero with sanitized diagnostics. Set the five thread variables before numerical imports.

Call the accepted `_runtime_identity` and `read_source` once each, with the fixed source root. Reuse the pinned evaluator's reviewed internal constants and helpers, including fixed paths, windows, output checks, split identity and publication helpers. Call `prepare_split` once per frozen window with the full visible history for each call. Each scored invocation calls `evaluate` exactly once and has exactly one actual candidate model fit, one accepted train-only scaler fit and one accepted inference pass per validation and test slice on success. Pre-fit rejection performs zero fits. Reproduce only CLI orchestration and report assembly from `_report`, using the retained examples and the same immutable evaluation result. Calling `_report` would evaluate again and is forbidden. Preserve all accepted validation, prediction and scoring algorithms. Call `canonical_report` once and publish those exact bytes using `_publish` with its private-path checks, fsync and atomic no-clobber publication. Use the same publication helper for private evidence. Project the evidence from the same examples and unrounded results, without feeding it back into evaluation or exporting probabilities, raw rows, feature arrays, weights or fitted state.

Authorize exactly two future predeclared scored invocations, the initial locked evaluation and one clean reproducibility run. Neither evidence capture nor comparison may dispatch another evaluation, reconstruct a fit or automatically retry a failed invocation. Report results even if the candidate loses or ties.

### Private transfer and slot admission (P1)

1. Use a fresh Linux `/output` tmpfs capped at 1 MiB, mode 0700, UID/GID 1000. The runner publishes `/output/ml-evaluation.json` first and atomically publishes `/output/private.json` last as the ready signal. Verify exactly the two final regular files with no staging residue and leave both immutable after publication. The same process sleeps between bounded acknowledgement checks without additional evaluation.
2. While the same container is running, the trusted supervisor polls for the private frame and then retrieves the report, both via Docker Engine archive GET at the fixed paths. Only pre-readiness absence may be polled again. For each response stream into bounded private supervisor memory and require exactly one regular tar member with the corresponding fixed basename. The payload limits are 131,072 bytes for the frame and 262,144 bytes for the report. Independently cap each wire response at its payload limit plus 16 KiB, before extraction. Require complete framing, valid checksums and bounded end padding. Reject truncation, extensions, links, unsafe names, extra or duplicate members. General-purpose extraction and private payloads in stdout, stderr, logs, terminals or GitHub are prohibited.
3. Before acknowledgement the supervisor validates both received outputs and their nonce, slot, identity, report length and digest binding, including the per-pair semantic checks below. Only then PUT one fixed archive member as `/output/transfer.done`. Use a fixed small bounded ASCII encoding of the assigned nonce and the SHA-256 digests of both received byte streams. Predeclare and prove either a supervisor-created root-owned mode 0644 marker inside the UID-1000-only directory or a UID-1000-owned mode 0600 marker on the fixture daemon. The runner checks the actual regular file, absence of symlinks, chosen ownership and mode, visibility, exact bounded bytes against its own nonce and both output digests, and exact directory inventory. An incomplete marker during PUT is pending only until the deadline. The supervisor must see PUT succeed and the runner must validate the complete marker. The runner then emits only bounded sanitized resource evidence and exits.
4. Start one monotonic 60-second wall budget before starting the container. Use remaining-time deadlines for startup, GETs, PUT, native wait and stop confirmation. Reserve shutdown time inside the same budget so the watchdog can terminate the owned container and confirm stop even during a hung client operation. Apply the existing one CPU, 512 MiB, no added swap, one numerical thread per pool and 30-second cumulative CPU limits to the full single process through acknowledgement wait and exit, including imports, validation, fit, projection and publication. Use no capture subprocess. Record process and container CPU and peak memory, threads and host elapsed time with observation through acknowledgement and bounded shutdown. Bound host/daemon transfer and comparator memory and time separately and record their consumption. Missing enforcement, measurements or shutdown headroom fails qualification.
5. Require native exited state for the same container, exit 0, OOM false, empty `State.Error` and no watchdog firing. Disable restart and auto-remove. After confirmed stop, enforce a separate predeclared supervisor deadline for removal of the owned container and verified staging cleanup. The separate cleanup deadline leaves the 60-second monotonic budget through confirmed stop in force. Admit neither output until cleanup is confirmed. Cleanup expiry or residue invalidates both outputs, requires sanitized failure evidence and owner escalation, and prohibits admission or automatic retry. Closing an API client or loss of a stopped tmpfs establishes neither transfer nor cleanup. Timeout, OOM, nonzero or unconfirmed exit, contradictory status, stale or partial output, any transfer or acknowledgement failure, missing resource evidence, or failed cleanup invalidates both outputs. Exclude the pair from comparison, discard private material, retain sanitized failure facts and escalate residue to the owner. No automatic retry.

Require actual invented-fixture proof on the selected daemon of archive access to running tmpfs, the chosen acknowledgement ownership, permissions and visibility, process exit, resource accounting and cleanup. The transfer remains a fixture acceptance gate. No alternate writable mount is authorized. Keep provisional pairs in exclusive bounded host memory accessible only to authorized readers. File staging requires separate owner scope and verified effective access restrictions, including a restricted DACL and no reparse points on Windows. Use an owner-approved short retention deadline and verify disposal of both pairs on completion or failure. Verified disposal is required for final acceptance, even after comparison passes.

### Independent semantic binding and comparison (P1)

Define a versioned private frame in canonical compact ASCII JSON with sorted keys and one final LF. The bounded schema contains the slot, nonce, locked commit, evaluator and runner blobs, report SHA-256 and byte length, ordered splits and the six fixed slice/method results. Before general decoding enforce the 131,072-byte cap and bounds on nesting, strings and numerals. Reject duplicate keys at every depth, unknown or missing fields or records, wrong types including bool-as-int, NaN/Infinity, extra encoded objects, noncanonical encodings, truncation, stale or replayed evidence and substitutions. Check exact frozen hourly UTC identities in order and bit labels at lengths 1295/431/431, with both training classes. Require one ordered 431-bit hard-prediction vector per validation/test method. Derive supports and each TN/FP/FN/TP from labels and predictions, then require exact counts and verify accuracy and defined balanced accuracy by their count formulas. Balanced accuracy alone can be null, with reason `ONE_CLASS` exactly when a class is absent. Otherwise the reason is null.

Encode each defined unrounded score as lossless canonical binary64 hex of at most 32 characters. Require exact round-trip spelling, finite values, accuracy/balanced accuracy/Brier in [0,1] and log loss in [0,35]. Log loss and Brier rely on the reviewed same-result projection and rounding checks because hard predictions cannot reconstruct them.

Validate each original report's strict wire shape, provenance and identities against the frozen contract and trusted supervisor ledger, including pinned image/configuration and source in the ledger. Hash all original bytes including LF and verify length and SHA-256 against the frame. Also check each report support, confusion count, null/reason and six-place half-even metric string against that report's own validated evidence, using the report-format rounding rule above. Digest and length alone cannot establish semantic binding. Reject any inconsistent report or frame, including substitutions with recomputed hashes.

Independently compare two supervisor-admitted slots in predeclared order with distinct preassigned nonces and matching locked identities and pins. The comparator revalidates both pair bindings and uses only the standard library in a separate root with the comparator code and read-only admitted evidence and ledger, without evaluator modules, numerical packages, locked input or Docker authority. Keep evaluator imports exclusive to evaluate mode. Require exact ordered identities, labels, hard predictions, supports, confusion counts and null/reason states. Compare each defined unrounded metric with inclusive `abs(a-b) <= 1e-10` and zero relative tolerance, and require exact equality of the original canonical report bytes including LF. Re-encoding cannot substitute for original bytes. Matching frame hashes cannot bypass validation. Publish only sanitized outcomes, aggregate totals, maximum observed metric difference and report digest.

### One-fit and invented-fixture acceptance (P2)

Require an exact-blob static trace of the accepted evaluator showing the single candidate fit site, separate train-only scaler fit and two inference passes, a runner-owned one-dispatch test that forwards to the real evaluator, real numerical invented-fixture completion and a separately authorized unchanged rerun of all 27 accepted evaluator tests. A dispatch assertion measures dispatch only. Do not add evaluator instrumentation, production monkey-patching, profiling, runtime interception or frame introspection.

Before independent acceptance, require invented cases for CLI rejection order and statuses, original CLI/assembly canonical-byte parity with the same commit and real result, publication/no-clobber, and two fresh qualification processes. Run the literal isolated command above from an unrelated working directory with a misleading PYTHONPATH. Verify the loaded package and evaluator identities and origins and prove that mismatched staging is rejected before any package or evaluator source executes. Include maximum-size projections, one-class cases, hex round trips, exact/inside/boundary/outside tolerance, report binding and malformed, reordered, oversized, replayed and substituted evidence. Exercise archive/link/truncation/acknowledgement failures, post-publication nonzero exit, timeout, OOM state and cleanup failure. Verify both outputs are excluded on every failure and distinguish simulated OOM state from observed OOM. Measure runner and original orchestration costs on matched invented fixtures, plus maximum-size serialization, transfer, parsing and shutdown overhead, process CPU through exit, memory peaks, threads and watchdog kill-to-stop margin within the frozen limits. Verify privacy, retention and disposal. Previously accepted fixture-only evidence remains valid within its scope. No locked data or scored invocations are part of fixture acceptance.

## Presentation

Use the heading “Synthetic ML evaluation” and the disclosure “Synthetic simulation evaluation — not real market data or trading advice.” Show the fixed 1h/90D window, validation and holdout results for all three methods, class supports, split timing, method definitions and the one-class reason when present. Explain generator-specific temporal structure and the single synthetic sample. Use an always-visible compact section with no binary expander or training controls. Chart selector state changes leave the report's identity and contents stable. Unavailable state displays “Synthetic ML evaluation unavailable” and no result values. The synthetic chart, controls, System Health and existing API behavior remain independent of this section. No model is shipped or executed by the presentation process.
