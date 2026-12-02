# December 2 DEV release status and continuation

## Updated checkpoint: five images verified; temporary reader cleanup pending

This checkpoint supersedes the inventory/access uncertainties in the linked earlier recovery record. That historical record preserves the original observation and failed receipts; it is not current proof of a continuing inventory blocker.

| Boundary | Verified current state |
| --- | --- |
| Protected controls | PR #288 merged as `1a6b7602a910ae86514f72c31cfcd507bd43602b`; its [TEST controller](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46917197252/job/143588379078) logged the DEV-only hold and skipped all nine downstream jobs. |
| Application successor | [PR #287](https://github.com/jzwyrzyk/family-game-factory/pull/287) merged as `4db5dbe5347089fab716d08341765c7e79b2ba12` at `2026-12-02T15:55:40Z`; exact parents `[1a6b7602a910ae86514f72c31cfcd507bd43602b, 50726f18dd2342f7c3cb19c68f21f65259a5609a]`, tree `1d9a3debf3ed8182079af04ab0074e6a58ed9cb6` matching S. First-main-push qualification passed: [Arcade 46920575640](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46920575640) and [Trusted family 46920575287](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46920575287), both attempt one and exact A. The unchanged verifier confirmed all six required contexts and four mandatory Trusted-family steps. |
| Application TEST hold | [Controller 46920685978, job 143600948322](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46920685978/job/143600948322) recorded `STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE` and skipped all nine downstream jobs. |
| Read-only runtime inspection | [Run 46917421776, job 143589204921](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46917421776/job/143589204921) succeeded at `2026-12-02T15:45:17.7478438Z`, using protected source `1a6b7602a910ae86514f72c31cfcd507bd43602b`, independent owner approval and keyless DEV identity. |
| Fresh serving identity | All four serving services have `configurationAndAccessVerified: true`, exact candidate revision `jems-dev-<component>-ddf96ff7c60dd5b7f`, and 100% traffic. Their digests match the verified `df96ff7c` build; service UIDs and runtime-configuration hashes match the sealed release. |
| Verified durable evidence | Manifest generation `1796164463981564`, SHA-256 `60dd5b7f0198568efb287fbba4a63e1195dcbce085b909ef16c401c2633c8307`; promotion receipt generation `1796166966264372`. Inspection returns `retryAuthorized: false`. |
| Private dispatcher | [Initiation run 46917378617](https://github.com/family-game-factory-lab/jems-release-dispatch-dev/actions/runs/46917378617) passed pinned preflight at `f10ea86163dc8418ed4ddc1bcc57eb33894bd30f`, submitted the public observation once and revoked its installation token. That preflight proves the selected global/update pins; it does not prove the four other phase pins or all-six migration readiness. |
| Bounded image authority | Owner-reported `DEV_IMAGE_RENEWAL_VERIFIED` receipt binds exact A, seven policy changes and reviewed plan `6e8986f22d438cfb23aaa0c7c25c95de5589c72b9b34447a47ae47782b6949b2`; expiry `2026-12-02T19:26:54Z` (2:26:54 p.m. Eastern). No independent Codex cloud-policy read is claimed. |
| Protected image build | [Private initiation 46932233716](https://github.com/family-game-factory-lab/jems-release-dispatch-dev/actions/runs/46932233716) verified the global/image pins and dispatched [public build 46932252408](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46932252408) once. Independent owner approval and keyless authentication passed. `DEV_IMAGES_VERIFIED` at `2026-12-02T17:34:43Z` binds all five images to exact A and the reviewed plan; the run succeeded at `17:34:49Z`. |
| Reader cleanup and runtime | Cleanup is prepared with app receipt generation `1796232695439910` and services generation `1796232883130621` but has not run. No new manifest, staging or promotion is established. |
| Broader acceptance | Stable-origin browser/source-bundle acceptance, sandbox execution, provider connectivity and actual-device behavior were not tested by this metadata operation. |

### Exact-source qualification evidence

The unchanged release verifier accepted the actual protected merge and first-push evidence for `4db5dbe5347089fab716d08341765c7e79b2ba12`, tree `1d9a3debf3ed8182079af04ab0074e6a58ed9cb6`. All fourteen Arcade suites and 153 retained commands returned zero, including 34 creation-art commands and the exact sketch-recovery/crayon-revision regressions. Trusted-family acceptance includes WebKit transactional recovery, Chromium/WebKit private entry, WebKit automatic artwork copies and parent/backup/privacy-request journeys. The earlier `969da4ea` first-main-push timeout remains a failed historical receipt; this independently qualified successor does not erase it.

| Verified artifact | Immutable identity |
| --- | --- |
| Arcade validation artifact `15630590156` | ZIP SHA-256 `2707a3531c4053462b9e4682661f7fcbb51202766e8fd9a127cd2eec9f0e7adf` |
| Creation-art artifact `15630230034` | ZIP SHA-256 `c887301f6874c89d1f4a3cb7237c3d309a553952956cb75bf52e48756d35b176` |
| Receipt-bound build identity | SHA-256 `e5a14f5b4a90ccad623a887d6c60f0dbfdef4ba391e9a66dbeaa1f0c247964cf` |

The two receipt archives were independently downloaded and digest verified. Their scope is `ci-fixtures-full-regression`; `derivedBundleValidated` and `productionAuthorized` remain false. This proves source qualification, not runtime image publication, provider access, deployment or actual-device acceptance.

### Reachability and the remaining application-authentication boundary

Google sign-in inside ChatGPT is unavailable to the owner and was not retried. It is not a prerequisite for the existing GitHub read-only or protected release path. Keep the managed `GCP` diagnostics profile unchanged; its denied DEV read remains a separate historical fact.

The subsequent published network configuration adds only the exact `jems-dev-app`, `jems-dev-gateway`, `jems-dev-preview` and `jems-dev-coach` service hosts at `300049441641.us-east5.run.app`. Instance specification 2 was observed current, restricted and enforced. One unauthenticated app request at `2026-12-02T17:23:28Z` (12:23:28 p.m. Eastern) returned an IAP-generated HTTP 302 Google-login redirect. This supersedes the earlier stable-host CONNECT denial; it proves transport reachability, not an authenticated application journey, frontend source or provider connection. It does not establish WebKit download access or a broader network grant.

No existing keyless machine acceptance route for stable DEV was found in exact A. The [DEV service/IAP verifier](../../scripts/deployment/dev_release.py) requires the sealed confirmed-adult member set, while the [application verifier](../../server/dev-access.ts) requires the matching signed IAP subject/email and service assertion audience. Deployment identities have no app-test authority. The separate `jems-jzw-nonprod` UAT identity, OAuth client and disconnected-preview harness do not authorize stable DEV access. The manifest's downstream IAP assertion audience is not proof of a programmatic OAuth-client configuration.

For acceptance under current security, an already allowlisted adult can use their normal external browser and disposable synthetic profiles, keeping cookies and credentials on that device. The [owner acceptance procedure](DEV-OWNER-ACCEPTANCE-2026-12-02.md) is prepared, not executed, and requires verified promotion of exact A before the application journeys. Record any later execution as owner-observed live evidence for the exercised devices and journeys. Durable autonomous acceptance requires a separately reviewed DEV machine-test identity, matching manifest/runtime admission and programmatic audience, isolated synthetic data and positive/negative permission checks. No such installation or authentication-policy change is part of this release. Operational metadata diagnostics do not provide app-login authority.

The owner used the existing administrator route outside ChatGPT for the bounded renewal. Post-build removal/readback of the two temporary registry readers still requires that existing trusted administrator session. Google authentication stays on the owner's machine and normal browser; no credential, code or token is transferred into chat. The separate cleanup handoff below is bound to the actual successful five-image build's run, plan and immutable receipt generations. Existing release identities deliberately lack the needed IAM-writing authority; an environment approval cannot create it.

[Private PR #2](https://github.com/family-game-factory-lab/jems-release-dispatch-dev/pull/2) at `30cc3e5f55ef1735e22d6a61f88827562d5972d9` passed 144 hosted offline contracts in [run 46905436592](https://github.com/family-game-factory-lab/jems-release-dispatch-dev/actions/runs/46905436592), including the existing 130 diagnostic boundaries and 14 fixed-job transport tests. The request validator checks immutable source/request/plan/archive bindings and real public-plan serialization; it returns `authorizesBuild: false`. It has no cloud client, writer or privileged executor. Its previous startup failure `46903299422` remains preserved, with no proved provider-side cause. The fixed build job, standing permissions, generalized qualification controller, consolidated release policy and diagnostic installation are still uninstalled and undemonstrated. No reduction in release approvals, administrative actions, duration or cost can be claimed yet.

### Preserved initial image plan

The credential-free [image-plan run 46923169659, job 143610316648](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46923169659/job/143610316648) passed on attempt one with operational source and application candidate both exact A. Artifact `15631361162` was independently downloaded and verified as ZIP SHA-256 `a15270d77a57800ddc65344d258c5257a336b35c37ed29b125907cb8d610eb05`; its complete plan matches recomputation from the exact source archives and recipes. Canonical plan digest: `3f3e2149ebbc9953fa68752df69ed4c2f3ea44467af1ceca245dc224f6e07212`. Created at `2026-12-02T16:11:12Z`, its review window expired at `2026-12-02T17:11:12Z` (12:11:12 p.m. Eastern). This historical plan remains retained and was superseded for the active build by the fresh plan below. The source-only operation renewed no cloud authority, submitted no build and changed no runtime.

### Owner renewal and fresh protected image build

The owner's terminal output supplied `DEV_IMAGE_RENEWAL_VERIFIED` for source/candidate A, seven policy changes, plan SHA-256 `6e8986f22d438cfb23aaa0c7c25c95de5589c72b9b34447a47ae47782b6949b2` and expiry `2026-12-02T19:26:54Z`. The wrapped output was reconstructed into its exact nine-field receipt and checked against the reviewed target/source/plan/window. Its sanitized evidence-record SHA-256 is `fcd1fa0ee73f0bceb7cb15801a519ac8cbea515fc4f3d270a3a48f992204a1f7`. This is owner-reported successful helper readback, not an independent Codex policy read or signed cloud attestation. `buildSubmitted` and `effectiveBuildAccessVerified` are explicitly false in that receipt. The two registry-reader memberships still need post-build cleanup.

Fresh [plan 46931555423, job 143641331522](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46931555423/job/143641331522) passed on attempt one for exact A. Artifact `15632773951`, ZIP SHA-256 `cc83f60088bb4bbdb818980c0d7829294e9cb8aebfe937c5f750843154db5a2e`, matches both the hosted log and complete recomputation from exact source archives/recipes. Canonical plan SHA-256 is `ebd3c156aa63f8952fafdcea4b4f810a19d78bd9de75282c18b3380143eaaaa8`; the plan-file SHA-256 is `9dabed17777119e7eafc689671a96f7aea32544e860ae95ab271bfa987bcf663`. Its one-hour window runs from `2026-12-02T17:06:45Z` to `18:06:45Z` (12:06:45–1:06:45 p.m. Eastern). Refreshing this image plan does not extend the independent IAM deadline.

[Private initiation 46932233716, job 143643790111](https://github.com/family-game-factory-lab/jems-release-dispatch-dev/actions/runs/46932233716/job/143643790111) passed at immutable private source `f10ea86163dc8418ed4ddc1bcc57eb33894bd30f`, verified the global and image phase pins through protected preflight, dispatched once at `2026-12-02T17:11:07Z`, and revoked its App token. This is execution evidence for those selected pins, not an all-six repository-variable readback. [Public build 46932252408](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46932252408) received the owner's independent approval in `jems-dev-runtime-images`, with administrator bypass disabled, and passed keyless authentication. The earlier running checkpoint is superseded by `DEV_IMAGES_VERIFIED` at `2026-12-02T17:34:43.3120387Z` (12:34:43 p.m. Eastern), followed by successful run completion at `17:34:49Z`.

The unchanged image verifier checked successful cloud builds, exact reviewed recipes, resolved source object generations and archive hashes, exact component image digests and immutable receipt writes. Both groups bind application/operational source A, submit run `46932252408` and plan `ebd3c156aa63f8952fafdcea4b4f810a19d78bd9de75282c18b3380143eaaaa8`:

| Group | Cloud Build ID | Immutable receipt generation | Reviewed source archive SHA-256 |
| --- | --- | --- | --- |
| App | `702c8154-caea-4749-8016-7633d7fc715e` | `1796232695439910` | `91eca029a9c8ef3e69cc33fb54917b6319f74ed096bb9fa0e13c256bb33b3c36` |
| Services | `6f3009d6-e2ae-4fd4-88bf-2e03be3db23b` | `1796232883130621` | `e067b887a561adfe25c30daa26663435166fd184a9f0ba54c7b104d7500fe16d` |

The receipt object names are `runtime-images/4db5dbe5347089fab716d08341765c7e79b2ba12/app/verified.json` and `runtime-images/4db5dbe5347089fab716d08341765c7e79b2ba12/services/verified.json`. Independent audit matched the source/workflow/main/actor/attempt, job `143643879395`, fresh-plan recipes and all result bindings. Raw private receipt bodies and Cloud Build provenance metadata were not separately downloaded; their successful verification and exact-generation readback are established by the unchanged protected verifier and its successful source-bound job.

All images are in `us-east5-docker.pkg.dev/jems-jzw-dev`. App, gateway, preview and coach use repository `jems-dev-images`; sandbox uses `jems-dev-sandbox`.

| Component | Verified image SHA-256 |
| --- | --- |
| app | `8ea110df41d757b1b76bd7b3696b847518e67d56b695959f6101ddb70ff0ca87` |
| gateway | `2f5643dc80035dc5d9817d7cb54cfbd5b06d1aca0203687d7ba59938c006e28f` |
| preview | `02341a47bc843ee813fa158a54c52aa06f8424bcb42afd58261e118ab24b6d83` |
| coach | `ea972b05f2e37f0cba3410f6edfa4dad89d8dbd012c7ba647d4902921ad5132b` |
| sandbox | `60910d2822f20073e84a3d8968d762f4f9bcacb3774312f409487e4e75070e5a` |

This proves publication and verification of the five exact-source images. Reader cleanup, a new sealed runtime manifest, staging, promotion and authenticated application acceptance remain pending. Reconcile any uncertain operation before further dispatch.

### Reviewed owner-terminal renewal handoff

The [bounded renewal script](../../scripts/ops/handoffs/dev-image-renewal-4db5dbe5.sh) has SHA-256 `c9ed19ba4f00a8b5a75c91f055402a1cc603721e8700f67d86a8c06b5d76e3e3`. Fetch it only from its exact reviewed public handoff commit and verify that digest before execution. The handoff draft stays unmerged through this release so protected main remains A. Publication of these bytes grants no cloud permission and executes no IAM operation.

Run it without arguments in the owner's existing trusted interactive terminal or external Cloud Shell. It checks the existing human Google account and GitHub owner, refuses managed credential selectors, impersonation and GitHub Actions, fetches exact A into a separate sparse checkout, and verifies the unchanged renewal/cleanup helper hashes. It prepares a three-hour renewal plan and requires the exact displayed plan digest before invoking the existing bounded apply. Empty approval exits without IAM changes. It preserves private plan/verification receipts and stops after verified renewal; it does not build, deploy, clean up readers, install permanent authority or enable a paid provider. Cleanup remains a separate exact-run operation after all five images verify. An uncertain apply requires readback before another attempt.

### Prepared owner-terminal reader cleanup

The [reader-cleanup handoff](../../scripts/ops/handoffs/dev-image-reader-cleanup-4db5dbe5.sh) has SHA-256 `68ab0ad0900c89a6de3feea4287a034ff2805c32733e137fafd796afaa3c7514`. It is prepared, not executed, and fixes exact A, submit run `46932252408`, reviewed build plan and both verified receipt generations above. Fetch only the exact reviewed public handoff commit and verify the checksum before execution. It uses the unchanged A helper, SHA-256 `5d479a85f5439753b79ef1fb45f8dd561651d3579b668ade3eb302f1eee228a3`.

The script checks the human owner session, managed credential/impersonation guards, clean exact-source checkout and helper hash immediately before both plan and apply. It displays the live plan, verifies its exact scope, prints the live approval digest on its own line, and requires the owner to type that full digest. The only permitted changes remove the image submitter's unconditional `roles/artifactregistry.reader` memberships from `jems-dev-images` and `jems-dev-sandbox`; all other principals and roles remain. Empty approval makes no change. The existing helper recomputes the plan, verifies policy etags and reads back both final policies. Private receipts are preserved, and an uncertain result stops without automatic retry. Publication or a typed approval alone does not prove successful cleanup.

After successful readback, share only the `DEV_IMAGE_READER_CLEANUP_VERIFIED` JSON receipt; keep other terminal output and private files local. That bounded receipt contains the fixed target, source/build/plan/generation bindings, repository names and removal count, not credentials.

### Continue from the verified state

1. Keep protected main at qualified application `4db5dbe5347089fab716d08341765c7e79b2ba12` while using the separate unmerged handoff. Its bootstrap verifies A as both application and operational source; publishing the handoff is not a release-source promotion. Preserve the first-push qualification, earlier failed receipts and DEV-only TEST hold.
2. Preserve successful build `46932252408`, all five immutable image digests and both receipt generations; do not duplicate its dispatch. Use the prepared exact-run owner handoff for live-plan review, exact-digest reader cleanup and readback. Preserve the independent IAM expiry and each phase's verified private pins.
3. After image and cleanup verification, seal the runtime manifest, stage all four services at zero traffic and promote through the existing independent approvals. Reinspect any uncertain mutation before retrying; this observation does not authorize replay or rollback.
4. Complete authenticated stable-origin synthetic acceptance. Keep physical-device audio/touch and household-art recovery separate. New paid-provider activation, spending or child-data permission needs its own applicable authorization.
5. After stable DEV verification, separately review and install permanent capabilities, qualify their positive/negative boundaries and demonstrate a representative release before claiming operational independence. TEST and PROD remain held.

## Evidence retained from the earlier checkpoint

The [initial recovery report](DEV-RELEASE-RECOVERY-2026-12-02.md) and [storage evidence](../evidence/README.md#december-2-protected-main-storage-interruption) retain their frozen source, historical failures and original scope. Their earlier unknown-inventory and embedded-login statements are superseded by the verified read-only inspection above. Source integration, fixture CI, cloud observation, deployed acceptance and paid-provider activation remain separate facts.
