# Jems navigation audit — open feature pipeline scope

Observed December 2, 2026. Read-only source inventory against exact application baseline `4db5dbe5347089fab716d08341765c7e79b2ba12`.

## Conclusion

The 30 reviewed open feature PRs do **not** represent 30 additional application releases or pages. The selected Learning and Creative integrations are merged, and several still-open draft heads are already ancestors of audited main. Other Creative drafts contain competing implementations of the same editor/picker/world surfaces.

This scan found **one held product panel absent from main**: #83's optional PostHog consent/status section in For parents. It found **one additional branch-only standalone review page**: #211's localhost synthetic workshop drawing review, with its chooser. Main also contains separate review tooling and a special localhost Gem Hunt modal, described below. None should be silently treated as a deployed child-facing destination or as behaviorally passed.

The main application page/modal audit remains the operative runtime inventory. If a historical variant is selected in the future, its exact implementation needs the new navigation acceptance contract; equivalent function names or a merged successor do not establish that branch's behavior.

## Evidence and limits

- Read all 30 selected feature PR metadata records and their complete changed-filename lists through the GitHub connector. Compared every exact head against the fixed main baseline. There were no failed comparison calls.
- Inspected source patches for branch-only UI candidates and representative overlapping My Art, Creative Studio, Studio, parent/privacy and review-host implementations. Matched the resulting destinations to current source; inspected branch-only source files where names were absent from main.
- Read selected-integration metadata for #218, #220, #226 and #281 and the integration/disposition documents in main. Historical documentation statements that these selected PRs were open are superseded by current merged metadata.
- This is **source-scope reconnaissance**, not full behavioral acceptance of 30 branches. No branch was checked out, merged, deployed, activated or modified. No PR comments were sent.
- Runtime fault tests remain blocked by the local Chromium environment (`socket() EPERM`); automatic approval review rejected extra sandbox permissions. No bypass or further browser retry was attempted. The earlier main audit's source findings and permitted live normal-path checks remain distinct from that blocked test.
- Exact full head identities appear below. The complete original changed-filename lists and connector comparison snapshots were retained separately as working evidence; the conclusions here are self-contained.

## Selected lineage

| Integration | Current GitHub status | Head inspected | Merge |
| --- | --- | --- | --- |
| [#218 Unified Learning](https://github.com/jzwyrzyk/family-game-factory/pull/218) | Closed, merged November 30 | `7d5979378a050ee3d80519c82929e69dbc58be7e` | `66daca7047b84ec1815d64519f85c922751087b9` |
| [#220 Connected Creative Universe](https://github.com/jzwyrzyk/family-game-factory/pull/220) | Closed, merged November 30 | `7d204a9b25866bbf3a3a66ccda82f91f0eaaa5d0` | `66daca7047b84ec1815d64519f85c922751087b9` |
| [#226 Consolidated release](https://github.com/jzwyrzyk/family-game-factory/pull/226) | Closed, merged November 30 | `80bed548da9d92b6df5747685c2e96afe9488b79` | `66daca7047b84ec1815d64519f85c922751087b9` |
| [#281 Collated mobile/early learning](https://github.com/jzwyrzyk/family-game-factory/pull/281) | Closed, merged December 2 | `4fece416547bd4cbcd6c850bdcb7bc3f892ae976` | `969da4ea7a9128709310d57957e6140b952a8b15` |

#218's description expressly incorporates behaviors from #192–195/#203. #220 expressly incorporates reviewed behaviors from #196–217 and prerequisites. The same consolidation merge on #218/#220/#226 is expected from their integration ancestry; it is not three separately deployed page sets. A source merge is not a deployment or release-qualification assertion.

Current baseline `docs/design-system/INVENTORY.md:5` cautions that #196–217 are competing alternatives. `docs/creative-universe/DRAWING_WORKSPACE_ACCEPTANCE.md:38` requires selecting one reader/authority/picker rather than merging competing implementations. `docs/family-beta/PRODUCTION-READINESS.md:58` keeps #83 separate. The dated `docs/history/2026-11-26/DELIVERY-STATE.md:32` classifies #50/#54/#60/#83 as independent future work and #29/#31 as retained historical contracts. `docs/issue-28/PRIVATE_SPEECH_RELEASE.md:29,39` specifically requires selective speech ports rather than importing #31's competing provider.

## Open feature PR disposition

All entries were open at this observation; all were draft except #83. “Ancestor” is the GitHub compare result `behind` with zero branch-only commits. “Diverged” is ancestry metadata, not proof of an extra page or unmerged behavior.

| PR | Exact head | Relative to main | Classification | Navigation surface and disposition |
| --- | --- | --- | --- | --- |
| [#258](https://github.com/jzwyrzyk/family-game-factory/pull/258) | `962cdc504ebdae23b8ff35b30b93f1b6ef438e9c` | Diverged (1 unique branch commits) | Operations only | DEV chat/read-aloud funding documents and scripts; no src or HTML changes. Exclude from page inventory. |
| [#217](https://github.com/jzwyrzyk/family-game-factory/pull/217) | `aea3cead13d164b7ce93fbded5fee6ecd9896eca` | Diverged (31 unique branch commits) | Creative alternative | Existing Creative Studio world composition, kept-world reuse and character picker. All changed product source paths exist in main. Reconciled behavior in selected #220; do not treat variant implementation as a new page. |
| [#216](https://github.com/jzwyrzyk/family-game-factory/pull/216) | `1ac8f5b55caaec57dbd9fe637a46e6b8c8aaea0a` | Ancestor of main | Inherited exact head | My Art role binding, playable art tests and review fixtures. Already in audited main by ancestry. |
| [#215](https://github.com/jzwyrzyk/family-game-factory/pull/215) | `ca76b5b151d4de61a5da0d66f64093530fdc1f78` | Diverged (25 unique branch commits) | Creative alternative | My Art browse/move picker, contextual art and game/world reuse. browseArtwork dialog is present in current src/drawing/studio.ts:310–370. Selected implementation represented in main; old data authorities are alternatives. |
| [#214](https://github.com/jzwyrzyk/family-game-factory/pull/214) | `c88fd2800010a9600c66a0fdf42297403ad9c85b` | Diverged (12 unique branch commits) | Creative alternative | Four illustrated Creative worlds and renderer corrections; no new top-level route or separate dialog family. Represented by selected world renderer. |
| [#213](https://github.com/jzwyrzyk/family-game-factory/pull/213) | `c4214a037088d589557edb401b1fbf6ae29cf108` | Ancestor of main | Inherited exact head | Drawing Workspace, painted worlds, paths, picker and legacy crayon compatibility. Already in audited main by ancestry. |
| [#211](https://github.com/jzwyrzyk/family-game-factory/pull/211) | `e4ea7063af5cf109d616bba3e4fe6aa7243ed205` | Diverged (21 unique branch commits) | Creative alternative + tooling | Existing Creative Studio/animation behavior plus branch-only tools/creative-game-review/index.html and its drawing chooser. Product variants represented; localhost review route is additional nonproduction scope (P02 below). |
| [#212](https://github.com/jzwyrzyk/family-game-factory/pull/212) | `f8d49082e528e449792cfc15adbe6a5e1990f524` | Diverged (17 unique branch commits) | Creative review mode | Gem Hunt review modal and localhost-only adapter. Main retains tools/creative-art-review and explicit mode/hostname guard; nonproduction mode. |
| [#210](https://github.com/jzwyrzyk/family-game-factory/pull/210) | `b9843081251ef61abfa52541e8e868688dae5007` | Diverged (14 unique branch commits) | Creative alternative | Whole-picture animation, parts preview, movement and scene reuse; actor picker filters. Same modal families exist in main; standalone asset-picker helper is superseded by selected shared picker. |
| [#209](https://github.com/jzwyrzyk/family-game-factory/pull/209) | `e370770e3ad757bc13308c0f19b36e8c98832d80` | Diverged (18 unique branch commits) | Integration branch | Creative library prerequisites, worlds, editors and validation assembled from other drafts. No independent product destination; do not count an integration as another page. |
| [#208](https://github.com/jzwyrzyk/family-game-factory/pull/208) | `0e58853773ee6873db9384048f4bcaa36047711b` | Diverged (13 unique branch commits) | Creative alternative | Editable art shelf, library and shared picker, archived/original revision handling. Existing product destinations; branch-specific asset identity/catalog implementation is not a new surface. |
| [#207](https://github.com/jzwyrzyk/family-game-factory/pull/207) | `16c4132d92e8c9d21ae20b604238656184e42fa7` | Diverged (10 unique branch commits) | Integration branch | Editable drawings, coded paths, reviewed PNGs and illustrated worlds. Same accepted editor families; no independent destination. |
| [#206](https://github.com/jzwyrzyk/family-game-factory/pull/206) | `897ac9301b0424ea163dceb22fcd0903eb3f1779` | Ancestor of main | Inherited exact head | Generated private game-art review and qualification tools; no src page additions in this PR. Already inherited; generated offline review is tooling. |
| [#205](https://github.com/jzwyrzyk/family-game-factory/pull/205) | `ac5bc7942e40057013f316440574122ad95a8c48` | Diverged (2 unique branch commits) | Qualification only | World/art compatibility test and UI-review workflow changes. No product page. |
| [#204](https://github.com/jzwyrzyk/family-game-factory/pull/204) | `ba220630d229ad5cf46ceca3dcb8fc3afc3a2223` | Diverged (1 unique branch commits) | Validation only | Reviewed PNG and family artwork validation. No product page. |
| [#203](https://github.com/jzwyrzyk/family-game-factory/pull/203) | `33d608602e584ad532aa0a15eb6709f3a70302d4` | Ancestor of main | Inherited exact head | My Art pointer input reused by learning paper. Already inherited; no new route. |
| [#202](https://github.com/jzwyrzyk/family-game-factory/pull/202) | `80fab162842b2cc99bb9e0dfdae5e7ed17ab2b10` | Diverged (2 unique branch commits) | Qualification only | Private sprite-slot offline sandbox fixture and tests. No product page; fixture-generated HTML is review tooling. |
| [#201](https://github.com/jzwyrzyk/family-game-factory/pull/201) | `114e03b44253f85a715fe6f0d84e868c8b573f55` | Diverged (7 unique branch commits) | Creative alternative | Drawn movement-path editor in Creative Studio. Main contains src/creation/motion-editor.ts, audited as C15. |
| [#200](https://github.com/jzwyrzyk/family-game-factory/pull/200) | `19189bf436369bd6deca26b9fa6fd635b04c1317` | Ancestor of main | Inherited exact head | Four world assets and illustrated-art registry. Already inherited; no new route. |
| [#199](https://github.com/jzwyrzyk/family-game-factory/pull/199) | `5a0970e487d8630eeafd8f8792b092c17936c425` | Diverged (2 unique branch commits) | Creative alternative | Editable original drawing/legacy crayon source and revisions. Current drawing editor and saved-art states cover the functional surface; source implementations differ. |
| [#195](https://github.com/jzwyrzyk/family-game-factory/pull/195) | `04341b0d529dbc3eec88de4d06d679e03168203b` | Ancestor of main | Inherited exact head | Learning/game continuity plus standalone owner UI-review shell and dialogs. Already inherited; main tools/ui-review/shell.html is separate review tooling. |
| [#194](https://github.com/jzwyrzyk/family-game-factory/pull/194) | `6262e95ac9e5f033e5c9de621b319334da133940` | Diverged (3 unique branch commits) | Learning reconciled | Literacy workspace; remaining compare delta is only docs/context/registry.json. No new page or modal beyond audited learning workspace. |
| [#193](https://github.com/jzwyrzyk/family-game-factory/pull/193) | `22ddfcadeb944e06b8d4d5cb12b1caa3a1c0438c` | Diverged (2 unique branch commits) | Learning reconciled | Math models/workspace; remaining compare delta is CSS and docs registry only. No new page or modal beyond audited learning workspace. |
| [#192](https://github.com/jzwyrzyk/family-game-factory/pull/192) | `a42cd2ac5cbc9b20cfb4b0aa83f680457414a56f` | Diverged (1 unique branch commits) | Learning reconciled | Shared learning surface/support tools; remaining compare delta is CSS and docs registry only. No new page or modal beyond audited learning workspace. |
| [#83](https://github.com/jzwyrzyk/family-game-factory/pull/83) | `1385c9fb41ccb41ceab71fc2bbd273a52580dafa` | Diverged (10 unique branch commits) | Held independent feature | NEW optional Help improve Jems consent/status section in For parents; src/analytics/privacy.ts is absent from main. Add held panel P01 to future acceptance; do not activate or claim main coverage. |
| [#60](https://github.com/jzwyrzyk/family-game-factory/pull/60) | `be3c3cd964d88530afecbd5b1a5252ac5723a54c` | Diverged (55 unique branch commits) | Held research | Objective 2 assessment slots/instrument/scoring documents and tools; no src or HTML files. Research artifact, no product navigation surface. |
| [#54](https://github.com/jzwyrzyk/family-game-factory/pull/54) | `d34d25d77ced34859d9f2296d4b4b36929378e7b` | Diverged (33 unique branch commits) | Held research | Learning-evidence benchmarks, independent assessment/scoring documents and tools; no src or HTML files. Research artifact, no product navigation surface. |
| [#50](https://github.com/jzwyrzyk/family-game-factory/pull/50) | `1acb0901601aadf9eb6d4d0a7b278b82131535be` | Diverged (3 unique branch commits) | Held code prototype | Native edit manifest/router; no UI/page files and no new dialogue surface. Future wiring requires a new inventory update; no current new page. |
| [#31](https://github.com/jzwyrzyk/family-game-factory/pull/31) | `1585f71703bd6e7ac33d08317fa080add490b505` | Diverged (63 unique branch commits) | Historical selective ports | Private speech/conversation controls inside existing Studio; no new page family. Required speech components selectively ported; alternative model-provider architecture is not selected. |
| [#29](https://github.com/jzwyrzyk/family-game-factory/pull/29) | `cac96300e5b9e5577c820c463135360f979b3c19` | Diverged (26 unique branch commits) | Historical policy | Safety-policy and fail-closed server contracts plus builder client. No new page; do not import as a second policy implementation. |

## P01 — Held optional analytics panel (#83)

**Source:** [src/analytics/privacy.ts at exact head](https://github.com/jzwyrzyk/family-game-factory/blob/1385c9fb41ccb41ceab71fc2bbd273a52580dafa/src/analytics/privacy.ts); [builder wiring](https://github.com/jzwyrzyk/family-game-factory/blob/1385c9fb41ccb41ceab71fc2bbd273a52580dafa/src/builder/ui.ts); parent dashboard patch adopts `jemsAnalyticsPrivacy` into Settings.

This is a section, not a new top-level page or modal. It is absent from current main and must remain in the held-feature inventory until selected.

| Navigation dimension | Source observation / acceptance still required |
| --- | --- |
| Entry | Created only when analytics is configured; initially hidden. Parent-unlock path calls `show()`; adult-session parent entry calls `showAdult()`. |
| States | Off, unavailable/not configured, guardian request pending, enabled, revoked, expired; requesting/withdrawing; adult-session scope vs family scope. |
| Primary/next | Request family reporting or Enable for this adult session; Stop reporting when pending/enabled. Required notice checkbox and family guardian affirmation. |
| Back/up/exit | Inherits For parents navigation. No overlay or separate local Close button. Busy state gates local handlers, not the parent shell. `factory-page` and `factory-profile` hide/reset it. |
| Pending work | `generation` ignores late UI results after hide/profile changes. Already submitted server requests are not cancelled by navigation, so reopen must reconcile the authoritative choice. Acceptance must verify this rather than promise rollback. |
| Failure/retry | Failed enable/withdrawal renders status; repeat action remains possible when busy clears. Status-load failure tells the parent to reopen the section; there is no dedicated Retry control. |
| Browser/direct entry | No new URL or history entry. Uses the inherited parent page. |
| Keyboard/focus/touch | Native form controls and a polite status region are present. No new focus management is added; no keyboard or physical-device result claimed. |
| Audit status | New held panel identified; source review only. No demonstrated current-main blocker. Requires pending/error/leave/reopen tests before selection. |

## P02 — Branch-only localhost drawing review (#211, inherited by its descendants)

**Source:** [tools/creative-game-review/index.html](https://github.com/jzwyrzyk/family-game-factory/blob/e4ea7063af5cf109d616bba3e4fe6aa7243ed205/tools/creative-game-review/index.html), [host.ts](https://github.com/jzwyrzyk/family-game-factory/blob/e4ea7063af5cf109d616bba3e4fe6aa7243ed205/tools/creative-game-review/host.ts), [serve.ts](https://github.com/jzwyrzyk/family-game-factory/blob/e4ea7063af5cf109d616bba3e4fe6aa7243ed205/tools/creative-game-review/serve.ts), and [branch picker](https://github.com/jzwyrzyk/family-game-factory/blob/e4ea7063af5cf109d616bba3e4fe6aa7243ed205/src/assets/creative-picker.ts).

The HTML source is absent from current main. `serve.ts:34–45` serves its own `/` and hidden `/frame`, bound to `127.0.0.1`; `host.ts:1` explicitly says it has no entry in either shipped application. It is a qualification fixture, not a normal product destination.

| Surface/state | Entry/next/return and source risks |
| --- | --- |
| Review initial/loading | Load standalone local URL; seed synthetic art, then enable Choose drawing. No Home/Back route to the application; browser close/back is the fixture's only outer exit. |
| Drawing chooser | Native modal with Close, title and library/search. Choice closes/resolves; Escape uses native dialog cancel. Page/profile events dismiss and dispose picker resources. Explicit focus restoration is absent, so host-focus behavior is unverified. |
| Playing | Move left/right buttons and canvas arrow keys. Changing art opens chooser again. `pagehide` stops frame, closes port and clears pending timeout. |
| Frame unavailable | Six-second frame deadline stops playback and asks for another drawing; chooser can normally remain/re-become enabled. |
| **Initial storage/seed error** | **Concrete dormant dead end:** HTML `index.html:11` starts Choose disabled. `host.ts:102–111` awaits `seedSyntheticRock()` before enabling it; failure reaches `unavailable()` at line 26, which never enables Choose. Copy asks the reviewer to choose a saved drawing while the button remains disabled. No Retry exists. Source-confirmed, not browser reproduced; does not affect current main. |
| Decode/loading stall | `launch()` awaits art resolve and `room.decode()` before the frame watchdog; Choose is disabled by its handler until this settles. No earlier deadline or cancellation is explicit. Source risk, not reproduced. |

If this fixture is revived, repair its initial-error retry and decide whether it requires a visible review-home exit. Do not turn a nonproduction fixture issue into a current-main release blocker.

## Review tooling already present in main

- `tools/ui-review/shell.html` from the selected Learning/Creative integrations is an owner-review gallery with Concern, Findings and Coverage dialogs. It is separate from the child application; the current shell's normal and error exits should stay in the tooling inventory.
- `tools/creative-art-review/gem-hunt.ts` supplies a special local review modal. `src/creation/ui.ts:1036–1044` requires both `creative-art-review` build mode and a localhost hostname before importing it; `package.json:48` runs its dedicated build/test. #212 does not add a production page.
- #206's generated-art review-page generator and #202's sandbox qualification host create review HTML; their filename lists add no standalone production route. Their feature acceptance must not be conflated with real household or hosted browser navigation.

## Required scope rule going forward

Keep a navigation inventory entry for every selected page, modal, full-screen surface, pending state and error state. Also tag the release status: selected current source, held proposal, historical alternative, or review tooling. A change that activates a held panel or switches to an alternate implementation must update the inventory and run that exact branch's entry/forward/back/close/pending/error/focus acceptance before it can be called covered. This avoids both missing future UI and overstating current acceptance.
