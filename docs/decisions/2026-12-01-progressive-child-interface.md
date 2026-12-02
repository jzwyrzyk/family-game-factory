# Show the current task first on mobile and across jems

**Status:** Accepted owner direction; implementation candidate in PR #281. Deployment and physical-device acceptance require their own receipts.

**Source:** December 1, 2026 (America/New_York) owner review of the private DEV preview. The phone Math checkpoint placed a supplementary ten-frame ahead of the answer; holding game controls opened a text-copy menu; the explorer menu exposed all profiles and learning configuration. The owner asked for the least necessary view throughout Math, English and the app, consistent buttons and fonts, and a clear blue/purple drawing action matching Invent a game.

## Decision

1. Show the active task, essential content, useful status, one intended next action and a visible exit. Supplementary tools, help, import options and administration appear after an explicit disclosure. Real errors and required stimulus content remain immediate.
2. Show only the current explorer in the child header at every width. Its control opens a compact switch list. Keep the full current name readable. Use one guarded Parent Center learning form for grade and difficulty; remove the duplicate editor and grade metadata from the ordinary child menu.
3. Share the standard action typography, targets, borders and blue-to-purple primary gradient. Home's Invent a game and My Art's Draw here use the same treatment. Keep secondary and quiet actions recognizable. Preserve specialist portraits, destination cards, drawing controls, game worlds and instructional selected states.
4. Start ordinary numeric Math with its question, number entry and Check answer. Text-sufficient make-ten and missing-addend tasks join the existing explicit authored-item allowlist. Keep essential counting diagrams, shapes, clocks, fractions, charts and early-learning pictures visible. Math tools, Number pad and Scratchpad remain available without advancing or replacing the attempt.
5. Apply the same hierarchy to English. Retain required passages and early instruction-delivery choices, keep Read with me discoverable, and place supplementary directions, hints and examples within one shared Help disclosure. Undo/Clear appear when there is work to revise. Opening Help alone does not count as receiving assistance.
6. During a native game's checkpoint, give the workspace the available play area. Its own exit and Help replace the repeated game heading and editing toolbar; fullscreen moves into Help and restores afterward. Preserve the DEV environment banner, paused game, attempt, required navigation rules and focus recovery.
7. A held native game button must control the game without invoking browser text selection, dragging its icon or opening a context menu. Suppress those behaviors only on control labels/native game buttons. Preserve ordinary text selection, editable text, keyboard input, pointer capture, cancellation, release outside the button and a fresh subsequent press.
8. My Art starts with Draw here, then a disclosed Add a picture and the existing saved drawings. More art options contains search, categories, selection, archive, transfer and backups. Save/Done is the clear primary within its own stage; Keep drawing stays beside Done and Make it move remains optional.

## Collated ordinary workspace and thumbnails

The owner's subsequent thumbnail-chat review and instruction to collate, merge and release to DEV exposed the ordinary saved-game workspace as another consumer of this principle. It had competing actions and small navigation labels outside fitted play. The same release moves optional scene/art/version actions and saved-version details into the existing More disclosure, uses short readable task actions, and keeps Game/My ideas reachable on phone and desktop. This uses existing controller callbacks and shared action tokens. The compact early-profile Create label is retained so the longer grown-up handoff wording cannot overflow the global navigation.

The dedicated connected-arrow Create and `1 + 1` / `Aa` Practice thumbnails are incorporated from PR #284 through the existing artwork registry. They preserve the large Creative Studio hero and add no second button implementation.


## Alternatives considered

Keeping the old large Math picture and shrinking labels would preserve clutter and violate readable child typography. Hiding every picture would remove information needed by early learners and diagram-dependent tasks, so the implementation uses explicit item contracts. A second profile submenu would add an unnecessary step; the current-explorer control opens the switch list directly. Keeping two learning editors would preserve duplicate parent configuration in a child menu. Applying a gradient to every button or Pal portrait would erase useful hierarchy, so standard actions receive explicit roles while specialist controls retain their presentation.

The earlier proposed Creative Studio palette/sequence rearrangements remain separate options. This change improves its shared standard actions and fonts; it does not claim owner selection or delivery of a new three-column editor.

## Boundaries and acceptance

No child artwork is regenerated, uploaded or replaced. Existing exact-byte originals, immutable revisions, draft recovery, profile boundaries, parent authority, early-grade build gates, independent/assisted evidence, required checkpoints and optional Practice exits remain authoritative. No provider, consent, funding, generated-runtime archive or deployment policy changes are included.

Validate the actual application at 320px and 390px as well as tablet/desktop, expanded Help, import and saved states, profile/name changes, keyboard focus, held/cancelled touch controls and actual gameplay consequences. Browser automation demonstrates tested geometry and behavior; it does not prove the user's Android browser-chrome behavior, physical-device audio, child comprehension or live family recovery. Publish a source-bound private preview for owner review; retain the distinction between the candidate preview and stable DEV.

## Related contracts

- [Child interface](../brand/CHILD_INTERFACE.md) and [design system](../design-system/README.md).
- [Learning workspace](../learning/LEARNING_WORKSPACE_STANDARD.md) and [Practice/minimal tools](2026-12-01-practice-choice-and-minimal-tools.md).
- [Homepage](../homepage/README.md), [fitted play](../homepage/PLAY_VIEW.md) and [native game quality](../GAME-QUALITY.md).
- [My Art](../drawings/ART_STUDIO.md) and [tablet drawing](../drawings/TABLET_DRAWING.md).
- [Earlier profile placement decision](2026-11-21-profile-play-and-reading.md), superseded only for the child-menu learning editor and grade visibility.
