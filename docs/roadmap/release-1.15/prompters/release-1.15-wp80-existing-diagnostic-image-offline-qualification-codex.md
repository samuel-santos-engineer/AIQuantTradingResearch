# Codex prompt — Release 1.15 WP80: qualify existing source-bound diagnostic API image (offline)

Repository: `samuel-santos-engineer/AIQuantTradingResearch`
Review vehicle: existing OPEN/UNMERGED PR #479, head at prompt creation `9650ae16ad91be2ad47757863adc6775406006da`. Re-fetch before editing; preserve all intervening changes and append evidence rather than rewriting historical observations.

## Objective
Determine whether the **already published, separate WP62 Research API diagnostic image** is sufficiently source-bound and diagnostically useful to justify a future, separately authorized staging-only substitution. **Do not deploy, rebuild, republish, restart, or change Azure in this work package.** Do not assume the accepted API image has the diagnostic vocabulary.

## Established immutable references
- Accepted production-like staging API baseline (retain for rollback): `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3` (Linux/amd64 child). Its exact Worker source commit remains `UNKNOWN`.
- Separate diagnostic source commit: `c4513aebfb69afac9ecbc7633e79e69cae9e950a`.
- Separate diagnostic Linux/amd64 child recorded by WP62: `sha256:d33626a975e9f134bc0089a0d7289ed2c3afaf681747ae8485064bfd3665ba8c`.
- Research API container port: `52731`, expected bind `0.0.0.0`; public HTTPS remains `443`.
- Staging API app (future target only, NOT to be accessed now): `aiqr115researchstagingwus27f5eabb5`; UI app and production out of scope.
- Existing evidence: `docs/roadmap/release-1.15/RELEASE_1.15_WP80_API_STANDALONE_ACCEPTANCE.md` and WP62 receipts under `docs/roadmap/release-1.15/prompters/`.
- Existing evidence flags: `API_HEALTH_ACCEPTED=false`, `PUBLIC_RUNTIME_VERIFIED=False`, `liveAttemptReady=false`.

## Scope: offline evidence and qualification only
1. Start from current `main` and current PR #479; inspect status, preserve owner modifications/untracked files, and avoid unrelated edits. Use the existing PR branch rather than creating a competing PR.
2. Read the tracked WP62 build/publication receipts and source at the exact diagnostic commit. Build a compact source-to-image provenance matrix: source SHA, Dockerfile and build context, Worker publish tree, bootstrap, Linux/amd64 child, OCI index/config (only if documented), build toolchain and input hashes (only if documented), publication receipt, and any gaps. Clearly distinguish **recorded historical attestations** from independently reproduced verification. Never invent a digest or claim live registry confirmation.
3. Compare diagnostic and accepted-image source knowledge. Verify in the diagnostic source the fixed startup stages (`CONFIGURATION`, `TRANSPORT`, `TLS`, `STORAGE`, `LISTENER`, `SERVING`), listener-start marker, failure exit behavior, startup/serve bootstrap, and expected port. State what each message can and cannot prove. Do not ascribe this vocabulary to the accepted image.
4. Determine whether the **existing** offline tests/receipts sufficiently qualify the diagnostic artifact for a future staging-only observation. Add only narrowly scoped synthetic tests if an actual gap can be tested without network, Azure, Docker, registry access, or new dependencies. Prefer reusing existing test infrastructure. Do not run a new image build.
5. Evaluate diagnostic observability separately: existing SCM capture gave HTTP 200 with unsupported media and another container-log operation timed out. Review the existing fake-tested bounded inventory/VFS and logstream classifiers and propose **one** reliable, narrowly bounded way to retrieve a fixed startup-stage category after a future diagnostic deployment. Do not issue live requests or assert the method is proven in Azure.
6. Draft a concrete **future-only** staging substitution/rollback plan, without executing it: exact target API app, accepted baseline reference and settings/startup/port preservation, exact diagnostic child identity, before/after ARM readbacks, one controlled deployment, cold-start-aware bounded health observation, sanitized startup evidence, and rollback to the accepted baseline if diagnostics fail. No UI or production changes, no secret output, no changes to authentication, TLS, port or storage. Make explicit that any deployment/restart/publication needs separate user authorization.
7. Append a concise section to the existing WP80 evidence document. Update PR #479 body to reflect new findings and tests, keep PR **OPEN/UNMERGED**. Do not merge.

## Stop conditions
- If diagnostic child-to-source binding cannot be supported by existing receipts, report `DIAGNOSTIC_IMAGE_SOURCE_BOUND=UNVERIFIED` and stop short of recommending substitution; identify the smallest missing attestation.
- If observability is not sufficient to distinguish startup failure stages, report `DIAGNOSTIC_CAPTURE_READY=false` and propose a specific offline correction; do not silently fall back to repeated logs or health probes.
- Never infer application health from Azure `Running`, HTTPS TLS success, or HTTP 503 alone. Preserve the reported exit-code-1 evidence and the historical ambiguity.

## Deliverables
- Append-only WP80 evidence: provenance table, startup-vocabulary comparison, diagnostic capture feasibility, exact future deployment/rollback proposal, limitations, test results, and zero-live-operation inventory.
- Any essential fake-only tests in the smallest relevant existing paths.
- Updated existing PR #479 description; leave it open for review.
- Final Codex report with: files changed, commands/tests/results, provenance status, capture readiness, whether reuse is justified, and the single next separately approvable action.

## Non-negotiable execution boundary
**Zero** Azure/SCM/registry/Docker/provider/health/quota/logging/data/network runtime operations; **zero** image builds, publication, deployment, restarts, settings/key changes or production access. No credential reads or output. Do not mark `API_HEALTH_ACCEPTED`, `PUBLIC_RUNTIME_VERIFIED`, or `liveAttemptReady` true.
