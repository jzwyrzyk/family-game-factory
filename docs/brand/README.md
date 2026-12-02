# jems — web identity and product implementation

> **Current visual contract: owner-approved library v1.2.** Use [the library integration contract](LIBRARY_V1_2.md) and [ADR0009](../decisions/0009-approved-brand-library-v1-2.md) for the current identity, maker rank portraits and licensed fonts. PR33/PR34 notes below preserve earlier provenance. [Delivery state](../../DELIVERY-STATE.md) records application integration and validation separately; owner acceptance does not recertify the original traced SVG as a native vector master.

The selected public-facing brand is **jems** (lowercase), with a faceted **gem and central wrench** mark. The brand is intended for children who invent, reason, solve, make and play; parents should see confident STEM/creative problem-solving, not an AI toy that designs everything for the child.

## Approved color system
| Token | Hex | Function |
|---|---|---|
| Ink | `#0B1E3B` | headlines, body text, dark UI |
| Gem Blue | `#2E6BFF` | primary action, navigation emphasis |
| Spark Purple | `#8B5CF6` | imagination, active details |
| Build Mint | `#22D3A6` | building, successful progress |
| Idea Gold | `#FFC24D` | idea sparks, rewarding emphasis |
| Play Coral | `#FF5E7A` | playful accents, not alone for errors |
| Cloud | `#FFF7EE` | warm surfaces |
| Soft Lilac | `#E6D8FF` | surfaces, secondary emphasis |

Avoid using pastel colors as small text on white. Maintain readable navy text on mint, gold, coral, and Cloud. The approved v1.2 interface uses locally bundled, licensed **Nunito** for rounded headings and **Inter** for body/interface text, with system fallbacks and retained OFL notices. The logo remains its supplied outlined artwork and is never typeset in either font. The earlier guide's “Poppins Rounded” label did not supply an installable font; it is not the current interface font contract.

The optional [Mind Your Jems arcade](../mind-your-jems/README.md) keeps the approved outlined jems logo while using locally licensed Fredoka for game-specific typography. Its layered character/world artwork must be reviewed against the approved storyboard and real browser output before accepting baselines.

## Logo
`public/jems-mark.svg` and `public/jems-logo.svg` retain the supplied faceted gem/wrench layout and traced lowercase wordmark. The current approved revision removes only the specific three short rays above the gem; the single four-point wordmark sparkle, open-ended white wrench, facets, tagline and palette remain intact. Copy the current supplied variants exactly at their existing URLs, with the [identity lineage](art-library/identity/revision-manifest.json). These SVGs originated as reconstructed/traced implementations of raster references; the controlled edit does not change that provenance. Never regenerate, typeset, stretch, skew, recolor, filter or add shadows to the logo.

## Cross-surface implementation
- Homepage, returning-player strip, six Factory Favorites, game workspace, chat composer and version shelf.
- The [illustrated making journey](GEM_PROGRESS.md), cosmetic character picker and saved-progress popups; source and release status remain scoped to [PR #57](https://github.com/jzwyrzyk/family-game-factory/pull/57).
- Parent Controls, My Powers, Math/Language Arts checkpoints, error/success notices, profile controls and optional offline update notification.
- PWA manifest, icon, document title/metadata and original legacy Arcade escape route.
- The shared approved SVG sprite supplies functional icons across existing host and game controls, with text labels, keyboard focus and dynamic states preserved. All five Gem companion poses and saved/build/reconnect spots follow the real state map in the library contract.
- Product messaging: **Create. Solve. Build. Play. Grow.** Child creates/decides; jems is a helper. **Send to jems** sends a typed message; **Speak** is the microphone action.
- CSS lives in `src/brand/jems.css`; existing physics and learning logic, isolation, storage keys and privacy gates remain unchanged.

## Release gates
1. Review the exact candidate against the owner-approved v1.2 art: current ray-free logo and retained sparkle, companion family, preserved factory artwork and original chosen-maker rank portraits. Keep historical source-board provenance distinct from current approval.
2. Desktop/mobile UI checks, keyboard/screen-reader, zoom and reduced motion.
3. All current Math, Language Arts, game, Studio, wait and safety regression suites must pass on the exact head.
4. Branding **does not** grant approval to publish the website, enable AI services, process private child data, or launch a public family service. Preserve existing P0/owner gates and a manual Pages deployment.

## Supporting artwork & semantic tokens
The brand extends beyond the header. [Library v1.2](LIBRARY_V1_2.md) supplies the current exact SVG identity, locally served Gem companion and factory artwork, functional icons, fonts and shared interface states. The unchanged native human/gem atlases retain their separate [artwork contract](achievement-art/README.md). Existing asset URLs and compatibility aliases remain stable; the documented ray removal is the only authorized identity geometry change.
- `jems-logo.svg` — approved-style gem + outlined lowercase wordmark lockup; `jems-wordmark.svg` is the isolated vector signature
- `jems-mark.svg`, `jems-mark-monochrome.svg`, `jems-mark-inverse.svg`, `jems-app-icon.svg` — colored mark, single-color, reversed and installed-app variants
- `jems-sparks.svg` — restrained gold/purple idea accents; `jems-blocks.svg` — modular makers' building pieces
- `jems-clouds.svg` — lilac ambient shapes for welcoming/empty states
- `jems-facets-pattern.svg` — optional colorful geometric facet motif (don't wallpaper the learning surface)
- `arcade-icon.svg` stays an alias for legacy references while using the same approved mark; the HTML explicitly declares `jems-mark.svg` as favicon and the PWA manifest prefers the dedicated square `jems-app-icon.svg` as its installable icon

Use **Ink** for readable copy, **Cloud/white** for most surfaces, **Soft Lilac** for softly selected sections, **Gem Blue/Purple** as accent identity, **Mint** for building/progress and **Gold** for limited sparks. Coral is a playful accent and must not serve as the only indicator of an error.

**Accessibility note:** Raw `#2E6BFF` with white text is approximately 4.50:1, marginal for small type. Do not rely on this minimum through gradients or antialiasing. The *palette remains unchanged*; the semantic `--jems-action-blue: #195FD0` is used for small white button text (~5.85:1) and `--jems-action-purple: #7136C9` is an accessible darker purple. Do not use light pastels as text on white.

### Where the identity is applied
| Experience | Brand expression | Intensity |
|---|---|---|
| Navigation and header | Exact mark/outlined lowercase wordmark, Ink, lilac selected pills | Low |
| Studio homepage | Cloud/lilac atmosphere, faint cloud/blocks/spark graphics, accessible blue→purple creation action | Medium |
| Creative Studio | Layered paper-cut scene for the welcome; dedicated connected-arrow mark for compact destinations | Illustrated welcome; simple thumbnail |
| Six Factory Favorites | Distinct game art, quiet white frames, lilac hover/focus, readable Ink metadata | Low |
| Saved projects, versions, background builds | Mint continuity border, gentle facets, Ink build shelf, accessible statuses | Low |
| Making journey and character choice | Bright white page, four evolving character/gem stages, short labels and truthful earned/preview states | Illustrated hero; restrained controls and popup |
| Shared Rewards | Approved gem art and exact selected-maker thumbnail, lifetime gem total, readable next milestone and earning actions | Calm white/lilac page; compact nonblocking earned-gem popup; see the [Rewards contract](../rewards/README.md) |
| Conversation/voice | Quiet Gem companion states, subtle lilac child bubbles and mint reflections; separate Send and Speak | Low |
| Math/Language Arts/My Powers | Blue or mint frame accents; purple selected controls; do not decorate the question text | Minimal |
| Grown-up controls, backups, privacy | Calm cream/white panels and clear focus/contrast, no cartoon takeover | Minimal |
| Legacy Arcade, favicon/PWA/offline | Same tokens, identity and mark with legacy behavior unchanged | Low |

**Non-negotiable restraint:** Graphics never obscure text, hijack input focus, displace playable game media, degrade 390px mobile first-action visibility, or animate while reduced-motion is requested. Branding must never claim educational mastery or model availability not supported by the product.

The making journey's **Gem Master** label describes saved creation cycles, not educational mastery. Both Spark and Nova have the same progression and are presented without gender labels. See the [evidence and UI contract](GEM_PROGRESS.md), [decision rationale](../decisions/0008-cosmetic-making-journey.md), and [review artwork](achievement-art/README.md) before changing those surfaces. Ordinary Math/Language questions and grown-up controls retain the calm treatments above.

## Creative Studio

| Term | Meaning in jems |
|---|---|
| **Creative Studio** | The place to build 2D scenes and make characters move with coding blocks. |
| **Scene** | A world, its characters and the actions the child gives them. |
| **Coding block** | A piece the child puts in order to give a character an instruction. Use short action names and familiar symbols. |
| **My scenes** | The child's collection of saved scenes. |

The illustration makes both parts of Creative Studio visible. Layered paper-cut scenery establishes the 2D world. A single character in motion and a row of arrow blocks show what a child can make happen. Use tactile matte shapes, a clear silhouette, Soft Lilac and mint with restrained gold and berry accents. Use the full-color [jems logo](../../public/jems-logo.svg) as a separate element in branded headers and the exact [compact mark](../../public/jems-mark.svg) when space requires it. Keep interactive blocks and labels in the interface.

| Asset | Placement |
|---|---|
| [Scene and code](../../public/art/creative-studio/scene-and-code-v1.webp) | Creative Studio welcome, the open **Anything you imagine** starter and other introductions to the feature. Use the transparent illustration beside the real action labels. |
| [Create thumbnail](../../public/art/creative-studio/create-thumbnail-v1.webp) | Home destination, Practice's **More to try** creative links and the shared design gallery's Creative Studio card. Use the dedicated connected-arrow symbol through `creativeStudioTile`. |
| [Intro backdrop](../../public/art/creative-studio/intro-backdrop-v1.webp) | The first-visit arrow exercise. Keep the center quiet so children can follow the live dragon and gem. |

These versioned feature assets are listed in the [shared illustration registry](../../src/design-system/artwork.ts). The approved factory workshop illustration supplied the style reference for the new raster art. The transparent welcome art depicts the concept, and the exercise background supports live sprites and controls. Follow the My Art layout standard for clear Creative Studio actions.

The November 30 reference audit also replaces the old generic workbench on the
gem-gate experiment card with the approved gem chest, which represents that
task's box of gems. Creative Studio's active entrances and open-scene starter
no longer select `jems-workbench.svg` or the generic `jems-blocks.svg` illustration.
Dormant Home decoration fallbacks also use the approved scene illustration;
the current Home hero continues to render its approved Journey workshop art.
Math/English Practice now uses its dedicated `practiceTile` learning mark.
The retained dragon, buckets and robot starter covers still identify their
specific scenes; world backgrounds, live sprites, functional arrow controls,
the storage empty-state chest and the approved header logo keep their existing
roles. The shared production components supply the early learner, private
family and offline review builds, so those builds use the same asset choices.

## Feature thumbnails

The December 1, 2026 owner request keeps the large Creative Studio dragon-and-code
illustration and replaces the compact destination art with purpose-designed symbols.
Small thumbnails must communicate their destination at 56–70px; do not shrink the
large scene or use generic building blocks for learning.

| Shared key | Asset and meaning | Consumers |
|---|---|---|
| `creativeStudioTile` | [Create thumbnail](../../public/art/creative-studio/create-thumbnail-v1.webp): connected blue right-arrow and purple up-arrow command pieces. | Home Creative Studio, Practice's Rebuild/Experiment links, shared design gallery. |
| `practiceTile` | [Practice thumbnail](../../public/art/practice/practice-thumbnail-v1.webp): `1 + 1` and `Aa`, representing Math and English together. | Home Practice and shared design gallery. |

Both are transparent, compact, blue/purple marks with broad white symbols. Visible
destination labels remain live text; the decorative thumbnail keeps empty alt text.
Use `hostArtworkPath()` and the existing destination component, preserving its
layout, guarded callbacks and accessibility. Menu/action glyphs retain their own
functional roles; child-authored scene thumbnails still show the child's actual work.
The full `creativeStudio` and `creativeStudioIntro` assets retain their separate
roles. The old `scene-and-code-tile-v1.webp` and generic blocks remain available for
historical compatibility, but are not selected for these compact destinations.

This increment supplements the existing **PR #281** interface work. Its shared
button styles and progressive disclosure remain the single implementation route;
the owner-supplied crowded-game screenshot belongs to that same review. This
thumbnail increment changes no buttons, layouts, navigation or game/learning logic.

The new thumbnail pair is a **candidate for owner visual review**; it does not
inherit approval from the retained hero art. [Generation and export provenance](feature-thumbnails.json)
records the exact prompts and asset identities. Inspect the pair at 48, 56, 66 and
96px on white/lilac surfaces and in the actual Home and Practice cards before
integration. Local screenshots are visual evidence, not a deployed preview receipt.

## Historical source-guide lockups — PR #34

This list records the earlier source-guide implementation. The v1.2 contract above supersedes the old three-ray ornament and interface font setup while retaining the underlying identity and URL lineage.
- `public/jems-logo.svg`: traced lowercase gem/wrench lockup and **THE GAME FACTORY** subline.
- `public/jems-mark.svg` and `public/arcade-icon.svg`: faceted standalone gem with the open-ended white wrench and gold sparks.
- `public/jems-mono.svg`: dark silhouette with a **solid white** center wrench; not a transparent knockout.
- `public/jems-reversed.svg`: white-on-dark alternate logo.
- `public/jems-pattern.svg`: subtle gem/wrench/spark decoration, optional; do not cover controls or instructional text.

Exact source-guide palette: **Ink #0B1E3B, Jem Blue #2E6BFF, Spark #8B5CF6, Play #FF5E7A, Idea #FFC24D, Build #22D3A6**. The newer Jems 5 homepage, parent dashboard, subject navigation, saved projects, and Bubblegum v2 sticker game remain the baseline. The SVG assets are interpreted traces, **not yet certified master artwork**. The current integration requires rendered review against approved v1.2 and a fresh exact-head browser test run; the earlier image board remains historical evidence for unchanged identity elements.


### Legacy branding asset reconciliation (PR #34)
The original universal-brand rollout introduced useful supporting assets that must stay in use when this fidelity PR lands. The existing `jems-wordmark.svg`, `jems-facets-pattern.svg`, `jems-sparks.svg` and `jems-blocks.svg` now use the exact six-source-guide colors wherever those named swatches occur. The installable `jems-app-icon.svg` embeds the *same faceted gem and solid-white wrench* as the current `jems-mark.svg`, without external SVG/image dependencies. The compatibility `jems-mark-monochrome.svg` and `jems-mark-inverse.svg` retain their legacy URLs but now use a visible, opaque white center wrench rather than a transparent knockout. The PWA manifest and HTML theme-color use Ink `#0B1E3B`.

The retained Jems 5 homepage, saved games and parent-learning experiences and Bubblegum sticker game are the required integration baseline. These asset updates do **not** authorize activation of child-facing model services, user tracking, or a public rollout; current approved-art rendering and final exact-head CI remain review gates.

## Child readability and narration

[Child interface: clear at six](CHILD_INTERFACE.md) is the durable minimal-copy, type-size, contrast and friendly-narration contract. The [November 20 repair decision](../decisions/2026-11-20-learning-readability-and-narration.md) distinguishes the scoped learning repair from the separate broad library/art/navigation cleanup. Check complete native/practice/generated task surfaces, including hints and failures; isolated component styling is insufficient.
