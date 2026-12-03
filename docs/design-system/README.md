# Jems design system

Design once. Approve once. Reuse everywhere. This is the canonical implementation guide for the incremental migration authorized November 25, 2026 (America/New_York). It preserves the approved identity and feature authority. **The initiative is not complete.** This first independently reviewable increment consolidates foundations and the existing collection family; the [inventory and dependent checkpoints](INVENTORY.md) explicitly retain the other archetypes.

## Start here

1. Find the feature and its authority in [current architecture](../../ARCHITECTURE-CURRENT.md).
2. Find its existing archetype in [the inventory](INVENTORY.md). Use the collection template for the migrated secondary pages. Preserve focused onboarding and canvas layouts.
3. Reuse `src/design-system/tokens.css`, production components and existing feature-owned specialist components. Do not create a competing header, palette or action implementation.
4. Keep authorization, persistence, provider calls, learning/evidence, rewards and game mechanics in their existing controllers. Pass their guarded callbacks to presentation.
5. Run `npm run design:check && npm run design:test`, typecheck and the relevant feature regression. Use the Phase 2 `check:changed` guidance from merged #219; shared changes still require full integration qualification.
6. Inspect actual composed surfaces in the live Vite gallery and the standalone product review, including phone, touch, focus and failure states. Record exact-source evidence and remaining owner/device acceptance.

If feedback applies to every header or control, change its shared implementation first. A feature exception must identify its product need and owner; never turn child artwork or a game world into a uniform host illustration.

## Page navigation and recovery

Apply [Page navigation and recovery](PAGE_NAVIGATION.md) to every new or changed page and interaction state. Declare normal entry, onward action, Back/Close/Cancel/Done behavior, safe direct entry, work preservation and recovery for the applicable audience and configuration. Reuse the feature's guarded navigation and persistence callbacks. A styled button or a rendered page is not evidence that leaving works.

The [navigation inventory](navigation-inventory.json) records the reviewed states and known gaps. The [December 2 audit](navigation-audit-2026-12-02/README.md) separates source findings, browser observations and blocked or unexercised conditions. Keep those evidence scopes explicit when updating a record.

| Command | What it checks |
| --- | --- |
| `npm run navigation:check` | Inventory schema, existing source paths, declared DOM pages, all review actions, static beta HTML documents and literal generated beta page routes. Prints gap/blocked counts; coverage completeness does not mean functioning navigation. |
| `npm run navigation:test` | Pure Node negative tests for missing/invalid declarations and strict unresolved findings. No browser, provider or infrastructure access. |
| `npm run navigation:strict` | The same inventory coverage check, additionally failing if any record is `gap` or `blocked`. Explicitly opt-in while known findings remain; it does not replace behavioral or release evidence. |
| `npm run review:coverage` | Existing standalone page coverage, then the non-strict navigation checker and its tests. `review:build` runs this before building the review artifact. |

The existing Standalone UI review workflow runs `review:build`; its path filters include the navigation checker, inventory/design documents and beta sources. This makes missing declarations fail that workflow when relevant source changes. Permissions, deployment steps, branch rules and existing acceptance gates are unchanged. No hosted run or activation is implied by this source wiring.

Inventory version 1 uses `sourceSha` and a `records` array. Every record declares `key`, `label`, `kind`, `source`, `entry`, `primaryAction`, `exit`, `leavePolicy`, `evidence`, `status` and `issues`. A discovered DOM page requires its exact `page:<DOM id>` key, `kind: "page"` and the source file found by discovery. `reviewActions` optionally maps the exact actions from the standalone coverage manifest. `betaRoutes` optionally maps the exact generated public paths from `server/beta/pages.ts`. Reviewed statuses require evidence; gap/blocked statuses require reasons. The checker validates the SHA's format, not a deployment identity or source freshness.

Discovery follows the existing literal DOM-ID scanner, unique `action` values in review pages/states/learning samples, `server/beta/web/*.html`, and literal `path === '/…'` comparisons in `server/beta/pages.ts`. It is not a complete router or runtime-state parser. Host-served `/play/`, `/manage`, `/household-transfer/`, dynamic routes, unlisted dialogs and conditional variants still require explicit review records and behavioral evidence. Keep new source patterns in the inventory/discovery method rather than assuming a green coverage count means every reachable state was exercised.

## Foundations and components

`tokens.css` owns the winning values from the brand, approved art library and modernization layers. Nunito/Inter font files stay in `brand/art-library.css`. Legacy token names remain aliases. Exact-value replacements across Studio, Creation, Art, Pals, Rewards and Parent CSS preserve current appearances. Specialized colors and older layout rules remain in the inventory; this is not a claim that every CSS literal has been removed. Media-query constants are documented in `breakpoints.ts` because CSS variables cannot be used in media query conditions.

| Production export | Contract and consumers |
| --- | --- |
| `createCollectionHeader` / `createCollectionPage` | Existing or new collection page, live heading/description/back/progress elements. Shared width, edge and header. Journey, My Pals, Gems, Powers, My Creations, Notifications. Retains IDs, focusability and callbacks. |
| `createPageHeader` | Narrow presentation primitive used by the template. Collection back actions share a 48px target so heading baselines stay aligned across feature action adapters. Legacy `brand/page-header` delegates to the template for active-branch compatibility. |
| `createDashboardCard` | One native button, artwork slot and live detail text. Journey and the gallery use the same implementation. |
| `createDestinationCard` | Native illustrated navigation card; existing Home and Powers consumers. Host owns its route and supplied image. |
| `createContextNavigation` | Named navigation group with current-page indication; Journey sections. These are navigation buttons, not fake ARIA tabs. |
| `createAction` | Native button, explicit label, optional icon, three presentation variants. Standard Pals, Rewards, Notifications, Parent and Art controls map to shared primary/secondary/quiet roles while retaining guarded callbacks. Standard legacy Studio/Creation/button aliases share the same typography, targets and border rules. Specialist portraits, destination cards and answer states retain their own presentation. It never starts automatic asynchronous work or invents loading state. |
| `containDialogFocus` | Visible/enabled-control keyboard containment with disposal. The current Menu owns open/dismiss, scroll restoration, route guards and narration; the utility owns traversal only. |
| `hostArtworkPath` | Approved host illustrations already used by Home/Powers. Paths/provenance remain distinct from images. No new artwork or approval is inferred. |

Retain `brand/icons`, `brand/maker-identity`, `pals/catalog`, `pals/presentation-image`, speech/read-aloud controls and the feature asset registries. Pal selection, same-form fallback, transparency masks, source hashes, original drawings and earned ownership remain authoritative there. Presentation must not resolve private artwork by bypassing those owners.

The [December 1 action hierarchy](../decisions/2026-12-01-progressive-child-interface.md) uses `--jems-action-gradient` for the immediate task, with common white secondary and quiet optional controls. Standard child actions use Nunito at least 18px and 48px targets. Home's Invent a game and My Art's Draw here share the same gradient and 20px action label. Save/Done is the primary in the drawing task/result; optional reuse remains secondary. Explicit role adapters avoid turning a Pal portrait or large navigation card into a conventional button. Native button/disclosure labels suppress selection/callouts, while held native gameplay controls own their stricter pointer and context-menu handling. This is a shared action migration, not a claim that all feature templates or specialized styles have been consolidated.

Creative Studio destinations use the dedicated connected-arrow `creativeStudioTile`,
including the gallery and Practice's creative activity links. Math/English Practice
uses `practiceTile`, the paired `1 + 1` / `Aa` learning mark. Keep these compact
symbols distinct from the large `creativeStudio` dragon-and-code introduction and
open-scene starter. `creativeStudioIntro` retains the first exercise background;
`gemChest` identifies the gems-in-a-box experiment. Generic `blocks` remains a
compatibility entry, with no role as a Practice or Creative Studio destination.
Resolve the two thumbnails through this registry rather than adding page-specific
copies or shrinking a hero illustration. The [feature thumbnail contract](../brand/README.md#feature-thumbnails)
records the assets and review status. This asset change uses the existing destination
component and does not create another button style or alter the #281 action hierarchy.

## Assemble a page

The ordinary Studio game workspace is a feature-owned composition of these same actions. Its scoped `src/studio/workspace.css` uses the shared font, target, radius and spacing tokens; it does not define another palette or action component. Short Play/Keep/Help/More labels and Game/My ideas navigation replace competing defaults. Optional game/scene/art administration stays in the existing More control. Fitted play and new-idea conversation are deliberately outside this ordinary-layout scope.


```ts
import {createCollectionPage} from '../../design-system/templates/collection';
import {createDashboardCard} from '../../design-system/components/dashboard-card';
import {createAction} from '../../design-system/components/action';

const title = document.createElement('h1');
title.textContent = 'My collection';
const description = document.createElement('p');
description.textContent = 'Choose something to continue.';
const content = document.createElement('div');
content.className = 'jems-world-overview';
content.append(createDashboardCard('A moon adventure', 'Continue your idea', guardedOpen).element);
const page = createCollectionPage({title, description,
  back: createAction({label: 'My Journey', onPress: guardedBack}), backLabel: 'My Journey'}, content);
```

No new stylesheet is required. `tools/design-system/gallery.ts` executes this composition. The focused browser check changes one heading token at runtime and verifies all six actual product consumers, demonstrating propagation without per-page edits. This demonstrates reuse; no developer-hours or hosted CI speedup is claimed.

## Review and governance

Run `npm run dev`, then open `/tools/design-system/` for fast component iteration. For actual product routes use `npm run review:build`, open `dist-review/jems-ui-review.html`, and choose **Design system** in the destination selector. The same artifact contains the actual application journeys, synthetic scenarios and grade choices. Gallery fixtures are excluded from the ordinary production entry.

`design:check` checks the extracted shared/gallery sources for raw color declarations, unknown tokens, small literal font sizes, unauthorized fonts and presentation imports of domain authority. It also checks compatibility delegation, canonical foundation ownership, six template consumers and migrated breakpoints. It is a focused source check, not a CSS parser or comprehensive duplicate detector. Existing product browser suites retain their wider responsibility.

`exceptions.json` accepts exact `{file, rule, match, reason, owner}` records; explain the legitimate gameplay, learning, creative or accessibility need. Stale exceptions fail. Current exceptions are empty. Legacy feature styles are outside strict shared-component enforcement until migrated, rather than hidden behind thousands of automatic waivers. No new regression pipeline or runtime dependency is introduced: the existing standalone workflow runs the fast contracts and gallery browser checks and uploads their evidence.

The navigation shell regression reads Chromium’s accessibility tree on Home, Notifications, My Journey, Rewards, My Pals, Practice, Creative Studio, My Art, Experiment and the parent gate at 320, 390, 768 and 1280 CSS pixels. It checks accessible control names and horizontal fit, plus the 18px child labels on Home, Rewards, My Journey and Practice. Home’s offline status and world labels have solid reading surfaces over illustrations. From Creative Studio, the longer My Art return action must fit. The drawing dialog must expose its keyboard controls, preserve 44px zoom and close targets, and return focus to Draw here on Escape. These checks run in `npm run test:navigation-shell`.

`design:browser` verifies the shared gallery at four sizes, touch targets, composed text contrast, keyboard focus, dialog containment/restoration, token propagation through six real routes and no external HTTP requests. `UI_REVIEW_INLINE_HARNESS=1` is the existing managed-browser workaround; it does not establish actual file opening. Owner, physical device, audio, hosted DEV/TEST and feature acceptance retain their original gates.

[Source-bound evidence, before/after captures and standalone download](evidence/README.md).
