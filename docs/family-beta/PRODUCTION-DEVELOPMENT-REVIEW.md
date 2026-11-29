# Family production development review

This review records the comprehensive development approved on November 28, 2026
(America/New_York). The [scope](PRODUCTION-READINESS.md) and
[36 acceptance cases](PRODUCTION-ACCEPTANCE.md) remain the release contract.
Source implementation, synthetic qualification and live operating acceptance
are distinct evidence. The candidate PR records its exact head and tree and the
hosted results belonging to that source.

## Integrated source

The development branch extends the #226 integration at `22c2133`, Parent Center
#245 through `c9a0bd3`, and Creative Studio #244 through `2bd5d33`. The latter
retains the exact three approved raster blobs while correcting their public
paths and making offline coverage explicit. There is one Parent Center, one
owner console and the existing private artwork database.

| Package | Delivered source behavior | Contract |
| --- | --- | --- |
| A | Shared save/permission/route contracts, selected dependencies, scoped acceptance and documentation routes | [Development contract](PRODUCTION-READINESS.md) |
| B | Automatic modern and historical crayon checkpoints, owner/revision fencing, interrupted-save recovery, explicit Keep, capacity failure and export; reversible Archive/Restore for kept child pictures | [Draft protection](../drawings/DRAFT_PROTECTION.md), [Art Studio](../drawings/ART_STUDIO.md) |
| C | Durable owner outbox, exact chunked copies, independent native/picture-transform proof, complete graph publication, consent/revocation checks, truthful health and guarded additive restoration | [Artwork continuity](../storage/ARTWORK-CONTINUITY.md) |
| D | Default-off scheduled independent artwork points, separate discoverable catalog and current removal/erasure authority, bounded cleanup, quarantine restoration and privacy export/erasure integration | [Artwork continuity](../storage/ARTWORK-CONTINUITY.md) |
| E | Canonical About story in the parent/public surfaces; existing Parent Center gains explicit-profile artwork choices, copy health, exact downloads and recovery safeguards | [Parent experience](PARENT-EXPERIENCE.md) |
| F | Existing protected management console gains durable commands, lost-result reconciliation, explicit invite replacement and family/case/verification views | [Owner operations](OPERATIONS.md) |
| G | Metadata-only observed usage/cost projections, denominators, freshness and unknown states; explicit Billing not enabled | [Owner operations](OPERATIONS.md) |
| H | Five-page static myjems.com front door, exact public artifact/server/container, complete DNS/certificate/host proposals and rollback preparation | [Public-domain release](PUBLIC-DOMAIN-RELEASE.md) |
| I | Focused adversarial, browser and packaging tests registered in existing qualification lanes; shared dependency security updates and exact source receipts | [Acceptance cases](PRODUCTION-ACCEPTANCE.md), [dependency qualification](../operations/DEPENDENCY-SECURITY-2026-11-28.md) |

## Artwork decisions made explicit

Local saving and a verified family copy have different meanings. A queued
operation never receives a completed-copy label. Copy withdrawal, expired
authority, a changed profile or a stale receipt cannot turn new work green.
There is no promise of uploading while the browser is closed or asleep.

Automatic checkpoints do not press Keep or award progress. A failed local write
retains the earlier committed checkpoint. A deliberate unfinished-page Discard
removes that checkpoint after confirmation, offers Download and records a
tombstone; it is not a Trash/Undo feature. Kept pictures instead use reversible
Archive/Restore, retaining exact bytes and their rigs/source/game references.

Picture edits now preserve a bounded versioned recipe and the exact source
identity. The server verifies that relationship against an already admitted
parent. A reviewed image cannot impersonate a different parent's derivative.
Portable backups preserve the recipe, and source identities are verified before
their descendants even when identical image bytes deduplicate.

Unsupported historical edits, JPEGs, raster differences between engines or an
unavailable native validator can prevent a complete family copy. The original
and its editable bytes stay local and exportable. The application reports the
problem without inventing a recipe, changing the picture or omitting a failed
original from a supposedly complete snapshot. Compatibility coverage that
records an unsupported outcome does not establish supported-device acceptance.

Independent recovery applies the latest independently verified draft-removal
checkpoint when restoring an older point. It also requires the current separate
erasure authority. It cannot prove a discard made after the last captured
checkpoint if the source has been lost. Restored destinations remain quarantined
until current exclusions and privacy-control-plane authority reconcile.

## Local evidence and its limits

Local qualification used Node 22.23.5 and the actual installed dependency lock.
The final integration builds and browser checks below include the late #244
asset-path correction. Test-only compatibility follow-ups receive their exact
head qualification through the candidate's existing hosted workflows.

| Check | Observed result and scope |
| --- | --- |
| Ordinary application, private family and early-preview builds | All three passed, including typecheck. Existing bundle-size/mixed-import warnings remain; this is not a measured device-performance target. |
| Existing unit suite | 707 tests passed, zero failures or skips. |
| CI selection/manifest contracts | 122 tests passed, zero failures or skips. |
| Family/artwork Node contract batch | 132 passed; one WebKit case could not launch because this local host lacks `libGLESv2.so.2`. It was not skipped or recorded as a pass. The hosted job installs Chromium and WebKit with their official system dependencies. |
| Parent Center and existing backup guide | Actual built Chromium journeys passed for phone, tablet, desktop and verified-family entry. Includes scope, locked-state refusal, late-download cancellation and six-section navigation. |
| Parent artwork recovery | Actual built Chromium UI plus the real synthetic family router passed: copy choices, explicit sibling scope, exact download, additive restoration, stable safety copy, stale confirmation, lock/profile invalidation and revoked authority. |
| Automatic copy controller | Thirteen actual IndexedDB/native-PNG Chromium journeys with a deterministic remote transport passed interrupted/lost acknowledgements, reopen, pending age, expiry, old receipts, new edits during acknowledgement, aborted transactions, timeout and owner invalidation. The final additions prove portable recipe/source restoration and native-before-derivative proof order, including identical-byte children. This fixture does not replace backend admission tests. |
| Artwork editing and Archive/Restore | Actual Chromium Art Studio and legacy private-drawing journeys passed. Kept originals survived archive, reload, restore and export; picture recipes survived portable recovery with exact source bindings. |
| Trusted picture proof | Four strict Chromium cases passed, including actual native/derivative replay, forged pixels and wrong recipe, deduplicated relationship proofs, bounded capacity and consent withdrawal. |
| Independent recovery adversarial recheck | Separate reviewer passed source-storage-inaccessible restoration with later known draft tombstones and a pre-write journal failure followed by bounded successful retry. No original database reads were allowed during recovery. |
| Terminal draft identities | Final review reproduced three higher-revision bypasses of a Discard/Keep tombstone. The fix rejects a removed identity at every revision, including a conflicting incoming snapshot. All 33 focused copy/recovery/schedule/store tests passed, including exact-byte preservation under a fresh branch identity. |
| Offline shell | Passed the built allowlist, exact reviewed world/Pal/Creative Studio assets, offline reads, cache-quota behavior and private-endpoint exclusions. |
| Dependency security and SDK compatibility | Full audit returned zero known vulnerabilities without exclusions/overrides. Real Node 22 Firestore emulator and GCS SDK loopback checks passed; neither used a live cloud service. |

The initial broad local aggregate stopped on a mobile learning-readability
browser target crash. The isolated unchanged desktop/phone journey subsequently
passed. That rerun resolves the observed local crash but is not a claim that the
entire monolithic command completed. Hosted integration must qualify its exact
head. A clean audit is neither an independent penetration test nor a guarantee
that no vulnerability exists.

Synthetic fixtures used no live provider, paid model call, family invitation,
support delivery or cloud mutation. Screenshots are synthetic browser layouts,
not physical iPad/Android or assistive-technology acceptance. Browser artifacts
and logs remain under `test-results/`; hosted workflows retain their own receipts.

### First hosted integration attempt

Published source `6dc30663145330f1707acff3521f9989883e5a23`, prospective merge
`67a41aee81b195b5e453fe51cf90672d84d4fcc0`, completed twelve of fifteen workflows
successfully, including the full standalone interactive review. Three workflows
identified the following corrections; their failed receipts are retained.

- [Service image packaging](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46230818925)
  built/imported the ordinary service images successfully, then found missing
  pure artwork/About dependencies in the authenticated family's final runtime
  stage. Its exact COPY list and a projected-runtime import regression now cover
  that separate multistage image. Local Docker was unavailable; the existing
  hosted non-root, network-disabled container check supplies the actual proof.
- [Arcade journeys](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46230819126)
  exposed a cancelled asynchronous shelf refresh that left former-profile art
  cards in hidden DOM. Profile lifetime changes now synchronously remove those
  cards and revoke their URLs. Strengthened browser checks preserve the old
  child's exact originals/recovery drafts and reload them on return. The same
  run also exposed two crash-trigger failures in the new draft fixtures; actual
  abrupt renderer termination remains required, never substituted by reload.
  Their shared fixture now launches its own local browser and terminates only
  that browser's validated renderer processes, rechecking exclusive page/context
  ownership immediately before termination. A native crash notification, failed
  execution in the old document and survival of the browser are mandatory before
  exact recovery in the same context. Four local modern/legacy interruptions
  passed these assertions. The earlier swallowed `Page.crash` response did not
  establish the hosted timeout's underlying cause, so no such cause is claimed.
- [Trusted family device security](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46230819058)
  passed the actual Chromium/WebKit Parent Center, artwork recovery, outbox,
  entry and emulator gates, then failed one storage fixture shared with Arcade.
  Its deliberately sixty-second supervision grant correctly entered the new
  two-minute warning. The fixture now expects that warning while retaining its
  delayed-operation revocation and zero-paid-request assertions. This synthetic
  adapter test does not establish Parent authentication or release early grades.

The real WebKit 26 compatibility fixture in that first attempt was **unsupported**
for both native-parent admission and derivative replay (`ARTWORK_SOURCE_REJECTED`).
Exact bytes were preserved and no family receipt was published. Passing the
classification test did not establish Safari copy support. Additional synthetic
PNG/chunk and direct-raster diagnostics distinguish format admission from exact
replay without changing the production validator or treating a diagnostic result
as admission. Supported-device copying remains a release gate.

Current-head hosted results and any subsequent correction belong to the candidate
PR; the first-attempt source is not represented as a complete successful run.

## Release case coverage and remaining work

| Acceptance cases | Source coverage | Required live or operational evidence |
| --- | --- | --- |
| D01–D02 | Public allowlist server, root/www canonical behavior, private/wrong-host refusal, prepared ingress/host maps | Actual DNS, certificate, load balancer, direct-origin denial and private route isolation |
| D03–D04 | Existing verified household transfer and safe retry/owner guards; new exact public/private cutover proposal | Real origin migration, stale old tabs, one writable destination, hash/reference reconciliation and rollback after new writes |
| A01–A04 | Modern/legacy checkpoints, atomic Keep, durable outbox, capacity and owner/revision failure fixtures | Supported physical-device kill/sleep/quota/offline trials and declared workload latency/capacity measurements |
| A05–A08 | Exact copy graph, conflict branches, bounded admission, corruption refusal and additive repair | Real new-device and incompatible-version recovery; corrupt existing immutable records need explicit reviewed new-copy handling |
| A09–A10 | Archive/Discard distinctions, removal/erasure barriers, quarantined recovery and absence of child-art/model/analytics capture paths | Current exclusion/standby-target reconciliation, storage retention/version deletion and actual diagnostics/logging verification |
| F01–F08 | Existing invitation/permission journey plus guarded parent access, supervision expiry, request reconciliation and copy withdrawal | Real delivery, verified lost-access support, production identity policy and observed family trial |
| F09 | Child-scoped request intake, immutable target and operator review are implemented | Fulfillment remains a separately verified manual process. Queued/offline copies, independent exclusions, shared references and siblings must be reconciled; no automatic child-only eraser is claimed. |
| F10–F12 | Shared About/help, scoped privacy export and whole-family erasure integration | Operational contact/secure delivery, current restricted executor and all-location completion receipts |
| O01–O05 | Durable command identity/receipts, metadata projections, explicit unknown states and billing-off | Real owner IAP/MFA/ingress, invitation delivery, audit/logging policy and actual cost reconciliation |
| O06 | Existing bounded owner authority and recovery procedures | Named response coverage and a rehearsed lost-work incident while the primary owner is unavailable; no new support role is silently granted |
| R01–R02 | Independent artwork archive/catalog/exclusions/quarantine plus existing recovery/compatibility readers | Deployed independent storage/IAM/schedule, measured restore with source unavailable and compatible rollback after new writes. Artwork points do not by themselves recover every service domain. |
| U01–U02 | Responsive touch/focus/status behavior and browser journeys | Physical supported devices, screen readers/input alternatives, parent comprehension and observed child task completion with assistance recorded |

The 40-family invitation bound, single verified guardian and disabled billing
remain explicit beta constraints. Public signup, subscriptions, new guardian or
support roles, broader geographies and separate adult/school/group accounts have
not been activated or implicitly certified by this source work.

The existing DEV → integration → TEST → exact production release and family
activation gates remain. The managed cloud diagnostic identity was not able to
qualify the required environment reads. Source-only preparation does not select
another credential or bypass that boundary. The myjems.com package still returns
`readyToRelease: false`; real DNS/certificates, contact configuration, origin
transfer and the separately authorized release remain necessary.

No protected branch merge, production deployment, DNS change, provider activation
or external-family invitation is part of this development receipt.
