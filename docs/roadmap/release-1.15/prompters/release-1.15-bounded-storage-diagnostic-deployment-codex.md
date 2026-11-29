# Release 1.15 — Bounded parallel-lab storage diagnostic deployment

## Mission and authority
Continue existing PR #480 (feat/release-1.15-simplified-api-recovery) in samuel-santos-engineer/AIQuantTradingResearch. Keep it open and unmerged. Reconcile with its current head (last reviewed 086b28b437ccacdcd7ee0a5963c8619a03ec202f). Do not overwrite newer evidence.

Replace the historical startup-log prerequisite with a prospective diagnostic acceptance criterion. Historical LinuxLogViewer attribution is BLOCKED, not evidence of a failed launch. Do not repeat historical detector or SCM investigations. Missing historical attribution alone must not block the proposed experiment.

**Authority boundary:** This prompt authorizes offline planning and bounded read-only preflight, not an Azure write. Before any image PATCH or key replacement, obtain explicit owner approval for the exact candidate, target, rollback and bounded checks below. Once the owner approves this exact deployment scope, execute it without asking again merely because historical startup attribution is missing. No original staging, UI, production, paid resources, new infrastructure, registry publication, data import or explicit restart.

## Immutable references
- Target: aiqr115-parallel-lab-wus2-7f5eabb5; resource group rg-aiq-r115-parallel-lab-wus2-7f5eabb5; existing West US 2 Linux F1 plan.
- Endpoint: https://aiqr115-parallel-lab-wus2-7f5eabb5.azurewebsites.net
- Registry repository: ghcr.io/samuel-santos-engineer/aiquanttradingresearch
- Candidate Linux/amd64 child: sha256:22a1527f100a9806e29ae4f0f7f28808887b3f506410d9a970ee01823a93594b
- Candidate OCI index: sha256:abc8ad849403249aeb69f18e9878a9147312afaaf4a04fbe206422a1fb603f40
- Candidate config descriptor: sha256:a113f0d9319d4f974000ff5a3a4fccd89b618b0895acafc51cdd43552d4cea66
- Candidate source: afa7a55433284e7367a3466a4e0caceda226da91
- Expected rollback child: sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c

Prior qualification: 132 .NET tests, 127 Python diagnostic tests, 8 receipt tests, 11 Linux/amd64 cases passed. Candidate published and manifest hashes verified. Actual live storage rejection reason and running digest remain unknown. Do not rebuild or republish.

## D0 — Preflight
Read current PR evidence and existing deployment helpers. Verify exact subscription/resource identity against tracked receipts, plan, quota, HTTPS-only, blank startup override, expected rollback configuration and immutable registry manifests. Verify dedicated lab key availability privately in memory; never print or persist it. If unavailable, request separate authorization for lab-only key replacement; do not reuse staging credentials. Verify existing logging configuration if available; do not change it. No historical log attribution requirement. Stop on unexpected configuration drift, quota exhaustion, ambiguous target, missing rollback, missing key or unverified candidate. Record PASS/FAIL/BLOCKED and request exact write approval if not already given.

## D1 — Single image apply (only after explicit owner approval)
Use existing ownership-bounded image-only PATCH procedure and concurrency protection where supported. Change only linuxFxVersion to the exact candidate child. Preserve all other settings and credentials. Verify readback. If request times out, reconcile by readback; never blindly resend. Configuration readback is not running-image attestation. Record UTC apply window and operation outcome. No explicit restart.

## D2 — Bounded REST diagnostic
Allow a bounded startup window (maximum 180 seconds, at most three anonymous HTTPS health probes, each with a finite timeout; stop on literal 200 Alive). No redirects or TLS bypass. If health succeeds, send one authenticated BTC/USD snapshot using the existing valid request contract and one ETH/USD snapshot only if BTC returns a schema-valid recognized result (200, 503 STORAGE_UNAVAILABLE or 503 DATASET_NOT_READY). Use finite per-request deadlines (up to 15 seconds), no retries. Validate response envelope, request association, and full DTO on success; retain only fixed codes and aggregate validation outcomes, no secrets or raw payloads. Do not treat HTTP 503 alone as proof of a storage rejection.

If an existing startup log channel is reachable, optionally make one bounded read for the new apply window; retain only allowlisted reason, timestamp and attribution status. Do not infer main-container identity or running digest from unbound logs. No additional log hunting. Absence of an attributable marker is a recorded limitation, not a reason to suppress REST results.

## D3 — Decision and rollback
- 200 Alive plus schema-valid STORAGE_UNAVAILABLE: diagnostic objective met for that request; storage guard rejection identified at application level. Exact reason remains unknown unless attributable evidence establishes it.
- 200 Alive plus schema-valid DATASET_NOT_READY: diagnostic objective met; interpret using the actual qualification semantics in source (including NotObserved if applicable); do not claim qualified storage unless established. Plan ingestion only after qualification.
- Both valid 200 snapshot DTOs: API data acceptance candidate; browser integration and public runtime acceptance remain separate.
- Mixed outcomes: record per instrument, no broad readiness claim.
- Health failure, auth failure, transport failure, unexpected response, invalid DTO, or incomplete required diagnostic checks: diagnostic acceptance FAIL/BLOCKED.

For this temporary experiment restore the verified rollback image once after observations, even if diagnostic acceptance succeeds, unless the owner explicitly authorizes retaining the candidate. This conservative retention choice preserves the baseline. Reconcile ambiguous apply before rollback; never overwrite unexpected concurrent changes. Verify rollback configuration readback, and if feasible one bounded anonymous health check; distinguish restored configuration from verified serving health. If rollback fails or is ambiguous, stop and notify owner immediately. No further writes or retries without approval.

## D4 — Evidence and handoff
Append to docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_EXECUTION.md and RELEASE_1.15_SIMPLIFIED_API_RECOVERY_GATES.json using the existing schema; extend schema/tests only if necessary and preserve prior receipts. Record gate results, UTC timestamps, source and immutable digests, exact target, bounded operation counts, expected vs observed HTTP status and fixed code, attribution limitations, rollback result, and next concrete action. Distinguish diagnostic success from release acceptance. Run receipt tests and relevant offline controller tests. Commit/push focused evidence to existing PR #480, open/unmerged. No secrets, raw logs, host paths or private dataset content.

Keep PUBLIC_RUNTIME_VERIFIED=False and liveAttemptReady=false. Do not promote historical health to current health or configuration identity to running identity. Report any blockers, deviations and unverified assumptions. End with a concise decision: storage qualification investigation, ingestion qualification, browser integration, or failed experiment requiring a specific next action.
