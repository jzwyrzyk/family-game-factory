# Jems navigation audit — family, public entry, profile and learning surfaces

Baseline: `4db5dbe5347089fab716d08341765c7e79b2ba12`.
Scope: repository source at the baseline above.
Audit date: December 2, 2026.

## Evidence boundary

This is a **source inspection**, including the existing test and UI-review inventory. It is not a declaration that these pages passed UAT. No application code was edited. Local browser launch was blocked by the execution environment, so no local fault probe was executed. No successful browser execution, authenticated beta session, offline fault injection, or assistive-technology test is claimed here. Separate live-DEV observations belong to the main audit report; they do not change the source-only evidence classification here.

Read root `AGENTS.md`, current canonical doctrine/architecture/delivery sections, design-system instructions and coverage inventory. Current expectations already call for an obvious next action and visible exit. The gaps below are in implementation, state coverage, and acceptance enforcement. Shared controls and explicit dialog patterns already exist and should be reused.

All source references below are relative to the checkout and are **baseline line numbers**. “Present” means visible controls and handlers are present in source; it does not mean browser verified. “Defect” means a concrete source path violates the navigation contract. “Risk” needs a behavioral test. “Gated” means source exists behind configuration/authorization/build conditions; inclusion is not evidence it is currently released.

## Findings to prioritize

### FL-01 — Parent Center's Back to jems can fail repeatedly when remote locking fails

**High priority; source-confirmed broken exit path, runtime reproduction blocked.** After a parent opens the unlocked center, `leave()` captures `active || state?.unlocked`, calls `closeLocal()`, awaits `clearParentAccess()`, and returns on rejection before invoking the navigation callback (`src/parent/center.ts:298–305`). Local sensitive controls are cleared (`292–295`), but the view stays on Parent Center. The captured `state.unlocked` is not updated by `closeLocal`, so the next Back click again chooses the same remote-dependent path. The access-change listener only updates via `activate()` when `active` is true (`344`), which has already been set false.

Remote locking closes the client proof first and can reject with `PARENT_LOCK_UNCONFIRMED`; this is a supported failure state, not hypothetical unreachable code (`src/parent/access.ts:157–173`). The header still offers Back to jems (`center.ts:44`), but its visible promise is broken. The surrounding application menu or beta public logo may provide another route, so this is **not yet evidence that every possible escape is blocked**. It is precisely the sort of primary-exit failure the user describes.

Acceptance: unlock; make only the remote lock request fail or time out; press Back; verify the UI safely leaves sensitive parent content and reports the unresolved remote-lock state without falsely claiming revocation. Repeated Back must not depend on stale access state. Preserve the authorization boundary; safe navigation and truthful revocation status need to be designed together.

### FL-02 — Unsubmitted creative English writing is lost on ordinary exit

**High priority for child work; source-confirmed data-loss path, runtime reproduction blocked.** The creative-writing field has no input autosave or leave interception. `saveCreativeDraft()` reads its value only in the submit handler (`src/language/activity.ts:213–226`). `dispose()` aborts listeners, records an interrupted attempt, calls save on the model, and removes the root without reading the field (`233–238`). The ordinary workspace exit is present (`src/learning/workspace/shell.ts:34–41`); switching Practice subject also disposes the old activity (`src/legacy/ui.js:85–86`). Thus typed but unsent writing can disappear on a valid navigation action, even though the activity itself offers “Save my writing and keep playing.”

Acceptance: type a distinctive unsent paragraph, leave via the activity Back, page My Games, and subject switch; ensure durable recovery or an explicit Keep writing / Save and leave / Discard decision. Test failed persistence separately so the page does not silently pretend saving succeeded.

### FL-03 — The household-transfer document has no application exit or completion destination

**High priority when this gated surface is used; source-confirmed.** `server/beta/web/transfer.html:1` is a standalone document with source-copy and target-restore controls, no common masthead and no Home, Back, Cancel or Done. Both success branches only set status text (`transfer.js:20,28`), and initial mapping failure only sets text (`32`). A person must use browser navigation or edit the address. The route is allowed only on the protected household host when `householdPrivateHost.sourceOrigin` is set (`server/beta/owner-host.ts:39–45`); current deployment enablement has not been established.

Acceptance: both source and target modes, empty/unavailable mapping, request failure, copy complete, restore complete; provide a safe visible destination that preserves the originals and correctly identifies which host the person is leaving.

### FL-04 — Public/beta document failures can become raw JSON or bare denial text

**High priority for direct-entry recovery; source-confirmed handler behavior.** The beta router's catch emits the same JSON error response for document requests and API requests (`server/beta/router.ts:195–203`). A denied `/manage`, unknown or unavailable family document, or other failed document route can have no application-provided recovery navigation. The protected household handler instead returns bare `Private household access required.` text (`server/beta/owner-host.ts:56`). Neither path includes Home, sign-in/access help or retry.

Acceptance: authenticated and unauthenticated direct URLs, nonexistent URL, expired access, unavailable family, and service failure must produce a human-facing document fallback while retaining correct status/security semantics. API responses should remain API responses.

### FL-05 — Family “End play” requires a successful network request before leaving

**High priority for a dependable session exit; source-confirmed behavior.** `server/beta/web/play-session.js:18–25` awaits `/entry/end` or `/entry/forget` before invoking `leave()`. On failure it only displays “Could not finish this action. Check your connection.” The workshop remains visible and interactive until a later session check/confirmed deadline changes it. This is distinct from successfully revoking the server session: a safe local exit must remain possible while accurately reporting whether remote termination was confirmed. Parent link and other navigation still exist (`server/beta/hosting.ts:45`), so this is a failed named exit, not a proven absolute browser trap.

### FL-06 — Login initialization error hides every contextual next step

**Medium priority; source-confirmed.** `/login` starts with `#loginChoices` hidden. Only success reveals them; initial status failure changes text to “Connection interrupted. Reload to check this device.” (`server/beta/pages.ts:26–27`; `web/entry.js:23–28`). No retry button appears and no enrollment/recovery choices are revealed. The public logo, About, Privacy and Contact survive. Add an actionable retry/recovery state instead of requiring browser reload knowledge.

### FL-07 — Parent settings and request drafts have no leave/discard decision

**Medium priority; source-confirmed state behavior, severity depends on intended semantics.** Learning settings are editable form state until Save (`src/legacy/ui.js:122,142–145`); returning to the form reloads persisted values. An existing test intentionally checks this discard behavior (`tests/learning-profile-browser.cjs`, unsaved grade leave/return assertion). It still needs an explicit user-facing draft policy.

Parent request composition retains the pending operation in memory during uncertain submission (`src/parent/request-desk.ts:139–154`), but `clear()` deletes the draft and pending operation (`164`) and is invoked on leave, lock and expiry (`src/parent/center.ts:292–295,339`). Security-driven scrubbing is appropriate; the UI should warn about losing unsent work and provide a non-sensitive recovery/reference strategy for uncertain submission. Do not simply persist private parent text without a privacy decision.

### FL-08 — Early-grade handoff has no visible dismiss-in-place control

**Medium priority for touch consistency; not an absolute dead end.** `src/studio/early-handoff.ts:9–20` creates a modal with three destinations: get a grown-up, play games, create a scene. Escape uses the native dialog default, but there is no Close, Cancel or Back to the originating page. A touch user must choose a different destination to dismiss it. A failed save can reopen it with the same choices (`17`). Add an explicit neutral close if returning to the originating state is allowed by the product policy.

### FL-09 — Operator initial load failure has no Retry control

**Medium priority; source-confirmed.** `/manage` starts with an empty console. A failed authoritative state request throws before navigation and sections are built (`server/beta/web/manage.js:185–191`); the startup catch only writes error text (`245`). Metrics-only failure says “Refresh to read the authoritative snapshot” (`154`), but this document has no dedicated Refresh control. A public header exit remains. Add explicit retry; test partial/complete load failures and expired administrator access.

### FL-10 — Pals' own Back is disabled while any save/action remains pending

**Risk, not a confirmed permanent trap.** Pals wraps even navigation in `perform()`, returns when saving, and disables Back when `localSaving || state.saving` (`src/pals/ui.ts:214–216,248–265,309–321`). Its normal loading/error states retain Back. A stalled IndexedDB/save path needs a bounded failure test; surrounding Journey navigation may remain usable. Do not label this a current hard dead end without that test.

### FL-11 — Optional Practice mounting can remove Start without a local error recovery

**Risk/consistency gap.** `nextLab()` empties controls before calling `FG.learning.mount()` without catching thrown mounting errors (`src/legacy/ui.js:98–101`). The host resets active state and rethrows (`src/learning/host.ts:107`). A page-level My Games exit exists independently (`src/studio/world-navigation.ts:26–33`), so source does **not** establish a full trap. The partial-capability family learning adapter likewise lacks a catch around later subject-button mounts (`src/family-beta/learning.ts:13`), although My workshop is persistent. Add fault injection for unsupported/damaged learning state and a contextual retry or return.

## Cross-cutting navigation and accessibility observations

- Internal application pages, Parent sections, report tabs, Journey sections and activity steps are local state changes rather than URLs. Browser Back/direct-entry behavior is a **shared-shell issue owned by the root audit**; this subaudit does not claim individual browser-history passes. Beta documents use real URLs, but many successful form routes use `location.replace`, deliberately removing the previous form from browser history (`web/entry.js:20–22,25–26`).
- Most Parent form errors retain the form, re-enable the initiating button and leave the header exit available. The remote-lock Back defect is the significant exception. Long-running parent actions do not globally disable the page.
- Native parent dialogs explicitly handle Escape, contain Tab navigation, set initial focus and restore the opener (`src/parent/center.ts:199–207`). The Character chooser and child-concern dialog follow similar explicit patterns. Several other native dialogs rely on browser default focus/Escape behavior; that requires real keyboard/device verification.
- Public/beta forms have labels and standard buttons, but no contextual Cancel/Back control. All normal public pages share a logo Home destination and About/Privacy/Contact plus policy links (`server/beta/pages.ts:68–70`). Header escape is present; a direct, understandable return is inconsistent.
- Public `request()` uses bare `fetch()` with no application timeout (`server/beta/web/entry.js:4–10`). A pending fetch can keep its submit button disabled indefinitely; header navigation survives. Parent's same-origin API has a 15-second deadline (`src/parent/access.ts:177–183`).
- A modal must be checked for visible close, Escape, Tab containment, initial focus, return focus, touch reachability, pending failure and unsaved work. Finding a `showModal()` or a button in source is not sufficient UAT proof.
- Content-concern help provides an explicit safe exit/handoff and handles save failure, while keeping a close action (`src/parent/child-help.ts:14–35`). The “Stay on My Jems” text deserves a failure-state check if the requested leave could not save and the underlying route did not actually reach My Jems.

## Inventory conventions

Each ID below represents a distinct user-facing page/panel/dialog or a distinct navigation state family. Repeated content choices (a different learner, a different saved Pal, individual math skill questions) are data variants of a surface, not new pages. State variants are listed explicitly so the acceptance matrix can expand them. “Parent exit” means `#parentReturnToPlay` plus section navigation; it inherits FL-01 when the session was unlocked remotely. “Public exit” means the shared logo Home and information/policy links. “App history” means the root shell history audit applies.

### Public entry, consent, sessions and support documents

| ID | Surface and activation | Forward path | Back / close / recovery | State and draft/focus observations | Source |
|---|---|---|---|---|---|
| FE-01 | Public welcome `/` | Login; invitation | Public exit | Real URL; server render; static public variant exists | `server/beta/pages.ts:20–23,68–70` |
| FE-02 | Workshop-code lookup on non-family `/login`, `/invitation`, `/device`, `/recovery` | Resolve code then same pathname on family origin | Public exit; no contextual Cancel | Error preserves form; bare fetch can stay pending; pagehide resets | `pages.ts:24–25`; `web/entry.js:4–17,59–60` |
| FE-03 | Family login `/login`: checking, unconnected, pending approval | Trusted device, invitation, recovery; redirects to acknowledgment, renewal, parent setup or export according to state | Public exit | FL-06: initial failure leaves all contextual choices hidden; `replace` removes transitional login from Back | `pages.ts:26–27`; `web/entry.js:23–28` |
| FE-04 | Invitation `/invitation`: code/passphrase/guardian notice form | Redeem then paired verification code | Public exit; no contextual Cancel | Invalid code/lock/rate/offline errors retained; code and form scrubbed on pagehide | `pages.ts:28–32`; `web/entry.js:18–19,59` |
| FE-05 | Invitation/recovery paired-code success panel | Check approval → `/login` | Public exit | Form hidden after success; displayed code cleared on pagehide; no auto-poll claim | `pages.ts:28–32`; `web/entry.js:18–19,59` |
| FE-06 | Trusted-device `/device` | Enroll → replace `/login` | Public exit | Invalid/expired invitation, passphrase/rate/connection errors; no saved unsent credentials | `pages.ts:33–35`; `web/entry.js:20` |
| FE-07 | Recovery `/recovery` | Redeem recovery invitation → paired panel → login | Public exit | Same form and pending/error semantics as FE-04; explicit configured route | `pages.ts:28–32`; `web/entry.js:18–19` |
| FE-08 | Parent acknowledgment `/acknowledge` | Three acknowledgments + passphrase → replace `/play/`; For parents → `/grown-ups` | Public exit | Required inputs; errors keep form; no consent bypass; no Cancel to exact origin | `pages.ts:36–41`; `web/entry.js:22` |
| FE-09 | Updated notices `/renew-participation` | Affirmation/passphrase → replace `/grown-ups` | Public exit | Current notice mismatch retained as error; no direct decline/leave label beyond header | `pages.ts:42–44`; `web/entry.js:21` |
| FE-10 | Export-only `/privacy-export`: locked, unlocked, preparing, success/error/incomplete | Unlock then Download approved family export | Public exit | No explicit Done or Lock button; pagehide hides controls; grant rechecked before download | `pages.ts:45–46`; `web/entry.js:54,59,62–71` |
| FE-11 | Pre-play Parent Center `/grown-ups` | Same six Parent sections; open workshop via acknowledgment links | Back to jems → `/acknowledge`; Public exit | Parent-state matrix below; no profiles routes here; FL-01 inherited | `pages.ts:47–48`; `src/parent/entry.ts:9–12`; `hosting.ts:43` |
| FE-12 | Privacy rights `/privacy-requests`: locked/unlocked/list/compose | Unlock then create/review requests and approved export | Lock privacy requests closes locally first; Public exit and access-help contact | Explicit lock failure still closes local view; expiry/pagehide scrub; bfcache reload | `pages.ts:49–51`; `src/parent/entry.ts:14–57` |
| FE-13 | About `/about` | Related public links | Public exit | Real document route; no workflow draft | `pages.ts:52,68–70` |
| FE-14 | Privacy notice `/privacy` | Contact; terms | Public exit | Real document route; no workflow draft | `pages.ts:53–58,68–70` |
| FE-15 | Participation terms `/terms` | Notice/terms links | Public exit | Real document route; no workflow draft | `pages.ts:59,68–70` |
| FE-16 | Contact `/contact`: email/copy/help | Mailto; copy email; family rights or login | Public exit | Clipboard failure gives manual copy fallback; email action was not exercised | `pages.ts:60`; `web/entry.js:74–78` |
| FE-17 | Full beta workshop `/play/` with all local capabilities | Full Jems page inventory | Persistent For parents, End play, Forget device | Expiry/idle/bfcache checks; FL-05 for failed exits; app draft handling belongs to feature | `hosting.ts:41–50`; `web/play-session.js:5–25` |
| FE-18 | Partial-capability beta workshop `/play/` | Allowed games, learning, coding, problem solving, remote workshop | Persistent My workshop; parent/session controls; Public exit | Import/open failure returns home; writer-guard failure exits initializer before My workshop listener is installed, while common links remain | `src/family-beta/shell.ts:5–27`; `hosting.ts:46` |
| FE-19 | Expired/paused/untrusted play state | Session redirect to `/login` and subsequent correct gate | Hidden document then login; public destinations | Session status checks bounded at 8 sec; existing confirmed deadline honored during transient outage | `server/beta/web/play-session.js:5–17` |
| FE-20 | Invalid/denied/unavailable beta document | None in catch response | Browser navigation only | FL-04 raw JSON; source-specific conditional route; no invented 404 UI | `server/beta/router.ts:195–203` |
| FE-21 | Protected-household access denial | None | Browser navigation only | FL-04 bare text; auth must remain enforced | `server/beta/owner-host.ts:56` |
| FE-22 | Household transfer: source, target, success, error | Copy source / restore target | **No in-app exit** | Gated by sourceOrigin; FL-03; no timeout/cancel while busy; copied originals retained by transfer design | `owner-host.ts:39–45`; `web/transfer.html:1`; `web/transfer.js:4–32` |

### Parent Center, reports, settings, data and recovery

| ID | Surface and activation | Forward path | Back / close / recovery | State and draft/focus observations | Source |
|---|---|---|---|---|---|
| PC-01 | Parent entrance: local confirmation, remote locked, loading, unavailable, untrusted connection | Local Open, remote Unlock, Check connection again, connection disclosure | Back to jems works without prior parent access; family Help/access links | Content hidden+inert before access; form status; no Parent privilege granted just by opening | `src/parent/center.ts:44–67,307–334` |
| PC-02 | Parent Family | Child learning settings; Add explorer; Learning/Privacy/Help shortcuts; adult-access request | Parent exit; six-section navigation | Empty list offers Add; online add refreshes; entry view lacks local settings and sends to workshop | `center.ts:97–114,225–239` |
| PC-03 | Learning & play host | Report tabs in app; `/acknowledge` in pre-play entry | Parent exit and section navigation | Local reports do not imply server report availability; heading focus on section open | `center.ts:116–118,286–290`; `src/parent/ui.ts:62–74` |
| PC-04 | Overview report | Domain skill view; examples; evidence journal | Other report tabs; Parent exit | Empty/partial history copy; report-period and learner selectors; source only | `src/parent/ui.ts:53–74,145–164,168–234` |
| PC-05 | Skills & progress report + subject/query/filter | Skill evidence; practice focus | Report tabs; filter changes; Parent exit | Skills are inline cards, not modals; records guarded by selected learner; no browser history for detail | `src/parent/ui.ts:131–142,237–330` |
| PC-06 | Evidence journal: filtered/all, individual example/history, more | Clear skill filter; show more; details | Report tabs; Parent exit | Filters reset per learner; More grows visible limit; no standalone close required for inline evidence | `src/parent/ui.ts:332–360` |
| PC-07 | School connections | Download selected learner summary; external references | Report tabs; Parent exit; external links use new tab | Export generated locally; popup/download outcome needs browser verification | `src/parent/ui.ts:365–403` |
| PC-08 | Learning settings / profile nickname / grade / subject / focus / difficulty | Save learning settings; read-aloud/voice choices | Report tabs; Parent exit | FL-07 unsaved choices discarded on reload of form; invalid facts/failed persistence use native alerts; child-level settings access guarded | `index.html:57`; `src/legacy/ui.js:122–145`; `src/learning/profile-setup.ts:22–26` |
| PC-09 | Original learning/creation report disclosures and problem-solving observations | Open Try an idea; clear observations via confirmation | Native disclosure toggles; Parent exit | Clear is parent-authorized and learner-bound; native confirm permits cancel; legacy disclosures retained, not separate top-level pages | `src/parent/ui.ts:79–102,108–129` |
| PC-10 | Privacy & data overview/download choices | My Art, reports, recovery tools, request/export | Parent exit; six-section nav | Each target explicitly named; pre-play My Art/backup links go via acknowledgment | `src/parent/center.ts:120–142` |
| PC-11 | Family processing choices | Request independent verification; Withdraw consent confirmation | Parent exit | Required affirmations; successful submit resets form; raw checkbox changes not durable; saving never independently activates provider | `center.ts:143–150` |
| PC-12 | Private-copy consent by child/category | Save copy choices; Stop private copies | Parent exit | Available/unavailable/not-enabled/review-required states; leaves earlier copies separate; no dirty prompt | `center.ts:151–160,257–264` |
| PC-13 | Request desk: support/privacy/export/deletion/correction/guardian/safety compose | Send request; refresh; start another | Parent exit; no dedicated Cancel draft | FL-07 in-memory draft; unknown-outcome handling; no automatic child attachments | `src/parent/request-desk.ts:21–54,129–164` |
| PC-14 | Request history/detail/older/export-ready | Show earlier; inspect details; approved export | Parent exit; native details can collapse | Empty/loading/errors retain parent exit; version/current-generation guards; export rechecks grant | `request-desk.ts:67–127`; `center.ts:280–283` |
| PC-15 | Account & devices list, rename, ten-minute invite code | Rename; create code; revoke confirmation; recovery and rights links | Parent exit; Lock parent area | Current-device revocation routes `/login`; output scrubbed on leave; remote locks inherit FL-01 only on Back | `center.ts:166–179,241–255,292–305` |
| PC-16 | Help categories, FAQs, contact | Category → request desk; contact; disclosures | Parent exit; six-section nav | Local mode explains it cannot submit; family has unauthenticated contact path | `center.ts:181–196` |
| PC-17 | About jems in Parent Center | Help or public related links | Parent exit and six-section nav | Same shared shell; no edit draft | `center.ts:197`; `src/parent/about.ts` |
| PC-18 | Parent access/re-authorization modal | Unlock/Continue on this device | Cancel; Escape; Tab containment; opener restoration | Inline error retains modal; initial visible input focused; cancel exists during pending unlock | `center.ts:199–207,213–221` |
| PC-19 | Parent destructive/sensitive confirmation modal | Continue | Cancel/Escape; opener restoration | Used by consent withdrawal, device revocation, artwork recovery; action runs after confirm closes | `center.ts:199–211` |
| PC-20 | Parent expiry/revocation/lock state | Re-unlock or retry | Back to jems; public/app routes | Local content/password/code/request drafts scrubbed; expired active timer returns gate; error copy truthful | `center.ts:292–345` |
| PC-21 | Artwork recovery list: empty, current, unavailable, pagination | Check/retry, More, download/recover confirmation, Get help | Parent exit; copy-settings jump; independent My Art destination in download card | More replaces listing rather than appends; recheck restores first page; recovery-success copy says open My Art without inline row button | `src/parent/artwork-recovery.ts:24–48,84–122`; `center.ts:128–129` |
| PC-22 | Recovery-tools disclosure and progress JSON export/import | Export, readable index, file picker, native restore confirmation | Collapse disclosure; native file-picker cancel; Parent exit | Import disabled in family beta; errors visible/natively alerted; successful restore reloads; no reset public button | `center.ts:132–137`; `src/rewards/backup.ts:243–311` |
| PC-23 | Complete on-device recovery-copy list | Save, Show, Earlier copies, Preview | Parent exit; list remains in same disclosure | Empty list has Save/Show; busy suppresses actions but does not disable parent navigation; state cleared on lock/profile change | `src/storage/complete-backup.ts:163–179,188–190,206–208` |
| PC-24 | Complete-copy preview, downloads, restore | Download JSON/guide; restore; copy to approved cloud | Parent exit; choose another copy; no dedicated close-preview | Inline preview not modal; restores can reload; original/safety copies retained; source only, no data mutation exercised | `complete-backup.ts:174–179` |
| PC-25 | Approved cloud recovery list / pending transfer | Check, Save, More, review into local Preview, resume from local copy | Parent exit | Upload message explicitly gives local Preview resume; empty/error kept; gating requires separate approval | `complete-backup.ts:191–193` |
| PC-26 | Workshop game copies/list/preview/restore | Check, Save, More, Preview, restore | Parent exit | Pending restore identity retained for same-operation reconciliation; no explicit preview close | `complete-backup.ts:194–198` |
| PC-27 | Transferred private copies/private workshop recovery | Review mappings, source copy, preview, restore current private session | Parent exit; choose another listing | Only adult session/mapping; earlier source retained; restart private access after restore; no actual restore performed | `complete-backup.ts:180–187,198,205` |
| PC-28 | Daily recovery-copy settings / storage-preview prepare | Toggle daily on-device copies; gated Prepare saved work | Parent exit | Daily defaults off; storage-preview path reloads; this is a conditional panel, not proof production uses storage-preview | `complete-backup.ts:199–204` |
| PC-29 | Private-copy selected-game list / archived list / pending/offline/blocked | Check, Continue, Copy selected, More, Restore archived | Parent exit; no modal | Work/queue retained by model; status says reconnect or check controls; click buttons restored in finally | `src/storage/private-copy-ui.ts:9–49,97–108` |
| PC-30 | Private-copy conflict/removal review | Keep both; Keep this device; Keep originals; Archive reviewed games | Parent exit or leave unresolved | Explicit copy says leaving preserves device work; inline disclosure; state/version guards; no forced decision | `private-copy-ui.ts:51–96` |
| PC-31 | Damaged local-store recovery notice | Parent-authorized Save original progress for recovery | Surrounding app/parent navigation | Failed load is preserved, not reset; Practice error still has page My Games | `src/legacy/ui.js:91,161`; `src/studio/world-navigation.ts:26–33` |
| PC-32 | Connected-development workshop connection, trusted-device list, invitation output | Trust device; Manage devices; Invite another; Disconnect confirmation | Parent exit; gate connection disclosure; native confirm Cancel | Local/unconfigured/checking/untrusted/trusted/error variants; invitations expire and have copy fallback; hidden/replaced in private-family beta | `src/builder/ui.ts:146–285`; `src/parent/ui.ts:94–99` |
| PC-33 | Connected-development privacy/permissions and temporary-record disclosure | Submit pending choices; Withdraw; Clear temporary records | Parent exit; native confirm Cancel; collapse disclosure | Source panel is hidden/replaced by the family Parent Center in private beta; operation failures retain status and parent exit; unsent checkbox policy same as PC-11 | `src/builder/privacy.ts:8–106`; `src/parent/ui.ts:93` |
| PC-34 | Reading-voice settings: natural/device preview/voice absent | Select device voice (immediate save); Preview; Play preview after gesture requirement | Stop preview toggle; Parent exit | No voice/failed save/failed natural or device playback show written recovery; preview is not a modal | `src/speech/voice-settings.ts:5–72` |
| PC-35 | Parent companion appearance preferences | Toggle Pal visibility and encouragement (immediate save) | Parent exit; report tabs | Loading/saving/unavailable disables only preference inputs; error status displayed; collection/growth unaffected | `src/pals/host.ts:59–72,122–126`; `src/parent/ui.ts:101` |
| PC-36 | Make together / parent-guided creation: unavailable, eligible, active, ending soon, expired | Start session; start another after expiry; return to creating | End guided creation clears local token before remote request; Parent exit | Distinct from Parent Mode and Adult testing. Early beta and processing approvals gate it; switching explorer/pagehide clears access; expiry warns about unfinished online requests | `src/family-beta/guidance.ts:38–62`; `src/parent/center.ts:176` |

### Profiles, adult workspaces, Journey, Pals and rewards

| ID | Surface and activation | Forward path | Back / close / recovery | State and draft/focus observations | Source |
|---|---|---|---|---|---|
| PR-01 | Current explorer profile disclosure | Choose family profile | Toggle summary; Escape; outside pointer; focus out; page leave | Selection closes disclosure even if change fails; blocked draft guard is surfaced separately; no URL history | `src/studio/ui.ts:347–370,1742,1823` |
| PR-02 | Add explorer / nickname setup | Parent Family Add; Learning settings save | Parent exit and section/tab navigation | Remote add says open workshop to choose nickname/grade; local app has its saved family profiles; no hidden separate child creation wizard identified | `src/parent/center.ts:102,225–239`; `src/legacy/ui.js:122–145` |
| PR-03 | Character/avatar chooser from Journey | Choose one unlocked character; save | Visible Close; Escape; explicit Tab containment; focus return | Save errors/status; unlocked choices guarded; chooser is one modal with data variants | `src/brand/journey.ts:187–246` |
| PR-04 | Adult development / Private parent testing modal | Switch to Adult; Recheck access; Connection settings; End testing | Close/Escape; opener restoration | Unconfigured/loading/unavailable/eligible/active/expired variants; active learning refuses open and restores activity focus; cancellation invalidates in-flight request and revokes late token | `src/adult-pilot/ui.ts:29–69,119–128,169–258` |
| PR-05 | Active adult profile banner/session | Adult studio work | Exit Adult profile; End testing; profile change; expiry/pagehide | Draft-save failure can block switch with explicit message; adult workspace storage separate | `src/adult-pilot/ui.ts:56,130–149,229–258` |
| PR-06 | Early-grade creator handoff modal | Grown-ups / Play games / Create a scene | Native Escape; **no visible Close/Cancel** | FL-08; save failure reopens dialog; source gated by early grade and eligibility | `src/studio/early-handoff.ts:9–29` |
| JR-01 | My Journey overview/current level | Invent/contextual action; Pals/rewards sections; character chooser | My Games | Page header shared; app history; no edit draft | `src/brand/journey.ts:106–143`; `src/studio/world-navigation.ts:8–23` |
| JR-02 | Maker-rank disclosure and previewed rank | Explore rank; Back to my level | Collapse disclosure; My Games | Preview does not alter earned state; no browser-history entry | `src/brand/journey.ts:133–143`; `src/studio/world-navigation.ts:20–22` |
| JR-03 | My Pals: starter selection / loading / error / empty | Choose Nook/Navi; Retry | My Journey; section navigation | Normal loading/error retains back; FL-10 busy action disables own Back; owner guarded | `src/pals/ui.ts:214–332` |
| JR-04 | Pal collection/owned detail/locked/uncollected card | Collect; Take along; Create with; Play reaction; expressions | My Journey; select another card; section navigation | Inline detail, no modal Close required; focus keys restored after render; image retry; preference disclosures | `src/pals/ui.ts:234–246,334–518` |
| JR-05 | Gems & achievements ready/loading/error/unavailable | Play & practice; Invent; Try again | My Journey and section navigation | Loading/error leaves safe destinations; progress region hidden when unavailable; no draft | `src/rewards/ui.ts:63–108,198–212` |
| JR-06 | Child concern/break modal | For parents after safe leave | Stay on My Jems; Escape; focus return | Title initial focus; Tab containment; pending-save failure retains guidance; no automatic report/upload | `src/parent/child-help.ts:5–36` |

### Optional learning, early learning and problem solving

| ID | Surface and activation | Forward path | Back / close / recovery | State and draft/focus observations | Source |
|---|---|---|---|---|---|
| LE-01 | Practice landing / Math or English selection | Start practicing; switch subject; Rebuild a scene / Try an experiment | Page My Games | Load error clears activity controls but page exit remains; selection disposes previous activity; FL-11 for thrown mount | `src/legacy/ui.js:85–101`; `src/studio/world-navigation.ts:26–48` |
| LE-02 | Math activity: typed answer / multiple choice / fraction/visual interaction | Check; hints; worked example; continue; correct completion | Activity Back to Games; page My Games | Answer/input errors retained; help supplied; completed controls temporarily disabled before callback; interrupt records zero/partial attempts | `src/learning/activity.ts:91,149,228–229,305–307`; `src/learning/workspace/shell.ts:34–41,93–105` |
| LE-03 | English activity: choice, spelling, sentence editing, passage/reading | Check; hints; worked example; continue | Activity Back to Games; page My Games | Title/question focus avoids opening keyboard; answer/hint/error state; key handler stops propagation without Tab trapping | `src/language/activity.ts:41,101–155,157–212,228–238` |
| LE-04 | English creative writing | Save my writing and keep playing | Activity Back/page My Games; subject switch | FL-02 unsent textarea lost on dispose; invalid empty input stays; submit persistence needs failure verification | `src/language/activity.ts:213–238` |
| LE-05 | Pre-K and Kindergarten Math: touching/building/sorting/choices | Read directions/grown-up confirmation; Check group/choice | Same shared activity Back and page My Games | Source present in early-preview; early audio readiness protects answers without blocking leave; touch selections can toggle; not a separate top-level URL | `src/learning/early/render.ts:32–77`; `src/learning/early/audio.ts`; `src/learning/workspace/shell.ts:34–41` |
| LE-06 | Pre-K and Kindergarten language: audio/picture/letter variants | Listen/read helper; select/check | Same shared activity Back and page My Games | Browser audio unavailable/muted reveals grown-up fallback; ordinary build release differs from early-preview and current DEV recipe must be considered | `src/language/early.ts`; `src/learning/early/audio.ts`; `src/language/activity.ts:41` |
| LE-07 | Practice completion | Try another → new activity | Page My Games | Try another receives focus; old activity disposed on next; no distinct success dead end in source | `src/legacy/ui.js:99–101` |
| LE-08 | Practice saving error / damaged store / unsupported mount | Save warning/ask grown-up; native mount fault needs retry | Page My Games remains; activity Back if mounted | No UI retry for failing attempt persistence in host; source guard retains original stored data; FL-11 bounded recovery gap | `src/learning/host.ts:57–107`; `src/legacy/ui.js:91,98–101` |
| LE-09 | Partial-beta Math/English adapter | Choose subject; complete → workshop | Back to activities; persistent My workshop | Later subject mount has no local catch; outer import/open catch returns home; same raw creative-writing concern applies | `src/family-beta/learning.ts:1–16`; `src/family-beta/shell.ts:10–26` |
| LE-10 | Try an idea shelf: available/resumable/empty | Start or resume idea | Creative Studio | Saved local drafts survive; storage error shows status and leaves header exit | `src/problem-solving/ui.ts:24,53–57,107–123,253–264` |
| LE-11 | Try an idea prediction/test/result/interpret/revise/finished | Save step; run; interpret; revise; finish; try different plan | My ideas; Creative Studio | Per-action save before moving; no explicit discard needed for saved steps; local-state history rather than URL | `src/problem-solving/ui.ts:209–250,264` |

### Operator administration (conditional trusted-administrator surface)

| ID | Surface and activation | Forward path | Back / close / recovery | State and draft/focus observations | Source |
|---|---|---|---|---|---|
| AD-01 | `/manage` initial shell/loading/failure | Successful refresh builds console | Public exit; browser reload on failure | FL-09 no Retry on initial failed state; auth required; no logout link in application shell | `server/beta/hosting.ts:32–35`; `web/manage.js:185–191,245–246` |
| AD-02 | Overview | Attention item → selected family | Six-section nav; public exit | Metric-unavailable panel says Refresh without a matching control | `web/manage.js:143–161` |
| AD-03 | Families list/filter/selected family | Select family; review account and command forms | Section nav/public exit | Selection refresh replaces forms; no unsaved-form prompt; family-version guard; local nav prevents default hash without history | `web/manage.js:145,200–229` |
| AD-04 | Usage and costs | Review family/month usage/reservations | Section nav/public exit | Missing/billing-unavailable states; no state edit | `web/manage.js:162–168,233` |
| AD-05 | Saved work/private-copy administration | Configure approved categories/recovery-related actions | Section nav/public exit | Commands use explicit confirm; underlying parent independent choices retained | `web/manage.js:169–171,230–232` |
| AD-06 | Requests summary/detail/review/history | Select case; review transition; earlier history | Section nav/public exit; disclosure close | Whole-family erased-history explanation; operation status/version handled | `web/manage.js:97–137,172–176` |
| AD-07 | Service and access / privacy devices | Service changes; household lifecycle/access commands | Section nav/public exit | Explicit command confirmation; no unverified operation exercised | `web/manage.js:177–184,235–244` |
| AD-08 | Operator command confirmation modal | Confirm with password; pending command identity created | Cancel; native Escape | Native modal; no explicit custom focus trap/return code; failure closes to global status with Check pending command | `web/manage.js:45–64` |
| AD-09 | Pending-command recovery modal | Check result; Retry same command when payload in memory; Cancel if not committed | Close; native Escape | SessionStorage retains nonsecret identity; error helper writes outside modal, so failure feedback visibility/focus needs test | `web/manage.js:13,26–44` |

## Coverage already in repository, and what it does not establish

The UI review manifest `tools/ui-review/coverage.json` lists sixteen page containers plus representative states, including parent gate/sections, profile, Math, English and early-learning samples. It does **not** enumerate the server-rendered public/beta/operator documents above. Its review-only navigation can dismiss learning/dialog states and therefore a screenshot of each page is not proof that normal user exit works.

Relevant existing suites, inspected but not rerun in this subaudit:

- `tests/parent-center-browser.ts`: phone/tablet/desktop parent gate and section navigation, focus/keyboard, requests and revocation boundaries, concern handoff. Add remote-lock failure on Back rather than inferring it from ordinary close/relock coverage.
- `tests/learning-profile-browser.cjs`: profile disclosure/settings; explicitly checks unsaved grade disappears on return.
- `tests/child-modernization.cjs`: interrupted optional Math/English and menu/creative transitions.
- `tests/early-journey.cjs`: early-grade directions, modality fallbacks, family guidance and native-game integration. Early-preview status must be recorded per deployed build.
- `tests/pals-ui-browser.cjs`, `tests/rewards-ui-browser.cjs`: primary callbacks, keyboard/focus and representative load/error states, not every unresolved-save escape path.
- `tests/beta-browser.ts`: synthetic beta session exit/back/bfcache behavior; it is not a live IAP or live-service availability attestation.

The proposed remote-lock fault probe was **not executed**. It remains an acceptance case for an environment that permits browser fault injection. This audit leaves app behavior unchanged and does not weaken parent authorization, required learning, data protection, copy approval or operator confirmation boundaries.

## Suggested acceptance cases to add to the durable gate

1. Every inventory entry has at least one normal entry and an explicit destination/close action. Check the destination actually becomes usable; a click-handler invocation alone is insufficient.
2. The same exit must remain reachable on empty, invalid, loading, offline, saving, failed-save, expired-permission and stale-object states that the surface implements.
3. Test browser Back/Forward and direct entry against the shared shell, and independently on all beta documents. Document which steps deliberately use replace rather than push.
4. Enter meaningful unsaved text/edits before every leave, switch, lock and expiry path. Assert durable recovery or an explicit choice; preserve sensitive-content scrubbing.
5. For dialogs, exercise visible touch close, Escape, Tab/Shift+Tab, initial focus, restored focus, and errors during pending actions.
6. Require per-route source/deployment status: current DEV, beta capability-gated, ordinary/early/storage preview, owner-only transfer, and administrator-only. Held source cannot count as a live pass; absence from the main screenshot manifest cannot exclude it from release review.
