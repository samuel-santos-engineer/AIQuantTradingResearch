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

GitHub is the authority for work coordination and evidence. The owner retains architecture, priorities, scope, spending, merge and operational decisions. Evidence and session assignments confer no downstream authorization.

### Roles and separation of responsibilities

- **Standing responsibilities.** Maintain one main orchestration responsibility and one separate senior independent review responsibility across work packages. The main orchestrator coordinates scope, dependencies, assignments, prompts and evidence. The senior reviewer independently challenges architecture, authority, dependencies, acceptance criteria and evidence. The senior reviewer also challenges proposed implementation and corrective prompts when material to scope, authority or acceptance. Replace sessions through recorded handoff while retaining these standing responsibilities across packages.
- **Implementation and review.** Assigned Codex Cloud implementers make scoped changes, validate them and publish evidence. Senior and independent technical reviewers must never modify implementation branches or files while acting as reviewers. Record findings with evidence, severity and validation criteria. Route proposed corrections through the main orchestrator to the assigned implementation owner. Assign a separate reviewer for any work the proposed reviewer authored. Independent technical reviewers reproduce feasible executable checks at the exact revision. Senior review cannot substitute for technical review or actual qualification. Reviewers cannot grant execution authority or direct deployment.
- **Deployment and certification.** Cloud and Local identify execution environments. Codex Local and designated operator sessions perform host-specific verification, certification and separately authorized operations in the required environment. Never represent Cloud execution as Local evidence. Only the designated deployment operator may deploy under the owner's grant for the specific target and revision. The operator records the deployed revision, target and operator evidence. When independent certification is required, assign a separate verifier to obtain evidence for that target and revision in the required environment. Operator smoke checks are operator evidence only. Hold dependent acceptance pending the verifier's disposition.
- **Selective senior escalation.** The main orchestrator escalates material cross-package contract changes, unresolved scientific or technical validity questions, and disagreements affecting acceptance. Present the evidence, alternatives, costs, risks and decision required from the owner. Use GPT-6 Astra for senior review and difficult escalations when available and owner-selected. If a required reviewer or model is unavailable, disclose the gap and hold the affected decision pending owner disposition. Routine coordination may use a less costly model. Record the actual model or mark it unknown. No additional spending, paid upgrade, new service or automated cross-session control is authorized by this policy. Do not claim direct session access or task execution without verified capability.

### Session lifecycle and parallel development

- **Work records and manual relay.** The main orchestrator records the current task, grants, assigned writer, refs, dependencies and dispositions in the existing GitHub issue or PR. Assign scoped implementation and review sessions as needed for each package. Reuse the assigned implementation session for corrections to its existing PR and its separate independent reviewer for re-review. Use a fresh session with a recorded handoff when context is stale, unreliable, unavailable or materially changed. Always refresh main and the exact PR head. Before executing a manually relayed prompt, the recipient verifies current authority and refs against GitHub. Hold conflicting or superseded instructions and refer them to the orchestrator for reconciliation. Record a replacement session's role, scope, refs, evidence, blockers and next action in the handoff. Include issue and PR references, current authority and dependencies in that handoff. Archive only after durable evidence and authorized disposition are recorded and unresolved work has an acknowledged owner.
- **Exclusive writer and handoff.** Keep one active writer per PR branch. Pause writes before replacing the implementation session. Record the branch, exact head, outgoing and incoming writers, pending work and outgoing writer's release on the PR. If the outgoing writer is unavailable, the owner must revoke the assignment and confirm pending write jobs have stopped before transfer. The incoming writer acknowledges the assignment and verifies the exact head before writing. A resumed former writer must recheck current ownership before writing. Stop on ownership conflict or revision divergence and refer it to the orchestrator for reconciliation. The orchestrator may coordinate transfers within the existing grant. Scope changes require owner disposition.
- **Parallel work.** Use isolated checkouts, non-overlapping file scopes, frozen shared interfaces and explicit dependency grants. Do not disturb another task's worktree or runtime. Distinguish design, implementation, integration and acceptance dependencies. Stop and escalate overlap or a changed contract. Plan for three or four concurrent Cloud tasks by default and adjust for dependencies, integration risk, owner priorities and usage limits. Obtain the required grant before starting dependent work.
- **Delegated prompts.** Every delegated implementation or corrective prompt must explicitly require strict UTF-8 and LF-normalized text for all new or modified text files, compliance with root `.gitattributes`, `git diff --check`, and an independent raw-byte check for both CRLF and bare CR.
- **Current acceptance evidence.** Refresh main and the PR head before relying on prior acceptance. Require independent re-review at a revised head. If only main advances, the independent reviewer assesses intervening changes against the recorded scope, dependencies, interfaces, authority and acceptance criteria. Record the old and new main SHAs, reviewed head, affected evidence, and rationale on the PR. Suspend reliance on affected evidence until relevant independent checks pass. Carry forward unaffected evidence only with a recorded rationale. Escalate unresolved impact to the owner and hold dependent work pending disposition.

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
