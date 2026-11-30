# Family production development

Joseph approved comprehensive development on November 28, 2026 after reviewing the family production scope. This implementation extends the existing family beta; it does not create another account, Parent Center, artwork store or administration authority. Approval covers development and reviewable PRs. The existing DEV → integration → TEST → exact production release and external-family activation gates remain in effect.

## Selected inputs and ownership

- Application integration #226: `22c213304693a2ae78944e7aa2cadf6ba58b7c22`, including the newer protected operations base and unchanged application input `632018d1c54501f1e1d392d45bc146cf96cdec2a`.
- Parent Center #245: initial dependency `f3a635b61e97dded271a53de93aad9a0b720a17b`; reconciled through `c9a0bd3` before combined qualification. Parent Center remains its single implementation owner.
- Creative Studio illustration #244: initial input `532f80edc6c8345e7e065c76c92fdb728b138d30`, reconciled through `2bd5d3367dcc5ffa9c6c9f54915ec2b418e6e964`. The late asset-path and offline-test correction preserves all three approved raster blobs exactly. Preserve the scene/coding illustration and exact approved logo.
- Local integration foundation `8aaf38f2943f878f608ee4dc1c4fe12ccaed0aef` joins those existing candidates without changing protected branches or deploying them.

| Package | Existing authority extended | Required outcome |
| --- | --- | --- |
| A Shared contracts | Doctrine, family architecture, storage and design contracts | One permission/save-state/route contract; exact dependent source and no duplicate ownership |
| B Drawing drafts | `src/drawing` and existing private drawing database | Automatic recoverable checkpoints without automatic Keep or rewards |
| C Family artwork copies | Family storage consent, trusted session and validated artwork transfer | Exact immutable payloads plus complete source/reference metadata; truthful receipts and safe retries |
| D Recovery and retention | Existing complete backups, privacy executors and storage operations | Independent restore, compatibility, erasure barriers and documented retention decisions |
| E Parents and About | #245 Parent Center and existing public pages | One canonical story, useful saved-work health, accessible return/help journeys |
| F Owner operations | `BetaAdministration` and `/manage` | Actionable family/verification/case views, replay-safe commands and audit |
| G Measurement | Committed operational state | Defined counts, freshness and coverage; no browser SDK or fabricated sales |
| H Domain and migration | Existing release/hosting/migration tooling | Public-only front door bundle, validated host/cutover package and origin-transfer proof |
| I Integrated acceptance | Existing CI and DEV/TEST lanes | Exact-source evidence for the connected journey and the failures below |

## Product invariants

Practice stays directly in My Games and Menu. My Journey retains Pals, gems, achievements and maker progress. Keep remains the child's explicit creative decision. Preserve 2D gameplay, original private pixels, old game readers, sibling boundaries, all existing learning evidence and the separate Adult Private authority. Beta play remains supervised by a grown-up; Pre-K/K creation additionally uses the existing Make together grant.

No private artwork, thumbnail, rendered capture, recording, prompt or conversation is sent to a model or ordinary analytics by this work. A worker does not gain artwork-library access. A native-art claim from the browser is not proof of admission; the new bounded native-copy contract must validate exact payload/source and preserve the external-image review rule.

## Drawing and copy contract

Automatic local checkpoints protect unfinished drawings, including long gestures. A checkpoint has a stable owner/draft identity, an exact raster, bounded editable source, revision/version and a transactional outcome. The earlier committed state survives a failed write. An interrupted save never earns a reward or silently selects a version. Keep consumes the appropriate checkpoint only when the explicit Keep transaction succeeds. A later sibling/session callback must not attach work to the new owner.

Family copying requires the applicable environment release, family capabilities, current device/session, explicit artwork category and selected-profile consent. Declining it sends no artwork and preserves local drawing/export. Queue and receipt are different states; only a fully admitted current payload receives a family-copy success state. Retry uses a durable operation identity. Concurrent histories remain recoverable rather than silently replacing one another based on device time.

| Display | Meaning |
| --- | --- |
| Saving | New checkpoint is not yet committed |
| Saved on this device | The current checkpoint is locally recoverable; device loss/clearing remains a risk |
| Waiting for connection | Eligible authorized work is pending a remote receipt |
| Saved to your family | The exact current version has a verified complete remote copy |
| Needs a grown-up's help | Capacity, validation, permissions or another actionable condition prevents completion |

Show device-only state when copying was declined, not an endless connection wait. Do not promise background upload while an app is closed or asleep. Retry on foreground/reconnection and preserve all original work when storage is full. Reproducible caches can be reclaimed; originals, unresolved drafts and the only recovery copy cannot be silently pruned.

Restore retains originals, editable source, immutable revision ancestry, rigs, scene/game pins and relevant drafts. On an incompatible renderer, retain the exact picture/source and permit editable replay only after compatibility is established. An independent drill runs with original storage inaccessible and compares exact hashes and complete references. Restoring an old backup must not revive erased records or revoked authority.

The approved scope proposes local checkpoint p99 within two seconds, online copy p95 within 60 seconds/p99 within five minutes, and a representative new-device restore within ten minutes. Proposed disaster RPO is 15 minutes and read/recovery RTO four hours. These need declared file/device/network volume and measured operational evidence before being offered as service commitments. Thirty-day Trash and 35-day operational recovery were planning starting points; final retention and any automated destructive expiry require an explicit data policy and operator acceptance. Do not hard-code a legal timer from these proposals.

## Parent and owner experience

The Parent Center composes existing reports and settings, private-copy choices, devices, requests and recovery. About jems uses one static content source for the public entry and parent view. The public version never reads family state or starts AI. Help works before login. Sensitive reports/actions remain behind current parent authority; informational About does not grant any authority.

The owner console extends existing `/manage`. Only the approved owner needs an assignment for the beta. Future support/analyst capabilities must not inherit owner mutation powers. No impersonation or general child-content gallery is added. Existing explicitly submitted parent case messages remain in the scoped case, never in aggregate metrics or general logs.

Each mutation identifies its command, exact target, expected state and resulting receipt. A lost response is looked up before another mutation. Secrets are not copied into audit. A committed invitation with a lost one-time secret must require an explicit replacement decision, never silently rotate itself. Guardian verification, processing choice, copy choice and allowance remain separate authorities.

Operational measurements derive from committed records and show their population, coverage, freshness and meaning. Unknown/stale is not zero. Generated, playable, played and kept are separate events. The beta uses no browser analytics SDK, replay, console capture or automatic exception upload. The existing optional aggregate analytics proposal #83 remains separate. Billing displays **Billing not enabled** until a separately reviewed processor/ledger implementation exists. Costs, reservations and customer sales are different quantities.

The current 40-family directory bound remains explicit. Public signup, paid subscription lifecycle, additional guardian roles, broader geography and independent adult/school/group accounts require subsequent release qualification; this scope builds their identity/ownership/retention foundations without activating them.

## Domain delivery and migration

`myjems.com` is the public-only canonical front door, with `www.myjems.com` redirecting to it. `app.myjems.com` is the neutral hub; `f-UUID.app.myjems.com` keeps the existing family-origin format; `app.myjems.com/manage` retains its independently protected management backend. `preview.myjems.com` and the selected `home.myjems.com` remain separate. Existing nonnested private-host guards stay enforced. TEST retains `hub.test.myjems.com`, its family wildcard, `home.test.myjems.com` and `preview.test.myjems.com`. DEV's native authenticated route remains independent.

Public delivery contains only an exact allowlist of static public pages, approved brand assets and fonts. It contains no protected app bundle, session JS, API, invitation redemption form, family data or secret. Public entry links to the existing hub. Preparing a bundle or DNS difference is not evidence of serving it, holding a valid certificate or applying the change.

The cutover package binds a fresh current DNS record export, actual allocated destination/certificate facts, public bundle identity, exact host/path map, root/www canonical behavior, preserved TEST and mail records, callbacks, current source/destination inventory and rollback. A redirect does not migrate browser storage. Existing household movement must use the established verified transfer, compare original hashes/counts/references, establish one writable destination and preserve the source recovery point. Old tabs cannot continue a competing writable history.

## Release evidence and open operating gates

Use the 36-scenario acceptance matrix in `PRODUCTION-ACCEPTANCE.md`. Source tests and synthetic browser fixtures establish only their measured behaviors. Actual IAP/MFA/ingress, provider approval, independent scheduled backups, retained keys, staffed support, email delivery, physical devices and DNS/certificates need their own recorded evidence. Keep public signup and external invitations disabled until the integrated beta activation decision.

Every implementation package should identify changed code, focused tests, source/artifact identity and remaining live gates. Security, accessible input/focus, original-art fidelity and truthful empty/error states are part of the implementation. Do not add another CI pipeline; register focused commands in the existing selection and aggregate lanes where applicable.
