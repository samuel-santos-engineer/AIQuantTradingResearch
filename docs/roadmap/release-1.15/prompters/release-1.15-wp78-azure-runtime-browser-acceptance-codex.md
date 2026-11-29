# Codex execution prompt — Release 1.15 WP78: Azure staging runtime and browser acceptance

## Starting point and authority

Work in `samuel-santos-engineer/AIQuantTradingResearch`. Start from freshly fetched `main` containing squash-merged PR #476, merge commit `ab051b154a3485b3ab6ac40ee914daba4dbc9985`. Read the current Release 1.15 governance, WP75/WP76/WP77 evidence and the merged WP77 helper before operating. Do not overwrite local owner edits. Use a clean isolated branch for WP78 evidence and any narrowly justified fixes; open a PR for owner review, **do not merge it**.

**Goal:** verify the actual Azure staging runtime and browser behavior of the already-configured accepted API and WP61 UI images. Both images are configured; do **not** rebuild, republish, repatch or reconfigure either image as a prerequisite to testing. The UI `AIQ_RESEARCH_API_KEY` was privately set and read back equal to the API retained key in PR #476. Do not request, print, hash, log, persist, rotate, or transfer the key via chat, CLI arguments, source or evidence.

## Fixed targets and known facts

- Subscription: `7f5eabb5-80f5-4369-88be-b14a6de763f1`
- Resource group: `rg-aiq-r112-wp05-wus2-7f5eabb5`
- Shared plan: `asp-aiq-r112-wp05-wus2-7f5eabb5` (Linux F1, West US 2)
- Staging API app: `aiqr115researchstagingwus27f5eabb5`, port `52731`, `https://aiqr115researchstagingwus27f5eabb5.azurewebsites.net`
- Staging UI app: `aiqr112wp05wus27f5eabb5`, port `8501`, `https://aiqr112wp05wus27f5eabb5.azurewebsites.net`
- Accepted API Linux/amd64 child: `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3`
- Accepted WP61 UI Linux/amd64 child: `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:6b59d2052fdd99d77aae248aa159a0cadba740a91094fbeb0872935a96877dde`
- Both configured with empty startup. PR #476 proved UI image readback and private equal-key setting readback, but **did not prove running image identity or runtime health**.
- Earlier API anonymous `/health` probe passed DNS/TCP/TLS but returned **HTTP 403**, origin undetermined. Do not presume it was an API-key mismatch or automatically disable auth/ingress restrictions.
- Cloud BTC/ETH private candle dataset availability is **unverified**. Local data is not proof of cloud data.
- Production app `aiqr112wp035ec325382770` is **out of scope**.

## Execution sequence

1. **Read-only runtime identity and readiness.** Confirm exact staging targets and current configured digests/startup using minimal bounded reads only if needed; avoid repeating the complete WP77 configuration audit. Establish whether each app is actually serving the accepted child image using reliable Azure runtime/container evidence, distinguishing configured digest from running digest. Do not invent a runtime identity if Azure exposes only configuration. Respect Linux F1 availability and avoid unbounded polling, restarts, or quota-intensive diagnostics.

2. **API health and HTTP 403 classification.** Perform one bounded, TLS-validating GET to the exact staging API `/health` with status, stage, and sanitized nonsecret response classification. If 403 persists, inspect only relevant **read-only** App Service ingress/auth/access restriction metadata and application `/health` middleware/routing code to determine whether the denial is platform-generated or app-generated. Protect raw headers, response bodies and sensitive configuration. Use one focused follow-up request only when it materially distinguishes a documented hypothesis; no blind retry loop. Do not disable security, modify access rules, or mutate API settings without a concrete diagnosis and separate narrowly scoped approval. If blocked, record precise evidence and stop dependent authenticated acceptance rather than claiming success.

3. **Authenticated BTC/USD and ETH/USD data acceptance.** Once API health is accepted, use the established approved private authentication channel to verify real API snapshot responses for BTC/USD and ETH/USD. Never put the retained key in URLs, command-line arguments, GitHub, logs or the prompt. Validate genuine historical candle timestamps/UTC ordering and required chart data fields; distinguish unavailable volume from fabricated zero volume. If private cloud dataset is absent, report the exact missing-state blocker and the least-privilege data initialization path; do not create a public import endpoint or transfer data without explicit authorization.

4. **UI startup and browser acceptance.** Verify the staging UI `/_stcore/health` and use a real browser against the actual HTTPS UI URL. Confirm authenticated chart loads BTC, switches to ETH and back to BTC; genuine historical candles, UTC axis, SMA, C# indicators, volume-unavailable behavior, zoom/pan and return-to-live as specified in Release 1.15. Record sanitized actual UI observations and failures. Do not call a healthy Streamlit endpoint alone browser acceptance.

5. **Evidence and PR.** Append or create focused WP78 evidence in `docs/roadmap/release-1.15/` including UTC times, exact endpoints (no secrets), request counts, observed HTTP statuses, actual running-image evidence versus configured-image evidence, data and browser outcomes, blockers and no-mutation statement. Preserve historical evidence; do not rewrite prior failures. Run applicable existing offline tests and targeted new tests only if code changes are justified. Check UTF-8/LF, `git diff --check`, and scope. Open a new PR from updated main for owner review, leave open/unmerged, report PR link and exact flags.

## Constraints and acceptance flags

- **No deployment/configuration mutation by default**: no image patch, restart, plan change, production access, TLS/auth weakening, secret rotation, provider calls or speculative new diagnostic work packages. If a real runtime defect requires a change, stop with evidence and propose the smallest specific fix for owner approval.
- Do not repeat previously completed quota verification or UI logging reads unless a fresh, concrete quota/logging failure makes one essential; no periodic polling.
- Use bounded requests, exact targets, no redirects to unexpected hosts, no retries by default, no raw secret-bearing outputs. Keep Docker-first/dual-process policy and existing ports, auth, TLS and settings intact.
- `UI_IMAGE_CONFIGURED=true` and `SAME_KEY_PRESENT=true` are already supported by PR #476. Do **not** automatically set `UI_RUNNING_IMAGE_VERIFIED`, `API_HEALTH_ACCEPTED`, `BTC_ETH_BROWSER_ACCEPTED`, `PUBLIC_RUNTIME_VERIFIED`, or `liveAttemptReady` true. Set each only on direct successful evidence; explicitly mark unverified/not run on blockers.
- A previous HTTP 403 is a failure of API health acceptance, not evidence that the deployed image is wrong.

## Return to owner

Provide a concise table of API/UI configured versus running identity, API health, authenticated BTC/ETH snapshots, UI browser checks, and any blockers; state whether any Azure mutations occurred; include new PR URL. Do not merge the PR or claim release acceptance until actual staging runtime and browser verification passes.
