# Codex execution prompt — Release 1.15 / Parallel Azure Research API experiment

## Authorization and objective

The owner APPROVES a bounded experiment to provision a **fresh, parallel Research API staging environment** on a **separate Linux Azure App Service plan and separate resource group**, then deploy the exact previously qualified corrected API image and test its startup and REST health. This is an internal lab. Favor direct implementation and actionable evidence over additional forensic research. Keep existing Research API staging, Streamlit UI, and production unchanged.

This approval covers creating the new resource group, separate F1 Linux App Service plan (subject to actual quota/support), new Linux custom-container web app, its minimum necessary settings and startup diagnostics, one deployment of the pinned image, bounded health/API probes, and evidence collection. **Do not silently upgrade to a paid SKU**: if F1 is unavailable or quota prohibits it, record BLOCKED and ask the owner for approval of a paid B1 alternative. Do not delete resources or make unrelated changes without a separate decision. Do not create a second UI or modify DNS.

## Repo and evidence baseline

Repository: `samuel-santos-engineer/AIQuantTradingResearch`. Work in the existing open PR #480, based on the latest head, and keep it open/unmerged. Check GitHub branch state before editing. Append to:
- `docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_EXECUTION.md`
- `docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_GATES.json`

Retain the existing schema and append-only attempt history; extend the receipt validator only if necessary and add tests. Use gates N0–N5 below. Record UTC start/end, exact nonsecret command/test identifiers, expected/observed, outcome PASS/FAIL/BLOCKED, resource IDs, source commit, image digest, status codes, test counts, costs/quota observations, mutation count, evidence paths and next action. Never write secrets, authorization headers, connection strings, private data, or raw environment dumps into logs or PR. Keep an operator-readable step-by-step timeline with a concise final decision matrix.

Known prior evidence (revalidate before action):
- Subscription: `7f5eabb5-80f5-4369-88be-b14a6de763f1`.
- Existing research API app: `aiqr115researchstagingwus27f5eabb5` in `rg-aiq-r112-wp05-wus2-7f5eabb5`, West US 2. Existing staging image restored and configuration readback verified; current API health unverified.
- Corrected API Linux/amd64 child: `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:47b9bc01743b05790daf489d22da467db61a042791e4cd72d07c89fedd812be0`.
- Existing API rollback child: `sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3` (do not apply to old app).
- Azure routing port: `WEBSITES_PORT=52731`. Preserve HTTPS-only, bootstrap/transport contract and required app settings. `AIQ_RESEARCH_API_KEY` is sensitive and must be transferred only through a private approved channel; **do not read, echo, serialize or store its value in evidence**.
- Earlier API candidate on old staging returned no status, 503, and 403, then was rolled back. No confirmed main-container startup stage. Local Docker API health and REST/browser fixtures passed. Existing staging settings matched, but effective platform-injected runtime inputs remain unknown.

## Before provisioning: safety and feasibility

1. Authenticate using the owner's existing Azure CLI session; verify subscription and permissions without outputting credentials.
2. Check F1 Linux App Service availability and applicable subscription/regional quotas, and check whether a separate plan truly can be created in the selected region. Prefer West US 2 for a controlled same-region comparison; if not possible, record the chosen region and confounder. Do not assert a new plan guarantees a distinct physical host: F1 is shared compute.
3. Inventory the existing app's **nonsecret** app-setting names and equality checks, startup command, HTTPS-only, routing port, identity, and any storage dependencies. Explicitly classify which settings can be copied, which must be supplied privately, and which refer to existing resources and require isolation. Avoid copying Azure-injected settings or identity variables. Avoid exposing unrelated settings through CLI output. Verify key presence privately, never print it.
4. Choose unique, clearly labeled `r115-parallel-lab` resource group/plan/app names, avoid conflicts, and write them to N0. Estimate cost: F1 only; if any billable supporting service is necessary, stop for approval.
5. Determine a **supported startup logging capture path** for the new app before deploying the image. Prefer built-in App Service container/platform logs, log streaming or documented CLI startup logs. Confirm enablement, retention and bounded retrieval. Do not assume a log line proves the running image or exact startup attempt without evidence. Logging setup is best effort: if unsupported, record this and continue with a health-based experiment rather than blocking indefinitely.

## Objective gates and execution

### N0 — Reproducible baseline
PASS only when subscription, old app/plan baseline, corrected candidate digest, settings checklist, quotas, chosen names, logging path and rollback/no-touch boundaries are recorded. Otherwise BLOCKED. Do not mutate existing resources.

### N1 — Provision isolated parallel infrastructure
Create a NEW resource group, a NEW Linux F1 App Service plan and a NEW Linux custom-container web app. Do not place it on the existing plan. Configure HTTPS-only, expected port and minimum necessary settings. Ensure the new app is not using the old app's writable data or identity unless explicitly required and safe. Verify new resource IDs, plan association and settings via projected/nonsecret readbacks. Log all creates and results. If creation fails, stop rather than repeatedly retrying or switching SKU.

### N2 — Instrument and launch the exact image
Enable the supported diagnostic path **before** applying the pinned image. Deploy only the corrected immutable Linux/amd64 child digest to the NEW app. Verify `linuxFxVersion` or equivalent image configuration readback. Capture the bounded startup event and/or Worker fixed `stage=` marker if emitted; otherwise mark `STARTUP_MARKER_UNOBSERVED` with transport details, not an inferred stage. Never claim image readback alone attests the running container. Do not deploy to old staging.

### N3 — Health test
After a bounded warm-up, send at most three HTTPS GET `/health` probes over at most 180 seconds. Record TLS verification, HTTP status, fixed response classification and timestamps; no secret response bodies. PASS only on HTTP 200 with expected `Alive` contract. If failure, stop API acceptance and collect only already-enabled bounded diagnostics; no blind restart/redeploy loop.

### N4 — REST/data test
Only after N3 PASS, send one authenticated BTC/USD snapshot request and one ETH/USD request using the existing REST contract and a privately supplied API key. Report only response status, schema classification, instrument, candle counts, and data provenance classification. Distinguish `DATASET_NOT_READY` (expected with isolated empty storage) from API health failure. Do not copy production/private datasets merely to force a PASS. If a valid dataset is not available, mark data acceptance BLOCKED and health PASS; do not mislabel an empty store as a startup failure. Do not change the Streamlit UI yet.

### N5 — Compare and decide
Produce a concise matrix: old staging vs new app, region/plan, image digest, config equivalence, storage isolation, startup marker, health, snapshot result, and uncertainty. Interpret outcomes:
- New health PASS / old failed: environment or deployment-path difference becomes plausible, not proven; identify concrete differences.
- Both fail: prioritize common image/config/startup assumptions; include observed stage if available.
- New health PASS / snapshots `DATASET_NOT_READY`: runtime recovered; next separate task is data provisioning and UI integration.
- New provisioning BLOCKED: report quota/SKU issue; request explicit paid-tier approval only if needed.

## Testing and evidence discipline

Before and after Azure operations run relevant receipt-schema tests and lightweight local regression checks. Keep each gate attempt immutable in the logs. Preserve initial failures, retry counts, HTTP status codes and bounded timeouts. Log the exact count of Azure writes and any resource left running. No raw Azure app-setting dictionaries, tokens, key values, environment dumps, or historical candle payloads in the PR. Make a minimal commit to PR #480 and report exact commit SHA, gate statuses, created resources and whether ongoing cost may accrue.

## Stop conditions and scope

Stop immediately for unexpected paid SKU, nonzero billable dependencies without approval, missing private credential channel, quota exhaustion, unsafe cross-environment storage sharing, inability to verify the target subscription/resource, or an unexpected mutation to old staging. Never touch production, old Research API staging, existing Streamlit staging, their images/settings or keys. No deletion/cleanup of newly created resources without explicit owner authorization; identify idle resources for a later cleanup decision. No repeated SCM forensic investigations and no requirement for perfect four-way log attribution. Keep PR #480 open and unmerged.

## Final Codex response

Summarize N0–N5 as PASS/FAIL/BLOCKED, exact new resource IDs and URLs, image digest, health status, BTC/ETH response classifications, whether a startup stage was observed, differences versus old staging, costs/quotas, Azure mutation counts, tests, PR commit and the **single most useful next action**. Clearly separate observed evidence from hypotheses.
