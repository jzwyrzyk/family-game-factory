# Stable DEV acceptance in the owner's external browser — exact A

**Prepared procedure, not executed acceptance.** Target source `4db5dbe5347089fab716d08341765c7e79b2ba12` (A). Target origin: `https://jems-dev-app-300049441641.us-east5.run.app`. Start only after the coordinator has independently verified promotion and 100% traffic on all four A revisions. Keep TEST/PROD held and current provider approvals unchanged.

The immediate next step is the owner's already permitted Google account in their own normal external browser, ideally the existing trusted DEV browser/device. No embedded ChatGPT login, cookie/token export, browser-profile copy, new account, IAM change or paid activation is involved. This procedure uses normal product actions; no console writes to product state, fixture flags, mocked endpoints or generated credentials.

## Short first pass: identity, connection, one safe drawing

These three checks are the first useful owner action after promotion and take approximately 5–8 minutes. If they fail, record the failing step and preserve the browser/profile before continuing.

1. In a new tab in that same browser, open **`/jems-dev.json`** on the exact target origin. Expect `environment: development`, `sourceSha: 4db5dbe5347089fab716d08341765c7e79b2ba12`, `adultsOnly: true`, and `syntheticProfilesOnly: true`. Open **`/build-info.json`**: expect `sha` equal to A and `dirty: false`. Return to `/`. The DEV notice and workshop should load. A login page or 401/403 is an access failure, not a product PASS. Use only the existing permitted account's normal browser session; do not change IAP or transfer credentials.
2. With the existing workshop/device session connected, open **`/v1/coach/status`** and **`/v1/coach/narration/status`** in same-browser tabs. Each should return HTTP 200 and `{available:false, mode:unavailable}` under the current disabled-provider configuration. A 401 means the workshop/device session is not established even if Google IAP succeeded; a 403 is not a prompt to bypass a boundary. These GETs do not request model generation or speech synthesis. Do not press Build, Send to jems, Dictate or a paid-provider activation control. If readiness unexpectedly reports available, stop provider-related actions and report the configuration discrepancy.
3. Return to the workshop and choose an **already disposable DEV explorer** in the current-explorer menu. In **My Art → Draw here**, draw a small two-colour comet and an obvious dot. Name it `DEV comet 1` under **Drawing options → Name**. Wait for the drawing's own **Saved on this device** message. Close without pressing Save, go to My Games, reload normally, reopen My Art and choose **Open unfinished drawing → Open my drawing**. The name and marks should be intact. Press **Save → Done**, reload again and confirm the kept picture remains without an extra duplicate or unfinished copy.

## Safe test scope

Use two already disposable explorers, called A and B below. Do not assume that an explorer named Explorer 2 or Explorer 3 is unused. Stable DEV has existing local explorer records; **Add an explorer** is a family-beta-only control, so this procedure does not depend on it. If there is no disposable explorer, complete identity, readiness and read-only parent navigation; do not rename, reset or use a real child's explorer for synthetic writes.

Before changing test learning settings, note all that test explorer's displayed settings locally: grade, subjects, difficulty, skill/fact focus, pacing, hints and challenge choices. Keep existing real artwork untouched. Do not clear site data, unregister storage, reset the family, delete profiles, revoke the current device, change private-copy consent or restore an all-family backup. Use ordinary reload, not forced cache/storage clearing. Synthetic downloads stay on the owner's machine.

## Representative critical pass

The following extends the first pass to roughly 20–30 minutes. Each row has its own result; a skipped row is not a PASS.

| Check | Normal browser actions | Expected result and failure boundary |
| --- | --- | --- |
| Drawing save, original and revision | With test explorer A, select `DEV comet 1` → **Picture & storage tools → Download original picture**. Save and open the PNG locally. Choose **Keep drawing**, add a different star/dot, name it `DEV comet 2`, wait for **Saved on this device**, then **Save → Done** and reload. Open the original and edited version separately. From the edited version, download **original picture** again; **Download this picture version** exports the changed revision separately. | The PNG opens in the normal local image viewer; the original retains its initial marks and the edited copy includes the new mark. The original downloads before/after should be byte-identical (optional local comparison below). Saving the revision must not replace the original. An empty/unopenable download is a failure even if the UI says saved. |
| Explorer and unfinished-draft isolation | In A, select `DEV comet 2` → **Keep drawing**, add one tiny synthetic mark, and name it `DEV unfinished A`. Wait for **Saved on this device**, then **Close** without pressing Save. Before importing anything, switch to disposable B, open My Art and check unfinished drawings and the shelf. Return to A and explicitly reopen the unfinished page. | A's comet and unfinished page are absent in B; A's draft reopens with its added mark/name intact, and its kept pictures remain. Close and leave this synthetic draft intact. Do not clear a search or filter in a real child's shelf to take screenshots containing their work. |
| Parent boundary and ordinary settings | In A, open **Menu → For parents**. Use the existing parent passphrase in that browser, **Unlock family controls**, then inspect **Family**, **Learning & play**, **Privacy & data**, and **Account & devices**. In **Learning & play → Learning settings**, verify the heading names A; save **Grade 1**, **Gentle**, **Math only** for this disposable test. Use **Lock parent area**, leave and reopen. | Connected DEV requires the current remote family parent grant. Merely opening For parents does not unlock it. The grade options include Pre-K, Kindergarten and Grades 1–4 in this DEV build. Saved settings persist after reload, and controls are gated again after locking. An unexpected local-only parent confirmation is not remote-parent acceptance. Do not retry wrong passphrases repeatedly. |
| Independent Math/English practice | Under A, open **Practice**, choose **Math**, attempt a simple visible activity; use its help once and then answer. Choose **English** and complete one visible activity; leave another unfinished using **My Games**. Return to parent Learning settings and inspect the saved game subject; briefly choose B and inspect B's unchanged settings. | Both Practice subject buttons work even with game subjects set to Math only. Help, correction and leaving stay honest; the English practice choice does not rewrite the parent's Math-only game setting. A's settings do not overwrite B. Record what was visible; one activity does not prove the complete curriculum or grade ceiling. |
| Early learning and reading | Change only A to **Kindergarten**, save, reload and open one Math and one English practice. Use the visible reading control; with hosted narration unavailable it should use a supported local/recorded route or truthfully ask for a grown-up. If **A grown-up read the instruction** appears, actually read it before confirming. Then restore A to Grade 1 for the next rows. | Kindergarten remains selected after reload; activities use the early-learning presentation with usable picture/answer controls. Reading starts and can be stopped; unavailable audio remains explicit. A grown-up-read response is assisted evidence, not independent reading. Pre-K is only menu-presence checked unless separately exercised. |
| Native gameplay plus required learning | From **My Games**, choose a built-in Ready to Play game such as Gem Factory. Perform its normal play action, pause/resume, and continue until a normal required learning checkpoint appears. Complete it using the visible controls, then continue and return to My Games. | Input produces its visible gameplay consequence, the checkpoint retains the game and resumes it without a duplicate overlay or stuck control, and navigation exits cleanly. If no natural checkpoint appears during this bounded session, mark that subcheck unobserved; do not inject checkpoint events, change time, or overwrite pacing history. Built-in play is not generated-game sandbox acceptance. |
| Local creation and explicit Keep | Open **Creative Studio → Make a scene → Anything you imagine**. Name a new scene `DEV movement check`. Add a visible **Move** block to the selected character and press **Play**. Use **Pause**, **Reset**, then **Keep**. Go to **My scenes** (under **More** when needed), reload and reopen the scene. Make a small second edit without pressing Keep and inspect **More → Saved versions**. | The character visibly follows its block, pause/reset work, the kept scene reopens, and later draft/experiment work does not silently replace the kept choice. If a normal learning checkpoint appears, complete it rather than bypassing it. This local deterministic scene performs no model build. |
| Parent lock and finish | Return all changed A learning settings to the locally noted values, save through Parent Mode, then **Lock parent area**. Return to the prior explorer. Leave the named synthetic test items for review. Reopen the source metadata tabs once more. | Parent controls are locked, the previous explorer is selected, original non-test work was not changed, and source A stayed constant throughout. A source mismatch invalidates the combined receipt. Do not delete test artifacts until their results are recorded. |

## Optional extension: receiving profile and existing remote game

**Additive artwork transfer (5–8 minutes):** only if A's library contains synthetic test art and B is disposable, use **My Art → More art options → Download my art library**. Switch to B → **More art options → Open an art library** and select that local JSON once. Expect `N pictures added to your art. Existing work was kept.` Reload; the imported copies remain. Edit a B copy and save; switching back to A should show A unchanged. Use **Open an art library**, not **Restore art for saved games**. Do not export an entire explorer's real art merely to run this test. This is additive local transfer, not verified cloud backup or recovery after device loss.

**Existing remote-game replay:** if A already has a saved, known synthetic generated game, open that exact saved game from My jems and use **Play**; perform its objective/action, pause if offered, exit and reopen. Do not press Build, Try a change, Retry or Send to jems. Successful replay can establish that this saved game's current preview path executes; a built-in native game or local scene cannot substitute. If no such retained synthetic game exists, mark sandbox execution unobserved. Full sandbox provenance and denied cross-origin capabilities remain separate technical checks; never copy a preview capability URL from the browser.

## What needs a harness

- **No locally installed harness is required** for identity, readiness, visible drawing/learning/parent/scene/play controls, reload persistence, optional additive import, or real-device listening/touch observations. The owner can run the rows in the ordinary already-authenticated browser.
- **Exact PNG equality needs only an offline file comparison**, not browser authentication. Compare only the two downloaded synthetic original PNGs with a local SHA-256 utility or byte comparison. Equal digests establish exact downloaded bytes; visual similarity alone does not. Keep paths/artwork private. A comparison failure is recorded, not normalized by re-encoding images.
- **Precise computed font size, contrast, viewport geometry, original-byte hashes in storage, full profile-data deltas and abrupt-crash/storage-failure injection require a scoped local diagnostic harness** if those exact claims are needed. They are outside this short manual receipt. Existing CI already tests synthetic fixtures at A; its result remains separate from the live owner browser.
- **No installed stable-DEV authenticated Playwright harness exists at A.** The current `deployed-smoke.cjs` is for disconnected preview sites and must not be pointed at stable DEV or weakened to ignore its checks. A future local runner would have to remain on the owner's machine, use a separate dedicated local profile authenticated by the adult through normal IAP and product enrollment, keep cookies entirely inside that local browser, exercise visible actions only and emit a strict allowlisted summary. It must never attach to or copy the owner's general browser profile, export storageState/cookies, forge IAP headers, replay tokens, seed family sessions, override factory configuration, or mutate product internals. Such a runner is not needed for the immediate pass and is not supplied or claimed operational here.

## Optional same-browser read-only summary

The direct URL checks above are simpler. If the owner chooses a compact technical receipt, the following may be run in their own browser's developer console while the stable DEV page is open. It makes only five same-origin GET requests using that browser's existing session and prints selected booleans/status/source fields. It neither reads cookie values nor exports headers, credentials, storage or response bodies. Normal server-side session/grant housekeeping can still occur, as with ordinary product traffic. Do not paste unknown replacement scripts or raw network captures into chat.

```js
(async () => {
  const origin = 'https://jems-dev-app-300049441641.us-east5.run.app';
  const expected = '4db5dbe5347089fab716d08341765c7e79b2ba12';
  if (location.origin !== origin) throw new Error('Open the exact stable DEV origin first.');
  const rows = [];
  for (const [path, kind] of [
    ['/jems-dev.json', 'identity'], ['/build-info.json', 'build'],
    ['/factory-config.json', 'configuration'],
    ['/v1/coach/status', 'coach'], ['/v1/coach/narration/status', 'narration']
  ]) {
    try {
      const response = await fetch(path, {method:'GET', credentials:'same-origin',
        redirect:'error', cache:'no-store', signal:AbortSignal.timeout(15000)});
      const row = {check:kind, status:response.status, passed:false};
      if (response.ok) {
        const value = await response.json();
        if (kind === 'identity') row.passed = value.sourceSha === expected &&
          value.environment === 'development' && value.adultsOnly === true && value.syntheticProfilesOnly === true;
        else if (kind === 'build') row.passed = value.sha === expected && value.dirty === false;
        else if (kind === 'configuration') row.passed = value.mode === 'remote' &&
          value.apiBaseUrl === origin && value.previewOrigin === 'https://jems-dev-preview-300049441641.us-east5.run.app';
        else row.passed = value.available === false && value.mode === 'unavailable';
      }
      rows.push(row);
    } catch { rows.push({check:kind,status:'request/auth/parse failed',passed:false}); }
  }
  console.table(rows);
  console.log('Expected source:', expected, 'Observed at:', new Date().toISOString());
})();
```

This does not test interactions, issue new session credentials, prove all four image identities or verify absence of all paid activity. The coordinator's cloud receipts and the manual rows supply different evidence. A failed row stops that acceptance claim; do not add custom Authorization/IAP headers to make it pass.

## Minimal result returned to the coordinator

Only report: source match yes/no; local date/time and browser/device; each row PASS/FAIL/UNOBSERVED; exact visible error text if safe; whether the synthetic PNG opened and original hashes matched; and whether source was unchanged at the end. Use synthetic-only screenshots when needed. Do not send cookies, session data, raw HAR, parent passphrases, full status payloads, family identifiers, real artwork or original-device browser data.

Template:

```text
Expected source: 4db5dbe5347089fab716d08341765c7e79b2ba12
Browser/device and local observation time:
Source before/after:
Coach/narration readiness (200 + unavailable):
Drawing draft → Save → reload → original download → revision:
Explorer isolation:
Parent unlock/settings/lock:
Math + English practice / Kindergarten:
Native gameplay / normal checkpoint:
Scene Play / Keep / reload:
Optional additive import / existing remote-game replay:
Unobserved checks or exact visible failure:
```

These observations cover one browser/device and selected journeys. They do not establish complete regression coverage, educational benefit, physical-device behavior elsewhere, server backup, disaster recovery, paid-provider success or permanent deployment automation. If saving/reopening fails, preserve the tab/browser/storage, use the ordinary Download drawing action when offered, and report the visible failure. Do not clear data or discard the only copy.

## Source anchors

- [DEV site](../../server/dev-site.ts) (source metadata and request routing): source metadata, remote configuration and adult identity gate.
- [DEV access](../../server/dev-access.ts) (adult configuration and assertion verifier): explicit permitted adult subject/email and signed IAP assertion.
- [DEV image build](../../scripts/development/build-site-image.ts): exact-source DEV image and early-preview build.
- [DEV gateway contracts](../../tests/dev-gateway.test.ts): current connected-device readiness expects HTTP 200/unavailable; absent device session fails.
- [Parent Center](../../src/parent/center.ts), [parent access](../../src/parent/access.ts), [local profile store](../../src/legacy/store.js): ordinary parent gate, family-beta-only Add explorer and existing local explorers.
- [Practice and settings markup](../../index.html), [parent settings handler](../../src/legacy/ui.js), [grade contract](../../src/learning/grades.ts): Practice choices, parent settings and early-grade menu.
- [My Art](../../src/drawing/studio.ts), [sketch recovery regression](../../tests/sketch-recovery.cjs), [drawing revision regression](../../tests/crayon-revision-browser.cjs): draft, original, revision and export semantics.
- [Creative Studio](../../src/creation/ui.ts): scene entry/actions, explicit Keep and version tools.
- [Stable DEV authenticated acceptance](DEV-RUNTIME-UPDATES.md#authenticated-acceptance-on-the-stable-dev-origin): existing external authenticated acceptance and original-device preservation.
