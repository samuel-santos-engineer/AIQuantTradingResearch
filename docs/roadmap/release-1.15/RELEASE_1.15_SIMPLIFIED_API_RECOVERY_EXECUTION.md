# Release 1.15 simplified Research API recovery

| Gate | Status | Latest evidence | Blocker |
| --- | --- | --- | --- |
| G0 Baseline and reproducibility | PASS | [G0 attempt 1](#g0-attempt-1) | None |
| G1 Local API startup | PASS | [G1 attempt 5](#g1-attempt-5) | None |
| G2 Local REST and Streamlit | PASS | [G2 attempt 2](#g2-attempt-2) | None |
| G3 Source-bound images and rollback | PASS | [G3 attempt 4](#g3-attempt-4) | None |
| G4 Staging API-first acceptance | BLOCKED | [G4 attempt 12](#g4-attempt-12) | Verify a way to capture the main container's launch or fixed Worker stage before another image apply. |

API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.


## G0 attempt 1

PASS on 8db2f908e7a691b9b05ce825b4e5f5dd8c877f69 from 2026-11-22T14:48:20.351088Z to 2026-11-22T14:48:20.911800Z.

PR #479 is merged in current main. Source tree 3e3abdc2d85e78e43461c716019157dfde76d420. The original checkout contains owner changes and was preserved. .NET SDK 10.0.103, Python 3.13.15, Docker 29.7.2 Linux, Streamlit 1.61.1 and Plotly 7.1.0. Worker --research-snapshot-api starts through research-bootstrap.sh on 52731. Its local configuration names are AIQ_RESEARCH_API_KEY, AIQ_RESEARCH_PRIVATE_DIRECTORY, AIQ_RESEARCH_TLS_PFX, AIQ_RESEARCH_TLS_PASSWORD, AIQ_RESEARCH_BIND_ADDRESS and AIQ_RESEARCH_TRANSPORT. GET /health and authenticated POST /v1/research/snapshot are implemented in ResearchSnapshotEndpoint.cs. The separate Streamlit process uses AIQ_RESEARCH_CHART, AIQ_RESEARCH_BASE_URL, AIQ_RESEARCH_API_KEY and AIQ_RESEARCH_CA_FILE on 8501. The tracked research-api.Dockerfile and research-chart.Dockerfile pin cached Linux/amd64 bases. The last recorded rollback children are API sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3 and UI sha256:6b59d2052fdd99d77aae248aa159a0cadba740a91094fbeb0872935a96877dde. They are historical staging receipts. The old API source revision and current Azure configuration are unverified.

Next action. Run the local Worker startup and health gates.

Azure mutations. 0.

## G1 attempt 1

FAIL on 8db2f908e7a691b9b05ce825b4e5f5dd8c877f69 from 2026-11-22T14:48:20.911800Z to 2026-11-22T14:50:07.460076Z.

Five passed and two failed. STORAGE and LISTENER cases stopped earlier at TLS. xUnit stack frame was ResearchSnapshotEndpointTests.cs:56. The underlying certificate exception is intentionally suppressed by the Worker. No health request occurred. The start timestamp is the recorded lower bound from the preceding gate or attempt.

Next action. Isolate the TLS certificate load with a fake PFX before changing application code.

Azure mutations. 0.

## G1 attempt 2

FAIL on 8db2f908e7a691b9b05ce825b4e5f5dd8c877f69 from 2026-11-22T14:50:07.460076Z to 2026-11-22T14:51:35.355383Z.

Synthetic PFX was readable. Windows default key import failed inside the sandbox with CryptographicException 0x80070002 at ImportPfx; the same PFX imported successfully outside it. Six diagnostic cases passed outside the sandbox and the Worker published. The direct launch then exited before health. The smoke harness did not retain the fixed stage on this attempt. The start timestamp is the recorded lower bound from the preceding gate or attempt.

Next action. Record the direct Worker's fixed startup stage and check local port availability.

Azure mutations. 0.

## G1 attempt 3

FAIL on 8db2f908e7a691b9b05ce825b4e5f5dd8c877f69 from 2026-11-22T14:51:35.355383Z to 2026-11-22T14:53:11.991419Z.

Worker exited 1 at SERVING. A synthetic Kestrel StartAsync at 52731 raised SocketException 0x80004005 AccessDenied at Socket.DoBind and SocketTransportOptions.CreateDefaultBoundListenSocket. An OS-selected port started successfully in the same probe. Windows excludes 52678?52777. This reproduces a local bind failure and supplies no cause attribution for Azure. The start timestamp is the recorded lower bound from the preceding gate or attempt.

Next action. Make the local TLS listener port configurable while preserving Azure port 52731.

Azure mutations. 0.

## G1 attempt 4

FAIL on 8db2f908e7a691b9b05ce825b4e5f5dd8c877f69 from 2026-11-22T14:53:11.991419Z to 2026-11-22T14:54:49.560625Z.

Nine startup-stage tests passed. The direct Windows Worker answered 200 Alive on 55231 and passed the missing-key stage check. The first Linux-mapped health connection returned SSLEOFError before a successful handshake. The owned container was removed. No Linux startup conclusion on this attempt. The start timestamp is the recorded lower bound from the preceding gate or attempt.

Next action. Allow bounded local startup negotiation and retain the fixed container startup stage if the listener exits.

Azure mutations. 0.

## G1 attempt 5

PASS on 8db2f908e7a691b9b05ce825b4e5f5dd8c877f69 from 2026-11-22T14:54:49.872819Z to 2026-11-22T14:55:57.592482Z.

The pinned Linux runtime used the newly published Worker and repository bootstrap. It answered 200 Alive on a host loopback mapping from 55231 to container 52731 and stayed running until cleanup. The direct Windows smoke and nine startup diagnostic cases passed in the preceding attempt. The local-only port override preserves the Linux default and the staging listener port. The Azure startup cause remains unknown.

Next action. Run the fixture REST contract and Streamlit browser gate.

Azure mutations. 0.

## G2 attempt 1

FAIL on 8db2f908e7a691b9b05ce825b4e5f5dd8c877f69 from 2026-11-22T15:48:28.832596Z to 2026-11-22T15:50:34.836786Z.

33 .NET cases and 56 Python cases passed. Chrome showed BTC and ETH candlesticks, SMA, and ETH volume-unavailable disclosure. The browser harness then dereferenced a transient null graph after the disconnected status appeared during Streamlit remount, at wp07_browser_qualification.py:350. Remaining browser checks were not accepted.

Next action. Wait for the remounted graph before checking retained closes, then rerun the browser gate.

Azure mutations. 0.

## G2 attempt 2

PASS on 8db2f908e7a691b9b05ce825b4e5f5dd8c877f69 from 2026-11-22T15:50:35.007689Z to 2026-11-22T15:53:37.785138Z.

The browser rerun passed. Actual Chrome showed BTC to ETH to BTC, candlesticks and C# SMA20, RSI14 and MACD, numerical BTC volume, ETH volume-unavailable disclosure with no bars, pointer zoom and pan with refresh retention, Return to Live, and retained chart data with offline, 401 and malformed API responses followed by reconnects. The full harness reports PARTIAL for its broader qualification scope, including bounded resource observations. No authentic data or staging browser qualification occurred. Combined focused coverage is 34 .NET and 56 Python chart tests passed after the targeted rerun. Six receipt-schema cases also passed.

Next action. Commit the tested source and run the local Linux dual-container build and smoke.

Azure mutations. 0.

## G3 attempt 1

FAIL on 6179d8f44edab7d01bf65bd3f64dfe99a1598c40 from 2026-11-22T15:54:11.593151Z to 2026-11-22T15:55:03.452586Z.

Framework-dependent publication succeeded from the committed tree. The host PowerShell execution policy blocked loading the WP07 wrapper before it ran any Docker command.

Next action. Use the existing WP07 Python Docker driver directly with the same inputs and without changing PowerShell policy.

Azure mutations. 0.

## G3 attempt 2

BLOCKED on 6179d8f44edab7d01bf65bd3f64dfe99a1598c40 from 2026-11-22T15:55:03.588124Z to 2026-11-22T15:59:45.539458Z.

Both candidates built from the committed tree and passed the dual-container synthetic smoke. API auth, BTC/ETH, an actual Chrome browser, C# supplied analytics, outage/reconnect, writer exclusion and restart behavior passed. Local API staging-mode smoke returned 200 Alive on 52731 and authenticated 503 DATASET_NOT_READY for empty ephemeral state. This is a local fixture test and supplies no evidence about Azure's overlay, runtime image, dataset, or startup failure. Two OCI chains verified locally. Registry publication and fresh staging baseline were not run.

Next action. Approve exact candidate registry publication and digest readback.

Azure mutations. 0.

## G4 attempt 1

BLOCKED on 6179d8f44edab7d01bf65bd3f64dfe99a1598c40 from 2026-11-22T15:59:45.833735Z to 2026-11-22T15:59:45.834302Z.

No registry publication, ARM read, Azure mutation, staging health or staging data request occurred. Candidate child digests are local archive observations. Staging dataset presence remains unknown.

Next action. Complete G3 publication and baseline verification before an exact image-only apply checkpoint.

Azure mutations. 0.


## Candidate provenance and staging checkpoint

Validated source `6179d8f44edab7d01bf65bd3f64dfe99a1598c40` and tree `222917d520a3451788af37d6aa3d709f84f725fd`. Docker Engine 29.7.2 and Buildx v0.36.1-desktop.1 built with the pinned Linux/amd64 bases and local qualified Python dependency image, using `--pull=false --network=none`. The build context contained the published Worker, bootstrap and allowlisted presentation sources. Private fixture, TLS and state stayed outside the build context.

| Role | Cached candidate tag | Local OCI index and image ID | Local Linux/amd64 child | Child config |
| --- | --- | --- | --- | --- |
| API | aiq-wp07-bf45fb49d44f41b088522b3d59c1699f:research | sha256:fefdccc43d8dec7c7b290813967fd29c936e9d95ffa30ed155d2dadd1a768393 | sha256:aecb4586a30bf5be3f398bdcf1578127208e10198528a546324039da40c4c357 | sha256:6e0519660d51dbeb161a02925cc9448e80b082c4106b46635640bdac7387be3f |
| UI | aiq-wp07-bf45fb49d44f41b088522b3d59c1699f:ui | sha256:6bdc3136aa0c17db366561b9deb5730486cf6efea8decba86abcb0c5c8769b6e | sha256:d26e2ea9a15699b19124dc88e1a26e01e3dd7f8e9ea5fa0a777010d6574c5f14 | sha256:ac97152a84d6ed7d0c3a7780ebd7ed6c24dd7b59c92da43377eb1269fa86596d |

Publish manifest SHA-256 `sha256:03e3bfab4da5b9be7ccf79fb367348730a87c1028127c5271675606801b43018`. Context manifest SHA-256 `sha256:36921b54825be9558fe7a32332d5ffe78e82d5cc2f1fe734384194e3f9397c2f`. API Dockerfile `sha256:b1de21175c37120916ca31f2490405e7408c8cc719db595b3a8374272a6b03b3`, UI Dockerfile `sha256:c74bc6a5b1aebaf236d524246ab6983bdc2bf62bcfcceb14edaa98c709c921de`, bootstrap `sha256:b63b0a15d3c6d61652fc4f29d2954d34152bf19b40c2d493b2c18ae8f42fc100`. Hash-verified local OCI archive metadata established each mapping. Registry publication and fresh registry readback remain pending. Use verified registry child digests for any staging configuration.

| Order | Existing staging app and port | Historical rollback child | Proposed child pending registry readback |
| --- | --- | --- | --- |
| API first | aiqr115researchstagingwus27f5eabb5, 52731 | sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3 | sha256:aecb4586a30bf5be3f398bdcf1578127208e10198528a546324039da40c4c357 |
| UI after API acceptance | aiqr112wp05wus27f5eabb5, 8501 | sha256:6b59d2052fdd99d77aae248aa159a0cadba740a91094fbeb0872935a96877dde | sha256:d26e2ea9a15699b19124dc88e1a26e01e3dd7f8e9ea5fa0a777010d6574c5f14 |

Resource group `rg-aiq-r112-wp05-wus2-7f5eabb5`. Subscription `7f5eabb5-80f5-4369-88be-b14a6de763f1`. Stop on drift from the historical rollback references or existing startup, routing or HTTPS contract. The proposed setting change is image-only. Preserve keys, startup override, ports, TLS, storage, slot metadata and plan. The proposed image reference is `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@<verified-child>` after registry verification.

After explicit apply approval, verify the API's configured digest, startup and exact GET /health 200 Alive, then authenticated POST /v1/research/snapshot for genuine staging BTC/USD and ETH/USD. Stop before UI if API acceptance fails and execute only the approved API rollback. After API acceptance, configure UI and run one bounded BTC to ETH to BTC browser check. Roll back a failed UI independently. Verify each configuration readback.

Proposed image-only PATCH and rollback command shape for Windows PowerShell 5.1. Use a reviewed UTF-8/LF JSON file. Apply uses the same shape with the approved registry candidate. Verify target, prior settings, rollback digest and approval before executing.

```powershell
# $app must match the approved staging role exactly.
$subscription = '7f5eabb5-80f5-4369-88be-b14a6de763f1'
$group = 'rg-aiq-r112-wp05-wus2-7f5eabb5'
$uri = "https://management.azure.com/subscriptions/$subscription/resourceGroups/$group/providers/Microsoft.Web/sites/$app/config/web?api-version=2023-12-01"
az rest --subscription $subscription --method patch --url $uri --body '@rollback-image.json' --output none --only-show-errors
```

- API rollback body `{"properties":{"linuxFxVersion":"DOCKER|ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3"}}`
- UI rollback body `{"properties":{"linuxFxVersion":"DOCKER|ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:6b59d2052fdd99d77aae248aa159a0cadba740a91094fbeb0872935a96877dde"}}`

A fresh, complete rollback checkpoint and explicit apply authorization are required. No image was published and Azure did not change in this execution.


The immediate approval checkpoint is publication and registry readback of the exact local IDs already listed. Proposed PowerShell 5.1 commands for the existing GHCR repository follow. Run them only after approval and confirm the expected local ID before each push. Stop on any mismatch or partial publication. No Azure write is included.

```powershell
$repo = 'ghcr.io/samuel-santos-engineer/aiquanttradingresearch'
$apiId = 'sha256:fefdccc43d8dec7c7b290813967fd29c936e9d95ffa30ed155d2dadd1a768393'
$uiId = 'sha256:6bdc3136aa0c17db366561b9deb5730486cf6efea8decba86abcb0c5c8769b6e'
$apiTag = "$($repo):r115-recovery-api-6179d8f44eda"
$uiTag = "$($repo):r115-recovery-ui-6179d8f44eda"
docker image tag $apiId $apiTag
if ($LASTEXITCODE -ne 0) { throw 'API tag failed' }
docker image tag $uiId $uiTag
if ($LASTEXITCODE -ne 0) { throw 'UI tag failed' }
if ((docker image inspect --format '{{.Id}}' $apiTag) -cne $apiId) { throw 'API local identity drift' }
if ((docker image inspect --format '{{.Id}}' $uiTag) -cne $uiId) { throw 'UI local identity drift' }
docker image push $apiTag
if ($LASTEXITCODE -ne 0) { throw 'API publication failed' }
docker image push $uiTag
if ($LASTEXITCODE -ne 0) { throw 'UI publication failed' }
docker buildx imagetools inspect $apiTag
if ($LASTEXITCODE -ne 0) { throw 'API registry readback failed' }
docker buildx imagetools inspect $uiTag
if ($LASTEXITCODE -ne 0) { throw 'UI registry readback failed' }
```

Verify each manifest and config by digest during readback before creating a staging apply checkpoint. Seven strict receipt-schema tests passed, including positive PASS, FAIL and BLOCKED fixtures and rejected portable-path, key and artifact mutations.

## G3 attempt 3

BLOCKED on 6179d8f44edab7d01bf65bd3f64dfe99a1598c40 from 2026-11-22T16:18:13.961324Z to 2026-11-22T16:19:16.181113Z.

Both approved GHCR tags were published and verified. The raw registry index and Linux/amd64 manifest each matched the local SHA-256 byte hash, and their config descriptors matched the local verified configs. No Docker login, direct credential read or Azure call occurred. The historical staging rollback configuration remains unverified in this pass.

Next action. Approve projected read-only staging baseline verification for the two apps.

Azure mutations. 0.

Registry publication and readback completed at 2026-11-22T16:18:38.380284Z in 24.419 seconds. Two GHCR image tags were written.

| Role | Verified registry tag | OCI index | Linux/amd64 child | Child config descriptor |
| --- | --- | --- | --- | --- |
| API | ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-recovery-api-6179d8f44eda | sha256:fefdccc43d8dec7c7b290813967fd29c936e9d95ffa30ed155d2dadd1a768393 | sha256:aecb4586a30bf5be3f398bdcf1578127208e10198528a546324039da40c4c357 | sha256:6e0519660d51dbeb161a02925cc9448e80b082c4106b46635640bdac7387be3f |
| UI | ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-recovery-ui-6179d8f44eda | sha256:6bdc3136aa0c17db366561b9deb5730486cf6efea8decba86abcb0c5c8769b6e | sha256:d26e2ea9a15699b19124dc88e1a26e01e3dd7f8e9ea5fa0a777010d6574c5f14 | sha256:ac97152a84d6ed7d0c3a7780ebd7ed6c24dd7b59c92da43377eb1269fa86596d |

The next approval checkpoint is four projected ARM GETs, one site and one config/web read for each staging app. Confirm exact app and plan identity, HTTPS-only and configured image references, and an empty startup override. No app-settings list or credential read is proposed. Stop on missing evidence or drift from the historical rollback references. G4 remains blocked pending a complete baseline and explicit image-only apply approval.

## G3 attempt 4

PASS on 392fb8f3323318aa1a0a85e41d03a2f72fcc0e2e from 2026-11-22T16:40:56.326262Z to 2026-11-22T16:41:59.623253Z.

Four successful ARM metadata reads in 12.565 seconds. Both exact Linux West US 2 staging apps are enabled, Running, HTTPS-only, and on the expected shared plan. Site usage and availability both report Normal. Both startup overrides are empty and both configured image digests match the historical rollback references. The immutable candidate mappings were verified in the preceding G3 publication attempt. No runtime identity, health, quota counters, app settings or dataset content was read.

Next action. Obtain exact API-only image apply and conditional rollback approval.

Azure mutations. 0.

## G4 attempt 2

BLOCKED on 392fb8f3323318aa1a0a85e41d03a2f72fcc0e2e from 2026-11-22T16:41:08.891065Z to 2026-11-22T16:41:59.849460Z.

G3 image baseline is verified. This authority covered four ARM GETs only. No staging health, authentication, dataset, deployment, rollback or browser operation occurred.

Next action. Approve the exact API-only image update and conditional rollback checkpoint below.

Azure mutations. 0.


## Fresh staging baseline and API-only approval checkpoint

Observed 2026-11-22T16:40:56.326262Z to 2026-11-22T16:41:08.891065Z. Four ARM GETs, no retries, no Azure writes. Each read used a ten-second owned-worker request budget. Both staging site records identify Linux in West US 2 on the expected plan. Site records report Running, Enabled, HTTPS-only, usage Normal and availability Normal. These are management observations. Current F1 quota counters and actual running container identities are unverified.

| Role | Site GET seconds | Config GET seconds | Configured rollback child | Startup override |
| --- | ---: | ---: | --- | --- |
| API | 6.477 | 1.923 | sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3 | Empty |
| UI | 2.287 | 1.878 | sha256:6b59d2052fdd99d77aae248aa159a0cadba740a91094fbeb0872935a96877dde | Empty |

Target for the next separately approved operation is only `aiqr115researchstagingwus27f5eabb5` in `rg-aiq-r112-wp05-wus2-7f5eabb5`, subscription `7f5eabb5-80f5-4369-88be-b14a6de763f1`. The sole setting change would be `linuxFxVersion`. Keep the current startup, port 52731, HTTPS-only, authentication, ephemeral storage and plan. Allow configuration-triggered startup and zero explicit restarts.

- Apply body `{"properties":{"linuxFxVersion":"DOCKER|ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:aecb4586a30bf5be3f398bdcf1578127208e10198528a546324039da40c4c357"}}`
- Conditional rollback body `{"properties":{"linuxFxVersion":"DOCKER|ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3"}}`

Use the staging `az rest --method patch` command in the preceding checkpoint. Before applying, recheck the exact API image and startup baseline, quota and the owner-provided key channel without disclosing values. Stop before mutation on drift or a failed prerequisite. After apply, read back the API image and observe health for up to 180 seconds with at most three lightweight HTTPS requests, bounded to eight seconds each. Accept only literal 200 Alive. After health, make one authenticated snapshot POST per instrument, BTC first and ETH only after BTC passes. Require valid UTC-ordered v1.0 snapshots for actual staging BTC/USD and ETH/USD data. On failure, perform the single approved API image rollback and verify its configuration readback. The UI stays out of this checkpoint. API health and data must pass before any separate UI apply approval.

Three synthetic projection tests passed. No app settings were listed, no startup override values were emitted and no health, quota, data or browser request occurred in this baseline phase.

## G4 attempt 3

FAIL on 6179d8f44edab7d01bf65bd3f64dfe99a1598c40 from 2026-11-22T18:02:47.039399Z to 2026-11-22T18:07:20.575454Z.

Preflight passed with all three F1 counters below limit, expected API configuration and an available process key. Azure acknowledged the image-only apply, and candidate configuration readback matched. Three health observations yielded transport unverified with no HTTP status, HTTP 503 and HTTP 503. No later acceptance checks ran. The single conditional rollback was confirmed by config readback. UI, ports, keys, storage, app settings, plan and startup override were preserved. No explicit restart occurred.

Next action. Verify the Azure startup prerequisites against the Worker contract before another candidate attempt.

Azure image mutations. 2 for this attempt.


### API-only apply and rollback details

Target aiqr115researchstagingwus27f5eabb5 in rg-aiq-r112-wp05-wus2-7f5eabb5, subscription 7f5eabb5-80f5-4369-88be-b14a6de763f1. Preflight from 2026-11-22T18:02:47.039399Z to 2026-11-22T18:02:53.358982Z used three projected ARM GETs. It reported stop requests 0/15, daily CPU 0/3,600,000 ms and short-period CPU 0/180,000 ms. These are pre-change counters. Post-rollback counters are unknown. The key channel was present and passed shape validation without disclosing its value. Key equality and authentication were untested.

| Step | Configured API Linux/amd64 child | Result |
| --- | --- | --- |
| Pre-apply | sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3 | Verified rollback image and blank startup. |
| Apply and config readback | sha256:aecb4586a30bf5be3f398bdcf1578127208e10198528a546324039da40c4c357 | Image-only PATCH acknowledged. Candidate configured. |
| Health acceptance | sha256:aecb4586a30bf5be3f398bdcf1578127208e10198528a546324039da40c4c357 | First request captured no HTTP status. Second and third returned 503. Zero successful health responses. |
| Rollback and config readback | sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3 | Restored and verified. |

The apply and rollback controller ran from 2026-11-22T18:04:30.389995Z to 2026-11-22T18:06:40.007166Z in 129.617 seconds. It made four API config GETs and two image-only PATCHes. The health checks were tentative within the bounded watch. No authenticated POST /v1/research/snapshot, UI or post-rollback health request followed. Candidate startup and running image identity remain unverified. HTTP 503 alone does not identify the failure stage. Azure dataset presence and the startup root cause remain unknown. There was no additional deployment or restart.

The temporary controller passed seven synthetic preflight and sequencing cases, including quota exhaustion, key absence, baseline drift, conditional rollback, and stopping before ETH when BTC fails. API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## G4 attempt 4

BLOCKED on 6179d8f44edab7d01bf65bd3f64dfe99a1598c40 from 2026-11-22T18:18:06.088092Z to 2026-11-22T18:19:13.854618Z.

WP36 historically verified the ten declared app settings. WP80 later verified WEBSITES_PORT=52731. The recent API apply verified HTTPS-only, the configured rollback reference and an empty startup override. It did not reverify the app settings or effective runtime markers. Seven exact cached-image synthetic cases exited 1 at their expected fixed markers and all owned containers were removed. The Azure failure stage remains unknown.

Next action. Verify the ten nonsecret staging API settings and key presence through the portal before another image update.

Azure mutations. 0.


### Startup settings comparison

The [WP36 private post-save receipt](prompters/release-1.15-wp36-simplified-research-deploy.md) matched all ten declared settings and preserved the existing key. [WP80 routing evidence](RELEASE_1.15_WP80_API_STANDALONE_ACCEPTANCE.md) later matched port 52731. The G4 apply verified that the startup override remained empty. The bootstrap mode is an app setting independent of that startup override.

| Check | Expected value or condition | Evidence available |
| --- | --- | --- |
| Bootstrap | `AIQ_RESEARCH_BOOTSTRAP_MODE=serve`. An empty or absent value defaults to serve. | WP36 matched. Current app setting unknown. |
| Routing | `WEBSITES_PORT=52731` and `AIQ_RESEARCH_BIND_ADDRESS=0.0.0.0`. | WP80 matched port. Candidate image defaults the bind address. Effective injected values and ingress-to-listener delivery remain unverified. |
| Transport | `AIQ_RESEARCH_TRANSPORT=azure-app-service-http` and `AIQ_RESEARCH_PLATFORM_HTTPS_ONLY=1`. | WP36 matched both. ARM verified frontend HTTPS-only. Current process transport opt-in remains unverified. |
| Private storage | `AIQ_RESEARCH_PRIVATE_DIRECTORY=/tmp/aiq-research`, `AIQ_RESEARCH_STORAGE_SCOPE=azure-f1-staging-ephemeral`, `AIQ_RESEARCH_ALLOW_NON_DURABLE_STAGING=1`, `AIQ_RESEARCH_EXPECTED_MOUNT_PATH=/`, `WEBSITES_ENABLE_APP_SERVICE_STORAGE=false`. | WP36 matched all five. Effective values, UID, mount and directory checks were never verified in the candidate Azure container. |
| Key | `AIQ_RESEARCH_API_KEY` exists, with a Worker-compatible format. | Historically present. The G4 operator process key passed a local shape check. Azure runtime presence, format and equality remain unverified. Check only the setting name in the portal. |
| Managed process identity | Expected staging site and hostname, nonempty `WEBSITE_INSTANCE_ID` and `WEBSITE_ROLE_INSTANCE_ID=0`. | ARM identifies the site. The Worker requires the role literal, which the local smoke injected synthetically. No current main-container role value was observed. |

Microsoft identifies WEBSITE_ROLE_INSTANCE_ID as a read-only current instance ID. The reference gives no guarantee that the Linux custom container receives a value of zero. Treat a missing or nonzero value as a hypothesis for the Azure STORAGE rejection. Do not add or spoof a WEBSITE identity variable as an app setting. Microsoft's custom container routing reference documents WEBSITES_PORT as the platform routing input. [App settings reference](https://learn.microsoft.com/en-us/azure/app-service/reference-app-settings#language-specific-settings) ? [Custom container routing](https://learn.microsoft.com/en-us/azure/app-service/configure-custom-container#configure-port-number)

The local matrix used exact API image ID `sha256:fefdccc43d8dec7c7b290813967fd29c936e9d95ffa30ed155d2dadd1a768393`, tied to the published candidate by the prior OCI receipts. Each case changed one synthetic setting, used a network-isolated owned container, and produced exit 1 and the expected fixed marker.

| Synthetic variation | Observed fixed startup location |
| --- | --- |
| Unknown bootstrap mode | Shell bootstrap before the Worker |
| Missing key | CONFIGURATION |
| Platform HTTPS assertion set to zero | TRANSPORT |
| Missing transport mode with no PFX fixture | TLS |
| Missing managed role marker | STORAGE |
| Managed role marker set to one | STORAGE |
| Malformed key | LISTENER, before the listener starts |

The earlier clean candidate smoke returned health 200 with a valid empty store and snapshot 503 DATASET_NOT_READY. Missing candles therefore do not explain a health 503 in that verified local configuration. Azure-specific settings, storage, listener and ingress remain possible causes.

For the next check, use the exact research staging app's portal to compare only the declared nonsecret settings above. Return MATCH, MISSING or MISMATCH by name and a key-present boolean. Keep the key and unrelated settings private. The ARM settings-list endpoint returns a settings dictionary, and client-side projection still delivers the full response to the client. It was not used. A complete match of those declared settings would still leave platform-injected role and kernel conditions unresolved. [Web Apps List Application Settings](https://learn.microsoft.com/en-us/rest/api/appservice/web-apps/list-application-settings?view=rest-appservice-2025-03-01)

No Azure, SCM, registry, provider, deployment, or credential operation occurred in this pass. API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## G4 attempt 5

BLOCKED on dcd9976ef49754bd0a590b13e8c43dc26d6d0ae0 from 2026-11-22T18:28:11.351245Z to 2026-11-22T18:28:42.214057Z.

One read-only Azure CLI settings request succeeded in 1.471 seconds. All ten declared startup settings exactly matched and AIQ_RESEARCH_API_KEY was present. Azure CLI processed the settings response internally; its output contained only fixed projections. Azure runtime-injected markers, key format and equality, storage, ingress and startup failure location remain unverified. No settings or image changed.

Next action. Check the effective main-container startup inputs or obtain a fixed failure stage before another deployment.

Azure mutations. 0.


### Declared staging settings verified through Azure CLI

Owner-authorized CLI read at 2026-11-22T18:28:11.351245Z to 2026-11-22T18:28:12.822282Z, one request, 1.471 seconds, no retry. Target was only `aiqr115researchstagingwus27f5eabb5`. The App Service list operation used HTTP POST for a read-only request. The projected resource ID matched the exact API app. All ten values in the preceding comparison matched, including explicit bootstrap `serve`. `AIQ_RESEARCH_API_KEY` was present. No setting value, unrelated setting name or credential was emitted. Azure CLI received the full settings response internally before projecting booleans.

The successful comparison narrows the problem to evidence beyond the declared setting values. The Worker process inputs, Azure-injected instance and role markers, key validity, container storage boundary and listener start still require runtime evidence. Neither an app-setting mismatch nor a particular startup failure stage was established for the failed deployment. No health request, authenticated snapshot, UI operation, Azure write, restart or deployment occurred in this pass.

API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## G4 attempt 6

BLOCKED on f5fa4163dabb80817e7798175cdb56243b831136 from 2026-11-22T18:37:01.970326Z to 2026-11-22T18:41:15.614220Z.

G4-A PASS: the earlier candidate exits at STORAGE when the platform role identifier is absent or opaque. G4-B PASS: the exact staging exception no longer assumes the role ordinal equals zero. G4-C PASS: targeted suites and seven network-isolated Docker cases passed. The corrected candidate serves 200 Alive, rejects unauthenticated snapshots with 401 and answers authenticated empty-state snapshots with 503 DATASET_NOT_READY. G4-D READY_FOR_SEPARATE_APPROVAL. Azure root cause is unverified and G4 live acceptance remains blocked.

Next action. Approve publication and digest readback of the exact corrected API image.

Azure mutations. 0.


### Startup compatibility correction and verification

Startup runs shell bootstrap `serve`, then Worker configuration, transport/TLS, storage validation, listener and `GET /health`. The ten declared staging app settings matched the prior ARM read. The shell's empty/absent mode defaults to serve. Configuration requires the private directory and API key. Platform HTTP bypasses the local PFX only after exact app/hostname, a nonempty injected instance ID, explicit transport consent and bind address 0.0.0.0 pass. Storage separately requires explicit ephemeral opt-in, the fixed private path, Linux UID 1654, writable private root-overlay permissions and the same app identity. Listeners use port 52731 for platform HTTP. The key format is checked before listener startup.

Microsoft defines WEBSITE_ROLE_INSTANCE_ID as a current instance identifier without guaranteeing a zero ordinal or its presence in this container. WEBSITE_INSTANCE_ID is separately described as a VM instance identifier. The fix removes only the exact-zero role comparison. It retains the nonempty instance check and keeps role presence as a fail-closed Azure marker outside the exact staging exception. No Azure marker is fabricated in deployment. [Microsoft App Service settings](https://learn.microsoft.com/en-us/azure/app-service/reference-app-settings#language-specific-settings) ? [Custom container port routing](https://learn.microsoft.com/en-us/azure/app-service/configure-custom-container#configure-port-number)

| Image and fixture variation | Fixed startup stage | Local result |
| --- | --- | --- |
| Earlier candidate, role absent | STORAGE | Exit 1 |
| Earlier candidate, opaque role | STORAGE | Exit 1 |
| Corrected candidate, role absent | SERVING | Health 200, unauthenticated 401, authenticated empty state 503 DATASET_NOT_READY |
| Corrected candidate, opaque role | SERVING | Health 200, unauthenticated 401, authenticated empty state 503 DATASET_NOT_READY |
| Corrected candidate, instance marker missing | TRANSPORT | Exit 1 |
| Corrected candidate, read-only storage | STORAGE | Exit 1 |
| Corrected candidate, wrong UID | STORAGE | Exit 1 |

Earlier exact local index `sha256:fefdccc43d8dec7c7b290813967fd29c936e9d95ffa30ed155d2dadd1a768393` was verified against the earlier OCI receipt. Each case used an owned network-isolated container. Health and REST used only the container namespace's loopback. All seven fixtures passed and their owned containers were removed. The empty-state response came from a running process. Azure startup, effective identity, key and filesystem were not observed in this pass. ROOT_CAUSE_UNVERIFIED.

Automation passed 87 .NET tests, 56 Python chart tests, and seven receipt tests. Seven Docker fixture cases passed. Browser and fixture-export opt-ins were excluded from the .NET run. UI source remained unchanged. The Python chart suite includes BTC volume, ETH OHLC-only and BTC to ETH to BTC state. No new real-browser or authentic-dataset acceptance is claimed.

### Corrected API immutable image and approval plan

| Item | Value |
| --- | --- |
| Source commit | f5fa4163dabb80817e7798175cdb56243b831136 |
| Source tree | 6c6926284ddec759386aefb001a8ea4eab43d02b |
| Build-context file hash manifest SHA-256 | 38adeedc7346d9d58d7e8aa19872fe9e99f9f6ee40235c6ecafee2a051518f96 |
| Retained local tag | aiq-r115-compat:api-f5fa4163dabb |
| Local OCI index and image ID | sha256:68073490abb07a4e13e7f498b9ce6105b2b1de3370fc0125287443c73a3236ea |
| Local Linux/amd64 child | sha256:47b9bc01743b05790daf489d22da467db61a042791e4cd72d07c89fedd812be0 |
| Local config | sha256:e6b1e1aed024a2b8c4169059acdadc0c759a2e91126123d06aeec0aad12f173b |
| Proposed GHCR tag | ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-recovery-api-f5fa4163dabb |
| Previously verified staging rollback child | sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3 |

The build used the tracked API Dockerfile and bootstrap, cached pinned ASP.NET base, framework-dependent publish and source revision OCI label. Archive verification hashed exact index, Linux/amd64 manifest and config bytes. The context had only published output and bootstrap. Registry operations require separate approval. Verify the approved tag and exact registry index, Linux/amd64 child and config mapping before proposing an API-only image update. Recheck staging configuration and quota under the future approval, preserve the rollback child and use the image-only rollback procedure above on failed health or data acceptance. The UI remains excluded from API apply. No Azure, SCM, image pushes or deployment occurred.

G4-A PASS. G4-B PASS. G4-C PASS. G4-D READY_FOR_SEPARATE_APPROVAL. G4 remains blocked for live acceptance. API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## G4 attempt 7

BLOCKED on f5fa4163dabb80817e7798175cdb56243b831136 from 2026-11-22T19:17:49.996326Z to 2026-11-22T19:18:41.025111Z.

The single approved API tag was published. Raw registry OCI index and Linux/amd64 child bytes hash-matched the verified local objects. The child referenced the exact verified local config digest. G4-D READY_FOR_SEPARATE_APPROVAL. No Azure operation occurred.

Next action. Approve the exact API-only staging apply, acceptance checks, and conditional rollback.

Azure mutations. 0.


### Corrected API image publication and exact staging checkpoint

The single owner-approved GHCR tag `ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-recovery-api-f5fa4163dabb` was published and read back by 2026-11-22T19:18:01.678672Z in 11.682 seconds. The OCI index `sha256:68073490abb07a4e13e7f498b9ce6105b2b1de3370fc0125287443c73a3236ea` and Linux/amd64 child `sha256:47b9bc01743b05790daf489d22da467db61a042791e4cd72d07c89fedd812be0` matched the local raw SHA-256 hashes. The child manifest references config digest `sha256:e6b1e1aed024a2b8c4169059acdadc0c759a2e91126123d06aeec0aad12f173b`, previously verified in the local OCI archive. No Docker login was invoked. No UI image tag, Azure read, Azure write, or deployment occurred.

The next separately approved write may change only linuxFxVersion for `aiqr115researchstagingwus27f5eabb5`, resource group `rg-aiq-r112-wp05-wus2-7f5eabb5`, subscription `7f5eabb5-80f5-4369-88be-b14a6de763f1`. Use the API-only image PATCH procedure above, and preserve startup mode, HTTPS-only, port 52731, authentication, storage, UI and plan.

- Candidate `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:47b9bc01743b05790daf489d22da467db61a042791e4cd72d07c89fedd812be0`
- Conditional rollback `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3`

Before applying, verify quota, key channel, exact expected image and blank startup override. Confirm the configured candidate digest after applying. Run the previous bounded health gate with at most three HTTPS probes and up to 180 seconds. After verified 200 Alive, send one authenticated BTC/USD snapshot and then one ETH/USD snapshot only if BTC passes. If required acceptance fails, restore the previous image once and verify its configuration readback. No explicit restart or automatic redeployment. G4 remains blocked until that separate approval and live qualification.

API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## G4 attempt 8

BLOCKED on f5fa4163dabb80817e7798175cdb56243b831136 from 2026-11-22T19:20:04.281369Z to 2026-11-22T19:23:39.478183Z.

All three quotas were below limit, API site metadata reported Running and Normal, and the process key was available. The bounded API config read timed out, so no Azure write was sent in this attempt.

Next action. Retry only the bounded API config/web read before any mutation.

Azure mutations. 0.

## G4 attempt 9

FAIL on f5fa4163dabb80817e7798175cdb56243b831136 from 2026-11-22T19:20:41.525072Z to 2026-11-22T19:23:39.643883Z.

Config retry verified the rollback image and empty startup override. API apply acknowledged: True. Health: TRANSPORT_UNVERIFIED (no status), 503 HTTP_REJECTED, 403 HTTP_REJECTED. Snapshot requests: none. Result: API_HEALTH_FAILED. Final configured child: sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3. Rollback: RESTORED_AND_VERIFIED. UI unchanged.

Next action. Establish the candidate's Azure startup stage before another image attempt.

Confirmed Azure image mutations. 2.


### Corrected API candidate apply and outcome

The quota read showed stop requests 0/15, daily CPU 0/3,600,000 ms and short-period CPU 0/180,000 ms before apply. A single retry of the timed-out configuration read succeeded at 2026-11-22T19:20:42.991346Z. The controller rechecked the API baseline before applying. No settings, UI or production operation occurred.

| Item | Evidence |
| --- | --- |
| Target | aiqr115researchstagingwus27f5eabb5 |
| Candidate | `sha256:47b9bc01743b05790daf489d22da467db61a042791e4cd72d07c89fedd812be0` |
| Prior and conditional rollback | `sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3` |
| Health | TRANSPORT_UNVERIFIED (no status), 503 HTTP_REJECTED, 403 HTTP_REJECTED |
| Authenticated snapshots | none |
| Rollback | RESTORED_AND_VERIFIED |
| Last configured API image | `sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3` |

The ownership-bounded controller ran from 2026-11-22T19:21:13.161929Z to 2026-11-22T19:23:22.222931Z in 129.061 seconds, made 4 API config reads and attempted 2 image PATCHes. The controller did not explicitly restart the app. Configuration evidence alone does not establish the running image or the cause of an unsuccessful startup. No Azure dataset or public UI acceptance is inferred.

API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## G4 attempt 10

BLOCKED on 4f6a31b2b22ab504c7ed7b1ed0985c9e814ef598 from 2026-11-22T19:34:12.184615Z to 2026-11-22T19:34:39.960742Z.

The one authorized SCM inventory GET returned HTTP 403 and access denied with reason unknown. The collector stopped at headers. No inventory or log body was read, no file was selected and no stage was recovered. The first local launcher failed during import before authentication or an SCM request.

Next action. Obtain an existing main-container stage record from the exact window through the owner portal if available.

Azure mutations. 0.


### Historical startup evidence via Azure CLI

As requested, the collection used the installed Azure CLI App Service bearer session for one SCM inventory GET to the research staging app. Historical event window was 2026-11-22 19:21:13.161929 to 19:23:22.222931 UTC. The UTC completion stamp was 2026-11-22T19:34:13.801615+00:00. The owned worker reported 1.617 seconds and HTTP 403 ACCESS_DENIED at the inventory response header gate. Application body bytes consumed were zero. The conditional application file request was not sent. This SCM access denial does not establish the cause of the earlier API health 403.

Six offline checks exercised exact UTC boundaries, strict startup marker matching and unique/ambiguous/Kudu-only file selection. The local launcher initially could not import the tracked helper in the installed CLI's isolated interpreter. A local import check confirmed the issue, and the same scoped worker was launched with the required import path. Only one live SCM GET occurred. No Azure write, ARM query, setting read, restart, UI, health, or alternate log request occurred. No raw headers, log content, or token was emitted.

Startup stage and running image remain unverified. API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## G4 attempt 11

BLOCKED on c363879b7f85082405135974de28689a85bf4cc3 from 2026-11-22T20:19:54.935966Z to 2026-11-22T20:20:31.264500Z.

The quota snapshot showed stop requests 0/15 and the operator independently reported the app Running before this retry. The single SCM request failed at the transport stage in 10.585 seconds. No HTTP status, file inventory, log body or startup marker was captured.

Next action. Use an existing retained main-container record if the portal can access the exact historical window.

Azure mutations. 0.

Retry completed at 2026-11-22T20:20:05.520966+00:00 for the unchanged November 22 19:21:13?19:23:22 UTC evidence window. No VFS request or additional retry was sent. No ARM read, health probe, Azure write or restart occurred. The transport exception was classified generically. API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## G4 attempt 12

BLOCKED on a04aba10bedc4fc51cb6cef7ee9af0dfae533311 from 2026-11-22T20:38:06.123504Z to 2026-11-22T20:38:06.124534Z.

The owner-provided Portal report aligned the 2026-11-22 19:21:13 to 19:23:22 UTC impact window with a site configuration update and UpdateWebSite operation. It reported no Resource Health availability transition, no alert, no chartable series and no populated App Service Log Analytics table for the window. No direct main-container record established a Worker stage. A pre-start failure and a launch-time logging gap both remain possible.

Next action. Verify a way to capture the main container's launch or fixed Worker stage before another image apply.

Azure mutations. 0.


### Owner-provided Azure Portal incident report

The report describes the same research API target and the November 22, 2026 19:21:13?19:23:22 UTC window as the corrected-image attempt. A site configuration update and UpdateWebSite completed just before the reported impact. The tracked controller recorded an image-only PATCH, the candidate configuration readback, unsuccessful health checks and a verified rollback. The Portal event timing corroborates the configuration transition. It supplies no running-image attestation or failing Worker stage.

The report identifies no Azure platform outage for the resource, no Resource Health availability transition, and no alert. No chartable runtime series or populated App Service Log Analytics table was available for the window. The separately supplied Kudu-sidecar excerpt was outside it. The combined evidence leaves pre-start failure and a main-container logging gap unresolved. The owner-reported current Running state is recovery-state management evidence. API health remains unverified.

Before another separately authorized apply, confirm a capture path capable of distinguishing a main-container launch event from a Worker startup marker. The previous image was already restored and verified. This review made no Azure or SCM request and no alert, logging or configuration change. API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## N0 attempt 1

BLOCKED on f5fa4163dabb80817e7798175cdb56243b831136 from 2026-11-22T20:49:13.803949Z to 2026-11-22T20:51:17.493640Z.

Subscription and existing plan identity verified. West US 2 advertised Linux F1; watched existing plan quotas were all zero. Existing API Running, HTTPS-only and empty startup, with rollback image matched. The exact corrected Linux candidate passed health locally with the existing identity, then exited 1 at TRANSPORT with only the proposed new app name and hostname substituted. New plan admission and resource names remain unverified because the candidate cannot run on the proposed identity.

Next action. Review a scoped image change allowing only the exact parallel lab identity.

Azure mutations. 0.

## N1 attempt 1

BLOCKED on f5fa4163dabb80817e7798175cdb56243b831136 from 2026-11-22T20:51:17.573157Z to 2026-11-22T20:51:17.573438Z.

Provisioning stopped before writes because the pinned image rejects the new App Service identity. No resource group, plan, or app was created.

Next action. Resolve N0 image compatibility before creating resources.

Azure mutations. 0.

## N2 attempt 1

BLOCKED on f5fa4163dabb80817e7798175cdb56243b831136 from 2026-11-22T20:51:17.651193Z to 2026-11-22T20:51:17.651472Z.

No new app, diagnostic setup, image application, launch or startup capture.

Next action. Revisit the built-in log capture path after N0 resolution.

Azure mutations. 0.

## N3 attempt 1

BLOCKED on f5fa4163dabb80817e7798175cdb56243b831136 from 2026-11-22T20:51:17.729468Z to 2026-11-22T20:51:17.729747Z.

No new app or staging URL served. No HTTPS probe sent.

Next action. Run bounded health probes only after N2.

Azure mutations. 0.

## N4 attempt 1

BLOCKED on f5fa4163dabb80817e7798175cdb56243b831136 from 2026-11-22T20:51:17.806654Z to 2026-11-22T20:51:17.806925Z.

No authenticated request or dataset copy occurred.

Next action. Run the approved instrument checks only after N3.

Azure mutations. 0.

## N5 attempt 1

PASS on f5fa4163dabb80817e7798175cdb56243b831136 from 2026-11-22T20:51:17.883750Z to 2026-11-22T20:51:17.884007Z.

The local reproduction isolates a deterministic incompatibility of the pinned image with the fresh identity. Azure allocation and startup for the fresh app were not attempted. The old staging startup cause remains unknown.

Next action. Approve a narrowly scoped new image retaining the original staging and storage safeguards.

Azure mutations. 0.


### Parallel experiment decision matrix

| Check | Original research staging | Proposed parallel experiment |
| --- | --- | --- |
| Region and plan | West US 2, original Linux plan and app association verified | West US 2, separate Linux F1 advertised for the subscription. Allocation and create permissions remain unverified. |
| Image | Currently configured rollback child sha256:2744c4dc3d8b73b30a59d008fdafd94384eec684ac194a7033b31e172475efc3. The earlier corrected candidate failed the health gate before rollback. | Exact intended child sha256:47b9bc01743b05790daf489d22da467db61a042791e4cd72d07c89fedd812be0. Previous registry mapping and cached local index sha256:68073490abb07a4e13e7f498b9ce6105b2b1de3370fc0125287443c73a3236ea were matched to source f5fa4163dabb80817e7798175cdb56243b831136. |
| Identity and transport | The image contains the existing site and hostname literals. The local control served HTTP 200 Alive on port 52731. | The image rejects the new site/hostname pair at TRANSPORT before the listener, reproduced with otherwise identical settings. Storage also requires the original pair. |
| Configuration and storage | Fresh HTTPS-only and empty startup readback. The ten app settings were verified in the earlier owner-authorized comparison. | Intended to retain the same nonsecret transport and port settings and use private ephemeral storage, with a separately supplied key. No runtime values were copied. |
| Startup, health and snapshots | Last corrected-image attempt showed no status, 503, then 403. Startup stage and current health remain unknown. | No Azure container, startup marker, health request or snapshot result. The local control returned authenticated 503 DATASET_NOT_READY with empty storage. |
| Quotas and costs | Existing-plan observation began at 2026-11-22T20:49:37.691744Z. Stop requests 0/15, daily CPU 0/3,600,000 ms, short CPU 0/180,000 ms. | No new plan or resource was created. No new ongoing cost. F1 admission has not been tested. |

Proposed names are `rg-aiq-r115-parallel-lab-wus2-7f5eabb5`, `asp-aiq-r115-parallel-lab-wus2-7f5eabb5`, and `aiqr115-parallel-lab-wus2-7f5eabb5`. They are provisional and were not reserved or checked for name collisions. Azure F1 uses shared compute. Separate plan placement cannot establish physical-host isolation. [Azure CLI F1 location command](https://learn.microsoft.com/en-us/cli/azure/appservice?view=azure-cli-latest#az-appservice-list-locations) ? [App Service plans](https://learn.microsoft.com/en-us/azure/app-service/overview-hosting-plans)

The exact Git source shows two allowlist comparisons for the old identity in transport and storage. Azure supplies the app identity for its actual container. Reusing the old app identity in the new container would invalidate the experiment. A new image should add only the exact proposed lab app name and matching hostname, preserving the existing checks and rejecting other identities. The provision-and-deploy authority specified the published child above. It did not authorize an image change. No paid tier was needed or selected. [App Service environment reference](https://learn.microsoft.com/en-us/azure/app-service/reference-app-settings#app-environment)

Proposed settings checklist for a future compatible image: preserve the ten declared nonsecret values from the staging comparison and set platform HTTPS-only. Supply a dedicated lab API key privately. No real key was inspected or transferred. Let Azure populate site, hostname, and instance markers, and use the new app's own private ephemeral path without reusing volumes, data, identity, or credentials. Existing built-in Linux filesystem logs are the first capture option to evaluate after the new app exists. Retention, availability, and bounded retrieval on the new app remain untested. [App Service diagnostics](https://learn.microsoft.com/en-us/azure/app-service/troubleshoot-diagnostic-logs#enable-application-logging-linux-or-container)

Azure mutations **0**. No resource IDs, endpoint, or continuing costs were created. The baseline receipt tests ran after the read-only checks and before the schema extension. The updated schema and append-only evidence were checked before commit. No Azure write phase occurred. API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## N0 attempt 2

BLOCKED on fb6d9a5e6567e5ab78cd026c78ea9bd278997305 from 2026-11-22T20:55:05.397570Z to 2026-11-22T20:58:07.447008Z.

The exact two staging site/hostname pairs now share one checked allowlist in transport and storage. Both served health 200 on port 52731 and preserved snapshot 401/503 behavior in the isolated empty-store fixture. Mixed and unknown identities exited 1 at TRANSPORT. Read-only storage and wrong UID exited 1 at STORAGE. Local OCI SHA-256 checks passed on the source-bound candidate. N0 still awaits registry publication of the new candidate and a fresh Azure provisioning preflight.

Next action. Approve publication and registry verification of the exact parallel API candidate.

Azure mutations. 0.


### Parallel identity correction and locally qualified image

Transport and storage share an exact site/hostname-pair check. The allowlist accepts `aiqr115researchstagingwus27f5eabb5` with its existing Azure hostname and `aiqr115-parallel-lab-wus2-7f5eabb5` with `aiqr115-parallel-lab-wus2-7f5eabb5.azurewebsites.net`. The valid pair checks remain case-sensitive. The nonempty platform instance marker, transport opt-in, private ephemeral storage constraints, UID, HTTPS assertions, authentication, and port 52731 still apply. Neither experiment sets Azure's managed identity markers.

| Network-isolated Docker cases | Result |
| --- | --- |
| Original identity and exact parallel identity with absent role marker | Both reached SERVING, health 200, unauthorized snapshot 401, valid-key empty-store snapshot 503 |
| Both mixed identity pairs and a completely unlisted pair | All exited 1 at TRANSPORT |
| Exact parallel identity with read-only root or wrong UID | Both exited 1 at STORAGE |

All seven containers were removed after verification. Scoped .NET suites passed 93 selected tests, and all eight receipt tests passed. Browser and fixture-export opt-ins were excluded. The synthetic Docker tests do not establish a real Azure hostname, capacity, health or data.

| Image identity | Verified local value |
| --- | --- |
| Source commit | fb6d9a5e6567e5ab78cd026c78ea9bd278997305 |
| Git tree | 6c076ce5b4aa4fad4cc145a5852defeee84624b2 |
| Build-context file manifest SHA-256 | 6a59de3687bc88bc9a96d593157343723008a59ab38cd57839943ff5bc9428e2 |
| Local tag | aiq-r115-parallel:api-fb6d9a5e6567 |
| Local index and image ID | sha256:60ad871ee2b74225ef9bf24e3432f9ad64f3ac4e93862de145c9ad21e7e8ac41 |
| Linux/amd64 child | sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914 |
| Config digest | sha256:4bdc4b6abf70d3cc76a739a69f1f61840e1b681f8aa61c0c43160459d64140dd |
| Proposed GHCR tag | ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-parallel-api-fb6d9a5e6567 |

The verified image uses the pinned cached ASP.NET base, tracked bootstrap and exact revision label. Next approval is for GHCR publication and digest readback of that image. Before any separate creation or apply, verify actual default hostname and exact app identity against the allowed pair, F1 admission and the private dedicated-lab key channel. If Azure assigns a different default hostname, stop at that mismatch. N1?N4 remain blocked. No Azure or GHCR operations, new resources, or incremental cloud cost occurred in this pass.

API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## N0 attempt 3

BLOCKED on fb6d9a5e6567e5ab78cd026c78ea9bd278997305 from 2026-11-23T01:36:52.229595Z to 2026-11-23T01:37:39.603893Z.

One parallel API GHCR tag was published. The registry index and child bytes matched the local hashes, and the child manifest referenced the expected locally verified config. No Azure operation, UI push, or credential disclosure. N0 still needs a fresh provisioning preflight, private lab key channel and explicit approval for the replacement child.

Next action. Approve fresh N0 preflight and F1-only provisioning using the verified parallel candidate.

Azure mutations. 0.


### Exact parallel image publication

Published one tag, `ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-parallel-api-fb6d9a5e6567`. Registry verification finished at 2026-11-23T01:37:08.565572Z in 16.336 seconds. OCI index `sha256:60ad871ee2b74225ef9bf24e3432f9ad64f3ac4e93862de145c9ad21e7e8ac41` and Linux/amd64 child `sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914` matched the previously verified local byte hashes. The child manifest referenced config digest `sha256:4bdc4b6abf70d3cc76a739a69f1f61840e1b681f8aa61c0c43160459d64140dd`. No other image was published.

The next approval is for the corrected child on the exact proposed parallel app and independent F1 plan in West US 2. Reverify subscription, F1 admission, names, actual app hostname, and a dedicated private key channel before use. The app name and expected hostname remain `aiqr115-parallel-lab-wus2-7f5eabb5` and `aiqr115-parallel-lab-wus2-7f5eabb5.azurewebsites.net`. Keep Azure-managed identity values intact. The new app starts with its own empty ephemeral storage. Old staging, Streamlit and production remain outside the scope.

N0 and N1?N4 remain blocked for live execution pending that scope, with N5 comparison recorded. There were zero Azure reads or mutations in this publication pass, no resources were created and no incremental Azure cost was incurred. API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## N0 attempt 4

BLOCKED on 599a6ce3dd7518631926a3bbdab2831aab68dff3 from 2026-11-23T01:44:27.984553Z to 2026-11-23T01:44:27.985094Z.

No dedicated lab API key was present in the available process channels. The required stop condition prevented any Azure check or provisioning. The existing staging API key was not consulted or reused. The exact published candidate is retained.

Next action. Approve generation and private in-memory transfer of one new dedicated lab key for the parallel experiment.

Azure mutations. 0.


### Parallel provisioning credential stop

Owner approved fresh preflight and F1-only provisioning using the published parallel Linux/amd64 child `sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914`. The initial dedicated process key presence/format gate returned unavailable. For the approved scope, there was no pre-established private transfer channel for the new lab. The previous staging key was outside the experiment and was not inspected.

N0?N4 remain blocked. The prior N5 comparison stands. No Azure read or write, resource creation, authentication probe, or new Azure cost occurred. Fresh quota and F1 admission were not queried after the stop. The next proposed action is explicit authorization to generate a separate lab-only key in memory, privately configure the new app on the existing HTTPS management channel, and reuse that key only in the same owned activation/probe session. Keep it out of argv, files, console output, receipts and Git. No old credentials are needed.

API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## N0 attempt 5

PASS on fb6d9a5e6567e5ab78cd026c78ea9bd278997305 from 2026-11-23T01:50:35.190751Z to 2026-11-23T02:01:15.900188Z.

West US 2 advertised Linux F1. Existing regional free plans 1 against documented 10. Regional free VM counter 1/31. Proposed group absent and app name available. Old API rollback config matched. Dedicated lab-only memory channel generated for new settings and probes.

Next action. Provision the bounded new F1 lab resources.

Confirmed Azure mutations. 0.

## N1 attempt 2

BLOCKED on fb6d9a5e6567e5ab78cd026c78ea9bd278997305 from 2026-11-23T01:55:10.524934Z to 2026-11-23T02:01:16.070708Z.

A prior local controller launch failed before HTTPS because a function shadowed the HTTP module; the group was confirmed absent and the offline binding case passed. The corrected controller created the group and F1 plan. The app PUT timed out at its 16-second request bound before a response, leaving the app outcome initially unknown.

Next action. Reconcile the exact app by readback without resending the create.

Confirmed Azure mutations. 2.

## N1 attempt 3

PASS on fb6d9a5e6567e5ab78cd026c78ea9bd278997305 from 2026-11-23T01:56:04.642046Z to 2026-11-23T02:01:16.256310Z.

Readback confirmed all three lab resources, exact default hostname, blank initial image/startup and no configured storage mounts. The app create was not repeated. Settings verified: True. The generated lab key was transmitted only in the authenticated HTTPS request and stayed out of local files, process arguments and output.

Next action. Enable best-effort filesystem diagnostics and apply the exact parallel image.

Confirmed Azure mutations. 2.

## N2 attempt 2

PASS on fb6d9a5e6567e5ab78cd026c78ea9bd278997305 from 2026-11-23T01:56:45.891334Z to 2026-11-23T02:01:16.430792Z.

Filesystem logging: UNVERIFIED. Candidate configuration verified: True. Startup classification: STARTUP_MARKER_UNOBSERVED_LOGGING_UNVERIFIED. Startup HTTP status: None. Fixed stage: None. A running digest was not attested.

Next action. Evaluate the new app's bounded health results.

Confirmed Azure mutations. 1.

## N3 attempt 2

FAIL on fb6d9a5e6567e5ab78cd026c78ea9bd278997305 from 2026-11-23T01:57:24.497284Z to 2026-11-23T02:01:16.599049Z.

no status TRANSPORT_OR_RESPONSE_UNVERIFIED, 503 HEALTH_HTTP_REJECTED, 503 HEALTH_HTTP_REJECTED

Next action. Collect existing main-container startup evidence before any new apply.

Confirmed Azure mutations. 0.

## N4 attempt 2

BLOCKED on fb6d9a5e6567e5ab78cd026c78ea9bd278997305 from 2026-11-23T01:56:45.891334Z to 2026-11-23T02:01:16.781420Z.

Not run. No authenticated dataset accepted. No private dataset transfer was performed.

Next action. Resolve new app startup before authenticated probes.

Confirmed Azure mutations. 0.

## N5 attempt 2

PASS on fb6d9a5e6567e5ab78cd026c78ea9bd278997305 from 2026-11-23T01:59:10.634619Z to 2026-11-23T02:01:16.980845Z.

Original staging health remains unverified after rollback. New lab health: no status TRANSPORT_OR_RESPONSE_UNVERIFIED, 503 HEALTH_HTTP_REJECTED, 503 HEALTH_HTTP_REJECTED. New lab snapshots: Not run. Confirmed Azure writes confined to the new lab: 5.

Next action. Collect existing main-container startup evidence before any new apply.

Confirmed Azure mutations. 0.


### Parallel staging live decision matrix

| Observation | Old staging | New parallel lab |
| --- | --- | --- |
| Resource group and plan | Original West US 2 shared staging plan, outside write scope | West US 2 Linux F1, separate group and verified distinct plan |
| Image | Last verified original rollback reference | sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914 configured=True. Actual running digest unverified. |
| Site and settings | Last rollback, HTTPS-only, and blank startup readback | Exact aiqr115-parallel-lab-wus2-7f5eabb5.azurewebsites.net, HTTPS-only, exact lab settings verified=True. Dedicated key stored only by the new app. |
| Storage | Historical staging ephemeral contract, current contents unknown | No configured mounts or import. New app has isolated ephemeral storage. |
| Startup marker | Unobserved in failed corrected-image window | STARTUP_MARKER_UNOBSERVED_LOGGING_UNVERIFIED; HTTP None; stage None |
| Health and snapshots | No current acceptance | no status TRANSPORT_OR_RESPONSE_UNVERIFIED, 503 HEALTH_HTTP_REJECTED, 503 HEALTH_HTTP_REJECTED. Not run. |

| Azure operation | Attempt UTC | HTTP status | Disposition |
| --- | --- | --- | --- |
| CREATE_GROUP | 2026-11-23T01:55:12.542643Z | 201 | Confirmed |
| CREATE_LINUX_F1_PLAN | 2026-11-23T01:55:18.722365Z | 200 | Confirmed |
| CREATE_LINUX_APP | 2026-11-23T01:55:24.571082Z | No response | Confirmed by fresh app readback |
| PRIVATE_LAB_SETTINGS | 2026-11-23T01:56:49.981110Z | 200 | Confirmed |
| ENABLE_FILESYSTEM_LOGGING | 2026-11-23T01:56:51.341522Z | No response | Unverified, may have applied |
| APPLY_PINNED_IMAGE | 2026-11-23T01:57:07.354445Z | 200 | Confirmed |

The logging write reached its request bound before an HTTP response. The controller continued under the best-effort logging scope. It did not collect startup files because logging was unverified. No root cause or Azure-side I/O exception was established.

Health request start times (UTC) and outcomes were 2026-11-23T01:57:24.497284Z (no HTTP status), 2026-11-23T01:58:09.497833Z (503), 2026-11-23T01:59:09.497554Z (503).

Exact verified new resource IDs:

- `/subscriptions/7f5eabb5-80f5-4369-88be-b14a6de763f1/resourceGroups/rg-aiq-r115-parallel-lab-wus2-7f5eabb5`
- `/subscriptions/7f5eabb5-80f5-4369-88be-b14a6de763f1/resourceGroups/rg-aiq-r115-parallel-lab-wus2-7f5eabb5/providers/Microsoft.Web/serverfarms/asp-aiq-r115-parallel-lab-wus2-7f5eabb5`
- `/subscriptions/7f5eabb5-80f5-4369-88be-b14a6de763f1/resourceGroups/rg-aiq-r115-parallel-lab-wus2-7f5eabb5/providers/Microsoft.Web/sites/aiqr115-parallel-lab-wus2-7f5eabb5`

New site URL `https://aiqr115-parallel-lab-wus2-7f5eabb5.azurewebsites.net/`. The release health gate remains separate from this experiment. No paid supporting resources, custom domain, UI, data import, explicit restart or deletion were requested. F1 is the free shared-compute tier, and the separate plan does not prove physical-host isolation. No ongoing paid service was selected or observed in this experiment. [App Service hosting plans](https://learn.microsoft.com/en-us/azure/app-service/overview-hosting-plans)

The controller returned from configuration and observation at 2026-11-23T01:59:10.634619Z with 7 management read requests in the resumed phase. The initial app PUT had no HTTP status; fresh readback proved it had taken effect. In total, 5 confirmed Azure writes were recorded, with none against the old API, UI or production. No credentials, raw logs, or dataset content are included in the receipt. Filesystem log retention was not exposed by the bounded logging readback.

API_HEALTH_ACCEPTED=false for original staging. PARALLEL_API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## N2 attempt 3

PASS on e8cf11f18e92995102085f81083c246b2ffc28ae from 2026-11-23T02:13:19.877045Z to 2026-11-23T02:13:44.002047Z.

At 2026-11-23T02:13:24.488697Z the read-only worker completed. ARM returned 200 and verified filesystem application logging at Information. SCM returned 403 at the inventory header gate. Zero SCM body bytes were read and no file was requested. The 403 reason, main-container role, running digest and Azure-side exception status remain unknown. The prior pinned image configuration readback and failed N3 health window stand. There were no new health or snapshot requests.

Next action. Use the parallel app's existing Azure portal log view to seek a main-container record from 2026-11-23 01:57:07?01:59:10 UTC. Capture only timestamp, role, startup stage or exception type. If unavailable, retain startup cause as unknown.

Azure mutations. 0.

## N5 attempt 3

PASS on b9a3498d44bd5cbb6b80c19241aa570d11a7d130 from 2026-11-23T02:17:13.413624Z to 2026-11-23T02:17:37.690602Z.

At 2026-11-23T02:17:19.688758Z the bounded Azure CLI-authenticated read completed with HTTP 200. The exact detector identity matched. One response row was inspected in memory and yielded zero records with both an in-window UTC timestamp and an explicit main-container role. No raw row, startup stage, exception type or image identity was emitted. Startup cause and Azure-side exception status remain unknown. The previous SCM 403 and N3 failure remain historical evidence. This pass completed the comparison only. No portal browser session, new health request, snapshot or Azure write occurred. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

Next action. If the signed-in Azure portal has retained main-container evidence for the same window, capture only its timestamp, role and fixed failure stage or exception type. Otherwise, a new startup capture needs its own plan and approval.

Azure mutations. 0.

## O0 attempt 1

BLOCKED on 3e8b67cd1ebde8a8499c724508a671e2b4c33c68 from 2026-11-23T02:48:55.366200Z to 2026-11-23T02:48:55.366805Z.

Secure channel BLOCKED. The prior controller generated a dedicated key in its own memory, verified its Azure settings write and cleared its local references on exit. No retained dedicated channel was established by this run. An operator environment variable exists, but its value and association with the parallel lab were not verified. No key value or Azure settings were read. The current cloud baseline, quota and concurrency checks were not run after this stop condition. The historical parallel configured image and potential image-only rollback target are sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914, pending fresh verification. Running digest UNKNOWN. Microsoft documents the preview Linux startup log command. Bounded live access on this app is unverified. Earlier SCM 403 and detector attribution gaps were not retested.

Next action. Establish an owner-controlled in-memory channel for the exact dedicated parallel-lab key. If the key cannot be recovered through an existing approved channel, obtain separate authority for a parallel-app-only replacement and private handoff.

Azure mutations. 0.

## O1 attempt 1

BLOCKED on 3e8b67cd1ebde8a8499c724508a671e2b4c33c68 from 2026-11-23T02:48:55.454992Z to 2026-11-23T02:48:55.455419Z.

NOT RUN because O0 blocked. Offline review located the explicit parallel hostname in the existing storage and transport boundary. The parallel app is already in that allowlist and no evidence ties that check to the previous 503s. No source change, build, local runtime, OCI hash or publication.

Next action. Establish an owner-controlled in-memory channel for the exact dedicated parallel-lab key. If the key cannot be recovered through an existing approved channel, obtain separate authority for a parallel-app-only replacement and private handoff.

Azure mutations. 0.

## O2 attempt 1

BLOCKED on 3e8b67cd1ebde8a8499c724508a671e2b4c33c68 from 2026-11-23T02:48:55.535017Z to 2026-11-23T02:48:55.535655Z.

NOT RUN because O0 blocked. No image apply, launch, capture, health GET or BTC/ETH snapshot. HTTP status and startup stage UNKNOWN.

Next action. Establish an owner-controlled in-memory channel for the exact dedicated parallel-lab key. If the key cannot be recovered through an existing approved channel, obtain separate authority for a parallel-app-only replacement and private handoff.

Azure mutations. 0.

## O3 attempt 1

BLOCKED on 3e8b67cd1ebde8a8499c724508a671e2b4c33c68 from 2026-11-23T02:48:55.615221Z to 2026-11-23T02:48:55.615589Z.

NOT RUN because O0 blocked. No rollback triggered and no new evidence distinguishes container failure from a platform hypothesis. API_HEALTH_ACCEPTED=false. PARALLEL_API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

Next action. Establish an owner-controlled in-memory channel for the exact dedicated parallel-lab key. If the key cannot be recovered through an existing approved channel, obtain separate authority for a parallel-app-only replacement and private handoff.

Azure mutations. 0.

## O0 attempt 2

BLOCKED on 93950868841471a6a313aa0c181a4a5ca9cbd7a5 from 2026-11-25T02:21:47.760134Z to 2026-11-25T02:35:49.337278Z.

At 2026-11-25T02:21:52.273848Z UTC the first read returned HTTP 400 with no writes. The local controller used the Web Apps API version for the Resource Groups provider.

Next action. Repeat only the read-only baseline with the established Resource Groups API version.

Confirmed Azure mutations. 0.

## O0 attempt 3

PASS on 93950868841471a6a313aa0c181a4a5ca9cbd7a5 from 2026-11-25T02:22:23.117641Z to 2026-11-25T02:35:49.700528Z.

Group, plan, quota, app and config/web returned 200. The first config/logs read produced no HTTP status. One isolated GET confirmed Information logging at 2026-11-25T02:22:58.586996Z. Plan F1 Linux West US 2. Stop requests 0/15, daily CPU 0/3600000 ms, short CPU 0/180000 ms. App Running, enabled, usage and availability Normal, HTTPS-only, port 52731 and blank startup. Exact-app Activity Log returned 200 and zero rows in the 30-minute window at 2026-11-25T02:24:39.795657Z. This is a bounded observation. The prior key name was present, and its value was discarded during private parsing. Preview CLI startup inventory returned 200 with 1 metadata record at 2026-11-25T02:25:27.833071Z, capped at 32768 bytes. No historical body read. The previously configured image and image-only rollback target were verified as sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914. The owner authorized a new dedicated key. Its generation and use are confined to the same O2 worker.

Next action. Locally qualify observable startup and publish the exact tested API candidate.

Confirmed Azure mutations. 0.

## O1 attempt 2

PASS on 93950868841471a6a313aa0c181a4a5ca9cbd7a5 from 2026-11-25T02:25:27.833071Z to 2026-11-25T02:35:49.942741Z.

101 .NET tests passed, zero skipped. Seven Linux cases passed and their owned containers were removed. Positive case used a synthetic consistent lab hostname with explicit opt-in and emitted BOOTSTRAP_ENTRY followed by six fixed Worker phases. Local GET /health returned 200 Alive, unauthenticated snapshot 401, fake-key empty-store snapshot 503 DATASET_NOT_READY. Invalid bootstrap mode, absent key, transport assertion, missing TLS, read-only storage and wrong UID were rejected. Source 93950868841471a6a313aa0c181a4a5ca9cbd7a5. Index sha256:a24c6ba6386d217884a221d7217dadbe168cb3d869e38c452df9604fe1c30bf0. Linux child sha256:7d3afdd26b4f95e0d58089ea5770706b59a2cead0951b6c5124ba062d2b10972. Config sha256:3b589fef96f73ff405947e3f0d9c1b55e3651fc6c8800e6b9a22322204306a06. Build context SHA-256 5affd6ffd3a8dbcda9dc5f4835115746cc60f077806de6592aae64b1a0cbbfc4. Registry readback verified all image identities at ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-observable-api-939508688414. No Azure writes in this gate. No local Streamlit run.

Next action. Recheck cloud preconditions and apply one candidate configuration.

Confirmed Azure mutations. 0.

## O2 attempt 2

FAIL on 93950868841471a6a313aa0c181a4a5ca9cbd7a5 from 2026-11-25T02:33:08.669687Z to 2026-11-25T02:35:50.157066Z.

Controller concluded 2026-11-25T02:35:22.981065Z. Result HEALTH_FAILED. Last control stage ROLLBACK_IMAGE_READBACK. Operations IMAGE_AND_KEY_SINGLE_PATCH at 2026-11-25T02:33:14.350258Z 200, ROLLBACK_IMAGE_ONLY at 2026-11-25T02:35:20.840612Z 200. Candidate config verified True. Replacement verification True. Other settings verification True. The replacement was used only in process memory and Azure configuration. No local copy was retained. Health 2026-11-25T02:33:29.350745Z no HTTP status TRANSPORT_OR_RESPONSE_UNVERIFIED, 2026-11-25T02:34:14.350901Z 503 HEALTH_REJECTED, 2026-11-25T02:35:14.350515Z 503 HEALTH_REJECTED. Snapshots not run. Startup LOGGING_UNAVAILABLE. HTTP 200 failed the text response gate, so the body was not read and no startup records were recovered. Running digest remains unverified. No credential persisted to local artifacts or reports.

Next action. Evaluate acceptance and the conditional image-only rollback outcome.

Confirmed Azure mutations. 1.

## O3 attempt 2

FAIL on 93950868841471a6a313aa0c181a4a5ca9cbd7a5 from 2026-11-25T02:35:22.981065Z to 2026-11-25T02:35:50.422085Z.

Health accepted False. O3 accepted False. Startup classification LOGGING_UNAVAILABLE. Rollback status IMAGE_RESTORED. Azure readback matched the pre-experiment image. The rollback request changed the image field only. Pre-experiment parallel child sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914. Candidate child sha256:7d3afdd26b4f95e0d58089ea5770706b59a2cead0951b6c5124ba062d2b10972. No post-rollback health request. The original staging API and UI and production were outside scope. No deployment outcome identifies an Azure platform defect by itself. API_HEALTH_ACCEPTED=false. PARALLEL_API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

Next action. Offline, qualify a bounded collector for both documented Azure CLI startup-log response forms before any new launch.

Confirmed Azure mutations. 1.

### Observable startup configuration decision

The existing ephemeral-storage scope and explicit opt-in now gate both portable Azure transport and the storage boundary. The app must supply a consistent platform site-name and default hostname pair, instance identity, HTTPS and bind configuration. The new checks retain the original Azure port and kernel/private-directory requirements. This configuration check is not platform attestation.

The combined config update was selected because changing settings separately can recycle the app before the candidate is configured. The one request was constrained to the lab and used a memory-only replacement. [App Service update configuration](https://learn.microsoft.com/en-us/rest/api/appservice/web-apps/update-configuration) [App Service CLI startup logs](https://learn.microsoft.com/en-us/cli/azure/webapp/log/startup)

## O1 attempt 3

PASS on 9fd2d00ae923f4b98dc237d23ca8902d946453f1 from 2026-11-25T02:42:32.295302Z to 2026-11-25T02:42:32.296707Z.

124 diagnostic tests passed, including six new startup-show tests. Eight receipt tests passed. The header gate admits HTTP 200 plaintext or UTF-8 JSON with a top-level string content field and optional allowlisted string metadata. It rejects redirects, authentication challenges, upgrades, unsupported media and compressed bodies before consuming chunks. Both formats share the under-16-KiB wire cap and require complete UTC-prefixed records in a caller-supplied window of at most 180 seconds. Up to 24 fixed observations are returned. File metadata and raw messages are discarded. Main-container role, startup attempt and runtime image remain unverified. The prior HTTP 200 response body was never read and its format remains unknown. This pass used synthetic fixtures only. Zero Azure requests and writes.

Next action. Wire the header gate and bounded iterator into the one-shot runner before seeking approval for another live launch.

Azure mutations. 0.

The Azure CLI client handles text/plain and otherwise delegates to JSON decoding. The collector accepts a narrower JSON object with a string content field. Azure has not verified this envelope for the parallel lab. The eventual caller must verify the exact SCM route and TLS, reject ambiguous headers, enforce the request deadline and input cap before reading, and avoid redirects, retries and automatic decompression. [Azure CLI startup-log reference](https://learn.microsoft.com/en-us/cli/azure/webapp/log/startup) [Versioned Azure CLI implementation](https://github.com/Azure/azure-cli/blob/azure-cli-2.87.0/src/azure-cli/azure/cli/command_modules/appservice/custom.py#L5807)

## O1 attempt 4

PASS on 33d51542d062662e67537365e46f1f501452565d from 2026-11-25T02:56:29.849214Z to 2026-11-25T02:56:29.850264Z.

130 diagnostic and runner tests passed, including six runner tests. Eight receipt tests passed. One additional fake full-controller integration passed with a combined apply, one startup JSON response and one image-only rollback readback. The rollback preserved the fake replacement key and unrelated settings. The startup request targets the existing parallel SCM host and latest startup-log path, with a read deadline of eight seconds and a 16383-byte accepted body cap. Duplicate relevant headers and conflicting transfer framing block body consumption. Health allows up to three probes in 180 seconds. Missed probe slots are skipped and no connection starts without at least three seconds remaining. Snapshots require the exact HTTP 200 Alive response. Apply readback or rollback drift blocks further action. The local wrapper has no live command entry point. No Azure, registry or Docker operations occurred.

Next action. Obtain separate authorization for any new live startup attempt and identify its approved private key channel before using a live transport.

Azure mutations. 0.

## O0 attempt 4

BLOCKED on 908aa887bbdf1a7ec11e73b0f3e80712a92a4fb4 from 2026-11-25T03:16:20.689145Z to 2026-11-25T03:20:25.622391Z.

The app, plan and quota returned HTTP 200. The logging request produced no HTTP status by 2026-11-25T03:16:36.799471Z. The worker did not read settings or send an apply.

Next action. Retry the logging read once with a 15-second request bound and fresh app, plan and quota rechecks.

Confirmed Azure mutations. 0.

## O0 attempt 5

PASS on 908aa887bbdf1a7ec11e73b0f3e80712a92a4fb4 from 2026-11-25T03:16:15.808783Z to 2026-11-25T03:20:25.759914Z.

Activity HTTP 200. Matching event rows 0. Baseline reads SITE_RECHECK 200, PLAN_RECHECK 200, QUOTA_RECHECK 200, LOGGING_RECHECK 200, IMAGE_RECHECK 200, EXISTING_KEY_PRIVATE_READ 200. Preflight quota CpuTime 0/3600000 Milliseconds, CpuTimeShortPeriod 0/180000 Milliseconds, WPStopRequests 0/15 Count. Existing key channel verified True. The runner cleared its references on exit. No key or unrelated setting values were emitted or saved. The preflight used the prior rollback image as the required baseline. The bounded logging retry was the only retry and the preflight caused zero Azure writes.

Next action. Apply once with a verified baseline.

Confirmed Azure mutations. 0.

## O2 attempt 3

FAIL on 908aa887bbdf1a7ec11e73b0f3e80712a92a4fb4 from 2026-11-25T03:17:59.089783Z to 2026-11-25T03:20:25.942520Z.

Result HEALTH_FAILED. Final controller stage ROLLBACK_IMAGE_READBACK. Reason none. End 2026-11-25T03:20:13.590331Z. Operations APPLY_IMAGE_ONLY 200 at 2026-11-25T03:18:06.377348Z, ROLLBACK_IMAGE_ONLY 200 at 2026-11-25T03:20:10.709484Z. Candidate sha256:7d3afdd26b4f95e0d58089ea5770706b59a2cead0951b6c5124ba062d2b10972 configured readback True. Registry index sha256:a24c6ba6386d217884a221d7217dadbe168cb3d869e38c452df9604fe1c30bf0 and config sha256:3b589fef96f73ff405947e3f0d9c1b55e3651fc6c8800e6b9a22322204306a06 were qualified in the prior O1. Health 2026-11-25T03:18:21.377762Z no HTTP status TRANSPORT_OR_RESPONSE_UNVERIFIED, 2026-11-25T03:19:06.377931Z 503 HEALTH_REJECTED, 2026-11-25T03:20:06.377759Z 503 HEALTH_REJECTED. Snapshot results not run. Startup HTTP 403. Header classification ACCESS_DENIED. The runner read zero SCM body bytes. No startup marker or Azure exception was recovered. Any marker remains unattributed to main-container role, attempt ID or running digest. No settings write occurred.

Next action. Compare health and the conditional rollback readback.

Confirmed Azure mutations. 1.

## O3 attempt 3

FAIL on 908aa887bbdf1a7ec11e73b0f3e80712a92a4fb4 from 2026-11-25T03:20:13.590331Z to 2026-11-25T03:20:26.105234Z.

Health accepted False. Startup interpretable False. Restore IMAGE_RESTORED. Last configuration state ROLLBACK_IMAGE_CONFIGURED. Prior parallel digest sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914. Candidate child sha256:7d3afdd26b4f95e0d58089ea5770706b59a2cead0951b6c5124ba062d2b10972. No post-rollback health request and no verified running image. No other apps were targeted. API_HEALTH_ACCEPTED=false. PARALLEL_API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

Next action. Check the existing parallel app portal startup records for the 2026-11-25 03:18:06 to 03:20:13 UTC window to see whether a main-container launch or failure was recorded.

Confirmed Azure mutations. 1.

## O3 attempt 4

BLOCKED on 7235e2f959a1ae0b5224fd18169de782b2f3ec71 from 2026-11-25T03:23:48.346668Z to 2026-11-25T03:24:15.508235Z.

The portal-backed detector request finished at 2026-11-25T03:23:54.147946Z with HTTP 200 and exact detector identity. One row was projected in memory. It yielded zero records with an in-window timestamp and explicit main-container role. Startup cause, Azure-side exception and running digest remain unknown. The previous health failures and verified image rollback remain the live result. No browser session, SCM read, settings read, new health request or Azure write occurred.

Next action. If no main-container event is available in the signed-in portal for this same window, review a known-good container control on the same F1 app before approving another apply.

Azure mutations. 0.

## O1 attempt 5

PASS on 06583e8f35a311f811cb6e6336b748c7ff847015 from 2026-11-25T03:48:45.893717Z to 2026-11-25T03:48:45.894442Z.

Two Linux/amd64 starts passed, one with a read-only container root. Each returned 200 Alive on GET /health and 404 on GET /, POST /health and POST /v1/research/snapshot. Both emitted only the fixed bootstrap and listener-ready markers in order. Both owned containers were removed. Local control tag aiq-r115-f1-control:06583e8f35a3. Source 06583e8f35a311f811cb6e6336b748c7ff847015. Index sha256:5ef92a2179efc57af3512924a4933b307b6b24eed3b5065c92067f9cd1ba35f8. Linux child sha256:00c7e7212ae3bab7d3e4f80353e478949a365d38b5a677ab039eca6bec8bda23. Config sha256:09360b09d2ed079ef851fd4fe56bdce4b530c7fc3b689761b5bc01dd6953f036. All three digests verified from the local OCI archive. The control serves no dataset, requires no API key, and uses no SQLite or provider. Startup collector tests distinguish control markers from Research API markers and retain unverified role and image flags. 131 WP80 tests and eight receipt tests passed. There was no registry or Azure operation.

Next action. Authorize publication of the exact tested control to the existing GHCR repository before any separately authorized Azure comparison.

Azure mutations. 0.

### What the offline control can distinguish

On the same parallel F1 app, a control 200 Alive would show that this App Service target can pull, launch and route to the tested class of container. The Research API startup path would remain the next investigation target. Failure of both images would justify investigating the common image launch or routing path, and would leave attribution open.

A future comparison would confirm a fresh exact-app F1 baseline, quota, port 52731 and the previous configured image. Apply the verified control child once with an image-only change, run the same bounded health and startup capture, and restore the verified prior image after either outcome. The control has no authenticated snapshot. Original staging, UI and production are outside scope. No publication or Azure comparison was authorized by this offline pass.

## O1 attempt 6

PASS on e96751af2d8f0a12d8bb8ce80ccbf9aa2b33496b from 2026-11-25T03:50:53.676084Z to 2026-11-25T03:50:53.677468Z.

Registry tag ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-f1-control-06583e8f35a3. Source 06583e8f35a311f811cb6e6336b748c7ff847015. OCI index sha256:5ef92a2179efc57af3512924a4933b307b6b24eed3b5065c92067f9cd1ba35f8. Linux/amd64 child sha256:00c7e7212ae3bab7d3e4f80353e478949a365d38b5a677ab039eca6bec8bda23. Config sha256:09360b09d2ed079ef851fd4fe56bdce4b530c7fc3b689761b5bc01dd6953f036. Push attempted True. Qualified registry readback True. Registry index and Linux manifest bytes matched their local SHA-256 digests. The registry Linux manifest references the config digest verified byte-for-byte in the local OCI archive. No config blob was separately fetched. No Azure request, configuration update, restart, health probe or key access occurred. The existing image rollback stands.

Next action. Authorize a separate comparison limited to one control apply on the parallel F1 app, bounded health/startup observation, and restoration of the previous image after either outcome.

Azure mutations. 0.

## O0 attempt 6

BLOCKED on 572da3af3f5b888bc5d4bcad9dccc51fa5a2cac9 from 2026-11-25T03:59:38.501311Z to 2026-11-25T04:03:44.281596Z.

Activity returned HTTP 200 and zero rows. App metadata returned HTTP 200 but the baseline check failed at 2026-11-25T03:59:40.714745Z. No apply, SCM or health request occurred. One projected follow-up at 2026-11-25T04:00:16.711532Z verified all expected site fields. The original mismatch was not retained in the first worker's projection. No write occurred.

Next action. Resume the same approved comparison with a fresh, complete baseline.

Confirmed Azure mutations. 0.

## O0 attempt 7

BLOCKED on 572da3af3f5b888bc5d4bcad9dccc51fa5a2cac9 from 2026-11-25T04:00:40.804313Z to 2026-11-25T04:03:44.537336Z.

Site, plan and quota returned HTTP 200. The logging GET returned no HTTP status by 2026-11-25T04:00:59.837583Z. No settings, apply, startup capture or health request followed.

Next action. Try one isolated logging read before aborting the comparison.

Confirmed Azure mutations. 0.

## O0 attempt 8

PASS on 572da3af3f5b888bc5d4bcad9dccc51fa5a2cac9 from 2026-11-25T04:00:38.162144Z to 2026-11-25T04:03:44.780694Z.

Activity HTTP 200 with 0 rows. Reads SITE_RECHECK 200, PLAN_RECHECK 200, QUOTA_RECHECK 200, LOGGING_RECHECK_FROM_ISOLATED_RECOVERY 200, IMAGE_RECHECK 200, ROUTING_PORT_PROJECTION 200. Isolated logging retry status 200, verified True. Quota CpuTime 0/3600000 Milliseconds, CpuTimeShortPeriod 0/180000 Milliseconds, WPStopRequests 0/15 Count. Port verified True. Baseline verified True. The settings response was reduced to identity and port in memory. No key value was selected, used or emitted. 131 WP80 tests, eight receipt tests and four fake control-orchestration checks passed.

Next action. Apply the immutable control once when all gates pass.

Confirmed Azure mutations. 0.

## O2 attempt 4

PASS on 572da3af3f5b888bc5d4bcad9dccc51fa5a2cac9 from 2026-11-25T04:02:15.162271Z to 2026-11-25T04:03:44.984740Z.

Image index sha256:5ef92a2179efc57af3512924a4933b307b6b24eed3b5065c92067f9cd1ba35f8. Linux child sha256:00c7e7212ae3bab7d3e4f80353e478949a365d38b5a677ab039eca6bec8bda23. Config sha256:09360b09d2ed079ef851fd4fe56bdce4b530c7fc3b689761b5bc01dd6953f036. Source 06583e8f35a311f811cb6e6336b748c7ff847015. Controller ended 2026-11-25T04:03:29.984343Z. Result CONTROL_HEALTH_PASS. Reason none. Operations APPLY_CONTROL_IMAGE 200 at 2026-11-25T04:02:20.512213Z, RESTORE_PRIOR_IMAGE 200 at 2026-11-25T04:03:27.086090Z. Control config verified True. Health 2026-11-25T04:02:35.512560Z no HTTP status TRANSPORT_OR_RESPONSE_UNVERIFIED, 2026-11-25T04:03:20.513090Z 200 ALIVE. Startup HTTP 200. Startup classification UNSUPPORTED_JSON_ENVELOPE. Fixed observations none. Runtime digest and main-container role remain unverified. No snapshot, key update or app settings mutation.

Next action. Verify the prior image restoration and compare outcomes.

Confirmed Azure mutations. 1.

## O3 attempt 5

PASS on 572da3af3f5b888bc5d4bcad9dccc51fa5a2cac9 from 2026-11-25T04:03:29.984343Z to 2026-11-25T04:03:45.139414Z.

Restore status IMAGE_RESTORED. Restore reason none. Prior configured digest sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914. The same F1 target returned literal 200 Alive after the control image was configured, following the 503 Research API candidate result. This narrows the next offline review to differences in the Research API image and startup path. It does not identify a particular failing guard. Post-restore health was not checked. No original staging, Streamlit or production changes. API_HEALTH_ACCEPTED=false. PARALLEL_API_HEALTH_ACCEPTED=false. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

Next action. Compare the qualified Research API image and control startup inputs offline before any new Azure experiment.

Confirmed Azure mutations. 1.

## O1 attempt 7

PASS on 96de9a21064b11c92c1a46b9c7a6c6c29cbacd43 from 2026-11-25T04:25:17.399367Z to 2026-11-25T04:25:17.400383Z.

Eight synthetic Linux container runs passed their expected outcomes. Both images ran on the selected ASP.NET base with Linux/amd64, user 1654:1654 and IPv4 port 52731. The baseline control and Research both returned 200 Alive. Research returned 401 without authentication and 503 DATASET_NOT_READY with the fake key on the empty store. The other three fixtures left the control healthy and made Research exit 1 at TRANSPORT or STORAGE. All owned test containers were removed. 101 .NET, 131 WP80 and eight receipt tests passed. No application change, build, registry operation or Azure request occurred in this pass. No actual Azure runtime environment or launch-stage evidence was recovered.

Next action. Prototype an offline, explicit split between API liveness and authenticated storage availability, retaining the current guard and stressing real storage failures before any new Azure experiment.

Azure mutations. 0.

### Control and Research API startup differences

The paired runs used the locally qualified control index sha256:5ef92a2179efc57af3512924a4933b307b6b24eed3b5065c92067f9cd1ba35f8 and Research API index sha256:a24c6ba6386d217884a221d7217dadbe168cb3d869e38c452df9604fe1c30bf0. Each role ran with identical synthetic site, transport and storage settings within each pair. The test client shared the owned container's isolated loopback namespace. No host port was published.

| Synthetic change from baseline | F1 control | Research API |
| --- | --- | --- |
| None | HTTP 200 Alive | HTTP 200 Alive. Empty authenticated snapshot returned 503 DATASET_NOT_READY. |
| Remove WEBSITE_HOSTNAME | HTTP 200 Alive | Exit 1 at TRANSPORT before listener creation. |
| Set WEBSITES_ENABLE_APP_SERVICE_STORAGE=true | HTTP 200 Alive | Exit 1 at STORAGE before listener creation. |
| Add a writable tmpfs directly at the private research directory | HTTP 200 Alive | Exit 1 at STORAGE before listener creation. |

Both images use a shell entrypoint and the same ASP.NET base, UID and IPv4 listener. The control goes directly from shell to Kestrel. The Research Worker dispatches the API mode before composing provider services and checks transport and storage before Kestrel starts. The Azure HTTP transport expects consistent platform-provided site metadata and explicit opt-in. The storage branch requires UID 1654, a writable private container-root overlay and directory permissions, even when SQLite is absent. The Research API's in-process 503 DATASET_NOT_READY requires a listener and authentication. The earlier Azure 503 at /health remains of unknown origin.

Azure control health makes a blanket port, base-image or registry incompatibility less likely on this app. The fixtures do not identify the actual Azure environment values, mount topology or failed startup branch. The next offline candidate should keep transport, authentication, TLS, UID and storage checks fail-closed. A narrow liveness split could let an already validated listener return Alive when storage is unavailable while denying authenticated snapshots without an approved store. It would not fix failures that occur before transport and listener validation.

## O1 attempt 8

PASS on 6c853d05094adcba7c06968a1c0dc48210bb588a from 2026-11-25T04:53:39.184340Z to 2026-11-25T04:53:39.185465Z.

101 .NET tests, 132 WP80 tests, eight receipt tests and eight Linux smoke cases passed. Source 6c853d05094adcba7c06968a1c0dc48210bb588a. Local image aiq-r115-liveness:api-6c853d05094a. OCI index sha256:460cc90afdc97613bc7e47a18db76ebcbc2e8f5232069eab98332490416f9853. Linux child sha256:a6c05c989ebfff7c6a616ca8e6a598308bf9bf8d0bb49fb8c11af7f866e12b38. Config sha256:bc10a4b08217314c0cbb563c2754dad7bea89c3a2a9a0b83c2acd32d3b959373. With a conflicting storage setting, separate private-directory mount, read-only root or corrupt synthetic SQLite file, the Worker emitted the fixed STORAGE_UNAVAILABLE marker, returned 200 Alive, denied unauthenticated snapshots with 401, and returned 503 DATASET_NOT_READY to the fake authenticated client. The valid empty-store fixture preserved its existing behavior. Wrong UID, missing platform hostname and malformed key still exited before serving. No raw settings, paths or exception text were logged. Owned containers were removed. No registry publication or Azure operation occurred.

Next action. Review the exact local prototype and separately authorize publication before any Azure comparison.

Azure mutations. 0.

This prototype applies only after explicit Azure lab transport validation. The existing store guard remains mandatory for any snapshot source. A partial store is disposed on validation failure, and the fallback rechecks the original Linux UID requirement before listening. Liveness-only mode keeps the source unavailable for that process. Local HTTPS retains its existing startup failure behavior, and known storage errors are handled only after they return. The prior Azure 503 cause is still unknown. No new monitoring, provider request, state import or deployment.

## O1 attempt 9

PASS on 0d222fe8aee46299a4d3ec5ec12eb6806ca8db17 from 2026-11-25T05:01:24Z to 2026-11-25T05:02:16.049395Z.

Registry tag ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-liveness-api-6c853d05094a. Source 6c853d05094adcba7c06968a1c0dc48210bb588a. OCI index sha256:460cc90afdc97613bc7e47a18db76ebcbc2e8f5232069eab98332490416f9853. Linux/amd64 child sha256:a6c05c989ebfff7c6a616ca8e6a598308bf9bf8d0bb49fb8c11af7f866e12b38. Config sha256:bc10a4b08217314c0cbb563c2754dad7bea89c3a2a9a0b83c2acd32d3b959373. Push attempted True. Qualified registry readback True. Registry index and Linux manifest bytes matched their local SHA-256 digests. The registry Linux manifest references the config digest verified byte-for-byte in the local OCI archive. No config blob was separately fetched. No Azure request, configuration update, restart, health probe or key access occurred. The existing parallel image rollback stands. Research API runtime readiness is still unverified.

Next action. Authorize a separate parallel-lab-only image apply with the existing approved memory-only key channel, bounded health and startup capture, and image-only rollback on failed health.

Azure mutations. 0.

## O0 attempt 9

BLOCKED on 603fad3a2eccdd3e9f5e8601c418fd5595e215ae from 2026-11-26T01:00:19.924631Z to 2026-11-26T01:03:09.397563Z.

The first logging read returned no HTTP status by 2026-11-26T01:00:36.188046Z. No settings or image mutation was attempted.

Next action. Retry that isolated read once before advancing.

Confirmed Azure mutations. 0.

## O0 attempt 10

PASS on 603fad3a2eccdd3e9f5e8601c418fd5595e215ae from 2026-11-26T01:00:13.335594Z to 2026-11-26T01:03:09.592173Z.

Activity HTTP 200 with 0 matching rows. Logging HTTP 200 verified True. Reads SITE_RECHECK 200, PLAN_RECHECK 200, QUOTA_RECHECK 200, LOGGING_RECHECK_FROM_ISOLATED_RECOVERY 200, IMAGE_RECHECK 200, ROUTING_PORT_PROJECTION 200. Quota CpuTime 0/3600000 Milliseconds, CpuTimeShortPeriod 0/180000 Milliseconds, WPStopRequests 0/15 Count. Port verified True. Baseline verified True. No key value was selected, used or emitted. 132 WP80 tests, eight receipt tests and four fake controller checks passed.

Next action. Apply the published candidate once.

Confirmed Azure mutations. 0.

## O2 attempt 5

PASS on 603fad3a2eccdd3e9f5e8601c418fd5595e215ae from 2026-11-26T01:01:46.796684Z to 2026-11-26T01:03:09.739450Z.

Source 6c853d05094adcba7c06968a1c0dc48210bb588a. Index sha256:460cc90afdc97613bc7e47a18db76ebcbc2e8f5232069eab98332490416f9853. Linux child sha256:a6c05c989ebfff7c6a616ca8e6a598308bf9bf8d0bb49fb8c11af7f866e12b38. Config sha256:bc10a4b08217314c0cbb563c2754dad7bea89c3a2a9a0b83c2acd32d3b959373. Worker ended 2026-11-26T01:02:57.818801Z. Result LIVENESS_HEALTH_PASS. Last control stage LIVENESS_STARTUP. Reason none. Writes APPLY_LIVENESS_IMAGE 200 at 2026-11-26T01:01:51.722305Z. Control-plane candidate verified True. Health 2026-11-26T01:02:06.723206Z no HTTP status TRANSPORT_OR_RESPONSE_UNVERIFIED, 2026-11-26T01:02:51.722850Z 200 ALIVE. Startup HTTP 200. Startup response class UNSUPPORTED_JSON_ENVELOPE. Markers none. Running digest and marker attribution are unverified. No setting mutation, restart command, key use or snapshot.

Next action. Report API liveness independently from startup attribution and snapshot availability.

Confirmed Azure mutations. 1.

## O3 attempt 6

PASS on 603fad3a2eccdd3e9f5e8601c418fd5595e215ae from 2026-11-26T01:02:57.818801Z to 2026-11-26T01:03:09.885125Z.

The app returned literal 200 Alive after the liveness image was configured. The approved rule retains that image. Restore state NOT_TRIGGERED. Restore reason none. Prior digest sha256:a972845fd52ad0487116c67d022770421abfa4242ca5c94928a51e4eaa89d914. PARALLEL_API_HEALTH_ACCEPTED=true. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false. Post-rollback health and data readiness remain unverified. Original staging, UI and production were outside scope.

Next action. Authorize a separate authenticated BTC/USD and ETH/USD snapshot check on the exact parallel API before claiming dataset or browser readiness.

Confirmed Azure mutations. 0.

## N4 attempt 3

BLOCKED on afdacbb09bebd76c84d168e9a72c36ee38b482df from 2026-11-28T17:02:06.521047Z to 2026-11-28T17:02:48.940507Z.

Finished at 2026-11-28T17:02:20.588314Z. All four management responses were HTTP 200. The exact parallel site was Running with normal usage and availability. Pre-probe plan counters were stop requests 0/15, daily CPU 0/3600000 ms and short CPU 0/180000 ms. The published liveness child sha256:a6c05c989ebfff7c6a616ca8e6a598308bf9bf8d0bb49fb8c11af7f866e12b38 and blank startup matched the expected configuration. The dedicated key shape was validated in memory. The BTC/USD POST started at 2026-11-28T17:02:12.575675Z and returned no HTTP status within its eight-second bound. ETH/USD was skipped after the unverified BTC/USD response. No authorized or rejected API response, snapshot data, or exact transport cause was observed. There were no Azure writes or health probes. Post-probe quota and current serving state remain unknown. The prior health pass is historical and does not establish current snapshot or public readiness.

Next action. Run one separately authorized anonymous health check on the exact parallel API to establish current reachability before another authenticated attempt.

Azure mutations. 0.

## N3 attempt 3

PASS on 5b7f180cae0f85c65bdcd3c256b8db5559d7c7dd from 2026-11-28T17:16:16.275679Z to 2026-11-28T17:16:38.704956Z.

At 2026-11-28T17:16:17.241215Z the single anonymous request returned HTTP 200 with literal Alive in 0.966 seconds. TLS verification passed. No redirects, retries, credentials, management requests, snapshots or Azure writes occurred. This is a fresh serving observation for the parallel API. It does not classify the earlier BTC/USD timeout. Authenticated data readiness and running image identity were not established. Post-probe quota was not queried.

Next action. Authorize one bounded BTC/USD snapshot check and one conditional ETH/USD check, with no retry and the same private key only in memory.

Azure mutations. 0.

## N4 attempt 4

BLOCKED on 2b75028dd907362f1a24309f66c4a23526e78c7b from 2026-11-28T17:18:02.300907Z to 2026-11-28T17:18:32.642012Z.

The worker finished at 2026-11-28T17:18:07.586788Z in 5.286 seconds. Four management responses were HTTP 200. The configured liveness child sha256:a6c05c989ebfff7c6a616ca8e6a598308bf9bf8d0bb49fb8c11af7f866e12b38 matched, and the dedicated key was confined to worker memory. Pre-probe plan usage was 0/15 stop requests, 0/3600000 daily CPU milliseconds and 0/180000 short-period CPU milliseconds. BTC/USD at 2026-11-28T17:18:05.899102Z and ETH/USD at 2026-11-28T17:18:06.819430Z each returned HTTP 503 with a schema-validated DATASET_NOT_READY error matching its request. Both reached the post-authentication snapshot handler. No data was returned. The response does not distinguish missing data from a storage guard rejection. No new health probe, settings mutation, data import, restart or Azure write occurred. Post-probe quota was not queried. PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

Next action. Review the existing private storage qualification and ingestion path offline before approving any live storage check or data provisioning.

Azure mutations. 0.

## N4 attempt 5

BLOCKED on 07cf3e3c31de03c61e79a8f880e28935214ed3f1 from 2026-11-28T17:21:45.726829Z to 2026-11-28T17:21:45.727594Z.

81 .NET tests, 40 fake WP11 diagnostic tests, and eight receipt tests passed. The current authenticated DATASET_NOT_READY contract cannot identify an empty or rejected store. The storage probe classifies existing host, kernel and writable-directory checks. It can create a private test directory and a temporary write/delete probe without opening SQLite. The strict chart initializer reads capped private stdin configuration and a separate validated private file before committing both instruments under exclusive writer ownership. Normal serve captures the source at startup. No qualified path currently delivers both inputs and transfers control to the API in the same final parallel Azure container. CLI core 2.89.1 is below the documented preview exec minimum. No Azure, Docker, provider, private data or credentials access occurred.

Next action. Separately qualify an authenticated interactive session into the exact parallel main container for one fixed-output storage qualification probe. Complete the storage probe before pursuing private file and stdin delivery.

Azure mutations. 0.

### Parallel lab storage and ingestion preflight

| Component | Existing contract | Decision |
| --- | --- | --- |
| Live snapshot handler | Both a missing store and a storage rejection can leave the liveness image with no snapshot source. The authenticated v1.0 error is DATASET_NOT_READY in either case. | Dataset readiness and storage compatibility remain unverified. |
| Worker storage probe | The fixed operation is dotnet /app/AIQuantTradingResearch.Worker.dll --research-storage-probe. It verifies explicit lab identity, UID 1654, writable private root overlay, path permissions and no conflicting mounts. It may create the private directory and uses a transient write/delete test. It reports only named booleans, including probeCleanup. SQLite and provider calls are outside this command. | Qualify one invocation only after an authenticated session is confirmed on the exact running parallel main container. This is a scratch-write probe. A qualified result does not establish dataset availability. |
| Strict importer | operator-chart-stdin requires an existing private import file. The initializer reads at most 4 KiB of private configuration on stdin and at most 1 MiB of private observations. It requires 1,000 contiguous completed one-minute candles per pair, null volume, the configured generation and matching transform key tuple. It preflights both instruments and verifies C# indicators before releasing the writer. | Treat the provider label as schema metadata. Bind provenance to the approved acquisition evidence. Per-instrument commits can leave compatible partial state for an exact retry. Keep API startup gated on both instruments. |
| Same-container transition | The bootstrap execs the API after successful initializer exit in the same container. The running liveness process captures its store source during startup. Existing configured serve mode does not invoke the initializer or reread its source after a side command. | The private file, stdin, writer exclusivity and startup transition must all be qualified together. Do not change startup mode or import into the running overlay on the assumption of hot adoption. |

The prior WP11 helper targets original staging and couples diagnostic startup to stop and restore. It is excluded from this parallel workflow. Current App Service guidance offers an authenticated portal container shell and Azure CLI preview exec on 2.90.0 or later. The installed 2.89.1 CLI remains below that minimum. Detached execution does not return output or exit status, and the preview command has no file-transfer capability. SCM 403 observations leave access on this app unverified. [Microsoft App Service container access](https://learn.microsoft.com/en-us/azure/app-service/configure-linux-open-ssh-session)

The smallest live diagnostic would be one approved use of the existing portal terminal in the exact parallel main container with a short operator deadline and fixed output only. Verify the target and app-container context first. If the shell or UID cannot be verified, stop. If the existing probe rejects storage or reports incomplete cleanup, stop before import. No dataset, key, path inventory, environment dump, settings change, restart or new service is part of that test. Even a passing guard check leaves private file and stdin delivery and the writer handoff to qualify. The ephemeral overlay remains non-durable. [WP58 strict initializer and handoff evidence](prompters/release-1.15-wp58-phase-f-staging-initialization-runbook.md)

PUBLIC_RUNTIME_VERIFIED=False. liveAttemptReady=false.

## N4 attempt 6

BLOCKED on d1d3856aaed4a94a78a5820f5b3b25f5f46b5042 from 2026-11-28T17:24:29.366388Z to 2026-11-28T17:24:29.367103Z.

No connected authenticated portal terminal is available in this session. Installed Azure CLI core 2.89.1 does not recognize webapp exec. Local help exited 2. The documented minimum remains 2.90.0. No Azure or Kudu request was sent. No probe ran, no scratch directory or file was created, and no private data or key was accessed. Storage compatibility and ingestion remain unverified.

Next action. Use the already signed-in portal terminal for the exact parallel app. Confirm app-container context and UID 1654, then run the fixed bounded probe once and return only its boolean result.

Azure mutations. 0.

The operator command is timeout -k 2s 15s dotnet /app/AIQuantTradingResearch.Worker.dll --research-storage-probe, after explicit site and main-container selection, UID 1654 verification and timeout availability. Return only WP11_STORAGE_PROBE and its fixed booleans. If context, UID, the deadline utility or cleanup cannot be verified, stop. [Microsoft App Service container access](https://learn.microsoft.com/en-us/azure/app-service/configure-linux-open-ssh-session)

## N4 attempt 7

BLOCKED on 01e5759add0c4b4d9dd6537914664a52c45d681d from 2026-11-28T19:15:12.297355Z to 2026-11-28T19:15:12.298851Z.

The owner-provided screenshot shows SSH CONN CLOSE on the parallel app's SCM WebSSH page with no usable shell prompt. No probe result or authenticated main-container context was shown. This evidence does not establish the cause of the terminal closure. The accepted API Dockerfile uses a shell bootstrap and declares only the HTTP service port. No Azure or SCM command was issued by Codex and no scratch operation or import was initiated.

Next action. Use an existing authenticated Cloud Shell with Azure CLI 2.90.0 or newer. Open one interactive az webapp exec session on the exact parallel app using /bin/sh. Verify the site, app-container context and UID 1654 before the bounded probe.

Azure mutations. 0.

For the owner-operated alternative, check az version in the existing Cloud Shell. If it meets the minimum, use az webapp exec --subscription 7f5eabb5-80f5-4369-88be-b14a6de763f1 --resource-group rg-aiq-r115-parallel-lab-wus2-7f5eabb5 --name aiqr115-parallel-lab-wus2-7f5eabb5 --shell /bin/sh. Use the interactive session to receive the probe result. If the connection closes or the UID differs, stop and report the fixed status only. [Microsoft App Service interactive container access](https://learn.microsoft.com/en-us/azure/app-service/configure-linux-open-ssh-session)

## N4 attempt 8

BLOCKED on 7a4051f48d3ff0fb96cb68772b5c9def0c6c3208 from 2026-11-28T19:31:10.925629Z to 2026-11-28T19:31:10.926973Z.

Azure Cloud Shell CLI 2.91.0 opened an interactive session on the specified app. The fixed checks found the Worker assembly and an instance marker. The expected site name was not verified and the interactive UID was neither 1654 nor root. No context-qualified storage probe was submitted. Exit returned to the Cloud Shell prompt. No key, environment value, instance ID, raw terminal output, dataset files or application payload were captured in the receipt. No scratch write, application configuration change, import or restart occurred.

Next action. Prototype a fixed authenticated snapshot error distinction for rejected storage versus missing data inside the running Worker. Preserve the existing storage guard, bounded DTO and public liveness behavior.

Azure mutations. 0.

## S0 attempt 1

PASS on bc451bedf3b9dc717d5d3ba9e2df8997088752e9 from 2026-11-28T21:08:22.741058Z to 2026-11-28T21:08:22.745716Z.

The platform startup catch clears the serving store after expected qualification errors. The endpoint currently maps every null source to DATASET_NOT_READY. D4-A lists an exact fixed error vocabulary and the Python client rejects unknown codes. This owner-scoped additive proposal retains the request, correlation, bounded v1.0 DTO and all existing errors. The matching client will recognize the new 503 code and reuse the existing DatasetUnavailable presentation state. Older strict clients require a coordinated client-first rollout to recognize the new code. This local PR does not authorize any rollout. No Azure or registry operation.

Next action. Carry a typed startup outcome through the authenticated handler and qualify the response table locally.

Azure mutations. 0.

### Authenticated storage response contract

This owner-scoped change carries the result of the real startup qualification in [ResearchSnapshotEndpoint.cs](../../../src/AIQuantTradingResearch.Worker/ResearchSnapshotEndpoint.cs) and preserves the checks in [ResearchStorageBoundary.cs](../../../src/AIQuantTradingResearch.Infrastructure/Persistence/Sqlite/ResearchStorageBoundary.cs). The standalone scratch probe is unnecessary for serving classification and stays outside the request path.

| Validated request outcome | HTTP and response |
| --- | --- |
| No valid API key | 401 UNAUTHORIZED. No storage disclosure. |
| Expected storage qualification rejection after platform identity and transport validation | 503 STORAGE_UNAVAILABLE. Generic existing bounded error envelope. |
| Qualified storage with no serving source | 503 DATASET_NOT_READY through the existing data readiness path. |
| Qualified available snapshot | 200 with the existing v1.0 snapshot DTO. |
| Anonymous GET /health after listener startup | 200 literal Alive independent of storage. |

Run authentication and existing request validation before any storage response. Derive the rejection only from the bounded startup code path. Keep unexpected startup errors fatal. Keep the startup UID and transport checks and the storage guard. Existing direct endpoint callers without a qualification observation retain their documented missing-source behavior. Extend the fixed 503 allowlist in the [Python client](../../../python/presentation/research_snapshot_client.py) and reuse DatasetUnavailable in the chart. A separately authorized rollout must qualify the updated client before exposing the server code to any strict client. The [D4-A proposal](RELEASE_1.15_WP01_FOUNDATIONAL_CONTRACT_PROPOSALS.md#d4-a-error-envelope-and-conformance) and historical receipts are preserved.

Validate C# and Python shape, bounds, failure precedence, last-good retention and chart behavior. In the pinned local image, run synthetic guards and the existing strict initializer for a ready pair. No import into Azure, provider request, publication or deployment is part of S0 through S3.

## S1 attempt 1

PASS on `24d875094d89b746be1729e14486c500601eeb75` from 2026-11-28T21:08:22.745716Z to 2026-11-28T21:12:15Z.

Worker startup captures Qualified or Rejected from OpenValidatedServingStore. The existing expected-failure platform HTTP fallback still revalidates service UID. Only Rejected can emit the bounded v1.0 STORAGE_UNAVAILABLE response, after authentication and request validation. Qualified without a serving source remains DATASET_NOT_READY. Direct Create callers have NotObserved and retain their previous missing-source response. Valid zero-row snapshot DTOs retain their existing behavior. The strict client accepts the new HTTP 503/code pair only with matching correlation and maps it to the existing DatasetUnavailable chart state. Qualify the matching client before exposing the code to legacy strict clients. Chart, guards, bootstrap, auth and transport are unchanged.

Azure operations and mutations. 0. Registry publications. 0.

## S2 attempt 1

FAIL by 2026-11-28T21:12:12Z.

System Python lacked pandas and Streamlit. The run discovered 56 tests and reported 26 missing-dependency errors across 22 test methods, including subtests. The script stopped before the receipt command. The rerun used the existing project virtual environment without installing dependencies.

Azure operations and mutations. 0. Registry publications. 0.

## S2 attempt 2

PASS on `24d875094d89b746be1729e14486c500601eeb75` in the 2026-11-28T21:08:22.745716Z to 2026-11-28T21:16:02.158863Z evaluation window.

126 .NET, 35 Python client, 56 Python chart and 8 receipt tests passed with zero skips. Existing .NET analyzer and Streamlit bare-mode warnings were nonfatal. The strict client tests included request correlation, wrong status, generic error shape and retention of disconnected last-good data. All six real Linux cases passed. No broader qualification, browser run or live acceptance.

| Suite | Passed | Failed | Skipped | Exit |
| --- | ---: | ---: | ---: | ---: |
| .NET snapshot endpoint, storage boundary and initializer | 126 | 0 | 0 | 0 |
| Python strict snapshot client | 35 | 0 | 0 | 0 |
| Python chart with existing virtual environment | 56 | 0 | 0 | 0 |
| Python receipt schema | 8 | 0 | 0 | 0 |

```powershell
dotnet test tests/AIQuantTradingResearch.Infrastructure.Tests/AIQuantTradingResearch.Infrastructure.Tests.csproj -c Release --no-restore --filter 'FullyQualifiedName~ResearchSnapshotEndpointTests|FullyQualifiedName~ResearchStorageBoundaryTests|FullyQualifiedName~ResearchStateInitializationTests' --verbosity quiet
python -B -m unittest discover -s python/presentation -p 'test_research_snapshot_client.py' -q
& $projectVenvPython -B -m unittest discover -s python/presentation -p 'test_research_chart.py' -q
python -B -m unittest tests.runtime.release_1_15.test_recovery_gate_receipts -q
```

Azure operations and mutations. 0. Registry publications. 0.

## S3 attempt 1

PASS on `24d875094d89b746be1729e14486c500601eeb75` from 2026-11-28T21:12:33Z to 2026-11-28T21:16:02.158863Z.

| Linux/amd64 case | Anonymous health | Authenticated BTC/USD and ETH/USD | Missing or invalid key |
| --- | --- | --- | --- |
| Qualified storage, no SQLite database | `200 Alive` | `503 DATASET_NOT_READY` | `401 UNAUTHORIZED` |
| Storage guard rejects read-only root | `200 Alive` | `503 STORAGE_UNAVAILABLE` | `401 UNAUTHORIZED` |
| Qualified via existing strict initializer | `200 Alive` | `200` full v1.0 DTO | `401 UNAUTHORIZED` |

Both instruments returned 503 DATASET_NOT_READY with qualified storage and no SQLite database, 503 STORAGE_UNAVAILABLE after the real guard rejected a read-only root, and 200 full after existing strict operator-chart-stdin synthetic initialization. Every serving case returned anonymous 200 Alive and 401 UNAUTHORIZED for missing or wrong keys, with no correlation or storage disclosure. The two 503s retained instrument and epoch and used the bounded generic v1.0 error envelope. With rejected storage, unauthenticated malformed input remained 401, and authenticated malformed JSON, unsupported instrument and oversized input remained 400, 422 and 413. The strict Python DTO validator checked the actual response bytes. The ready fixture returned 1,000 candles per instrument, null volume, 19 null SMA(20) warmup rows and 981 populated SMA(20) values. Wrong UID, missing platform hostname and malformed key exited 1 at STORAGE, TRANSPORT and LISTENER respectively. Fixed startup markers matched. All owned containers, overlays, build context and OCI archive were removed. Exact candidate and sanitized evidence retained. Simulated platform settings are local fixtures.

| Artifact | Immutable identity |
| --- | --- |
| Source commit | `24d875094d89b746be1729e14486c500601eeb75` |
| Source tree | `fdc29cef26dc053158b4b8d1206ed70826905149` |
| Sorted path-to-file SHA-256 context manifest | `sha256:61ec2962642b686121693357be1fb5795495e5433d6b16c9a351f8c97f486068` |
| Local image ID and OCI index | `sha256:d0b383e2d5e77b2d0f0f97fee0a0e415ff71fd0357a0468569c54c0d43b98be7` |
| Linux/amd64 child manifest | `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c` |
| Linux/amd64 config | `sha256:880c3b29ffbcd20a5d6e48176d58a0d3d6e05b0c756f166bf460c2aed350ad71` |

Build used the cached `mcr.microsoft.com/dotnet/aspnet:10.0` pin `sha256:e4b445f93a5deeb6bd7de300febceb8dd7e481ac65ccf1b474eddc3642a3010f`, tracked Dockerfile/bootstrap and framework-dependent no-restore Worker output. The archive verified the local image/index, Linux child and config byte digests, source label, UID/GID 1654:1654 and port 52731. This records one build and its immutable local bytes. Independent rebuild equivalence and registry identity were outside scope.

```powershell
dotnet publish src/AIQuantTradingResearch.Worker/AIQuantTradingResearch.Worker.csproj -c Release --no-restore --self-contained false -o "$context/research" --verbosity quiet
docker build --platform linux/amd64 --pull=false --network=none --label 'org.opencontainers.image.revision=24d875094d89b746be1729e14486c500601eeb75' --tag 'aiq-r115-storage:api-24d875094d89' --file container/release_1_15/research-api.Dockerfile "$context"
python -B qualify_storage_distinction.py 24d875094d89b746be1729e14486c500601eeb75 aiq-r115-storage:api-24d875094d89
docker image save -o "$ownedArchive" aiq-r115-storage:api-24d875094d89
```

The temporary driver used `docker create --pull never --network none`, dropped capabilities and enabled no new privileges. The probe joined only each owned network namespace and issued bounded requests over loopback. The ready fixture used synthetic one-minute OHLC-only data and the existing strict bootstrap with owner-only file permissions and bounded fake stdin configuration. The driver was retained locally. Its SHA-256 is `922d07109e0f3bb66734e32fa9475b238afc4e8927c99f2334be7733bce52a6d`.

Azure operations and mutations. 0. Registry publications. 0.

`PARALLEL_API_HEALTH_ACCEPTED=true` remains historical. Current Azure storage and authenticated dataset readiness remain unknown. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

Review PR #480. Obtain separate authorization for exact-image publication and a bounded parallel-lab-only deployment with rollback to a freshly verified baseline.

## Authenticated storage candidate registry publication

PASS from 2026-11-28T21:37:46.667146Z to 2026-11-28T21:38:10.866075Z. The approved local image from source `24d875094d89b746be1729e14486c500601eeb75` was published once as `ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-storage-api-24d875094d89`. The tag preflight found no existing reference. The local image ID, Linux/amd64 platform, source revision, service user, and port matched S3 before publication.

| Registry verification | Digest |
| --- | --- |
| OCI index bytes resolved from the tag | `sha256:d0b383e2d5e77b2d0f0f97fee0a0e415ff71fd0357a0468569c54c0d43b98be7` |
| Linux/amd64 child manifest bytes | `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c` |
| Config digest in the verified child manifest | `sha256:880c3b29ffbcd20a5d6e48176d58a0d3d6e05b0c756f166bf460c2aed350ad71` |

The registry index and Linux/amd64 child byte hashes matched the local OCI archive verification. The child manifest referenced the exact locally verified config digest. The registry config blob was outside this readback.

Use `ghcr.io/samuel-santos-engineer/aiquanttradingresearch@sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c` as the candidate reference for a separately approved parallel-lab deployment. Verify the current configured rollback digest and qualification gates first. The last recorded configured parallel-lab child is `sha256:a6c05c989ebfff7c6a616ca8e6a598308bf9bf8d0bb49fb8c11af7f866e12b38`. The matching client must be qualified before exposing the new error code to any strict legacy client.

Registry publications. 1. Azure operations and deployments. 0. Current Azure storage and dataset readiness remain unknown. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Authenticated storage candidate parallel-lab deployment

The first attempt from 2026-11-28T21:42:46.310733Z to 2026-11-28T21:43:11.129169Z was BLOCKED at LOGGING_RECHECK with no HTTP status. Site, plan and quota reads returned 200. No configuration write, health probe, settings read or authenticated snapshot followed.

The bounded retry from 2026-11-28T21:43:49.824350Z to 2026-11-28T21:45:01.085250Z verified the logging configuration, Running and enabled site, exact Linux F1 plan, Normal usage and availability, HTTPS-only, blank startup override, expected runtime settings, port 52731 and the existing private key channel. Pre-apply counters were 0/15 stop requests, 0/3,600,000 daily CPU ms and 0/180,000 short-period CPU ms. Post-probe quota was outside scope. The rollback child `sha256:a6c05c989ebfff7c6a616ca8e6a598308bf9bf8d0bb49fb8c11af7f866e12b38` matched fresh ARM configuration and the GHCR manifest byte digest.

One approved image-only PATCH at 2026-11-28T21:43:57.669916Z returned HTTP 200 on `aiqr115-parallel-lab-wus2-7f5eabb5`. Both readbacks matched candidate `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c`. The settings, startup override, UI, original staging and production were outside the mutation scope. No explicit restart, key rotation, registry write, storage probe, data transfer or import occurred.

| Observation | Request UTC | Result |
| --- | --- | --- |
| Anonymous GET /health, first observation | 2026-11-28T21:44:12.670376Z | No HTTP response captured |
| Anonymous GET /health, second observation | 2026-11-28T21:44:57.673554Z | HTTP 200, literal Alive, TLS verified |
| Authenticated BTC/USD snapshot | 2026-11-28T21:44:58.722755Z | HTTP 503 STORAGE_UNAVAILABLE, strict v1.0 envelope and request correlation verified |
| Authenticated ETH/USD snapshot | 2026-11-28T21:44:59.605123Z | HTTP 503 STORAGE_UNAVAILABLE, strict v1.0 envelope and request correlation verified |

The bounded diagnostic acceptance passed. The candidate remains configured and conditional rollback was not triggered. The live authenticated handler reported storage qualification rejection for both instruments. The specific guard predicate and runtime image digest remain unverified. Zero snapshots were accepted as data-ready. The lab key was used only in memory for the two authorized requests. The helper defaulted to PLAN_ONLY and passed ten synthetic classifier and apply/rollback checks before live execution.

Azure mutations. 1 image-only PATCH. Registry publications. 0. `PARALLEL_API_HEALTH_ACCEPTED=true` for this bounded observation. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

Next action. Review the existing storage guard and its fixed diagnostic fields to narrow the rejecting condition before any storage change or import.

## Authenticated storage rejection source review

On 2026-11-28, reviewed the running candidate's source and the bounded parallel-lab deployment evidence. The correlated `STORAGE_UNAVAILABLE` replies prove the Worker reached the platform HTTP storage fallback. They identify the startup storage branch, which includes directory qualification, an existing SQLite store open, and transform validation. A genuinely absent database after successful qualification takes the distinct `DATASET_NOT_READY` path.

| Check | What the evidence establishes |
| --- | --- |
| Platform transport identity and service UID | `FromSettings` requires the platform identity and transport opt-ins. The fallback revalidates Linux and all four UID fields as 1654 before the listener can serve. Those gates passed for the responding Worker. |
| Storage host options | The configured storage-disable flag, expected root mount and private directory matched the deployment preflight. The actual values seen by the storage guard were outside observed evidence. |
| Kernel mount policy | Mount-table syntax and bounds, propagation flags anywhere in the table, nested private mounts, and the selected writable root overlay can each cause rejection. In particular, the parser rejects a shared or master marker even on an unrelated mount. This is a source-backed candidate with no live mount evidence yet. |
| Private directory | Symlink, mode, enumeration and writable-probe checks can reject even if the root mount passed. None was observed separately. |
| Existing state | Opening a present SQLite store or validating its transform snapshot can fail after directory qualification. Existing state and its contents were outside the deployment probe. |

The existing startup log records one fixed storage marker for the whole fallback. The existing `--research-storage-probe` separates host opt-in, kernel and private directory using booleans. It can create the private directory or write and remove a scratch file, and it never opens SQLite. The earlier shell did not establish exact app context and UID, so that probe remains unrun in the qualified lab context. The current HTTPS contract and historical log evidence cannot identify a particular mount, mode, probe failure or store failure.

Focused cached `ResearchStorageBoundaryTests` and `ResearchSnapshotEndpointTests` passed 101/101 with zero runner skips using `dotnet test` in Release with `--no-build --no-restore`. The Linux-only directory test body is OS-gated on this Windows run. S3 remains the evidence for the actual local Linux runtime. No guard, Azure configuration, runtime image, response contract or private state changed during this review.

Recommended next diagnostic. Add one fixed, allowlisted reason to the existing private startup marker at each relevant failure boundary. Separate host options, kernel evidence or mount topology, private directory checks, and existing state open or transform validation. If the mount rule rejects, distinguish propagation, nested mounts, root identity and writability using fixed reason categories. Preserve the existing guard decisions, fatal UID check and public/authenticated responses. Qualify with synthetic cases first and separately approve any instrumented candidate or attributable live diagnostic read.

Azure operations and mutations. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Fixed storage startup reason qualification

On 2026-11-28, the local diagnostic candidate added a fixed reason to the existing startup log when the platform HTTP Worker takes the storage fallback. The legacy marker, guard decisions, fatal UID check, liveness, authentication and HTTP response schema are preserved. The collector projects exact allowlisted values and rejects unknown labels or suffixes. Projected records cannot establish an exact startup attempt, container role or running image digest.

| Boundary | Fixed reasons |
| --- | --- |
| Configuration and path | `HostOptions`, `PrivatePath` |
| Kernel and mount evidence | `KernelEvidence`, `MountPropagation`, `NestedPrivateMount`, `RootMountIdentity`, `RootMountReadOnly` |
| Directory and state | `PrivateDirectory`, `StateOpen`, `StateValidation` |
| Expected fallback without a recorded category | `Unclassified` |

Focused verification passed with exits 0. The .NET storage, endpoint and initializer suites passed 132 tests, the Python WP80 collector suite passed 127, and the receipt schema passed 8. Existing .NET analyzer warnings were nonfatal. The Windows run reported zero runner skips, with Linux-only test code qualified separately. Synthetic mount rows covered shared and master propagation on unrelated mounts, nested mounts, duplicate root identity, malformed evidence and read-only root. Collector tests covered all labels in text and JSON fixtures and rejected unknown or suffixed text.

```powershell
dotnet test tests/AIQuantTradingResearch.Infrastructure.Tests/AIQuantTradingResearch.Infrastructure.Tests.csproj -c Release --no-restore --filter 'FullyQualifiedName~ResearchStorageBoundaryTests|FullyQualifiedName~ResearchSnapshotEndpointTests|FullyQualifiedName~ResearchStateInitializationTests' --verbosity quiet
python -B -m unittest discover -s eng/azure-cli/r1.15-qualification -p 'test_wp80_diagnostic_error.py' -q
python -B -m unittest tests.runtime.release_1_15.test_recovery_gate_receipts -q
python -B qualify_storage_startup_reasons.py afa7a55433284e7367a3466a4e0caceda226da91 aiq-r115-storage-reasons:api-afa7a5543328
```

All 11 Linux/amd64 cases passed. Six real fallback fixtures emitted the legacy marker plus the expected reason: `RootMountReadOnly`, `HostOptions`, `PrivatePath`, `RootMountIdentity`, `PrivateDirectory` and `StateOpen`. Both instruments returned the existing authenticated `503 STORAGE_UNAVAILABLE` envelope without the reason. Anonymous health returned `200 Alive`, missing or invalid keys returned 401, and malformed authenticated requests retained 400, 422 and 413. The qualified empty and ready fixtures emitted no rejection marker and retained `503 DATASET_NOT_READY` and full 200 DTOs. Incorrect UID, missing hostname and malformed listener key still exited 1. The Linux runtime matrix did not induce `StateValidation` or reproduce the Azure mount namespace. The exact live rejection remains unknown.

| Artifact | Immutable identity |
| --- | --- |
| Source commit | `afa7a55433284e7367a3466a4e0caceda226da91` |
| Source tree | `b03c6c7c667970a2f4c1610d1408d1a75547f3bf` |
| Context manifest | `sha256:e9cabf420d907170e5f35771fabe2b7658d675998194112b023ce0736fd30c3c` |
| Local OCI index | `sha256:abc8ad849403249aeb69f18e9878a9147312afaaf4a04fbe206422a1fb603f40` |
| Linux/amd64 child | `sha256:22a1527f100a9806e29ae4f0f7f28808887b3f506410d9a970ee01823a93594b` |
| Config | `sha256:a113f0d9319d4f974000ff5a3a4fccd89b618b0895acafc51cdd43552d4cea66` |

The build used the tracked Dockerfile and bootstrap, cached pinned base, framework-dependent no-restore Worker output, no pull and network-disabled build instructions. The saved OCI archive verified exact digest bytes, source revision, UID/GID and port. The owned test containers, archive and build context were removed. The local image and synthetic driver were retained. Driver SHA-256 is `69c5c3cc3c0abb3c8df7759e36a8d7df8b42d969c9a0394da09f0e195aae2140`.

Azure operations and mutations. 0. Registry publications. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

Next action. Separately approve exact-image publication. Before a diagnostic deployment, qualify attributable startup-log collection and verify the parallel-lab rollback reference.

## Fixed storage startup reason candidate registry publication

PASS from 2026-11-28T22:08:21.576268Z to 2026-11-28T22:08:39.439429Z. Published exactly one source-bound API image to `ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-storage-reasons-api-afa7a5543328`. The tag preflight found no existing reference. Local identity, platform, source revision `afa7a55433284e7367a3466a4e0caceda226da91`, service user and exposed port matched the qualified candidate before publication.

| Registry readback | Qualified digest |
| --- | --- |
| OCI index bytes | `sha256:abc8ad849403249aeb69f18e9878a9147312afaaf4a04fbe206422a1fb603f40` |
| Linux/amd64 child manifest bytes | `sha256:22a1527f100a9806e29ae4f0f7f28808887b3f506410d9a970ee01823a93594b` |
| Config descriptor in the verified child | `sha256:a113f0d9319d4f974000ff5a3a4fccd89b618b0895acafc51cdd43552d4cea66` |

The registry index and child manifest hashes matched the local OCI artifacts. The child referenced the config digest previously verified from local bytes. The registry config blob was outside the readback.

The currently deployed parallel-lab image was outside this publication step. Before a separate deployment, verify the configured rollback image and qualify startup-log attribution to the exact main-container attempt. The actual live storage rejection remains unknown.

Registry publications. 1. Azure operations and mutations. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Diagnostic deployment read-only preflight

On 2026-11-28, verified the rollback reference and evaluated startup-log attribution for the existing parallel-lab app. The diagnostic candidate remained outside Azure configuration.

| Check | Result |
| --- | --- |
| Exact app and rollback configuration, 2026-11-28T22:14:36.064144Z to 2026-11-28T22:14:47.089159Z | ARM site and config/web returned 200. The exact parallel app was Running, enabled, HTTPS-only, normally available and on the expected plan. Startup override was blank. Configured child `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c` matched the expected rollback. |
| Rollback registry manifest | The exact GHCR child was retrievable by digest. Raw manifest hash and the locally qualified config descriptor matched. |
| Startup inventory | HTTP 200 with nine metadata records. Recognized fields were date, filename, instance, outcome and sizeBytes. No main-container role or startup-attempt field was observed. |
| Structured startup summary | HTTP 200 on the exact SCM host. Three entries exposed instance and Startup field names without a recognized explicit container role or attempt identity. No raw body was retained. |
| Prior deployment file selection | HTTP 200. Three success files matched the previous deployment date. A unique safe file could not be selected, so the conditional named-file fetch was not sent. |

Microsoft documents file selection by filename and filtering by worker instance. Azure CLI source also shows a separate structured startup summary used with ARM runtime status. These routes establish reachability and worker metadata. The observed metadata did not establish an exact main-container startup attempt or running digest. [Azure CLI startup logs](https://learn.microsoft.com/en-us/cli/azure/webapp/log/startup) [Azure CLI App Service implementation](https://github.com/Azure/azure-cli/blob/dev/src/azure-cli/azure/cli/command_modules/appservice/custom.py)

Rollback reference PASS. Startup attribution BLOCKED. No deployment, restart, public serving request, settings or key read, or startup log-file body retrieval. Azure reads. 5, counting two ARM and three SCM requests. Azure mutations. 0. Registry reads. 1. Registry publications. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

Next action. Identify an existing log record that explicitly binds the app's main container to the prior deployment window, for example via the portal main-container filter if that container is visible. Keep the candidate deployment gated until that evidence is available.

## Exact deployment window startup attribution

BLOCKED. One read-only `LinuxLogViewer` request on the exact parallel lab returned HTTP 200 from 2026-11-28T22:31:16.552296Z to 2026-11-28T22:31:21.057812Z. The inspected deployment window was 2026-11-28T21:43:57.669868Z through 2026-11-28T21:45:01.085250Z. The returned detector identity matched the app. The response had one table row with a recognized message field and no verified timestamp, container role or attempt identity. Zero records could be tied to the window or to a main-container startup attempt. This is an attribution gap. The response establishes neither that the app container failed to start nor that the platform recorded no other logs.

The bounded projection passed six synthetic cases, including a uniquely identified main attempt, sidecar rejection, missing attempt ID, out-of-window record, wrong container name and competing attempts. Live output retained only status, fixed field names and aggregate counts. No raw message, ID, path, body or settings were recorded.

Azure operations. 1 read, 0 mutations. No health request, restart, settings access, publishing or deployment. The verified rollback reference from the previous preflight remains historical. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

Next action. If the existing Azure Portal shows the exact app container for this interval, use one sanitized record with its timestamp and explicit main-container attempt association. If only Kudu or unbound app-wide messages are available, keep deployment gated and evaluate an attributable diagnostic channel separately.

## D0 attempt 1

BLOCKED. The nonsecret Azure and GHCR checks passed. The dedicated private key availability check remains unverified.

| D0 check | Exact result |
| --- | --- |
| Target | `aiqr115-parallel-lab-wus2-7f5eabb5`, group `rg-aiq-r115-parallel-lab-wus2-7f5eabb5`, expected subscription and its existing West US 2 Linux F1 plan |
| Quota | 0/15 stop requests, 0/3,600,000 daily CPU ms, 0/180,000 short CPU ms |
| Site and config | Running and enabled, Normal usage and availability, HTTPS-only, empty startup override, expected rollback child configured |
| Logging | Existing Information filesystem logging verified |
| Candidate index and Linux/amd64 child | `sha256:abc8ad849403249aeb69f18e9878a9147312afaaf4a04fbe206422a1fb603f40`, `sha256:22a1527f100a9806e29ae4f0f7f28808887b3f506410d9a970ee01823a93594b` |
| Candidate config and source | `sha256:a113f0d9319d4f974000ff5a3a4fccd89b618b0895acafc51cdd43552d4cea66`, `afa7a55433284e7367a3466a4e0caceda226da91` |
| Rollback child | `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c` |
| Dedicated key | Automatic approval review rejected the App Settings list and in-memory key check before execution. The key was not read and its availability is unknown. |

Three immutable GHCR reads verified candidate index and child bytes, the candidate config descriptor, and the rollback child bytes and config descriptor. Five allowed ARM GETs all returned 200 from 2026-11-28T23:18:29.043963Z to 2026-11-28T23:18:38.845594Z. No App Settings list, key read, restart, provider access, startup log lookup or serving request occurred. Azure mutations. 0. Registry publications. 0.

Seven synthetic temporary-experiment checks and ten existing synthetic controller checks passed. The first plan-only invocation exited 1 because its unused preflight module was absent. The dependency was removed and the default and tests then passed. A recovered readback never repeats the apply PATCH, and rollback in the plan runs after successful and failed observations. Synthetic tests do not establish Azure acceptance.

### Prospective D1-D3 procedure awaiting explicit approval

Historical startup attribution remains BLOCKED and is no longer a prerequisite. Reverify the exact lab image and baseline immediately before the one image-only PATCH. Stop on unexpected drift. Use a provider-supported conditional write if available. The fallback is GET/compare immediately before each write with readback and no overwrite of unexpected image drift. This fallback leaves a possible concurrent-write interval. The API configuration contract does not establish conditional-write support. [App Service configuration update](https://learn.microsoft.com/en-us/rest/api/appservice/web-apps/update-configuration)

After verifying the configured candidate, allow up to three bounded anonymous `/health` requests in 180 seconds, stopping on literal `200 Alive`. Send one authenticated BTC/USD snapshot, then one ETH/USD snapshot only after a recognized, correlated BTC/USD response. Use the existing strict client DTO checks and retain only fixed codes and aggregates. One optional sanitized startup-log observation may inspect the new apply window. If unbound or unavailable, proceed with the REST evidence and keep the exact reason unknown.

Restore the verified rollback child after observation even if diagnostic acceptance passes, unless the owner explicitly authorizes retention. Reconcile ambiguous writes by readback and never resend. Stop without a rollback PATCH on unexpected image drift. Verify rollback configuration and, if feasible, make one anonymous health observation. Keep diagnostic result, rollback configuration and rollback serving status separate.

D1, D2 and D3 were not run. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`. The next action is direct owner authorization for the dedicated key availability check and the exact temporary image-only experiment.

## Bounded parallel-lab storage diagnostic execution

The owner explicitly approved reading the existing lab key in memory and applying the exact candidate. The temporary experiment ran from 2026-11-28T23:34:01.357633Z through 2026-11-28T23:34:51.577756Z. The exact target was `aiqr115-parallel-lab-wus2-7f5eabb5` in `rg-aiq-r115-parallel-lab-wus2-7f5eabb5`. Historical startup attribution remained outside the gate and was not re-queried.

| Gate | Result | Evidence |
| --- | --- | --- |
| D0 | PASS | Seven HTTP 200 pre-apply management responses verified the exact West US 2 Linux F1 app, healthy plan quota, HTTPS-only, empty startup override, expected settings, port and rollback. The Information logging configuration matched. The dedicated lab key was verified in memory. |
| D1 | PASS | One image-only PATCH returned 200 at 2026-11-28T23:34:09.790218Z. Config readback matched `sha256:22a1527f100a9806e29ae4f0f7f28808887b3f506410d9a970ee01823a93594b`. |
| D2 | Diagnostic PASS | One health GET and two strict, correlated snapshot checks classified storage unavailability. A single prospective startup-log request did not yield an attributable marker. |
| D3 | PASS | One image-only rollback PATCH returned 200 at 2026-11-28T23:34:33.343488Z. Readback matched `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c`. One subsequent health GET returned 200 Alive. |

Candidate source `afa7a55433284e7367a3466a4e0caceda226da91`, OCI index `sha256:abc8ad849403249aeb69f18e9878a9147312afaaf4a04fbe206422a1fb603f40` and config descriptor `sha256:a113f0d9319d4f974000ff5a3a4fccd89b618b0895acafc51cdd43552d4cea66` were previously verified by digest in D0. Pre-apply quota was 0/15 stop requests, 0/3,600,000 daily CPU ms and 0/180,000 short CPU ms. Post-probe quota is unknown. The two submitted PATCH bodies each contained only `linuxFxVersion`. An immediate compare and readback guarded each mutation. Atomic conditional-write support was unverified, leaving a residual concurrent-write interval. No settings or key mutation, explicit restart, original staging or UI access, provider acquisition or import occurred.

| Live observation | UTC request start | Result |
| --- | --- | --- |
| Candidate anonymous /health | 2026-11-28T23:34:24.790577Z | 200 literal Alive, TLS verified |
| Candidate authenticated BTC/USD | 2026-11-28T23:34:25.733455Z | 503 STORAGE_UNAVAILABLE, strict v1.0 and correlation verified |
| Candidate authenticated ETH/USD | 2026-11-28T23:34:26.653298Z | 503 STORAGE_UNAVAILABLE, strict v1.0 and correlation verified |
| Restored anonymous /health | 2026-11-28T23:34:50.608686Z | 200 literal Alive |

The prospective startup-log read returned HTTP 200 and `UNSUPPORTED_JSON_ENVELOPE` under the bounded sanitizer. No raw body was retained and no additional log query was made. No storage reason was attributed to the exact main-container attempt. Neither configuration readback nor the available logs attested a running digest.

Operation inventory excluding token acquisition. Ten management reads, including one App Settings list used for the lab key in memory, two image-only management PATCHes, one bounded SCM read, two anonymous health GETs and two authenticated snapshot POSTs. Key output, credential persistence and registry publication. 0.

D4 validation passed seven temporary-experiment synthetic checks, ten existing controller checks, six WP80 observation runner tests, and eight receipt-schema tests. UTF-8/LF and diff checks passed. Existing receipts were preserved.

Decision. Investigate storage qualification and the reason attribution path. The two responses met the diagnostic acceptance criterion. Dataset readiness, ingestion, browser integration and public operation remain unqualified. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Azure storage guard compatibility C0-C4

Recorded 2026-11-28T23:49:40Z against PR baseline `6398961f3bd358d8dbfe9e8fdb5a1b0749cf0eea`. Earlier Azure liveness and rollback evidence is historical. No Azure calls, live startup-log queries, credential operations, registry publication, deployment or real-data import occurred.

### C0 PASS - guard and invariant matrix

| Boundary and input | Protected invariant and failure classification | Evidence |
| --- | --- | --- |
| Transport, lab identity and Linux UID | Explicit HTTPS/platform binding and all four UID fields 1654. Bad transport or service identity remains fatal before the listener can serve. | Transport, UID and listener controls. The earlier live authenticated responses imply platform transport and fallback UID revalidation passed for that responding Worker. |
| Host options and normalized private path | Exact ephemeral opt-in, App Service storage disabled, expected root mount and fixed private directory. `HostOptions` or `PrivatePath`. | Synthetic settings and actual Linux option/path negatives. |
| Kernel evidence | Bounded mountinfo rows, parseable records and required UID evidence. `KernelEvidence` for malformed/bounded mount evidence; UID failure remains fatal. | Malformed and missing rows and wrong UID controls. |
| Propagation and mount coverage | `MountPropagation` for any shared/master marker; `NestedPrivateMount` for descendants; `RootMountIdentity` for competing or unsupported coverage. Prevent a propagating or substituted mount from reaching private state. | Synthetic disjoint and private-path propagation, duplicate and conflicting roots; real Linux nested and tmpfs controls. |
| Root writability | Root `/` and major device 0 on a writable overlay. `RootMountIdentity` or `RootMountReadOnly`. | Synthetic overlay identity controls and Linux read-only rejection. |
| Private directory | No symlink ancestors or entries, exact 0700 mode, bounded scratch write/delete check. `PrivateDirectory`. | Linux broad/no-access mode controls and existing Linux-aware symlink tests. |
| SQLite open and state validation | Exclusive local writer, approved file names and mode, WAL/witness/transform validity. `StateOpen` or `StateValidation`; a qualified missing database returns `DATASET_NOT_READY`. | Linux fake corrupt-file, qualified-empty and ready fixtures; .NET initializer, tampering and writer guards. |

The current bootstrap starts the API before any provider composition in serve mode. The tracked Dockerfile pins the ASP.NET base, UID/GID 1654 and TCP 52731. The [WP09 engineering contract](RELEASE_1.15_WP01_ENGINEERING_CONTRACT.md#wp09-narrow-exception-non-durable-existing-f1-staging-research) requires a private writable root overlay with no shared/master propagation and provides no explicit acceptance rule for unrelated propagated mounts. It also states the mount topology and deployment limits. No local platform contract specifies the actual parallel app's mount table. A parser match is not Azure attestation.

### C1 BLOCKED - false rejection unproven

| Candidate layout | Expected under current contract | Observed |
| --- | --- | --- |
| Writable private overlay with a disjoint unshared tmpfs | Qualify the private root | Real Linux returned `503 DATASET_NOT_READY` for both instruments with no rejection marker. |
| Writable root plus disjoint synthetic `shared` or `master` row | Current guard rejects; an exception requires demonstrated topology/isolation and contract support | Synthetic guard returned `MountPropagation` for both. Actual Azure propagation is unknown. |
| Synthetic private-path ancestor with `master` or descendant with `shared` | Reject | `MountPropagation`. Added two test controls. |
| Actual nested tmpfs or tmpfs covering the private path | Reject | `NestedPrivateMount` or `RootMountIdentity`. |
| Ambiguous root, malformed mount evidence, read-only overlay, wrong UID, or unusable directory/state | Reject or exit at mandatory identity stage | Synthetic parser rejects malformed/ambiguous rows; Linux read-only, directory mode, corrupt file and UID controls reject at their expected stage. |

The namespace-wide propagation rule is the first hypothesis to distinguish, followed by root coverage/writability, private directory and existing state. The current data do not show a contract-compliant false rejection. The real Linux disjoint control had no shared/master propagation. No privileged mount manipulation or claim about a simulated Azure topology was made.

### C2 BLOCKED and C3 baseline verification

C2 was not run because C1 failed to establish a safe correction. C3 candidate qualification is blocked for the same reason. Production source, guard policy, fixed error reasons and API schema were preserved. The exact existing baseline was used for local runtime controls without building another image.

| Focused check | Passed | Exit |
| --- | ---: | ---: |
| .NET Windows guard, endpoint and initializer, initial baseline | 132 | 0 |
| .NET rerun including two new synthetic propagation controls | 134 | 0 |
| Python snapshot client | 35 | 0 |
| Python chart in existing project virtual environment | 56 | 0 |
| Python diagnostics | 127 | 0 |
| Owned Linux/amd64 baseline matrix | 15 | 0 |
| Receipt schema | 8 | 0 |

```powershell
dotnet test tests/AIQuantTradingResearch.Infrastructure.Tests/AIQuantTradingResearch.Infrastructure.Tests.csproj -c Release --no-restore --filter 'FullyQualifiedName~ResearchStorageBoundaryTests|FullyQualifiedName~ResearchSnapshotEndpointTests|FullyQualifiedName~ResearchStateInitializationTests' --verbosity quiet
python -B -m unittest discover -s python/presentation -p 'test_research_snapshot_client.py' -q
& $projectVenvPython -B -m unittest discover -s python/presentation -p 'test_research_chart.py' -q
python -B -m unittest discover -s eng/azure-cli/r1.15-qualification -p 'test_wp80_diagnostic_error.py' -q
python -B qualify_compatibility_baseline.py afa7a55433284e7367a3466a4e0caceda226da91 aiq-r115-storage-reasons:api-afa7a5543328
python -B -m unittest tests.runtime.release_1_15.test_recovery_gate_receipts -q
```

The .NET runner reported zero skips, although the Linux-only test body is OS-gated on Windows. Existing .NET analyzer and Streamlit bare-mode warnings were nonfatal. Linux cases covered literal health 200 for serving fixtures, 401 for missing and wrong keys, strict 503 outcomes, and malformed-request 400, 422 and 413. Two ready synthetic fixtures returned strict, correlated 200 responses for BTC/USD and ETH/USD. The mixed fixture had 1,000 rows per instrument, numeric BTC volume, null ETH volume, and C# SMA(20) with warmup preserved. Live state validation was outside this local matrix. The local post-open validation negative was exercised by the .NET endpoint suite.

The cached baseline image index `sha256:abc8ad849403249aeb69f18e9878a9147312afaaf4a04fbe206422a1fb603f40` matched the retained local Linux/amd64 image, with prior qualification for child `sha256:22a1527f100a9806e29ae4f0f7f28808887b3f506410d9a970ee01823a93594b`, config `sha256:a113f0d9319d4f974000ff5a3a4fccd89b618b0895acafc51cdd43552d4cea66`, source `afa7a55433284e7367a3466a4e0caceda226da91`, and source tree `b03c6c7c667970a2f4c1610d1408d1a75547f3bf`. This run performed no new image build. Owned containers were removed and independently checked. The retained synthetic driver SHA-256 is `3c01243697e96ec11627145c561acbc93b1e42ac5df2af6ffa47b0c8445f9865`.

### C4 PASS - evidence and next decision

Preserved historical receipts including D0-D4. Updated two synthetic negative test cases, the receipt gate allowlist, and both evidence files. UTF-8/LF/no BOM, receipt tests and diff checks passed.

Next proposed scope for separate approval. On the existing authenticated `503 STORAGE_UNAVAILABLE` response only, project one ASCII allowlisted reason from the startup capture in a bounded header. Preserve the response body and emit the header only after existing authentication and request validation. Qualify strict allowlist, unauthenticated non-disclosure and existing client compatibility locally. No raw details, new endpoint, new scratch probe or historical log collection.

C0 PASS, C1 BLOCKED, C2 BLOCKED, C3 BLOCKED for a new candidate with baseline regression PASS, C4 PASS. Azure operations and mutations. 0. Registry publications. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Authenticated storage reason header qualification

PASS locally. The existing authenticated, schema-valid `503 STORAGE_UNAVAILABLE` response includes one `X-AIQ-Storage-Rejection` header when the Worker is serving its storage fallback. The response body, request correlation, status and generic message remain intact. The header accepts only the 11 previously defined reason values, with a fixed `Unclassified` fallback for any unexpected input. `Cache-Control: no-store` protects the diagnostic response from reuse by intermediaries. The Worker does not echo the request header. The storage guard, TLS, authentication, liveness, logging and chart client behavior stay intact.

| Focused qualification | Passed | Exit |
| --- | ---: | ---: |
| .NET storage boundary, endpoint, initializer | 134 | 0 |
| Python strict snapshot client | 36 | 0 |
| Python chart, existing virtual environment | 56 | 0 |
| Receipt schema | 8 | 0 |
| Owned Linux/amd64 REST fixtures | 15 | 0 |

```powershell
dotnet test tests/AIQuantTradingResearch.Infrastructure.Tests/AIQuantTradingResearch.Infrastructure.Tests.csproj -c Release --no-restore --filter 'FullyQualifiedName~ResearchStorageBoundaryTests|FullyQualifiedName~ResearchSnapshotEndpointTests|FullyQualifiedName~ResearchStateInitializationTests' --verbosity quiet
python -B -m unittest discover -s python/presentation -p 'test_research_snapshot_client.py' -q
& $projectVenvPython -B -m unittest discover -s python/presentation -p 'test_research_chart.py' -q
python -B -m unittest tests.runtime.release_1_15.test_recovery_gate_receipts -q
python -B qualify_authenticated_storage_header.py 0092b41d1f968600f55abc3aefc2364b1ebfc2a1 aiq-r115-storage-header:api-0092b41d1f96
```

The header vocabulary matched the existing startup collector exactly. Actual Linux negative fixtures verified the header and no-store on the two instruments, including read-only root, host options, wrong private path, tmpfs root coverage, nested private mount, bad directory mode and corrupt synthetic SQLite. The exact HTTP error DTO still validated. Health, 401 for missing and wrong keys, malformed/unsupported/oversized authenticated requests (400/422/413), qualified empty `503 DATASET_NOT_READY` and full 200 responses had no reason header. The ready fixture retained numeric BTC volume, unavailable ETH volume and C# analytics. Fatal UID, transport and listener checks still exited 1. Existing .NET analyzer and Streamlit bare-mode warnings were nonfatal. The Windows Linux-only test body remains OS-gated, and the real Linux matrix verifies the serving behavior separately.

| Source and local artifact | Identity |
| --- | --- |
| Source commit and tree | `0092b41d1f968600f55abc3aefc2364b1ebfc2a1`, `607bf16dc298cca2cb829f0b74598972ebf25727` |
| Context manifest | `sha256:2a2a8da7b82fe537621190887d496c4ba12a4dbbae48ca45d52287bb51bc468e` |
| OCI index | `sha256:01ceb7ab99fba7766a1053f9d2e8b5db4ac07aa9639688478aa4858b88d97e8f` |
| Linux/amd64 child | `sha256:a53c1ad98f5dcfc7023d1b10e64f95d1790bd3058775474071b2f01f8a69d529` |
| Config | `sha256:8550bde28c830e8d37a16f43926c7c162569de202045b6dc5d087d70591f8301` |

Built with the tracked Dockerfile/bootstrap, cached pinned ASP.NET base, no restore, no pull and network-disabled build instructions. Verified the local OCI bytes, revision, UID/GID and port. Removed owned test containers, archive and build context. The local image and synthetic driver are retained. Driver SHA-256 is `2895692c453c0ca751cf046ba0463f3b0df3ad74f9d510adaff4a4eddff35240`.

Next decision. Separately approve exact-image publication. Any later parallel-lab diagnostic must verify the rollback baseline, read at most one exact allowlisted header value only after a strictly validated matching 503, reject duplicate or unknown values, and restore the baseline after the bounded check. The exact Azure storage rejection and proxy handling of this header remain unknown.

Azure operations and mutations. 0. Registry publications. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Authenticated storage reason header candidate publication

PASS from 2026-11-28T23:57:37.257309Z through 2026-11-28T23:57:59.080323Z. Published exactly one tag, `ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-storage-header-api-0092b41d1f96`, from the locally qualified source `0092b41d1f968600f55abc3aefc2364b1ebfc2a1`. The tag preflight found no existing reference. The local image identity, revision, platform, service UID/GID and listener port matched the qualified candidate.

| Registry readback | Digest |
| --- | --- |
| OCI index bytes | `sha256:01ceb7ab99fba7766a1053f9d2e8b5db4ac07aa9639688478aa4858b88d97e8f` |
| Linux/amd64 child bytes | `sha256:a53c1ad98f5dcfc7023d1b10e64f95d1790bd3058775474071b2f01f8a69d529` |
| Config descriptor from the verified child | `sha256:8550bde28c830e8d37a16f43926c7c162569de202045b6dc5d087d70591f8301` |

The registry index and child byte hashes matched the local OCI artifacts. The child referenced the previously verified local config digest. No registry config blob was fetched.

For a separate bounded parallel-lab-only experiment, verify the fresh rollback configuration and quotas before apply. Preserve the lab key and read it only under explicit approval. Qualify the existing strict snapshot DTO before retaining one exact allowlisted `X-AIQ-Storage-Rejection` value. Missing, duplicate or unknown values leave the reason unresolved. Restore the verified baseline after observation unless the owner separately authorizes retention.

Registry publications. 1. Azure operations and mutations. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Temporary parallel-lab storage reason header observation

From 2026-11-29T00:24:26.093727Z through 2026-11-29T00:25:19.230272Z, ran the owner-approved temporary experiment on the exact existing parallel lab `aiqr115-parallel-lab-wus2-7f5eabb5`. Two GHCR manifest reads verified the candidate and rollback child hashes and their config descriptors. The West US 2 Linux F1 plan, exact app identity, normal app state, HTTPS-only, blank startup, Information logging, expected port/config and existing dedicated lab key in memory were rechecked. Pre-apply quota was 0/15 stop requests, 0/3,600,000 daily CPU ms and 0/180,000 short-period CPU ms. Post-probe quota is unknown.

An immediate rollback-image comparison preceded one image-only HTTP 200 PATCH at 2026-11-29T00:24:40.336392Z. The ARM readback matched the approved candidate `sha256:a53c1ad98f5dcfc7023d1b10e64f95d1790bd3058775474071b2f01f8a69d529`, source `0092b41d1f968600f55abc3aefc2364b1ebfc2a1`. No atomic conditional-write behavior or running-image attestation was verified.

| Observation | UTC request start | Result |
| --- | --- | --- |
| Candidate anonymous /health | 2026-11-29T00:24:55.336469Z | HTTP 200, literal Alive, TLS verified |
| Candidate authenticated BTC/USD | 2026-11-29T00:24:57.014245Z | HTTP 503 correlated, schema-valid STORAGE_UNAVAILABLE. Reason header absent. No no-store directive observed. |
| Candidate authenticated ETH/USD | 2026-11-29T00:24:58.081825Z | HTTP 503 correlated, schema-valid STORAGE_UNAVAILABLE. Reason header absent. No no-store directive observed. |
| Restored anonymous /health | 2026-11-29T00:25:17.209216Z | HTTP 200, literal Alive |

The baseline diagnostic classification passed. The header-specific objective is BLOCKED because neither authenticated response exposed an allowlisted reason. Missing both response headers is consistent with either the previous image still serving at probe time or the response headers being removed in transit. These observations do not establish either explanation. ARM readback alone identifies configuration. The storage reason and running digest remain unknown.

The current configured image was checked before the approved image-only restore. One restore PATCH returned HTTP 200 at 2026-11-29T00:24:59.913753Z, and readback matched the verified rollback child `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c`. A single post-restore health observation returned literal Alive. No explicit restart, settings write, key rotation, data import, provider request, deployment to another app, SCM probe or registry write occurred.

Operation inventory excluding token acquisition. Ten management reads including one in-memory key-channel read, two image-only PATCHes, one anonymous candidate health GET, two authenticated snapshot POSTs and one anonymous rollback health GET. Two GHCR digest reads. Registry publications and credential output or persistence. 0.

Offline checks passed eight header-projection cases and seven temporary orchestration cases. Missing, duplicate, unrecognized and combined values are withheld, and the header is considered only after strict authenticated error classification. UTF-8/LF and diff checks passed.

Decision. Investigate candidate attribution before using a missing header to evaluate Azure storage compatibility. An offline next step is designing a bounded, authenticated, source-bound diagnostic response contract with explicit compatibility handling and local qualification. A new live experiment requires separate approval. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Source-bound authenticated diagnostic design

Offline design PASS against the current PR. The previous temporary header experiment verified config and rollback but left the answering build unknown. Use one explicitly opted-in diagnostic body on the existing authenticated `POST /v1/research/snapshot` route. The normal snapshot protocol remains unchanged, including its exact `1.0` error DTO and chart consumer. This proposal adds no endpoint and makes no runtime change.

| Design element | Proposed contract |
| --- | --- |
| Request | Exact JSON fields `schemaVersion`, `instrument`, `requestEpoch`, `challenge`. Use `schemaVersion=aiq-research-diagnostic/1`, an existing instrument and valid epoch, and a fresh 32-character lowercase hex challenge from the operator controller. This bounded body is discriminated only after existing API key, route, method, media, size and request admission checks. Reject duplicate keys, unknown fields and malformed values. |
| Response | HTTP 200 and `Cache-Control: no-store` for an exact `startupDiagnostic` envelope with the diagnostic schema, matched instrument, epoch and challenge, `build` and `storage`. The status denotes successful delivery of the diagnostic envelope. It makes no health or data-readiness claim. Hard response cap 1 KiB. |
| Build | Exact 40-character lowercase Git revision from the executing Worker's generated assembly informational version, plus the canonical lowercase Worker module version ID from that assembly. The local candidate build must extract and verify both against the committed/published assembly and retain their mapping to the OCI child. Missing or invalid build metadata returns a generic unqualified response without attribution. Configuration, environment values and request fields cannot supply build identity. |
| Storage | Use only the existing captured startup outcome. `STORAGE_UNAVAILABLE` has an existing fixed allowlisted reason or `Unclassified`. `DATASET_NOT_READY`, `SOURCE_PRESENT` and `NOT_OBSERVED` carry a null reason. Only a qualified startup with no serving source may report `DATASET_NOT_READY` in this envelope. `SOURCE_PRESENT` establishes startup source presence and leaves content readiness unverified. No store read, probe, provider action or payload is part of this mode. |
| Receiver | Require TLS, exact status, media, bounded JSON shape, unique keys and matched instrument, epoch, challenge, Git revision and module version ID from the locally qualified artifact. Only then accept the finite outcome and reason. Discard absent, mismatched, replayed, over-cap or unknown responses. Persist only status and fixed classification after validation. |

The existing v1.0 Python `failure_reason` rejects unknown fields and requires the original schema and fixed code. The current C# request parser checks its exact four keys before its schema token. A legacy Worker receiving the opt-in body can produce generic `400 MALFORMED_REQUEST`; an ordinary v1.0 response, 400, mismatch or absent challenge leaves attribution unverified. The new diagnostic discriminator must preserve all existing byte, depth, duplicate-key, request precedence and status behavior for ordinary requests. A diagnostic body never returns private observations, filesystem paths, environment values or credentials.

The local Worker-generated assembly metadata recorded the prior verified test build as `0.1.0+0092b41d1f968600f55abc3aefc2364b1ebfc2a1`, demonstrating the existing SDK revision input; extracting and matching the executing module ID remains part of implementation qualification. A matched tuple plus fresh challenge is build evidence from the responding Worker over the verified channel. It does not attest the whole OCI image, container identity or an uncompromised platform. The same Worker binary can appear in more than one image. A missing/mismatched tuple never proves proxy filtering or a particular older image.

### Offline compatibility evidence

Seventeen synthetic wire/receiver checks passed. The sketch reused the current strict Python JSON loader, exact-fields helper and legacy error validator. Cases covered correlated and ready-shaped envelopes, stale challenge or epoch, wrong instrument or build, generic legacy 503, unauthorized status, malformed or oversized JSON, duplicate or extra fields and unknown reason. The unchanged v1.0 error still parsed normally and the legacy validator rejected the opt-in DTO. The existing client suite passed 36 tests and the receipt suite passed 8. Exit codes were 0. This is contract-fixture evidence; a real Worker implementation and Azure/proxy behavior remain unqualified.

### Proposed separate implementation scope

Implement the discriminator and fixed DTO in the existing `ResearchSnapshotContracts.cs` and `ResearchSnapshotEndpoint.cs`, add focused cases to `ResearchSnapshotEndpointTests.cs`, and qualify the strict operator receiver offline before any use. Preserve the production Python chart client. Use the existing source-bound, cached-base Linux image build and synthetic startup controls to verify candidate tuple extraction, auth precedence, challenge correlation, legacy response compatibility, `no-store`, finite reasons and non-disclosure. Compare a legacy image and the new image with the same opt-in request in isolated Linux fixtures. No Azure publication or deployment is part of that implementation scope.

Decision. Seek approval for the bounded implementation and Linux qualification. Azure operations and mutations. 0. Registry publications. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Source-bound authenticated diagnostic local qualification

PASS. Implemented the opt-in diagnostic on the existing authenticated snapshot POST. The Worker returns the matched instrument, epoch and challenge, the executing assembly build tuple and the captured startup storage outcome in a bounded, non-cacheable `startupDiagnostic` response. Invalid or missing assembly identity yields a generic unavailable response without attribution. The diagnostic does not open or read the data source. Existing ordinary snapshot parsing, authentication, status, DTOs, guard and chart behavior are preserved.

| Focused qualification | Passed | Exit |
| --- | ---: | ---: |
| .NET storage boundary, endpoint and initializer | 135 | 0 |
| Python strict snapshot client | 36 | 0 |
| Python chart, existing project virtual environment | 56 | 0 |
| Receipt schema | 8 | 0 |
| Owned Linux/amd64 candidate cases | 15 | 0 |
| Owned Linux/amd64 legacy image comparison | 1 | 0 |

```powershell
dotnet test tests/AIQuantTradingResearch.Infrastructure.Tests/AIQuantTradingResearch.Infrastructure.Tests.csproj -c Release --no-restore --filter 'FullyQualifiedName~ResearchStorageBoundaryTests|FullyQualifiedName~ResearchSnapshotEndpointTests|FullyQualifiedName~ResearchStateInitializationTests' --logger 'console;verbosity=detailed'
python -B -m unittest discover -s python/presentation -p 'test_research_snapshot_client.py' -q
& $projectVenvPython -B -m unittest discover -s python/presentation -p 'test_research_chart.py' -q
python -B -m unittest tests.runtime.release_1_15.test_recovery_gate_receipts -q
python -B qualify_build_diagnostic.py f8621682417291b11f5d7d1752684cc8deb57a80 aiq-r115-build-diagnostic:api-f86216824172 1474ac0d-9279-4e82-96c8-a15f74f9c23a candidate
python -B qualify_build_diagnostic.py 0092b41d1f968600f55abc3aefc2364b1ebfc2a1 aiq-r115-storage-header:api-0092b41d1f96 NONE legacy
```

The real Linux tests matched the full diagnostic response for both instruments. Qualified empty returned `DATASET_NOT_READY`, qualified synthetic sources returned `SOURCE_PRESENT`, and rejected storage returned `STORAGE_UNAVAILABLE` plus the expected fixed reason. The direct Worker test verified `NOT_OBSERVED`. Unauthorized and malformed requests disclosed no build tuple. Invalid, duplicate, or extra fields, bad epoch and unsupported instrument preserved fail-closed validation. The existing health and ordinary responses, 401 behavior, synthetic BTC numeric volume, ETH unavailable volume, and C# analytics passed. Wrong UID, missing platform hostname and malformed listener key still exited 1. The cached legacy image returned generic 400 for the opt-in body and preserved its ordinary response. Existing .NET analyzer and Streamlit bare-mode warnings were nonfatal. Linux evidence came from the isolated runtime matrix, alongside Windows tests with OS-gated Linux-only test bodies.

| Exact local artifact | Identity |
| --- | --- |
| Source commit and tree | `f8621682417291b11f5d7d1752684cc8deb57a80`, `4db3b5800dc6dcb8e95ea2c4b6e05a797eae6c7f` |
| Worker module version ID | `1474ac0d-9279-4e82-96c8-a15f74f9c23a` |
| Worker DLL SHA-256 | `sha256:c695664266a69b870bedb6c28f71ae3f5b23920cf92254cdb868c7a37a1f2336` |
| Context manifest | `sha256:c73f79c71b84f25e728d516424daa5ffe43b64326e83264cdb35fc94d14e41f3` |
| OCI index | `sha256:490b4028d3e46d3db6efe0826712fc2848bd7131540f8af5e73b23cc06ac64f9` |
| Linux/amd64 child | `sha256:af9a175737c847a86b801528160ed2123459d9381cd289caad9941b35ad46684` |
| Config | `sha256:51c417a3b15aee0ac0b030e4c69d424d1dab333b8a3705d364bfb23f75f73840` |

The tested Worker and publish-context Worker had the same SHA-256. The owned OCI archive independently verified the descriptor bytes and exact packaged Worker DLL. The build used the tracked Dockerfile/bootstrap, cached pinned base, no restore, no pull and network-disabled build instructions. The owned containers, archive and context were removed. The local image and synthetic driver were retained. Driver SHA-256 is `febc4be71e3c49286c88486ce4d694513acdec529aaa785f139d3886bd22fd09`.

Decision. Separately approve exact-image publication. A later parallel-lab check must match a fresh challenge and the qualified build tuple before accepting the reason. Azure behavior and whole-container identity remain unverified. Azure operations and mutations. 0. Registry publications. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Source-bound authenticated diagnostic image publication

PASS from 2026-11-29T03:17:35.415481Z through 2026-11-29T03:17:48.183063Z. Published exactly one tag, `ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-build-diagnostic-api-f86216824172`, from the locally qualified source `f8621682417291b11f5d7d1752684cc8deb57a80`. The tag preflight found no existing reference. Local image identity, revision, platform, service user and exposed port matched the qualified candidate.

| Registry readback | Digest |
| --- | --- |
| OCI index bytes | `sha256:490b4028d3e46d3db6efe0826712fc2848bd7131540f8af5e73b23cc06ac64f9` |
| Linux/amd64 child bytes | `sha256:af9a175737c847a86b801528160ed2123459d9381cd289caad9941b35ad46684` |
| Config descriptor in the verified child | `sha256:51c417a3b15aee0ac0b030e4c69d424d1dab333b8a3705d364bfb23f75f73840` |

The registry index and child byte hashes matched the local OCI records. The child referenced the locally verified config digest. The registry config blob was outside this readback.

The locally verified Worker tuple is revision `f8621682417291b11f5d7d1752684cc8deb57a80` and module ID `1474ac0d-9279-4e82-96c8-a15f74f9c23a`. Use the exact candidate child for any separately approved temporary parallel-lab experiment, after rechecking quota and the rollback image. Use the dedicated existing lab key only in memory under authorization. Accept a storage reason only from an exact bounded DTO with a fresh matched challenge and the expected revision and module ID. Restore the verified baseline after the experiment and check readback and health.

Registry publications. 1. Azure operations and mutations. 0. The responding Azure build and storage reason remain unverified. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Temporary parallel-lab source-bound diagnostic result

Diagnostic PASS. The exact parallel-lab app `aiqr115-parallel-lab-wus2-7f5eabb5` was observed from 2026-11-29T03:23:32.827647Z through 2026-11-29T03:26:02.679956Z. The existing West US 2 Linux F1 app, HTTPS-only, blank startup override, runtime settings, dedicated private key channel, Information logging and exact pre-apply rollback were verified. Quota counters were 0/15 stop requests, 0/3,600,000 daily CPU ms and 0/180,000 short CPU ms. Post-observation quota was outside scope. Two GHCR digest reads verified the exact candidate and rollback manifest bytes and config descriptors.

One image-only PATCH at 2026-11-29T03:23:56.387141Z returned 200 and configuration readback matched child `sha256:af9a175737c847a86b801528160ed2123459d9381cd289caad9941b35ad46684`. The fresh challenge checks used the qualified revision `f8621682417291b11f5d7d1752684cc8deb57a80` and Worker module ID `1474ac0d-9279-4e82-96c8-a15f74f9c23a`. The first health observation was intentionally scheduled at 60 seconds to allow activation within the existing 180-second budget. Two of at most three candidate health observations were made.

| Probe | UTC request start | Result |
| --- | --- | --- |
| Anonymous health, first | 2026-11-29T03:24:56.387607Z | No HTTP status captured |
| Anonymous health, second | 2026-11-29T03:25:41.387221Z | HTTP 200 literal Alive, TLS verified |
| Authenticated BTC/USD opt-in diagnostic | 2026-11-29T03:25:42.205556Z | HTTP 200 diagnostic DTO. Fresh challenge and Worker tuple matched. STORAGE_UNAVAILABLE, MountPropagation. |
| Authenticated ETH/USD opt-in diagnostic | 2026-11-29T03:25:43.183746Z | HTTP 200 diagnostic DTO. Fresh challenge and Worker tuple matched. STORAGE_UNAVAILABLE, MountPropagation. |
| Post-restore anonymous health | 2026-11-29T03:26:01.865849Z | HTTP 200 literal Alive |

`MountPropagation` identifies the existing shared/master marker check as the rejection category for the responding Worker. The reason does not identify whether the marker was shared or master, or whether it was on the private path, an ancestor, a descendant or unrelated mount. The diagnostic HTTP 200 confirms delivery of the exact diagnostic envelope. Dataset readiness and whole-container identity remain unverified. No snapshot candle payload, raw mount data, challenge or key was retained.

One image-only restore PATCH returned 200 at 2026-11-29T03:25:44.693819Z. Readback verified `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c` and the single post-restore health observation returned Alive. Both writes were guarded by immediate configuration comparison and readback. Atomic conditional-write support was not verified. No explicit restart, key rotation, settings write, startup-log query, provider call, data import, deployment to another app or registry publication occurred.

Operation count excluding token acquisition. Ten management reads including the existing dedicated key channel used only in memory, two image-only PATCHes, two candidate health GETs, two authenticated opt-in POSTs, one post-restore health GET and two GHCR digest reads.

Offline validation passed 12 strict build-diagnostic checks and seven temporary orchestration cases. Eight receipt tests and UTF-8/LF and diff checks passed. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

Decision. Investigate the relationship between the propagating mount and the fixed private storage path before considering guard changes. The narrow proposed next step is a locally qualified, authenticated fixed classification of relationship and propagation kind, with no raw mountinfo, paths, identifiers or permissions changes. Any new live operation requires separate approval.

## Mount propagation diagnostic v2 local qualification

PASS locally for the fixed classifier and the versioned authenticated contract. The guard still rejects any existing `shared:` or `master:` marker before storage can open. On the first such rejected row, the Worker captures a fixed propagation kind and a lexical relationship to the configured private state path. Normal snapshots and diagnostic v1 keep their existing schemas. Only the explicit `aiq-research-diagnostic/2` request can receive the two fixed values, inside `storage.propagation`. The field is null for all other rejection reasons and outcomes and when details are unavailable. Authentication, request validation, challenge correlation, build tuple verification, no-store and the 1 KiB response cap apply as in v1.

| Field | Finite values |
| --- | --- |
| `kind` | `Shared`, `Master`, `SharedAndMaster`, `Unverified` |
| `relationship` | `Root`, `Ancestor`, `PrivatePath`, `Descendant`, `Disjoint`, `Unverified` |

The classifier emits neither paths nor ID values. Noncanonical or unsafe lexical shapes and malformed or duplicate marker IDs map to `Unverified` for the affected field. `Disjoint` describes this first row's lexical path only. It cannot establish actual namespace isolation, rule out later propagation rows, or justify allowing a configuration. No guard exceptions, raw mount text, storage operation, or permission changes were added.

| Test or verification | Passed | Exit |
| --- | ---: | ---: |
| .NET storage boundary, endpoint and initializer | 145 | 0 |
| Python snapshot client | 36 | 0 |
| Python chart | 56 | 0 |
| Receipt schema | 8 | 0 |
| Owned Linux/amd64 candidate cases | 15 | 0 |
| Owned Linux/amd64 previous-image compatibility case | 1 | 0 |

```powershell
dotnet test tests/AIQuantTradingResearch.Infrastructure.Tests/AIQuantTradingResearch.Infrastructure.Tests.csproj -c Release --no-restore --filter 'FullyQualifiedName~ResearchStorageBoundaryTests|FullyQualifiedName~ResearchSnapshotEndpointTests|FullyQualifiedName~ResearchStateInitializationTests' --logger 'console;verbosity=detailed'
python -B -m unittest discover -s python/presentation -p 'test_research_snapshot_client.py' -q
& $projectVenvPython -B -m unittest discover -s python/presentation -p 'test_research_chart.py' -q
python -B -m unittest tests.runtime.release_1_15.test_recovery_gate_receipts -q
python -B qualify_propagation_scope.py 32aa1963cd007f9efcfd3a106bad4fa24e1cf6a5 aiq-r115-propagation:api-32aa1963cd00 e515c1c8-3f3a-4e8f-85cc-9a7254aeb3c5 candidate
python -B qualify_propagation_scope.py f8621682417291b11f5d7d1752684cc8deb57a80 aiq-r115-build-diagnostic:api-f86216824172 1474ac0d-9279-4e82-96c8-a15f74f9c23a legacy
```

Nine synthetic mountinfo cases exercised the actual guard callback and still rejected. Cases covered root, ancestor, exact private path, descendant and prefix-collision disjoint mount, dual markers, malformed or duplicate marker IDs, and ambiguous paths. The Linux matrix verified both authenticated diagnostic schemas, full matched build and challenges, null propagation detail on non-propagation outcomes, unchanged ordinary REST behavior, and 401 non-disclosure. The previous image retained diagnostic v1 and returned its generic 400 for v2. No privileged fixture created live propagation, so the non-null classification was qualified through the real parser callback using synthetic mountinfo only. No Azure relationship or propagation kind was observed. Existing .NET analyzer and Streamlit bare-mode warnings were nonfatal.

| Artifact | Immutable identity |
| --- | --- |
| Source commit and tree | `32aa1963cd007f9efcfd3a106bad4fa24e1cf6a5`, `948d21c648fa56ebb337790afaa526757fe3dd99` |
| Worker module ID | `e515c1c8-3f3a-4e8f-85cc-9a7254aeb3c5` |
| Worker DLL | `sha256:611cd245aa942915e0c2f7d98995587f5a22544bde49d69c22a7cfd72d4802d3` |
| Context manifest | `sha256:7191542b8ae1ec2e670ebdfa006ec9981eb9f111790e912131f4981676433a2e` |
| OCI index | `sha256:f9c56317efd21216b0db3c5424646747d07980abdfe4733d6b9eb6b6545a7f1b` |
| Linux/amd64 child | `sha256:74aa7a7f50497614082b73b9fee270eb97ce80094d441c4d1ac4d4dc4d7f1527` |
| Config | `sha256:f8ccf8495ada22b1a04b825025c50f812d889b4a5ad2b9b3c73ddadcc759c4c4` |

The Worker matched byte-for-byte across the test, publish context and verified local OCI layer. The build reused the tracked Dockerfile/bootstrap and cached pinned base, with no restore, pull or network-enabled build instruction. Owned qualification containers, build context and archive were removed. The local image and synthetic-only driver were retained. Driver SHA-256 is `1bd2991e4fc2f9da7636daac1c8a8df6d7bcf36700671bd6ef573cdb5234c201`.

Decision. Separately approve exact-image publication. A later bounded lab experiment must match a fresh challenge and the exact Worker build before interpreting either fixed field, and must verify and restore the rollback image. Azure operations and mutations. 0. Registry publications. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Mount propagation diagnostic v2 image publication

PASS from 2026-11-29T03:41:50.604524Z through 2026-11-29T03:42:03.038520Z. Published exactly one tag, `ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-propagation-api-32aa1963cd00`, from locally qualified source `32aa1963cd007f9efcfd3a106bad4fa24e1cf6a5`. No existing tag was found. Local image identity, Linux/amd64 platform, source revision, service user and listener port matched the qualification record before the push.

| Verified registry artifact | Digest |
| --- | --- |
| OCI index bytes | `sha256:f9c56317efd21216b0db3c5424646747d07980abdfe4733d6b9eb6b6545a7f1b` |
| Linux/amd64 child bytes | `sha256:74aa7a7f50497614082b73b9fee270eb97ce80094d441c4d1ac4d4dc4d7f1527` |
| Config descriptor in the verified child | `sha256:f8ccf8495ada22b1a04b825025c50f812d889b4a5ad2b9b3c73ddadcc759c4c4` |

The index and Linux manifest byte hashes matched the locally verified OCI archive. The child referenced the locally verified config descriptor. A separate config blob fetch was outside this check.

A later temporary parallel-lab test requires separate approval for the exact candidate, fresh quota and rollback verification, and in-memory use of the existing dedicated key. Accept the two finite v2 propagation fields only after validating the fresh challenge and the expected Worker revision `32aa1963cd007f9efcfd3a106bad4fa24e1cf6a5` and module ID `e515c1c8-3f3a-4e8f-85cc-9a7254aeb3c5`. Restore and verify the baseline after observations. `Disjoint` would describe only the first rejected row and does not authorize a guard change.

Registry publications. 1. Azure operations and mutations. 0. The live kind and relationship remain unknown. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Temporary parallel-lab propagation diagnostic v2 result

Diagnostic PASS on the exact parallel lab `aiqr115-parallel-lab-wus2-7f5eabb5` from 2026-11-29T03:44:41.242687Z through 2026-11-29T03:46:15.220926Z. Verified the existing West US 2 Linux F1 app, HTTPS-only, blank startup, runtime options, Information logging, exact rollback and dedicated key channel in memory. Counters before apply were 0/15 stop requests, 0/3,600,000 daily CPU ms and 0/180,000 short CPU ms. No post-test quota read occurred. Two immutable registry reads matched the exact candidate and rollback manifest bytes and verified config descriptors.

One image-only PATCH returned HTTP 200 at 2026-11-29T03:44:53.047641Z. ARM readback matched `sha256:74aa7a7f50497614082b73b9fee270eb97ce80094d441c4d1ac4d4dc4d7f1527`. The v2 receiver verified the exact revision `32aa1963cd007f9efcfd3a106bad4fa24e1cf6a5` and module ID `e515c1c8-3f3a-4e8f-85cc-9a7254aeb3c5` and a fresh distinct challenge per instrument. The first candidate health request was at 60 seconds within the 180-second budget.

| Observation | UTC request start | Result |
| --- | --- | --- |
| Candidate /health | 2026-11-29T03:45:53.047777Z | HTTP 200 literal Alive, TLS verified |
| Authenticated BTC/USD v2 diagnostic | 2026-11-29T03:45:53.895642Z | HTTP 200 diagnostic DTO. Worker tuple and challenge matched. STORAGE_UNAVAILABLE, MountPropagation, Master, Disjoint. |
| Authenticated ETH/USD v2 diagnostic | 2026-11-29T03:45:54.779524Z | HTTP 200 diagnostic DTO. Worker tuple and challenge matched. STORAGE_UNAVAILABLE, MountPropagation, Master, Disjoint. |
| Post-restore /health | 2026-11-29T03:46:13.729978Z | HTTP 200 literal Alive |

The responding Worker rejected its first encountered propagation row. The marker class was `Master`, and the decoded row path was lexically disjoint from the private storage path. This result provides no classification for later rows. It neither establishes namespace isolation nor permits an exception to the current guard. HTTP 200 describes delivery of the diagnostic envelope. No dataset payload, credential, challenge, mount path, mount ID or raw mountinfo was retained. The running OCI digest remains unattested.

One restore PATCH returned 200 at 2026-11-29T03:45:56.241752Z and exact config readback matched `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c`. One health request against the restored baseline returned Alive. Immediate compare and readback guarded both writes. Atomic conditional-write support was not verified. No explicit restart, settings change, key rotation, SCM read, provider request, data import, registry publication or other app operation occurred.

Operation count excluding token acquisition. Ten management reads including one in-memory lab key-channel read, two image-only PATCHes, one candidate health GET, two authenticated diagnostic POSTs, one post-restore health GET and two GHCR reads.

Offline verification passed eleven strict v2 receiver checks, seven temporary orchestration checks and eight receipt-schema tests. UTF-8/LF and diff checks passed.

Decision. A disjoint first row is evidence for narrowing the next investigation. Before considering a guard change, separately qualify a finite aggregate over all propagation rows in the already bounded mount table. Distinguish private-path-related markers, disjoint-only markers and unverified evidence without emitting paths or raw records. Review the storage contract before changing any allowlist. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Whole-table propagation diagnostic v3 local qualification

PASS locally. On the existing `MountPropagation` rejection, the Worker summarizes the already read mount table once. The scan is limited to a bounded materialized table of at most 4,096 rows with the existing line-length cap. It does not reread procfs, enumerate an unbounded source again, or alter the first guard rejection. Diagnostic v3 adds a fixed `aggregate` inside `storage.propagation`. Diagnostic v1, v2 and ordinary snapshot responses retain their prior shapes. Authentication, strict request and response parsing, build and challenge correlation, the 1 KiB cap and no-store remain in effect.

| Aggregate | Interpretation |
| --- | --- |
| `PrivatePathRelated` | Valid bounded lexical evidence contains a shared/master marker on the root, private path, an ancestor or a descendant. |
| `DisjointOnly` | The scan completed with usable bounded evidence and every shared/master marker identified was lexically disjoint. |
| `Unverified` | Evidence could not support either result, including ambiguous paths, malformed or duplicate markers, duplicate mount IDs, absent or ambiguous root, or incomplete/non-materialized input. |

The aggregate reports only lexical path relationships. It does not establish mount graph isolation, exclude a separate later storage rejection, or authorize a guard change. No paths, raw rows, group IDs, or mount IDs are emitted. Non-propagation outcomes keep a null propagation field in v2 and v3.

| Focused check | Passed | Exit |
| --- | ---: | ---: |
| .NET storage, endpoint and initializer | 156 | 0 |
| Python snapshot client | 36 | 0 |
| Python chart | 56 | 0 |
| Receipt schema | 8 | 0 |
| Owned Linux/amd64 candidate | 15 | 0 |
| Owned Linux/amd64 previous image | 1 | 0 |

```powershell
dotnet test tests/AIQuantTradingResearch.Infrastructure.Tests/AIQuantTradingResearch.Infrastructure.Tests.csproj -c Release --no-restore --filter 'FullyQualifiedName~ResearchStorageBoundaryTests|FullyQualifiedName~ResearchSnapshotEndpointTests|FullyQualifiedName~ResearchStateInitializationTests' --logger 'console;verbosity=detailed'
python -B -m unittest discover -s python/presentation -p 'test_research_snapshot_client.py' -q
& $projectVenvPython -B -m unittest discover -s python/presentation -p 'test_research_chart.py' -q
python -B -m unittest tests.runtime.release_1_15.test_recovery_gate_receipts -q
python -B qualify_propagation_aggregate.py 9e694aba5a289e79f887f5b391287ddf903f430d aiq-r115-propagation-aggregate:api-9e694aba5a28 5c7041c3-4ba2-4ceb-93e5-dd9c8ab575b0 candidate
python -B qualify_propagation_aggregate.py 32aa1963cd007f9efcfd3a106bad4fa24e1cf6a5 aiq-r115-propagation:api-32aa1963cd00 e515c1c8-3f3a-4e8f-85cc-9a7254aeb3c5 legacy
```

Ten new synthetic guard fixtures covered disjoint-only, a later private ancestor or descendant, prefix collision, ambiguous path, malformed later evidence, duplicate mount ID/root, and avoiding re-enumeration. In every fixture the original first rejection remained `MountPropagation`. The Linux matrix verified exact auth, challenge, Worker tuple and v1/v2/v3 shapes for healthy, empty, ready and other rejected cases. The earlier image accepts v1/v2 and returns its generic 400 for v3. Non-null aggregates were exercised through the actual guard callback with synthetic mountinfo. No privileged setup created a live propagating mount. The aggregate has not been observed in Azure. Existing .NET analyzer and Streamlit warnings were nonfatal.

| Artifact | Identity |
| --- | --- |
| Source and tree | `9e694aba5a289e79f887f5b391287ddf903f430d`, `c31c80526b60013f026a71011ce528a1374f8610` |
| Worker module ID | `5c7041c3-4ba2-4ceb-93e5-dd9c8ab575b0` |
| Worker DLL SHA-256 | `sha256:feaa31dd6b0c7c1b7c0f068e60c27ea8909b58e9dc46b61f5c0030febed01b10` |
| Context manifest | `sha256:51bc2da82d10d3cc7d5490dad6d32e64f18fcb99b034eb7457a5ff853316f8db` |
| OCI index | `sha256:09d042c178508b5c89abfc2baa9283c6d59698f3e59c0abec7cc42b372b5b19e` |
| Linux/amd64 child | `sha256:21fedcba9f9e859ad73bf42b5e7752d5b184ac44f568e25fcf29bff915823bf3` |
| Config | `sha256:6f1dbc13d96f7dd37406dea606dd328377de02d58e6cbecd1ca08f978b189d7d` |

The tracked Dockerfile/bootstrap build used the cached pinned base with no restore, pull or network-enabled build instructions. Local OCI verification checked artifact digest bytes, application layer and exact packaged Worker. Owned containers, context and archive were removed. The candidate and synthetic runner were retained locally. Runner SHA-256 is `d565682b7ce68efff8fa159e4ea2854c5bcb4d0f4d5796b46526edf29b26834e`.

Decision. Seek separate approval for exact-image publication before a bounded rollback-protected parallel-lab test. Preserve the guard and do not infer a supported Azure layout from synthetic examples. Azure operations and mutations. 0. Registry publications. 0. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Whole-table propagation diagnostic v3 image publication

PASS from 2026-11-29T03:55:55.914974Z through 2026-11-29T03:56:14.365467Z. Published exactly one tag, `ghcr.io/samuel-santos-engineer/aiquanttradingresearch:r115-propagation-aggregate-api-9e694aba5a28`, for source `9e694aba5a289e79f887f5b391287ddf903f430d`. The tag preflight found no existing reference. Local image ID, platform, source revision, service user and listener port matched the qualified image before publication.

| Registry verification | Identity |
| --- | --- |
| OCI index bytes | `sha256:09d042c178508b5c89abfc2baa9283c6d59698f3e59c0abec7cc42b372b5b19e` |
| Linux/amd64 child bytes | `sha256:21fedcba9f9e859ad73bf42b5e7752d5b184ac44f568e25fcf29bff915823bf3` |
| Config descriptor in the verified child | `sha256:6f1dbc13d96f7dd37406dea606dd328377de02d58e6cbecd1ca08f978b189d7d` |

The registry index and child hashes matched the qualified local OCI bytes. The child references the verified local config descriptor. No config blob was separately fetched.

A later temporary parallel-lab v3 test requires separate approval for the exact image, existing in-memory key channel, fresh quota and rollback verification, bounded observations, and restore. Accept the finite aggregate only after the fresh challenge and exact Worker tuple match revision `9e694aba5a289e79f887f5b391287ddf903f430d` and module ID `5c7041c3-4ba2-4ceb-93e5-dd9c8ab575b0`. A disjoint-only observation would classify lexical evidence and does not approve a guard change.

Registry publications. 1. Azure operations and mutations. 0. The live aggregate remains unknown. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## Temporary parallel-lab whole-table propagation diagnostic v3 result

Diagnostic PASS on the exact parallel lab `aiqr115-parallel-lab-wus2-7f5eabb5` from 2026-11-29T03:58:13.880201Z through 2026-11-29T03:59:47.816078Z. Fresh preflight verified its West US 2 Linux F1 plan, normal app state and quota, HTTPS-only, blank startup, expected runtime settings, Information logging, rollback image and dedicated key in memory. Pre-apply counters were 0/15 stop requests, 0/3,600,000 daily CPU ms and 0/180,000 short CPU ms. Post-test quota was outside scope. Two GHCR reads verified the exact candidate and rollback manifest hashes and config descriptors.

The image-only apply PATCH at 2026-11-29T03:58:26.360890Z returned 200. Configuration readback matched `sha256:21fedcba9f9e859ad73bf42b5e7752d5b184ac44f568e25fcf29bff915823bf3`. The receiver required fresh independent challenges, exact schema and Worker tuple `9e694aba5a289e79f887f5b391287ddf903f430d` / `5c7041c3-4ba2-4ceb-93e5-dd9c8ab575b0` before accepting the finite result.

| Observation | UTC request start | Result |
| --- | --- | --- |
| Candidate /health | 2026-11-29T03:59:26.361334Z | HTTP 200 literal Alive after the first 60-second observation slot |
| Authenticated BTC/USD v3 diagnostic | 2026-11-29T03:59:27.261336Z | HTTP 200 diagnostic DTO. Worker and challenge matched. STORAGE_UNAVAILABLE, MountPropagation, Master, Disjoint, DisjointOnly. |
| Authenticated ETH/USD v3 diagnostic | 2026-11-29T03:59:28.117734Z | HTTP 200 diagnostic DTO. Worker and challenge matched. STORAGE_UNAVAILABLE, MountPropagation, Master, Disjoint, DisjointOnly. |
| Post-restore /health | 2026-11-29T03:59:47.003710Z | HTTP 200 literal Alive |

The first rejected row was a lexically disjoint master mount. The verified `DisjointOnly` result classified all shared/master marker rows in the usable bounded table, with none on the root, private path, ancestor or descendant according to the classifier. This is lexical evidence from the responding Worker. It does not establish mount-graph isolation, qualify the directory or database checks that come later, or attest the running OCI digest. The diagnostic 200 does not establish dataset readiness. No challenge, key, pathname, mount ID or raw mount data was retained.

One restore PATCH at 2026-11-29T03:59:29.897076Z returned 200. Readback matched `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c`, and one subsequent health probe returned Alive. Writes used immediate compare and readback. Atomic conditional-write support remains unverified.

Operation count excluding token acquisition. Ten management reads including the in-memory key-channel read, two image-only PATCHes, one candidate health GET, two authenticated v3 POSTs, one post-restore health GET and two GHCR reads. No explicit restart, settings write, key change, SCM query, provider request, data import, other app access or registry publication.

Verification. Twelve strict synthetic v3 receiver checks, seven orchestration cases, eight receipt-schema tests, UTF-8/LF and diff checks passed.

Decision. Review the WP09 storage contract for a prospective, explicitly approved exception to the namespace-wide propagation rejection. The evidence supports evaluating only lexically disjoint markers, with independent isolation evidence and all other guards retained. Do not change the guard under diagnostic authority. `PUBLIC_RUNTIME_VERIFIED=False`. `liveAttemptReady=false`.

## WP09 disjoint-mount governance review ? 2026-11-29

Review source and fetched PR #480 head: `e104688d89afaad2085fb6a73902e693a6e8a2a6`. The [proposed contract text](RELEASE_1.15_WP01_ENGINEERING_CONTRACT.md#wp09-disjoint-mount-exception-proposal) remains **PROPOSED / NOT EFFECTIVE**.

| Gate | Result | Evidence |
| --- | --- | --- |
| G0 | PASS | Reconciled the governing texts, implementation and existing v3 evidence against the matching isolated and fetched PR head. |
| G1 | BLOCKED | Source review complete. Independent isolation proof is absent. The v3 evidence describes mountpoint names in one process view. |
| G2 | PASS | Drafted the exact-lab proposal and decision rule. Effective policy and runtime behavior are untouched. |
| G3 | PASS | Defined future implementation boundaries and qualification criteria. Implementation and qualification were not run. |
| G4 | PASS | Appended five strict receipts. Eight receipt tests passed, zero failed, zero skipped. UTF-8/LF/no BOM, append-only history, exact paths and `git diff --check` passed. |

### Governing authority and observed behavior

At the review SHA, the [WP01 engineering contract](RELEASE_1.15_WP01_ENGINEERING_CONTRACT.md#wp09-narrow-exception-non-durable-existing-f1-staging-research), [foundation preflight](RELEASE_1.15_WP03_WP04_FOUNDATION_PREFLIGHT.md#wp09-exact-site-non-durable-writer-implementation---2026-10-25), and [WP07 staging runbook](prompters/release-1.15-wp07-azure-staging-readiness-runbook.md#wp09-implementation-exact-f1-non-durable-exception-2026-10-25) describe the exact original research staging site and role instance0. At the same SHA, [ResearchStorageBoundary.HasEphemeralStagingIdentity](../../../src/AIQuantTradingResearch.Infrastructure/Persistence/Sqlite/ResearchStorageBoundary.cs#L79) checks the opt-ins, a syntactically valid site, its matching default hostname and a nonempty instance identity. It does not enforce the exact original site name or the role ordinal. [ResearchSnapshotEndpoint.cs](../../../src/AIQuantTradingResearch.Worker/ResearchSnapshotEndpoint.cs#L27) uses the same predicate in the transport carveout. This discrepancy does not broaden the contract. The owner must decide the lab-only ordinal requirement and separately decide how to reconcile the original site's broader implementation with its contract.

[ValidateLinux and ObservePropagationAggregate](../../../src/AIQuantTradingResearch.Infrastructure/Persistence/Sqlite/ResearchStorageBoundary.cs#L185) reject shared/master storage. The diagnostic classifies visible path relationships over the materialized table. [ResearchStorageBoundaryTests](../../../tests/AIQuantTradingResearch.Infrastructure.Tests/ResearchStorageBoundaryTests.cs) exercise the strict guard and finite aggregate with fixtures. [Worker store-open and startup](../../../src/AIQuantTradingResearch.Worker/ResearchSnapshotEndpoint.cs#L204) guard storage before opening existing state and can serve health while storage is unavailable. [ResearchStateInitialization](../../../src/AIQuantTradingResearch.Worker/ResearchStateInitialization.cs#L11) is a separate operator-controlled path. [ResearchWriterOwnership](../../../src/AIQuantTradingResearch.Infrastructure/Persistence/Sqlite/ResearchWriterOwnership.cs#L4) provides local filesystem ownership for the writer's lifetime.

The [recorded v3 experiment](#temporary-parallel-lab-whole-table-propagation-diagnostic-v3-result) used Linux/amd64 candidate child `sha256:21fedcba9f9e859ad73bf42b5e7752d5b184ac44f568e25fcf29bff915823bf3`. The authenticated BTC/USD and ETH/USD calls each returned HTTP 200 with a fresh challenge and Worker revision `9e694aba5a289e79f887f5b391287ddf903f430d` and module `5c7041c3-4ba2-4ceb-93e5-dd9c8ab575b0`. Both returned `STORAGE_UNAVAILABLE / MountPropagation / Master / Disjoint / DisjointOnly`. The historical apply and restore were two image-only writes. Restore readback matched `sha256:c2af291918c20c28a3c9422f9c5b065bcf087ba3879f81757c8249fd7da8d17c`, followed by health 200 Alive. The configuration readback and source-bound response provide different evidence. Neither attests the running OCI digest. Diagnostic HTTP 200 did not return a successful snapshot.

### Filesystem analysis

- A shared mount propagates mount and unmount events between peers. A slave receives events from its master group without propagating them back. A shared-and-slave mount receives from its master and shares with its own peers. Private mounts have neither relationship. Unbindable mounts also cannot serve as bind sources and are skipped by recursive bind. `propagate_from` identifies the closest dominant peer group under the observing process root when Linux emits a distinct reachable group. Missing peer records cannot establish closure. [Linux kernel Shared Subtrees](https://docs.kernel.org/filesystems/sharedsubtree.html) ? [mount_namespaces(7)](https://man7.org/linux/man-pages/man7/mount_namespaces.7.html)
- Mount IDs describe the observed mount objects and parent IDs describe attachment. A namespace root can self-parent and a mount's parent can be invisible above the process root. A stacked mount can have the same pathname as the affected mount, with the layer relationship in parent IDs. A filesystem-relative mount root can expose a subtree under a completely different mountpoint. Parse field boundaries first, decode kernel path escapes once and compare path components. The kernel allows readers to ignore unknown optional fields. This exception would deny them because the proof depends on understood semantics. [proc_pid_mountinfo(5)](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html) ? [Linux v6.18 mountinfo emitter](https://github.com/torvalds/linux/blob/v6.18/fs/proc_namespace.c#L126)
- A single bounded table can establish visible path names, attachment relationships and listed markers at observation. It cannot identify every external peer or exclude bind aliases and overlay backing aliases. A mount outside the protected path can share backing or receive events from another namespace. Even a fully parsed table cannot exclude privileged changes after observation. Absence of process-local `CAP_SYS_ADMIN` is useful but does not constrain the platform or other namespaces. [Linux kernel Shared Subtrees](https://docs.kernel.org/filesystems/sharedsubtree.html) ? [capabilities(7)](https://man7.org/linux/man-pages/man7/capabilities.7.html)
- Descriptor-relative resolution with supported `openat2` restrictions can constrain path traversal. A returned `statx` mount ID can cross-check the observed mount. Ordinary IDs may be reused, and unique IDs require kernel support and presence in the returned mask. Neither check protects later path-based SQLite opens on its own, identifies physical backing or rules out an intervening change that is later reversed. [openat2(2)](https://man7.org/linux/man-pages/man2/openat2.2.html) ? [statx(2)](https://man7.org/linux/man-pages/man2/statx.2.html)

The smallest next offline step is to assess whether the exact platform can provide attributable confinement, backing/alias and external propagation evidence for the lab, and whether the application can bind subsequent resolution to the verified directory. If a further diagnostic is warranted after offline review, seek separate approval for an authenticated projection of fixed categories only: topology complete, protected mount bound, alias possibility, propagation relationship, and mount-mutation confinement. Unknown remains a denial. No raw mount paths, IDs, options, device/source values, secrets or private files should be emitted. No target-side proof mechanism was qualified here.

### Prospective implementation and qualification

Any implementation needs separate approval for the exact paths. The prospective source path is `src/AIQuantTradingResearch.Infrastructure/Persistence/Sqlite/ResearchStorageBoundary.cs`, with regression coverage in `tests/AIQuantTradingResearch.Infrastructure.Tests/ResearchStorageBoundaryTests.cs`, `tests/AIQuantTradingResearch.Infrastructure.Tests/ResearchSnapshotEndpointTests.cs` and `tests/AIQuantTradingResearch.Infrastructure.Tests/ResearchStateInitializationTests.cs`. Parse one bounded snapshot and validate it completely before deciding. Keep related, ambiguous and unknown cases denied. Continue through all existing checks only when the approved isolation predicate is satisfied. If subsequent SQLite opens cannot be bound and trusted platform confinement cannot be substantiated, stop before implementation. Any needed path beyond this list requires separate approval.

| Qualification | Prospective acceptance |
| --- | --- |
| Synthetic mountinfo | Positive case requires exact lab opt-ins, complete disjoint topology and independent proof inputs. Reject root, ancestor, private and descendant markers, mixed tables with one related row, malformed later rows, duplicate IDs, ambiguous roots or stacks, missing parents, cycles, unknown or incompatible tags, unresolved external groups, escaping ambiguity, aliasing and changed identity. Test path-prefix collisions and realistic root-parent exceptions. |
| Actual Linux Docker | Use disposable isolated fixtures under UID 1654. Distinguish injected mountinfo from actual kernel propagation. Validate writable overlay, safe path resolution and allowed disjoint topology only if confinement is proven. Deny related or ambiguous backing, wrong UID, read-only root, unsafe modes, nested mounts and symlinks. Real propagation fixture setup that requires privilege needs separate review. Run no privileged production container. |
| Store and API | Test empty, ready and corrupt SQLite, WAL/witness/D5 rejection, initializer safety and simultaneous writer exclusion on the same state. Verify anonymous health, authorized and unauthorized snapshot behavior, BTC/USD and ETH/USD transformed DTOs, and missing-state classification. No cross-instance lock claim. |
| Image and temporary lab | Qualify local source commit/tree, build inputs and Worker assembly hash/module against the pinned Linux/amd64 OCI child. Obtain separate publication approval and verify manifest-to-child mapping. Obtain separate temporary exact-lab apply permission with quota, baseline, bounded observations and one guarded restore with configuration readback and restored health, including on success. Match the fresh challenge and Worker tuple on each observation, distinguish storage guard acceptance from authenticated snapshot acceptance, and require separate browser evidence for public readiness. Image rollback cannot restore disposable state. |

G4 ran `python -B -m unittest tests.runtime.release_1_15.test_recovery_gate_receipts -q`, `git diff --check`, and an independent byte-level UTF-8/LF/no BOM and append-only preservation check. Only this evidence, its strict receipt file, the WP01 contract appendix and the receipt gate allowlist/test changed. Azure operations and mutations, registry publications and Docker runs were zero. `PUBLIC_RUNTIME_VERIFIED=False` and `liveAttemptReady=false`.

### WP09 offline isolation feasibility follow-up ? 2026-11-29

Reviewed source `feb19101268752b59d539e40c71396a5a5dca22e`. The owner approved continuing after the draft review. This follow-up treats that as approval of the draft text for review. The lab-specific role-instance0 decision is still open, so the requirement is retained for this assessment. The contract still labels the amendment **PROPOSED / NOT EFFECTIVE**.

| Proof input | Feasibility result | Evidence and consequence |
| --- | --- | --- |
| Platform backing, external propagation, and mutation confinement | **BLOCKED** | Microsoft documents separate Linux application containers and no customer access to the host OS. Its storage guidance describes `/home` sharing and persistence and host-managed disk outside persistent mounts. The reviewed public guidance supplies no lab- and launch-specific assurance about external mount peers, backing aliases or who can change the relevant mount view throughout the writer lifetime. Setting `WEBSITES_ENABLE_APP_SERVICE_STORAGE=false` does not supply that assurance. [App Service OS functionality](https://learn.microsoft.com/en-us/azure/app-service/operating-system-functionality) ? [Linux custom-container storage](https://learn.microsoft.com/en-us/azure/app-service/configure-custom-container?pivots=container-linux#use-persistent-shared-storage) |
| Runtime and filesystem confinement | **BLOCKED** | The [Dockerfile](../../../container/release_1_15/research-api.Dockerfile#L8) specifies UID/GID 1654. User identity and process-local capability observations cannot bound trusted host actions or unobserved propagation peers. A local test could qualify the observable checks. It cannot establish the mount contract of the exact F1 app. [Linux shared subtrees](https://docs.kernel.org/filesystems/sharedsubtree.html) ? [Linux capabilities](https://man7.org/linux/man-pages/man7/capabilities.7.html) |
| SQLite and sidecar path binding | **BLOCKED with the current interfaces** | The [store](../../../src/AIQuantTradingResearch.Infrastructure/Persistence/Sqlite/SqliteResearchStateStore.cs#L53) opens fresh pathname-based connections and enables WAL. The [ownership lock](../../../src/AIQuantTradingResearch.Infrastructure/Persistence/Sqlite/ResearchWriterOwnership.cs#L10), [witness replacement](../../../src/AIQuantTradingResearch.Infrastructure/Persistence/Sqlite/ResearchStateRecovery.cs#L87), and [initializer](../../../src/AIQuantTradingResearch.Worker/ResearchStateInitialization.cs#L53) also use paths. A descriptor check at the guard would qualify that lookup while leaving later lookups independently resolved. WAL adds `-wal` and `-shm` operations through SQLite's VFS. Verified confinement for the writer lifetime could preserve the current interfaces. Otherwise a descriptor-bound design would have to cover all state operations, including SQLite sidecars and witness rename, and would exceed the prospective guard-only source scope. No descriptor-path shortcut was qualified. [Linux openat2](https://man7.org/linux/man-pages/man2/openat2.2.html) ? [SQLite WAL](https://www.sqlite.org/wal.html) ? [SQLite VFS](https://www.sqlite.org/vfs.html) |

Keep the active guard. A new in-container observation of the same path categories, local capabilities or directory mount ID cannot supply the missing host evidence. The smallest decision-changing input would be a trusted platform statement or equivalent platform-owned evidence specific to the target configuration that covers overlay/backing alias isolation, external propagation and mount/path confinement throughout the writer lifetime. If such evidence becomes available, review it against the draft predicate and role requirement before proposing any runtime scope. Until then, another diagnostic run would not close the gate.

Eight receipt tests passed, zero failed or skipped. Checked `git diff --check`, UTF-8/LF/no BOM and append-only receipt and Markdown preservation. Public documentation and source review only. Azure operations and mutations, provider calls, registry publications and Docker runs were zero. Runtime qualification was not run. `PUBLIC_RUNTIME_VERIFIED=False`; `liveAttemptReady=false`.

### WP09 merge reconciliation ? 2026-11-29

The merge correction restores the effective WP09 identity checks from main. Storage qualification and platform HTTP transport now both require the original research staging site's exact name and default hostname, a nonempty instance ID, and role instance0 alongside the existing opt-ins. The parallel lab and other sites fail these checks even with matching site/hostname metadata. This supersedes the runtime identity discrepancy observed at the earlier review SHA. The historical parallel-lab experiments remain evidence about their temporary builds.

The disjoint-mount proposal remains **PROPOSED / NOT EFFECTIVE**. The storage guard still denies shared/master propagation. Offline verification passed 159 focused .NET cases (including loopback TLS) and 177 Python cases. No Azure, Docker, registry or deployment operations were performed. `PUBLIC_RUNTIME_VERIFIED=False`; `liveAttemptReady=false`.
