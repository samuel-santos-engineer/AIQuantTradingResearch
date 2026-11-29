# Unified quantitative research laboratory architecture

Status: proposed repository authority for owner review; effective only after approval and merge. Original baseline: `8edca03ed57c970d33d840f47ff2b2c130da089f`. Reconciled against main `09ce02624bfcfd1bb5f8ba9e316eb310874897dd`. The owner-approved decisions below are carried forward verbatim from the architectural interview and roadmap reconciliation recorded by this PR. This document does not authorize deployment, merge of other PRs, or relaxation of security controls.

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

The [Docker-first two-container amendment](DOCKER_FIRST_LINUX_RELEASE_POLICY.md#release-115-two-container-amendment--2026-10-23) and the [public-scope deployment-topology amendment](SYNTHETIC_PUBLIC_PRODUCT_SCOPE.md#release-115-deployment-topology-amendment--2026-10-23) govern Release 1.15. Preserve two independently deployed non-root immutable Linux/amd64 images per environment, qualified as an interoperating pair with separate digests, provenance, exact compatibility evidence and coordinated rollback for incompatible revisions. Each deployment and environment qualification needs separate authority. Docker-first Linux acceptance and separately authorized dual-process development support continue. The old single-image supervisor and loopback-only cross-role deployment design is superseded by the October amendments.

The deployed Release 1.15 research role owns ingestion, private state, transformation and the authenticated snapshot/status service. The independent presentation role consumes only bounded transformed results over HTTPS with service authentication. Keep D3 numerical and D4 snapshot semantics and D5 transformation, provenance and key-rotation obligations. Verify least-privilege authorization, unauthorized request rejection, deadlines and truthful disconnected behavior. The UI and browsers receive no raw candles or exact echoes, private SQLite/CSV/checkpoints, provider credentials, transformation keys or research administration. Treat Web App hostnames as network endpoints requiring approved ingress controls.

Release 1.15 read-only recovery is a transition within that pair. T04 first qualifies a versioned transformed export prepared on the trusted research side under scoped Release 1.15 authority. Its research image uses the export in a read-only provider; its presentation image continues to use the authenticated API. A synthetic feasibility fixture establishes only T03 mechanics. Release 1.16's offline Fetcher takes over scheduled acquisition, durable archive and orchestration. Its private, in-memory Research Engine takes over deterministic indicators and research processing, including exact observation echoes strictly inside the private trust boundary. Release 1.17 P07 takes over building the approved transformed presentation projection. Its trusted startup artifact is a separate release derivative from any research SQLite store. P08 reuses the separately qualified presentation and bounded authenticated serving roles. Any later relocation or retirement of a deployed role requires explicit topology disposition, compatibility evidence and rollback. The roadmap replaces continuous Azure ingestion, required writable Azure serving storage, SQLite as the authoritative archive, fixed 1,000-candle retention and the two-minute freshness target for the new offline-backed path after qualification. Preserve truthful gap and freshness reporting.

G-B0–G-B7 and all dataset, provenance, transformation and security gates remain in force. Public activation stays NO-GO, advanced WP07 stays ON HOLD and `PUBLIC_RUNTIME_VERIFIED=False` remains effective pending separate authorization and independently verified qualification. Preserve existing unavailable public API behavior and Release 1.14 history. Public Git and Data Explorer are limited to approved eligible artifacts and transformed projections. Keep private inputs and exact outputs under durable restricted ownership. Apply the publication and replay gates in F05/F06 without adding a provider-licensing implementation milestone.

[#480 merged](https://github.com/samuel-santos-engineer/AIQuantTradingResearch/pull/480) into the reconciled baseline. Its [original-site WP09 exception](../roadmap/release-1.15/RELEASE_1.15_WP01_ENGINEERING_CONTRACT.md#wp09-narrow-exception-non-durable-existing-f1-staging-research) remains effective within its exact scope. The parallel-lab disjoint-mount proposal remains inactive. Local TLS, immutable image and diagnostic evidence may inform T04; the original-site G4 staging failure and rollback leave runtime acceptance unresolved. The [roadmap](../roadmap/QUANTITATIVE_RESEARCH_IMPLEMENTATION_ROADMAP.md) records the evidence and the remaining gates.

The synthetic-only Release 2.0 definition continues to govern Stage A and the current milestone. The historical work in decisions 25–29 is a proposed Stage B extension pending explicit owner disposition of milestone scope, phases and #489. The frozen evaluation protocol and existing issue-specific authority govern Stage A. A local Linux acceptance is distinct from development promotion and milestone closeout.
