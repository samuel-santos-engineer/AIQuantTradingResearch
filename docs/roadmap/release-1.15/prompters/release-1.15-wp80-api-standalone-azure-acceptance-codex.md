# Codex execution prompt — Release 1.15 WP80: Research API standalone Azure acceptance

## Decision and objective

The owner approved a three-stage sequence: **WP80 Research API standalone**, **WP81 Streamlit UI standalone**, then **WP82 Azure API/UI integration and browser acceptance**. Execute **WP80 only** now. Preserve existing container ports (API **52731**, UI **8501**); Azure public HTTPS is **443**. Do **not** change containers to ports 80/443, and do not mistake historical HTTP **403** for a port number.

Establish whether the already-configured accepted Research API image starts and remains running in the existing Azure staging App Service, whether the process binds `0.0.0.0:52731`, whether Azure routes to that port, and whether anonymous `GET /health` returns HTTP 200 and `Alive`. Only after health succeeds, perform the narrow authenticated BTC/USD and ETH/USD snapshot acceptance using the retained service key without exposing credentials or private data. Distinguish a successful API runtime from available cloud historical data.

## Repository and branch safety

Repository: `samuel-santos-engineer/AIQuantTradingResearch`. Fetch current `origin/main` and confirm merged PR #477 commit `632e636b9c39c94130aa1b58336f13a6d15471a2` is an ancestor. **PR #478 (WP79) remains open and unmerged**; read its latest evidence before proceeding, but do not overwrite or rewrite its branch or historical records. Start a fresh WP80 branch from current `origin/main`, preserving unrelated local edits/untracked prompts; do not assume #478 is merged. Keep WP80 evidence in a new `docs/roadmap/release-1.15/RELEASE_1.15_WP80_API_STANDALONE_ACCEPTANCE.md` (or an established matching naming convention). Open a separate PR against main, leave open/unmerged for review. No unrelated files or speculative refactoring.

## Fixed Azure target — staging only

- Subscription: `7f5eabb5-80f5-4369-88be-b14a6de763f1`
- Resource group: `rg-aiq-r112-wp05-wus2-7f5eabb5`
- Shared West US 2 Linux F1 plan: `asp-aiq-r112-wp05-wus2-7f5eabb5`
- Research API staging app: `aiqr115researchstagingwus27f5eabb5`
- API HTTPS URL: `https://aiqr115researchstagingwus27f5eabb5.azurewebsites.net`
- Accepted immutable API Linux/amd64 child: `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3`
- UI staging app (do not probe or change in WP80): `aiqr112wp05wus27f5eabb5`
- Production `aiqr112wp035ec325382770`: **do not access or mutate**.

Preserve the accepted API/UI images, empty Azure startup-command contract, existing app settings, secret `AIQ_RESEARCH_API_KEY`, HTTPS-only, TLS, identity, plan, storage, and networking. WP77 privately established the same key on both apps. Do not print, persist, rotate, re-read unnecessarily, or pass secrets on command lines.

## Historical evidence to preserve (not infer away)

- WP78: configured images confirmed; running-image identities unknown; API and UI passed DNS/TCP/TLS but timed out waiting for HTTP headers under short bounds.
- WP79 PR #478: API previously reported `QuotaExceeded` with stop requests **39/15**, then a later successful quota observation **0/15**. A subsequent API ARM GET failed with `ConnectionError` before any site-state response. One later API startup detector returned HTTP 200 but lacked a qualified timestamped main-container/image binding. Most recent one-shot API `/health` passed DNS/TCP/TLS and timed out awaiting headers after **20 seconds**. Historical HTTP 403 remains unexplained; it was not reproduced in that probe.
- None of these facts proves the container process is healthy, unhealthy, running the accepted digest, or listening on the configured port. Do not recheck quota by default, loop on health, or attribute old timeouts to any specific cause without evidence.

## Execution order — read-only first, strictly bounded

1. **Offline source and configuration contract review.** Identify the actual API Docker entrypoint, ASP.NET binding environment (`ASPNETCORE_URLS` or equivalent), expected `0.0.0.0:52731`, and the anonymous `/health` route returning `Alive`. Review WP79 and any existing diagnostic helpers. Reuse the smallest existing helper rather than creating a generic framework.
2. **One exact staging API configuration projection.** Read only necessary non-secret ARM fields for `linuxFxVersion`/image, startup command, container routing (`WEBSITES_PORT` or the applicable App Service setting), site state and plan. Do not dump the app-settings collection; if port configuration requires a settings read, implement a fixed-field projection that exposes only whether the port equals `52731` and no other values. Be clear whether a value is configured, source-expected, or runtime-observed. A configured port is **not** proof that the process is listening.
3. **One targeted platform startup/container diagnostic.** Use the existing Azure detector or the narrowest supported container startup/termination evidence source. Use a fixed short time window, exact app identity, one request per approved source, sanitized fixed-field projection, bounded worker execution, and no broad log dump. Seek qualified evidence for startup success/failure, image-pull outcome, main process exit/restart, timestamps, listener/port readiness, and exact accepted digest binding. If a source does not expose those fields, mark them UNKNOWN rather than inventing a witness. Avoid repeating the previously uninformative detector unchanged.
4. **Classify and stop on a hard blocker.** If fresh platform evidence shows `QuotaExceeded`, transport failure, denied diagnostic access, container crash, pull error, or a confirmed port mismatch, record the exact observed classification and stop further dependent live tests. Do not automatically mutate/restart/scale/redeploy or repeat quota/usages checks. If a specific port mismatch is found, propose the smallest correction for owner review, but do not perform it without separate authorization.
5. **At most one bounded anonymous API health observation**, only if startup and routing evidence do not show a hard blocker and the request is likely to add information. Use a cold-start-aware but finite deadline, TLS verification, one GET to `/health`, no redirects/fallback/retry/polling; capture only sanitized status, timing and exact expected `Alive` match. A header timeout remains a failure, not an HTTP 403/500. If the earlier 20-second probe already makes an unchanged request non-informative, skip it and explain why.
6. **Only after HTTP 200 + `Alive`:** run minimal authenticated BTC/USD and ETH/USD snapshot checks through existing supported API routes. Use the retained key from an existing secure local source without disclosing it or writing it to disk, argv, PR or logs. Validate HTTP/auth result, instrument identifiers, candle timestamps and schema, and distinguish no cloud data from transport/auth failures. Never import, acquire or expose private dataset contents. If the secure key is not available, mark auth checks NOT_RUN and state the prerequisite without requesting the key in chat.
7. **Offline validation and evidence.** Run focused relevant tests and safe formatting/diff checks. No full regression suite unless changes justify it. Report precise counts, operations, timestamps/timezone, timeouts, cleanup, classifications, and what remains unverified. Do not claim runtime acceptance from offline tests.

## Stop conditions and non-goals

- **No Azure mutations** without a separate explicit owner approval grounded in a demonstrated cause. No image rebuild/push/PATCH, key/settings save, restart, scale, port switch, logging configuration changes, ingress/auth/security weakening, quota polling, provider calls, database import, or production access.
- No UI probes or cross-app/browser tests in WP80; those belong to WP81 and WP82.
- One-shot bounded reads only; on any failure, stop rather than silently retrying. Never print full ARM responses, raw logs, tokens, environment variables, container secrets or private candles.
- Do not claim an exact running-image digest from configured `linuxFxVersion` alone.

## Acceptance and deliverables

Record independent evidence for: (a) API configured image, (b) actual running-image identity (VERIFIED/UNVERIFIED), (c) Azure container port routing, (d) actual listener evidence, (e) startup lifecycle, (f) API `/health` HTTP 200 `Alive` (PASS/FAIL/NOT_RUN), and (g) authenticated BTC and ETH snapshots (PASS/FAIL/NOT_RUN, with cloud data availability separately classified). Explicitly maintain `PUBLIC_RUNTIME_VERIFIED=false` and `liveAttemptReady=false` until end-to-end Azure acceptance in WP82; WP80 API-only success must not imply UI or release success.

Create one documentation/evidence PR with the smallest necessary focused code/tests only if essential for safe projections. Keep the PR open and unmerged. In the final Codex response include PR link, base/head commits, changed files, live-operation inventory, test results, a concise evidence table, the first confirmed blocker (if any), and the specific next action. Do not create WP81/WP82 PRs in this run.
