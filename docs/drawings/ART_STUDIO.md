# Art Studio: draw it, develop it, reuse it

## Editable drawing workspace

**Draw here** opens a private drawing page. New portrait phone and tablet screens up to 1024 CSS pixels wide get a 560 × 800 page. The phone keeps quick colors beside the paper and opens the full supplies tray on request. Other new pages use 900 × 560. Reopening preserves the selected page’s dimensions. Children can draw immediately, choose an optional Character, Thing or World invitation, or keep Anything. Choosing an invitation sets the initial collection on the same save as the picture. The optional subject field in My Art accepts a child's own description, including an invented word.

The first tray for Pre-K and kindergarten has a crayon, eraser, circle and a Jems stamp. Grades 1–2 also see the pencil, brush and expanded tools. The palette has 18 named colors and a custom color picker. Grades 3–4 start with page options expanded. More tools, colors and page options are reachable at every grade. The artist can draw with a pointer, pen or keyboard, fill a connected region, place shapes and labeled Jems stamps, select and move marks, resize them, change paper transparency and undo edits. Focus on paper hides the supplies. Show tools brings them back. Stamps use the approved blue, mint and gold gem artwork.

**Keep my art** writes an ordinary PNG with a bounded editable sheet in the private ancillary `jeMS` chunk. The versioned sheet contains the chosen colors, sizes, pressure samples where provided, ordered marks, stamp choices and paper setting. The PNG's original file hash covers both raster and editable data. Before reopening its marks, the editor verifies that replay reproduces each decoded RGBA channel in this browser. Earlier binary `jeMS` crayon files reopen in their original stroke editor with erase, undo and redo. This preserves their 1/64-pixel coordinates and compact encoding. If another browser renders the strokes differently, the saved picture remains available for export, games, scenes and Picture tools. The original rendering browser may still reopen the editable source. [Crayon revision checks](../../tests/crayon-revision-browser.cjs) Sketches use the existing private drawing store, transactional quota, permissions, backup and restore. Upload and camera files retain their exact input bytes. Unknown editor versions and unsupported source data still open as pictures. Raster-only pictures created before this feature retain their existing trim, turn, crop and movement actions.

**Keep drawing** opens the selected sheet again. Saving creates a new original-byte record linked to the selected parent and hash. Earlier versions remain available, including their raster rendering. Undo history is bounded to 48 states for the open editing session. An explicit Clear page can be undone. Keeping first stages the bounded page in the private drawing database. An interrupted save can be resumed through Draw here. **Keep this picture** finishes saving the exact staged PNG directly. Resuming restores the selected source revision, name, paper and marks. Discard requires an explicit confirmation. A successful save consumes its pending entry in the same transaction as the immutable PNG write. A page can contain 256 marks, 24 fills and 24,576 points, with up to 2,048 points per freehand mark. Storage enforces the existing 5 MiB per image limit. The reusable paper model has no owner or storage authority. The separate Learning Workspace scratchpad keeps its existing temporary lifecycle.

Synthetic Chromium checks exercise keyboard creation, a failed write followed by a successful retry, real output alpha, exact original retention across version edits, and reopening restored editable pictures. Desktop, phone and landscape screenshots show the same synthetic rocket created through the drawing controls. Physical stylus calibration and child usability require device and participant qualification. [Recovery test](../../tests/sketch-recovery.cjs) · [Desktop](evidence/connected-paper-desktop.png) · [First phone page](evidence/connected-paper-first-page.png) · [Phone](evidence/connected-paper-phone.png) · [Portrait focus](evidence/connected-paper-focus.png) · [Landscape focus](evidence/connected-paper-landscape.png)

The compatibility browser test opens a synthetic PNG written by the original binary editor at `dc1dba8a6c4d139ca887aaf3f8bc1eb622d7ecfb`. A clean build of `1167a30fe91ba6ce8420383befbcd4fc6882b7c7` reopened it, undid and redid its erase stroke, saved and reopened an opaque child revision, and retained the uploaded parent bytes. It also refused mismatched raster/source pairs in both binary and current formats. [Reopened crayon sheet](evidence/connected/legacy-crayon-reopened.png) · [Browser check](../../tests/crayon-revision-browser.cjs)

Game ideas now accept a role and exact picture version from this shelf. A local sample can render the four synthetic review drawings. [Game art protocol](../game-art/README.md)

## My Art navigation and preserved visual reference — November 25, 2026

**My Art** is the canonical destination in Home and Menu → Make. The original **You drew it. Now let’s play.** heading, gem illustration, gradient panel, Upload a drawing / Take a photo / Draw here arrangement and collection remain the visual reference. Readability is improved without replacing the composition or assets. Optional picture controls in a game/scene open the same library and offer an owner-bound return to that activity. Scene links use **Creative Studio**. Original pixels, derivatives, exact references, camera/upload and private storage contracts below are unchanged. See the [modernization decision](../decisions/2026-11-25-child-experience-modernization.md). Earlier placement descriptions below are historical where they differ.

On the saved-picture screen, **Make a scene** explains where the picture can jump or say something. The scene editor owns those actions. **Say** places the child's text in a speech bubble.

**Source scope:** Art Studio from merged [PR23](https://github.com/jzwyrzyk/family-game-factory/pull/23), November 19, 2026 (America/New_York). This contract describes source behavior, not production deployment. The accepted direction is recorded in [the Art Studio decision](../decisions/2026-11-19-private-art-studio.md). [Delivery state](../../DELIVERY-STATE.md) records its merge receipt and keeps the subsequent first-creation integration acceptance separate.

## The experience

Art Studio is an owned creation space in the current Jems shell. Enter from **Menu → Make → Art Studio**, **My Games → Art Studio** beside **Invent a game**, an idea's **Use my picture** action, **Create & code → Art Studio**, the legacy saved collection, or `?art=1`. These are subdestinations of creation in the compact My Games / Create / Menu shell, with the existing saved-draft, learning and ownership guards. Grown-ups can open the selected player's art from the existing backup settings.

**Entry correction, November 20, 2026:** the home action appears before the game catalogue. In the [guided chat creation flow](../decisions/2026-11-20-guided-chat-creation.md), the new idea's **More choices → Use my picture** action opens the same guarded Art Studio route; that same control appears in the existing game’s **More → Use my picture** tools during dedicated play. Exiting play restores its ordinary placement. The disclosure starts closed so optional picture tools do not crowd the child's current question. This supersedes the earlier always-visible composer placement while keeping a discoverable, tested path. Local Art Studio and Create & code install before the background builder-configuration request; a delayed or unavailable workshop cannot hold their routes behind a network response. The configuration request has a 10-second bound and can update readiness without replaying the initial route, replacing the current owner or submitting a build.

The [first-creation entry](../child-journey/FIRST-CREATION.md) recognizes saved private art as existing creative work even before a game or scene exists. Its presence check respects the active owner and keeps the ordinary home available when art storage cannot be read; it creates no progress or guidance records.

1. **Bring in an idea.** Upload a PNG/JPEG, use the camera file picker, or draw on a local canvas. Every picture has its own original bytes, hash, name and profile owner.
2. **Keep an art collection.** Search by name, filter Characters/Vehicles/Things/Worlds, rename and categorize. Thumbnails show real saved art. Archived art is hidden from the ordinary shelf but still resolves in existing adventures.
3. **Prepare the picture.** Crop, turn, flip and optionally remove connected white border paper. Undo/Redo operates on the edit. Saving creates a new PNG derivative linked to the original; no original image is rewritten. The working copy is bounded to 1600 pixels on its longest side; the original retains its full bytes.
4. **Give it movement.** Correct the local suggestions, add/remove/move/resize parts, choose roles, and test real motion. Advanced controls expose outlines, parenting, hinge placement, brush-mask erase/restore and numeric geometry. Touch, pointer and keyboard controls work on the same model. Suggestions are disclosed as guesses. The editor and runtime use the decoded source image's width/height and one physical scale, preserving rectangular-image proportions; designs outside the bounded physics range receive an explicit correction message.
5. **Save and reuse.** Each saved movement design has an immutable ID and parent revision. Draft recovery is separate from choosing a saved version. Open the selected original or movement design in a new Create & code scene, or create a saved Junkyard Rally game from a car design.

After an upload/photo import, local drawing save or edited-picture save, the newly selected artwork receives focus. Narrow screens scroll its details into view. Drawing and picture dialogs finish closing before focus moves; owner, page and selected-art checks prevent a stale save callback from moving focus in another player's work.

## Later web-journey and menu integration

The owner requested these corrections first and the broader navigation integration later. The compact menu provides **Make → Art Studio**. Preserve the corrected entry module and the optional **More choices** placement when integrating later branches. `src/studio/art-entry.ts` retains the existing `studioArt`, `studioArtShortcut`, `studioUseDrawing`, `creationArtStudio` and `collectionArtStudio` IDs and uses the host's existing guarded Art Studio callback. `?art=1` and `FG.artStudio.open` remain compatible; no upload handler or art store is duplicated.

When combining the menu branch, connect its **Art Studio** action to the same guarded route and mark that menu destination current while the art page is open. Preserve the separate child-interface text/typography changes and selected-maker imagery; these corrections do not replace that work. Recheck menu open/close and focus, first-visit entry, return to the original game/scene, owner changes, required-learning and failed-save guards on the combined source. A prepared branch does not establish that this combined menu is deployed.

The source [gold standard](GOLD_STANDARD.md) still requires visible artwork fidelity, inspectable assumptions, purposeful real movement and recoverability. This branch does not claim universal drawing recognition, broad photo segmentation accuracy or observed child enjoyment.

## What the integrations actually do

| Destination | Binding and behavior |
| --- | --- |
| Movement playground | Part outlines, masks, roles, parenting and pivots drive bounded local physics. Car wheel/chassis geometry determines actual colliders and suspension; non-car roles create real joints and controlled movement. |
| Junkyard Rally | A new saved game revision contains `drawingRigId`. Runtime context carries the exact ID. Mechanic edits, history and copies retain it. The physical adapter accepts one body, two attached wheels and fixed body decorations; extra independent parts require a supported design before Rally can run. The original pixels and transparency of overlapping fixed decorations remain intact. A missing design blocks driving and asks for its art to be restored; it cannot silently use a stock car or the newest global selection. |
| Create & code | A trusted private-art reference pins either original picture identity/hash or rig identity/assembly hash. The renderer resolves it only for the scene's active owner. A rig becomes a transparent composite actor controlled by the existing motion/story/event blocks. Separate limb physics remains in the movement playground and Rally. |
| Existing scenes and imported generated companions | The local editor can add private art after the scene is opened. Generated scene manifests remain restricted to the reviewed bundled catalogue. The private IDs and image bytes do not become model inputs or assets readable by untrusted generated code. |
| Learning, rewards and parent reports | Native games and scene playback retain their existing trusted learning gates. Uploads, drawing edits and saves introduce no new learning score or reward category. Existing scene challenge results keep their original provenance and assistance rules. |

Changing a library picture's metadata or saving a later rig does not rewrite earlier game or scene references. A new use is explicit. The legacy `activeRig` pointer remains a picker convenience, never the authority for a saved Studio game.

## Storage and lifecycle

`family-private-drawings-v1` is upgraded in place to database version 3, with stores for originals, rigs, drafts, selected legacy rig, usage, migration metadata and the regenerable drawing catalog. Existing original records remain compatible. Metadata and previews page separately from original bytes, which are read when selected or explicitly backed up. While a prepared native or scene authority exists, physical deletion is blocked under the shared maintenance lock because the legacy usage index cannot prove all references; Archive remains available and preserves original bytes. The old draft PR's separate rig database is read once for compatible migration; it is not erased. When native database inventory is available, an absent legacy name is not opened merely to discover absence; inventory failures remain visible. Existing databases and browsers without that inventory API retain their validated legacy reader.

- PNG/JPEG headers, actual decode, maximum byte count and dimensions are checked. Originals retain their hash. Upload decoding is local.
- Profile identity and the shared source-writer guard are rechecked after asynchronous work and before mutation. The temporary adult profile uses its distinct owner identity. A late decode or save cannot insert art into a newly selected player's view.
- Quota, ownership, parent/source linkage and related writes share an IndexedDB transaction. A failed import does not leave partially added source/rig records.
- Drafts persist editable assemblies without promoting a version. Undo/Redo and pointer cancellation preserve meaningful history. Save and close handle pending draft writes; failed saves remain visible.
- Creating a Rally game stages its native revision and Studio notebook reference together. A synchronous notebook-save failure compensates the native write while it still belongs to that operation; the retry creates one linked game with the chosen immutable rig. Previously retained unlisted Rally games remain recoverable without replacing their IDs or drawing bindings. The supplementary art-usage index cannot hide a saved game. The PR166 branch adds a durable exact-image undo journal for this native/notebook operation under the shared writer lock, with startup reconciliation; the drawing database retains its separate IndexedDB transactions. See [storage recovery](../storage/README.md) for limits and source status.
- Archive preserves storage and all references. Permanent removal rejects retained dependencies, including derivative sources, usage records and saved scene/native-game history. A separate original remains exportable.
- Image previews and decoded private canvases are discarded on profile/view changes. Runtime resolution never fetches an arbitrary external URL.

Limits are explicit in `src/drawing/library.ts`: 5 MiB per image, 4096 pixels per dimension, 20 MiB of image/preview storage, 100 drawings per owner, 200 saved rigs per owner, bounded design storage and 64 MiB portable bundles. Archiving does not free the bytes; the UI says so when capacity is reached.

## Backups and transfers

The existing family progress JSON continues to contain learning, game and scene records. Art remains a separate compatible downloadable bundle. Parent complete recovery copies additionally capture original bytes, rigs, active prepared records and recovery metadata together, with integrity validation, preview and safety rollback. The legacy progress file alone is not a complete image backup. Separately approved cloud recovery stays disabled by default.

| Action | Result |
| --- | --- |
| Download my art library | Exact originals, derivative lineage, movement revisions and drafts for this player. No credential or shared cloud URL. |
| Open an art library | Validates the entire bundle, then creates additive copies with new local IDs and the selected owner. Existing work remains untouched. |
| Restore art for saved games | Validates the entire bundle and restores its original IDs for the selected player. An existing ID must already be byte/geometry-identical and belong to this owner; conflicts reject the transaction. Existing metadata and newer drafts are not overwritten. |
| Download scene & artwork | One portable file containing the scene and the exact original/rig assets it needs. Import validates scene and art, remaps both together and creates a new scene. A later scene-save failure reports that imported art remains available rather than claiming that the scene saved. |

To move family progress and its art: download progress and each relevant player's art library; restore progress on the destination; select the matching player; use **Restore art for saved games**. To move a standalone scene, use its combined scene/art file. Backups contain private artwork and should remain private.

## Source map and acceptance

| Area | Source / meaningful checks |
| --- | --- |
| Entrances and offline startup | `src/studio/art-entry.ts`, `art-entry.css`, `ui.ts`; `tests/art-entry-readiness.cjs` checks the phone home/composer entrances, pending/rejected configuration, actual upload/drawing save, late readiness and profile isolation |
| Dedicated library and picture tools | `src/drawing/studio.ts`, `studio.css`, `picture.ts`; `tests/art-studio-browser.cjs`, `tests/picture-tools-browser.cjs` |
| Original storage, rigs, drafts, transfers | `src/assets/private-drawings.ts`, `src/drawing/library.ts`, `store.ts`, `transfer.ts`; `tests/art-storage-browser.cjs` |
| Parts, segmentation and physics | `src/drawing/model.ts`, `segmentation.ts`, `playground.ts`, `rally.ts`, `src/quality/physics.ts`; `tests/drawing-engine.test.ts`, `tests/drawing-engine-browser.cjs` |
| Exact native revision bindings | `src/factory/workspace.ts`, `src/studio/adapter.ts`, `src/runtime/`; `tests/drawing-bindings.test.ts` |
| Local scene integration and portability | `src/creation/private-art.ts`, `projects.ts`, `stage.ts`, `ui.ts`; `tests/creation-private-art.test.ts`, `tests/creation-private-art-browser.cjs` |

Acceptance uses synthetic pictures in the real production browser bundle. It checks original preservation, real alpha-mask/geometry consequences, private storage, profile changes, version reuse, corrupt/oversized imports, camera/drawing entry points, missing-asset recovery, game/scene playback, portability, mobile reflow and zero image POSTs. See the [scoped evidence record](EVIDENCE.md). Synthetic fixture tests and emulated touch do not establish real iPad/Android camera behavior, battery performance, universal segmentation or learning efficacy. See [the staged program](PROGRAM.md) for the still-separate research work.

Historical editable crayons used two coordinate scales under a single format tag. The reader replays each supported interpretation against the retained original pixel content before opening the marks for editing. An unverified rendition cannot overwrite the retained original.

In **All my art**, movement versions stay in saved order after you play an older path. **Recent** sorts by the time a drawing or movement was last used. Selecting the same picture again returns focus to its details and keeps the role and instructions you have entered. A delayed library read checks which picture is current before updating those controls.

Shared host presentation now consumes the [central design-system foundations](../design-system/README.md). Existing feature controllers, ownership, saves, original artwork, assessment and rewards remain authoritative; the [migration inventory](../design-system/INVENTORY.md) distinguishes adopted components from pending template work.
