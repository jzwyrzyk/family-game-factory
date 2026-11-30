# Make drawing and saving the complete child journey

**Status:** Accepted for implementation; owner/device acceptance and release separate.

**Recorded:** November 29, 2026 (America/New_York).

**Decision source:** Joseph's tablet-trial feedback in this development conversation, followed by the explicit correction that a lightly used drawing reporting “full” must be fixed. The request authorizes comprehensive implementation. It does not authorize a production release or replace review holds on dependent family work.

## Context

The children wanted to draw but encountered an overloaded palette, difficult manual cutouts, touch friction and a numerical parts editor. Saving and movement required too many unrelated decisions. Repeated fills could reach a hard 24-fill parser limit while the page looked almost empty.

## Decision

Make Draw → Save → Done complete. Present Draw, Erase, Fill, five sizes and one palette. Keep shapes, stamps and other choices behind their controls. Make Undo visible. Support pinch/pan and zoom buttons, with gesture cancellation and exact source-coordinate mapping.

Create native drawings on transparent pixels with white display paper. Attempt conservative paper cleanup for appropriate imports after originals are durable. Keep Undo cleanup and optional Remove/Restore correction. Original pixels, editable sources and earlier references remain immutable.

Offer movement in one simple editor. Circle a region or choose two corners, choose Arm/Leg/Wing, and preview the actual hinged part. Infer a useful hinge, retain direct correction and hide technical geometry. Preserve legacy advanced capabilities and storage compatibility.

Remove the special fill limit and avoid recording no-op fills. Preserve bounded source/resource validation and exact family-copy admission. Improve rendering instead of flattening or silently deleting work to meet a limit.

## Consequences and limits

This replaces the default multiple-media toolbar and mandatory-looking movement progression. Historical media codecs remain readable. New polygon and alpha-mask fields require shared readers before release, strict validation and replay tests.

Paper removal cannot guarantee arbitrary photo segmentation. Saved parts do not expand every scene/game adapter. Emulated touch verifies exercised browser events; another physical tablet trial is required before calling the experience accepted by the children.

[Detailed behavior and acceptance](../drawings/TABLET_DRAWING.md) · [Art Studio](../drawings/ART_STUDIO.md) · [Draft protection](../drawings/DRAFT_PROTECTION.md).
