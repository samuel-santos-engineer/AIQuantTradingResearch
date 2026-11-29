# Release 1.15 — Authenticated storage response distinction

## Mission and authority
Continue existing open PR #480 in `samuel-santos-engineer/AIQuantTradingResearch`. Implement and qualify a minimal local-only distinction between rejected storage and unavailable historical data in the Research API. Commit and push focused changes to the existing PR branch; do not merge. No Azure, SCM, provider, registry publication, deployment, restart, key rotation, remote shell or live data import is authorized. Preserve original staging, parallel lab, Streamlit and production. Use synthetic local fixtures only.

## Established baseline
- Evidence head: `bc451bedf3b9dc717d5d3ba9e2df8997088752e9`. Verify current branch/head and reconcile any newer evidence before editing; do not overwrite concurrent changes.
- Parallel app `aiqr115-parallel-lab-wus2-7f5eabb5` previously returned HTTPS 200 `Alive`; authenticated BTC/USD and ETH/USD both returned schema-validated 503 `DATASET_NOT_READY`. These are historical observations, not current health or running-image attestation.
- Last recorded configured liveness child: `sha256:a6c05c989ebfff7c6a616ca8e6a598308bf9bf8d0bb49fb8c11af7f866e12b38`.
- The existing response conflates missing data and storage guard rejection. The actual live storage outcome is unknown.
- Cloud Shell connected but the expected site identity and UID 1654 were not verified. No storage probe ran, no scratch file was created, and no Azure mutation occurred. Eight receipt tests passed.

## S0 — Contract and source inspection
Inspect `ResearchSnapshotEndpoint.cs`, `ResearchStorageBoundary.cs`, Worker startup/source capture, existing storage probe, snapshot DTO/error schema, Streamlit REST client, relevant tests and release governance. Identify the actual code path where storage rejection and missing source become indistinguishable. Define fixed authenticated outcomes:

| Condition | HTTP | Error code |
|---|---|---|
| Existing storage guard rejects the environment or storage cannot be safely qualified | 503 | STORAGE_UNAVAILABLE |
| Storage qualified but required dataset absent/not ready | 503 | DATASET_NOT_READY |
| Qualified dataset available | 200 | Existing snapshot DTO |
| Authentication fails | 401 | Existing authentication contract |

Preserve existing request validation semantics and precedence. Authentication must precede disclosure of storage state. Keep anonymous `/health` independent of storage and data readiness, returning the existing literal `Alive` when serving. Preserve request correlation and bounded DTO schema. Check whether error-code enumeration/versioning or client compatibility requires a minimal coordinated change. Do not silently break strict clients. If governance or contract compatibility prevents this additive distinction, record the exact blocker and stop rather than inventing authority.

PASS: source-linked decision table, compatible contract and test plan recorded. Otherwise BLOCKED.

## S1 — Minimal implementation
Reuse existing storage qualification logic; do not weaken identity, UID, private-root, mount, permissions, TLS or authentication guards. Carry a typed, fixed internal storage outcome from the real Worker qualification/source initialization into the authenticated snapshot path. Prefer capturing the existing bounded startup qualification result rather than repeating expensive or write-producing probes on each request. If an additional check is needed, keep it bounded and within existing guard semantics; do not create new public endpoints, background polling or interactive shell requirements. Do not infer storage rejection merely from a null source or missing file. Distinguish unknown/unqualified storage from positively qualified empty storage; document any conservative classification. Handle expected storage failures without breaking liveness; do not swallow unrelated fatal errors. No raw exception messages, paths, host markers, credentials or environment values in responses or receipts. Preserve existing successful snapshot behavior and chart rendering. No new ingestion mechanism in this work package.

PASS: actual guard outcome controls the fixed error distinction, with focused source changes. Otherwise FAIL/BLOCKED with evidence.

## S2 — Regression and acceptance
Run focused .NET tests and relevant Python REST/client/chart tests, including strict DTO parsing and receipt schema tests. Add regression cases for:
- Rejected storage (exercise real guard paths where practical, e.g. wrong UID or read-only private root): authenticated 503 STORAGE_UNAVAILABLE.
- Qualified empty store: authenticated 503 DATASET_NOT_READY.
- Qualified ready fixture: authenticated 200 with existing BTC/USD and ETH/USD DTOs; preserve existing candle/volume and indicator semantics.
- Missing/invalid key: existing 401 contract regardless of storage state, with no storage disclosure.
- Anonymous health: 200 literal Alive in serving liveness mode for rejected, empty and ready storage cases.
- Existing malformed request behavior, response bounds and no sensitive diagnostic leakage.
- Streamlit client handles the additive error safely, retains existing recovery behavior and renders successful snapshots unchanged.
Use real implementation paths in tests; mocks alone cannot qualify the storage distinction. Keep test failures and reruns in evidence. Report exact commands, counts and exclusions.

PASS: all relevant tests pass and both storage outcomes are demonstrated. Otherwise FAIL/BLOCKED.

## S3 — Local container qualification
Build from the tracked Release 1.15 Research API Dockerfile/bootstrap with pinned base and source-bound build context. Use owned isolated Linux/amd64 containers, synthetic credentials and synthetic data only. Reproduce qualified empty storage and rejected storage in actual container execution, checking `/health` and authenticated snapshot error codes. Verify a ready synthetic fixture where supported by the existing qualified initialization path; do not bypass guards or invent a new import mechanism. Verify unauthorized response and existing listener/transport behavior. Clearly label simulated platform settings as local fixtures, never as Azure proof. Clean up only owned test resources.
Record source commit/tree, build context manifest hash, local image/index ID, Linux/amd64 manifest and config digest where available, and exact observed responses without secrets. Do not publish or deploy. If any required Docker case cannot run, record BLOCKED rather than claiming qualification.

PASS: local candidate is immutable and reproducibly distinguishes the two conditions, with unchanged liveness and authentication. Otherwise FAIL/BLOCKED.

## Append-only evidence and handoff
Update existing files:
- `docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_EXECUTION.md`
- `docs/roadmap/release-1.15/RELEASE_1.15_SIMPLIFIED_API_RECOVERY_GATES.json`

Inspect current strict receipt schema before adding S0–S3; extend it and `tests/runtime/release_1_15/test_recovery_gate_receipts.py` minimally if required. Preserve all prior receipts. For each attempt record UTC start/end, source SHA, expected vs observed, PASS/FAIL/BLOCKED, tests, immutable hashes where applicable, limitations, cleanup, Azure mutations=0, registry publications=0 and next action. Do not mark later gates passed when prerequisites fail. Keep historical `PARALLEL_API_HEALTH_ACCEPTED=true` observation intact without asserting fresh live health. Keep `PUBLIC_RUNTIME_VERIFIED=False` and `liveAttemptReady=false`; authenticated dataset readiness remains unverified in Azure.

Commit/push to PR #480, leave open/unmerged. Final report: PR/head, gate table, exact code changes, tests, local container results, candidate digest, blockers and next action. If S0–S3 pass, propose separate approval for publishing the exact candidate and a bounded parallel-lab-only deployment with rollback to the verified current baseline. No live action in this prompt.
