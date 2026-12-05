# Automatic drawing draft protection

This contract covers local unfinished work in **Draw here** and **Keep drawing**. It extends the existing private art authority; it does not enable a remote copy, change the external image review gate, or grant a model access to originals or captures. [Creative standard](../creative-universe/STANDARD.md) · [Art Studio](ART_STUDIO.md)

## What the child sees

The [tablet overhaul](TABLET_DRAWING.md) labels the explicit retained-art action **Save**, replacing **Keep my art** on the new canvas. It keeps the same Keep transaction, draft consumption, immutable revision and reward boundary described below. Automatic background cleanup runs only after that original is durable.

Meaningful edits save automatically as an unfinished drawing. **Saving on this device…** means a newer checkpoint is still pending. **Saved on this device** appears only after the transaction completes for the latest visible state. It does not promise recovery after clearing browser storage or losing the device.

My Art offers **Open unfinished drawing(s)**. Draw here also offers unfinished pages from the current profile. The child can resume, download the exact editable PNG, explicitly discard a page, or start another drawing. Opening a saved picture limits that choice to unfinished versions of that picture. A sibling cannot see or resume the other child's drafts.

**Keep my art** remains an explicit choice. Autosave does not create a kept original, choose artwork for a game, call the kept-art callback, publish anything, or award a reward. Keep promotes the exact checkpoint into an immutable original in the existing store, with source ancestry intact. Draft consumption and its `kept` tombstone commit in that same transaction. If final Keep fails, the protected draft remains recoverable. The current sheet editor also retains its interrupted-Keep journal; newer edits made after that failure take precedence when choosing **Open my drawing**. The sheet editor reads the exact acknowledged PNG after checking its owner, revision, marks, title, category and source. A second canvas encoding can represent the same pixels with different PNG bytes. The earlier binary crayon editor also keeps the acknowledged draft directly.

Failure leaves the current editor open and the preceding committed checkpoint intact. **Retry saving** retries the current state. **Download drawing** captures the latest visible artwork, including uncommitted marks, into an ordinary PNG with editable `jeMS` source. This individual image download does not contain the whole family/reference graph. **Leave page** requires confirmation when the latest changes have not saved; the previous protected copy remains. No quota failure silently deletes another drawing or draft.

## Exact local authority

`family-private-drawings-v1`, database version 3, remains the authority. New records use its existing `meta` store; no second database or browser localStorage copy holds the art. The separate `drafts` store continues to own movement assemblies unchanged.

| Record | Meaning |
| --- | --- |
| `jems.sketch-draft.v1` | Stable UUID, owner, monotone revision, name/category, exact PNG bytes, SHA-256, dates, optional immutable source ID/hash and optional `sourceKind:'crayon'` |
| `sketch-draft:<owner>:<id>` | Owner-encoded storage key wrapping one current checkpoint |
| `sketch-draft-size:<owner>:<id>` | Small reservation counted with the existing image byte and owner record ceilings |
| `jems.sketch-tombstone.v1` | Stable draft ID, owner, next revision, deletion time, `discarded` or `kept`, and the kept picture ID when applicable |

The UUID is created before the first mark. A checkpoint stores its raster and ordered editable marks together in one PNG. It captures the artwork surface without selection outlines or keyboard cursors. Active long gestures are copied into a checkpoint without prematurely adding an undo step. Pointer cancellation still discards the cancelled gesture and checkpoints the resulting page.

The absent source kind means the current JSON sheet codec. `sourceKind:'crayon'` means the earlier binary `jeMS` codec, with required ancestry to its original picture. Original legacy PNGs and binary chunks remain byte-for-byte unchanged. Editing uses the existing exact-replay reader for the historical 1/32 and 1/64 coordinate interpretations; it does not convert old strokes into modern sheet marks. Subsequent checkpoints use the same binary codec at 1/64-pixel precision. A cleared or fully undone binary page can be protected and reopened with zero strokes, but Keep still requires visible drawing work. An unknown or mismatched source kind is rejected. Bundle/native-admission readers must support this explicit variant before enabling its remote copy.

The queue schedules completed edits after 250 ms and active gestures after 750 ms. These are scheduling intervals, not measured device latency promises. Input remains available while a snapshot is encoded and stored. Later edits cannot mutate that snapshot. Writes are serialized; an acknowledgement covers only the captured edit sequence. A following edit retains pending status until its own transaction commits.

Writes request IndexedDB `strict` durability and wait for transaction completion. Every replacement checks the last acknowledged revision, the owner's source reference, the existing writer guard and capacity. Transaction abort restores the prior checkpoint and reservation. Concurrent writers cannot both replace the same parent revision. A conflict stays visible with download/reopen recovery; there is no clock-based last-writer winner. The complete family-copy layer owns cross-device branching and reconciliation.

The existing ceilings remain 5 MiB per image, 20 MiB of images/previews plus draft reservations across this database, and 100 image/draft slots per owner. Keep and its matching draft reserve the same logical image identity. Browser physical capacity can still reject the temporary write. Original pixels, unresolved drafts and deletion tombstones are never pruned automatically to make room.

The latest successful checkpoint replaces the preceding checkpoint for that draft. This is not an unlimited history of every pen sample. The editor's existing bounded undo/redo history belongs to the open session; reopening rebuilds editable marks from the retained sheet. Kept picture revisions remain immutable and separate.

## Leaving, interruption and recovery

The attended Android workshop tests this boundary by editing a kept native drawing with a second real touch. It interrupts the queued Keep, reopens the acknowledged edit and the original through My Art, and compares their pixels and immutable records. It turns a copy of the original, then verifies the decoded pixels, swapped dimensions and parent digest after reload. A local touchscreen rehearsal exercises the probe. Physical DEV acceptance requires the enrolled tablet’s original private receipt and independent serving readback. [DEV acceptance contract](../development/DEV-EXPERIENCE-ACCEPTANCE.md#attended-android-drawing-workshop)

Normal Close flushes outstanding work. Profile changes are held while a pending checkpoint finishes; the child can then switch profiles. Every callback retains its original owner and editor lifetime. A route transition can finish that still-open owner's checkpoint, but a disposed editor or changed owner cannot commit a delayed write. Visibility and unload handlers attempt an extra flush; recovery does not depend on those events firing.

Reopening a draft verifies its PNG fingerprint and the owner of its source. Sheet drawings can come from two editor paths, one that draws each mark as it is added and one that redraws the whole page. The verifier tries those paths on the editor’s normal canvas and compares each replay with the saved drawing after decoding both PNGs. The editor uses a path only if the dimensions and every red, green, blue and alpha value match.

If the pixels differ, keep the stored picture. For an unfinished page, **Download drawing** in the recovery chooser saves its exact PNG. For a kept picture, **Keep drawing** shows a focused error immediately beside its visible action row and opens **Picture & storage tools**. The action stays beside Done on the saved-picture screen rather than inside More choices. Choose **Download original picture** for the original or **Download this picture version** for a derivative. Source deletion stays blocked while an unfinished derivative needs it.

Discard writes a monotone tombstone in the same transaction that removes the draft and reservation. A stale page cannot recreate that identity. A deliberately preserved concurrent branch must receive a fresh ID. Restoring deletions must retain newer live work or branch it before applying a tombstone; the low-level helper rejects a destructive conflict.

## Transfer and notification contract

The existing transfer/recovery owner composes draft and tombstone records into the complete art graph. It must preserve selected original IDs, source ancestry, movement, games and scenes, and perform the final owner/lifetime guard in the shared transaction. These helpers do not authorize an upload or replace a family/device grant.

| API in `src/drawing/sketch-drafts.ts` | Boundary |
| --- | --- |
| `listSketchDrafts`, `readSketchDraft`, `verifySketchDraft` | Current-profile access; selected reads verify the fingerprint and editable opening verifies replay |
| `checkpointSketchDraft`, `discardSketchDraft` | Guarded, capacity-checked local writes; change event only after commit |
| `checkpointCrayonDraft`, `verifyCrayonDraft`, `keepCrayonDraft` | Original binary source, exact replay, shared checkpoint guarantees and atomic promotion of the acknowledged PNG |
| `portableSketchDraft`, `validatePortableSketchDraft`, `reviveSketchDraft` | Async preparation outside a transaction; owner-free portable data, hash/schema/PNG decode checks; preserves raster when renderer replay differs |
| `portableSketchTombstone`, `validatePortableSketchTombstone`, `reviveSketchTombstone` | Owner-free portable deletion records with explicit destination owner |
| `readSketchDraftRecords`, `readSketchTombstoneRecords` | Read the supplied `meta` transaction, scoped to one owner; do not open nested transactions |
| `writeSketchDraftRecords`, `writeSketchTombstoneRecords` | Join the caller's `meta` and `drawingMetadata` transaction with already-prepared records; reject ownership, identity, ancestry and deletion conflicts |

Prepared-record write helpers are not network validators. A caller must validate portable hashes and bounded data before opening its transaction. The remote admission path must independently enforce its family consent, device, native-format and reviewed-import contract. Old bundle readers must refuse unsupported new fields rather than silently discarding draft state.

`jems-art-changed` is a content-free post-commit notification: `{owner, kind, id, operation, revision?}`. Original image, movement and unfinished drawing mutations emit it. Names, pixels, editable marks and captured images are excluded. It is only a reason to re-read local state. It is neither a remote acknowledgement nor analytics permission. Scratchpad activity does not emit it.

## Qualification

`tests/art-storage-browser.cjs` runs the focused `tests/sketch-draft-storage.cjs` cases against actual Chromium IndexedDB and PNG codecs. They cover transactional quota rollback, retry, captured snapshots, concurrent/stale writers, sibling guards, corrupt/malformed portable data, renderer mismatch, tombstones, source retention and atomic Keep.

The hosted Chromium workshop exercises a real interrupted revision Keep on a disposable profile. It reloads after the final image transaction queues, recovers through the chooser, and checks both PNG digests, the parent pin and the reopened original editor’s pixels. Its protected reader checks the serving release before crediting the household deployed UI observation. [DEV artwork acceptance](../development/DEV-EXPERIENCE-ACCEPTANCE.md#interrupted-keep-and-an-older-artwork-revision-on-household-dev)

`tests/sketch-recovery.cjs` runs `tests/sketch-draft-recovery.cjs` on the built application. It terminates a Chromium renderer while a keyboard drawing gesture is still active, reopens the same browser partition, and compares the acknowledged identity, bytes/hash and editable marks. It also covers offline local saving, visible quota failure, newest-state download, retry, undo/redo, two-child isolation and explicit Keep. The fixture records zero outgoing POSTs and no reward state mutation. Phone, desktop and landscape screenshots use synthetic marks only.

`tests/crayon-draft-storage.cjs`, included in the same storage suite, uses the retained synthetic binary-v1 Pebble fixture to check exact originals, 1/64-pixel continuation, typed source validation, owner-remapped portability, quota rollback, empty drafts and once-only Keep. `tests/crayon-revision-browser.cjs` also runs `tests/crayon-draft-recovery.cjs`: it crashes a renderer during a held legacy stroke, retries a failed replacement, downloads current uncommitted work, reopens a cleared page, interrupts Keep and verifies the final original/derivative bytes and ancestry.

These synthetic browser results are not physical iPad/Android stylus qualification, operating-system power-loss evidence, p99 timing measurements or a device-loss backup guarantee. Supported-browser storage, persistence/eviction behavior, capacity growth and real-device interruption remain release qualification work. The proposed two-second checkpoint and ten-second reopen targets require measurements on the declared device matrix. Authorized family copies and independent service recovery are separate required layers.
