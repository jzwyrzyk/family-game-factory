# Dedicated Create and Practice thumbnails

December 1, 2026 (America/New_York). Candidate artwork for owner review.

![Exact exported thumbnail pair at review sizes](thumbnail-review.png)

This is an asset size board made from the exact 256px lossless WebP exports, not
an application screenshot. White and lilac are the current destination surfaces.
The board shows 48, 56, 66 and 96px reductions; the current destination component
uses 56px desktop, 66px phone and 70px tablet image widths.

## Selected art and reuse

- `creativeStudioTile`: two connected blue/purple arrow commands.
- `practiceTile`: `1 + 1` and `Aa` for both Math and English.
- [Canonical brand contract](../../README.md#feature-thumbnails).
- [Exact prompts, sources and exported hashes](../../feature-thumbnails.json).

The large Creative Studio dragon/code illustration and intro background retain
their existing bytes and roles. Both existing Practice creative activity links
inherit the Create thumbnail through the registry. The generic Practice building
blocks are replaced only at the learning destination. The retained Menu/action
icons and child-authored scene previews have separate purposes.

## Integration with the ongoing interface work

**PR #281 remains the sole implementation owner for shared buttons and progressive
disclosure.** This asset increment is based on its `ee8b746e2db9331454f6796a60e95a3aa35bb98a`
head. Local application checkpoint: `9d7b203caecf4dcdcc507d274846e54fcd2bcbd1`.
The review-board addition changes documentation/evidence only after that checkpoint.

The owner's additional normal-game-screen screenshot shows several competing
actions, uneven label wrapping and multiple adjacent navigation/control groups.
Carry that observation into #281's existing one-clear-action and progressive
disclosure work. This increment supplies no alternate button CSS or layout, and
does not include the private screenshot.

## Verification and limits

- Production build/typecheck passed.
- Existing `design:check` and four `design:test` cases passed.
- Brand integrity verified all 71 registered public files, retaining logo and hero identities.
- Documentation check passed with zero errors/reminders; diff whitespace check passed.
- Independent source review confirmed registry propagation and unchanged buttons,
  layouts, callbacks, learning/game logic, saved work and private artwork.
- `review:build` packaged 401 assets from the local application checkpoint.
- Static asset inspection found the principal shapes readable at review sizes.

The existing browser command could not launch: the system Chromium wrapper lacked
its executable, and the installed Chromium was then denied its Unix socket by the
execution environment before any assertion. No browser assertion was bypassed.
Actual composed-page browser review remains pending in the existing #281 lane.
`check:changed --base ee8b746e2db9331454f6796a60e95a3aa35bb98a --plan` selected full
regression for shared registry/host impact; that full run is not claimed here.

These are prepared assets and source, not a merged/deployed release or owner/device
acceptance. Earlier #281 CI/preview receipts do not qualify the new source. Integrate
the asset increment once through #281, then qualify and review that combined source.

## December 1 collation review

The owner subsequently authorized collating this asset increment with PR #281 and
carrying the qualified result to stable DEV. On exact thumbnail source
`895fa002343b0c1325c819a16f93bbced80e9374`, a working headless Chromium executable
allowed the previously unavailable composed-page review. Home and Practice decoded
the registered thumbnails at phone, tablet and desktop widths with no horizontal
overflow or runtime errors. Homepage entry, child modernization, the design
contracts and the full four-viewport design-gallery/browser checks passed. The
original blocked launch above remains a separate observation.

The accompanying ordinary saved-game feedback is implemented in PR #281's existing
progressive-disclosure route: short Play / Keep / Help / More controls, direct
Game / My ideas navigation, and optional scene/art/version actions inside More.
It uses the shared action system and leaves the thumbnail assets unchanged.
The [current delivery ledger](../../../../DELIVERY-STATE.md) records the source and
scope of the independent phone/desktop interaction review. Final integrated CI,
private-preview qualification and stable DEV deployment require their own receipts.
