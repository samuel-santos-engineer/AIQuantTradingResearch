# Codex execution prompt — Release 1.15: bounded observable startup on the parallel Azure lab

## Objective and authority

Recover the Research API's Azure startup using a **single controlled, observable experiment** on the **existing parallel lab**. Prioritize a working REST API over further historical SCM/Portal log research. Maintain objective, append-only Markdown and JSON gate receipts. The owner has approved this scoped experiment in conversation; do **not** treat it as permission to modify original staging, Streamlit, production, paid tiers, or unrelated Azure resources.

Repo: `samuel-santos-engineer/AIQuantTradingResearch`. Continue **PR #480**, currently open and unmerged; rebase/reconcile with current `main` if necessary, but do not merge. Inspect the actual branch and evidence before acting. Do not assume the branch or cloud state matches this prompt.

Existing parallel lab:
- Subscription: `7f5eabb5-80f5-4369-88be-b14a6de763f1`
- Resource group: `rg-aiq-r115-parallel-lab-wus2-7f5eabb5`
- Plan: `asp-aiq-r115-parallel-lab-wus2-7f5eabb5` (Linux F1)
- App: `aiqr115-parallel-lab-wus2-7f5eabb5`
- URL: `https://aiqr115-parallel-lab-wus2-7f5eabb5.azurewebsites.net`
- Previously configured parallel Linux/amd64 image: `sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914` (actual running digest not attested)
- Original staging rollback child: `sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3`; **do not deploy it to or modify original staging**.
- Existing parallel lab uses a dedicated private key and isolated empty ephemeral store. Never inspect, print, copy, rotate, or persist keys in Git/logs/argv. Do not reuse staging credentials.
- Previous parallel health observations: no HTTP status, HTTP 503, HTTP 503. Historical LinuxLogViewer detector gave HTTP 200 but no attributable main-container launch/stage evidence. SCM inventory gave 403. Do not repeat those historical reads.

## Engineering simplification

Inspect the startup path (`research-bootstrap.sh`, ResearchSnapshotEndpoint, transport and storage guards) and eliminate **unnecessary hardcoded Azure app-name/hostname allowlists** for a clearly specified lab runtime mode. The objective is to make the *same immutable application* deployable to any authorized lab app without a source change per hostname. Prefer an explicit, validated configuration mode to an expanding identity allowlist. **Do not** weaken the API key, HTTPS/transport assertions, private storage protections, UID requirements, bind address validation, or `WEBSITES_PORT=52731` Azure routing. Never fabricate Azure-provided environment variables. If the existing startup guards are not the demonstrated problem, do not claim they caused the Azure failure.

Make the startup observable even when the Worker never reaches its listener:
1. The entrypoint/bootstrap emits a short, fixed, nonsecret marker at process entry, before any Worker startup dependency; include a nonsecret build revision or image-label reference only when known locally. Avoid pretending it attests the *running* digest.
2. The Worker emits fixed `stage=` markers at the start of each meaningful startup phase (`CONFIGURATION`, `TRANSPORT`, `TLS`, `STORAGE`, `LISTENER`, `SERVING`) and a fixed sanitized failure category on catch/exit. Preserve nonsecret diagnostics; never log settings, keys, filesystem paths, dataset values, or exception messages that may contain secrets.
3. Flush markers to stdout/stderr immediately; keep format deterministic and parser-friendly. If stdout is not captured by App Service, the platform failure/launch event should remain a separate observation rather than fabricated evidence.
4. Ensure the `/health` endpoint is a simple liveness response independent of dataset availability; do not claim BTC/ETH data acceptance from an empty store.

## Gates and execution sequence

### O0 — Baseline and capture-path preflight (read-only; required before any mutation)
- Verify exact subscription, resource group, app, Linux F1 plan, configured image, startup command, HTTPS-only, port 52731, app state, current log configuration, and quotas. Check no concurrent deployment. Confirm the dedicated lab key can be used through an existing secure in-memory channel without exposing it.
- Identify **one** supported log/capture path capable of showing stdout/stderr or a platform container-launch failure from a *new* attempt. Qualify response shape and retrieval bounds offline. If no capture path can be verified, still permit one experiment **only if** the new bootstrap emits deterministic markers and there is a safe bounded way to retrieve them; otherwise mark O0 BLOCKED and stop before deployment. Do not create a monitoring workspace or paid service.
- Record the exact pre-experiment configured image digest and a conditional rollback plan confined to the parallel app. Do not infer actual running digest from configuration.

### O1 — Local source correction and observability (no Azure writes)
- Implement the smallest necessary lab-mode portability change and fixed startup markers. Unit-test positive lab startup, wrong/missing security settings, storage failures, TLS/transport failures, and intentional early bootstrap failure. Confirm markers are fixed, sanitized, flushed and ordered.
- Run local .NET, Docker Linux/amd64, and REST health/authentication smoke tests. Test `GET /health` => 200 `Alive`, unauthorized snapshot => 401, authorized snapshot with empty store => explicit `DATASET_NOT_READY` (not successful candles). Where feasible exercise the Streamlit REST integration against a local fixture without claiming live Azure success.
- Preserve and document failures; do not hide failing tests. Build a source-bound image and verify local OCI index/child/config mapping. Publish only the exact tested image to the existing GHCR repository, then verify registry digests by readback. Do not modify UI image.

### O2 — Single parallel-lab apply with startup capture
- Recheck O0 baseline and expected configured image immediately before applying. Enable or verify **only** supported free-tier logging on the parallel app if necessary; note that changing log settings may restart the app, and count that as a launch attempt.
- Deploy **once** the verified new immutable API image to the existing parallel lab, changing only what the experiment requires. Do not explicitly restart or redeploy repeatedly. Do not touch original staging, UI or production.
- Capture a bounded UTC attempt window and collect at most one bounded log read per chosen source, with strict byte/time limits and sanitized output. Distinguish `BOOTSTRAP_ENTRY`, `WORKER_STAGE`, `PLATFORM_LAUNCH_FAILURE`, `LOGGING_UNAVAILABLE`, and `NO_ATTRIBUTABLE_RECORD`. If main-container role or image cannot be independently established, state so plainly.
- Probe HTTPS `/health` at most three times over at most 180 seconds. Record transport failure vs actual HTTP status, never infer success from ARM `Running`. Only after health 200 `Alive`, issue one authenticated BTC/USD snapshot and one ETH/USD snapshot; an empty lab dataset may return `DATASET_NOT_READY`, which is not chart/data acceptance.

### O3 — Decide, restore, and compare
- PASS only if the API returns 200 `Alive` and the startup observation is interpretable; otherwise FAIL or BLOCKED with the exact last observed stage or platform classification, or UNKNOWN if no attributable marker exists.
- On failed health, perform **one conditional image-only rollback** to the verified pre-experiment parallel-lab image, if the baseline still matches and rollback is safe. Verify configuration readback. Record whether post-rollback health was checked; do not claim it without probing.
- Compare parallel-lab outcome with prior staging evidence. Explicitly distinguish a shared app/container defect from an Azure platform hypothesis; do not attribute provider fault without evidence.
- Stop after the one experiment. No unapproved retry loops, no paid SKU, no further SCM historical searches.

## Mandatory traceable evidence

Append every attempt (including failed launches and timeouts) to the existing:
- `docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_EXECUTION.md`
- `docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_GATES.json`

Follow the repository's existing receipt schema and validation tests; extend it only when genuinely necessary and with tests. Every O0–O3 gate must record UTC start/end, source commit, objective, expected/observed, commands/test IDs, test counts, fixed stage or exception class (or UNKNOWN), HTTP status vs transport failure, image index/child/config hashes, actual Azure mutation count, capture source/limits, rollback state, next action, and PASS/FAIL/BLOCKED. Record attempts in order without rewriting earlier results. Never include credentials, sensitive environment values, raw unredacted logs or data.

## Stop conditions and final response

Stop immediately on resource identity mismatch, quota/cost escalation, missing secure key channel, unexpected configuration drift, inability to obtain a safe diagnostic capture route, conflicting deployment, failed local safety tests, unverified image provenance, or unsafe rollback conditions. Do not bypass a stop with a broader permission interpretation.

Report: PR URL/head and changed paths; local tests; O0–O3 gate table; actual configured vs running-image knowledge; startup marker/platform event evidence; HTTP health and snapshot outcomes; exact Azure mutation count; rollback status; outstanding root cause; and next **single** actionable step. Keep PR #480 open and unmerged. Preserve `API_HEALTH_ACCEPTED=false`, `PARALLEL_API_HEALTH_ACCEPTED=false`, `PUBLIC_RUNTIME_VERIFIED=False`, and `liveAttemptReady=false` unless independently supported by completed acceptance evidence.
