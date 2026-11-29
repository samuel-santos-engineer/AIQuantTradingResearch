# Codex Prompt — Release 1.15 G4: Azure Research API Startup Compatibility

Repository: `samuel-santos-engineer/AIQuantTradingResearch`
Existing PR: https://github.com/samuel-santos-engineer/AIQuantTradingResearch/pull/480

## Mission
Identify and fix the **first demonstrated** incompatibility between the locally working Research API and Azure App Service Linux staging startup. Keep this a focused engineering task, not another general log-forensics work package. Work on the existing PR #480 branch; do not merge it.

## Established facts (do not re-investigate without new evidence)
- G0/G1/G2/G3 passed: local Research API, authenticated REST, Streamlit BTC/ETH browser, published Linux/amd64 candidates and rollback receipts.
- G4 staging candidate failed health (two HTTP 503 observations, one without status), then the original API image was restored and image configuration read back. Post-rollback health remains unverified.
- All ten declared staging settings matched in one read-only Azure CLI projection; `AIQ_RESEARCH_API_KEY` was present. No secret values were output. Stored settings are **not** proof of effective container environment or key validity.
- Exact local candidate image ID `sha256:fefdccc43d8dec7c7b290813967fd29c936e9d95ffa30ed155d2dadd1a768393` is recorded in PR #480; verify receipts before reusing identifiers.
- Seven synthetic startup variations yielded fixed failure stages. In particular missing or nonzero managed-role marker yielded STORAGE; this is a **hypothesis**, not an Azure root-cause finding.
- Azure listener contract remains port 52731; `AIQ_RESEARCH_LOCAL_PORT` is only for local non-platform-HTTP use.
- `API_HEALTH_ACCEPTED=false`, `PUBLIC_RUNTIME_VERIFIED=False`, `liveAttemptReady=false`.

## Scope and authority
Allowed: inspect tracked source and existing evidence, use public Microsoft documentation where needed, modify Research API startup code and narrowly relevant tests, run local .NET/Python tests and **owned local** Docker fixtures, append evidence and commit/push to PR #480. No live Azure/SCM/registry operations, settings reads, health calls, restarts, image pushes or staging deployments in this task. No production changes. Do not expose secrets, key bytes, full environment dumps, private paths or raw sensitive logs. Do not change provider data or licensing policy.

## Work plan

### 1. Trace the actual startup path
- Inspect `src/AIQuantTradingResearch.Worker/ResearchSnapshotEndpoint.cs`, `ResearchStorageBoundary.cs`, `container/release_1_15/research-bootstrap.sh`, `container/release_1_15/research-api.Dockerfile` and their relevant tests.
- Build a concise startup dependency map: bootstrap mode → configuration → transport/TLS → storage/managed-role check → listener → `/health`.
- Separate explicit app settings, platform-injected variables, filesystem/UID permissions, bind address/port and key parsing.
- Check the **documented** App Service Linux custom-container contract for platform variables; do not assume `WEBSITE_INSTANCE_ID` or any other marker always exists, has a particular value, or is safe to spoof as an app setting.

### 2. Reproduce realistic Azure-like conditions locally
- Use the exact locally available candidate image only if its digest mapping is verified; otherwise build from a recorded commit and state the difference.
- Run network-isolated, disposable Docker tests with the declared staging setting **names** and safe synthetic values. Vary one runtime assumption per case: missing/opaque platform identity, non-root filesystem permissions, ephemeral writable path, missing/uninitialized data, platform HTTP listener, port 52731 and bootstrap serve mode.
- Record exit code, fixed startup stage, and health status only; no raw secret/environment output.
- Distinguish genuine application failures from host-specific or fixture-induced failures. Do not call a synthetic failure the proven Azure cause.

### 3. Implement the smallest justified correction
- Fix only an incompatibility that is demonstrably inappropriate for Azure Linux custom containers and reproducible locally. Prefer robust application behavior over setting/spoofing undocumented platform variables.
- Preserve key authentication, fail-closed handling of genuinely invalid configuration, private storage isolation, fixed-stage safe diagnostics and Azure port 52731.
- If no concrete defect is demonstrated, **do not invent a fix**. Record the blocker and one specific evidence requirement needed next.
- Add regression tests for the corrected behavior and adjacent failure paths. Avoid broad refactors or new observability frameworks.

### 4. Validate local REST and UI compatibility
- Run targeted .NET startup/storage tests, the gate-receipt schema suite and relevant Python/Streamlit tests.
- When feasible, run owned local Docker smoke: `GET /health` → 200 `Alive`; authenticated research snapshot returns expected JSON or the documented `503 DATASET_NOT_READY` with an intentionally empty store. A dataset-not-ready response must not be confused with process/health failure.
- Preserve BTC volume, ETH OHLC-only and chart navigation behavior. Do not claim staging or live dataset acceptance from fixtures.

### 5. Append objective gate evidence to PR #480
Update, **append-only**, these existing paths:
- `docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_EXECUTION.md`
- `docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_GATES.json`

Add the next sequential G4 attempt with UTC start/end, exact source SHA, environment, objective, commands/test IDs, expected vs observed, test counts and exit codes, changed files, immutable image IDs where applicable, Azure mutation count **0**, rollback baseline, status `PASS`/`FAIL`/`BLOCKED`, and one concrete next action. Preserve earlier failed attempts. Ensure JSON satisfies `tests/runtime/release_1_15/test_recovery_gate_receipts.py`.

**Objective gates for this task:**
- **G4-A (diagnosis): PASS** only when one startup assumption is tied to exact code and a repeatable local test; otherwise BLOCKED with the missing evidence specified.
- **G4-B (correction): PASS** only if a minimal fix and regression test pass; otherwise BLOCKED, with no speculative change.
- **G4-C (local compatibility): PASS** only when focused suites and local API health/REST smoke pass; otherwise FAIL/BLOCKED with exact failing test IDs.
- **G4-D (staging readiness):** report `READY_FOR_SEPARATE_APPROVAL` only if A–C pass and an immutable image build/publication and rollback plan is written; otherwise `NOT_READY`. This is **not** Azure acceptance and does not authorize staging changes.

If the current JSON schema supports only G4 attempt status, express subgate outcomes in the attempt's expected/observed and execution Markdown rather than inventing incompatible JSON fields.

## Delivery
- Commit and push focused code/tests/evidence to existing PR #480; leave it **OPEN/UNMERGED**.
- Report the exact defect (or clearly say `ROOT_CAUSE_UNVERIFIED`), source commit, changed paths, local tests passed/failed/skipped, each G4 subgate outcome, and the next actionable step.
- Do not claim the Azure 503 is resolved without a future approved staging health test. Keep `API_HEALTH_ACCEPTED=false`, `PUBLIC_RUNTIME_VERIFIED=False`, `liveAttemptReady=false`.
