# Release 1.15 — WP77: Deploy accepted WP61 UI image before integration testing

## Owner decision and objective

The owner explicitly requires **all accepted images deployed before further runtime/integration testing**. Execute the staging UI image promotion now; **do not gate this image deployment on the API `/health` HTTP 403**. This is an operational deployment work package, not another planning, digest-classifier, quota, or logging investigation.

Repository: `samuel-santos-engineer/AIQuantTradingResearch`. Start from the latest `origin/main`, retaining merged PRs #470, #471, #472 and subsequent main changes. Review the latest evidence in open PR #475 and avoid overwriting its branch or unrelated work. If PR #475 is still open, add evidence to it only if safe and explicitly in-scope; otherwise create a clean follow-on PR from current main. Do not merge without owner approval.

## Exact immutable images and targets

- Staging UI app: `aiqr112wp05wus27f5eabb5`.
- Staging API app: `aiqr115researchstagingwus27f5eabb5`.
- Resource group: `rg-aiq-r112-wp05-wus2-7f5eabb5`.
- Subscription: `7f5eabb5-80f5-4369-88be-b14a6de763f1`.
- Existing Linux West US 2 F1 plan; no scaling or recreation.
- **UI target**: `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:6b59d2052fdd99d77aae248aa159a0cadba740a91094fbeb0872935a96877dde` (WP75 published and metadata-verified Linux/amd64 child).
- **API accepted image**: `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3` (previously observed configured; no needless repatch).
- Older UI digest `sha256:a06baf…` is the historical configured baseline, **not** the target.
- Exclude production `aiqr112wp035ec325382770` and diagnostic API child `sha256:d33626…`.

## Execute in this order

1. **Reconcile and inspect only the minimum necessary UI staging state**: exact site identity, current `config/web` image and startup command, HTTPS-only, existing nonsecret UI settings and slot flags; read private settings only through the existing approved in-memory/owner-controlled mechanism. Capture the original UI image/startup and only the exact setting deltas required for rollback; never print or persist secret values. The previous evidence says UI is Running/Normal/HTTPS-only, has older image, missing service-key setting and incomplete reviewed nonsecret settings. Recheck only what is needed to make the mutation safe; do not redo quota or logging queries.
2. **Promote the UI image now**: update only the staging UI's `linuxFxVersion` to `DOCKER|` followed by the exact immutable UI target above, and retain empty `appCommandLine`. Keep HTTPS-only, ingress/auth, TLS, port 8501, storage, unrelated app settings and slot metadata. Use a targeted config/web PATCH, not wholesale replacement. Do not rebuild/push/pull/tag images, touch the API image or change the plan. The owner's image-deployment authorization is explicit. Stop on unexpected target/config drift, an unsafe rollback baseline, or ambiguous write result; do not retry automatically.
3. **Read back the UI image configuration**: verify the exact SHA256 reference and empty startup command from Azure. Distinguish `CONFIGURED` from `RUNNING_IMAGE_VERIFIED`; configuration readback alone does not prove successful container startup. If safe and supported, obtain narrowly scoped startup/container identity evidence after the image write. Report any inability to establish actual runtime identity honestly. Do not block image deployment on the known API 403.
4. **Handle the missing UI service key privately**: the UI needs `AIQ_RESEARCH_API_KEY` equal to the API's retained value. Do not request it in chat, expose it in CLI argv/logs/PR, rotate it, generate a replacement or copy secrets into files. Use only an already authorized owner-controlled private Azure portal/key-setting workflow. If no secure authorized mechanism is available, record the exact missing action and request owner execution; **do not roll back the correctly deployed UI image solely because the key cannot yet be installed**. Never silently claim the key is set.
5. **Only after image deployment/readback**, resume bounded startup/health checks and diagnose the API's TLS-valid HTTP 403 using read-only ingress/auth configuration metadata before proposing changes. Do not disable security controls based on status alone. Perform authenticated BTC/USD and ETH/USD chart acceptance only once API health, same-key configuration and genuine cloud data prerequisites are met. Preserve `PUBLIC_RUNTIME_VERIFIED=False` and `liveAttemptReady=false` until real acceptance passes.

## Required safety and reporting

- Existing accepted API config/settings are already matched per PR #475; do not repatch without observed drift and separate justification.
- No quota or logging rechecks; owner already verified quota reset (stop requests 0/15, CPU 5,596/3,600,000 ms), and UI logging retry passed. Treat these as timestamped observations, not a license to ignore actual resource failures.
- Do not mutate Azure access restrictions, App Service auth, key material, TLS, storage, production, subscription, plan or resource group.
- No automatic restart beyond Azure's normal image-update recycling; no automatic retry, rollback or paid-plan upgrade. If a failure occurs, stop and present exact sanitized evidence and a proposed rollback requiring owner approval.
- No secret values, private candle data, raw auth headers, credential stores or full environment dumps in outputs/evidence.
- Run focused offline tests and static/format checks for any changed code. Keep UTF-8/LF/no BOM, preserve existing evidence and avoid unrelated edits.
- Record actual Azure operations, command intent (redacted), before/after image digests, status, timings, any failed stage, zero/actual retry count, and a clear table: `UI_IMAGE_CONFIGURED`, `UI_RUNNING_IMAGE_VERIFIED`, `API_HEALTH_ACCEPTED`, `SAME_KEY_PRESENT`, `BTC_ETH_BROWSER_ACCEPTED`.
- Open/update a PR with evidence, **leave it open and unmerged** for owner review. If the UI image is successfully configured but integration fails, report **image deployment succeeded; integration acceptance pending**, rather than undoing the requested deployment or calling it a full success.

## Success criterion for this immediate work package

Azure staging UI `config/web.linuxFxVersion` equals the exact WP61 immutable `DOCKER|ghcr.io/...@sha256:6b59d205…` reference; startup remains empty; unrelated settings and security posture are preserved. Runtime identity and browser acceptance are separately reported, never inferred.
