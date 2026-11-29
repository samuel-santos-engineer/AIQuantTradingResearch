# Codex execution prompt — Release 1.15 / WP80: offline diagnostic log attribution qualification

Repository: `samuel-santos-engineer/AIQuantTradingResearch`
PR to update: https://github.com/samuel-santos-engineer/AIQuantTradingResearch/pull/479
Expected starting PR head: `75a8ea46c0630f57c192e16229beac617e5e4db9` (refresh before editing; reconcile if advanced).

## Mission

Qualify, **offline and with synthetic evidence only**, whether a future bounded Azure SCM inventory/VFS capture can defensibly attribute a startup diagnostic record to (1) the **main Research API container** running the **source-bound WP62 diagnostic image**, and (2) **one particular startup attempt**. The purpose is to enable a future staging-only image substitution and controlled diagnostic observation, not to diagnose the present 503 by inference.

## Fixed facts and constraints

- Current accepted API Linux/amd64 child: `sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3`; exact Worker source revision and message vocabulary **UNKNOWN**.
- Separate WP62 diagnostic source: `c4513aebfb69afac9ecbc7633e79e69cae9e950a`; diagnostic Linux/amd64 child: `sha256:d33626a975e9f134bc0089a0d7289ed2c3afaf681747ae8485064bfd3665ba8c`. Historical receipts bind these; the diagnostic image is **not** currently authorized for substitution.
- Diagnostic source contains six fixed startup stages (`CONFIGURATION`, `TRANSPORT`, `TLS`, `STORAGE`, `LISTENER`, `SERVING`) and a listener-start marker. Presence in source is not proof of a particular Azure execution.
- Prior SCM listing and single VFS read succeeded, but neither bound a record to the main container and a startup attempt. No old discarded bytes may be reconstructed or reclassified.
- Baseline: 94 WP80 + 10 WP75 + 20 WP62 focused tests passed; four Windows opt-in skips. `DIAGNOSTIC_CAPTURE_READY=false`; `API_HEALTH_ACCEPTED=false`; `PUBLIC_RUNTIME_VERIFIED=False`; `liveAttemptReady=false`.
- **No Azure, SCM, registry, Docker, credentials, health checks, quota checks, image build, publication, deployment, restart, log reads, or other live operations.** No production/UI/data/import changes. Keep PR #479 **OPEN/UNMERGED**. Do not change the accepted staging image.

## Work plan

1. Inspect the latest PR #479, the append-only WP80 evidence document, existing `eng/azure-cli/r1.15-qualification/wp80_diagnostic_error.py` and tests, and WP62/WP75 receipts. Preserve existing contracts and evidence. Work on the PR branch; reconcile safely if its head advanced.
2. Identify, using tracked source and public documentation if needed, the **actual metadata fields available** from the planned SCM inventory/VFS route and any independently trustworthy runtime/container/start-attempt evidence. Separate *documented*, *historically observed*, and *hypothetical* fields. Never invent container IDs, instance IDs, image digests, startup timestamps, or a log schema. A filename, modified timestamp, or stage-marker text alone must **not** prove container role, image identity, or attempt identity.
3. Implement a small **pure, offline, fail-closed attribution evaluator** (in existing WP80 helper if appropriate) with a fixed-schema, fixed-enum output and bounded inputs. It must distinguish independently: `mainContainerBound`, `diagnosticImageBound`, `startupAttemptBound`, `recordWithinAttempt`, and `diagnosticCaptureReady`. Only return ready when all required bindings are supported by explicit, consistent evidence. Unknown/conflicting/missing evidence => not ready, with fixed reason categories. Do not expose raw logs, filenames, URLs, credentials, image strings from untrusted payloads, or exception details in output. Do not turn any evaluator result into permission to perform live actions.
4. Design synthetic positive and negative cases: valid single-instance evidence; missing role metadata; non-main/sidecar record; accepted-vs-diagnostic image mismatch; no immutable image binding; multiple containers or instances; conflicting instance/container IDs; missing or ambiguous startup-attempt ID; stale or future timestamps; clock skew; log rotation; reused file across restarts; overlapping attempts; marker from a previous attempt; malformed/oversized metadata; duplicate keys; forged marker text; invalid UTC timestamps; and a legitimate stage error that still lacks attribution. Assert `diagnosticCaptureReady=false` whenever any essential binding fails.
5. Critically determine whether the **actual SCM inventory/VFS contract can ever supply sufficient evidence**. If it cannot, say so explicitly and define the *smallest additional trusted source* needed (e.g., a separately verified platform container/instance/attempt identifier or a source-bound, attempt-specific marker emitted by the diagnostic app). Do not implement a speculative Azure adapter or silently weaken requirements to make a positive test pass. A positive test may use clearly labeled synthetic trusted metadata, not claim Azure supplies it.
6. Produce a concise, executable **future staging diagnostic observation protocol**: immutable image-only substitution target, preserved accepted-image rollback reference, explicit pre/post runtime identity and attempt boundaries, one bounded read path with attribution checks, maximum sizes/timeouts, abort conditions, and rollback if health remains bad. Label all future live steps **PROPOSED / NOT AUTHORIZED**. No automated restart, fallback, retries, or extra log selection. Avoid another generic log-reading cycle.
7. Append findings, evidence classifications, test results, unresolved gaps, and next decision to `docs/roadmap/release-1.15/RELEASE_1.15_WP80_API_STANDALONE_ACCEPTANCE.md`. Update PR #479 description accurately. Do not rewrite historical observations or assert a root cause. If capture readiness is not demonstrable, retain `DIAGNOSTIC_CAPTURE_READY=false`.

## Validation and delivery

- Run focused WP80, WP75 and WP62 unittest suites, preserving platform-specific opt-in skips; run Python syntax, UTF-8/LF/no-BOM, Markdown and `git diff --check` checks.
- Report exact test totals, skips, modified files, PR head, and **zero live-operation counts**.
- Keep changes limited to offline helper/tests and append-only WP80 evidence (plus PR description). No application startup code changes, no deployment script modifications, no PR merge.
- Final response should clearly distinguish: **what is provable now**, **what is synthetic only**, **what additional trusted binding is required**, and **the single next separately approvable action**. Preserve `API_HEALTH_ACCEPTED=false`, `PUBLIC_RUNTIME_VERIFIED=False`, `liveAttemptReady=false` until real acceptance evidence exists.
