# Codex prompt — Release 1.15 WP80: accepted Research API image/source provenance

## Mission
Continue WP80 in `samuel-santos-engineer/AIQuantTradingResearch`. Establish the exact source revision and startup diagnostic vocabulary of the **accepted API image**, if supported by trustworthy build/publication evidence. Append findings to existing **open, unmerged PR #479**; do not create a new PR or merge anything. This is an **offline/GitHub-only investigation**: zero Azure/SCM/runtime/health/quota/log/registry network operations, zero Azure mutations, no rebuild, image substitution, restart or redeployment.

## Known facts (preserve distinctions)
- `main` baseline when WP80 began: squash merge `632e636b9c39c94130aa1b58336f13a6d15471a2` (#477). Work from the existing PR #479 branch, fetch and reconcile safely with latest remote head, preserving owner edits and append-only evidence.
- Accepted Research API Linux/amd64 image: `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3` (child digest). Do not confuse with an OCI index, local image ID, diagnostic image, or UI image.
- API Azure staging app `aiqr115researchstagingwus27f5eabb5` has configured image and `WEBSITES_PORT=52731`; actual runtime image/listener unverified. `/health` returned HTTP 503 text/html; main-container exit code 1 was reported by owner. Root cause remains unknown.
- Stage/listener messages were added in source revision `92da836` and attested for a **separate diagnostic image** (`c4513ae` abbreviated reference), not for the accepted API child. Earlier source had only a generic startup failure message. Accepted image's exact source revision is currently **UNKNOWN**.
- Existing PR #479 contains offline classifiers/tests and `docs/roadmap/release-1.15/RELEASE_1.15_WP80_API_STANDALONE_ACCEPTANCE.md`. Latest reported 94 WP80 + 10 WP75 = 104 passing tests. Preserve previous findings and avoid inferring absence of failures from missing markers.

## Investigation — evidence hierarchy
1. Review PR #479, accepted-image receipts, GitHub Actions workflow definitions, workflow runs/artifacts, release/tag/build metadata, and commit history relevant to the accepted digest. Use repository/GitHub API and already available local repository artifacts only; **do not contact GHCR or Azure**. Avoid downloading untrusted binaries or private logs. Public GitHub Actions metadata and immutable build receipts are in scope.
2. Search for the **full accepted child digest** and any documented parent index-to-child mapping. Record evidence chains explicitly: workflow run ID, run attempt, triggering commit SHA, Dockerfile path, build context, platform, digest field semantics, and published artifact, only where supported. A matching substring in a document alone is not proof of build provenance. Distinguish digest of manifest list/index from platform-specific child digest.
3. Verify any candidate build commit against its workflow/build inputs and the exact accepted child digest. If records only identify a tag, index, build run, or source commit without a cryptographically grounded child mapping, classify as **candidate/unverified** rather than confirmed.
4. Compare the actual startup path at any **verified** source commit with revision `92da836`: entrypoint, app bootstrap, exception handling, generic vs stage-specific failure messages, listener marker, exit-code behavior, and expected port `52731`. If provenance is not verified, present a conditional vocabulary comparison without asserting accepted-image contents.
5. Identify the smallest next diagnostic action that could resolve remaining uncertainty, favoring existing immutable GitHub build receipts. If evidence is insufficient, propose a source-bound reproducible diagnostic-build plan **only** (explicit commit, platform, OCI digest/attestation, diagnostic vocabulary), with separate review before any build/deployment. Do not create or publish an image during this task.

## Security, scope, and evidence handling
- Do not expose credentials, workflow secrets, raw log bodies, private artifact contents, tokenized URLs, or unrelated resource identifiers. Cite safe repository paths, commits, run IDs and immutable digests as appropriate.
- No speculative application/port/config/security fix, no change to ports 52731/8501, no logging configuration or cloud data access.
- Limit code changes to those genuinely necessary for offline provenance validation; prefer evidence-only updates. Do not expand diagnostic frameworks or add dependencies. Preserve owner work and other PRs.
- If GitHub evidence cannot be accessed, record the exact access/metadata limitation and stop; do not substitute guesses.

## Deliverables
- Append a concise section to `docs/roadmap/release-1.15/RELEASE_1.15_WP80_API_STANDALONE_ACCEPTANCE.md` titled **Accepted API image source-provenance reconciliation**, including a compact evidence table: source, immutable identifier, what it proves, what it does not prove, and confidence/UNKNOWN status.
- Explicitly state one of: `ACCEPTED_API_SOURCE_REVISION=VERIFIED:<full SHA>` with a digest-linked evidence chain, or `ACCEPTED_API_SOURCE_REVISION=UNKNOWN` with concrete missing links.
- Record source-bound startup vocabulary comparison and implications for interpreting prior log captures; do not reclassify discarded raw responses.
- Run focused existing offline tests (WP80 and WP75), syntax/UTF-8/LF/no BOM and `git diff --check`; report actual counts. No live operations.
- Update **existing PR #479** body with findings, commits and test results; leave it **OPEN/UNMERGED**. If safe push is blocked, report the blocker without force-pushing.
- Preserve `API_HEALTH_ACCEPTED=false`, `PUBLIC_RUNTIME_VERIFIED=False`, `liveAttemptReady=false`, and mark runtime image/listener/root cause unverified until separately demonstrated.

## Stop conditions
Stop without workaround if a required evidence source is unavailable, the digest-to-commit chain is ambiguous, access requires exposing secrets, or a proposed next action would require cloud/registry operations. Report the smallest separately approvable next step; **do not request repetitive quota/health/log reads**.
