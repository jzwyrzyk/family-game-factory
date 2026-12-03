# Native artwork family copies and independent recovery

This is the implementation contract for the approved artwork continuity scope.
It is a source contract, not an activation or successful cloud recovery receipt.
The local drawing checkpoint implementation remains owned by
[Art Studio](../drawings/ART_STUDIO.md). The Parent Center owns its existing
single parent journey and displays the status supplied by this module.

## What a copy contains

`jems.family-artwork.v1` captures exact kept PNG bytes, their immutable identities
and source ancestry, current editable sketch checkpoints, sketch deletion/Keep
tombstones, immutable movement rigs and their parents, movement drafts, active
rig selection, and saved art-use pins. It does not contain authentication,
guardian authority, spending, a whole game, or the whole learning record. The
complete Parent recovery format retains its separate scope.

The ArtBundle extension carries sketch drafts, tombstones and use pins through
the existing art export and Parent backup paths. Import validates the exact
bytes and graph before its transaction. Originals remain immutable. A divergent
unfinished sketch gets a new deterministic identity so retries do not overwrite
one branch with another. A draft identity with a known current tombstone cannot
be revived by an older copy. Independent recovery is limited to the latest
verified removal checkpoint described below. Existing local records are retained
by additive art restoration.

## Authority and admission

The dedicated `/v1/artwork/` lane requires current family, device, profile,
guardian notice and artwork-storage consent. Configuration must explicitly set
`continuity.nativeArtworkCopies: true`; absence is disabled. Consent and grant
epoch are rechecked on every chunk and after verification. Pending operations
are bound to the admitting device. Local-only use never uploads image bytes.
The generic storage commit route cannot substitute an artwork label for this
validated lane.

A native image is admitted only after strict PNG/chunk/CRC/decompression and
bounded editable-sheet validation, followed by a trusted independent render of
that sheet. The decoded pixels must match exactly. A client-created/native flag
has no authority. The trusted renderer receives only bounded data and shipped
tools/stamps, aborts network requests, uses no inherited profile or credentials,
and has no model or generation-worker path. A PNG without an embedded native
source requires either the existing exact reviewed import digest or a separately
verified Picture-tools relationship to an already admitted PNG. A reviewed
external image cannot be relabeled as an editable native sketch.

The [tablet drawing contract](../drawings/TABLET_DRAWING.md) shares the editable
source bounds between local parsing and native admission: 1,024 marks, 65,536
total points, 8,192 points per mark and 2.5 MiB of serialized source. There is no
separate fill-action quota. The retained PNG must still satisfy the existing
5 MiB image bound and exact independent pixel replay. A larger admitted source
does not authorize a larger family snapshot or skip rendering verification.

The trusted renderer also supports the existing binary crayon source, including
both historical coordinate scales and an empty protected draft. These bytes are
not converted to modern paper marks. The typed `sourceKind: 'crayon'` draft
contract requires its kept source ancestor; native admission verifies the binary
document and exact raster independently.

Raster differences between engines, an unsupported editor format, JPEG content or an
unavailable validator can leave a valid local picture unsupported for automatic
family copying. Keep its original bytes and editable data, expose the pending or
unsupported state, and offer existing local export. Never rewrite the picture,
strip its editable bytes or claim a protected family copy to make it pass.
New Picture-tools saves retain `jems.picture-transform.v1` with integer crop
edges from 0 to 45, quarter turns from 0 to 3, and fixed flip/paper/smooth choices.
The trusted runtime decodes the exact already admitted parent from the same
family/profile, applies the shipped renderer with its fixed 1,600-pixel base
bound, and compares every derivative pixel. Source IDs alone are insufficient.
The optional `/verify` drawing ID selects a recipe already bound by the strict
manifest; the request never supplies a replacement parent or renderer command.
Every distinct parent/recipe relationship needs a separate proof, including
when the derivative PNG was previously admitted under another relationship.
Proofs and cached refusals are bounded to sixteen identities per deduplicated
object, with one renderer attempt per request under the existing lease/budget.
The client walks source image identities before derivatives, so identical-byte
parent/child edits remain deduplicated without creating a hash-order deadlock.
A recipe participates in immutable image identity and survives portable and
independent recovery. Older edits without a saved recipe remain unsupported
unless their exact external digest is reviewed; no recipe is invented from
their source label. An unsupported original prevents a complete family-copy
receipt; it is never silently omitted to publish a partial success. If capture
itself rejects the format, the library stays local with a needs-help state and
no new queued operation. A successfully captured operation whose verification
is unsupported remains queued without a completed receipt.

Optional background correction adds a strictly bounded `mask` to the same
picture-transform recipe. Remove changes alpha to zero; Restore uses only the
retained source alpha. It never generates replacement pixels. Circled moving
parts carry 3–128-point normalized outlines through the existing assembly
validator. Both additions are optional; historical recipes and rectangular or
elliptical pieces retain their original interpretation. Family manifests,
portable bundles and native replay use these shared readers. Deploy matching
readers together: an older reader may reject a new mask or polygon rather than
provide a truthful recovery receipt.

## Durable publication and limits

Immutable raw chunks are staged before a small manifest publication transaction.
The current limits are 192 KiB per raw chunk, 5 MiB per image, 256 unique objects
and 64 MiB per snapshot, 512 KiB manifest metadata, and 512 MiB raw family art.
Four incomplete operations per profile, sixteen simultaneous heads and 4,096
retained snapshots per profile are explicit finite bounds. A family has at most
24 unfinished/cleaning uploads; each profile has at most 8,192 operation IDs,
including compact expired-operation replay fences. Capacity failures
preserve local work and require a deliberate resolution. Base64 and database
metadata occupy more than the raw quota; no cloud cost estimate follows from
these logical limits.

Each document and publication transaction is bounded independently of the total
library. Chunk deletion pages contain at most sixteen chunks. A receipt is
published only after every referenced object and the complete source/reference
graph verify. Repeating the same operation returns its receipt; reusing its ID
for other content is rejected. A stale base creates a retained branch rather
than a clock-selected overwrite. Pending stage expiry first fences publication,
then removes uncommitted bytes, and cannot remove a published object.
The existing authenticated scheduler sweeps a finite pending-operation index,
including lost-device and withdrawn-consent stages. An expiry lookup tells a
returning browser to cancel and start a fresh operation. Cleanup checks the
erasure fence and cannot recreate a deleted family subtree.

Persistent infrastructure budgets are separate from AI spending. A family has
1,200 requests per minute and 20,000 per day; one device has 800 per minute and
12,000 per day. Native verification attempts are limited to 90 per ten minutes
and 1,200 per day per family, and 60 per ten minutes and 600 per day per device.
One distributed family lease allows a verifier at a time; a stalled lease cannot
publish after expiration. A valid admitted object reuses its proof without
another browser render. An invalid source/raster result is retained as a refusal.
For Picture-tools this refusal belongs only to its exact parent/recipe claim,
so it cannot invalidate a different valid relationship to the same raster.
Other failed attempts have a finite ceiling of eight per original admission or
recipe identity. These are
source-defined beta limits, with honest rate/capacity errors and bounded client
retry. No limit prunes a child's picture or invents a successful copy.

Automatic artwork status belongs to the visible family workshop. Hiding or
leaving it cancels an outstanding background status read and pauses queued
status checks. Returning to the visible workshop schedules a fresh check of
the current explorer's consent and remote receipt. A transfer already admitted
under the existing outbox completes its usual acknowledgement or recovery
path. Explicit parent reads, downloads and restores retain their normal
authorization and timeouts.

The [private HTTPS fixture](../../tests/beta-early-browser.ts) holds the real
same-origin artwork status request while navigating, verifies a fresh authorized
status on return, and separately exercises the pagehide handler with the request
still pending. The [continuity fixture](../../tests/artwork-continuity-browser.cjs)
holds an admitted commit across pagehide and recovers its original receipt
after the reply is lost.

The browser records an owner-scoped outbox in the existing artwork database.
Local checkpoint and outbox capture are separate transactions; a foreground
rescan heals an interrupted event delivery. Online/foreground/change events
trigger bounded retries. A matching local fingerprint alone is insufficient for
green status: current server consent epoch, erasure version and live receipt
existence must agree. The shared-window controller registry prevents duplicate
automatic uploaders across separately bundled application chunks.
Quiet pages recheck after the parent's content-free copy-choice event. Requests
time out, refuse redirects and abort on profile/lock invalidation. Pending count
and oldest age describe persisted copy operations; they are not picture counts.
The optional `readArtworkLibraryCapacity()` helper reads the existing device
art-library metadata/reservations. Its shared 20 MiB logical quota includes kept
originals, previews and reserved drafts, excludes duplicated outboxes/safety
copies and browser overhead, and does not claim to measure free disk space.
Pre-play Parent Center does not scan the local artwork library.

## Parent recovery

Parent-only list/download/restore calls require fresh server parent authority.
The Parent Center uses an explicit verified profile selector, `autoSync:false`,
and an owner callback returning null while locked. It calls `invalidate()` on
profile changes and lock/close so A→B→A and close/reopen cannot admit a stale
callback. The controller rechecks its captured generation before local writes.
Lists paginate. Before an additive restore, the exact current art bundle is
durably saved and available through `downloadBeforeRestore()`.
The first list page puts the latest/current branch heads first. Remaining
history uses an opaque stable ID cursor; **More copies** makes no chronological
claim. A captured Parent Mode guard is checked throughout restore and inside the
write callback. Retry retains the first before-image of an interrupted attempt,
and a completed matching restore has a durable local receipt.

Historical copy restoration preserves its receipt-verified bytes while applying
current draft tombstones. It cannot silently resurrect a deliberately removed
unfinished sketch. Artwork recovery does not reauthorize the family, a device or
a provider. An approved privacy export can include retained artwork even after
the family withdraws optional copying consent.

## Independent recovery and erasure

`exportIndependentArtwork` copies the current branch heads and their complete
exact object/source/rig graph and removal records to an independent private
artifact sink. Older recovery points retain their own earlier states; a new
capture does not copy every historical autosave again. It publishes its root
last and records completion only after verification. The independent store also
retains a discoverable, compare-and-swap protected catalog; the source database
is not needed to find the root. Its 256-point ceiling fails explicitly without
silently pruning prior points. `inspectIndependentArtwork` has no original database
dependency. `restoreIndependentArtwork` preflights the archive, then restores
additively to a separately authorized target with resumable immutable writes and
an idempotent completion receipt. Empty and removal-only points are supported.
The independent catalog also keeps a monotone removal checkpoint across points.
Restoring an older point applies the latest independently verified draft
tombstones, and missing current removal authority refuses restoration. This
protects decisions recorded by a later capture; it does not claim to recover a
live discard made after the last verified checkpoint when the source is lost.
Quarantine review must reconcile the current known removal authority before
promotion.
The concrete GCS adapter performs fresh reads instead of accepting the ordinary
artifact adapter's process cache as independent readback. Its configured bucket
must differ from the live artifact bucket. The exact bucket binding is retained
for the privacy executor, which refuses a missing or different recovery bucket.
The current minimal erasure authority is
separate from the recovery point. Unavailable/unknown erasure state, a changed
version or a deleted family denies recovery. It does not import old credentials,
consent, profiles or permissions to recreate access. A restore requires a durable
quarantine marker before its first destination mutation. Native-copy routes
refuse that target while quarantined. Successful restoration to quarantine does
not activate a family or expose the restored data to play.

### Default-off automatic capture

The existing authenticated scheduler calls the separate independent capture
runner only when the private gateway's `artworkRecovery` configuration explicitly
enables it. Omission or `{ "enabled": false }` is off and performs no provider
initialization. Enabled configuration binds a distinct `bucket`, `intervalMs`
(default 24 hours, bounded 5 minutes–30 days), and `maxFamiliesPerRun`
(default 1, maximum 4). It also requires the native-art release flag. The default
24-hour interval does not establish the scope's proposed 15-minute disaster RPO;
that target requires a separately selected schedule, workload and measured drill.

Each run checks current family status, notices, capability and the existing
**Complete recovery copies** permission, including every required category and
family profile. Artwork-copy permission alone is insufficient. Despite that
broader backup grant, this independent point contains artwork only; it does not
read games, conversations, learning, recordings, passwords or account authority.
The runner skips unchanged branch/removal fingerprints and respects the capture
interval. A bounded directory cursor prevents the first family monopolizing
capture. One point is bounded by six profiles, sixteen current heads per profile,
8,192 objects and 512 MiB raw originals, streamed as small verified chunks.

Withdrawal stops new capture/restore operations, including a grant change during
work. A failed or unknown external writer retains its existing deletion barrier
and a visible pending state; elapsed time is never counted as successful backup
or proof that a late write cannot arrive. A proven failure before any external
write clears only its own unstarted attempt and permits a retry after one minute;
it does not clear an uncertain-write barrier. Source receipts and independent catalog
entries distinguish an actual verified capture from configuration. Source-only
tests and fixtures do not establish that the private bucket, scheduler or restore
target is deployed or monitored.

The existing external-write/deletion barrier also covers independent copy
operations. Whole-family erasure records a terminal exclusion outside the
deleted data prefix, deletes the native artwork subtree, and removes independent
artifacts and all retained object versions when that private recovery bucket is
configured. An existing recovery receipt without its required bucket
configuration blocks a false completed-erasure result. The minimal exclusion
ledger remains to prevent later recreation from an old recovery point.

Independent recovery infrastructure, retention/IAM policies, schedule and target
promotion need their own operational qualification. No automatic target promotion
is implemented. A restore target stays quarantined until current erasure state
is reconciled immediately before promotion. The deployment must register every
target with the same authoritative privacy control plane, revoke that authority
before erasure, and prove deletion of any standby/quarantine data before claiming
the family's erasure complete. Repeated GCS reads alone are not an atomic
transaction across two independent services. Provider soft-delete and other
retention holds require an exact live retention decision and verification.

### Removal semantics

Child shelves use the existing Archive and Restore actions for kept pictures.
Permanent kept-picture removal belongs to the parent privacy journey; no timed
Trash is implied. Explicit Discard of an unfinished page retains its separate
confirmation/download flow and removal tombstone. A known deliberately removed
draft cannot be resurrected by restoring an older snapshot. Immutable saved uses
and parent-authorized removal safeguards remain. Historical kept-picture copies remain
recoverable under the parent recovery contract until the applicable verified
erasure/retention operation removes them. Local picture deletion is not a claim
that every retained recovery point was purged. Proposed 30-day Trash and 35-day
recovery windows are not implemented or activated. No new retention period is
inferred from the source limits or UI wording.

## Runtime and evidence boundaries

The ordinary gateway image receives only the parser's source dependencies. The
optional `server/Dockerfile.artwork-gateway` adds the Chromium and WebKit runtimes, the isolated WebKit
launcher and the trusted replay module/stamps to an explicitly selected immutable gateway base. This is
a material browser-image footprint; build size, sandbox support, cold start and
memory/concurrency need measurements in the chosen private runtime. No worker
credentials or model permissions belong in that runtime. Default verification
fails closed if the browser cannot start or pixel equality fails. Synthetic
unsandboxed fixture options must never activate in a hosted service.

At the first source checkpoint, typecheck and the focused copy, independent
source-unavailable recovery and existing privacy completion fixtures passed.
The tests use synthetic family records; injected no-op render verifiers in
storage tests establish storage boundaries only. Actual Chromium/WebKit replay
tests are separate in `tests/artwork-native-validation.test.ts`.

The first local isolated-browser attempt was blocked by `socket() EPERM` after
launching the cached Chromium executable with its scrubbed environment. The
requested narrow synthetic escalation was automatically rejected by the
environment's sandbox approval policy. No production sandbox was weakened and
no denied boundary was retried. The managed headless-shell runtime subsequently
worked under ordinary execution permissions with the same scrubbed environment.
Actual Chromium checks passed nontrivial modern paper replay, binary crayon 64/32
replay, blank legacy drafts, forged-raster rejection and unavailable-runtime
refusal. Actual Chromium Picture-tools tests also pass exact native-parent
trim/turn/flip/paper/smooth replay, wrong-recipe and forged-raster refusal,
reviewed-image relationship spoofing refusal and valid identical-byte edits.
Storage contracts cover proof reuse, finite proof capacity, mid-replay consent
withdrawal, immutable recipes and source-unavailable recovery with retained
proofs. These synthetic tests use the explicit unsandboxed fixture option and
are not proof of the production sandbox. Local WebKit still reports missing
`libGLESv2.so.2`; actual cross-engine coverage remains unverified locally.
The opt-in container and its sandbox, hosted TEST, actual independent cloud
capture/recovery, cost/latency at the stated maxima and physical-device behavior
remain separate required evidence. The original denied attempt remains a
historical failure; it is not substituted for the subsequent Chromium result.

### WebKit original and derivative replay

The copy verifier recognizes the fixed full-precision RGB or RGBA significant-bits
declaration from WebKit's PNG encoder. The chunk can select a replay engine
only when its position, cardinality, CRC, channel count and every significant-bit
value pass validation. The authorized operation receives one independent replay
against the exact retained image. Parent identity, recipe and every decoded
channel must agree. A renderer mismatch or unavailable runtime keeps the copy
pending. A refusal recorded under the earlier validator may be tried under
the new implementation within the original per-object and per-device limits.

The opt-in artwork gateway image includes the WebKit binary from the repository's
locked Playwright package. Its fixed launcher requires an isolated filesystem,
PID namespace and network namespace. Hosts that deny namespace creation cannot
serve that validator. The ordinary gateway retains its existing image boundary.
The synthetic Chromium/WebKit compatibility suites require successful native and
derivative replay. Qualification of the deployed image and actual Safari devices
requires separate observations.

### Interrupted browser storage

My Art and complete recovery use the same 15-second timeout for each IndexedDB
open or transaction. A blocked or expired open closes a late connection and
aborts a late upgrade before schema changes. A stalled transaction attempts
abort and reports that its result could not be confirmed. Checking the durable
drawing, version or recovery receipt determines what was saved. Original art
and unfinished edits follow their existing Keep and draft rules.
