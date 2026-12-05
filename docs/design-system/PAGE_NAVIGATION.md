# Page navigation and recovery

Every reachable jems page and interaction state must make its purpose, next action and safe way out clear. Leaving must preserve the child's work according to the feature's existing storage contract. This standard makes the owner's December 2, 2026 UAT request explicit: users must not become stuck after opening a page, dialog, activity or tool.

This is a development and acceptance contract. Its presence does not establish that every current surface passes, that an automated gate covers every state, or that a release is accepted. Record implementation and observed evidence separately. It extends the [minimum necessary child interface](../brand/CHILD_INTERFACE.md), [shared presentation guide](README.md) and [product doctrine](../../PRODUCT-DOCTRINE.md); it does not replace their feature, authorization or release boundaries.

## 1. Declare the whole interaction

A page is not complete merely because its URL opens. Include route pages, query-driven destinations, panels, dialogs, sheets, expanded tools, previews, fullscreen play and intermediate states. Include empty, loading, failed, disconnected, denied, expired-session, unsaved and completed states where applicable. Count a feature-flagged or role-specific surface when it is reachable in the candidate being reviewed; distinguish it from a retired or unreachable file.

New or changed pages must declare a navigation/state record in the feature's inventory or acceptance document. Reuse an existing record rather than introducing a competing route authority. Each record needs:

| Field | Required information |
| --- | --- |
| Identity and owner | Stable surface/state name; source entry point; existing feature controller and navigation owner. |
| Entry | Normal opening control or route; direct-link behavior if supported; required prior context and fallback when absent. |
| Audience and configuration | Child/parent/adult/operator role; relevant grade band, feature flag and authentication/capability state. |
| Onward action | Meaningful action or choice, expected result and validation. An informational state may have only a return action. |
| Back and exit | Actual destination or dismissed layer; direct-entry fallback; browser Back/Forward behavior. |
| Work and side effects | Draft/checkpoint authority; what is retained or deliberately discarded; whether a server job continues; disposal of audio, input handlers and stale callbacks. |
| Recovery states | Applicable pending, empty, error, offline, denied, expired and completed states, each with its recovery or exit. |
| Evidence | Exact tested source/configuration, behavioral checks, viewports/input methods, observed results and untested conditions. |

Declare a relevant role/flag matrix rather than assuming one happy-path child profile represents all access. At minimum consider Pre-K/Kindergarten, Grades 1–4, parent access, the temporary adult private session, and operator-only surfaces when the change reaches them. Mark inapplicable combinations with a reason. A flag-off state, missing capability or denied role must remain understandable and escapable without granting access.

## 2. Make the choices predictable

Use the minimum controls needed for the task: one clear primary next action or choice, and a visible safe exit. Keep essential error/recovery actions visible. An exit must be discoverable without completing the task, using a hidden gesture, opening developer tools or knowing the browser's controls.

| Control | Meaning |
| --- | --- |
| Back / Back to [destination] | Return to the declared prior step or parent context with retained input and selection. Use a destination-specific label when ordinary Back is ambiguous. |
| Close | Dismiss the current dialog, sheet, preview or temporary layer and return to its underlying context. |
| Cancel | Abandon the stated pending edit or cancellable operation. Do not claim a server operation stopped until its cancellation is established. |
| Done / Save and leave | Finish the stated local task and leave only after the required save succeeds. Keep the child's explicit Keep/favorite/publication decisions separate. |
| Home / My Games / another destination | Navigate to the named safe location, applying the same work-preservation guard as every other exit. |
| Continue / Check / Play / another task action | Perform the named action and expose its result, validation error or bounded pending state. |

Do not add redundant Back, Close, Cancel and Home controls to every page. A clear return control can satisfy the exit requirement. Do not turn a long scroll, an obscure More menu or a browser refresh into the only escape from an active task. Preserve the shared action hierarchy, fonts, labels and current explorer presentation.

Child-facing navigation and exit controls use at least **48 × 48 CSS-pixel interactive targets**, measured at their rendered size, with readable labels and spacing. The visible icon may be smaller than its target. Icons need an accessible name; use a short visible label when the meaning is not obvious to a young reader. Keep optional read-aloud available according to its existing contract.

## 3. Preserve work across every exit

All exits must call the existing feature-owned guarded navigation and persistence paths. This includes header links, menus, backdrop dismissal where supported, keyboard dismissal, profile changes, browser navigation and task completion. Reusing a button style does not establish that its callback is safe.

- Checkpoint editable work during the task through the existing owner-scoped store. A leave warning or tab-close handler is not a substitute for draft protection.
- Show truthful pending, saved, locally retained and failed states. Do not clear dirty state or claim a family copy before the applicable write is verified.
- If unsaved work requires a decision, offer a safe way to keep working and an explicit save/leave or discard choice appropriate to the feature. A failed save retains the work and offers recovery; it must not force the user to lose it to escape.
- Back/Forward, refresh and reentry must restore the supported draft/selection context or explain precisely what remains recoverable. Preserve exact original artwork and existing revision/provenance rules.
- Leaving an accepted build may let that build continue. State that behavior honestly; closing a page or dialog must not submit, duplicate, retry or cancel a paid request implicitly.
- Stop or dispose temporary speech, microphone capture, game input and stale UI listeners on leaving. A late callback must not reopen a dismissed layer, navigate the user away from a newer task, or write into a different profile.

Use [draft protection](../drawings/DRAFT_PROTECTION.md), the applicable scene/game feature contract and [read-aloud](../speech/READ_ALOUD.md) as their respective authorities. Navigation does not create a new save, consent, reward or background-job authority.

## 4. Keep history and direct entry usable

Support normal browser Back and Forward without loops, repeated forced redirects or silent loss of supported work. When an in-app Back action represents an application parent, use that known destination or a validated return context; a blind `history.back()` is not a reliable direct-entry fallback. Do not add history entries solely to prevent leaving.

Opening a supported URL directly, refreshing it or restoring its history entry must produce the intended page or a clear recovery route. Handle missing, stale or unauthorized IDs through the existing owner checks. A page that requires earlier workflow context must explain the missing context and return to a valid starting point. Browser history is not authorization to reopen private content after a session/profile change.

Do not use `window.close()` as the only exit from an ordinary tab or embedded document. Browsers restrict script-driven tab closing, and closing an iframe window is not an application navigation mechanism.

## 5. Make dialogs and fullscreen escapable

When a dialog opens over an expanded stage, Escape closes the dialog and returns focus to its opener. A second Escape exits the expanded stage. Exercise both key presses in the same journey.

Use the existing shared components and feature controllers. A modal dialog must have an accessible name, a visible dismissal control, logical initial focus and contained keyboard traversal. Escape dismisses the top applicable layer, applying any unsaved-work decision without silently discarding work. On dismissal, restore focus to the opener or a logical surviving control; restore scrolling and remove stale overlays/inert states. A dialog is allowed to contain focus only while its exit remains usable.

Menus and disclosures must be operable with keyboard and touch, expose their expanded state, and close predictably. Focus after a page transition should identify the new task according to the existing heading/learning announcement contract. Visible focus must remain discernible and usable; sticky bars and overlays must not hide critical controls.

Native fullscreen, expanded play and embedded/generated previews are separate review states. Keep trusted host-owned Pause/Exit controls reachable inside the actual fullscreen surface. Test Escape and touch exit, including when focus is inside an iframe or canvas. Fullscreen refusal or loss must return to a usable fitted layout. The containing application must retain a way out when preview content fails or ignores input; do not broaden iframe permissions, cross-origin access or generated-code authority to add that escape.

Creative Studio keeps the one-level **My scenes** button on the editing surface in portrait and landscape. On short landscape screens, both exits and read-aloud fit above the Code and Play controls. At 560 CSS pixels wide, the learner review also checks enlarged letter and word spacing. Each visible control must have a distinct, reachable touch target. Returning focuses the saved scene card or its shelf heading. Resize, rotation, mobile browser bars, the on-screen keyboard and zoom must not clip or cover the only exit. Test phone/tablet portrait, landscape and short-height layouts. Preserve browser zoom and ordinary page scrolling; constrain game/canvas interaction only within its intended region.

## 6. Recover without depending on a working service

Every relevant pending/error state has a clear recovery or safe exit. Keep navigation usable when chat, generation, speech, storage or an external sign-in service is unavailable. A local return action must not wait indefinitely for a remote request to settle.

Bound asynchronous waits and expose a truthful timeout/recovery state. Record the expected deadline or watchdog in the state record. Avoid invented progress or ETAs. Distinguish a confirmed failure, an accepted job and an unknown network outcome; reconcile uncertain paid writes before any explicit retry. A retry control must work, and an unavailable action must explain its prerequisite.

Bound recovery reads as well as the original operation. A timeout does not cancel an IndexedDB write or its completion callback. Keep that operation's identity, reject a stale scene/view before it can clear newer work, and verify the exact owned copy before describing an exit as saved. A distinct persisted revision can resolve an uncertain save acknowledgment; matching an unchanged older version does not bypass the explicit draft choice after a failed save. Test both cancellation followed by another edit and departure followed by reentry while the original operation is still pending. Reentry must not inherit a wait owned by a departed view. If verification cannot finish, end the pending state with a truthful retry route; do not silently discard work or treat an unknown write as a confirmed failure.

Exercise the other visible actions after recovery too. Every caller that waits for the same unfinished save must be bounded, so Keep or Copy cannot occupy a serial action queue indefinitely and block the next exit. A caller's timeout must reject its continuation while the underlying write retains its identity until actual settlement; a late save does not resume an expired Keep or Copy request.

Show input errors beside the relevant task without clearing valid work. Announce meaningful status changes through appropriate semantics without continually stealing focus. Empty states need a useful next action and return; completed states need a clear continuation or return; offline and session-expired states need safe recovery and preserved work under the existing privacy contract.

An authorization, parental, consent or required learning gate can prevent the protected action while still allowing a safe exit. Leaving optional Practice records interruption, not an incorrect answer or completion. Leaving a required checkpoint can leave play; it must not resume the protected game, award completion or bypass its guard. Preserve approved authentication, consent, spending and release restrictions. Navigation repair never authorizes broader access, provider activation, a merge or deployment.

## 7. Acceptance and completion

Run the existing relevant tests and add meaningful behavioral coverage for the changed state. Assert the resulting destination, stored work and focus, not just the existence of a button or matching label. Inspect the actual composed page; a component gallery or screenshot alone cannot establish its navigation behavior.

| Acceptance case | Evidence required for an applicable state |
| --- | --- |
| Normal entry and onward action | Opens from its real trigger; the primary action reaches the intended result or an actionable validation state. |
| Back / Close / Cancel / Done | Every offered control has its declared result; no stale overlay, scroll lock or dead destination remains. |
| Browser history and direct entry | Back, Forward, refresh and supported direct links preserve or recover context; missing context has a working fallback. |
| Work preservation | Leave and reopen with changed work; exercise save failure and the supported recovery/discard choice; verify the correct owner and exact retained content. |
| Dialog and keyboard operation | Open, traverse, dismiss and reopen; verify visible focus, focus return and restored background interaction. |
| Touch and viewport behavior | Critical targets work at rendered size; exits remain reachable on phone, tablet, landscape/short-height and zoomed layouts. |
| Fullscreen and embeds | Enter and exit with touch/keyboard; refusal, inner-frame focus and failed preview retain a host-controlled escape. |
| Loading and failure | Slow/offline/failed/unknown requests have bounded feedback and a working exit; retry does not duplicate an uncertain paid action. |
| Access and configuration | Applicable role, grade, flag-off, denied and expired-session states retain safe navigation and unchanged guards. |
| Completion and reentry | Finish, leave and reopen without unintended replay, duplicate awards, lost drafts or stale callbacks. |

Record each applicable case as **passed**, **failed** or **not exercised**, with exact source/configuration and evidence. Use **not applicable** only with a concrete reason. Keep source inspection, fixtures, local browser checks, authenticated DEV/TEST checks, physical-device observations and owner acceptance separate. An untested condition is not a pass.

For new or changed pages, completion requires a state record, working entry/onward/exit behavior, work-preservation and recovery evidence, and the applicable existing preview/release acceptance. State any remaining limitations explicitly. A navigation suite's successful run proves only its enumerated states; do not describe it as complete application coverage until the inventory and applicable cases are accounted for. This document does not claim that a comprehensive CI gate is already installed.

| Severity | Navigation/recovery finding | Disposition |
| --- | --- | --- |
| P0 | Exit/reentry loses the only copy of child work, exposes another owner's data, or bypasses an access/spending/learning boundary. | Block release of the affected behavior; preserve evidence and recoverability. |
| P1 | User is trapped; the only exit/critical onward control fails or is unreachable; a keyboard trap or indefinite blocking state has no usable escape. | Block acceptance of the affected journey until repaired and behaviorally verified. |
| P2 | A usable alternative exists, but return context, focus, labels, consistency or recovery guidance is wrong or difficult. | Record and fix with scoped evidence; assess impact on the intended users rather than assuming an alternative is discoverable. |
| P3 | Minor presentation/copy issue with clear, working navigation and no material work or access risk. | Track through ordinary design review. |

Do not downgrade an accessibility or child-usability failure merely because a developer can escape with refresh, a browser command or another account. Existing release gates remain authoritative; a checklist cannot waive them.

## 8. Industry basis and limits

WCAG provides testable accessibility requirements; it does not require Back, Next and Close on every screen. The visible safe-exit rule, state inventory, 48px child targets and required recovery evidence above are jems product requirements. The WAI understanding documents explain the normative criteria; ARIA Authoring Practices and design-system patterns guide implementation. This contract is not a claim of whole-site WCAG conformance or legal certification.

| Reference | Relevant scope |
| --- | --- |
| [WCAG 2.2](https://www.w3.org/TR/WCAG22/) | Normative accessibility criteria and conformance requirements. |
| [2.1.2 No Keyboard Trap, A](https://www.w3.org/WAI/WCAG22/Understanding/no-keyboard-trap.html) | Keyboard users can leave a component; an explained, usable modal escape is permitted. |
| [2.4.3 Focus Order, A](https://www.w3.org/WAI/WCAG22/Understanding/focus-order.html), [2.4.11 Focus Not Obscured, AA](https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html) | Logical operation and minimum focus visibility. The product's critical-control visibility rule is broader. |
| [3.2.3 Consistent Navigation, AA](https://www.w3.org/WAI/WCAG22/Understanding/consistent-navigation.html), [3.2.4 Consistent Identification, AA](https://www.w3.org/WAI/WCAG22/Understanding/consistent-identification.html) | Predictable repeated navigation and component identification. |
| [2.5.8 Target Size Minimum, AA](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html), [2.5.5 Enhanced, AAA](https://www.w3.org/WAI/WCAG22/Understanding/target-size-enhanced.html) | AA uses 24 × 24 CSS pixels or specified exceptions; AAA uses 44 × 44 with exceptions. Jems specifies 48 × 48 for child navigation/exits. |
| [1.4.10 Reflow, AA](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html) | Usability at narrow/zoomed presentations; essential two-dimensional content has an exception, not a blanket exemption for the surrounding application. |
| [3.3.1 Error Identification, A](https://www.w3.org/WAI/WCAG22/Understanding/error-identification.html), [4.1.3 Status Messages, AA](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html) | Identifiable input errors and programmatically available status feedback. |
| [2.2.5 Re-authenticating, AAA](https://www.w3.org/WAI/WCAG22/Understanding/re-authenticating.html) | Continue after session renewal without data loss; adopted here as a product goal rather than mislabeled as AA. |
| [WAI-ARIA APG modal dialog](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/) | Focus entry/containment/return, Escape and visible dismissal. |
| [GOV.UK Back link](https://design-system.service.gov.uk/components/back-link/) | Return to the previous page in its prior state; destination-specific labels for complex flows. |
| [Nielsen Norman Group: User Control and Freedom](https://www.nngroup.com/articles/user-control-and-freedom/) | Clear exits, backtracking and undo as usability principles. |
| [MDN: beforeunload](https://developer.mozilla.org/en-US/docs/Web/API/Window/beforeunload_event), [window.close](https://developer.mozilla.org/en-US/docs/Web/API/Window/close), [Fullscreen guide](https://developer.mozilla.org/en-US/docs/Web/API/Fullscreen_API/Guide) | Mobile leave-event limits, script-close restrictions and fullscreen behavior. |

## Browser history and failure recovery in the application

The Studio shell and retained Arcade entry use the same browser-history adapter. Each entry names a page and, where needed, an opaque project identifier. Text, pictures, credentials and parent authorization stay out of the URL and history state. A return invokes the existing guarded entry function and verifies the visible page. Refused Back or Forward actions restore the previous history position. Owner changes reopen the current owner's home. Opening the parent entrance requires a fresh local proof after departure.

Keep the initial path, query and fragment intact. For each later app page, the shell uses native fragment navigation and attaches its page state as soon as the browser reports the new location. Immediate reload and Back must work even before the later hashchange event. The random fragment carries no page, owner or saved-item information. A copied address follows its ordinary entry query. Only a browser-reported reload or traversal can resume an owned destination from browser state. The shell can read that distinction from the Navigation API when navigation timing entries are unavailable. Storage-preview journeys exercise a real reload, Back to the exact indexed copy and Forward to My Games.

Parent controls close locally before a remote lock can settle. A delayed or rejected lock gives the adult a clear outcome. Unsent family-request text clears on lock or exit. After an uncertain submission, the parent can compare the exact request reference with authenticated history. Ending family play closes the interactive workshop during the network request. Reconnect to confirm the original end-play or forget-device operation.

Keep browser-history journeys in the compact navigation suite, parent lock-failure checks in the Parent Center suite, and pending-Pal exits in the Pals UI suite. Record actual browser, build and backend scope when reporting results.

Creative Studio applies an eight-second recovery deadline to every scene-version-save caller, including Keep, Copy and exits. Exit recovery then has at most four seconds to verify the exact stored scene or its owner/base-matched draft. The child may explicitly leave with a verified draft and resume it on return. A missing or unavailable copy keeps the editor open with a retry message. `tests/storage-creation-ui.cjs` includes the pending-save, canceled/accepted departure, Keep/Copy followed by My Games, bounded reconciliation, late acknowledgment and reentry checks; `tests/storage-creation-browser.cjs` verifies that a delayed old save cannot clear a newer draft. `tests/creation-motion-browser.cjs` preserves the draft decision after a quota rejection when Undo restores the old saved content. This is enumerated local fixture coverage, not whole-inventory or deployed acceptance.
