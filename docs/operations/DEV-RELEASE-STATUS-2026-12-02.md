# December 2 DEV release status and continuation

## Updated checkpoint: GitHub observation works without embedded Google login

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
| Broader acceptance | Stable-origin browser/source-bundle acceptance, sandbox execution, provider connectivity and actual-device behavior were not tested by this metadata operation. |

### Exact-source qualification evidence

The unchanged release verifier accepted the actual protected merge and first-push evidence for `4db5dbe5347089fab716d08341765c7e79b2ba12`, tree `1d9a3debf3ed8182079af04ab0074e6a58ed9cb6`. All fourteen Arcade suites and 153 retained commands returned zero, including 34 creation-art commands and the exact sketch-recovery/crayon-revision regressions. Trusted-family acceptance includes WebKit transactional recovery, Chromium/WebKit private entry, WebKit automatic artwork copies and parent/backup/privacy-request journeys. The earlier `969da4ea` first-main-push timeout remains a failed historical receipt; this independently qualified successor does not erase it.

| Verified artifact | Immutable identity |
| --- | --- |
| Arcade validation artifact `15630590156` | ZIP SHA-256 `2707a3531c4053462b9e4682661f7fcbb51202766e8fd9a127cd2eec9f0e7adf` |
| Creation-art artifact `15630230034` | ZIP SHA-256 `c887301f6874c89d1f4a3cb7237c3d309a553952956cb75bf52e48756d35b176` |
| Receipt-bound build identity | SHA-256 `e5a14f5b4a90ccad623a887d6c60f0dbfdef4ba391e9a66dbeaa1f0c247964cf` |

The two receipt archives were independently downloaded and digest verified. Their scope is `ci-fixtures-full-regression`; `derivedBundleValidated` and `productionAuthorized` remain false. This proves source qualification, not runtime image publication, provider access, deployment or actual-device acceptance.

The Google sign-in inside ChatGPT is unavailable to the owner. Do not repeat that login request or make it a prerequisite for the existing GitHub read-only path. Keep the managed `GCP` diagnostics profile unchanged; its denied DEV read remains a separate fact. The rejected local stable-origin/WebKit network additions likewise do not block protected GitHub inventory. They still block authenticated stable-origin browser acceptance from this workspace. The published network configuration remains unchanged; denied endpoints were not retried and no access was expanded.

Current image publication still requires bounded build-access renewal and post-build removal/readback of the two temporary registry readers. Use the owner's existing authorized DEV administrator CLI session on a trusted machine outside ChatGPT. Any Google authentication remains on that machine and its normal browser; no credential, code or token is transferred into chat. External Cloud Shell is an exceptional fallback if no suitable local session is available. Before execution, bind the final qualified application and protected operational source, review the live renewal plan and exact digest, and preserve the greater-than-one-hour/no-more-than-four-hour window. Fill cleanup's run, plan and image generations only from the actual successful five-image build. Existing release identities deliberately lack the needed IAM-writing authority; an environment approval cannot create it.

[Private PR #2](https://github.com/family-game-factory-lab/jems-release-dispatch-dev/pull/2) at `30cc3e5f55ef1735e22d6a61f88827562d5972d9` passed 144 hosted offline contracts in [run 46905436592](https://github.com/family-game-factory-lab/jems-release-dispatch-dev/actions/runs/46905436592), including the existing 130 diagnostic boundaries and 14 fixed-job transport tests. The request validator checks immutable source/request/plan/archive bindings and real public-plan serialization; it returns `authorizesBuild: false`. It has no cloud client, writer or privileged executor. Its previous startup failure `46903299422` remains preserved, with no proved provider-side cause. The fixed build job, standing permissions, generalized qualification controller, consolidated release policy and diagnostic installation are still uninstalled and undemonstrated. No reduction in release approvals, administrative actions, duration or cost can be claimed yet.

### Exact-source image plan prepared

The credential-free [image-plan run 46923169659, job 143610316648](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46923169659/job/143610316648) passed on attempt one with operational source and application candidate both exact A. Artifact `15631361162` was independently downloaded and verified as ZIP SHA-256 `a15270d77a57800ddc65344d258c5257a336b35c37ed29b125907cb8d610eb05`; its complete plan matches recomputation from the exact source archives and recipes. Canonical plan digest: `3f3e2149ebbc9953fa68752df69ed4c2f3ea44467af1ceca245dc224f6e07212`. Created at `2026-12-02T16:11:12Z`, it must be reviewed by `2026-12-02T17:11:12Z` (12:11:12 p.m. Eastern). Expiry requires a fresh plan through the existing path. This source-only operation renewed no cloud authority, submitted no build and changed no runtime.

### Reviewed owner-terminal renewal handoff

The [bounded renewal script](../../scripts/ops/handoffs/dev-image-renewal-4db5dbe5.sh) has SHA-256 `c9ed19ba4f00a8b5a75c91f055402a1cc603721e8700f67d86a8c06b5d76e3e3`. Fetch it only from its exact reviewed public handoff commit and verify that digest before execution. The handoff draft stays unmerged through this release so protected main remains A. Publication of these bytes grants no cloud permission and executes no IAM operation.

Run it without arguments in the owner's existing trusted interactive terminal or external Cloud Shell. It checks the existing human Google account and GitHub owner, refuses managed credential selectors, impersonation and GitHub Actions, fetches exact A into a separate sparse checkout, and verifies the unchanged renewal/cleanup helper hashes. It prepares a three-hour renewal plan and requires the exact displayed plan digest before invoking the existing bounded apply. Empty approval exits without IAM changes. It preserves private plan/verification receipts and stops after verified renewal; it does not build, deploy, clean up readers, install permanent authority or enable a paid provider. Cleanup remains a separate exact-run operation after all five images verify. An uncertain apply requires readback before another attempt.

### Continue from the verified state

1. Keep protected main at qualified application `4db5dbe5347089fab716d08341765c7e79b2ba12` while using the separate unmerged handoff. Its bootstrap verifies A as both application and operational source; publishing the handoff is not a release-source promotion. Preserve the first-push qualification, earlier failed receipts and DEV-only TEST hold.
2. Prepare the existing protected image plan for that qualified release. Use the existing trusted administrator route for the live bounded renewal and later reader cleanup; keep each current phase's relevant private pins independently verified.
3. Verify all five immutable images and receipts, seal the runtime manifest, stage all four services at zero traffic and promote through the existing independent approvals. Reinspect any uncertain mutation before retrying; this observation does not authorize replay or rollback.
4. Complete authenticated stable-origin synthetic acceptance. Keep physical-device audio/touch and household-art recovery separate. New paid-provider activation, spending or child-data permission needs its own applicable authorization.
5. After stable DEV verification, separately review and install permanent capabilities, qualify their positive/negative boundaries and demonstrate a representative release before claiming operational independence. TEST and PROD remain held.

## Evidence retained from the earlier checkpoint

The [initial recovery report](DEV-RELEASE-RECOVERY-2026-12-02.md) and [storage evidence](../evidence/README.md#december-2-protected-main-storage-interruption) retain their frozen source, historical failures and original scope. Their earlier unknown-inventory and embedded-login statements are superseded by the verified read-only inspection above. Source integration, fixture CI, cloud observation, deployed acceptance and paid-provider activation remain separate facts.
