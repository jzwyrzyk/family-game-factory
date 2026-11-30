# Protected private DEV image updates

**Prepared source, November 30, 2026.** This package adds a routine image update lane for the four existing `jems-jzw-dev` Cloud Run services. Installing the source does not install cloud trust, renew build access, change the private dispatcher, or deploy the application. The first runtime remains the separately recorded [protected readback](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46367965488). The stable DEV address is `https://jems-dev-app-300049441641.us-east5.run.app`.

The [workflow](../../.github/workflows/jems-dev-runtime-update.yml) executes only protected-main operations code. It uses the existing `jems-dev-release@jems-jzw-dev.iam.gserviceaccount.com` account to stage images without traffic, then promote the recorded revisions in a separately approved run. It constructs a new private manifest by changing only `sourceSha` and the five image digests in the exact previous private manifest. The sandbox digest is verified alongside the four service images; this workflow does not create a sandbox worker.

Runtime configuration, numeric secret versions, adult access, worker identity, budget, provider approval flags and disabled generation remain fixed. This image lane does not enable Family Beta hosting/copies, coach generation, narration, speech or paid providers. A new application image can change application data formats and authorization behavior; unchanged Cloud Run configuration does not prove data compatibility.

## Source and CI gates

The delivery source remains the exact open draft [PR #226](https://github.com/jzwyrzyk/family-game-factory/pull/226), branch `execution/coordinated-activation`, in the same repository as protected `main`. The reviewed source is `2079be2886dd8c52220d2cee9a5c61ecf4f28eea`, tree `f0db2d697f56c56f9ab21f10892d9e8d4f874447`. A changed head requires fresh review and evidence. This source preserves the combined application's runtime bytes and corrects the isolated tablet drawing fixture to serve and decode the approved public artwork. The earlier `e5e8b99` [Arcade run](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46375146737) failed that fixture's asset resolution; its failure is not converted into a pass by the correction. Qualification must use fresh receipts for the corrected source.

The protected runtime uses the fixed [runtime CI profile](../../scripts/deployment/reviewed-dev-runtime-policy.json) and the shared [full CI verifier](../../scripts/environments/ci_evidence.py). The existing static DEV profile for PR #223 remains the default for the static lane. No workflow or dispatcher input can select a profile path. The runtime profile binds the exact source/tree, installed CI-policy digest, candidate CI-policy digest, three reviewed policy blobs and fully expanded command digest. Operations and profile-document changes do not themselves alter the CI-policy projection, avoiding a source-pin refresh cycle.

Qualification requires all protected required checks with authenticated provenance, all full-suite jobs, one first-attempt PR receipt tied to the current merge/base, and, when the prospective merge tree differs from the source tree, a separate later first-attempt full manual receipt for the exact source head. Passing only selected jobs or a run on an earlier head does not qualify. The approved image receipts must independently verify the same source archive, Cloud Build recipe, immutable image digests and actual build provenance. Candidate code is read from Git and built in the existing build lane; it is never executed as privileged operations code on the Actions runner.

Installing the operations package causes a review-record conflict with the held application source. The fixed profile permits the existing companion mechanism on `ops/dev-runtime-resolution-226`, using baseline `63eb6e975b700871ccb8dede3527e968c374b1c7`. The companion head must have exactly `[2079be2, current protected main]` as its parents; its prospective merge must preserve that exact resolved tree. The profile pins the reviewed combined CI-verifier blob, retaining both the application's merged-release branch and the installed runtime profile logic. Registry governance must remain identical to the application tree, with only delivery/validation review fields reconciled. No third application bytes, omitted files or arbitrary resolution are allowed. Qualification requires complete first-attempt CI for the companion PR and a later complete first-attempt manual run for the unchanged exact `2079be2` application head. The companion is validation evidence; it does not replace the deployed candidate or require circular candidate/profile repinning.

GitHub can retain an older recorded base SHA on the held conflicting PR: after [operations integration `ff025f7`](https://github.com/jzwyrzyk/family-game-factory/commit/ff025f7c656be45bc3330e00e21536671344f24e), PR #226 still reported base `63eb6e9` while its companion targeted current main. Only an explicitly dirty PR matching the installed protected profile may record either current main or that profile's exact reviewed baseline. An ordinary clean PR still requires current main; arbitrary older ancestors are rejected. Before and after both receipts, the verifier binds the held PR's number, open state, same-repository identities, source SHA, head branch, base branch `main`, unchanged recorded base and dirty state, and rechecks live main. The companion's current-main parents, resolved tree and independent CI requirements remain mandatory. A metadata refresh during verification fails closed and requires a new read-only verification; no PR edit or test rerun is used to manufacture a matching base.

Every phase requires current protected main, the first workflow attempt, the fixed workflow path, the fixed repository/owner identity, the allocated DEV App bot as both actor and triggering actor, and the owner's approval of environment `jems-dev-runtime-update`. `inspect` and pre-promotion `rollback` retain the main/actor/owner gates but can observe or retire already sealed evidence after the candidate PR head moves. They cannot update a runtime image or send traffic to an old revision.

## New authority requiring installation review

The [setup helper](../../scripts/ops/dev_runtime_update_setup.py) defaults to a read-only live delta plan. The proposed persistent authority is:

| Resource | Exact addition |
| --- | --- |
| GitHub environment `jems-dev-runtime-update` | Sole required reviewer `jzwyrzyk`, user ID `356692244`; prevent self-review; disable administrator bypass; only branch `main`. Environment variables pin `DEV_UPDATE_DISPATCHER_LOGIN=jems-dev-plan-initiator[bot]` and `DEV_UPDATE_DISPATCHER_ID=362406375`. The helper verifies the actual allocated environment ID. |
| Existing DEV workload identity pool | Add only provider `github-dev-runtime-update`, issuer `https://token.actions.githubusercontent.com`, mapping `google.subject=assertion.sub`. Conditions bind repository `jzwyrzyk/family-game-factory`, repository ID `1458033181`, owner ID `356692244`, public visibility, protected `refs/heads/main`, event `workflow_dispatch`, exact update workflow URI, exact environment, App actor ID `362406375`, attempt `1`, and workflow SHA equal to source SHA. This provider follows reviewed protected main rather than freezing the first installation SHA. |
| Existing release account | Add `roles/iam.workloadIdentityUser` only for `principal://iam.googleapis.com/projects/300049441641/locations/global/workloadIdentityPools/jems-dev-operations/subject/repo:jzwyrzyk@356692244/family-game-factory@1458033181:environment:jems-dev-runtime-update`. No account or key is created. |
| Existing private infrastructure-plans bucket | Define custom roles with exactly `storage.buckets.get`, `storage.objects.get`, and `storage.objects.create`, separately. Bind bucket metadata read only to that bucket; object read only to `runtime-release/`, `runtime-images/`, and `runtime-updates/`; object create only to `runtime-updates/`. The new bindings are persistent. |
| Existing dispatcher | Install the reviewed template/helper checksum, add operation `update-dev-runtime`, and set its separate `DEV_UPDATE_DISPATCH_APPROVED_SHA` to the reviewed private commit. Keep the existing App repository selection and Actions-write/Metadata-read permissions. No App permission or key change is needed. |

The setup verifies the existing release role's exact permission set, keyless account, four runtime `actAs` grants, two registry-reader grants, and configuration-secret metadata grants. It does not create or widen these existing privileges. It preserves unrelated IAM members, conditions, audit settings and current etags when applying the small additive delta, then reads all affected policies back. Any conflicting trust or unexpected release grant stops setup.

The existing release role grants revision/traffic update authority at DEV project scope. The protected helper narrows actual commands to `jems-dev-app`, `jems-dev-gateway`, `jems-dev-preview`, and `jems-dev-coach`; Google IAM does not independently enforce that four-name command restriction through this existing project binding. No added permission permits service creation, IAM writes, deletion, secret payload access, build submission, DNS, provider activation or production operations.

Because subjects belong to a workload identity **pool**, a strict new provider alone would not isolate its principal. The installer checks all existing active siblings against their exact known mapping, issuer and different environment conditions, including the source-pinned first-runtime provider. Unknown, broadened, disabled conflicting, duplicate or missing known providers stop setup. [Google guidance on subject collisions](https://docs.cloud.google.com/iam/docs/best-practices-for-using-workload-identity-federation#use_a_single_provider_per_workload_identity_pool_to_avoid_subject_collisions)

The runtime additionally performs read-only effective-permission probes for each named service and runtime identity, existing configuration secrets, the DEV project and evidence bucket. It requires update/read/`actAs`/metadata access and rejects returned delete, IAM-write, token-minting, secret-payload and build-create privileges. These APIs are diagnostic; they are not a replacement for exact policy review and real metadata/readback verification. The public Storage permission test has bucket context only, so it does not prove the absence of inherited permissions conditional on a particular object prefix. Evidence protection is supported by the reviewed policy/roles, generation-pinned reads and create-if-absent writes; an absolute effective exclusion of every inherited conditional object grant is not claimed. [Secret Manager permission-test limitation](https://docs.cloud.google.com/secret-manager/docs/reference/rest/v1/projects.secrets/testIamPermissions) · [Storage bucket permission-test API](https://docs.cloud.google.com/storage/docs/json_api/v1/buckets/testIamPermissions)

### Review and apply the runtime setup

Use an existing trusted DEV administrator session after protected source integration and GitHub environment creation. This is one-time authority installation, not routine service deployment. Start from a clean checkout of that exact protected source. The helper rejects Actions execution, credential/endpoint overrides, a dirty tracked checkout, or a mismatching main SHA.

The initial baseline identities from the first protected readback are:

| Field | Initial value |
| --- | --- |
| Previous application source | `799b5ac031d8f5a19ffd881d8662ea8052e7e348` |
| Previous manifest kind | `initial` |
| Previous manifest generation | `1796018854836929` |
| Previous manifest SHA-256 | `b943015370f5c9839df9cfacba03f7fa769aa69df63c3afed18a1b1a722eb465` |
| Protected readback receipt generation | `1796020954726279` |

```sh
python3 scripts/ops/dev_runtime_update_setup.py \
  --source "$OPS_SOURCE" \
  --environment-id "$DEV_UPDATE_ENV_ID" \
  --baseline-source 799b5ac031d8f5a19ffd881d8662ea8052e7e348 \
  --baseline-kind initial \
  --baseline-generation 1796018854836929 \
  --baseline-sha256 b943015370f5c9839df9cfacba03f7fa769aa69df63c3afed18a1b1a722eb465
```

`OPS_SOURCE` must be the installed protected-main commit and `DEV_UPDATE_ENV_ID` the observed newly allocated environment ID. Read the live plan and its exact `planSha256`; the displayed expected scope above is not a substitute for that observation. Only after approval of the concrete persistent additions, run the same command with `--approve-plan-sha256 "$REVIEWED_SETUP_SHA256"`. A changed delta fails. Preserve the readback result. A setup result does not claim effective workflow credentials, successful application release or authenticated acceptance.

Render `ops/release-initiation/dev-initiate.yml.template` at the reviewed public helper source and SHA-256, commit it in the existing private dispatcher repository, then read back the private commit and pin variables. Enable the new operation's pin only after its environment and cloud setup readbacks pass. The App token still dispatches one fixed request and is revoked in cleanup. An uncertain dispatch requires run-history correlation before any new request.

## Fresh image authority is a separate prerequisite

The previous image-submit window expired, and the image submitter's two registry-reader memberships were separately removed after its verified builds. Runtime update trust does not renew those capabilities. A new candidate needs new verified image receipts before `prepare` can succeed.

The [bounded renewal helper](../../scripts/ops/dev_image_access_renewal.py) requires the already installed keyless submit/build accounts, exact custom roles, private buckets, provider and owner gate. It cannot create missing accounts, roles or providers. It recognizes only contract-exact predecessor bindings whose explicit expiry has passed, removes only the image submitter or exact image environment subject from those bindings, preserves any unrelated members and audit configuration, and restores the same scope for a new window greater than one hour and no more than four hours. It rejects a different still-active window, a wider predecessor condition, or an unreviewed role. The two existing registry-reader memberships are restored without conditions because repository IAM does not support the requested conditional bindings; the exact federation grant and submit privileges remain time limited.

```sh
python3 scripts/ops/dev_image_access_renewal.py \
  --source "$OPS_SOURCE" \
  --candidate 2079be2886dd8c52220d2cee9a5c61ecf4f28eea \
  --expires-at "$BUILD_WINDOW_UTC"
```

Choose an exact UTC timestamp in `YYYY-MM-DDTHH:MM:SSZ` format for the reviewed window. The default prints the current policy fingerprints including etags, expired memberships to remove and grants to add. It performs no writes. After approval of that live bounded plan, repeat with `--approve-plan-sha256 "$REVIEWED_BUILD_ACCESS_SHA256"`. Any changed policy or etag invalidates the old approval. The helper rechecks main, candidate, provider, policy snapshots and exact post-write scope. A partial setup failure is not automatically retried; inspect and review a fresh delta. Effective build acceptance is proved by the existing source/identity/build workflow, not by the renewal result alone.

Then use the existing `jems-dev-runtime-images.yml` owner-started `plan` and the private dispatcher's `build-dev-images` operation. Bind the exact current candidate, successful first-attempt plan run, plan hash and one-hour plan validity window. Review the owner's protected build approval. A successful run must emit verified receipt generations for both app and services. Source upload, build, image publication and its immutable intents retain the existing no-blind-retry rules; a retry is allowed only through the previously implemented exact terminal-failure services-only route.

After both verified image receipts exist, run the existing [image-reader cleanup](../../scripts/ops/dev_image_reader_cleanup.py) in read-only mode with the exact candidate, submission run(s), build-plan hash(es) and image receipt generations. Review and apply its returned digest to remove only the two temporary image submitter registry-reader memberships. The release account's preexisting registry readers remain in place. All other build-window grants expire automatically; the next renewal can retire their exact expired predecessor memberships. The image build role remains a time-limited DEV build capability with the named builder, not an IAM policy tied to one source SHA; candidate and recipe enforcement remains in protected code and owner approval.

## Routine prepare, stage and promote

Every private dispatcher request uses `operation=update-dev-runtime`, `source=$OPS_SOURCE`, and a `runtime_update` JSON envelope. Leave the older operation-specific inputs empty. For the first `prepare`, the envelope has this exact shape, replacing only the two observed image generations:

```json
{
  "operation": "prepare",
  "request": {
    "candidate": "2079be2886dd8c52220d2cee9a5c61ecf4f28eea",
    "previousCandidate": "799b5ac031d8f5a19ffd881d8662ea8052e7e348",
    "previousManifestKind": "initial",
    "previousManifestGeneration": "1796018854836929",
    "previousManifestSha256": "b943015370f5c9839df9cfacba03f7fa769aa69df63c3afed18a1b1a722eb465",
    "appImageGeneration": "REPLACE_WITH_VERIFIED_NUMERIC_GENERATION",
    "serviceImageGeneration": "REPLACE_WITH_VERIFIED_NUMERIC_GENERATION"
  }
}
```

All field values are strings. Unknown fields, branch names, URLs, digest tags, paths, nonnumeric generations and mixed operation inputs are rejected. Private manifests and stage evidence remain in the existing infrastructure-plans bucket under `runtime-updates/<candidate>/`.

| Phase | Inputs added to the same baseline/image descriptor | Verified outcome |
| --- | --- | --- |
| `prepare` | None | Verify live previous service templates and all serving revisions, configuration/access, disabled provider flags, exact source/CI and images. Create-only `prepare-intent.json`, `manifest.json`, `prepared.json`. Return the new manifest generation/hash. Zero runtime mutations. |
| `stage` | `manifestGeneration`, `manifestSha256` from prepare | Verify sealed manifest and baseline again. Save the complete observed baseline and intended revision suffix in create-only `stage-intent.json` before any image update. Update the four images with `--no-traffic`, read back each actual revision and unchanged traffic, save `stage-verified.json`. Return stage run ID, generation and hash. |
| `promote` | Manifest fields plus `stageRunId`, `stageGeneration`, `stageSha256` | Bind the stage object to the successful first-attempt fixed workflow run, exact source/actor/candidate title and owner's approval. Verify all current revisions/access/provenance. Save create-only `promote-intent.json` before the first traffic change. Route each service to its recorded candidate revision, read back, and save `promote-verified.json`. |
| `inspect` | Baseline/image descriptor only | Read fixed receipt names and their exact generations/hashes, saved baseline and current template/serving revisions/images. Identify baseline, candidate or unknown image identities. No runtime or evidence writes; no retry authorization. |
| `rollback` | Same manifest/stage fields as promote | Retirement is permitted only if there is no promotion intent and every service still serves exactly the saved baseline. Record retirement without changing service traffic or templates. This is not post-promotion rollback and does not establish a baseline for another routine update. |

Each phase is a distinct first-attempt workflow run with the same protected concurrency group and no cancellation of an active run. Recheck the current protected source and candidate before each real image/traffic command. An already created intent blocks another attempt even if the prior result is uncertain. Do not delete or replace an intent to make the workflow proceed.

After a completely verified promotion, the next routine update uses the promoted candidate as `previousCandidate`, `previousManifestKind=update`, and that candidate's exact prepared manifest generation/hash. Both live latest templates and all serving revisions must match this baseline. A successful cloud traffic readback still leaves authenticated owner/Parent Center, drawing persistence/export/import, revoked-session handling and other application acceptance to the separate approved checks. `authenticatedJourneysVerified` and `paidAIVerified` remain false in the cloud result.

## Recovery and rollback compatibility

The combined source changes persisted parent-session revocation semantics and art-backup formats. Older gateway code ignores the new `parentVersion`, so reverting after a parent lock can make an otherwise revoked, unexpired management cookie usable again. The older strict art-bundle parser also rejects the new always-present `activeRigId`; masks, polygons, picture transforms and draft tombstones add further reader compatibility requirements. Image-only changes cannot attest that an earlier source is safe after new writes.

The protected lane therefore forbids rollback after **any** `promote-intent.json`, including an attempted or partial promotion. The nested shared legacy stage receipt still uses `rollbackSupported` to describe configuration compatibility. The wrapper's `rollbackAfterPromotionAllowed=false` and explicit `recoveryPolicy` are authoritative for this lane; that legacy field is not a data or session-compatibility approval.

A lost or interrupted stage may leave mixed latest templates at zero candidate traffic. A partial promotion may leave mixed old/new serving revisions. Successful pre-promotion retirement also leaves candidate images in zero-traffic latest templates. These states deliberately fail the single-manifest baseline check for a new routine update. Ordinary prepare/stage/promote is **not** a resume or reconciliation transport.

Use `inspect` to compare the saved pre-mutation baseline, fixed intent generations, candidate revisions and live traffic. Preserve the failed workflow/run identity and reconcile provider operations privately. Completing or restoring templates in these states requires a separately reviewed, bounded operation bound to the exact observed intents/live state. After possible new writes, any recovery image must preserve the new readers and parent-session revocation behavior. No automatic retry, latch deletion, generic rollback to `799b5ac`, or already-implemented roll-forward transport is claimed by this package.

## Verification before installation

The fixture tests cover real shared stage/promotion logic, the next baseline after a complete promotion, lost stage/traffic responses, immutable intents, exact staged-run provenance, pre-promotion retirement, post-promotion rollback denial, full CI profile separation, dispatcher envelope/pins, command restrictions, effective-permission diagnostics, provider subject isolation, additive setup and bounded build-grant renewal. They do not prove live IAM installation, image publication, authenticated browser journeys or deployment acceptance. The source package and its independent code reviews must complete before the new authority is considered installed.
