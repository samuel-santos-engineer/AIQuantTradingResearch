# Codex prompt — Release 1.15 WP80: SCM logstream response-contract review

Repository: `samuel-santos-engineer/AIQuantTradingResearch`
Existing review vehicle: https://github.com/samuel-santos-engineer/AIQuantTradingResearch/pull/479

## Objective

Determine **offline** why the most recent SCM logstream capture returned HTTP 200 with an unsupported media type, and design the smallest safe, bounded follow-up capture **without making any Azure request in this work session**. The immediate objective is a documented, testable protocol/media/authentication classification, not a restart, redeployment, or claim that the API is healthy.

## Current evidence (preserve distinctions)

- Accepted Research API image configured in Azure staging: `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3`.
- API port setting `WEBSITES_PORT=52731`, startup command empty; actual process listener and runtime image identity remain unverified.
- API `/health` previously returned HTTP 503 `text/html`, not `200 Alive`, after ~21.9 seconds; earlier 403 and timeouts are distinct observations.
- Owner previously supplied main-container exit-code-1 evidence; root cause unknown.
- A direct ARM `POST /containerlogs` attempt timed out without an HTTP status.
- Most recent SCM logstream GET returned HTTP 200 with an **unsupported media type**. Its body was **not read**, and the guarded restart was **skipped**. No Azure changes occurred.
- PR #479 is open/unmerged; latest existing evidence and offline tests are authoritative. Preserve all historical observations and owner edits.
- `API_HEALTH_ACCEPTED=false`, `PUBLIC_RUNTIME_VERIFIED=False`, `liveAttemptReady=false`.

## Work instructions

1. Fetch/review PR #479, current branch/main state, and existing WP80 diagnostic classifier, tests, and evidence. Do not merge PR #479. Work on its existing branch if safely available; otherwise use an isolated worktree/branch and update the same PR only if branch ownership and clean state permit. Never overwrite unrelated edits.
2. Review authoritative Microsoft App Service/Kudu SCM logstream documentation and any installed SDK/CLI implementation **offline** (local source, cached docs, or documentation already in repository). If up-to-date docs cannot be consulted offline, state the uncertainty; do not use live Azure endpoints to compensate. Determine whether the chosen URL is a websocket, server-sent event, chunked HTTP stream, plain-text stream, or another protocol; identify expected success statuses, supported media types, redirects/upgrades, and authentication behavior. Do not infer a protocol solely from HTTP 200.
3. Audit the previous capture adapter's exact request route, headers, accepted media handling, auth indicator handling, response-body-read guard, timeout/size limits and cleanup. Distinguish **SCM authentication** from the Research API's `AIQ_RESEARCH_API_KEY`; do not expose or request either credential. Inspect only source code and sanitized metadata already recorded, not discarded historical response bytes.
4. Create a small **pure offline classifier** (prefer extending existing `eng/azure-cli/r1.15-qualification/wp80_diagnostic_error.py` and tests) for status/media/authentication/upgrade indicators. Accept only bounded synthetic metadata and output fixed enums. Forbid emitting raw headers, cookies, tokens, URLs with query secrets, response bodies, hostnames, identifiers, or arbitrary server strings. Classify unknown/ambiguous responses as `UNKNOWN` or `UNSUPPORTED`, never as successful log capture. Handle 200 with unrecognized media, 401/403, redirects, 101 upgrade, common content-type parameters, and absent/contradictory headers. Do not automatically authorize retries, follow redirects, authenticate, or read a body.
5. Add fake-only tests covering exact supported/unsupported contract cases, metadata caps, malformed inputs, confidentiality/noninterference, and no network/process/file side effects. Run focused existing WP80 tests and new tests; report exact counts.
6. Propose **one** future separately authorized bounded capture route only if the contract is established. Specify exact route/method/protocol, required authentication class (not secret), expected media/status, short deadlines, maximum transient capture bytes/lines, safe redaction/classification, cleanup, and hard-stop conditions. If no reliable route is established, document the missing evidence instead of guessing.
7. Append findings and test results to `docs/roadmap/release-1.15/RELEASE_1.15_WP80_API_STANDALONE_ACCEPTANCE.md` in PR #479. Keep the PR open/unmerged. Summarize what is verified, unknown, and what explicit next authorization would be required.

## Non-negotiable limits

- **ZERO live Azure/SCM requests** in this pass; no quota checks, health retries, browser probes, registry/provider/data access, new streaming connection, or credential reads.
- **ZERO Azure mutations**: no restart, deployment, image/port/startup/key/auth/logging/storage changes. Do not change the UI or production app.
- No speculative fix or application rebuild. No new generic diagnostic framework or dependency unless essential and justified.
- No raw log content, auth challenges, headers, credentials, error bodies, identifiers, or sensitive data in output, tests, commits, or PR.
- Preserve acceptance flags as false. The offline classification does not establish the cause of exit code 1 or HTTP 503.

## Deliverable

Update the existing PR #479 with the narrow offline source review, pure classifier/fake tests (only if warranted), append-only evidence, and a precise recommendation for a single future capture. Leave PR open for owner review. Return PR link, changed paths, test counts, exact live-operation inventory (`0`), conclusions and unresolved limitations.
