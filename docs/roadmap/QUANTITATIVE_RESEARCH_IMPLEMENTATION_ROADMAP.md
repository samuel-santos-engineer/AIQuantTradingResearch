# Unified implementation roadmap

Proposed engineering plan for owner review. Controlling decisions: [architecture](../governance/QUANTITATIVE_RESEARCH_LAB_ARCHITECTURE.md). Work package identifiers below are planning aliases, not created issues. Each package requires pinned baseline, scoped changes, regression tests, independent review and GitHub evidence per AGENTS.md. No deployment or other PR merge is authorized by this document.

## Transition and Release 1.15

| Package | Dependency | Environment | Acceptance |
|---|---|---|---|
| T01 Governance | owner review | Cloud | All 29 decisions traceable; conflicting authorities explicitly superseded |
| T02 PR #480 reconciliation | T01 | Cloud | Inventory each changed file; preserve evidence and independently useful changes; no guard weakening; separate review before disposition |
| T03 read-only feasibility | T01 | Local | Synthetic immutable SQLite downloaded from GitHub, verified digest/schema, read-only queries for both instruments through authenticated API, no journal/WAL, invalid data and unauthorized requests rejected, restart with new version, measured F1 resource use |
| T04 chart recovery | T02/T03 | Local + Cloud | Selected read-only provider, correct chart records, explicit gaps and freshness, existing authentication and provenance preserved |
| T05 R2.0 authority | T01 | Cloud | Stage A frozen, Stage B shared contracts |
| T06 R2.0 reconciliation | T05 | Cloud | Existing PRs/issues classified and reviewed, no silent repurposing |

T03 is bounded, not another mount investigation. Agree resource and time limits before execution; if SQLite fails, select CSV, including addressing any common download failure. Use existing parallel lab only with separate authorization; no production or paid tier. Preserve writable implementation for qualified environments. API health is not dataset readiness.

## Release 1.16 engineering contract

| Package | Dependency | Acceptance |
|---|---|---|
| F01 contracts/reuse inventory | T01 | Inventory actual projects and reuse provider adapter, indicators, DTOs and architecture tests; freeze shared schemas and UTC semantics |
| F02 .NET Quote Fetcher | F01 | Completed previous UTC day candles, pagination/credit/retry validation, explicit gaps, duplicate/conflict rejection; no secret leakage |
| F03 .NET Research Engine | F01 | In-memory session, deterministic indicators and strategy results, exact candle echo, REST contract tests |
| F04 replay | F02/F03 | Chronological synchronized instrument batches, no future data, repeatable results, missing-data tests |
| F05 archive/recovery | F04 | Durable stage manifest, hash verification, atomic publication, retry and crash tests, no duplicates, previous dataset retained |
| F06 daily automation | F05 | Local and Actions parity, manual backfill, concurrency control, durable recovery across ephemeral runners, measured credits/runtime/storage |

Proposed REST: GET /health; POST /api/v1/research/sessions; POST /api/v1/research/sessions/{id}/candles; GET session status; POST session finalize. Freeze exact paths in F01. Candle includes instrument, interval, UTC open and close times, OHLC, nullable volume, provenance and observation identity. Process all observations for one event time before allocating shared portfolio capital. Reject invalid or conflicting duplicates; idempotent exact retry. Return explicit processed/error status, exact candle fields, strategy/version, decision/reason, indicators, orders/executions and portfolio state as applicable. Never convert error or missing observation to HOLD. Fetcher owns persistence; engine does not write archive files.

Proposed archive: data/daily/YYYY/MM/DD/quotes.csv, gaps.csv, manifest.json, experiments/{experimentId}/{resultVersion}/actions.csv, orders.csv, trades.csv, positions.csv, portfolios.csv, performance.csv, risk_events.csv. Catalog maps immutable dataset and experiment revisions. IDs link observations, actions, orders, executions and portfolios. Preserve raw inputs only in authorized durable storage; public research-data branch holds eligible artifacts only. Manifest stages fetch, validate, replay, archive, build, publish; record input/output hashes, schema, engine/config versions, status and errors. Durable intermediate location to be qualified. Daily schedule proposed 00:15 UTC, not guaranteed by Actions; validate provider limits and historical availability. Full replay reference; measure growth before incremental optimization.

## Release 1.17 engineering specification and roadmap

| Package | Dependency | Acceptance |
|---|---|---|
| P01 accounting | F01 | Golden long/short cash, signed positions, realized/unrealized P&L and equity vectors; daily continuity |
| P02 sizing/execution | P01 | Fixed notional/equity percentage, deterministic simultaneous allocation, next eligible open, pending/rejected lifecycle |
| P03 costs | P01 | Fee/slippage/borrow golden vectors, zero-cost case, no double counting |
| P04 risk | P02/P03 | Capital/collateral, exposure breaches, risk priority, insolvency and stale prices tested |
| P05 analytics | P01–P04 | Independent golden metrics, undefined values explicit, cost attribution |
| P06 benchmarks/experiments | P05/F04 | Four benchmarks, version identity, full replay and correction equivalence |
| P07 dataset builder | F05/P06/T03 | Full rebuild reference, validated relationships, immutable artifact and trusted manifest |
| P08 API/UI | P07 | Six research pages, bounded authenticated queries, no Python financial recalculation |
| P09 acceptance | F06/P08/T04 | End-to-end local and authorized F1 validation, restart, failure recovery and resource evidence |

Proposed accounting conventions to freeze before implementation: equity = cash + signed marked position values; gross = sum absolute marked positions / positive equity; net = sum signed marked positions / positive equity. Restricted short proceeds not freely spendable; proposed collateral reserve equal to current short market value from owned resources, verify ledger invariants. Fee = absolute executed notional times 0.001; buy execution price = reference open times 1.0005, sell = reference open times 0.9995; borrowing proposed simple annualized 0.05 times short marked notional times elapsed days / 365. Accrue across day boundaries, explicit stale marks. Slippage embedded in fill, separately attributed not deducted twice. No leverage at acceptance/execution; risk-reducing orders allowed when already in breach, prioritize mandatory reductions at eligible opens, account for costs. Insolvency stops discretionary orders, attempts liquidation, records residual liability. No guarantee against losses beyond capital. Exact collateral, trade matching, order expiration, gap indicator semantics, target sizing/rebalance tolerance and simultaneous allocation require golden vectors and contract review. No invented default allocation.

Metrics proposed: daily UTC equity returns, annualization 365, configurable zero risk-free default, drawdown from running peak using available synchronized valuations; report null/status for undefined ratios, document sample requirements and stale marks. Freeze formulas for Sharpe, Sortino, Calmar, profit factor, turnover, holding duration and trade matching before coding. Benchmarks independent same initial capital, eligible period and costs: cash, BTC, ETH, 50/50 BTC/ETH buy-and-hold (no periodic rebalance proposed); account for fees in sizing. Configs versioned on main. Experiment identity stable across daily appends; material config/engine changes create new experiment; recovered gaps create revised results; retain prior versions. Full replay reference from defined inception, pending orders cross UTC boundaries.

Presentation: independent trusted manifest with digest/schema/version; immutable SQLite only if T03 passes, otherwise CSV. No runtime writes to dataset, no journal/WAL, no in-place replacement. Bounded startup download and queries; retain previous validated version where feasible, distinguish stale from ready. Public Streamlit, authenticated HTTPS backend, no browser secrets. Pages Market Research, Portfolio Dashboard, Trade Explorer, Strategy Comparison, Data Explorer, Data Quality & Status. No live trading.

## Release 2.0

Stage A retains frozen aiq-synthetic-direction-v1, eight features including volume, 1h synthetic 90-day dataset, purged temporal split, Logistic Regression and original report restrictions. Preserve issues #481–489. PR #492 evaluator and #491 tests preparation passed per published review; merge prerequisites remain; #491 after #492. #494 report reader preparation passed; #493 executable harness review failed (UTC hover, report coverage, checkbox/trace consistency, negative controls, OCI validation). Correct and independently re-review. #486 certified holdout pending; use local Docker if cloud cannot enforce 1 CPU, 512 MiB, no added swap and existing CPU-time limit. #487/#488 retain local report/chart and Linux qualification; #489 separate Azure promotion superseded by consolidated acceptance after governance merge, no false historical acceptance. Existing production-trigger verification unresolved; no merge authorization.

Stage B proposed aliases ML-B01 historical adapter (F01/F04); B02 separately versioned OHLC-only model (B01); B03 causal offline prediction handoff (B02); B04 shared strategy integration (B03/P02/P04); B05 financial evaluation (B04/P05/P06); B06 report publication/UI (B05/P07/P08); B07 integrated Linux/Azure acceptance (B06/P09). Preserve original v1 features and report restrictions. Historical model excludes unavailable volume, no zero substitution. Record model/feature/config/dataset identity, training cutoff, model and prediction availability, instrument and candle identity; prohibit future information and retrospective model use. Train/validate/test temporally, purge crossing labels, fit preprocessing only on training. Version signal policy; predicted down is not automatically short. Offline Python training/inference and predictive metrics; C# authoritative financial simulation. Compare same eligible out-of-sample period and costs; predictive baselines distinct from financial benchmarks. Historical predictions require controlled artifact contract; do not publish per-row v1 predictions. No Azure training or additional persistent ML service. Adapt immutable reader to trusted independently published reports; checksum alone is not authenticity.

## Sequencing and limitations

After governance acceptance, T02/T03/F01 and independent Stage A corrections may run in parallel. F02/F03/P01 follow shared contracts; integrate only after upstream acceptance. Stage B adapter design can begin after contracts freeze; final integration waits for 1.17. Local Azure qualification separate from cloud implementation. Source-level reuse inventory, exact schema/formulas, resource budgets, provider capacity, durable restricted archive location and production trigger verification remain open engineering tasks. No issue/milestone changes, code, deployment configuration or Azure operations in this PR.
