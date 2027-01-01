# Hierarchical orchestration policy

This policy governs coordination under [AGENTS.md](../../AGENTS.md). GitHub is the authoritative platform for assignments, grants, decisions and evidence. The owner retains architecture, priorities, scope, spending, merge and operational decisions. Existing grants govern each implementation phase, dependency and literal file path. A roadmap, assignment, handoff, acceptance receipt or coordination decision grants no additional execution authority. Fixtures, tests, experiments, builds, deployments and other execution phases each require their applicable separate authorization.

## Standing responsibilities

- **Main Orchestrator.** Own project-wide strategy within the owner's decisions. Coordinate cross-milestone dependencies, integration sequencing, shared file scopes and interfaces, and resource contention. Handle governance exceptions by documenting the issue and referring any required exception or change of authority to the owner. Apply the default of three or four concurrent Cloud tasks across the entire project, adjusted under AGENTS.md for dependencies, integration risk, owner priorities and usage limits. This policy authorizes no additional spending or automated cross-session control.
- **Milestone Orchestrators.** Once activated, each independently owns its milestone execution roadmap, work-package sequencing, coordination of authorized sessions, local evidence reconciliation and proposals for the next owner decisions. Routine milestone-local coordination already covered by existing authority requires no additional Main Orchestrator approval. Refer shared file scopes, interface changes, dependency conflicts, resource contention and integration sequencing to the Main Orchestrator before proceeding with affected work. Refer proposed changes of authority and unresolved acceptance conflicts to the owner for recorded disposition.
- **Senior Independent Reviewer.** Retain the standing role independent of every orchestrator. Preserve the existing architecture, authority, dependency, acceptance, evidence and material prompt review duties. Senior review and independent technical review remain separate requirements. Reviewers acting in either capacity have no implementation write authority, and authors cannot independently review their own work.

## Milestone mandates

### Release 1.15

The [Release 1.15 Milestone Orchestrator](https://github.com/samuel-santos-engineer/AIQuantTradingResearch/milestone/66) independently owns the milestone roadmap and sequencing within existing owner-approved authority. Preserve the advanced WP07 hold, public NO-GO, `PUBLIC_RUNTIME_VERIFIED=False` and all existing production holds. Preserve the [T03 exclusive writer and static-only authoring grant](https://github.com/samuel-santos-engineer/AIQuantTradingResearch/issues/373#issuecomment-7444585284), including its four literal paths, independent static review, and separate authorization before any local synthetic execution. Provider selection and qualification remain subject to their existing gates. This mandate grants no release-specific execution authority.

### Release 2.0

The [Release 2.0 Milestone Orchestrator](https://github.com/samuel-santos-engineer/AIQuantTradingResearch/milestone/60) independently owns the milestone roadmap and sequencing within existing owner-approved authority. Preserve the synthetic-only scope, `PUBLIC_RUNTIME_VERIFIED=False`, the [implementation authority and serial gates](../roadmap/release-2.0/planning/IMPLEMENTATION_AUTHORITY.md), and the existing qualification, integration and development-only operator restrictions. Preserve all issue-specific paths, grants and assignments, including the [WP02-C exclusive writer grant](https://github.com/samuel-santos-engineer/AIQuantTradingResearch/issues/486#issuecomment-7441116953) and its separate fixture and locked execution gates. This mandate grants no release-specific execution authority.

## Assignments, evidence and holds

Keep one active exclusive writer per PR branch and non-overlapping concurrent write scopes. Apply AGENTS.md's recorded release, revocation, acknowledgment and exact-head controls for writer transfers. Keep existing writers and reviewers assigned until a separately recorded handoff under the applicable authority. Route corrections to the assigned writer through the responsible orchestrator. Record evidence conflicts in the relevant issue or PR. Hold affected acceptance and dependent work until the required checks resolve the conflict or the owner records a disposition under the applicable verification requirements.

Preserve all acceptance criteria, exact-head acceptance and independent revalidation requirements in AGENTS.md, including assessment of intervening main changes and re-review after an implementation head changes. Preserve production-trigger gates and operational holds. Check applicable trigger exposure before any action governed by those gates, record unverified settings and stop for owner disposition when a trigger concern prevents safe action.

## Migration and activation

Complete these steps in order and record each disposition on GitHub.

1. Open a documentation-only governance PR.
2. Obtain separate independent static review of the exact PR head. Verify the authorized paths, root `.gitattributes`, strict UTF-8, LF normalization, `git diff --check` and independent raw-byte checks for CRLF and bare CR.
3. Obtain explicit owner acceptance of the reviewed head and separate owner authorization to merge under existing production-trigger safeguards.
4. Onboard each milestone read-only. Reconcile current refs, gates, owner grants, exact write scopes, assignments, evidence, dependencies and holds against GitHub.
5. Record the outgoing and incoming coordination roles, affected scope, exact refs, active assignments, evidence, blockers and pending decisions. Require both parties to acknowledge the handoff. Reconcile conflicting or duplicate instructions before affected work proceeds.
6. Record explicit owner activation for each milestone after its acknowledged handoff. Apply the new coordination responsibilities only from that recorded activation.

The Main Orchestrator retains existing responsibilities for each milestone until its activation. Keep a single responsible coordination role for each assignment during transition. Onboarding and coordination handoffs do not transfer writer or reviewer assignments.

## Event-driven reporting

After activation, each Milestone Orchestrator updates the relevant GitHub issue or PR when a material ref, roadmap, assignment, evidence disposition, hold, dependency, resource need or owner decision changes. Report the current main and PR heads, critical path and execution roadmap, active assignments and authority references, acceptance evidence and outstanding findings, protected holds, cross-milestone dependencies, shared-resource requirements and requested owner decisions. Link to existing records to avoid duplicate instructions and identify the responsible session and the next action. Escalate cross-milestone and shared-resource changes to the Main Orchestrator and record the disposition in the affected work records.
