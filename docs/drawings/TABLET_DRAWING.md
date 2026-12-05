# Drawing that children can keep using

**Direction accepted November 29, 2026 (America/New_York).** Joseph's children enjoyed making their own characters, but the tablet trial exposed too many tools, difficult background masks, a confusing save/movement journey, touch failures and an early “drawing is full” error. This contract replaces the earlier default drawing and parts interfaces. Original-art, ownership, recovery and immutable-version contracts remain authoritative.

## The ordinary journey

**My Art → Draw here → Save → Done.** Saving is a complete outcome. The child can instead choose **Make it move** from the saved picture. Finishing a movement returns to the saved drawing with **Done** available, including when the child reopens an existing movement from the gallery. Naming, categorization, background correction, animation and a new game are optional.

The December 1 mobile refinement makes **Draw here** the first blue-to-purple action, matching Home's Invent a game. **Add a picture** reveals upload and camera; **More art options** reveals collection administration. The saved-art shelf remains visible. In the canvas Save uses the shared primary action; after saving Done is primary, Keep drawing remains beside it, and Make it move is secondary. The disclosures change presentation only; the existing import, owner, draft and exact-art authorities still perform every operation.

The canvas starts with **Draw, Erase and Fill**, five visible brush sizes and one 14-color palette. Shapes, stamps and selection appear only when their picker is opened. One Draw tool replaces the old Pencil/Crayon/Brush/Marker choice; those original tools remain supported in saved editable files. Undo and Redo are labeled actions beside the main task. Drawing options contain naming, page background and other secondary controls.

The first-use invitation is short: make an outline, then fill it. Help and read-aloud remain available without requiring a copied exercise. Main controls use large touch targets and readable text. The canvas occupies the usable viewport; rotation changes presentation, not stored source dimensions or marks.

Pinch changes magnification; two fingers move the view. Plus, minus and Fit provide a simple alternative. A second touch cancels the pending single-pointer operation before navigating. Releasing one finger does not start a stroke. Drawing, fill, shapes, erase and selection use the inverse view transform. Pointer cancellation and lost capture clear the gesture. Zoom is separate from artwork Undo.

After the image commits, the same My Art page shows a focused preview with **Saved!** and **Done**. Editable pictures offer **Keep drawing** beside Done, directly below the picture; **Make it move** is the next optional action. This incorporates the owner's December 1 correction that continuing a drawing was too far down the page. The gallery, welcome banner and optional metadata do not compete with that result. Background controls and More choices start closed. Done returns to the saved picture in the collection; More choices can place the picture in a scene. Reopening preserves the exact saved marks and creates a linked new version when kept. If exact replay fails, the focused explanation appears beside Keep drawing and the original remains downloadable.

## The premature full-page failure

The former parser rejected a sheet after 24 Fill marks, including fills that made no visible change. It also stopped recording a long stroke after 2,048 samples. A nearly empty page could therefore stop accepting work.

The current sheet contract has no fill-specific ceiling. Filling a region with its existing color is a no-op: it consumes neither a mark nor an Undo step. Appending a mark updates a committed raster instead of replaying every earlier mark. Repeated fills reuse an exact region only while preserving flood-fill connectivity; a replacement that joins a neighboring color invalidates the region. Non-fill marks invalidate it too. Historical rendering remains pixel-equivalent.

Source remains editable and bounded: 1,024 marks, 65,536 points in total, 8,192 samples per mark and 2.5 MiB of serialized source. Native family-copy admission uses the same source-byte bound. The existing 5 MiB image and owner/database storage limits remain. A genuine boundary or storage failure retains the last valid drawing and offers truthful Save, Undo, retry or download recovery. Saving does not pretend to reset a source-capacity limit. There is no automatic flattening, deletion of old art or loss of editable marks to create space.

These resource limits are not a progress meter or a drawing-quality judgment. The regression exercises more than 60 real recolors, additional no-op fills, further drawing, Undo/Redo and Save/reopen. Worst-case synthetic replay is measured separately from device latency. Physical tablet performance still needs an owner trial.

## Automatic, reversible background cleanup

New native drawings use a transparent source with a white display surface. The paper is not baked into the PNG. White paint remains real white paint, and filling the whole sheet remains the child's decision.

For opaque paper uploads and older opaque pictures, local automatic cleanup removes connected near-white border paper. The exact original commits first. A useful result becomes a separate derivative with its original ID/hash and a replayable recipe. Clear-edged images, explicitly categorized worlds and already prepared derivatives are not automatically processed again. Empty-paper detection does not create an empty “character.” This is conservative paper removal, not universal photo segmentation.

The saved preview offers **Background → Undo cleanup** and **Fix background**. Undo selects the retained original. Optional correction exposes Remove, Restore, size, Undo/Redo and zoom. Brushes only change source alpha; Restore cannot invent a color or a pixel absent from the parent. Coordinates survive crop, quarter-turn and flip. Deterministic pixel-center masks avoid introducing a browser-dependent antialiasing contract. Live corrections cache committed pixels and apply the current stroke incrementally.

`PictureTransform` retains its v1 shape for old records. Its optional `mask` is strictly bounded and validated centrally. The same renderer/parser serve the editor, local backups, family manifest and isolated native-copy verifier. An old reader lacking this extension must not receive a newly authored mask before reader integration. This work does not resolve the pre-existing cross-browser native-art replay release gate.

If cleanup fails after the original saved, the app says the drawing is saved and offers correction. If an actual picture/rig save fails, it keeps the editor and makes no saved claim. A callback failure after a successful commit cannot create duplicate versions on retry.

## Optional moving parts

**Make it move** opens one editor with the drawing, Arm / Leg / Wing, Undo, Preview and Done. Circle a region, or tap its two corners. Selecting an existing part shows its controls. An automatic hinge is placed at the attachment to the remaining body; Move bend provides direct correction without coordinates or numeric angles.

The star fixture has two independently selected points on the same connected shape. Region selection therefore stores a real polygon, not just a connected-component bounding box. Body and limb layers partition original ink so an arm does not remain beneath its moving copy. At rest, the new polygon layers reassemble the exact original RGBA pixels. The original stays unchanged. Preview uses existing articulated Planck bodies and hinge motors, started explicitly by Preview.

Parts drafts use the existing owner-scoped movement-draft authority. Done creates an immutable saved rig; opening it restores editable regions and hinges. Existing IDs, source hashes, games, scenes and old physics stay compatible. Earlier rigs requiring historical extraction semantics keep the explicit advanced editor. More options preserves fuller tools rather than rewriting old rigs.

A selected region is the child's choice, not semantic recognition. Arbitrary photographic anatomy, hidden pixels and seamless skinning are not inferred. Existing destination compatibility remains: articulated physics is demonstrated in the movement playground and supported Rally configurations; a scene using a composite picture does not acquire independent limb simulation merely because its source has saved parts.

## Implementation and evidence

| Concern | Implementation | Required regression |
| --- | --- | --- |
| Canvas and capacity | `paint.ts`, `workspace-engine.ts` | `drawing-capacity.test.ts`, `drawing-workspace-browser.cjs` |
| Cleanup and interrupted save | `background-editor.ts`, `picture-transform.ts` | `tablet-art-journey-browser.cjs`, existing picture/replay tests |
| Simple parts and polygons | `child-parts.ts`, `part-selection.ts`, `model.ts`, `segmentation.ts` | `child-parts.test.ts`, `child-parts-browser.cjs`, existing drawing/physics tests |
| Focused save result | `studio.ts`, `studio.css`, `picker-create.ts` | Actual Draw → Save → Done, upload → cleanup → Undo, and viewport checks |
| Family-copy admission | `server/beta/native-art.ts` | `artwork-native-validation.test.ts`, including real source above the old 1 MiB bound |

Run `npm run test:tablet-art` after building the real app. These tests also belong to ordinary art/creative CI. Synthetic browser results, physical iPad/Android use, child comprehension, a deployed private DEV preview and production release remain separate evidence. The PR delivery record must say which have occurred.

The isolated background-editor fixture keeps the approved Creative Studio CSS
image URLs external to its JavaScript/CSS bundle and serves their actual bytes
from `public/` through the shared local browser server. It decodes the approved
scene illustration before exercising cleanup, exact-original retention, touch,
failed-save recovery and profile isolation. Missing public assets must fail this
fixture rather than being replaced by an HTML fallback or a placeholder image.
