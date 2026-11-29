# Codex execution prompt — Release 1.15 WP80: API 503 startup and routing diagnosis

You are working in `samuel-santos-engineer/AIQuantTradingResearch`. Continue **WP80 Research API standalone Azure acceptance**, not WP81/WP82. The latest observed API `/health` returned **HTTP 503 `text/html` after 21.888 seconds**, with verified TLS, at **2026-11-21 22:27 America/Sao_Paulo**. Azure site state was **Running**, but no `Alive` response. One request, no retry or Azure mutation. Treat HTTP 503 origin and root cause as **unconfirmed**. `PUBLIC_RUNTIME_VERIFIED=False`, `liveAttemptReady=false`.

## Objective

Determine, with the smallest bounded read-only evidence, whether the accepted Research API container starts and stays alive, listens on the expected port, and is reachable through Azure App Service ingress. Diagnose **why the externally reachable endpoint returns 503**; do not assume it is a port problem, image defect, quota condition, or application exception without supporting evidence.

## Immutable scope

- Azure subscription: `7f5eabb5-80f5-4369-88be-b14a6de763f1`.
- Resource group: `rg-aiq-r112-wp05-wus2-7f5eabb5`.
- Staging API app: `aiqr115researchstagingwus27f5eabb5` (`https://aiqr115researchstagingwus27f5eabb5.azurewebsites.net/health`).
- Expected API image: `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3` (accepted Linux/amd64 child, **configured identity is not proof of running identity**).
- Expected API listener: `0.0.0.0:52731`; public Azure HTTPS ingress is `:443`, not container port 443. Preserve the existing port and empty startup command.
- Staging UI app: `aiqr112wp05wus27f5eabb5`, expected UI port 8501 and accepted child `sha256:6b59d2052fdd99d77aae248aa159a0cadba740a91094fbeb0872935a96877dde`. **Do not change or probe UI in this WP80 continuation.**
- Production `aiqr112wp035ec325382770` is out of scope.
- Existing shared API/UI key and all other secrets, storage, HTTPS/TLS, image settings, plan, startup and app configuration must remain untouched.

## Execution order

1. **Reconcile repository and evidence:** Inspect latest `main`, existing WP79 evidence in PR #478 and any WP80 branch/PR/evidence. Preserve owner changes. Continue an existing WP80 PR if one exists; do not invent a PR number or overwrite history. Identify the exact source route and startup/listener contract offline. Do not merge unrelated PRs.
2. **Check effective port routing without changing it:** Read only the minimum necessary sanitized Azure site/config fields for this API app to establish the effective container port (`WEBSITES_PORT` or applicable App Service setting) and startup configuration. Avoid dumping the full app-settings collection, connection strings or credentials. State explicitly whether the expected 52731 matches the effective routing setting, or whether evidence is insufficient. Do not infer runtime listening from source or settings.
3. **Obtain bounded platform startup/lifecycle evidence:** Prefer a narrow, timestamped API-specific platform container startup/termination record, existing log stream/diagnostic source, or detector that can actually distinguish container start, pull failure, main-process exit, restart and readiness failure. First inspect available schema/capabilities offline where possible. Use at most one read per selected source, fixed recent time window and strict owned time/output caps. Extract only allowlisted fields (event UTC timestamp, event type/severity, container role, exit code if available, image digest if present, startup/port error category); redact IDs, hosts, addresses, tokens, raw environment, private settings, full logs and response bodies. If only a generic `LinuxRunningContainersPerHost` table is available, do not repeat a query that cannot establish a fresh main-container/image binding unless the projection demonstrably improves the evidence. A zero event count is **not** proof of healthy startup.
4. **Correlate layers:** Distinguish Azure site `Running` from a running container, an active process/listener, successful ingress routing, and application health. Verify the process bind to `0.0.0.0:52731` only if an existing safe runtime diagnostic actually exposes it; otherwise mark **UNVERIFIED**. Treat prior 403, HTTP-header timeouts and latest 503 as distinct observations. If 503 provenance cannot be established from sanitized response/platform evidence, report it as unknown.
5. **Stop on evidence:** If platform diagnostics indicate a concrete cause (e.g. container exit, startup timeout, wrong port), record exact sanitized evidence and propose the smallest correction for owner review. **Do not apply a fix** in this diagnostic pass. If a transport error, quota hard block or unavailable diagnostic source occurs, stop without retries or speculative classification. Do not repeat `/health` or query plan quota/usage unless a genuinely new hard quota signal makes a single classification essential; never poll.
6. **Optional acceptance only after clear readiness evidence:** Do not run authenticated snapshots or browser checks during this diagnostic. The next distinct acceptance pass should require API HTTP 200 `Alive`, then private BTC/ETH snapshots. Do not mark any runtime flags true from configuration or detector rows alone.

## Safety and budget

- Read-only Azure management/diagnostic operations only. No restart, redeploy, image build/push, container-port edit, settings PUT/PATCH, logging configuration change, quota/scale operation, ingress/security change, credential readback or rotation, provider/import/data operation, Docker registry operation, or production access.
- No periodic monitoring, blind retries, multiple fallback queries, or broad log dumps. Keep each request bounded (e.g. <=15s owned worker for ARM/diagnostic reads) and capture only sanitized projections. Never print secrets or raw Azure responses to terminal, PR, artifacts or subprocess argv.
- Maintain exact accepted images and the previously verified equal service key. Existing F1 stop-request quota history is not proof of current state.

## Deliverable

Update the existing WP80 evidence/PR if present; otherwise create a narrowly scoped WP80 diagnostic evidence file and **open a PR for review, leave unmerged**. Include: exact branch/base and changed files; timestamped inventory of each attempted request and duration; sanitized routing/startup findings with explicit evidence limits; whether main container image identity, process liveness, listener and ingress were verified; root-cause classification (`CONFIRMED` / `HYPOTHESIS` / `UNKNOWN`); test commands/results actually run; zero-mutation attestation; and the single next smallest action. Preserve previous WP79/WP80 findings. Do not claim success unless observed.

End with `API_HEALTH_ACCEPTED=false`, `PUBLIC_RUNTIME_VERIFIED=False`, `liveAttemptReady=false` unless genuinely new acceptance evidence supports a change. The goal is to identify a defensible correction, **not** to perform another health retry or make speculative changes.
