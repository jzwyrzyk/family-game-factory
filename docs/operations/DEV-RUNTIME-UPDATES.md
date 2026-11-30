# Protected private DEV image updates

**DEV updater installed, November 30, 2026.** The administrator verified the persistent updater and all six dispatcher pins. The last runtime readback identified `799b5ac`. The integrated Arcade run stopped the first build window at a storage-preview scene pagination failure. The owner authorized an exact application repair with regression coverage and a DEV-only release. Build access, image publication, traffic promotion and signed-in acceptance remain separate operations. The stable DEV address is `https://jems-dev-app-300049441641.us-east5.run.app`. [Baseline runtime readback](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46367965488) · [Integrated CI failure](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46494758394/job/142117229275)

The [workflow](../../.github/workflows/jems-dev-runtime-update.yml) executes only protected-main operations code. It uses the existing `jems-dev-release@jems-jzw-dev.iam.gserviceaccount.com` account to stage images without traffic, then promote the recorded revisions in a separately approved run. It constructs a new private manifest by changing only `sourceSha` and the five image digests in the exact previous private manifest. The sandbox digest is verified alongside the four service images; this workflow does not create a sandbox worker.

Runtime configuration, numeric secret versions, adult access, worker identity, budget, provider approval flags and disabled generation remain fixed. This image lane does not enable Family Beta hosting/copies, coach generation, narration, speech or paid providers. A new application image can change application data formats and authorization behavior; unchanged Cloud Run configuration does not prove data compatibility.

## Source and CI gates

The original delivery source is the merged [PR #226](https://github.com/jzwyrzyk/family-game-factory/pull/226) commit `66daca7047b84ec1815d64519f85c922751087b9`, tree `618f8df34f95f05e87750a74603d839d5b1e3e89`. Its parents are protected base `3da283d718b851e18cbc1dc661c76140d0e8617c` and reviewed head `80bed548da9d92b6df5747685c2e96afe9488b79`; the head and merge trees are identical. This includes the [DEV sign-in repair #260](https://github.com/jzwyrzyk/family-game-factory/pull/260) alongside the drawing, parent, family-readiness and artwork-preservation source. It preserves the approved artwork and the earlier tablet-fixture correction. The earlier `e5e8b99` [Arcade failure](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46375146737) remains a failed fixture run on its original source.

For #226 the candidate gate accepts its exact open draft head or its verified merged-release commit. Both routes bind the fixed PR number, repository identities and branches, then reread the PR and current protected operations source. The merged route additionally requires closed/merged status, exact `[recorded base, head]` merge parents, identical head/merge trees, and ancestry under current protected main. The old feature head or any unrelated main ancestor cannot substitute for the recorded merge. Candidate bytes are fetched by their full immutable SHA, without executing their code or workflows on the privileged Actions runner.

Merged qualification uses the existing shared [full CI verifier](../../scripts/environments/ci_evidence.py) with `kind=release`: the candidate must be current main or its ancestor, its CI-policy projection must equal current protected main, and a complete first-attempt main-branch push or manual receipt must bind that exact candidate. Required checks retain authenticated provenance; every required job, suite, expanded command and artifact digest remains mandatory. PR-only, reused, selected-job, earlier-source or rerun evidence cannot qualify the merge. The verifier rechecks live main, and the updater repeats the candidate identity check after CI. The fixed-repository API transport admits only a comparison of two full SHA values for this ancestry check.

[Arcade run 46427994572](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46427994572) passed on attempt one for the exact `66daca7` main push. Its digest-verified artifact `15385146895` binds tree `618f8df` and all 14 suites / 153 successful commands; its ZIP SHA-256 is `97784eb555393c3efe27e2b7a55e8cedefe677ede38f3ee23fb4d702d9c4fbc7`. An independent read-only replay of the installed release verifier accepted that receipt. No duplicate manual run is required while this exact evidence and current-policy equality remain valid. The approved image receipts must separately verify the same source archive, Cloud Build recipe, immutable image digests and actual build provenance.

The merged DEV application has two successful `Documentation references` checks. GitHub ran the [original main push](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46427994490/job/141879893449) before the [weekly documentation review](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46441156654/job/141926224627). The standard verifier selects the newest matching check and rejects a scheduled event. At protected main `1b16647` this stopped the DEV updater before any deployment, even though the full Arcade run succeeded.

For merged `66daca7`, the DEV updater requires both recorded documentation checks. It reads the complete history for that check name on the candidate and verifies both check IDs, Actions app, jobs, parent runs, repository identities, source SHA, workflow path, main branch, first attempts, events and successful conclusions. Missing or additional checks, changed identities and reruns stop qualification. The five other required contexts use their usual verifier, and the full release receipt must still pass. The pair is fixed in protected source. Routine operators supply no new input.

The draft route retains the fixed [runtime CI profile](../../scripts/deployment/reviewed-dev-runtime-policy.json), including its historical `2079be2` source/tree, policy/blob/command pins and exact companion-resolution contract. It still requires a complete current PR receipt and, where its prospective tree differs, a separate later exact-head manual receipt. Only a dirty PR matching that protected profile may retain its exact reviewed baseline `63eb6e9`; ordinary clean PRs and companion parents must bind current main. The former [companion #262](https://github.com/jzwyrzyk/family-game-factory/pull/262) is closed as superseded validation evidence. Neither its receipt nor the old draft profile qualifies merged `66daca7`. The existing static profile for #223 and both profile files remain unchanged; no workflow input can choose a profile path or bypass policy equality.

The owner's DEV-only hold also covers operations-only descendants of exact merge `66daca7`. The static controller verifies ancestry and compares complete immutable Git trees, including file modes, against that anchor. Only its explicit reviewed operations/docs/test paths may differ; application files, package/lock files, Vite/index inputs and Docker/build inputs remain outside that allowance. The check runs before artifact retrieval and again before staged traffic. Unknown ancestry or incomplete trees stop the controller. A later application/build-input change follows ordinary TEST policy; the [environment contract](../development/DEV-TEST-PROD.md#static-test-hold-for-the-combined-dev-release) records this bounded continuation.

The owner extended the hold to the reviewed scene-shelf repair in [PR #267](https://github.com/jzwyrzyk/family-game-factory/pull/267). Prepare the hold on protected main before merging the application. The static controller binds the repository ID and name, both branches, the immutable app-only history from the #266 operations merge, the recorded PR merge parents and identical head and merge trees. Synchronize the application branch by merging the installed protected base into its final reviewed head once. Every app-only checkpoint must have its exact single predecessor. A direct or synchronized merge of an earlier checkpoint is ineligible for DEV and stops before TEST traffic. From that protected base, only the pinned blobs and regular-file modes of `src/creation/ui.ts`, `tests/storage-creation-ui.cjs` and `docs/creation-studio/README.md` can change, along with the registry reconciliation below.

For `docs/context/registry.json`, preserve the protected document and copy only the reviewed `sourceDigest`, `reviewedAt`, `reviewOutcome` and `reviewReason` for the `creation` and `validation` areas from the immutable application head. Those two areas must still match their original base before reconciliation. The verifier authenticates the registry blobs, computes the expected merged blob and checks the entire integrated tree. Conflicting registry reviews require a fresh review. The normal documentation and release CI gates still run on the integrated commit.

The static controller holds the verified #267 merge and later descendants with the same application bytes and only the existing allowed operational changes. Matching application bytes with stale or incomplete GitHub merge evidence stop the controller before artifacts or traffic. An unrelated source or build-input change remains subject to ordinary TEST policy. Only the exact repaired merge can qualify as the repaired DEV image source.

The reviewed application head for #267 is `8030b6960404666a410acf68f2bb07bcc025a287`. Its preceding application commits are `2e997fab9a5af779356cacb8f9db423f66daee1c` and `24cc6e1d9fb6ca5a1d8d74ddf9221ce96e1f12d2`, on protected base `eb1e917b9421434b923caefc89ca7961cdc4e6cf`. Set `APP_SOURCE` to the verified protected merge of #267 and `OPS_SOURCE` to the current protected main. The original repair branch head is evidence for verifying the merge. Only the verified application merge is eligible for the repaired release.

For #267 the image plan, image build, bounded permission renewal and runtime update require first-attempt protected main-push evidence. Each of the six required latest checks must belong to its expected Actions workflow on the merged application. The Arcade push must produce the complete, unexpired, digest-verified full regression receipt for that commit and tree. The repaired release also requires the first main push of the trusted-device workflow to run and pass its WebKit transactional storage and complete recovery step. The verifier checks the workflow ID, exact job and run, successful step and observed times. A skipped step leaves the release ineligible. Each billable image group rechecks eligibility before reserving its build. Prepare, stage and promote repeat the source and full-CI checks. The release account rechecks source identity before each revision or traffic change. Initial-runtime creation remains tied to #226.

Every phase requires current protected main, the first workflow attempt, the fixed workflow path, the fixed repository/owner identity, the allocated DEV App bot as both actor and triggering actor, and the owner's approval of environment `jems-dev-runtime-update`. `inspect` and pre-promotion `rollback` retain the main/actor/owner gates but can observe or retire already sealed evidence after the candidate PR head moves. They cannot update a runtime image or send traffic to an old revision.

## Approved authority and observed installation

On November 30 the owner explicitly approved the exact updater environment, DEV trust/evidence additions, private dispatcher source and six pins, and a build-access renewal of no more than four hours followed by reader cleanup. At about 16:42 UTC, environment `jems-dev-runtime-update` (ID `28989906079`) passed a fresh readback: sole reviewer `jzwyrzyk` (`356692244`), `prevent_self_review=true`, `can_admins_bypass=false`, selected branch `main` only (one branch, zero tags), and the two exact bot variables below. No environment secret was added.

The administrator received `DEV_UPDATE_SETUP_VERIFIED` from the exact remaining plan `100dfae96f54f8255ef77e8e3f9e8a312b358ffb3f7015a16867b110aea166b4`. The protected installer verified its cloud readback with zero runtime mutations. Afterward the private `DEV_UPDATE_DISPATCH_APPROVED_SHA` passed readback at `f10ea86163dc8418ed4ddc1bcc57eb33894bd30f`, the same reviewed private commit as the existing five pins. Routine release operations use those installed controls. The bounded image-build renewal and removal of the two temporary registry readers still use the reviewed administrator helpers until a separately reviewed durable build mechanism is installed.

The [setup helper](../../scripts/ops/dev_runtime_update_setup.py) defaults to a read-only live delta plan. The approved persistent scope is:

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

### One-time installation record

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

`OPS_SOURCE` must be the installed protected-main commit and `DEV_UPDATE_ENV_ID=28989906079` the observed environment ID. Read the live plan and its exact `planSha256`; the approved scope above is not a substitute for that observation. If the live delta matches the already approved additions, run the same command with `--approve-plan-sha256 "$REVIEWED_SETUP_SHA256"`. A changed or broader delta stops for review. Preserve the readback result. A setup result does not claim effective workflow credentials, successful application release or authenticated acceptance.

After protected source integration, render `ops/release-initiation/dev-initiate.yml.template` at the reviewed public helper source and SHA-256, integrate it through the existing private dispatcher PR, and verify the private commit bytes. Migrate the existing phase pins `DEV_API_DISPATCH_APPROVED_SHA`, `DEV_FOUNDATION_DISPATCH_APPROVED_SHA`, `DEV_IMAGE_DISPATCH_APPROVED_SHA` and `DEV_CREATE_DISPATCH_APPROVED_SHA` first; set global `DISPATCHER_APPROVED_SHA` last, with no dispatch during migration. These five existing pins may migrate before cloud updater installation. Leave the sixth, `DEV_UPDATE_DISPATCH_APPROVED_SHA`, absent until the new environment and cloud setup readbacks pass. The missing update pin stops before App-key loading. The App token still dispatches one fixed request and is revoked in cleanup. An uncertain dispatch requires run-history correlation before any new request.

## Fresh image authority is a separate prerequisite

The previous image-submit window expired, and the image submitter's two registry-reader memberships were separately removed after its verified builds. Runtime update trust does not renew those capabilities. A new candidate needs new verified image receipts before `prepare` can succeed.

The [bounded renewal helper](../../scripts/ops/dev_image_access_renewal.py) requires the already installed keyless submit/build accounts, exact custom roles, private buckets, provider and owner gate. It cannot create missing accounts, roles or providers. It recognizes only contract-exact predecessor bindings whose explicit expiry has passed, removes only the image submitter or exact image environment subject from those bindings, preserves any unrelated members and audit configuration, and restores the same scope for a new window greater than one hour and no more than four hours. It rejects a different still-active window, a wider predecessor condition, or an unreviewed role. The two existing registry-reader memberships are restored without conditions because repository IAM does not support the requested conditional bindings; the exact federation grant and submit privileges remain time limited.

```sh
python3 scripts/ops/dev_image_access_renewal.py \
  --source "$OPS_SOURCE" \
  --candidate "$APP_SOURCE" \
  --expires-at "$BUILD_WINDOW_UTC"
```

Choose an exact UTC timestamp in `YYYY-MM-DDTHH:MM:SSZ` format within the approved window. The default prints the current policy fingerprints including etags, expired memberships to remove and grants to add. It performs no writes. After reviewing that live plan against the already approved scope, repeat with `--approve-plan-sha256 "$REVIEWED_BUILD_ACCESS_SHA256"`. Any changed policy or etag invalidates the reviewed digest. The helper rechecks main, candidate, provider, policy snapshots and exact post-write scope. A partial setup failure is not automatically retried; inspect and review a fresh delta. Effective build acceptance is proved by the existing source/identity/build workflow, not by the renewal result alone.

Then use the existing `jems-dev-runtime-images.yml` owner-started `plan` and the private dispatcher's `build-dev-images` operation. Bind the exact current candidate, successful first-attempt plan run, plan hash and one-hour plan validity window. Review the owner's protected build approval. A successful run must emit verified receipt generations for both app and services. Source upload, build, image publication and its immutable intents retain the existing no-blind-retry rules; a retry is allowed only through the previously implemented exact terminal-failure services-only route.

After both verified image receipts exist, run the existing [image-reader cleanup](../../scripts/ops/dev_image_reader_cleanup.py) in read-only mode with the exact candidate, submission run(s), build-plan hash(es) and image receipt generations. Review and apply its returned digest to remove only the two temporary image submitter registry-reader memberships. The release account's preexisting registry readers remain in place. All other build-window grants expire automatically; the next renewal can retire their exact expired predecessor memberships. The image build role remains a time-limited DEV build capability with the named builder, not an IAM policy tied to one source SHA; candidate and recipe enforcement remains in protected code and owner approval.

## Routine prepare, stage and promote

Every private dispatcher request uses `operation=update-dev-runtime`, `source=$OPS_SOURCE`, and a `runtime_update` JSON envelope. Leave the older operation-specific inputs empty. For the first `prepare`, the envelope has this exact shape, inserting the verified application merge and two observed image generations:

```json
{
  "operation": "prepare",
  "request": {
    "candidate": "REPLACE_WITH_VERIFIED_APPLICATION_MERGE_SHA",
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

## Authenticated acceptance on the stable DEV origin

1. Use the established DEV hostname and a permitted adult account. Complete Google's sign-in through the browser. Verify the workshop loads and the existing trusted-device session reaches the gateway. For the connected device, the read-only coach and narration status endpoints should both return HTTP 200 with `available: false`. Record the source, date and outcomes. Keep credentials, response payloads and household identifiers private.
2. Use **Switch player** to select a child. In **Menu → My Art**, clear any search and select **All my art**. Kept pictures, archived pictures, unfinished drawings and Creative Studio's **My scenes** are separate. Use **Library tools → Show archived art** to include archived pictures. On a known kept picture, select its card and use **Picture & storage tools → Download original picture**. Compare pre- and post-promotion originals locally on the same browser profile and origin. If an original could not be identified before promotion, record that the historical comparison is unavailable. A synthetic migration check can establish separate cross-version evidence.
3. Test the drawing workflow on a fresh scratch item. From **My Art → Draw here**, make a mark, wait for **Saved on this device**, close and reload. Reopen the scratch through **Open unfinished drawings**, verify the mark, save and reopen it from the shelf. Switch profiles and verify the scratch remains visible only to its owner. Leave existing family work intact.
4. Open **Menu → For parents**, unlock existing family controls, check Family, Learning & play, Privacy & data and Account & devices, then lock the parent area. If testing the separate **Private parent session**, verify the adult banner and that choosing a child ends the session. Keep provider approvals disabled. Record local recovery and parent-session outcomes separately from any cloud backup or restore.

## Operator access for future sessions

Start from the installed private dispatcher and the existing GitHub connection. Read protected main, the qualified application merge, the six private approval pins, protected environment policy and current run history before initiating a phase. A new session can correlate the public bot run, inspect the successful job's sanitized receipt, and continue with its verified generations. An uncertain dispatch requires reconciliation with the existing run and any immutable intent. Only the named human reviewer approves waiting deployments.

The runtime updater is installed. The image-build lane still requires the bounded administrator renewal and two-reader cleanup documented above. The private diagnostic reader and durable builder remain proposals until their independent permission, cost and live acceptance readbacks are recorded. The DEV project was observed as standalone with the PAM API disabled. The proposed organization-backed PAM release process did not qualify on that project. Review the private operational-access proposal for the diagnostic preflight and alternatives before changing any standing authority.

## Recovery and rollback compatibility

The combined source changes persisted parent-session revocation semantics and art-backup formats. Older gateway code ignores the new `parentVersion`, so reverting after a parent lock can make an otherwise revoked, unexpired management cookie usable again. The older strict art-bundle parser also rejects the new always-present `activeRigId`; masks, polygons, picture transforms and draft tombstones add further reader compatibility requirements. Image-only changes cannot attest that an earlier source is safe after new writes.

The protected lane therefore forbids rollback after **any** `promote-intent.json`, including an attempted or partial promotion. The nested shared legacy stage receipt still uses `rollbackSupported` to describe configuration compatibility. The wrapper's `rollbackAfterPromotionAllowed=false` and explicit `recoveryPolicy` are authoritative for this lane; that legacy field is not a data or session-compatibility approval.

A lost or interrupted stage may leave mixed latest templates at zero candidate traffic. A partial promotion may leave mixed old/new serving revisions. Successful pre-promotion retirement also leaves candidate images in zero-traffic latest templates. These states deliberately fail the single-manifest baseline check for a new routine update. Ordinary prepare/stage/promote is **not** a resume or reconciliation transport.

Use `inspect` to compare the saved pre-mutation baseline, fixed intent generations, candidate revisions and live traffic. Preserve the failed workflow/run identity and reconcile provider operations privately. Completing or restoring templates in these states requires a separately reviewed, bounded operation bound to the exact observed intents/live state. After possible new writes, any recovery image must preserve the new readers and parent-session revocation behavior. No automatic retry, latch deletion, generic rollback to `799b5ac`, or already-implemented roll-forward transport is claimed by this package.

## Verification coverage

The fixture tests cover real shared stage/promotion logic, the next baseline after a complete promotion, lost stage/traffic responses, immutable intents, exact staged-run provenance, pre-promotion retirement, post-promotion rollback denial, draft and merged CI separation, immutable merge identity/ancestry and final rereads, strict compare transport, and the bounded static TEST continuation before artifacts or traffic. Existing dispatcher, permission, provider-isolation and renewal regressions remain required. These tests do not prove live IAM installation, image publication, authenticated browser journeys or deployment acceptance. Source review, the installed GitHub environment, cloud readback and application acceptance remain separate evidence.
