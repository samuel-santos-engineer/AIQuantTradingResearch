# Release 1.15 — WP79 Codex execution prompt

## Starting point and objective

Resume from `origin/main` after squash merge of PR #477, commit `632e636b9c39c94130aa1b58336f13a6d15471a2`. PR #477's WP78 evidence is authoritative; do not rewrite it. Establish why the **already-configured** Azure staging API and Streamlit UI are not reliably serving HTTP, then progress toward authentic BTC/USD and ETH/USD browser acceptance when prerequisites actually pass.

This is an **execution and evidence** task, not a planning-only exercise. Use the existing local Codex/Azure authenticated environment and repository tooling. Create a clean follow-on branch and open a PR for findings and any narrowly justified fixes; leave the PR unmerged for owner review. Preserve unrelated local work and historical evidence.

## Known facts (do not repeat completed work)

- Azure subscription: `7f5eabb5-80f5-4369-88be-b14a6de763f1`; resource group: `rg-aiq-r112-wp05-wus2-7f5eabb5`; shared West US 2 Linux F1 plan `asp-aiq-r112-wp05-wus2-7f5eabb5`.
- API staging app: `aiqr115researchstagingwus27f5eabb5`, expected application port `52731`, accepted immutable image `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3`.
- UI staging app: `aiqr112wp05wus27f5eabb5`, expected port `8501`, accepted immutable image `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:6b59d2052fdd99d77aae248aa159a0cadba740a91094fbeb0872935a96877dde`.
- Both images and empty startup commands were confirmed configured by WP78. WP77 privately confirmed `AIQ_RESEARCH_API_KEY` on both apps matches; do not reread or expose the key unless a concrete finding requires a private equality-only check.
- WP78: API `/health` and UI `/_stcore/health` each passed DNS/TCP/TLS, but timed out waiting for HTTP response headers under a ~3-second header bound. Neither endpoint returned an HTTP status in WP78. An earlier API `/health` request returned HTTP 403; its origin remains unknown. Do not equate these separate observations.
- Existing `LinuxRunningContainersPerHost` detector queries returned structured datasets for both apps, but did not establish an exact main-container-to-accepted-child digest binding. Running-image identities are unverified.
- No accepted Azure BTC/ETH data, authenticated snapshots, or browser chart verification has yet been established. Runtime flags remain false.
- PR #477 merged evidence-only; 20 existing WP75/WP77 offline tests passed. No Azure changes occurred in WP78.

## Execution sequence

1. **Reconcile current main and scope.** Read WP78 evidence at `docs/roadmap/release-1.15/RELEASE_1.15_WP78_RUNTIME_ACCEPTANCE.md`, WP77 evidence, existing runbooks, application startup/health implementation and the existing detector schema. Confirm exact staging targets. Do not touch production `aiqr112wp035ec325382770`.
2. **Interpret existing startup evidence first.** Determine whether the previously returned detector's supported, nonsecret fields can distinguish container launch, restart, termination, main-container image identity, readiness, and time range. If fresh evidence is necessary, perform only a small, bounded, read-only set of exact staging-target diagnostic requests. Prefer a fixed-field projection of existing container/startup events or platform logs with redaction over broad raw log dumps. Report what was actually observed, and what cannot be inferred. Never print secrets, environment variables, authorization headers, raw settings, tokens, or sensitive log bodies.
3. **Diagnose serving path.** Check evidence for startup command/entrypoint, host binding, API port `52731`, UI port `8501`, container exit/restart or pull errors, and any Azure ingress-to-container routing mismatch. Treat configured image digest as different from running-image proof. Use source inspection to establish expected `/health` behavior (anonymous API `200 Alive`) and Streamlit health semantics. Do not attribute historical 403 to API auth without evidence.
4. **One bounded cold-start-aware health observation.** If startup evidence shows no concrete unsafe condition, perform a deliberately bounded health check for each exact staging URL with a longer HTTP-header allowance than WP78 (e.g. up to 20 seconds), TLS validation enabled, no credentials, redirects, proxy, retries, or indefinite polling. Record stage, elapsed time, HTTP status and sanitized response classification. Distinguish DNS/connect/TLS/header/body failure. Avoid quota-exhausting repeated probes; stop on an observed hard quota state.
5. **Advance acceptance only on genuine success.** If API `/health` returns `200 Alive`, use the existing private key channel (never echo the key) to test authenticated BTC/USD and ETH/USD snapshot endpoints and validate authentic candle data/provenance and timestamps. If UI `/_stcore/health` succeeds, perform real browser acceptance of BTC→ETH→BTC chart, candles, SMA, UTC axis, C# indicators, volume-unavailable semantics, zoom/pan and return-to-live. Confirm the UI actually reaches the staging API. If the cloud private candle dataset is absent, document the observed condition and propose a secure supported transfer/initialization path; do not invent an import endpoint or claim success.
6. **If blocked, diagnose precisely and stop.** Document the narrowest supported root cause or bounded unknown. If an actual code or configuration defect is demonstrated, prepare a minimal corrective change and offline tests; do not silently mutate Azure, replace images, relax TLS/auth/access restrictions, rotate keys, change plan, or restart apps. Any live corrective mutation beyond this diagnostic scope requires explicit owner approval. No speculative diagnostic work-package proliferation.
7. **Record and publish evidence.** Create a new dated WP79 evidence document in `docs/roadmap/release-1.15/` (or append to a WP79-specific document), with exact requests/operation counts, timeouts, sanitized results, source-backed diagnosis, offline tests, and remaining blockers. Open a new PR based on the current merged `main`; leave it open/unmerged. Preserve historical evidence and avoid conflicts with unrelated PRs.

## Constraints and acceptance accounting

- **Do not repeat quota/plan-usages or logging-configuration checks** without a newly observed concrete blocker requiring them. No Docker rebuild/push, provider acquisition, production actions, secret output, arbitrary resource enumeration, plan changes, or automatic retry loops.
- Preserve Docker-first/dual-process deployment, accepted SHA256 image references, HTTPS-only, startup commands, app settings, TLS, keys, slot flags, storage, and rollback capability.
- Distinguish **configured**, **running image verified**, **health accepted**, **authenticated snapshots accepted**, and **browser accepted**. Only mark a flag true when supported by direct evidence. Keep `PUBLIC_RUNTIME_VERIFIED=False` and `liveAttemptReady=false` until actual complete Azure browser acceptance.
- If both apps are healthy and full chart acceptance passes, record the precise evidence. Otherwise finish with a concise blocker report and the single most useful next action.

## Codex deliverable

Return the new PR URL, base/head commit, exact changed paths, tests, sanitized Azure operation inventory, current status of both apps, whether runtime identity was verified, health statuses, BTC/ETH and browser acceptance status, and any concrete next approval needed. Do not merge the PR.
