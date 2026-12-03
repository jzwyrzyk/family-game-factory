# December 2 DEV release recovery

This record separates recovered source/CI evidence from live deployment and activation. The owner's assignment authorizes integration and controlled DEV release within existing boundaries. TEST, PROD, public registration, new paid-provider use and expanded standing authority remain outside routine release authorization.

## Reconciled release

- Application merge: `969da4ea7a9128709310d57957e6140b952a8b15`; tree `2af9f4f7987d0724fad8575f6d7eb9f3e5513061`.
- Parents: `69ed4c69f583a9b6cf916a8a6f28eaa259c566ff` and `4fece416547bd4cbcd6c850bdcb7bc3f892ae976`.
- Supporting PRs #282/#284 and operational PRs #285/#286 are merged. Do not recreate them.
- All thirteen final PR-source workflows passed. The actual main push passed all six branch-required contexts.
- [Arcade `46880799731`](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46880799731) passed fourteen suites and 153 commands. Validation artifact `15604405764` SHA-256 is `867c0c9ca6dc08141b821be62f24fc80ca9ed788e57c20ff93739cb6acb5c314`; creation-art artifact `15603932256` SHA-256 is `b3e0e7483ffa07c80e446b3d5e9c062e132365df3a81b6e5bc66ef174d4b6e81`. Both ZIPs were downloaded and verified; command arrays match the source manifest. The larger build archive was not independently downloaded in this reconciliation.
- [Trusted family `46880799784`](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46880799784/job/143458994480) timed out during its final WebKit storage step. It printed desktop PASS at 12:33:07 UTC, then no tablet completion before cancellation at 12:49:52 UTC. Preceding family, security, artwork and private-entry steps passed. The same-tree [PR run `46876957576`](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46876957576/job/143445541689) passed both native-storage viewports. The cause of the main-only stall remains unknown.
- [Controller `46882837179`](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46882837179/job/143466138919) recorded `STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE`; downstream TEST work was skipped.

The existing release verifier requires the exact candidate's successful first main-push Trusted run. Rerunning the cancelled workflow cannot meet that rule. The diagnostic successor retains all assertions, uses bounded synthetic phase receipts and makes storage-test changes select full family browser coverage. It remains PR-only: current source admission and the TEST hold do not cover an arbitrary test/workflow descendant. Install a reviewed successor through the existing coordinated controls/application procedure before any merge intended for release. Do not weaken the check or silently allow TEST.

## Known predecessor, not fresh live inventory

The last verified [promotion `46765785411`](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46765785411/job/143065978841) served `df96ff7c28aa23c39c3436b63ab71fe23daf0325` at 100% across app, gateway, preview and coach. Its update manifest has generation `1796164463981564` and SHA-256 `60dd5b7f0198568efb287fbba4a63e1195dcbce085b909ef16c401c2633c8307`. Promotion receipt generation is `1796166966264372`. Use these as recovery pointers, then independently reread actual services before release.

No later combined-source image build or stable promotion was found. The prior build window expired December 1 at 23:39:19 UTC; its two temporary registry readers were removed. No new renewal or cleanup is implied. Current release steps remain in [DEV runtime updates](DEV-RUNTIME-UPDATES.md).

## Access and configuration facts

| Capability | Observed result | Consequence |
| --- | --- | --- |
| Public/private GitHub source and Actions evidence | Readable | Source reconciliation and unprivileged CI can continue. |
| Image/update environment controls | Current metadata verifies sole owner reviewer, self-review prevention, administrator bypass disabled and exactly branch main | Retain these controls; an app merge cannot replace an environment approval. |
| Private dispatcher variables | Current collection returned 403 from the integration | Six pins need legitimate current readback before dispatch; historical values are not current proof. |
| Managed GCP connection | Configured production diagnostics profile; one DEV service GET returned 403 | No fresh DEV runtime inventory. No token introspection retry or broader grant was attempted. |
| Shared Google Cloud browser | Signed out | Existing authorized owner sign-in is required for the administrative path. |
| Stable DEV / WebKit hosts | Denied by network proxy; narrow change request rejected by published configuration | A configuration editor must add the exact hosts before those local checks can run. |

The requested network additions are `jems-dev-app-300049441641.us-east5.run.app`, `cdn.playwright.dev` and `playwright.download.prss.microsoft.com`, preserving all existing restrictions. This permits reachability only; it grants no cloud/app authorization. Further backend hosts must come from verified runtime configuration, not guesses.

The source audit confirms the shared action/artwork registries, progressive learning tools, guarded parent learning editor, local Math/English Practice selection, native gesture guard and DEV-only early-preview grade mode. Parent/family source capability is distinct from enabled hosting/copies/invitations. Natural narration and paid coaching remain separately gated. Do not present source integration as live voice, worker or AI acceptance.

Local validation against the unchanged application inputs of `969da4ea` passed 346 scoped learning, creation, narration, parent and design contracts; selected browser groups covered learning/profile isolation, 368 readability samples (minimum measured contrast 5.58), creation continuity and Parent Center/backup/voice settings. Those ordinary fixtures used Node 24.22.3 and system Chromium 156.0.8078.79. The ordinary production build also passed under required Node 22.23.5. The actual DEV recipe under Node 22 passed five early-grade contracts and the five-viewport journey, including sixteen native game/subject combinations and two isolated replay cases. That local recipe check is not immutable source-archive/image provenance. A failed initial wrapper import was corrected without changing application code. The separate Node 22 drawing run passed all 48 art contracts and all 24 art-browser command suites, including synthetic renderer-crash recovery, repeated saves and multiowner backups; it does not establish household or physical-device acceptance.

## Permanent operations preparation

The existing private operational-access PR #2 remains the single preparation route. Its metadata diagnostic installer and permission/redaction/signature/recovery contracts passed 130 offline tests. An added unprivileged CI workflow validates those tests on PR/main changes; it has no OIDC permission, protected environment or cloud credentials. This is source validation, not diagnostic activation.

The current private dispatcher main is `f10ea86163dc8418ed4ddc1bcc57eb33894bd30f`; GitHub reports that branch unprotected. Immutable execution pins remain a separate control. Any permanent controller must establish an independently trusted source boundary before activation. The permanent fixed build job, generalized qualification, consolidated release authorization and complete orchestration are not installed or demonstrated. The diagnostics proposal also requires finite live positive/negative acceptance; metadata access alone does not supply build, provider, cost or request-log visibility.

| Release process | Verified current model | Desired successor, not yet demonstrated |
| --- | --- | --- |
| Build authority | Bounded administrative renewal and reader cleanup | Narrow fixed keyless executor without routine IAM renewal |
| Release approval | Separate build, prepare, stage and promote approvals | One reviewed DEV authorization preserving independent control |
| Initiation | Individual pinned dispatcher requests | Trusted controller over immutable evidence and durable intents |
| Recovery | Inspect uncertain state; no blind repeat or post-promotion rollback | Reviewed compatible resumability and duplicate rejection |
| Owner effort | Four release approvals plus administrator renewal/cleanup and authentication when needed | Measure only after a representative live release |

No reduction in release duration, interactions or cost is claimed. No new operating cost was activated. Fixed-job standing authority, enforceable spending bounds, diagnostic installation and approval-policy migration require explicit review of concrete deltas; existing task authorization permits preparing their code.

## Resumable continuation

1. Obtain hosted WebKit diagnostics for the bounded fixture successor; preserve the original cancelled receipt. Resolve observed defects, retaining every required assertion and first-attempt gate.
2. Coordinate the reviewed qualification and TEST-hold successor before application/test merge. Verify exact merged source, complete main evidence and protected operations source.
3. Restore legitimate owner authentication and current private pin readback; obtain fresh four-service inventory. Apply only the existing bounded renewal after reviewing its live plan.
4. Build all five images, verify provenance/receipts, remove the temporary readers, seal the manifest, stage four named revisions at zero traffic and promote through existing independent approvals. Inspect actual state before any uncertain retry.
5. Run authenticated stable-origin desktop/tablet/phone acceptance using disposable synthetic profiles. Preserve household work. Physical Android gestures, audible voices and original household artwork recovery remain separate observed acceptance.
6. After stable DEV verification, integrate and explicitly authorize permanent capability installation. Exercise a representative end-to-end release and negative/duplicate/interruption cases before claiming operational independence.
7. Keep TEST held. TEST next requires its own integrated runtime, exact-source/artifact/configuration acceptance and separately authorized provider scope. PROD requires exact tested release approval, compatible data/session recovery and independent deployment verification under the environment contract.

No IAM, runtime traffic, provider activation, public family access, TEST or PROD mutation occurred during this reconciliation.
