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
