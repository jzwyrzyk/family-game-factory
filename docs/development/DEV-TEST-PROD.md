# Jems DEV → TEST → PROD

**November 28 execution direction:** static DEV/TEST automation is operational. Add a persistent private adult-authorized live-AI DEV experience alongside disconnected PR previews, with separate DEV/TEST/production data, workers, credentials and spending allowances. Reuse the existing isolated DEV preparation without replaying its old backend over current source. The [coordinated package](../operations/RELEASE-EXECUTION-2026-11-28.md) records current receipts, costs, prerequisite gaps and the mandatory DEV acceptance → protected application integration → integrated TEST acceptance → exact-manifest production sequence. External invitations remain disabled.

The November 26 setup candidate separates the DEV and TEST static runtime identities,
adds a disabled, saved-plan provisioning handoff for `jems-jzw-nonprod`, and a
nonproduction-only $15 monthly alert budget. See [setup](SETUP.md). This first slice
shares its trusted control plane and aggregate nonproduction budget; it does not
claim independent hard dollar caps or a complete TEST backend. Direct managed Codex
identity qualification is not a prerequisite for these independent operations.


The private family beta candidate adds dedicated service definitions for authenticated hub and per-family origins, an independently protected household and an isolated preview. The existing static PR preview alone cannot exercise first-party invitation, IAP or callback routing. Its synthetic evidence, a deployed DEV/TEST receipt and real-device owner acceptance are recorded separately. [Private family activation](../family-beta/ACTIVATION.md) The manual family candidate lane reuses protected main, full CI receipts and the existing federated principal. It can verify prepared infrastructure or stage reviewed revisions at zero traffic on three named nonproduction services.

**Authority:** the owner's November 23, 2026 (America/New_York) assignment, “Jems — Automated DEV / TEST / PROD Architecture,” authorizes assessment and implementation through reviewed PRs. [The decision](../decisions/2026-11-23-dev-test-prod.md) records the method and supersession. This is the authoritative development and release contract; its requirements are not a claim of completed deployment.

**Implementation baseline:** main `28fe3311036f8ef9f3bfc623c522432499c08113`. The new environment tools are a disabled source foundation pending reviewed setup and deployed acceptance. [Delivery state](../../DELIVERY-STATE.md) records actual observations. [Setup](SETUP.md) identifies the additional authority required; [costs](COSTS.md) distinguishes estimates from spending approval.

[Local evidence and screenshots](evidence/README.md) validate the current narrow preview/browser foundation and preserve its incomplete acceptance scope.

## Operating method

ChatGPT supports product strategy, requirements, research and design. Codex implements, tests and integrates on isolated branches. GitHub Actions and narrowly scoped GCP identities operate infrastructure. The owner reviews interactive experiences and approves exact releases.

Use `main` as the integration baseline. Do not introduce permanent development or staging branches. Applicable application PRs receive independent private DEV URLs after eligible checks. New eligible commits update the same PR's URL. After approved integration and successful CI, the permanent TEST URL receives an eligible integrated candidate. Owner acceptance and complete TEST evidence precede an explicit production approval for that exact candidate. The existing production controller performs the compatibility-ordered transition and records deployment evidence.

Documentation-only changes do not need a preview or visual acceptance. A code change that affects appearance, interaction, games, navigation, voice or user workflows requires owner visual/interactive acceptance. Tests establish their measured behavior; they do not establish visual quality, enjoyment or learning efficacy.

Routine preview creation, updating, cleanup, deployment, verification, diagnostics and compatible rollback must run through GitHub Actions or existing authenticated integrations. **Routine Cloud Shell use is prohibited.** Investigate with available tools before asking the owner to perform an operation. Escalate only a material architectural decision, new spending, additional privileged access, changed security boundary or a genuine unresolved blocker. One-time Console/GitHub setup does not authorize a persistent administrative identity.

## Environment boundaries

| Environment | Website and purpose | Data, identity and inference |
| --- | --- | --- |
| DEV PR preview | One private Cloud Run origin per applicable PR; stable for that PR, visibly identified by PR and source | Separate nonproduction project; synthetic local profiles; ordinary preview build has disconnected remote AI. Deterministic provider fixtures and any live-provider lane must be explicitly identified. No production data, tokens or deployment role |
| Persistent DEV | Stable private adult-authorized live-AI workbench alongside PR previews | Separate DEV data, workers, identities and explicit retained allowances. Full experience acceptance includes the isolated synthetic private-family path and the [cross-feature proof inventory](DEV-EXPERIENCE-ACCEPTANCE.md); a household-only or provider-disabled deployment remains incomplete |
| TEST | One permanent, private, bookmarkable integration website | Isolated gateway, generated-game preview, private coach, Firestore, artifacts, worker identities and provider allowances; repeatable synthetic profiles. A static frontend alone does not satisfy TEST |
| PROD | Existing stable family application | Existing identities, family data, budgets, private worker and sandbox boundaries; only exact approved, verified releases |

Choose a separate nonproduction GCP project. Current server Firestore permissions operate at the project/default-database boundary; a collection prefix cannot establish production IAM isolation. A separate project makes the production prohibition enforceable without redesigning that storage contract.

Cloud Run's direct Identity-Aware Proxy (IAP) protects the `run.app` site without a load balancer. A separate origin for each PR also isolates localStorage, IndexedDB, service workers and the existing browser writer lock. A `/pr/123` path on the production origin is not an acceptable substitute. Test actual desktop, phone and tablet authentication; mobile viewport screenshots alone do not establish real-device access.

The application DEV website and the existing generated-game **preview** service have different purposes. The latter remains a distinct untrusted execution origin, behind its existing capability, sandbox and credential boundaries. Cloud Run candidate revisions, tags and canary traffic are release mechanisms, not the permanent TEST environment.

## Capability assessment and consolidation

| Existing work | Reuse and disposition |
| --- | --- |
| [PR106](https://github.com/jzwyrzyk/family-game-factory/pull/106), source `8734e9b2bd19756f2801365619376c2ce5697d9d` | Reuse disconnected packaging, separate-project/IAP analysis, signed identity and synthetic-grant concepts, bounded paid admission and private-worker separation. Its standalone shared-DEV architecture and manual setup method are superseded by this contract. Do not replay its old-base backend changes over current source |
| [PR101](https://github.com/jzwyrzyk/family-game-factory/pull/101) | Historical design already incorporated into PR106; retain its rationale and history |
| [PR45](https://github.com/jzwyrzyk/family-game-factory/pull/45) | Reuse exact published-source and bounded browser-verification concepts. Its competing release-controller proposal is superseded; use the merged controller |
| `scripts/deployment/regressions.py` | Keep all existing regression coverage and its eight independent shards. PR166 adds the durable-storage browser command: 41 commands across 26 suites; CI fixture success remains distinct from deployed UAT |
| `jems-service-images.yml`, `scripts/deployment/build.py` | Reuse immutable images, committed-source archives, separated build/publication credentials and signed provenance |
| `jems-cloud-run-release.yml`, `scripts/ops/release.py` | Reuse exact source/image/configuration/baseline validation, compatibility evidence, etag guards, stage → canary → promotion, retained revisions and traffic-only rollback |
| PR109/110/113/116 and PR143 | Preserve historical repair and cutover receipts. Former Cloud Shell transport is not the routine environment operating method |
| [PR152](https://github.com/jzwyrzyk/family-game-factory/pull/152) | Active Gateway cutover work at assessment time, separate from this implementation. Its acceptance hold remains effective |

This supersession is a design and implementation direction. It does not close PRs, merge their code or prove that their proposed infrastructure exists.

## PR preview trust model

A PR build executes untrusted application code on an isolated GitHub-hosted job with read-only repository access and no cloud identity or deployment secrets. The output is a bounded data archive. A trusted controller from protected `main` independently validates the originating repository, workflow, run, PR state, current PR head, successful required checks, artifact identity and contents before publication.

The privileged publisher must never execute a PR's scripts, Dockerfile, downloaded binary or package lifecycle hooks. A trusted static-server image consumes only validated frontend files. Archive traversal, links, duplicate names, unsupported file types and excessive file/total sizes fail closed. The deployer accepts immutable image identities and a separate nonproduction runtime account with no project roles. Production project IDs, service identities and origins are rejected. Ordinary PR workflows cannot exchange their own OIDC token for deployment credentials.

The build records exact source and frontend content identity, replaces browser configuration with a disconnected nonproduction configuration, and displays environment/PR/source. An identity marker is evidence about the served bundle, not independent build provenance. The trusted controller must bind it to the verified source/run/artifact envelope.

Use zero minimum instances, a bounded maximum per service, an approved maximum number of active previews and a default 72-hour retention window. Refresh expiry only for an eligible new deployment. Scheduled reconciliation checks closed PRs and expiry twice an hour (GitHub scheduling may be delayed); a manual cleanup dispatch is also available. Cleanup requires exact project, managed labels and PR/service identity, and cannot select TEST or production. Deletion does not erase files already cached by a tester's browser.

Evaluate preview applicability against the complete PR diff, and TEST against its last successful owned deployment. A documentation commit arriving during an application build must not cancel that build and strand the application change without a current eligible bundle. Documentation-only PRs skip packaging; documentation-only main advances skip it only when the prior deployed TEST application already covers the unchanged inputs. Missing deployment evidence fails safely toward producing a bundle, never toward assuming the application shipped. For an existing DEV preview, reverting all application changes also compares the deployed source so the reverted application replaces the old preview.

### Static TEST hold for the combined DEV release

The owner approved a one-release static TEST hold for [#226](https://github.com/jzwyrzyk/family-game-factory/pull/226), then explicitly retained the DEV-only scope while preparing its merged-source updater. The actual merge is `66daca7047b84ec1815d64519f85c922751087b9`, with protected `3da283d7` as first parent and the single hold commit `80bed548` (built directly on reviewed `a764ca52`) as second parent. The original merge-shape guard remains in place.

The continuation anchors to that exact merge. It verifies that current main descends from it and compares both complete recursive Git trees, including each file's mode, type and immutable blob identity. A descendant stays held only when every difference is within the controller's explicit operations/docs/test allowlist. Application source and assets, dependency manifests/locks, index/Vite configuration, Dockerfiles and build inputs have no exemption. The API's capped changed-file list cannot establish equality. Missing, malformed or truncated ancestry/tree evidence stops processing.

Both the original merge and eligible operations-only descendants report `STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE` before artifact retrieval; the same check rejects a previously staged candidate before traffic and applies on retries. This permits the approved DEV operations follow-up without publishing the unchanged combined application to static TEST. Outside the recovery extension below, a later change to application/build inputs follows the ordinary TEST process and can publish inherited #226 changes after its gates pass. The original hold is bounded to this application and does not disable TEST globally. [Runtime release and observed setup](../operations/DEV-RUNTIME-UPDATES.md)

**Prepared December 2 recovery extension; activation must be recorded separately.** The owner explicitly excluded TEST/PROD from the integrated DEV recovery assignment. The additive PR #287 controls therefore hold the entire main lineage descending from `969da4ea7a9128709310d57957e6140b952a8b15`: only the exact reviewed controls, reconstructed diagnostic application merge and allowed operations descendants are recognized; an unrelated or malformed later application change fails closed before TEST artifacts or traffic. This supersedes the original ordinary-TEST fall-through for that recovery lineage. It is not an authorization to disable unrelated TEST releases or change production. Resuming TEST for this lineage requires a separately authorized, reviewed policy successor after DEV acceptance, followed by the complete integrated TEST qualification and existing environment approvals. Do not remove the hold or alter the application merely to make ordinary classification succeed. [Exact recovery protocol](../operations/DEV-RUNTIME-UPDATES.md#protected-main-storage-qualification-recovery-in-pr-287).

### CI receipt compatibility with parallel Arcade validation

Environment contracts run once on the prospective PR merge and independently on applicable main pushes; feature-branch push duplication is removed without changing any contract, path rule or deployment trigger.

The preview controller accepts full Arcade fixture evidence through `scripts/environments/ci_evidence.py`. It does not require duplicate branch-push regressions. For DEV, the latest first-attempt successful PR run must publish `arcade-validation-<tested-merge-SHA>-1`; the receipt's actual checkout source is independently checked against GitHub's current prospective merge, exact base/head parents and Git tree. The merge tree must equal the preview candidate head tree. Otherwise rebase onto current main and rerun; an API run's `head_sha` is not proof that its job checked out that SHA.

The controller reads only fixed-repository GitHub metadata and a bounded JSON receipt ZIP, verifies its SHA-256, and requires every trusted manifest shard, command and stable aggregate to succeed on the expected GitHub-hosted runner. It compares the candidate's workflow, complete `scripts/ci/` subtree and package/lock files with protected main before trusting the receipt writer. Changes to that policy must be reviewed and integrated before a preview can rely on it. Missing installed policy, missing/expired/partial/cancelled evidence, an unrecognized event or source drift fails closed. The controller never executes the candidate's scripts or downloaded receipt. Existing current-head, archive, role-free-server, IAP and cloud identity checks remain independent.

For integrated TEST, only a complete receipt from the exact current-main source's first-attempt push or explicit manual full run is eligible. A successful narrowed main run that reused earlier application evidence cannot stand in for this fresh complete TEST qualification. The manual full path preserves a safe refresh when routine operational/documentation pushes omit gameplay. Reused CI evidence remains useful for release transitions under its separate policy; it does not establish a new deployed TEST observation.

This proof validates source-level fixture coverage, not byte equality with the disconnected preview. `jems-site-bundle` / `bundle.tgz` changes the banner, configuration and service worker and retains its own archive/content identity, provenance checks and deployed smoke. The existing sealed release manifest's eight production regression groups remain unchanged; never relabel the thirteen Arcade shard receipts into those eight groups. The parent-reporting browser gate remains separate. A later authenticated coverage adapter and complete TEST, provider and owner evidence are required before claiming production approval.

## Permanent TEST and complete experience

TEST must ultimately support Home/navigation, Ready to Play, My Creations, coaching, generation/modification, artwork, coding, Math/Language, parent/profile controls, rewards/progression, the adult workspace and safe saving/recovery. The initial static packaging and browser smoke cover only a subset and must retain that limitation in status.

The [persistent DEV port](DEV-WORKBENCH.md) reconciles PR106's separate backend and worker contracts with the current consolidated application. Qualify its exact source and deployment before activation. Preserve device enrollment, adult permits/tab proof, family/profile boundaries, model-keyless gateway, private coach credentials, generated-code sandboxing and authorization rechecks. Do not enable child processing by fabricating consent records for synthetic tests. Use authorized adult operators and explicitly synthetic profiles.

The TEST gateway currently needs one exact application origin; arbitrary PR origins must not share it by bypassing that check. Frontend-only PRs do not need independent backends. A future authorized full-stack PR lane must provide actual tenant/session isolation or its own reviewed backend scope before connecting live services.

Nonproduction data resets must target a dedicated synthetic namespace through an authenticated, audited operation. Fresh isolated browser contexts can reset local test data; they cannot substitute for a safe server-side reset. Never copy production family data, grants, signing keys, provider credentials or backups into TEST. Resetting fixtures must not refill the AI spending ledger or replay uncertain paid requests.

Real-provider acceptance requires a separate, explicit request/token/cost allowance, concurrency limit, expiration and server-enforced admission. Billing alerts alone are not hard spending limits. Ordinary deterministic tests cost no inference money. A skipped provider journey leaves live acceptance incomplete.

## Acceptance and release identity

| Lane | Required evidence | Limits |
| --- | --- | --- |
| DEV | Relevant source checks, targeted dependency tests, served identity, interactive preview, screenshots and affected-journey manual steps | Owner review is required for visible/interactive changes; no claim of full-stack acceptance from disconnected preview |
| TEST | Complete existing regressions, actual deployed browser journeys, configuration/artifact checks, recovery/profile isolation, authorized real-provider acceptance and owner evaluation | Record fixture versus real service execution, browser versus physical device, and measured coverage; missing journeys block readiness |
| PROD | Existing provenance/compatibility checks, staged/canary transition evidence, bounded actual-site smoke, health/error verification and recovery result | A deployment receipt or HTTP health response does not prove successful generation or saved-game recovery |

The new deployed browser runner reads the actual served environment identity before and after interaction and uses fresh synthetic browser contexts at desktop, tablet and phone dimensions. Its initial navigation/game smoke is deliberately incomplete for comprehensive TEST. It does not intercept requests to manufacture provider success. Preserve screenshots and per-journey evidence bound to source and manifest; exclude credentials, private prompts and family data.

Seal an immutable release manifest recording exact source, frontend archive/content digest, gateway/preview/coach image digests, worker/sandbox/trusted-runtime identities, applicable TEST and production configuration digests, successful CI and deployed UAT evidence. Present the included changes alongside that sealed identity in the owner directory and release review. Required fixture, live-provider and manual-acceptance scopes remain distinct. An approval binds the complete manifest digest and independently authenticated allowed owner identity. A PR label, merge, typed username or arbitrary success JSON does not establish approval.

Any relevant source, artifact, worker/runtime or configuration change invalidates approval. Reuse the tested frontend archive and immutable backend images wherever technically appropriate; separately bind environment-specific configuration. Do not rebuild an untracked production bundle and call it the tested artifact. A manifest validator is a gate primitive, not a deployed production integration or a substitute for fetching trusted GitHub approval/evidence records.

The operational candidate connects protected owner review to the original image publisher, Cloud Run intent and Pages workflows. The controller verifies the complete Arcade run, all eight Pages regression jobs, signed sandbox, authenticated TEST fixture and funded receipts, independently observed worker pins, production configuration and recovery tuple. It stages one service at a time and requires current canary diagnostics before promotion. It publishes the reviewed Pages archive after all three services reach their approved revisions. [Exact production approval and recovery](../operations/EXACT-MANIFEST-RELEASE.md)

## Recovery and status

The owner can bookmark [the environment directory](https://github.com/jzwyrzyk/family-game-factory/issues/156). Its current entries correctly show nonproduction setup pending; automation begins only after activation.

A failed verification stops further promotion. Traffic rollback may use an already retained, verified compatible baseline through the existing controller. A previous frontend may not understand newer saved data; automatic recovery must check reader/schema/runtime compatibility, in-flight jobs and artifact retention. If compatibility is unknown, halt for the documented recovery decision or roll forward; never restore bytes blindly or delete user work. The current source foundation does not yet automate the complete functional-verification/recovery sequence.

The [environment directory](https://github.com/jzwyrzyk/family-game-factory/issues/156) links to the [current household website](https://jzwyrzyk.github.io/family-game-factory/). On November 26 its release marker returned `aa56b60abe152e750f9f0b5e8949bdb44be53196`. The earlier arcade URL returned HTTP 404. DEV and TEST await authenticated deployment receipts.

The owner directory provides one bookmarked location containing active DEV links, TEST and PROD, human-readable included/pending developments, review actions and deployment receipts. The initial controller maintains sanitized GitHub issue/PR metadata from deployment evidence. This repository is public: the directory itself is not an authenticated site, while its DEV/TEST destinations require IAP. Do not publish secrets, family data, signed access URLs or restricted operational evidence there. If the inventory itself needs to be private, serve the same small directory behind TEST IAP instead of adding an administration platform. A generated directory is useful only once its links, statuses and destination authentication are observed working.

Every applicable PR should report its preview URL/status/source, implemented changes, affected journeys, test results, relevant before/after images, manual steps, known limitations and integration readiness. Automation should distinguish: under development → preview available → awaiting owner review → approved for integration → merged → deployed to TEST → automated UAT passed → awaiting production approval → deployment in progress → deployed and verified; failed/rolled-back states carry the failed receipt. Merged is never synonymous with live. A state advances only on evidence for the relevant exact identity.

## Completion evidence

The assignment remains incomplete until all rows below have actual linked evidence. Source tests, provisioning and merge receipts cannot substitute.

| Requirement | Evidence to record |
| --- | --- |
| Concurrent DEV | Two independent applicable PR URLs, authenticated access on desktop/phone/tablet, source identity and automatic eligible update on each |
| Lifecycle | PR close and retention expiry remove only the intended resources; missed-event reconciliation and artifact cleanup observed |
| Integrated TEST | Permanent URL, complete isolated stack, repeatable synthetic scenarios and safe reset; all listed product journeys observed |
| Automated acceptance | Comprehensive browser UAT against deployed TEST plus distinct authorized real-provider receipts and owner review |
| Exact promotion | Tested manifest and authenticated approval, unchanged artifacts/configuration binding, production controller evidence and bounded verified behavior |
| Recovery | Failed-verification stop and compatible automated recovery drill preserving stored user work |
| Security and owner experience | Denied production access from DEV/TEST identities, denied untrusted PR credential exchange, working IAP, directory and truthful statuses |
| Operations and doctrine | Every routine operation demonstrated without Cloud Shell; current source, setup, costs, workflow and documentation references agree |

Outstanding setup and full-stack integration must remain visible in the directory/PR. Do not clear a failed requirement by narrowing its label.

## Integrated TEST acceptance

The existing private environments workflow has protected-main TEST operations. `prepare-uat` reads serving Cloud Run revisions, checks the existing family route and build provenance, tests anonymous IAP denial, and hashes the protected household frontend against a fresh `build:family-beta`. The private Docker builder copies the same `tsconfig.json` used in the protected checkout. Omitting it changes bundled JavaScript and the index artifact identity. The frontend identity covers the served index transformation, its owner-session script and every eligible asset path. The phase returns the frontend artifact ID and its byte digest for the release manifest. `uat` exercises the enrolled family and synthetic household, a keyless private Coach conversation, two private worker runs, game play, Keep, backup, a narrowly scoped synthetic reset, restore and replay. `live-uat` runs the separately funded household trial. Each operation rechecks serving revisions before its protected workflow can succeed.

### Private configuration and sequence

Run setup from the existing private activation directory. Keep synthetic sessions and passphrases in the protected UAT environment. Use one enrolled artificial family, a grade-one-or-later synthetic profile with verified guardian consent for conversation and generation, and a backup grant for generated games. Configure the family UUID in the numeric private Secret Manager version consumed by the fixture gateway. The synthetic household has an independently permitted Adult device. No outside family or real artwork is needed.

1. Export Terraform `test_bindings` as raw JSON and the exact family release descriptor with its Cloud Build identities. Run the command below after recording the dedicated family UUID, enrolled profile UUID, Coach digest and signed sandbox publisher SHA in the private activation directory. Register the target as repository variable `JEMS_TEST_UAT_TARGET`, or set the identical value in both `jems-nonproduction` and `jems-nonproduction-uat`. The runner checks the target digest across jobs before sending authentication.
2. Register `JEMS_FAMILY_TEST_RELEASE` in the existing deployment environment. In protected `jems-nonproduction-uat`, set secret `JEMS_TEST_SYNTHETIC_DEVICES` from private JSON with `family`, `household` and, for a funded dispatch, `liveHousehold`. Each contains only `session` (the enrolled artificial device's current host-only `__Host-factory_session` value) and `passphrase`. The session needs at least 45 minutes remaining. Revoke or refresh through the normal trusted-device UI. The runner never requires a long-lived device rotation secret. Set `JEMS_TEST_WORKER_EVIDENCE_READ` to a private-repo-scoped read-only credential for Actions, metadata and contents on the dedicated TEST worker repository.
3. Run `prepare-uat` against the exact, successful protected-main push. From its frontend artifact read `frontendSha256`. Use the artifact's numeric GitHub ID for `manifest.frontend.artifactId`. From the separate serving artifact read `testBackends` and the current serving configuration hash. The approved production-registry backend references must carry identical OCI digests. This preparation requires no funded trial and spends no provider allowance.
4. For immediate independent fixture qualification before any funded setup, use the observed fixture hash directly as the provisional manifest's `configuration.testSha256`, register that source-matched manifest as `JEMS_TEST_UAT_MANIFEST`, and dispatch `family_beta=qualify-fixture`. The `integrated-test-fixture-RUN_ID-ATTEMPT` artifact records the full no-spend journeys, two private worker runs and recovery without a production acceptance label. Retain its run ID.
5. To bind both configurations, obtain the exact existing fixture revisions and separately reviewed funded revisions, including the dedicated Coach. Zero-traffic ready revisions are sufficient for comparison. The funded revisions, IAM grants, secret versions, live pricing and allowance require spending and infrastructure approval before their creation. Register protected deployment variable `JEMS_TEST_COMPARISON_REVISIONS` as `{"fixture":{...},"live":{...}}`, with actual revision names under `gateway`, `household`, `preview` and `coach` in each. Dispatch `prepare-uat` again. Download `test-configurations.json` from the serving artifact. Its keys are `fixture` and `live`, with each SHA calculated from actual immutable revision specs, current TEST directory and image digests. Set that file as protected UAT variable `JEMS_TEST_REVIEWED_CONFIGURATIONS`; its SHA-256 over the exact file bytes is `manifest.configuration.testSha256`. This step avoids a circular dependency on the future funded receipt.
6. Set the complete candidate manifest as `JEMS_TEST_UAT_MANIFEST` in the protected UAT environment. Pending evidence may be null. With the reviewed fixture revisions serving 100%, dispatch `uat`. To reuse the earlier qualifying run, set `JEMS_TEST_PRIOR_FIXTURE_RUN` to its numeric ID. The same protected source rechecks actual serving revisions and frontend bytes, successful prior protected workflow jobs and the exact GitHub artifact digest. It compares source, frontend identity, TEST configuration, worker, sandbox and recovery proof before binding that evidence to the finalized manifest. With the variable empty the job exercises the journeys again. The result must include fourteen passing journeys, the exact release identity, four recovery hashes and both private execution archive digests. The worker metadata must establish successful protected TEST workflow runs, exact source/tree and tag, signed sandbox, matching provisioner and runtime, isolated network, zero VM credentials and completed cleanup. A held or absent private receipt blocks release.
7. Only after separate spending approval, bind the gateway private `testTrial` record and worker funding record, a fresh isolated total allowance and the approved funded TEST revision tuple. Protected `JEMS_TEST_TRIAL_AUTHORIZATION` contains `sourceSha`, `workerSha`, `policySha256`, `adultProfileId`, `startsAt`, `expiresAt`, `limitMicrousd` and `approvalId`. Compact sorted-key UTF-8 JSON produces the same authorization hash in the gateway, private worker and Terraform `funded_trial`. The owner approves current provider availability, pricing, access and expiry. Only the dedicated funded Adult device can use this scope. Dispatch `live-uat` while the authorized revisions serve. Its cumulative lineage plus Coach allowance cannot exceed 5,000,000 micro-USD. The test drives ordinary input, play, replay, Keep, revision and Coach. A measured repair must appear in the server's stage ledger. An unobserved repair or ambiguous provider response preserves the hold; review the private evidence before authorizing any additional spending.
8. Stop by pausing paid gateway/worker execution and withdrawing the dedicated TEST allowance via its existing controller. Return to the pinned zero-spend configuration and recorded TEST traffic tuple under its reviewed rollback. Preserve reservations and job, Coach, backup and reset records. A failed run never creates passing UAT evidence. On a lost reset response the runner attempts additive restore with the captured checksum; the same authenticated family can recover from its recorded generated-recovery index. The final production controller separately verifies immutable passing TEST receipts and exact owner approval.

```sh
python3 scripts/environments/test_target.py compose --release family-release.json --bindings test-bindings.json \
  --coach-image "$TEST_COACH_IMAGE" --family "$SYNTHETIC_FAMILY_ID" --profile "$SYNTHETIC_PROFILE_ID" \
  --signer "$SANDBOX_PUBLISHER_SHA" --out test-target.json
gh variable set JEMS_TEST_UAT_TARGET --repo jzwyrzyk/family-game-factory < test-target.json
gh workflow run jems-environments.yml --ref main -f family_stage=test -f family_beta=prepare-uat -f family_source="$REVIEWED_SOURCE"
```

Use the same dispatch command with `family_beta=uat` for isolated fixture acceptance and, under its own spending authorization, `family_beta=live-uat`. Download the exact run and attempt before populating the release manifest. Artifact names are `integrated-test-{frontend,serving,uat,live}-RUN_ID-ATTEMPT`. UAT and live each contain `receipt.json`. The production verifier requires the entire workflow and final serving readback to succeed. CI records synthetic inputs, content-free hashes and usage counts. Private browser sessions, bearer tokens, game code, model responses and private artwork stay out of evidence artifacts.
