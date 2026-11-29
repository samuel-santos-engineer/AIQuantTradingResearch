# AIQuantTradingResearch contributor instructions

Follow repository governance, including `docs/governance/REPOSITORY_LF_LINE_ENDINGS_POLICY.md`.

For every Codex or AI-authored change:
- Write all new and modified text files as UTF-8 with LF (`\n`) line endings, including PowerShell, Markdown, source code, configuration and test files.
- Respect root `.gitattributes`; do not generate CRLF or mixed line endings.
- Run `git diff --check` and separately check changed text files for CRLF before committing or opening a PR.
- Do not reformat unrelated files or change historical artifacts solely to normalize line endings.
- Preserve existing governance, release boundaries, and scoped approval requirements.

## Mandatory GitHub coordination and evidence reporting

This protocol applies to Codex Local, Codex Cloud and other AI-assisted repository work. GitHub is the authoritative coordination and evidence platform; session completion alone does not establish acceptance.

- Before execution, refresh main, record its exact commit SHA, and read the assigned issue, applicable authorization comments, relevant PRs, and governing documents. Verify the authorized scope and dependencies; stop and report conflicting or missing authority.
- For authorized implementation, use a dedicated branch and PR, preserving scoped file ownership. For review-only work, do not modify implementation branches or files.
- Publish complete execution evidence to the corresponding PR or issue. For independent reviews, publish an ordinary comment on each reviewed PR, identifying the reviewed head SHA; do not substitute a formal approval. For work without a PR, use the assigned issue. Avoid duplicate reports and link shared evidence where appropriate.
- Include issue and PR identifiers, baseline and exact implementation or reviewed commit SHAs, scope and governance compliance, findings by severity, PASS/FAIL/BLOCKED recommendation, exact validation commands, exit codes, test counts and results, and remaining blockers, owner decisions and downstream readiness.
- Include root .gitattributes compliance, git diff --check, and an independent byte-level check of changed text for strict UTF-8, CRLF and bare CR, including PowerShell where applicable. Distinguish checks actually executed from checks not executed.
- Clearly distinguish independently verified evidence, reported evidence and unavailable evidence. Do not claim acceptance, successful CI, runtime qualification or infrastructure verification without supporting evidence.
- Verify publication by retrieving the posted evidence and return direct GitHub URLs in the final session response. If GitHub access or publication fails, report the failure explicitly and return the complete evidence in the session response for manual handoff.
- Evidence publication is not authorization to merge, formally approve, close issues, change governance, authorize downstream work, install dependencies or perform infrastructure changes. Existing scoped authority and explicit owner approval requirements remain controlling. Do not publish secrets or sensitive data.
- Before archiving a completed session, preserve material execution and review evidence in GitHub and confirm the relevant acceptance decision. Keep unresolved work available for corrections.

## AI engineering session lifecycle and orchestration

GitHub remains the durable source of truth. Session history is useful working context, not authority. The owner retains architectural decisions, priorities, scope grants, merge and operational approvals. The following roles do not create new execution authority.

### Roles and separation of responsibilities

- **Main orchestrator (ChatGPT project session):** coordinate architecture decisions, release dependencies, work-package scopes, progress and evidence across Codex Cloud and Local. Maintain a current task/PR/head/status/blocker register, reconcile conflicting evidence, prepare scoped prompts and escalate unresolved decisions to the owner. Use GPT-6 Astra for difficult architectural or technical corner cases when available and selected by the owner; routine coordination may use a less costly model.
- **Senior independent orchestration reviewer (separate ChatGPT session):** use GPT-6 Astra when available and selected by the owner. Independently challenge architecture, proposed authority, implementation and review evidence, dependencies, acceptance criteria and corrective prompts. Propose specific revisions and fixes to Codex tasks through the main orchestrator, with evidence references, severity, scope and validation criteria. Do not silently modify branches, grant authority or direct deployment. This role must not be the author of the work it independently reviews.
- **Codex Cloud implementation sessions:** own assigned work packages and scoped PR branches, implement and validate within authority, and publish evidence.
- **Independent Codex review sessions:** inspect exact revisions, independently reproduce feasible tests and publish findings. Do not write to implementation branches. Senior orchestration review complements rather than replaces these technical reviews and actual qualification.
- **Codex Local and operator sessions:** perform host-specific verification, certification or separately authorized operations in the required environment. Do not claim Cloud execution as local evidence.

Model names express an owner preference, not a guarantee of availability or capability. Record the actual model if known, otherwise unknown; never claim Astra was used without evidence. If the requested model is unavailable, disclose this and obtain owner disposition before substituting it for a required senior review. No paid upgrade, new service or automated cross-session control is implied. The owner may manually relay prompts and receipts; do not claim direct session access or task execution without verified capability.

### Session lifecycle and parallel development

- Start a dedicated session for each new work package or distinct responsibility. Reuse the implementation session for corrections to its existing PR and reuse its separate reviewer for re-review. Use a fresh session with a structured handoff if context is stale, unreliable, unavailable or materially changed. Never rely on session continuity instead of refreshing main and the exact PR head.
- Maintain one active writer per PR branch and explicit non-overlapping file ownership across parallel implementation tasks. Freeze shared interfaces before dependent implementation; distinguish design, implementation, integration and acceptance dependencies. Use isolated checkouts or branches; do not disturb another task's worktree or runtime. Stop and escalate overlap, changed contracts, stale evidence or missing authority.
- Prefer a small bounded execution wave (normally three or four concurrent Cloud tasks as a planning default, not a mandatory quota). Adjust for dependencies, integration risk, owner priorities and usage limits. Do not start downstream work without its required grants. No additional spending is authorized.
- The main orchestrator reconciles published results; the senior reviewer independently challenges material decisions and proposes revisions. Route corrections to the assigned implementation owner and require independent re-review at the revised head. A prior PASS does not automatically transfer to changed code. Escalate disagreements to the owner; do not resolve them by weakening acceptance.
- Archive only after durable evidence and acceptance disposition are recorded; retain unresolved tasks for correction. A replacement session must receive issue/PR references, current baseline/head, role, authority, dependencies, evidence links, blockers and next action.

### Standard completion receipt

In addition to the complete GitHub evidence required above, every implementation, review, orchestration or operator task must return a concise handoff (use not applicable or unknown explicitly rather than inventing values):

- Repository; release/work package; issue and PR identifiers.
- Session role; actual execution environment; actual model if known.
- Status: PASS / FAIL / BLOCKED, with the exact scope of that recommendation.
- Refreshed main SHA; exact implementation/reviewed head SHA (or not applicable).
- Validation summary: executed checks, outcomes/counts and checks not executed.
- Direct verified GitHub evidence URL(s), or publication failure and manual handoff.
- Remaining findings/blockers; owner decisions and next authority required.
- Proposed next action and responsible session.

The receipt is a handoff, not a substitute for complete evidence, independent acceptance or owner authorization. Orchestration-only discussion without an assigned repository task may remain in chat; material approved decisions and task evidence must be recorded in the appropriate repository authority or PR/issue before dependent execution.
