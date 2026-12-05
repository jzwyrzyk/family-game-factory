# Complete DEV experience and evidence gaps

The owner's December 2 direction is to repair the missed experience requirements
and prevent deployment success from being reported as a fully functioning DEV.
This clarifies the existing [product intent](../../PRODUCT-DOCTRINE.md) and
[persistent live-AI DEV requirement](DEV-WORKBENCH.md); it does not authorize
external invitations, change privacy permissions or replace protected release
controls.

## One inventory, distinct kinds of proof

[The executable catalogue](../../scripts/environments/dev-experience.json)
contains 22 required DEV journeys across the household and private-family
surfaces, plus two separately scoped external-family release groups. It links
each journey to its existing implementation/acceptance contract. It is a compact
cross-feature index, not a replacement for the detailed
[36 family production cases](../family-beta/PRODUCTION-ACCEPTANCE.md).

The household route, private-family route, disconnected PR preview and real
device are different evidence scopes. A full DEV experience review must cover
the household and privately configured synthetic-family paths. Missing family
hosting is an open scope requirement, not an instruction to manufacture guardian
consent or redirect a household API to a production family.

| Required distinction | What cannot close it |
| --- | --- |
| Real coach review → Studio Build → play → explicit Keep → reopen | Separate successful coach and direct job/keep API calls |
| Generation, chat, dictation and hosted narration | Funding only chat/read-aloud, or checking HTTP health/configuration flags |
| Pre-K/K supervised AI creation | Early grade selectors and local activities without the server guidance grant |
| Natural audible speech and microphone/cancellation on supported devices | A simulated voice, a viewport screenshot, or Linux browser-engine tests alone |
| Every task/dialog/loading/failure/fullscreen exit and return | A manifest that only registers page IDs |
| Exact originals used in an online generated game | Local scenes, saved art plans, or review-mode sample gameplay |
| Verified native and derivative artwork copies on Safari | A compatibility diagnostic that truthfully reports `unsupported` and preserves local bytes |
| Fresh-device recovery of the promised domains | Local autosave, a downloaded recovery file, or an artwork-only recovery point |
| Source-unavailable independent recovery and safe rollback after new writes | Recovery while the source is still available or pre-write rollback only |
| Repeatable protected operations and current runtime availability | A source-prepared controller, deployed images, or an expired allowance |

Existing local art preservation, parent controls, reports, exact revision pins,
and learning evidence must be retained. An unverified operating journey is not
evidence that its implementation is absent.

## Permanent DEV operational access

DEV completion requires a release through the installed keyless build path and a separately qualified read-only diagnostics path. Routine operation must work without renewing administrator privileges. The standing privilege scope and costs need owner approval. Each release retains its protected reviews.

The authenticated journey collector accepts an original operations run with `--operations-run`. It verifies the enrolled producer, the original receipt, its freshness and independently observed serving release. Keep detailed access and spending evidence private. The operations result accompanies the existing journey inventory. A verified operations receipt leaves every other outstanding proof visible.

## Run and interpret the audit

```sh
python3 scripts/environments/dev_experience.py --check-catalog
python3 scripts/environments/dev_experience.py --markdown
```

The first command validates catalogue structure and source references. Its zero
exit establishes only that check. The second lists missing proof and exits 2.
The [read-only workflow](../../.github/workflows/jems-dev-experience-audit.yml)
runs on relevant PR/main changes, tests the rejection rules, publishes the full
gap table in the job summary, and retains JSON/Markdown audit artifacts. It has
no deployment credential or provider call. Its successful job means the audit
executed, **not** that the listed journeys passed. No live acceptance evidence
is attached by this source-check workflow.

For a concrete release review, the optional `--identity FILE --evidence FILE`
inputs let the same checker identify missing, stale, mismatched, skipped,
unsupported or failed declarations. `--include-external` also includes the two
external-family release groups. The formats are deliberately bounded and reject
unknown fields, duplicate proof records and non-first-attempt references.
Sensitive manifests, identities, receipts, family data and private recordings
must not be committed to the public repository.

The sanitized current identity has these exact fields:

| Field | Required source |
| --- | --- |
| `sourceSha` | Full application commit observed serving |
| `frontendSha256` | Actual served frontend content inventory |
| `deploymentManifestSha256` | Existing immutable DEV manifest fingerprint; binds images, worker, sandbox, numeric secret versions, IAP and budget/configuration |
| `householdConfigurationSha256` | Canonical actual serving readback, including revisions, numeric secret references and capability configuration |
| `familyReleaseIdentitySha256` | Complete independently observed private-family source/frontend/backends/worker/configuration tuple; `null` keeps that surface unqualified |
| `workerSha`, `sandboxSha256` | Actual isolated worker and signed sandbox identities |
| `allowanceExpiresAt` | Reviewed paid allowance expiry in UTC Unix milliseconds; must still be current |

The checker hashes this complete identity. Each candidate proof record contains
`requirement`, `proof`, `result`, `releaseIdentitySha256`, `observedAt` and
`receipt` (`runId`, `runAttempt`, `artifactId`, `archiveSha256`). Proof kinds are
the catalogue's declared categories. Current capability observations expire
after five minutes for this audit; durable journey observations remain bound to
the exact tuple. Any tuple change, including configuration or allowance renewal,
invalidates old declarations. Later reuse needs independently reviewed evidence
rebinding; the checker does not silently carry it forward.

## Public declaration review

This tool verifies shape, declared coverage, equality and time limits. It does
**not** authenticate an artifact or establish that its declared proof kind is
true. Relabelling fixture evidence as live cannot grant acceptance: even a
complete all-success submission returns
`EVIDENCE_REPORTED_NOT_AUTHENTICATED`, exits 3, and always retains
`functionalAcceptanceVerified:false`, `authorizesMutation:false` and the
`authenticated-receipt-adapter-required` blocker. Malformed input exits 1.
`reportedCoverageComplete` is only a statement about the submitted declarations.
Do not consume it as readiness, approval or permission.

The protected operator reader below verifies the existing workshop producer and
collects current service observations. Full-product acceptance requires
independently installed producers for the outstanding proof types. The public
declaration audit has no access to these credentials.

Incremental image deployments may succeed while the full experience remains
incomplete. The existing image-only DEV mutator, protected controller pins,
TEST/PROD holds and paid-admission controls retain their current authorities.
Do not remove a disabled flag, loosen exact-original validation or expand a
young child's permissions just to make the audit appear complete.

## Persistent DEV drawing observation

The [workshop probe](../../tests/environments/persistent-dev-art.cjs) exercises
the deployed household application with a short-lived IAP credential. The
private machine workflow uses its separately authorized static-only service
account. An explicitly listed adult can run the human-operated observation.
It starts a fresh synthetic Chromium context, dismisses the menu with Escape
and checks focus return. It makes a drawing, reloads before Keep, resumes its
editable draft and checks the exact stored bytes, owner and drawing identity.
It then exercises explicit Keep, exits to My Games, reloads and reopens the
same original. The drawing interaction uses only browser storage. Machine-mode boundary checks call the session-status endpoint separately.
The probe retains only step names, times, source and entry fingerprints.

Use the established `JEMS_UAT_BASE_URL`, `JEMS_UAT_ALLOWED_ORIGIN`,
`JEMS_UAT_SOURCE_SHA` and short-lived `JEMS_UAT_IAP_TOKEN` bindings from the
authorized private observer. Select the exact native persistent DEV application
origin and independently observed deployed source. Run the command with a new
private receipt path. It exits nonzero on a failed observation.

```sh
node tests/environments/persistent-dev-art.cjs "$PRIVATE_RECEIPT_DIRECTORY/workshop.json"
```

Before and after the interaction, authenticated reads validate the DEV
safety markers, clean build metadata, connected configuration and bytes of the
served shell and its JavaScript and CSS entries. Anonymous metadata reads must
be denied. The identity covers those specific files. Full frontend inventory,
worker and service configuration, paid calls, other revisions, real devices
and the remaining catalogue observations require their respective evidence.
The ordinary UI review job runs the same interactions against its built local
candidate without IAP or provider access.

The [protected receipt reader](../../scripts/environments/dev_workshop_evidence.py)
accepts a run ID from an untrusted submitter. The private controller supplies
its independently installed repository ID, complete producer commit, workflow,
job and probe step, a fresh application SHA and serving fingerprint, its
authenticated Actions transport and its own clock. It checks the successful
first attempt on the exact producer, the hosted job and executed step, the
observation interval, the unique unexpired artifact and its downloaded ZIP
bytes. The artifact name is `dev-workshop-RUN_ID-1` and its sole member is
`workshop.json`. The reader verifies every required step and rechecks run and
artifact metadata. A verified return covers five workshop checks. It retains
`functionalAcceptanceVerified:false` and `authorizesMutation:false`.

The machine-operated path uses a separate optional static-workshop principal.
An independently approved private controller can mint a short-lived IAP ID
token for the named DEV service account. In machine mode the same probe also
checks the serving marker and requires the app to return its adult-access
denial for the authorized machine's session-status GET both before and after
the workshop. The machine credential never enters Chromium's process
environment. Human trusted-device sessions, parenting, provider calls and
paid acceptance retain the ordinary adult and consent controls.

The optional private manifest field `iap.workshopReader` contains the
observed machine subject and its exact dedicated service-account email. Only
the DEV app config receives it. Runtime IAM readback checks the additional
IAP member only on the app. An ordinary image-only transition rejects a
reader-identity change. Installing the private controller, configuring the
identity and obtaining a live receipt have separate operational evidence. The reader must run from independently pinned
source with an approved dependency closure. The public source audit never
imports a candidate runner into a privileged job or accepts a local receipt as
proof of live operation.

## Collect authenticated observations against persistent DEV

The [operator reader](../../scripts/environments/dev_journey_evidence.py) runs
from separately reviewed, immutable source in an authorized private operator
context. It takes an independently pinned manifest. An evidence submitter can
identify a workshop run by ID. The reader accepts no submitted receipt, journey
rating, device label or destination URL.

```sh
python3 scripts/environments/dev_journey_evidence.py --manifest "$PRIVATE_REVIEWED_MANIFEST" --read-worker --workshop-run "$RUN_ID"
```

| Protected input | Purpose |
| --- | --- |
| `JEMS_DEV_APPROVED_MANIFEST_SHA256` | Independently retained manifest digest |
| Existing Cloud Run and IAP metadata read access | Verify all four DEV services, serving revisions, images, runtime settings, numeric secret references, IAM and 100% traffic |
| `JEMS_UAT_IAP_TOKEN` | Read protected static entry and verify anonymous denial |
| Optional `JEMS_DEV_TRUSTED_SESSION` | Existing synthetic designer’s `factory_session` value under an approved human IAP identity. Omit for the static-only observer |
| Optional `--read-worker` | Use existing private worker metadata and contents-read access to check repository and owner IDs, protected main, lightweight execution tag and reviewed commit |
| Optional `--workshop-run` | Use existing private Actions-read access. Install `REPOSITORY`, `REPOSITORY_ID`, `CONTROLLER_SHA`, `WORKFLOW`, `JOB` and `STEP` under the common `JEMS_DEV_WORKSHOP_` prefix from independent producer review |

The reader repeats service, entry and selected worker checks after collection.
It recomputes the producer’s entry fingerprint from actual DEV metadata, HTML
and JavaScript/CSS entry bytes. Split traffic, a changed revision or entry,
an absent worker tag, fixture provider mode, foreign artifact or stale
readiness window rejects collection. The machine workshop must have observed
its API denial. Its five steps attach only to the corresponding navigation
and drawing observations with the retained ZIP and member digests.

With a separately authorized synthetic session, four GETs read the deployed
status contracts for conversation (`model`), generation (`READY`), dictation
(`private`) and hosted read-aloud (`natural`). The reader retains unavailable
outcomes, including `ALLOWANCE_REQUIRED`, and checks every positive result
against the reviewed capability configuration and allowance expiry. These GET
handlers may attach a short-lived synthetic test grant, reconcile existing
expired receipts and check provider readiness under normal application policy.
The reader sends no generation, conversation, recording or narration request.

The output names each observed and missing release field. The entry fingerprint
covers a subset of the served frontend. Full content inventory, signed sandbox
execution identity and the distinct private-family tuple require independent
readback. The catalogue identifies the remaining requirement and proof kind in
each of the 41 DEV cells. Provider settlement, source-unavailable restoration,
human coaching quality and physical-device operation require measurements from
those actual operating surfaces.

The ordinary collector exits 2 with its bounded observations. Failed collection
exits 1. A workshop or partial collection carries `functionalAcceptanceVerified:false`
and `authorizesMutation:false`. The public PR workflow runs offline regression
tests. Live access and evidence stay in the private operator context.

### Interrupted Keep and an older artwork revision on household DEV

The version 2 hosted Chromium workshop extends the original five drawing checks. In its disposable synthetic profile it edits a kept native drawing. A separate same-origin tab holds a native read transaction on the image store. The probe observes the application queue its real image write, reloads the foreground document, then releases the lock. Through the ordinary recovery chooser it finishes that interrupted Keep. It compares the actual edited PNG with the acknowledged editable draft, verifies both immutable image records and the parent’s ID and original byte digest, and reopens the older version after another reload. The private receipt carries fixed step names and timestamps. Original pixels and device identifiers stay in the disposable browser.

For `original-art-drafts-and-keep` on `household-dev`, collect an original `--readiness-run` first and then a distinct `--workshop-run` from the same enrolled private repository and controller. Run the collector with both IDs while the five-minute readiness observation remains current. It checks the original native artifacts and step times. The workshop must begin after the independently observed serving configuration and finish before the collector rechecks its four service generations, present traffic and entry bytes. The machine observation must include both API denial checks. That sequence establishes only the `deployed-ui` cell. An earlier five-step workshop still contributes its bounded observations. The iPad/Safari and physical Android cells each require an independent observation on the corresponding device.

## Attended Android drawing workshop

An approved operator can run the drawing journey on a dedicated physical Android tablet using its existing synthetic DEV Chrome session. The producer checks a USB-connected, allowlisted retail tablet with verified boot, stock Chrome, native screen size and density, touch capability, the exact persistent DEV origin and an active trusted Jems session. The version 2 probe checks the active profile against its independently enrolled digest and requires an empty drawing shelf. The operator taps once to draw. After draft recovery, Keep and reopen, the operator taps a different part of the saved drawing to edit it. A second tab holds a native read transaction while the app queues its Keep. The probe reloads, recovers that edit through the chooser and compares the reopened pixels to the acknowledged draft PNG. It verifies the earlier original, both owners and the revision’s source ID and byte digest, then turns a third copy. After reload it decodes the new PNG and checks its dimensions and each pixel against an independent clockwise turn of the original. It verifies the copy’s parent ID and byte digest and checks that both prior versions survived. The private result contains the source, entry fingerprints, Android API level, Chrome version and completed steps. Credentials, drawing bytes, stroke coordinates, personal identifiers and screenshots stay out of the receipt. A successful version 2 run leaves three synthetic pictures in the disposable profile. [Physical probe](../../tests/environments/persistent-dev-android.cjs)

1. **Enroll the instrument.** Use a dedicated USB-connected Android tablet and an approved private runner with Node 22, npm and Android platform-tools on PATH. The existing device must allow USB debugging from this host. Open one stock Chrome tab for the actual persistent household DEV origin, signed into IAP and Jems by the adult using the established trusted-device process. Use a disposable synthetic profile and an empty drawing shelf. Prepare a different empty synthetic profile for another run. The operator stays with the tablet and makes both requested taps on the drawing paper.
2. **Install the private producer.** Review and install the workflow template in the private release-dispatch repository at `.github/workflows/dev-android-workshop.yml`. The job verifies both source commits and uses the private repository’s local receipt action with its locked artifact SDK. Include the matching private retention implementation in its independently reviewed commit. Keep a clean, private, disposable runner workspace. Limit its dedicated runner group `jems-dev-attended-device` to the approved private main workflow. Give the enrolled host the label `jems-dev-android-tablet`. Independently record its numeric runner and group IDs. Bind the locally observed tablet USB serial's SHA-256 (serial without trailing newline) as the private `DEV_ANDROID_DEVICE_SHA256` secret. Independently enroll the SHA-256 of the synthetic Jems profile ID (UTF-8, no trailing newline) as `DEV_ANDROID_SYNTHETIC_PROFILE_SHA256`. The probe compares this locally before editing and checks the resulting drawings’ owners. The receipt omits both identifiers and digests. Replace `INSTALL_REVIEWED_PUBLIC_PROBE_SHA` in the private workflow with the independently reviewed immutable public probe commit. Set `DEV_ANDROID_PROBE_SHA` to that same commit and `DEV_ANDROID_CONTROLLER_SHA` to the installed private main commit. Hosting, the device and its accounts require separate access approval. Leave the producer uninstalled if any of these bindings is unavailable. [Private workflow template](../../scripts/environments/templates/dev-android-workshop.yml)
3. **Observe the release.** The authorized owner dispatches the private main workflow with the actual deployed 40-character DEV application SHA. A fresh first-attempt run reads the source and fingerprint before and after exercising the UI. The script writes a bounded report only on success. A skipped, failed, expired or rerun job supplies no positive observation. For a local hardware rehearsal the same executable accepts a new private output path, `JEMS_ANDROID_SOURCE_SHA`, `JEMS_ANDROID_PROBE_SHA` (the reviewed checkout), `JEMS_ANDROID_DEVICE_SHA256` and `JEMS_ANDROID_PROFILE_SHA256` (the enrolled synthetic profile). Its output stays outside authenticated intake.
4. **Read the receipt.** In the existing private evidence reader, set `JEMS_DEV_ANDROID_CONTROLLER_SHA`, `JEMS_DEV_ANDROID_PROBE_SHA`, `JEMS_DEV_ANDROID_RUNNER_ID` and `JEMS_DEV_ANDROID_RUNNER_GROUP_ID` from independent installation readback. Add `--android-run ORIGINAL_RUN_ID` to `dev_journey_evidence.py` with the existing protected manifest, IAP, Cloud Run and GitHub Actions read access. The reader rechecks the actual private workflow/actor, runner, job, timing, ZIP/member digests and live application entry. A version 1 Android receipt contributes partial drawing and navigation observations. For the version 2 physical Android `original-art-drafts-and-keep` cell, first collect an independently enrolled `--readiness-run`, then the distinct `--android-run` from the same private controller. The whole tablet journey must fall between readiness’ initial observation and the collector’s independent current serving check within five minutes. A tablet run outside that pairing gives bounded observations only. Menu dismissal/focus covers part of the separate navigation cell. The drawing, dictation and reading evaluations on other devices, the remaining safe-exit coverage and separate private-family journeys retain their own requirements. [Hardware receipt reader](../../scripts/environments/dev_android_evidence.py)

Of the 41 DEV proof cells, 15 explicitly require physical devices. Six cover Android tablets and six cover iPad Safari: navigation, dictation, read-aloud, early practice, original drawing and native family artwork copying. Three cover physical desktop navigation, dictation and read-aloud. The five private-family requirements use existing guardian consent, private family entry, supported backup/copy state and, where applicable, a separately enrolled device or independent restore source. The coaching-quality cell also requires an independent human observation. Source-only runs and disposable-browser rehearsals leave these live proofs outstanding.

## Findings on the preceding main release

At audited main `4db5dbe5347089fab716d08341765c7e79b2ba12`:

- [Funding draft #258](https://github.com/jzwyrzyk/family-game-factory/pull/258)
  prepares only chat/narration allowance and explicitly holds generation and
  dictation. It is not full capability activation.
- Household DEV configuration does not provide the private-family continuity,
  independent recovery or early parent-guided creation surface.
- Native WebKit artwork admission is unresolved. Its diagnostic can pass while
  reporting unsupported copying; the observed native raster also differs from
  trusted Chromium replay. A PNG parser-only change cannot close that result.
- Selected My Art remains blocked from ordinary online game generation pending
  the reviewed delivery and capture-isolation path.
- Full connected Studio, real-device voice/navigation, new-device restoration,
  representative capacity and installed repeatable release automation retain
  their actual operating evidence gates.

The original #290 source corrections addressed a narrower pair of reproducible
defects: parent help retries a failed save-first exit when the adult explicitly
tries again, and the early-grade experiment shelf explains availability and
offers guarded Make a scene. Their regression evidence retains its original scope. The current application, worker and controller candidates are tracked together in [delivery state](../../DELIVERY-STATE.md).

## Authenticate current household readiness

The operator can close the `household-dev / current-paid-capabilities / current-readiness` cell for one release. The producer must observe the four available modes in a real trusted synthetic session and find its retained, current-month, full-synthetic allowance for the exact approved manifest. The reader checks the four modes and the retained allowance again. The result expires at the earliest of five minutes from the first status read, the allowance deadline and UTC month end. A new source, revision, worker configuration or allowance invalidates it. Conversation quality, funded jobs, actual microphone or audible output, physical devices, parent supervision and private-family journeys each require their own evidence.

Install the reviewed workflow under its exact name in the protected private dispatcher. Restrict the runner group `jems-dev-household-acceptance` to that workflow on protected main. Independently bind the dedicated runner and group IDs, the reviewed private controller commit, the immutable public probe commit, the approved serving manifest and worker configuration digests, and the protected finance producer pins. Pin the public probe both in the private controller source and in its protected settings. The runner requires vetted installations of Python, Git, GitHub CLI, Google Cloud CLI, OpenSSL and crane with access to read the DEV registry. Use a dedicated previously authorized adult synthetic session. Installation and access to this producer are separate from the static workshop and the Android tablet. The public PR workflow runs offline tests. [Private workflow template](../../scripts/environments/templates/dev-household-readiness.yml)

On the private runner, the authorized operator supplies its existing Google and GitHub read identities, plus a private `/run/jems-dev-acceptance/` directory containing the reviewed `manifest.json`, original `app-verified.json` and `services-verified.json` build receipts, a current `iap-token` and `synthetic-session`, and the sanitized provider-readback journal as `finance-readback.json`. Keep these inputs outside the checkout. The observer needs the serving revisions and IAM readbacks, original build and registry reads, the signed sandbox statement and Google's public verifier key, the fixed private DEV worker's repository/environment settings and public Actions read access for the protected financial inspection. It uses GETs on the protected app and reuses the installed receipt, source and permission checks. The private workflow accepts no dispatch input. It fetches the reviewed public Git source without credentials and runs the private dispatcher’s first-party artifact action. Before uploading, its retention validator checks the exact sanitized schema, including every status, timestamp and immutable reference.

The existing protected `provider-readback` operation obtains the fixed finance inspector's dated monthly allowance, budget window and counters. Its owner-approved hosted step emits an immutable generation and SHA-256 for the sanitized journal. The custodian hands off the original journal bytes privately. The observer and reviewer each authenticate the original successful public run, native owner review, selected provider job and the exact reference printed during its execution step. They compare the original bytes with that digest and verify the source, manifest, inspected monthly allocation and lifetime totals. The live four-capability reads establish current admission. The observer needs neither a database role nor access to private journal storage. The protected `DEV_READINESS_FINANCE_PINS` is the JSON object with the reviewed private operator SHA, public controller SHA and approved packet generation/SHA-256 under `operator`, `controller` and `packet`. [Finance inspection intake](../../scripts/environments/dev_readiness_funding.py)

The observer verifies original Cloud Build recipes, Git source archives, output digests and all four serving revision identities. It obtains the actual app image filesystem from that immutable registry digest, enumerates the bounded `/app/site` files and measures each served response. It includes DEV's dynamically transformed HTML, config, banner and service worker. It checks the private worker's protected main, execution tag and effective repository/environment settings, and verifies the DSSE signature on the matching sandbox image and original build using the Google-hosted worker's fixed verification key. A missing signed statement keeps the proof open. [Cloud Build provenance verification](https://docs.cloud.google.com/build/docs/securing-builds/generate-validate-build-provenance)

Dispatch the installed private workflow once. The independent reviewer needs a current authorized session, the separately protected manifest and worker-config digests and the `JEMS_DEV_READINESS_CONTROLLER_SHA`, `JEMS_DEV_READINESS_PROBE_SHA`, `JEMS_DEV_READINESS_RUNNER_ID` and `JEMS_DEV_READINESS_RUNNER_GROUP_ID` bindings. Set `JEMS_DEV_READINESS_FINANCE_PINS` from that protected finance selection and `JEMS_DEV_READINESS_FINANCE_RECEIPT` to the custodian's journal. Supply only the original readiness run ID as the submitted evidence selector.

```sh
python3 scripts/environments/dev_journey_evidence.py --manifest "$PRIVATE_REVIEWED_MANIFEST" --readiness-run "$RUN_ID"
```

The reader checks the private repository, controller, owner, runner, successful probe step, first attempt, observation interval and original GitHub ZIP and member digests. It compares the typed report with its fresh release, worker, allowance and capability observations, then repeats its reads. `verifiedProofs` identifies the exact cell, receipt, release digest and expiry. `verifiedJourneys` lists a journey only after all of its catalogue cells close. The other 40 cells remain in `outstandingProofs`. The household tuple can carry a null private-family identity. Global DEV qualification still requires the independent private-family tuple and its outstanding journeys. The private operator retains evidence. This command grants no release or mutation authority. [Readiness receipt verification](../../scripts/environments/dev_readiness_evidence.py)

### Attended household Studio

Standalone UI review runs the controlled `tests/environments/attended-dev-studio-browser.cjs` rehearsal after the application build and Chromium installation. The environment-contract job can run on its own with Node.

The optional `attend_studio` input on the private household readiness workflow observes an adult working with an enrolled synthetic profile. The ordinary readiness run continues to collect the four service responses. Install the independently reviewed private retention action and public probe together. The attended step requires the promoted application and protected worker SHAs in `DEV_STUDIO_APPROVED_SOURCE_SHA` and `DEV_STUDIO_APPROVED_WORKER_SHA`, the independent synthetic profile ID digest in `DEV_STUDIO_SYNTHETIC_PROFILE_SHA256`, and the same funded manifest, original build receipts, current worker configuration and enrolled runner as readiness.

On that runner, the authorized operator opens a dedicated Chromium profile containing the approved synthetic trusted session. Restrict remote debugging to loopback, protect the matching browser WebSocket URL in `/run/jems-dev-acceptance/studio-cdp-url`, and open a single direct DEV tab. Start at the empty conversation in a new idea. A service worker controlling that tab prevents the serving-byte comparison. The observer matches the current profile and enrolled session, checks the mounted entry assets against the protected serving fingerprint, and only then announces that it is armed.

1. Type a synthetic idea and use Send. Continue the discussion for at least two connected replies until Build is enabled and the observer reports readiness.
2. Choose Build once, wait for Ready, then choose Play. Start the generated game and use its controls. Choose Keep after the observer reports gameplay.
3. Return Home, reload the library, and reopen the same saved card. Start the reopened game and use a control again. The observer compares each original turn's author, saved words, displayed paragraphs and position in the conversation using a disposable key held in memory. It also verifies the same acknowledged game revision played before and after the reload.

All interactions belong to the operator. If a request or outcome is uncertain, inspect the existing job and its receipts. Each observation accepts a single acknowledged Build and Keep. The observer emits fixed stages, a turn count and times, and the protected process correlates the opaque job with the first-attempt worker run, isolated test and cleanup. The retained file contains release and worker fingerprints and the job digest. It contains no transcript, audio, browser credential or preview grant.

Use `dev_journey_evidence.py --studio-run RUN --readiness-run FRESH_RUN` with the existing private manifest and enrolled runner pins. A long attended run can outlive the original five-minute status observation. In that case use a fresh ordinary readiness run, without repeating the Studio actions. A verified attended receipt contributes only the `live-studio-ui` cell of `child-led-create-to-keep`. Independent coaching quality, voice, artwork, other releases and other journeys require their own evidence. The browser rehearsal uses the built Studio, synthetic gateway replies and the generated game renderer. Its fixture exercises no paid service.
