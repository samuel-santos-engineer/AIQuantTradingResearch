# Release 1.15 — WP79 continuation: bounded API startup-detector evidence

## Starting point

Repository: `samuel-santos-engineer/AIQuantTradingResearch`.

Continue existing WP79 and append evidence to **open, unmerged PR #478**. Do not create a new work package or overwrite historical evidence. Reconcile against its current head and current `main` before making any commit; preserve unrelated owner edits. PR #477 was squash-merged as `632e636b9c39c94130aa1b58336f13a6d15471a2`.

The accepted staging images are already configured: API child `sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3`; UI child `sha256:6b59d2052fdd99d77aae248aa159a0cadba740a91094fbeb0872935a96877dde`. The UI key was privately confirmed equal to the retained API key. Do not redeploy or change settings.

WP79 previously observed API `QuotaExceeded` and stop requests `39/15`; a later successful owner quota read reported **0/15** and CPU `7799/3600000 ms`. A subsequent single API site ARM GET failed with **ConnectionError** before an HTTP response. This does **not** establish the current API state or renewed quota exhaustion. Do **not** repeat quota/usages queries.

## Authorized next operation

Perform **one bounded, read-only query** of the existing Azure `LinuxRunningContainersPerHost` startup/running-container detector for the **staging API only**:

- Subscription: `7f5eabb5-80f5-4369-88be-b14a6de763f1`
- Resource group: `rg-aiq-r112-wp05-wus2-7f5eabb5`
- API app: `aiqr115researchstagingwus27f5eabb5`
- Expected API port: `52731`

Use the existing known detector endpoint and authenticated local Azure CLI/session. Keep the query bounded by a fixed time window and hard process/request timeout; no redirects, fallback endpoints, polling, automatic retries or broad diagnostic/log sweeps. If a transport error occurs, report its sanitized stage and stop. Do not use the UI app as a fallback.

Inspect the detector's structured result **in private process memory** and emit only a narrow, safe projection, where supported by the actual schema:

- Whether a structured dataset/table was returned and whether it contains rows.
- Fixed event categories (startup, image pull, termination, exit, restart, or unknown), and bounded timestamps where genuinely present.
- Whether the records can be unambiguously bound to this exact API app and its **main running container**, not a sidecar or stale record.
- Whether a complete, verified runtime image digest matches the accepted API child. A configured image or partial/ambiguous image string is **not** running-image proof.
- If available, sanitized exit code/reason and observed restart evidence; otherwise explicitly mark UNKNOWN.
- If a field is missing, malformed, or cannot be safely attributed, report that limitation instead of inventing a cause.

Do not output raw detector records, container identifiers, addresses, tokens, environment variables, key values, headers or private settings. Do not persist sensitive raw responses. Avoid claiming that missing qualified evidence proves a container did not start.

## Stop conditions and next decision

This approval covers **only the one API detector read and offline evidence analysis**. No subsequent API site/health check, longer cold-start probe, UI health request, authenticated BTC/ETH snapshot, browser session, quota check, Azure mutation, restart, scaling, image change, settings/key/auth/ingress change or private-data import is authorized in this continuation.

If the detector establishes a concrete startup/pull/termination failure, identify the specific evidence and recommend the smallest follow-on corrective action **without performing it**. If it establishes a healthy, qualified main container, recommend a separately scoped longer health observation. If inconclusive or transport-blocked, report that clearly and recommend one targeted next observation rather than a new generic framework.

Preserve historical API HTTP 403 and subsequent HTTP-header timeouts as distinct observations; do not attribute them to quota, keys, application code or ingress without direct evidence.

## Evidence and PR

Append a timestamped, factual section to `docs/roadmap/release-1.15/RELEASE_1.15_WP79_STARTUP_SERVING.md` in PR #478. Include the exact read count, sanitized outcome, query window, limits, cleanup, tests/checks actually run, and what was **NOT_RUN**. Keep existing historical sections unchanged. Prefer documentation-only changes unless a narrowly necessary offline parser correction is proven by the returned schema; never broaden live authority on that basis.

Keep `UI_RUNNING_IMAGE_VERIFIED=false`, `API_HEALTH_ACCEPTED=false`, `BTC_ETH_BROWSER_ACCEPTED=false`, `PUBLIC_RUNTIME_VERIFIED=False`, and `liveAttemptReady=false` unless direct qualifying evidence for a particular flag is actually obtained. The known UI image configuration and same-key verification remain supported, but do not imply runtime acceptance.

Run relevant offline validation and `git diff --check`; ensure UTF-8/LF/no BOM and no secrets. Push the evidence to **PR #478**, leave it **open and unmerged**, and report the exact outcome and smallest next action. Do not merge PRs.
