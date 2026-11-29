# Unified quantitative research laboratory architecture

Status: proposed repository authority for owner review; effective only after approval and merge. Baseline: 8edca03ed57c970d33d840f47ff2b2c130da089f. Owner approved the following decisions in the architectural interview and subsequent roadmap reconciliation. This document does not authorize deployment, merge of other PRs, or relaxation of security controls.

## Decision register (29 approved decisions)

1. Research Engine state is in memory; Quote Fetcher owns orchestration and durable outputs.
2. Configurable historical context; start with full chronological replay from defined inception. Later checkpoints or bounded warmup must reproduce reference results.
3. Complete portfolio simulation in Phase 1: cash, positions, orders, executions, costs, P&L, valuation and risk/performance; no brokerage.
4. Multiple independent strategies and portfolios; shared market observations, independent capital and accounting; BTC/USD and ETH/USD.
5. Continue with explicitly recorded missing observations; never fabricate candles or interpret absence as HOLD. Record stale valuation and defer unavailable execution; corrections produce revised results.
6. Stage-level recovery with durable manifests, validated artifact hashes, configuration and run identity; recover without duplicate publication; retain last validated dataset.
7. Separate CSV files by responsibility. Quote Fetcher and Research Engine are C#/.NET and communicate via REST. Each action response and action CSV includes all exact candle fields used for the decision, including nullable volume.
8. Dedicated research-data branch in the current repository for eligible archives, never merged into main. Public branch is not a confidentiality boundary; preserve existing provider/provenance/transformation restrictions; no secrets or restricted raw data in public Git.
9. GitHub Actions daily historical execution with local development support; retrieve previous UTC day's completed one-minute observations, replay chronologically; manual backfill/retry. Exact schedule and capacity to be validated.
10. Hybrid presentation snapshot generation, starting with full rebuilds; incremental only after equivalence and measured need.
11. Download versioned presentation dataset from GitHub at application startup; verify identity, integrity and schema before readiness; no in-place modification.
12. Complete read-only research laboratory: market research, portfolio dashboard, trade explorer, strategy comparison, data explorer, data quality/status. No on-demand trading or mutable user state.
13. Public laboratory without user login; authenticated backend API, server-side credentials, HTTPS and bounded requests.
14. Controlled transition: test read-only SQLite on Azure F1 early; if bounded feasibility fails, abandon SQLite for Azure presentation and use plain CSV. Existing writable storage guards remain unchanged. No claim of writable acceptance.
15. Shared Research Engine for future real-time research; implement historical execution first. Phase 2 real-time deferred.
16. Long and short positions without leveraged exposure: gross exposure limited to 100% equity at acceptance/execution; market movement can breach limit; risk-reducing actions remain possible. Shorting is simulated, not verified borrow availability.
17. Shared capital within each independent strategy portfolio, configurable initial USD 10,000; no daily reset.
18. Extensible position sizing starting with fixed notional and equity percentage.
19. Extensible execution starting with next eligible candle open market orders, adverse slippage, revalidation and explicit pending/rejected states; no same-close fill assumption.
20. Extensible fixed cost model: default fee 0.10% per execution, adverse slippage 0.05%, annualized short borrowing 5.00%, configurable; no double-counting slippage.
21. Extensible mandatory risk controls: capital/collateral validation, gross exposure monitoring, mandatory reductions, risk order priority, insolvency handling and risk event recording.
22. Extensible performance analytics: standard returns, P&L, drawdown, volatility, exposure, Sharpe/Sortino/Calmar, trade and cost metrics, quality indicators. Benchmarks USD cash, BTC buy-and-hold, ETH buy-and-hold, 50/50 BTC/ETH buy-and-hold.
23. Versioned experiments with continuous daily execution. Unchanged configurations continue portfolio; material algorithm/configuration changes create independent experiments with full historical replay; preserve prior results and distinguish daily run, dataset revision and experiment identity.
24. Release 2.0 Stage A preserves frozen synthetic ML experiment and its existing evaluation protocol.
25. Release 2.0 Stage B integrates historical ML research.
26. Separately versioned OHLC-only historical ML experiment; no fabricated volume or silent change to synthetic v1.
27. Offline Python prediction handoff to C# Research Engine; causal availability timestamps and model identity; no additional persistent ML service initially.
28. Reuse Release 1.17 portfolio simulation, risk and financial performance for ML strategies; predictive metrics remain separate.
29. Consolidate Azure deployment acceptance around unified presentation; preserve local synthetic Linux qualification.

## Release boundaries

1.15: recover historical chart through independent read-only presentation. 1.16: acquisition, replay, archive and publication foundation. 1.17: full quantitative portfolio laboratory. Together these deliver historical Phase 1. 2.0 Stage A may proceed independently within existing authority; Stage B must use shared 1.16/1.17 contracts. No separate portfolio simulator or authoritative Python financial analytics. Future real-time Phase 2 is not authorized here.

## Authority and preservation

Upon merge, this authority supersedes conflicting forward-looking requirements for continuous Azure ingestion, mandatory writable Azure SQLite, sole SQLite authoritative archive, fixed 1,000-candle retention, coupled supervised research/presentation runtime, loopback-only presentation API and two-minute freshness. Historical evidence and frozen synthetic experiment remain unchanged. Docker-first deployment qualification, existing dual-process support, authentication, provenance, transformation, architecture tests and AGENTS.md GitHub evidence protocol remain effective. No writable guard bypass; no production operations. Existing PR #480 stays open until scoped reconciliation; no acceptance inferred from diagnostic HTTP 200. Release 2.0 existing preparation PRs remain subject to their merge prerequisites.

See [implementation roadmap](../roadmap/QUANTITATIVE_RESEARCH_IMPLEMENTATION_ROADMAP.md) for proposed engineering conventions and acceptance. Public archive eligibility and durable restricted input storage must be resolved before publishing restricted observations; this is not a new provider licensing milestone.
