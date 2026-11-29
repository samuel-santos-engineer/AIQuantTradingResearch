# Codex execution prompt — Release 1.15: Simplified Research API Recovery and REST Integration

## Mission

Resume implementation after WP80 PR #479 was squash-merged into `main` at `8db2f908e7a691b9b05ce825b4e5f5dd8c877f69`. This is an **internal research lab**, not a production service for external customers. Simplify the critical path: make the .NET Research API start, prove the REST/JSON interface to Streamlit locally, build source-bound images, deploy only to the existing staging services, and verify BTC/USD and ETH/USD chart behavior. Stop expanding the WP80 log-forensics work. Keep existing research functionality, data provenance, authentication and rollback safeguards.

## Operating principles

- First inspect current `main`, relevant scripts/tests, and merged WP80 evidence. Do not assume paths or endpoints beyond those verified in source. Create a new focused branch and PR; do not reopen PR #479.
- Prefer a **single end-to-end execution** with objective, observable gates, rather than a new PR or approval for every log read or test. Run safe local commands autonomously. A failing gate should lead to a concrete fix and rerun of that gate; do not advance with false PASS status.
- Keep Research API and Streamlit as separate processes/services communicating through ordinary HTTP REST and JSON. Retain the existing API-key mechanism; do not log or echo secrets.
- Preserve production untouched. Staging only: API `aiqr115researchstagingwus27f5eabb5`, UI `aiqr112wp05wus27f5eabb5`, resource group `rg-aiq-r112-wp05-wus2-7f5eabb5`, subscription `7f5eabb5-80f5-4369-88be-b14a6de763f1`. API port 52731; UI port 8501. Confirm these against current tracked configuration before operations.
- Preserve the accepted API image digest `sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3` and the currently configured UI image as rollback references. The old API's exact source revision remains UNKNOWN; do not claim otherwise.
- No silent Azure mutations. Before any live staging image/configuration write, present a concise checkpoint showing target, old value/digest, new image/digest, rollback command and test plan, and wait for explicit owner approval. After approval, perform only the scoped staging changes. No production, quota or resource-plan changes. If no approval is available, complete all local gates and leave deployment BLOCKED with exact next command.
- Never invent cloud dataset presence. Use real cached historical BTC/ETH data where already available and authenticated, or clearly labeled local fixtures for contract tests. Do not pass fixture charts off as cloud acceptance.

## Step-by-step objective gates

Use the gates below **in order**. Each gate must produce a compact machine-readable receipt plus a human-readable log entry. A gate is PASS only if all listed observable assertions pass. On failure, capture sanitized evidence, fix the immediate cause if within scope, and retry locally; otherwise mark BLOCKED with one concrete unblock action.

### G0 — Baseline and reproducibility

1. Confirm PR #479 is merged, checkout current `main`, record full commit SHA, working-tree state, tool versions and test commands.
2. Identify actual Research API entrypoint, bootstrap, Dockerfile, REST endpoints, required environment variable **names only**, Streamlit client configuration and relevant existing tests.
3. Record current local image/build provenance and staging image references from tracked evidence; distinguish historical receipts from live state.

**PASS:** source checkout and build/test entrypoints are identified, no unstated source/image assumptions, and baseline receipt is written.

### G1 — Research API starts locally

1. Run the API locally, first directly where practical, then using the project's supported Docker path if available. Use safe local configuration; do not pull credentials into logs.
2. If startup exits 1, capture a sanitized exception category and stack-frame locations in local developer logs. Fix the actual startup defect in application/bootstrap/configuration code; avoid masking errors with unconditional `200` health responses.
3. Verify a live local `GET /health` returns expected status/body, process stays alive, and listener binds to the configured port. Include a negative test for a missing required dependency if appropriate.

**PASS:** API starts reproducibly, listener and `/health` succeed, and startup failures produce actionable sanitized local diagnostics.

### G2 — REST/JSON contract and Streamlit local integration

1. Run API and Streamlit as separate local processes. Validate authenticated REST requests for BTC/USD and ETH/USD against the actual repository-defined endpoint(s), HTTP status, JSON shape, UTC timestamps, OHLC numeric types, ordering and error responses.
2. Check API-key behavior (valid and invalid/missing credentials) without printing keys. Test network/API failure behavior in Streamlit.
3. Exercise BTC → ETH → BTC navigation and chart behaviors (candles, SMA, C# indicators where implemented, volume-unavailable handling, zoom/pan and return-to-live). Distinguish local fixture verification from real dataset verification.

**PASS:** Streamlit obtains chart data through HTTP/JSON, authentication and error behavior are verified, and BTC/ETH interactions work locally.

### G3 — Reproducible source-bound staging candidates

1. Build API and UI images from the exact validated Git tree, using the repository's Dockerfiles and Linux/amd64 target. Do not substitute the older WP62 diagnostic image as a production candidate merely because its logs are richer.
2. Record source commit/tree, Dockerfile and bootstrap hashes, build context, tool versions, image index/child/config digests, platform, and an immutable source-to-image mapping. Run smoke tests against the candidate images locally.
3. Prepare a staging-only change manifest showing currently configured values (read only if authorized), proposed immutable digests, exact rollback references, and safe commands. Do not change Azure yet.

**PASS:** both image candidates are source-bound and locally smoke-tested, with a complete rollback manifest. If image publication requires credentials/approval, mark the publication substep BLOCKED rather than claiming a published image.

### G4 — Staging deployment and API-first verification (explicit approval checkpoint)

1. Request owner approval for the exact staging image-only substitution. On approval, deploy the API candidate first and verify configured digest, process startup, `GET /health` and authenticated BTC/ETH REST endpoints. Do not infer image identity from a tag alone.
2. If API acceptance fails, collect a bounded sanitized startup error, perform at most the approved local correction/deployment loop, and use the recorded rollback procedure when needed. Do not restart or reread logs indefinitely.
3. After API passes, deploy/verify the UI candidate and perform browser-level BTC → ETH → BTC checks against authenticated API data. Preserve existing keys, ports and TLS settings unless a separately justified and approved change is needed.

**PASS:** verified staging API health, authenticated BTC/ETH response and browser chart behavior from deployed source-bound images. Otherwise mark BLOCKED/FAIL accurately, with rollback state and minimal next action.

## Traceable step-by-step execution log (mandatory)

Create or update a single execution log at `docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_EXECUTION.md` and machine-readable companion `docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_GATES.json` (or repository-consistent equivalent if those paths conflict). Keep records **append-only for attempts**; never overwrite a failure with a later success.

For each gate and attempt, record:

- `gate_id`, `attempt`, `started_at_utc`, `ended_at_utc`, `status` (`PASS`, `FAIL`, `BLOCKED`, `SKIPPED`), `source_commit`, `environment` (`local`, `staging`).
- `objective`, `commands_or_test_ids` (redacted, reproducible), `expected`, `observed`, `exit_codes`, `test_counts`, `evidence_paths` and optional hashes, `changed_files`, `mutations`, `rollback_state`, `next_action`.
- The exact REST path/method, HTTP status, validated response-schema summary and whether data is **fixture**, **local cached**, or **verified staging**; never dump tokens, keys, full credentials, raw sensitive logs or entire datasets.
- For Azure operations: target resource, pre/post image **digest**, operation result and rollback outcome. For no-operation phases, explicitly record zero Azure changes.
- A short **gate summary table** at the top: G0–G4, current status, latest evidence link, blocker. No PASS from historical evidence alone.

Make the JSON schema strict and test it offline with at least one PASS, FAIL and BLOCKED fixture. Ensure paths and evidence are portable, hashes are deterministic, and timestamps use UTC. Keep logs concise enough for human review and for Codex to collect automatically. Store no secrets.

## Deliverables and completion

- A new PR containing the minimal application/bootstrap fixes, focused REST/Streamlit tests, and the two gate-log artifacts. Prefer one coherent PR; don't split into multiple governance PRs.
- Test and smoke-test commands with counts, exact failures, and actual statuses for G0–G4.
- A concise final report: what was fixed, which gates passed, what is blocked, image/source digests, whether staging changed, and the **single next action**.
- Keep `API_HEALTH_ACCEPTED=false`, `PUBLIC_RUNTIME_VERIFIED=False`, and `liveAttemptReady=false` unless corresponding **new verified live evidence** warrants updating them. `DIAGNOSTIC_CAPTURE_READY` is not a prerequisite for local REST integration.

Do not delay local API recovery for perfect historical image attribution or more unsupported SCM media-type probes. The objective is a working, testable internal research lab, with a small auditable execution trail.
