# Phase 6 — Non-Codex on-demand cloud execution governance

**Status:** Proposed; effective only after owner acceptance, independent review and authorized merge.
**Milestone:** #67. **Work package:** P6-01, issue #504.
**Scope:** Contract and governance design only. This document does not authorize execution.

## Authority and boundaries

The repository's `AGENTS.md`, applicable release governance, owner grants, and existing PR assignments remain controlling. The owner retains architecture, scope, spending, merges, operational and production decisions. Main Orchestrator retains active coordination. Milestone registration, a contract file, an issue comment, or a workflow dispatch request cannot grant authority. An execution grant must be explicit, current, attributable to the owner, and bound to the task, revision, paths, operations, environment and limits. A contract is a request, not proof of authorization.

Phase 6 does not supersede Release 1.15, Release 2.0, PR #499/#500/#501 or other existing assignments, holds, certification requirements or production gates. Do not reassign their writers or reuse their implementation branches. `PUBLIC_RUNTIME_VERIFIED` must not be changed by Phase 6 design or pilot evidence.

Codex Cloud, Codex Local/Desktop, Codex CLI and indirect Codex delegation are prohibited for Phase 6. If Codex is proposed as necessary, STOP and request a fresh owner decision using a radio-button form presenting non-Codex alternatives; no implicit exception is permitted. ChatGPT conversational planning is not a license for unattended model inference. A non-Codex inference provider, model, credentials, billing ceiling and usage scope require separate owner approval.

## Task lifecycle and authorization

1. **Propose:** Create a versioned contract conforming to `task.schema.json`; record the issue and intended deliverables. A syntactically valid contract is not an authorized task.
2. **Authorize:** Main Orchestrator reconciles scope and dependencies; owner records a task-specific grant in GitHub. The executor must independently read the authoritative grant and compare task ID, repository, exact 40-hex commit SHA, execution mode, allowed paths/commands, limits, provider, network and credentials policy. A self-asserted URL or string is insufficient.
3. **Assign:** Record one exclusive writer per branch, or use a patch-only isolated workspace with no branch writes. Reviewers must be independent and must not edit implementation branches.
4. **Preflight:** Re-read current refs, grant and existing assignments; reject drift, overlapping ownership, missing safeguards, unapproved costs or expired authority. Default deny on uncertainty.
5. **Execute:** Only separately authorized modes and commands; enforce a bounded timeout, least privilege and restricted network/credentials. Initial pilot is patch-only and synthetic; no repository write token, deployment or production data.
6. **Evidence:** Produce immutable or integrity-checked patch, artifact manifest, exact revision, actual executor/model/provider, environment, command/exit-code results, resource and cost observations, failures and limitations. Publish and independently read back durable GitHub evidence without secrets.
7. **Review:** Independent reviewer assesses exact-head or exact-patch evidence and feasible checks; new revisions require renewed review. Owner separately decides acceptance, merge, downstream activation and operational changes.

Execution modes in the contract are descriptive. `read-only` and `synthetic-patch` are candidate Phase 6 modes, not blanket permissions. `synthetic-patch` produces an artifact for review; it must not push to protected or implementation branches. Any later write-enabled or deployment mode requires a separately reviewed contract revision and owner grant.

## P6-01 correction: verifiable authorization and enforcement specification

The following is a **proposed future implementation protocol**, not an executed control or a new owner grant. It supersedes ambiguous interpretations of the preceding lifecycle text. Every task must use the contract's `authorization` record and must independently verify a canonical **owner-grant-v1** record posted by the repository owner as an ordinary GitHub issue comment. A comment URL is a locator, never evidence of authority by itself.

### Canonical grant and current-state verification

An `owner-grant-v1` record is a UTF-8 JSON object inside a fenced `json` block in an owner-authored GitHub comment. It contains exactly `grant_version` (`"1"`), `grant_id` (unique opaque ID), `grant_revision` (positive integer), `task_id`, `repository`, `commit_sha`, `issue_number`, `execution_mode`, `environment`, `allowed_paths`, `allowed_commands`, `command_registry_version`, `agent_implementation`, `model_provider`, `model_id`, `network`, `credentials`, `timeout_minutes`, `cost_ceiling_cents`, `issued_at`, `expires_at`, and `state` (`active` or `revoked`). Every field must match the corresponding task-contract field byte-for-byte after JSON parsing, except `issued_at`, `expires_at`, `state` and grant identifiers, which are compared to the task's authorization metadata. Monetary amounts are nonnegative integer US cents, expressed in the schema as `cost_ceiling_cents`, avoiding floating-point comparisons. A ceiling of zero is required for this offline proposal; no external model calls or billable operations are permitted. The task authorization also pins the exact GitHub comment ID, immutable expected GitHub author login, comment `created_at`, `updated_at`, grant ID/revision, and SHA-256 digest of the exact UTF-8 canonical JSON grant payload (RFC 8785 JSON Canonicalization Scheme). The GitHub API comment ID and authenticated author identity, not self-declared text, establish attribution.

Before any work, the coordinator fetches the comment directly using GitHub API, checks authenticated author against the repository owner's current approved identity, checks the issue and repository, parses one unambiguous fenced JSON record, canonicalizes it per RFC 8785 and checks the digest and recorded timestamps. A modified or deleted comment, changed owner identity, mismatched comment ID, missing record, conflicting duplicate grant, revoked grant, stale revision, or untrusted API response is BLOCKED. Check `issued_at <= current trusted UTC time < expires_at`; expiration must be at most 24 hours after issuance for the MVP. Re-fetch the grant and a separately owner-controlled revocation registry immediately before dispatch and before any privileged phase. The registry is a GitHub issue thread chosen by the owner in the task's `authorization.revocation_registry_ref`; if missing, unreadable, ambiguous, or reporting a matching grant ID/revision as revoked, STOP. The registry must be a separately authorized, authenticated owner-controlled source; a task cannot nominate its own trusted registry. A previously used `grant_id` + `grant_revision` + `task_id` tuple must not dispatch again; enforce replay protection in an external durable dispatch ledger with atomic claim and fail closed if ledger unavailable. Do not infer that a comment digest makes GitHub comments immutable.

The contract must match every scope field exactly: repository, SHA, task, issue, execution mode, environment, paths, command identifiers and registry version, agent implementation, provider/model, network, credentials, timeout and cost ceiling. No implicit wildcard, default expansion, inherited rights or widening by a runner. Dispatch is separately approved and still not granted by this document.

### Canonical paths and commands

`allowed_paths` contains **literal repository-relative file paths only**, never globs, directories, prefix rules or patterns. Segments must match ASCII `[A-Za-z0-9_-][A-Za-z0-9._-]*`, must not equal `.` or `..`, and must be separated by a single `/`. Reject leading/trailing slashes, repeated separators, backslashes, whitespace, percent-encoded escapes, Unicode normalization ambiguity, control characters, device names where applicable and case-fold collisions. Resolve paths from a verified repository root using a race-resistant filesystem API, reject all symlinks and filesystem traversal outside the checkout, and reject Git submodules or hard links where containment cannot be proved. Explicitly deny `.git`, `.github`, `AGENTS.md`, credentials, workflow configuration, and any other owner-designated protected paths even if present in a task. An exact path allowlist is not a sandbox; enforcement and adversarial cases require later authorization.

`allowed_commands` contains registry keys matching `^[a-z][a-z0-9-]{1,39}@[1-9][0-9]*# Phase 6 — Non-Codex on-demand cloud execution governance

**Status:** Proposed; effective only after owner acceptance, independent review and authorized merge.
**Milestone:** #67. **Work package:** P6-01, issue #504.
**Scope:** Contract and governance design only. This document does not authorize execution.

## Authority and boundaries

The repository's `AGENTS.md`, applicable release governance, owner grants, and existing PR assignments remain controlling. The owner retains architecture, scope, spending, merges, operational and production decisions. Main Orchestrator retains active coordination. Milestone registration, a contract file, an issue comment, or a workflow dispatch request cannot grant authority. An execution grant must be explicit, current, attributable to the owner, and bound to the task, revision, paths, operations, environment and limits. A contract is a request, not proof of authorization.

Phase 6 does not supersede Release 1.15, Release 2.0, PR #499/#500/#501 or other existing assignments, holds, certification requirements or production gates. Do not reassign their writers or reuse their implementation branches. `PUBLIC_RUNTIME_VERIFIED` must not be changed by Phase 6 design or pilot evidence.

Codex Cloud, Codex Local/Desktop, Codex CLI and indirect Codex delegation are prohibited for Phase 6. If Codex is proposed as necessary, STOP and request a fresh owner decision using a radio-button form presenting non-Codex alternatives; no implicit exception is permitted. ChatGPT conversational planning is not a license for unattended model inference. A non-Codex inference provider, model, credentials, billing ceiling and usage scope require separate owner approval.

## Task lifecycle and authorization

1. **Propose:** Create a versioned contract conforming to `task.schema.json`; record the issue and intended deliverables. A syntactically valid contract is not an authorized task.
2. **Authorize:** Main Orchestrator reconciles scope and dependencies; owner records a task-specific grant in GitHub. The executor must independently read the authoritative grant and compare task ID, repository, exact 40-hex commit SHA, execution mode, allowed paths/commands, limits, provider, network and credentials policy. A self-asserted URL or string is insufficient.
3. **Assign:** Record one exclusive writer per branch, or use a patch-only isolated workspace with no branch writes. Reviewers must be independent and must not edit implementation branches.
4. **Preflight:** Re-read current refs, grant and existing assignments; reject drift, overlapping ownership, missing safeguards, unapproved costs or expired authority. Default deny on uncertainty.
5. **Execute:** Only separately authorized modes and commands; enforce a bounded timeout, least privilege and restricted network/credentials. Initial pilot is patch-only and synthetic; no repository write token, deployment or production data.
6. **Evidence:** Produce immutable or integrity-checked patch, artifact manifest, exact revision, actual executor/model/provider, environment, command/exit-code results, resource and cost observations, failures and limitations. Publish and independently read back durable GitHub evidence without secrets.
7. **Review:** Independent reviewer assesses exact-head or exact-patch evidence and feasible checks; new revisions require renewed review. Owner separately decides acceptance, merge, downstream activation and operational changes.

Execution modes in the contract are descriptive. `read-only` and `synthetic-patch` are candidate Phase 6 modes, not blanket permissions. `synthetic-patch` produces an artifact for review; it must not push to protected or implementation branches. Any later write-enabled or deployment mode requires a separately reviewed contract revision and owner grant.

, not shell snippets. `command_registry_version` is a pinned SHA-256 digest of the owner-reviewed registry artifact. The trusted registry maps each key to a fixed executable path, immutable argv template, argument types and allowed values, environment, working directory and resource bounds. Reject unknown identifiers, arbitrary argv, shell metacharacter expansion, interpreter escape, untrusted executable replacement and registry digest mismatch. Never pass contract strings to a shell, `eval`, `bash -c`, or equivalent. The registry itself is a separately reviewed future artifact; **no registry or executor is implemented by P6-01**.

### Offline MVP, evidence transfer and receipts

Version 1.0 is strictly **offline, no inference**: `agent.implementation="none"`, `model_provider="none"`, `model_id="none"`, `security.network="disabled"`, `security.credentials="none"`, `security.github_write=false`, and `security.production_access=false`. It is a dry-run contract design for a future isolated GitHub Actions job; the GitHub Actions control plane may upload job artifacts, but the untrusted job process must not receive repository write credentials or general outbound network. The runner must not invoke remote inference or publish directly to GitHub. A separate owner-authorized publisher, outside the untrusted job and with independent least-privilege credentials, downloads artifacts, verifies their hashes and source/grant binding, and publishes a durable GitHub receipt with independent readback. If this separation cannot be enforced, block dispatch. Any network-enabled inference requires a future reviewed schema version and separate owner authorization, not an exception to this schema.

Evidence uses `receipt_version="1"` and `manifest_version="1"`. `execution-receipt.json` records task ID, grant ID/revision/digest, exact source SHA, execution environment and actual runner identity, start/end UTC times, status (`success`, `failed`, `timed-out`, `cancelled`, `blocked`), every attempted command identifier and exit code or explicit not-started reason, checks run/not run, usage/cost, and artifact-manifest SHA-256. `artifact-manifest.json` lists each artifact's exact name, byte count and SHA-256 over raw bytes, plus task/grant/source bindings; it must not hash itself. `validation-results.json` records checks, outcomes, failures and skipped checks. Read-only tasks require those three JSON artifacts; synthetic-patch tasks additionally require `changes.patch`. For early failure or timeout, emit a partial receipt and manifest with `incomplete=true`, enumerate missing artifacts and the reason, and mark the task BLOCKED/FAIL rather than PASS. If termination prevents any receipt, the external controller must produce an independently attributed failure receipt and record missing evidence. The independent publisher verifies digests, exact provenance, no secret leakage, durable retention policy and GitHub readback; retention period and publication destination require owner approval before dispatch. SHA-256 is an integrity check, not proof of correct execution.

### Validation requirements and limits

The schema uses JSON Schema **Draft 2020-12**, with `format` deliberately not used as an authorization check. URI fields use explicit anchored patterns and are independently parsed and checked by the future coordinator. The stable identifier is versioned under `https://schemas.aiqr.invalid/phase6/task/1.0` as a non-resolving identifier; the authoritative bytes are pinned by repository commit SHA and independently verified digest, never by mutable `main`. A future validator must document its implementation/version and dialect, validate against the official Draft 2020-12 metaschema, and run positive and negative fixtures covering mode-dependent patch evidence, grant mismatch/expiry/revocation/replay, path traversal, commands, missing receipts and forbidden network/inference. Such validation and negative tests have **not** been executed or authorized in this P6-01 correction. Static JSON parsing alone is not metaschema or behavioral proof.

## Threat model and control requirements

| Threat | Required design control | Remaining limitation |
| --- | --- | --- |
| Prompt injection in repository files, issues or tool output | Treat all retrieved content as untrusted data; authoritative grant is verified separately | Model may still be manipulated; do not expose privileged tools |
| Unauthorized shell commands or filesystem writes | Enforce an external command allowlist and path containment, including symlink and traversal checks | A JSON allowlist alone is not enforcement |
| Workflow token abuse | Default `contents: read` or lower; no PR write token for patch-only jobs; minimize other permissions | GitHub token permissions do not sandbox a process |
| Credential exfiltration and network egress | No secrets by default; explicit approved provider and egress destinations, redaction and isolation | Hosted-runner ephemerality does not prevent outbound disclosure |
| Unbounded cost or execution | Explicit timeout, provider budget, cancellation and usage observation | Free tiers and quotas can change; fail closed |
| Revision or assignment drift | Pin exact SHA and re-read grant, current refs and exclusive-writer records | Branch names alone are insufficient |
| Tampered or incomplete evidence | Manifest with hashes, command exit codes and durable GitHub readback | Artifact hashes do not establish independent correctness |
| Compromised dependencies or runner image | Pin dependencies and provenance where feasible; review image and supply-chain changes | Runner isolation and supply-chain assurance require separate qualification |

A workflow token restriction is an authorization control, **not** an operating-system sandbox. Runner isolation, filesystem policy, process ownership, network controls, credential exposure and cleanup require independently verified implementation and negative tests in later work packages. Never claim a provider's free tier guarantees zero cost. No secrets, cloud credentials, model keys, Docker experiments, runtime tests or workflow dispatch are authorized by this document.

## Compatibility and separation

| Existing responsibility | Phase 6 compatibility rule |
| --- | --- |
| Main Orchestrator | Coordinates and reconciles; does not grant owner-only execution authority |
| Owner | Approves scope, spending, execution, model/provider, merge and deployment |
| Existing release writer | Keeps exclusive ownership; no Phase 6 reassignment |
| Phase 6 writer | Owns only explicitly granted paths and branch; patch-only tasks do not imply branch write access |
| Independent technical reviewer | Separate from author; reviews exact revision and publishes findings |
| Senior independent reviewer | Challenges governance and material contract changes; cannot replace technical validation |
| Deployment operator and verifier | Unchanged; Phase 6 MVP excludes deployment and certification |

## Evidence and stop conditions

For every authorized task, record repository, issue/PR, grant, exact main and implementation SHAs, actual model/provider and environment, scope, commands with exit codes, test counts and outcomes, checks not run, severity findings, artifact integrity, owner decisions and blockers. For modified text require UTF-8/LF, root `.gitattributes` compliance, `git diff --check` and an independent raw-byte CRLF/bare-CR check. Publish evidence to the relevant GitHub issue/PR, read it back and return direct URLs.

STOP and report BLOCKED for missing or contradictory grants, unexpected SHA, unauthorized path or command, ownership overlap, absent required independent reviewer, insufficient isolation, unknown spending exposure, credentials outside grant, or unavailable mandatory evidence. Do not weaken criteria to obtain PASS. Static schema validation, future runtime qualification and production certification are distinct gates.

## P6-01 acceptance and downstream holds

This proposal requires owner-reviewed disposition and independent governance review at the exact PR head before any merge. P6-02 through P6-08 remain prospective and separately gated. P6-01 approval does not authorize GitHub Actions dispatch, agent inference, cloud infrastructure, Docker, dependency installation, secrets access, runtime tests or spending.
