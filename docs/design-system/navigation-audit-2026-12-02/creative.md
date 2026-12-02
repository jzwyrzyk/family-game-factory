# Jems creative, artwork and play navigation audit

Baseline: `4db5dbe5347089fab716d08341765c7e79b2ba12` (December 2, 2026). Source inspected from an isolated checkout.

This inventory distinguishes source-reviewed controls from executed behavior. An exit shown in source is not a complete acceptance pass. No application code has been edited by this audit agent. The inventory contains **40 named surfaces/state groups** across artwork, Creative Studio and play.

**Execution status: BLOCKED, not an application test failure.** Initial local browser attempts found a missing Playwright browser and a broken system Chromium launcher. The parent then installed Chromium, but the environment denied its `socket()` operation and automatically rejected the requested sandbox exception. Per the parent instruction, no further local-browser attempts were made. `creative-navigation-repro.cjs` is an **unexecuted reproduction script**, not a passing/failing receipt; no `creative-navigation-repro-results.json` was produced. The parent separately verified normal My Art → Draw → Close → My Games in the authenticated DEV browser. That normal journey does not prove the error cases below.

## Highest-priority findings

### C1. Movement editors can trap the child when local saving fails

**High — source confirmed; synthetic browser reproduction prepared.**

- **Simple moving parts:** `src/drawing/child-parts.ts:97–107,284–288`. Edits enqueue a draft. A failed draft write leaves `savedSequence < sequence`. Both the visible Close button and Escape call `flushDraft()`; rejection only writes an error message. There is no download, confirmed discard, or leave-anyway action. Done also begins by flushing the same draft (`290–303`), so a persistent quota/permission failure blocks both exit and completion.
- **Advanced parts designer:** `src/drawing/lab.ts:123–142,457–458`. The same pattern: Close/ESC retries a required draft save; failures keep the modal open with an error. No alternative escape is present. The normal Close button is disabled while saving (`175–176`).
- **Plot a path with arrows:** `src/drawing/step-editor.ts:142–162`. Close/ESC awaits the draft queue and closes only when `failure` is absent. Close does not itself retry the rejected draft. A subsequent successful edit or Keep is required; persistent failure leaves no exit.

**Required behavior:** retain memory and prior saved version; show Retry, Download work and an explicit confirmed Leave without latest changes (or leave with a separately recoverable draft). Bound pending writes. Apply the same policy to Close, Escape, Back, Home and profile changes. Do not silently discard edits.

### C2. Artwork modal saving can become an unbounded exit lock

**High-risk source gap — unresolved/stalled operation needs fault-injection verification.**

Painting, background edits, picture tools, movement animation, movement paths and picker upload/camera block Close/ESC while saving. The local art persistence layer has no deadline for opening/transaction completion (`src/drawing/library.ts:101–130`); sketch autosave waits its checkpoint promise indefinitely (`src/drawing/sketch-autosave.ts:26–57`).

For drawing, `src/drawing/paint.ts:531–539` makes both Close and Escape await that promise, and `saving=true` stops subsequent escape attempts. Normal **rejected** saves do have Retry/Download/Leave page (`paint.ts:209–246`); the gap is a promise that never settles. Picker upload disables every button, including Back, until both original storage and automatic cutout settle (`picker-create.ts:50–61`).

**Required behavior:** bounded pending-operation recovery, memory/export preservation, clear truthful save status, a cancelable/escapable wait, and stale-result guards. Do not interpret a UI exit as cancellation of a persisted operation unless confirmed.

### C3. Whole-picture animation closes without protecting unsaved changes

**Medium/high — source confirmed; synthetic browser reproduction prepared.**

`src/drawing/animation-editor.ts:175–178` closes immediately on Close and on normal Escape. “Bring its parts to life” also closes first. Move, world, pace and drawn path exist only in local variables until Save animation (`179–191`). There is no dirty-state check, autosave or confirmation. Closing then reopening starts from the last saved rig/defaults, silently losing current work.

The original image remains safe. This is loss of the child's new movement design, not corruption of original pixels.

### C4. Creative Studio Draw a path has inconsistent close/save behavior

**Medium — source confirmed.**

`src/creation/motion-editor.ts:41–46,86–92` keeps path/name/speed in memory until “Add path to my blocks.” Close/ESC silently discards an uncommitted path. While adding a path, every button including Close is disabled, but Escape retains native dialog cancellation because no `cancel` guard exists. A pending host apply can subsequently finish after the dialog disappears. This needs one explicit, consistent cancellation and draft policy, plus focus restoration.

### C5. Creative Studio exits depend on successful version persistence

**Medium/high — source confirmed conditional failure; global Home offers a separate route, so do not call the entire app a total trap.**

The local My Games exit (`creation/ui.ts:1308`), My scenes (`446–452,1309–1310`), Back to my game (`688`), and in-scene learning exit (`369–371`) await `saveVersion()` before navigating. `saveVersion()` rejects on failed version persistence (`414–418`), and the action wrapper only reports the error (`224`). The already accepted edit was previously autosaved (`398–405`), but the exit cannot use that recoverable draft without producing a new version.

The shared global Home path does not call `FG.creation.flush()` in `studio/ui.ts:1125`; it can leave and later recover the draft. However, it is absent from native fullscreen/expanded editor framing, and requiring children to discover a different Home is inconsistent. **Download editable scene** is a useful recovery action (`creation/ui.ts:1354–1364`) but stays behind More and does not itself unblock the local exits.

### C6. Selected-art close drops focus

**Medium — source confirmed.**

The selected-art details X hides the pane and recreates the grid (`drawing/studio.ts:136`), with no focus target. The currently focused close control becomes hidden, and the prior grid card has been replaced. By contrast, saved-art Done deliberately focuses the recreated card (`273–278`). Reuse that restoration behavior for ordinary details Close and metadata save.

### Not counted as defects without further evidence

- Creative Studio hides the extra My scenes button on narrow phones and short landscape (`creation/style.css:244–267`) but retains My Games and a My scenes entry under More. This is not itself a no-exit finding.
- Native learning failure fallback in `legacy/ui.js:39` lacks an inline Leave button despite its copy. But `learning/host.ts:107` emits learning-active false on mount failure, restoring the host toolbar; a surrounding My Games remains. Treat this as consistency/recovery improvement, not a demonstrated trap.
- Required learning blocks Escape intentionally (`creation/ui.ts:147`); its visible leave callback exists (`370`). It should leave the activity without fabricating a correct answer or resuming a checkpoint-gated game.

## Complete inspected surface inventory for this domain

Status key: **S** = source-reviewed normal paths exist, **G** = identified gap, **B** = browser behavior requires execution, **P** = browser reproduction added separately. All rows still require integrated deployed-device acceptance. Browser Back/Forward and direct-entry routing are owned by the parent shell audit; these feature modules do not register route history for their inner states.

| ID | Surface / states | Entry and forward action | Back / close / exit | Preservation, errors and focus | Status / primary source |
|---|---|---|---|---|---|
| A01 | My Art shelf: empty, populated, search, archive, paging | Home/menu → Draw here; Add a picture; art card | My Games | Read errors appear in artStatus; header exit still exists; direct `?art=1` via shell | S/B; `drawing/studio.ts:37–128,373` |
| A02 | Selected artwork detail; metadata; versions; game role | Art card → Keep drawing / Make it move / Use in Creative Studio / make game | X closes details; My Games | X loses focus (C6); metadata fields require Save details; no dirty warning for unsaved metadata | G; `drawing/studio.ts:129–256` |
| A03 | Saved artwork success, cleanup failure | Draw/save → Done, Keep drawing; optional movement/background | Done returns grid and focuses saved card | Original saved before automatic cleanup; cleanup failure truthful; pending refresh still awaits | S/B, C2; `drawing/studio.ts:258–307` |
| A04 | Choose artwork / Choose art to move dialog | More art options → selected asset; Add my art | Back and native Escape | Close remains while picker loads/errors; guard discards stale results; no explicit manual focus restore | S/B; `drawing/studio.ts:309–369` |
| A05 | Add my art dialog, upload/camera/draw | Picker → Draw here / Upload / Take a photo | Back, native Escape while idle | Upload disables all buttons/cancel until save+cleanup resolve; nested drawing retains target | G C2; `drawing/picker-create.ts:8–66` |
| A06 | Unfinished drawing picker | Draw here → Open my drawing / New / Download / Discard | Close/native Escape | Close available even while reading; late read ignored after close; discard confirms | S/B; `drawing/sketch-draft-picker.ts:16–73` |
| A07 | Interrupted Keep recovery | Opening drawing → Finish save / Resume / Discard | Close/native Escape | Discard confirms and keeps prior art; choice guards profile/page | S/B; `drawing/paint.ts:37–65` |
| A08 | Draw workspace: default, tools, focused, saving, failed save | Draw here or Keep drawing → Save | Visible Close/ESC | Normal drafts, Retry/Download/Leave page on rejected saves; stalled flush locks exit (C2); opener restored | G C2; `drawing/paint.ts:131–174,209–246,516–585` |
| A09 | Legacy crayon editing | Keep drawing of legacy source → Save | Close/ESC | Serialized draft; failed save Retry/Download/Leave; stalled flush risk; opener restored | S/B with C2; `drawing/legacy-crayon-editor.ts:136–168` |
| A10 | Trim, turn & clean up picture tools | Details → Save new picture | Close/ESC uses discard confirm | Prior original retained; no edit discard while busy; opener restored; pending deadline gap | S/B with C2; `drawing/picture.ts:31–63` |
| A11 | Fix background: restore/remove/zoom | Details or saved panel → Save copy | Close/ESC with dirty confirm | Original preserved, reversible derivative; busy blocks close; opener restored | S/B with C2; `drawing/background-editor.ts:184–211` |
| A12 | Simple moving parts: new/recovered/preview/saving/error | Make it move → Done; Advanced | Close/ESC awaits draft | Persistent failed draft blocks exit+Done; original safe; C1 | G; `drawing/child-parts.ts:97–107,284–320` |
| A13 | Advanced parts designer: edit/preview/recovered/saving/error | Advanced → save version / use in game | Close/ESC awaits draft; preview Back to scene | Persistent failed draft blocks exit; queued writes; original preserved | G C1; `drawing/lab.ts:123–142,457–458,597–657` |
| A14 | Plot a path with arrows | More choices → arrows, Save, Edit parts | Close/ESC after draft success | Failure prevents close; close does not retry; no explicit focus return | G C1; `drawing/step-editor.ts:130–171` |
| A15 | Draw a path for artwork | More choices → path / Play path / Save path | Close/ESC confirms unsaved path | Previous rig retained; busy blocks close; opener restored | S/B with C2; `drawing/motion-editor.ts:44–75,167–193` |
| A16 | Whole-picture animation: move/path/preview/paused | More choices → Save animation / parts | Close/ESC | Unsaved design discarded without confirmation; busy blocks close; opener restored | G C3; `drawing/animation-editor.ts:33–78,175–200` |
| A17 | Library import/restore/export, file chooser | More art options → native file prompt | Native cancel; My Games | File selection does not navigate; errors show artStatus; original/restore behavior outside nav audit | S/B; `drawing/studio.ts:374–400` |
| C01 | Creative Studio first introduction | Home/menu → arrows → Play | Skip for now / Explore Creative Studio; My Games | Transient demonstration, no saved work expected; dismissal failure blocks skip but Home remains | S/B; `creation/introduction.ts:11–42` |
| C02 | Creative Studio landing + saved scenes | Make scene / Rebuild / Experiment / saved card | My Games | Shelf errors retain global/local exit; loading state should be verified | S/B; `creation/ui.ts:99–108,443–466` |
| C03 | Make a scene: world/starter selection | Choose world/starter/Pal → editor | Creative Studio landing; My Games | Scene created before opening; action queue serializes; blocked storage reports status | S/B; `creation/ui.ts:103–108,446–469` |
| C04 | Rebuild a scene chooser | Choose challenge / continue / start new | Creative Studio landing; My Games | Existing challenge history retained; no forced completion | S/B; `creation/ui.ts:660–673` |
| C05 | Scene code/play workspace; first steps/more tools | Add action → Play / Keep | My Games, My scenes; More → My scenes | Version-save failure blocks local exits (C5); draft saved before committed edit; global route separate | G; `creation/ui.ts:398–418,1308–1315` |
| C06 | Scene draft recovery | Open existing scene with draft | Resume draft / Use saved version; Home still available | Edits gated until explicit choice; kept version protected | S/B; `creation/ui.ts:112,429–438` |
| C07 | Code/Play view switch and fullscreen/expanded | Code / Play / Full screen | Exit view, native full-screen Escape, Home | Fullscreen fallback preserves scene; exit view independent of save; normal browser tests exist | S/B; `creation/ui.ts:1268–1315,1621–1627` |
| C08 | Scene settings and More disclosures | Characters & tools / More → selections | Done for Scene settings; click summary/outside | Scene settings Done restores summary; generic Escape does not explicitly close these details | S/B; `creation/ui.ts:127,1317–1321,1615–1627` |
| C09 | Saved versions overlay | More → Saved versions → Open version | Close | Close only hides overlay, lacks explicit focus return; opening version saves first | S/B; `creation/ui.ts:133,1401–1409` |
| C10 | Challenge Watch/Check feedback + hint | Watch goal / Check my scene / hint | Keep coding; ESC dismisses feedback; Home | Hints recorded; feedback close returns focus; other exits may save first | S/B; `creation/ui.ts:690–746,1623–1626` |
| C11 | Character picker + private art/catalogue | Add character → select art/Pal; My Art | Close/native Escape | Picker remains closable during load; live guards; selecting My Art saves version | S/B; `creation/ui.ts:143,1410–1488` |
| C12 | Choose art version dialog | Actor → Choose version → choose art | Close/native Escape | Source pin scope preserved; no automatic new version adoption | S/B; `creation/ui.ts:142,1413` |
| C13 | Choose a world picture dialog | Scene settings → Use my artwork | Close/native Escape | Empty/error keeps Close; late completion guarded; selection explicit | S/B; `creation/world-settings.ts:34–65` |
| C14 | Visual world editor; art/saved-world drawers | World → backdrop/decorations → Done | Done/ESC; always active | Mutations autosave; close does not wait for pending mutation; late visual updates epoch-guarded | S/B; `creation/world-editor.ts:24–47,71–112` |
| C15 | Scene Draw a path dialog | Private actor → Draw a path → Add path to my blocks | Close/native Escape | Uncommitted path silently discarded; Close disabled while submit but Escape not (C4) | G; `creation/motion-editor.ts:41–46,86–92` |
| C16 | Required scene learning dialog | Play/check after due checkpoint → answer/continue | Visible My Games; Escape intentionally prevented | Leaving awaits version save (C5); no fabricated completion | G conditional; `creation/ui.ts:146–147,356–377` |
| C17 | Scene import/export/video recording/error | More or shelf file chooser; Download; Save video/stop | File cancel; normal scene exits stop recording | Editable export works independently of version save; art bundle may read storage | S/B; `creation/ui.ts:1221–1243,1354–1398` |
| P01 | Fitted native/curated game play | Ready to Play / saved game → play | Visible My Games; Full screen/Exit fullscreen | Host exits independent of game code; cleanup restores scroll and toolbar | S/B; `studio/play-view.ts:173–237,253–295` |
| P02 | Native game's own entry/hero chooser, pause/tools | Host opens game → choose/start/resume | Host My Games, game controls | Host fits chooser and touch areas; per-game gameplay acceptance is separate | S/B; `studio/play-view.ts:105–170`; `tests/play-view-browser.cjs` |
| P03 | Generated preview loading/ready/error | Host starts trusted frame; learning cover as needed | Host My Games/fullscreen, preview recovery | Preview sandbox cannot own exit; remove frame/dispose learning on leave | S/B; `studio/ui.ts:916–930`; `studio/play-view.ts` |
| P04 | Required native/preview checkpoint | Due checkpoint → answer → resume | Learning My Games; fullscreen under Help | Host toolbar hidden only while activity owns exit; exception resets active state | S/B; `legacy/ui.js:29–40`; `learning/host.ts:107`; `studio/play-view.css:70–83` |
| P05 | Native game result | Win/loss → Next/Retry | Arcade/My Games | Results have explicit resultHome; older game route intercepted by host | S/B; `legacy/ui.js:56–69`; `studio/ui.ts:1744` |
| P06 | Game How to play | Help → instructions | Got it; host Home | Help returns to play; tests must include small screen/focus | S/B; `studio/ui.ts:182,1755` |

## Existing coverage read (not rerun by this audit agent unless separately recorded)

- `tests/child-parts-browser.cjs`: normal draft Close/reopen at desktop/tablet/phone, save failure recovery after **restoring** storage, original pixel preservation. It does not accept a permanently failing draft and prove an independent escape.
- `tests/animation-editor-browser.cjs`: move/world/path preview and save; no assertion that Close/ESC preserves or explicitly discards unsaved animation.
- `tests/creation-learner-browser.cjs`: fullscreen fallback, native fullscreen exit, feedback, required learning leave across eight viewport sizes.
- `tests/creation-recovery-browser.cjs`: eight backup/recovery journeys; normal exit flushing; not a failing version-save exit.
- `tests/play-view-browser.cjs`: visible host/learning exits, menu Escape/focus and game controls across responsive contexts.
- `tests/navigation-continuity.cjs`: shell-level continuation; parent agent owns execution and the broader route audit.

## Suggested prevention gate for these domains

1. Register each page, dialog and important loading/error state with its opener, primary action, safe exit, dirty-state policy and focus-return target.
2. Parameterize one test over the inventory for normal Close/Back/Home/Escape as applicable, including small touch viewport and keyboard only.
3. For every persistent editor, inject both a **rejected** write and a **never-settling** write. Require truthful status, original data intact, bounded wait and an independent safe escape; an indefinitely retryable button is not an escape.
4. Verify Close then reopen matches the declared saved/draft state. Require an explicit discard decision for memory-only edits. No silent loss through Escape or switching to another editor.
5. Treat a hidden parent route, body scrolling workaround or browser tab close as failure when the current screen declares an in-app exit.
6. Keep acceptance scoped: source inventory, synthetic browser pass, deployed browser pass and physical-device pass are different evidence.
