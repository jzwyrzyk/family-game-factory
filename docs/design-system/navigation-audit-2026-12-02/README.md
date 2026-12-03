# Page navigation audit — December 2, 2026

**Result: normal entry/return paths are present across the 16 main application page containers, but navigation acceptance is not complete.** Live checks confirmed that ordinary in-app exits generally work and that browser Back/Forward does not follow the internal page sequence. Source inspection found several exits dependent on successful saving or remote requests, unprotected unfinished work, and conditional documents with no useful recovery route.

This change adds an enforceable inventory and a development/acceptance standard. It does **not** change application runtime behavior or repair the findings below. The findings remain open for scoped implementation and behavioral verification.

## Scope and evidence

- Audited source: **4db5dbe5347089fab716d08341765c7e79b2ba12**, tree **1d9a3debf3ed8182079af04ab0074e6a58ed9cb6**. Source references in the appendices use this baseline.
- Live DEV displayed release marker **4db5dbe53470**. Its runtime/navigation observations are separate from deployment or release qualification. This audit does not supersede other delivery holds.
- All **16 main DOM page containers** were opened and their normal return/onward navigation inspected live in cloud Chromium. The 12 current containers include a locked Parent Center; four retained containers were reached through the documented arcade entry. “Opened” does not mean every state or action passed.
- The existing UI manifest has **16 page actions, 55 state actions and 36 learning samples: 107 distinct review actions**. Every action is mapped in the machine-readable inventory. These are review entry points, not 107 newly executed tests.
- The creative subaudit describes **40 surfaces/state families**; the family/learning subaudit describes **90**. They include overlapping hosts and state families rather than 130 different URLs. The combined inventory contains **175 records** including the shell, build handoffs, page hosts and review-only tools. These records overlap in scope and are not 175 distinct pages or executed tests.
- The family review covers **14 generated public documents**, full/partial workshop entry, Parent Center, operator access, failed document routes and the conditional household-transfer utility. Authenticated and conditional paths were inspected in source; live acceptance remains outstanding.
- **30 open feature PR heads** were reconciled against the selected source. Most are historical alternatives, already inherited heads, or qualification work. A held analytics panel and one branch-only localhost review page require their own future acceptance. See [pipeline scope](pipeline.md).

### Evidence files

| File | What it establishes |
| --- | --- |
| [Navigation standard](../PAGE_NAVIGATION.md) | Required behavior and acceptance cases for new or changed pages. |
| [Navigation inventory](../navigation-inventory.json) | Entry, next action, exit, preservation policy, evidence and open gaps for each declared surface/state family. |
| [Creative source audit](creative.md) | Detailed controls, source references, findings C1–C6 and 40 inventory rows. |
| [Family and learning source audit](family-learning.md) | Detailed controls, source references, findings FL-01–FL-11 and 90 inventory rows. |
| [Pipeline scope](pipeline.md) | Exact heads and disposition of 30 open feature PRs plus branch-only surfaces. |
| [Live observations](live-observations.json) | The actual UI sequences and observed outcomes, including one history failure and one return-link retry. |

Source-reviewed, live-checked, gap and blocked are evidence labels, not interchangeable pass labels. A live-checked host may contain unexercised child states. A gap may represent a confirmed control-flow defect or an explicitly identified risk; read its issue and evidence. Gaps inherited by several rows are not multiple independent bugs.

## Findings and repair order

### First: dependable exits and recoverable work

| ID | Finding and effect | Evidence | Priority / next acceptance |
| --- | --- | --- | --- |
| N-02 | Studio navigation awaits draft persistence. A persistent failure leaves the user at “Could not save. Keep this page open.” with no independent recovery/leave choice. This affects Home and several other destinations while a draft is pending. | Source-confirmed: src/studio/ui.ts:859–866, 1125, 1133 and shared destination callbacks. tests/navigation-shell.cjs:185–201 restores storage before expecting exit. | P1 for the affected failure state. Preserve a recoverable copy and provide truthful Retry, download/recovery and explicit leave/discard choices as appropriate; test permanent rejection and timeout. |
| C1 | Simple parts, advanced parts and arrow-path editors require successful saving before Close/Escape; a persistent write failure blocks normal dismissal and completion. | Source-confirmed in child-parts.ts, lab.ts and step-editor.ts; details in creative.md. | P1. Keep original and pending work safe while providing a usable escape after failed saves. |
| FL-02 | Unsubmitted creative English writing is never copied from the textarea during disposal; ordinary exit or subject switching can lose it. | Source-confirmed: src/language/activity.ts:213–238. | P1. Capture/recover the draft or present an explicit save/discard decision; verify exact text after all exits and failed saves. |
| C3 / C4 | Whole-picture animation changes and scene path edits can be discarded without a clear decision. Scene path Escape can also dismiss while an async application is pending. | Source-confirmed: animation-editor.ts:175–191; motion-editor.ts:41–46,86–92. | P1 for silently lost authored animation; P2 for the inconsistent path/pending transition. Protect unsaved edits and prevent stale completion after dismissal. Original pictures are not shown to be corrupted. |
| FL-01 | Parent Center’s Back returns early when remote lock fails; stale unlocked state can make repeated Back follow the same failing request. | Source-confirmed: src/parent/center.ts:292–305,344 and access.ts:157–173. Locked entrance returned normally in LIVE-10. | P1 for the affected parent exit. Leave sensitive local UI safely and report whether remote revocation was confirmed; preserve the access boundary. Other shell exits may remain. |
| FL-05 | End play / Forget device await network success; failure only shows text while the workshop stays interactive. | Source-confirmed: server/beta/web/play-session.js:18–25. | P1 for a dependable named session exit. Separate safe local exit from truthful remote-session termination; test offline and unknown outcomes. |
| FL-03 / FL-04 | Household transfer has no application exit; failed beta document routes can return raw JSON or bare denial text without a recovery destination. | Source-confirmed, deployment/role conditional: transfer.html/transfer.js; router.ts:195–203; owner-host.ts:56. | P1 when those states are reachable. Add visible safe destinations and human-facing document errors without changing API or authorization semantics. |

### Next: history, consistency and failure recovery

| ID | Finding and effect | Evidence | Priority / next acceptance |
| --- | --- | --- | --- |
| N-01 | Browser Back leaves Jems instead of returning to the previous internal page; Forward reopens Home. | **Live failure, LIVE-05**, supported by src/legacy/ui.js:13–18 and absence of app pushState/popstate routing. | P2 because explicit in-app returns generally work. Integrate history with existing route, save, profile and learning guards; test direct entry, refresh, Back/Forward and dirty work. |
| C5 | Creative Studio’s local shelf/back actions wait for saving a new version; failed version writes can strand those actions. Global Home may still work with the recoverable draft. | Source-confirmed: creation/ui.ts:398–418,446–452,688,1308–1310. | P2 with P1 potential when the remaining shell exit is hidden in an expanded state. Test every composed exit, not just a save helper. |
| FL-06 / FL-09 | Failed login initialization keeps contextual choices hidden; operator initialization failures provide no Retry. Public header exits survive. | Source-confirmed: web/entry.js:23–28; web/manage.js:185–191,245. | P2. Provide actionable retry/access-help and test failed initial load plus expired access. |
| FL-07 | Parent settings and unsent request text have no clear leave/discard decision. Existing tests intentionally discard unsaved settings; sensitive request state is cleared on lock/leave. | Source-confirmed behavior; intended retention policy needs explicit treatment. | P2. Explain the policy and protect an uncertain submission reference. Do not persist sensitive parent text merely to satisfy a generic draft rule. |
| FL-08 | Early-grade handoff has destination choices but no visible dismiss-in-place control; Escape relies on native behavior. | Source-confirmed: src/studio/early-handoff.ts:9–20. | P2. Provide a neutral visible dismissal if returning is allowed; preserve the protected creation gate. |
| N-03 | The unsupported-browser safe-saving guard hides its only Retry control and makes the rest of the document inert, leaving no visible recovery/help destination. | Source-confirmed conditional branch: src/rewards/write-guard.ts:26–50,58–65; not executed. | P2 recovery/accessibility gap. Keep writes blocked and provide an accessible static help or safe departure route; do not bypass writer protection. |
| C6 | Closing selected art recreates the grid without returning focus to a surviving control. Done already has better handling. | Source-confirmed: src/drawing/studio.ts:136 vs 273–278. | P2. Restore logical focus and verify keyboard reentry. |

### Explicit risks requiring failure injection

| ID | Risk | Why it is not marked passed |
| --- | --- | --- |
| C2 | A never-settling IndexedDB/write promise can leave art tools saving indefinitely; upload temporarily disables every button, including Back. | Rejection recovery exists in some tools, especially paint, but an unresolved promise is a different condition. No successful runtime fault test was available. |
| FL-10 | Pals disables its Back while an action/save is pending. | Normal Back worked live. A permanent pending state was not induced; other Journey navigation may survive. |
| FL-11 | Optional Practice clears local controls before mount, without a contextual recovery when mount throws. | Source exposes the failure path, but page-level My Games remains. Test mount failure and retry; do not call this a proven total trap. |

These are **20 named main-source findings/risk groups**: three shell findings, six creative groups and eleven family/learning groups. Several table rows combine closely related IDs. The offline generated-art review artifact also has a tooling-only initialization gap (TOOL-01): initial failure can leave both Try and Close disabled before handlers are installed. The separate branch-only review-tool problem in pipeline.md is likewise outside the shipped product. Neither is counted in the 20 main application findings.

## Working patterns to reuse

The main Menu has a visible Close, native dialog containment, Escape handling, scrolling restoration and focus return. Escape/focus return was verified live. The build handoff has Stay here / Back to my idea across its phases; closing the handoff does not implicitly cancel or duplicate the job. Paint already offers Retry / Download / Leave page after a rejected save; that pattern still needs a bounded-pending case. The family privacy-request lock closes sensitive local UI before the remote request settles. Reuse these existing feature-owned patterns instead of introducing a second navigation or persistence authority.

Do not simply remove save guards or let a required question resume protected play. A correct exit both preserves the applicable work and keeps the learning, parent, privacy and spending boundaries intact. Browser-history support likewise needs coordinated guards, not a blanket history.back() callback or extra history entries that prevent departure.

## Development standard now prepared

The linked standard requires one clear onward action/choice and a visible safe exit appropriate to the surface. A page does not need redundant Back, Close, Cancel, Home and Next buttons. It needs a declared destination, consistent meaning, preserved work, bounded failure recovery and observable acceptance evidence.

The AGENTS instructions and PR template point every new/changed page to that contract. The machine-readable inventory connects current source pages, generated public routes, the static beta document and all existing UI review actions. The checker validates declarations and source paths; its meaningful pure tests cover omitted surfaces, schema mistakes and unresolved statuses.

The ordinary review coverage/build workflow runs the inventory check and its tests. Missing declarations fail that check. Known gaps remain explicit and do not become a functional pass merely because coverage is complete. The separate strict command fails on any gap or blocked record. It is a readiness aid, not a browser suite or proof of WCAG conformance. Dynamically generated dialogs, arbitrary role/flag combinations and future routing syntax still require human inventory review.

## Verification and remaining acceptance

Local production build and existing static UI coverage succeeded on the audited source. Pure checker tests and final documentation/inventory results are recorded in validation.json after integration. No application runtime files were edited in this change.

Local automated browser fault suites could not launch because Chromium was denied a required socket. An attempt to use extra sandbox permissions was automatically rejected by the approval policy; no bypass was attempted. The prepared probes therefore supply no passing evidence. Live cloud-browser checks supplied useful normal-path evidence, but did not reproduce storage rejection, indefinite storage, trusted-parent locking, operator state, all grade variants, paid backend operations or physical-device behavior.

Before accepting repaired journeys: reproduce the named defect, exercise every affected exit (including keyboard and browser history), verify the exact retained draft and owner, test the unavailable/timeout path, and repeat entry/exit to catch stale overlays or callbacks. Run the existing feature tests and the new targeted behavioral regression on the proposed source. Keep actual device and owner acceptance separate from fixture results.

The audit and development gate are ready for review as a draft change. The application findings remain unresolved; merging this documentation/checker change alone will not stop the runtime dead ends.
