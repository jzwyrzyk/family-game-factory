/** Actual built Parent Center, supported synthetic local records and the real
 * synthetic beta router, plus a synthetic standalone workshop API. No live
 * provider, email delivery, legal/provider approval or
 * physical-device acceptance is claimed by these browser checks. */
import assert from 'node:assert/strict';
import {once} from 'node:events';
import {existsSync, mkdirSync, writeFileSync} from 'node:fs';
import type {AddressInfo} from 'node:net';
import type {IncomingMessage, ServerResponse} from 'node:http';
import {chromium, webkit, type Browser, type BrowserContext, type Page} from 'playwright';
import {start} from './browser-server.cjs';
import {exploreWelcome, navigate} from './studio-entry.cjs';
import {assertTextContrast} from './helpers/text-contrast.cjs';
import {parent} from './beta-fixture';
import {parentFamilyFixture, seedParentRecords} from './parent-center-fixture';
import {CREATION_KEY} from '../src/creation/storage';
import {ABOUT_JEMS} from '../src/brand/about-jems';
import {parentSection} from './parent-mode-fixture.cjs';

const browserName = process.env.PARENT_CENTER_BROWSER ?? 'chromium';
if (browserName !== 'chromium' && browserName !== 'webkit') throw new Error('PARENT_CENTER_BROWSER must be chromium or webkit.');
const out = browserName === 'webkit' ? 'test-results/parent-center-webkit' : 'test-results/parent-center';
const viewports = [
  ['phone', {width: 390, height: 844}],
  ['tablet', {width: 768, height: 1024}],
  ['desktop', {width: 1280, height: 900}],
] as const;
const sectionNames = {family: 'Family', learning: 'Learning & play', privacy: 'Privacy & data', account: 'Account & devices', help: 'Help', about: 'About jems'};
const section = (page: Page, key: keyof typeof sectionNames) => page.locator(`[data-parent-section="${key}"]`);
const results: {journey: string; status: 'passed' | 'failed'; details?: string}[] = [];

async function boundaryStarted(pending: Promise<void>, label: string) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {await Promise.race([pending, new Promise<never>((_, reject) => {timer = setTimeout(() => reject(Error(label + ' did not reach its delayed boundary')), 15000);})]);}
  finally {clearTimeout(timer);}
}

async function fits(page: Page, label: string) {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true, label + ': no horizontal page overflow');
  if (await page.locator('#parentCenterTitle').isVisible()) {
    const title = await page.locator('#parentCenterTitle').evaluate(element => ({width: element.getBoundingClientRect().width, height: element.getBoundingClientRect().height, lineHeight: parseFloat(getComputedStyle(element).lineHeight)}));
    assert.ok(title.width >= 180 && title.height <= title.lineHeight * 2.1, label + ': parent title remains readable within two lines, not a narrow vertical column');
  }
}
async function controlsFit(page: Page, selector: string, label: string) {
  const controls = page.locator(selector), boxes = [];
  for (let index = 0; index < await controls.count(); index++) {
    if (!await controls.nth(index).isVisible()) continue;
    const box = await controls.nth(index).boundingBox();
    assert.ok(box && box.height >= 44 && box.width >= 44, label + ': practical touch targets');
    boxes.push(box);
  }
  assert.ok(boxes.length, label + ': visible controls');
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const a = boxes[i], b = boxes[j];
    assert.ok(Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x) <= 1 || Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y) <= 1, label + ': controls do not overlap');
  }
}
function watch(page: Page) {
  const errors: string[] = [], paid: string[] = [], posts: {path: string; body: any}[] = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.method() !== 'POST') return;
    if (/\/v1\/(jobs|coach)(\/|$)|api\.openai\.com/.test(request.url())) paid.push(request.url());
    if (new URL(request.url()).pathname === '/entry/requests') posts.push({path: request.url(), body: request.postDataJSON()});
  });
  return {errors, paid, posts};
}
async function enterFromPlay(page: Page) {
  await page.waitForFunction(() => Boolean((window as any).FG?.parentDashboard && document.getElementById('parentCenter')));
  await page.locator('footer [data-page="parent"]').click();
  await page.locator('#parentAccessGate').waitFor({state: 'visible'});
}
async function unlockFamily(page: Page) {
  await page.locator('#parentCenterPassphrase').fill(parent);
  await page.locator('#parentUnlock').getByRole('button', {name: 'Unlock family controls'}).click();
  await page.locator('#familyControls').waitFor({state: 'visible'});
  await page.locator('#parentFamilyProfiles [data-profile-position="1"]').waitFor({state: 'attached'});
  await page.locator('#parentRequestScope option').filter({hasText: 'Demo Sibling'}).waitFor({state: 'attached'});
}
async function screenshot(page: Page, label: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({path: `${out}/${label}.png`, fullPage: true});
}

async function voiceSettingsJourney(browser: Browser, base: string) {
  const context=await browser.newContext({viewport:{width:820,height:1180},hasTouch:true});
  const page=await context.newPage(),observed=watch(page);
  await page.addInitScript({content:`
    const state={voices:[],spoken:[],fail:false,cancelled:0};
    window.__voiceSettings=state;
    class TestUtterance {constructor(text){this.text=text;}}
    class TestSpeech extends EventTarget {
      getVoices(){return state.voices;}
      speak(utterance){state.spoken.push(utterance.voice.voiceURI);if(state.fail)utterance.onerror?.({error:'audio-busy'});else utterance.onstart?.();}
      cancel(){state.cancelled++;}
    }
    Object.defineProperty(window,'speechSynthesis',{configurable:true,value:new TestSpeech()});
    Object.defineProperty(window,'SpeechSynthesisUtterance',{configurable:true,value:TestUtterance});
  `});
  await page.route('**/factory-config.json',route=>route.fulfill({contentType:'application/json',body:'{"version":1,"mode":"unavailable"}'}));
  try{
    await page.goto(base);await page.waitForFunction(()=>Boolean((window as any).FG?.studio));
    await exploreWelcome(page);await parentSection(page,'learning',{settings:true});
    const choice=page.locator('#parentReadingVoiceChoice'),device=page.locator('#parentReadingVoicePreview'),natural=page.locator('#parentNaturalVoicePreview'),notice=page.locator('#parentReadingVoice .jems-reading-notice');
    // Native select/option innerText is empty in WebKit even when the option is
    // visibly rendered. Check the actual labelled choices and selected state.
    const voiceOptions=()=>choice.locator('option').evaluateAll(options=>options.map(element=>{
      const option=element as HTMLOptionElement;
      return {value:option.value,label:option.label,disabled:option.disabled,selected:option.selected};
    }));
    assert.equal(await choice.isDisabled(),true);
    assert.equal(await device.isDisabled(),true,'an empty voice inventory does not advertise a working default');
    assert.deepEqual(await voiceOptions(),[
      {value:'',label:'No on-device English voice reported',disabled:true,selected:true},
    ]);
    assert.match(await notice.innerText(),/This browser has not reported an on-device English voice/);
    await natural.tap();
    await notice.filter({hasText:'Jems natural narration is unavailable for this request'}).waitFor();
    assert.deepEqual(await page.evaluate(()=>(window as any).__voiceSettings.spoken),[]);
    await page.locator('#parentReadingVoice').screenshot({path:`${out}/reading-voice-unavailable.png`});

    await page.evaluate(voices=>{
      (window as any).__voiceSettings.voices=voices;
      speechSynthesis.dispatchEvent(new Event('voiceschanged'));
    },[
      {name:'English United States',voiceURI:'generic-local',localService:true,lang:'en-US',default:false},
      {name:'Microsoft Zira',voiceURI:'zira-local',localService:true,lang:'en-US',default:false},
      {name:'Jenny Online',voiceURI:'remote',localService:false,lang:'en-US',default:false},
      {name:'English voice',voiceURI:'unknown-locality',lang:'en-US',default:false},
    ]);
    assert.equal(await choice.isDisabled(),false);
    assert.deepEqual(await voiceOptions(),[
      {value:'',label:'Choose a device voice',disabled:true,selected:true},
      {value:'generic-local',label:'English United States · device voice',disabled:false,selected:false},
      {value:'zira-local',label:'Microsoft Zira · device voice',disabled:false,selected:false},
    ],'only explicitly local English voices are offered; remote and unknown-locality voices are excluded');
    assert.equal(await device.isDisabled(),true,'generic and legacy voices still require an explicit grown-up choice');
    await choice.selectOption('generic-local');
    assert.equal(await device.isEnabled(),true);
    await device.tap();
    await notice.filter({hasText:'Now playing your on-device voice.'}).waitFor();
    assert.deepEqual(await page.evaluate(()=>(window as any).__voiceSettings.spoken),['generic-local']);
    assert.equal(await page.evaluate(()=>localStorage.getItem('jems.reading-voice.v1')),'generic-local');
    await page.locator('#parentReadingVoice').screenshot({path:`${out}/reading-voice-explicit-local.png`});
    await device.tap();
    await natural.tap();
    await notice.filter({hasText:'This preview uses the device voice. Natural narration is not available for this request.'}).waitFor();
    await natural.tap();
    await choice.selectOption('zira-local');await device.tap();await device.tap();
    assert.deepEqual(await page.evaluate(()=>(window as any).__voiceSettings.spoken),['generic-local','generic-local','zira-local']);

    await page.evaluate(()=>{
      (window as any).__voiceSettings.voices=[{name:'Samantha (Enhanced)',voiceURI:'samantha-local',lang:'en-US',localService:true,default:false}];
      speechSynthesis.dispatchEvent(new Event('voiceschanged'));
    });
    assert.equal(await choice.inputValue(),'');
    assert.deepEqual(await voiceOptions(),[
      {value:'',label:'Automatic · Samantha (Enhanced)',disabled:false,selected:true},
      {value:'samantha-local',label:'Samantha (Enhanced) · higher quality',disabled:false,selected:false},
    ]);
    assert.equal(await device.isEnabled(),true,'a delayed known voice restores the automatic preview');
    assert.match(await notice.innerText(),/chosen voice is not reported/);
    assert.equal(await page.evaluate(()=>(window as any).__voiceSettings.spoken.length),3,'refreshing voice choices never starts audio');
    await page.evaluate(()=>{(window as any).__voiceSettings.fail=true;});
    await natural.tap();
    await notice.filter({hasText:'Jems natural narration is unavailable for this request. The selected device voice could not play'}).waitFor();
    await device.tap();
    await notice.filter({hasText:'The selected device voice could not play. Try another voice'}).waitFor();
    assert.equal(await natural.getAttribute('aria-pressed'),'false');
    assert.equal(await device.getAttribute('aria-pressed'),'false');
    assert.deepEqual(observed.errors,[]);assert.deepEqual(observed.paid,[],'no hosted narration or provider request is made');
    results.push({journey:'reading-voice-settings',status:'passed',details:'real Parent Center with synthetic voice inventory/playback events: empty and late voices, truthful automatic selection, explicit generic/legacy local choices, remote/unknown-locality exclusion, natural fallback labels and distinct playback failures; no audible device acceptance claimed'});
  }catch(error){
    await page.screenshot({path:`${out}/failure-reading-voice.png`,fullPage:true}).catch(()=>{});
    results.push({journey:'reading-voice-settings',status:'failed',details:String(error)});throw error;
  }finally{await context.close();}
}

async function childConcernJourney(page: Page) {
  await page.locator('#parentReturnToPlay').click();
  // A synthetic historical original uses the existing persisted drawing format.
  // Later assertions read it through the app's actual owner/hash-checked loader.
  const originalArt = await page.evaluate(async () => {
    const canvas = document.createElement('canvas'); canvas.width = 8; canvas.height = 8;
    canvas.getContext('2d')!.fillStyle = '#7c48db'; canvas.getContext('2d')!.fillRect(0, 0, 8, 8);
    const blob = await new Promise<Blob>(resolve => canvas.toBlob(value => resolve(value!), 'image/png'));
    const bytes = await blob.arrayBuffer(), id = 'synthetic-parent-concern-original';
    const sha256 = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), value => value.toString(16).padStart(2, '0')).join('');
    const database = await new Promise<IDBDatabase>((resolve, reject) => {
      const request = indexedDB.open('family-private-drawings-v1');
      request.onupgradeneeded = () => request.result.createObjectStore('drawings', {keyPath: 'id'});
      request.onsuccess = () => resolve(request.result); request.onerror = () => reject(request.error);
    });
    try {
      const transaction = database.transaction('drawings', 'readwrite');
      const done = new Promise<void>((resolve, reject) => {transaction.oncomplete = () => resolve(); transaction.onerror = () => reject(transaction.error); transaction.onabort = () => reject(transaction.error);});
      transaction.objectStore('drawings').put({id, owner: (window as any).FG.store.current().id, name: 'Synthetic purple drawing', mime: 'image/png', bytes, preview: bytes.slice(0), sha256, createdAt: new Date().toISOString()});
      await done;
    } finally {database.close();}
    return {id, bytes: Array.from(new Uint8Array(bytes))};
  });
  await navigate(page, '#studioNavCreate');
  const draft = 'Synthetic safe-exit draft: a purple comet carries my garden.';
  await page.locator('#studioPrompt').fill(draft);
  const savedCreations = await page.evaluate(key => localStorage.getItem(key), CREATION_KEY);
  await page.locator('#studioNavMenu').click();
  await page.locator('#studioMenuConcern').click();
  await page.locator('#jemsConcernHelp[open]').waitFor();
  await page.locator('#page-studio-library').waitFor({state: 'visible'});
  await page.waitForFunction(text => (window as any).FG.studio.exportNotebook().sessions.some((item: any) => item.draft === text), draft);
  assert.match(await page.locator('#jemsConcernHelp').innerText(), /Get your grown-up/);
  assert.match(await page.locator('#jemsConcernHelp').innerText(), /computer helper/);
  await page.locator('#jemsConcernHelp').getByRole('button', {name: 'Read to me', exact: true}).waitFor();
  assert.equal(await page.locator('#jemsConcernHelp').getByRole('textbox').count(), 0, 'child help never requires a written report');
  assert.equal(await page.evaluate(key => localStorage.getItem(key), CREATION_KEY), savedCreations, 'safe exit preserves existing scenes');
  assert.deepEqual(await page.evaluate(async id => Array.from(new Uint8Array(await ((await (window as any).FG.drawings.load(id)) as Blob).arrayBuffer())), originalArt.id), originalArt.bytes, 'safe exit preserves the exact original artwork bytes');
  await page.locator('#jemsConcernStay').focus(); await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => Boolean(document.activeElement?.closest('#jemsConcernHelp'))), true, 'help dialog retains keyboard focus');
  await screenshot(page, 'child-concern-safe-exit');
  await page.locator('#jemsConcernParent').click();
  await page.locator('#parentAccessGate').waitFor({state: 'visible'});
  assert.equal(await page.locator('#familyControls').isVisible(), false, 'adult handoff still requires the parent gate');
  await page.locator('#parentLocalContinue').click();
  await page.locator('#parentSection-help').waitFor({state: 'visible'});
  assert.equal(await section(page, 'help').getAttribute('aria-current'), 'page', 'adult handoff lands in Help');
  await page.locator('#parentReturnToPlay').click();
  await page.locator('#studioContinuePlaying').click();
  assert.equal(await page.locator('#studioPrompt').inputValue(), draft, 'the exact unsent draft is recoverable after safe exit and adult help');

  // Delay only completion after the real flush has run. This timing fault does
  // not replace save logic or fabricate a successful write. It exercises the
  // handoff ordering while the child's actual draft remains durable.
  await page.evaluate(() => {
    const testWindow = window as any, creation = testWindow.FG.creation, original = creation.flush;
    let hold = true, release!: () => void;
    const completion = new Promise<void>(resolve => {release = resolve;});
    testWindow.__concernFlushFinished = false;
    creation.flush = async (...args: any[]) => {
      await original.apply(creation, args);
      if (hold) {hold = false; testWindow.__concernFlushFinished = true; await completion;}
    };
    testWindow.__restoreConcernFlush = () => {creation.flush = original; release(); delete testWindow.__concernFlushFinished; delete testWindow.__restoreConcernFlush;};
  });
  const delayedDraft = draft + ' Keep this new line too.';
  try {
    await page.locator('#studioPrompt').fill(delayedDraft);
    await page.locator('#studioNavMenu').click(); await page.locator('#studioMenuConcern').click();
    await page.locator('#jemsConcernHelp[open]').waitFor();
    await page.waitForFunction(() => (window as any).__concernFlushFinished === true);
    await page.locator('#jemsConcernParent').click();
    assert.equal(await page.locator('#jemsConcernParent').isDisabled(), true, 'the adult handoff waits for the in-flight safe exit');
    assert.equal(await page.locator('#page-parent').isVisible(), false, 'a pending exit does not open parent controls prematurely');
    await page.evaluate(() => (window as any).__restoreConcernFlush());
    await page.locator('#parentAccessGate').waitFor({state: 'visible'});
    await page.locator('#jemsConcernHelp').waitFor({state: 'hidden'});
    assert.equal(await page.locator('#familyControls').isVisible(), false);
    await page.locator('#parentLocalContinue').click();
    await page.locator('#parentSection-help').waitFor({state: 'visible'});
    await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
    assert.equal(await page.locator('#page-parent').isVisible(), true, 'late safe-exit completion does not navigate away from parent Help');
    assert.equal(await section(page, 'help').getAttribute('aria-current'), 'page');
    assert.equal(await page.evaluate(text => (window as any).FG.studio.exportNotebook().sessions.some((item: any) => item.draft === text), delayedDraft), true);
    assert.equal(await page.evaluate(key => localStorage.getItem(key), CREATION_KEY), savedCreations);
    assert.deepEqual(await page.evaluate(async id => Array.from(new Uint8Array(await ((await (window as any).FG.drawings.load(id)) as Blob).arrayBuffer())), originalArt.id), originalArt.bytes, 'delayed handoff preserves the exact original artwork bytes');
  } finally {await page.evaluate(() => (window as any).__restoreConcernFlush?.());}

  // Fail the real notebook write before safe exit. Recovering device storage
  // must make the next explicit adult handoff retry that save, rather than
  // awaiting the already rejected exit forever or bypassing unsaved work.
  await page.locator('#parentReturnToPlay').click();
  await page.locator('#studioContinuePlaying').click();
  const notebookKey = 'family-game-factory-studio-v1';
  const durableNotebook = await page.evaluate(key => localStorage.getItem(key), notebookKey);
  await page.evaluate(key => {
    const testWindow = window as any, original = Storage.prototype.setItem;
    Storage.prototype.setItem = function(name, value) {
      if (this === localStorage && name === key) throw new DOMException('Synthetic concern save failure', 'QuotaExceededError');
      return original.call(this, name, value);
    };
    testWindow.__restoreConcernStorage = () => {Storage.prototype.setItem = original; delete testWindow.__restoreConcernStorage;};
  }, notebookKey);
  const recoveredDraft = draft + ' Keep my words even when this device cannot save.';
  try {
    await page.locator('#studioPrompt').fill(recoveredDraft);
    await page.locator('#studioDraftStatus').filter({hasText: 'Could not save'}).waitFor();
    await page.locator('#studioNavMenu').click(); await page.locator('#studioMenuConcern').click();
    await page.locator('#jemsConcernHelp[open]').waitFor();
    await page.locator('#jemsConcernHelp [role="status"]').filter({hasText: 'Some work may still need saving'}).waitFor();
    assert.equal(await page.locator('#page-parent').isVisible(), false, 'failed safe exit does not bypass the save guard');
    assert.equal(await page.locator('#studioPrompt').inputValue(), recoveredDraft, 'a failed safe exit retains the exact unsaved words');
    assert.equal(await page.evaluate(key => localStorage.getItem(key), notebookKey), durableNotebook, 'a refused notebook write preserves the prior durable bytes');
    await screenshot(page, 'child-concern-save-failed');
    await page.evaluate(() => {
      const testWindow = window as any;
      testWindow.__restoreConcernStorage(); testWindow.__concernParentEntries = 0;
      testWindow.__concernCountParentPage = (event: Event) => {if ((event as CustomEvent).detail === 'parent') testWindow.__concernParentEntries++;};
      window.addEventListener('factory-page', testWindow.__concernCountParentPage);
      testWindow.__removeConcernCounter = () => {window.removeEventListener('factory-page', testWindow.__concernCountParentPage); delete testWindow.__concernCountParentPage; delete testWindow.__removeConcernCounter;};
    });
    await page.locator('#jemsConcernParent').click();
    await page.waitForFunction(() => Boolean(document.getElementById('parentAccessGate')?.getClientRects().length) ||
      [...document.querySelectorAll('#jemsConcernHelp [role="status"]')].some(status => status.textContent?.includes('Your grown-up can help here.')));
    assert.equal(await page.locator('#parentAccessGate').isVisible(), true, 'For parents retries a failed safe exit after storage recovers');
    await page.locator('#jemsConcernHelp').waitFor({state: 'hidden'});
    assert.equal(await page.locator('#familyControls').isVisible(), false, 'recovered handoff retains the adult gate');
    assert.equal(await page.evaluate(() => (window as any).__concernParentEntries), 1, 'one explicit recovered handoff opens parent entry exactly once');
    await page.locator('#parentLocalContinue').click();
    await page.locator('#parentSection-help').waitFor({state: 'visible'});
    assert.equal(await section(page, 'help').getAttribute('aria-current'), 'page');
    assert.equal(await page.evaluate(text => (window as any).FG.studio.exportNotebook().sessions.some((item: any) => item.draft === text), recoveredDraft), true, 'the retry durably saves the exact new draft');
    assert.equal(await page.evaluate(key => localStorage.getItem(key), CREATION_KEY), savedCreations, 'save recovery preserves existing scenes');
    assert.deepEqual(await page.evaluate(async id => Array.from(new Uint8Array(await ((await (window as any).FG.drawings.load(id)) as Blob).arrayBuffer())), originalArt.id), originalArt.bytes, 'save recovery preserves the exact original artwork bytes');
    await page.locator('#parentReturnToPlay').click();
    await page.locator('#studioContinuePlaying').click();
    assert.equal(await page.locator('#studioPrompt').inputValue(), recoveredDraft, 'the recovered words reopen after leaving parent Help');
  } finally {await page.evaluate(() => {(window as any).__restoreConcernStorage?.(); (window as any).__removeConcernCounter?.();});}
}

async function localJourney(browser: Browser, base: string, name: string, viewport: {width: number; height: number}) {
  const context = await browser.newContext({viewport, hasTouch: name !== 'desktop', reducedMotion: 'reduce', acceptDownloads: true});
  await seedParentRecords(context);
  const page = await context.newPage(), observed = watch(page);
  await page.route('**/factory-config.json', route => route.fulfill({contentType: 'application/json', body: JSON.stringify({version: 1, mode: 'unavailable'})}));
  try {
    await page.goto(base);
    await page.waitForFunction(() => Boolean((window as any).FG?.store?.familyProfiles));
    await exploreWelcome(page);
    const before = await page.evaluate(() => (window as any).FG.store.familyProfiles());
    await enterFromPlay(page);
    assert.equal(await page.locator('#familyControls').isVisible(), false, 'local reports are hidden before explicit confirmation');
    assert.equal(await page.locator('#familyControls').evaluate(element => (element as HTMLElement).inert), true);
    assert.match(await page.locator('#parentAccessScope').innerText(), /local-device view, not verified parent access/);
    assert.match(await page.locator('#parentAccessScope').innerText(), /Anyone with access to this browser/);
    await screenshot(page, `local-${name}-gate`);
    await page.locator('#parentLocalContinue').click();
    await page.locator('#familyControls').waitFor({state: 'visible'});
    assert.match(await page.locator('#parentSessionScope').innerText(), /Local parent view/);
    assert.match(await page.locator('#parentSessionScope').innerText(), /Online permissions remain separate/);
    assert.equal(await page.locator('#parentCenterNavigation button').count(), 6);
    for (const [key, label] of Object.entries(sectionNames) as [keyof typeof sectionNames, string][]) {
      assert.equal(await section(page, key).innerText(), label);
      await section(page, key).click();
      await page.locator('#parentSection-' + key).waitFor({state: 'visible'});
      assert.equal(await section(page, key).getAttribute('aria-current'), 'page');
      assert.equal(await page.locator('#parentCenterNavigation [aria-current="page"]').count(), 1);
      await fits(page, name + ' ' + key);
      await controlsFit(page, '#parentCenterNavigation button', name + ' navigation');
      if (key === 'about') {
        assert.ok((await page.locator('#parentSection-about').innerText()).includes(ABOUT_JEMS.mission), 'parent and public story share the approved mission');
        assert.match(await page.locator('#parentSection-about').innerText(), /a grown-up supervises play/);
        await page.waitForFunction(() => [...document.querySelectorAll<HTMLImageElement>('#parentSection-about img')].every(image => image.complete && image.naturalWidth > 0));
      }
      await screenshot(page, `local-${name}-${key}`);
    }
    await section(page, 'learning').click();
    await page.locator('[data-parent-tab="overview"]').click();
    await page.locator('[data-parent-domain="math"]').waitFor({state: 'visible'});
    assert.equal(await page.locator('[data-parent-domain]').count(), 4, 'existing four-domain report remains intact');
    assert.match(await page.locator('[data-parent-domain="math"]').innerText(), /24/);
    assert.match(await page.locator('[data-parent-domain="problem-solving"]').innerText(), /3\s+structured practice decisions/);
    assert.doesNotMatch(await page.locator('#parentDashboard').innerText(), /PRIVATE SIBLING SCENE/);
    await page.locator('#parentReportLearner').selectOption('player2');
    assert.match(await page.locator('[data-parent-domain="math"]').innerText(), /No retained observations/);
    await page.locator('#parentReportLearner').selectOption('player1');
    assert.match(await page.locator('[data-parent-domain="math"]').innerText(), /24/);
    assert.deepEqual(await page.evaluate(() => (window as any).FG.store.familyProfiles()), before, 'opening and filtering reports preserves learner records');

    // Keyboard navigation uses actual native buttons, clear focus and the same action.
    await section(page, 'family').focus();
    await page.keyboard.press('Tab');
    assert.equal(await section(page, 'learning').evaluate(button => button === document.activeElement), true);
    assert.notEqual(await section(page, 'learning').evaluate(button => getComputedStyle(button).outlineStyle), 'none', 'keyboard focus is visible');
    await page.keyboard.press('Enter');
    assert.equal(await page.locator('#parentSection-learning').isVisible(), true);
    const motion = await section(page, 'learning').evaluate(button => ({transition: getComputedStyle(button).transitionDuration, animation: getComputedStyle(button).animationDuration}));
    for (const value of [motion.transition, motion.animation]) assert.ok(value.split(',').every(part => parseFloat(part) <= 0.01), 'reduced motion reaches parent navigation');
    await assertTextContrast(page, '#parentSessionScope, #parentCenterNavigation button', name + ' composed parent text');
    await page.locator('#parentReturnToPlay').click();
    await page.locator('#page-parent').waitFor({state: 'hidden'});
    await page.locator('#studioPracticeTile').waitFor({state: 'visible'});
    assert.match(await page.locator('#studioPracticeTile').innerText(), /Practice/, 'return preserves direct Practice on child home');
    await enterFromPlay(page);
    assert.equal(await page.locator('#familyControls').isVisible(), false, 'return to play relocks local parent view');
    if (name === 'desktop') await childConcernJourney(page);
    assert.equal(observed.posts.length, 0, 'local navigation never implicitly submits a server request');
    assert.deepEqual(observed.errors, []); assert.deepEqual(observed.paid, []);
    results.push({journey: 'local-' + name, status: 'passed', details: 'explicit local gate, five task groups plus About, canonical mission and approved illustration, report preservation and sibling scope, fit, touch, focus, reduced motion and return relock' + (name === 'desktop' ? '; child safe exit, adult-help gate, delayed real-save completion, failed-save retry after storage recovery and exact draft/scenes/original artwork preservation' : '')});
  } catch (error) {
    await screenshot(page, 'failure-local-' + name).catch(() => {});
    results.push({journey: 'local-' + name, status: 'failed', details: String(error)});
    throw error;
  } finally {await context.close();}
}

async function standaloneWorkshopJourney(browser: Browser) {
  let workshop: 'missing' | 'unavailable' | 'untrusted' | 'trusted' = 'missing';
  let origin = '', expiresAt = 0, enrollments = 0, unlockAttempts = 0, verifiedReads = 0;
  const reads = {config: 0, status: 0, renew: 0};
  let fixtureFailed = false;
  let context: BrowserContext | undefined;

  async function body(req: IncomingMessage) {
    const chunks: Buffer[] = [];
    let size = 0;
    for await (const chunk of req) {
      const part = Buffer.from(chunk);
      size += part.length;
      if (size > 4096) throw Error('Fixture request is too large.');
      chunks.push(part);
    }
    const value: unknown = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if (!value || typeof value !== 'object' || Array.isArray(value)) throw Error('Invalid fixture request.');
    return value as Record<string, unknown>;
  }
  // Keep the built app and its service worker active while exercising native same-origin HTTP.
  const server = start('dist', (req: IncomingMessage, res: ServerResponse) => {
    const path = (req.url ?? '').split('?')[0];
    if (path !== '/arcade/factory-config.json' && !path.startsWith('/v1/')) return false;
    const send = (status: number, data: object) => {
      if (res.destroyed || res.writableEnded) return;
      res.writeHead(status, {'Content-Type': 'application/json', 'Cache-Control': 'no-store'});
      res.end(JSON.stringify(data));
    };
    void (async () => {
      if (path === '/arcade/factory-config.json' && req.method === 'GET') {
        reads.config++;
        return send(200, {version: 1, mode: 'remote', apiBaseUrl: origin, previewOrigin: 'https://preview.test'});
      }
      if (path === '/v1/sessions/status' && req.method === 'GET') {
        reads.status++;
        if (workshop === 'unavailable') return send(503, {errorCode: 'SERVICE_UNAVAILABLE'});
        if (workshop !== 'missing') return send(200, {connected: true, trusted: workshop === 'trusted', expiresAt: Date.now() + 60000});
        return send(401, {errorCode: 'UNAUTHENTICATED'});
      }
      if (path === '/v1/sessions/renew' && req.method === 'POST') {
        reads.renew++;
        return send(401, {errorCode: 'UNAUTHENTICATED'});
      }
      if (path === '/v1/sessions/enroll' && req.method === 'POST') {
        const input = await body(req);
        if (input.invitation !== 'fixture-invitation' || input.parentPassphrase !== parent) throw Error('Invalid fixture enrollment.');
        enrollments++; workshop = 'trusted';
        return send(200, {connected: true, trusted: true, expiresAt: Date.now() + 60000});
      }
      if (path === '/v1/devices/unlock' && req.method === 'POST') {
        unlockAttempts++;
        if (workshop !== 'trusted') return send(401, {errorCode: 'UNAUTHENTICATED'});
        if ((await body(req)).parentPassphrase !== parent) return send(403, {errorCode: 'INVALID_PARENT_ACCESS'});
        expiresAt = Date.now() + 900000;
        return send(200, {unlocked: true, expiresAt});
      }
      if (path === '/v1/devices' && req.method === 'GET' && expiresAt > Date.now()) {
        verifiedReads++; return send(200, {devices: [], parentExpiresAt: expiresAt});
      }
      return send(404, {errorCode: 'NOT_FOUND'});
    })().catch(() => {
      fixtureFailed = true;
      if (!res.headersSent) send(500, {errorCode: 'FIXTURE_ERROR'});
      else if (!res.destroyed) res.destroy();
    });
    return true;
  });
  try {
    if (!server.listening) await once(server, 'listening');
    origin = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
    const base = origin + '/arcade/';
    context = await browser.newContext();
    const page = await context.newPage(), observed = watch(page);
    const form = page.locator('#parentUnlock'), gate = page.locator('#parentAccessScope');
    const recovery = page.locator('#parentConnectionRecovery'), controls = page.locator('#familyControls');
    const connection = page.locator('#connectionStatus');
    const retry = page.getByRole('button', {name: 'Check connection again'});
    await page.goto(base); await exploreWelcome(page); await enterFromPlay(page);
    await connection.filter({hasText: 'No active trusted family workshop session on this browser.'}).waitFor({state: 'attached'});
    await gate.filter({hasText: 'This browser needs an active family workshop session.'}).waitFor();
    await page.locator('#builderConnectForm').waitFor({state: 'visible'});
    assert.equal(await form.isVisible(), false);
    assert.deepEqual([await recovery.getAttribute('open'), await controls.isVisible()], ['', false]);
    assert.match(await gate.innerText(), /private invitation and the family’s parent passphrase/i);
    assert.ok(reads.config > 0 && reads.status > 0 && reads.renew > 0, 'the app reached the real configuration, missing-session and renewal endpoints');
    assert.equal(unlockAttempts, 0, 'opening For parents never submits a parent passphrase');

    workshop = 'unavailable'; await retry.click();
    await connection.filter({hasText: 'The family workshop connection could not be checked.'}).waitFor({state: 'attached'});
    await form.waitFor({state: 'visible'});
    assert.doesNotMatch(await gate.innerText(), /needs an active family workshop session/i);
    assert.doesNotMatch(await connection.innerText(), /no active/i);
    assert.equal(await controls.isVisible(), false);

    workshop = 'untrusted'; await retry.click();
    await form.waitFor({state: 'hidden'});
    await page.locator('#builderConnectForm').waitFor({state: 'visible'});
    await page.locator('#builderInvite').fill('fixture-invitation');
    await page.locator('#builderParentPassphrase').fill(parent);
    await page.getByRole('button', {name: 'Trust this family device'}).click();
    await form.waitFor({state: 'visible'});
    assert.deepEqual([enrollments, unlockAttempts, await controls.isVisible()], [1, 0, false], 'enrollment alone never opens Parent Mode');

    await page.reload(); await exploreWelcome(page); await enterFromPlay(page);
    await connection.filter({hasText: 'This family device is connected.'}).waitFor({state: 'attached'});
    await form.waitFor({state: 'visible'});
    assert.equal(await recovery.getAttribute('open'), null, 'a previously trusted device keeps its usual unlock gate');
    const submit = form.getByRole('button', {name: 'Unlock family controls'});
    await page.locator('#parentCenterPassphrase').fill('incorrect fixture passphrase'); await submit.click();
    await page.getByText('Check your parent passphrase and try again.', {exact: true}).waitFor();
    assert.equal(await controls.isVisible(), false);
    await page.locator('#parentCenterPassphrase').fill(parent); await submit.click();
    await controls.waitFor({state: 'visible'});
    assert.equal(unlockAttempts, 2); assert.ok(verifiedReads > 0, 'unlock requires a live parent-authorized device read');
    assert.deepEqual(observed.paid, []); assert.deepEqual(observed.errors, []);
    assert.equal(fixtureFailed, false, 'the synthetic HTTP service handled every request');
    results.push({journey: 'standalone-workshop', status: 'passed'});
  } catch (error) {
    const browserState = await context?.pages()[0]?.evaluate(() => ({
      secureContext: isSecureContext, workerControlled: Boolean(navigator.serviceWorker?.controller),
      abortAny: typeof AbortSignal.any, abortTimeout: typeof AbortSignal.timeout,
      throwIfAborted: typeof AbortSignal.prototype.throwIfAborted,
      gateVisible: document.getElementById('parentAccessGate')?.hidden === false,
      unlockFormHidden: document.getElementById('parentUnlock')?.hidden,
      recoveryOpen: document.querySelector<HTMLDetailsElement>('#parentConnectionRecovery')?.open,
    })).catch(() => undefined);
    console.error('Standalone workshop fixture state', {workshop, reads, enrollments, unlockAttempts, verifiedReads, fixtureFailed, browserState});
    results.push({journey: 'standalone-workshop', status: 'failed', details: String(error)}); throw error;
  } finally {
    try {await context?.close();}
    finally {
      if (server.listening) {
        server.closeAllConnections();
        await new Promise<void>(resolve => server.close(() => resolve()));
      }
    }
  }
}

async function familyExitRecovery(browser: Browser) {
  const fixture=await parentFamilyFixture();
  const context=await browser.newContext({ignoreHTTPSErrors:true});
  try {
    await fixture.connect(context);
    const p=await context.newPage();
    const failedDocument=await context.request.get(fixture.local+'/page-that-does-not-exist',{headers:{Accept:'text/html'}});
    const originalStatus=await context.request.get(fixture.local+'/page-that-does-not-exist',{headers:{Accept:'application/json'}});
    assert.ok(originalStatus.status()>=400);assert.equal(failedDocument.status(),originalStatus.status());
    assert.match(await failedDocument.text(),/Get help with access/);
    const failedApi=await context.request.get(fixture.local+'/entry/no-such-api',{headers:{Accept:'text/html'}});
    assert.match(failedApi.headers()['content-type'],/application\/json/);
    await p.route('**/entry/status',route=>route.abort('failed'));
    await p.goto(fixture.local+'/login');
    await p.getByRole('button',{name:'Check this device again'}).waitFor();
    assert.equal(await p.getByRole('link',{name:'Account recovery'}).isVisible(),true);
    await p.unroute('**/entry/status');
    await p.getByRole('button',{name:'Check this device again'}).click();
    await p.waitForURL('**/acknowledge');
    await p.getByLabel('Parent passphrase').fill(parent);
    for(const box of await p.getByRole('checkbox').all())await box.check();
    await p.getByRole('button',{name:'Enter Jems',exact:true}).click();
    await p.waitForURL('**/play/');
    await p.route('**/entry/end',route=>route.abort('failed'));
    await p.getByRole('button',{name:'End play',exact:true}).click();
    const dialog=p.getByRole('dialog',{name:'Play is closed here'});
    await dialog.getByRole('status').filter({hasText:'Online sign-out is unconfirmed'}).waitFor();
    assert.equal(await p.locator('#endFamilyPlay').isVisible(),false);
    await p.keyboard.press('Escape');
    assert.equal(await dialog.isVisible(),true);
    await p.reload();
    await p.waitForURL('**/acknowledge');
    assert.equal(await p.locator('#ack').isVisible(),false);
    await p.unroute('**/entry/end');
    const endReceipt=p.waitForResponse(response=>response.url()===fixture.local+'/entry/end'&&response.status()===200);
    await p.getByRole('button',{name:'Check sign-out'}).click();
    await endReceipt;
    const check=await context.request.get(fixture.local+'/entry/check');
    assert.ok(check.status()>=400);
    results.push({journey:'family-exit-recovery',status:'passed'});
  } finally {await context.close();await fixture.close();}
}

async function familyJourney(browser: Browser) {
  const fixture = await parentFamilyFixture();
  let context: BrowserContext | undefined, page: Page | undefined;
  try {
    context = await browser.newContext({ignoreHTTPSErrors: true, viewport: {width: 1280, height: 900}, reducedMotion: 'reduce'});
    await fixture.connect(context); page = await context.newPage();
    const p = page, observed = watch(p);
    // The setup added two profiles after enrollment, so acknowledge the current
    // play scope through the actual entry form rather than reusing its old proof.
    await p.goto(fixture.local + '/acknowledge');
    await p.getByLabel('Parent passphrase').fill(parent);
    for (const checkbox of await p.getByRole('checkbox').all()) await checkbox.check();
    await p.getByRole('button', {name: 'Enter Jems', exact: true}).click();
    await p.waitForURL('**/play/'); await exploreWelcome(p); await enterFromPlay(p);
    assert.equal(await p.locator('#familyControls').isVisible(), false);
    assert.equal(await p.locator('#parentLocalContinue').isVisible(), false, 'a family cannot use local confirmation to grant parent access');
    await unlockFamily(p);
    assert.match(await p.locator('#parentSessionScope').innerText(), /Verified parent access/);
    assert.equal(observed.posts.length, 0, 'unlocking and reading do not submit a request');

    // Use the selected child's actual shortcut, not a programmatic form assignment.
    await p.locator('#parentFamilyProfiles [data-profile-position="1"]').getByRole('button', {name: 'Data or removal'}).click();
    assert.equal(await p.locator('#parentRequestKind').inputValue(), 'deletion');
    assert.equal(await p.locator('#parentRequestScope').inputValue(), fixture.profiles[1], 'child shortcut preserves the intended child');
    assert.match(await p.locator('#parentRequestScopeHint').innerText(), /preserving siblings/);
    assert.match(await p.locator('#parentRequestScopeHint').innerText(), /does not erase anything/);
    assert.equal(observed.posts.length, 0, 'choosing removal does not submit it');
    await p.locator('#parentRequestMessage').fill('Synthetic request: review only the selected explorer.');

    // The server receives the first request, but its response is lost. The UI
    // must keep the safe draft and retry the same operation, yielding one case.
    let intercepted = false;
    await p.route('**/entry/requests', async route => {
      if (route.request().method() !== 'POST' || intercepted) {await route.continue(); return;}
      intercepted = true;
      const accepted = await route.fetch(); assert.equal(accepted.status(), 200);
      await route.fulfill({status: 503, contentType: 'application/json', body: JSON.stringify({errorCode: 'SERVICE_UNAVAILABLE'})});
    });
    await p.locator('#parentRequestSubmit').click();
    await p.locator('#parentRequestStatus').filter({hasText: /could not be completed/}).waitFor();
    assert.equal(await p.locator('#parentRequestMessage').inputValue(), 'Synthetic request: review only the selected explorer.', 'failed response retains the parent draft');
    for (const id of ['parentRequestKind', 'parentRequestScope', 'parentRequestTopic', 'parentRequestMessage']) assert.equal(await p.locator('#' + id).isDisabled(), true, 'uncertain response keeps immutable retry details: ' + id);
    await p.locator('#parentRequestAnother').waitFor({state: 'visible'});
    assert.equal(await p.locator('#parentRequestHistory [data-request-id]').count(), 0, 'unconfirmed response is not a fabricated receipt');
    await p.locator('#parentRequestSubmit').click();
    await p.locator('#parentRequestStatus').filter({hasText: /earlier request is saved/}).waitFor();
    await p.locator('#parentRequestHistory [data-request-id]').waitFor();
    assert.equal(observed.posts.length, 2);
    assert.equal(observed.posts[0].body.operationId, observed.posts[1].body.operationId, 'retry keeps its idempotent operation');
    assert.deepEqual(observed.posts[0].body, observed.posts[1].body, 'retry sends the exact original scope and message');
    assert.equal(observed.posts[1].body.profileId, fixture.profiles[1]);
    assert.equal(await p.locator('#parentRequestHistory [data-request-id]').count(), 1, 'one case after a lost response and retry');
    assert.equal(await p.locator('#parentRequestMessage').inputValue(), '');
    assert.match(await p.locator('#parentRequestHistory').innerText(), /Received/);
    assert.match(await p.locator('#parentRequestHistory').innerText(), /Demo Sibling/);
    assert.match(await p.locator('#parentRequestHistory').innerText(), /No data has been erased/);
    const requestId = observed.posts[1].body.operationId;
    assert.match(await p.locator('#parentRequestHistory').innerText(), new RegExp('JEMS-' + requestId.toUpperCase()));
    await p.unroute('**/entry/requests');
    await screenshot(p, 'family-request-received');

    // An operator can close an uncompleted case honestly. That is distinct from
    // a deletion executor, delivery receipt or external verification evidence.
    await fixture.mutate('review-request', fixture.familyId, {requestId, expectedVersion: 1, status: 'closed', outcome: 'not-completed', receipt: 'synthetic-parent-center-review', response: 'Synthetic review: local devices still need handling. No deletion completion is claimed.', coverage: {localDevices: 'remaining', serverRecords: 'not-applicable', privateCopies: 'not-applicable', providers: 'not-applicable', backups: 'not-applicable', queuedWork: 'not-applicable'}, fulfillmentRequestId: null});
    await p.locator('#parentRequestsRefresh').click();
    await p.locator('#parentRequestHistory').getByText('This request was closed without completion.').waitFor();
    assert.match(await p.locator('#parentRequestHistory').innerText(), /No deletion completion is claimed/);
    await p.locator('#parentRequestHistory').getByText('Scope of the recorded response').click();
    assert.match(await p.locator('#parentRequestHistory').innerText(), /Still needs handling/);
    await screenshot(p, 'family-request-not-completed');
    await p.locator('#parentRequestHistory').screenshot({path: out + '/family-request-history.png'});

    // A slow receipt for one child must not erase a newer draft for a sibling.
    // The UI may instead keep the composer explicitly disabled until it settles.
    await p.locator('#parentRequestScope').selectOption(fixture.profiles[1]);
    await p.locator('#parentRequestKind').selectOption('guardian-change');
    assert.equal(await p.locator('#parentRequestScope').inputValue(), '', 'adult access changes have whole-family scope');
    assert.equal(await p.locator('#parentRequestScope').isDisabled(), true, 'adult access cannot be submitted against a child profile');
    await p.locator('#parentRequestKind').selectOption('correction');
    await p.locator('#parentRequestScope').selectOption(fixture.profiles[0]);
    await p.locator('#parentRequestMessage').fill('Synthetic first explorer correction.');
    let finishReceipt!: () => void, receiptStarted!: () => void;
    const slowReceipt = new Promise<void>(resolve => {finishReceipt = resolve;});
    const submittedReceipt = new Promise<void>(resolve => {receiptStarted = resolve;});
    await p.route('**/entry/requests', async route => {
      if (route.request().method() !== 'POST') {await route.continue(); return;}
      const response = await route.fetch(); assert.equal(response.status(), 200); receiptStarted(); await slowReceipt;
      await route.fulfill({response});
    });
    try {
      await p.locator('#parentRequestSubmit').click(); await boundaryStarted(submittedReceipt, 'Child request');
      assert.equal(await p.locator('#parentRequestsRefresh').isDisabled(), true, 'history refresh cannot invalidate an in-flight submission');
      const scopeLocked = await p.locator('#parentRequestScope').isDisabled();
      if (scopeLocked) {
        assert.equal(await p.locator('#parentRequestKind').isDisabled(), true, 'busy composer keeps kind stable');
        assert.equal(await p.locator('#parentRequestMessage').isDisabled(), true, 'busy composer clearly protects its draft');
      } else {
        await p.locator('#parentRequestScope').selectOption(fixture.profiles[1]);
        await p.locator('#parentRequestMessage').fill('Synthetic newer draft for the sibling.');
      }
      finishReceipt();
      await p.waitForFunction(() => document.querySelectorAll('#parentRequestHistory [data-request-id]').length === 2);
      if (!scopeLocked) {
        assert.equal(await p.locator('#parentRequestScope').inputValue(), fixture.profiles[1], 'late receipt keeps the newly chosen scope');
        assert.equal(await p.locator('#parentRequestMessage').inputValue(), 'Synthetic newer draft for the sibling.', 'late receipt does not clear a newer sibling draft');
      }
      const delivered = observed.posts.at(-1)!.body;
      assert.equal(delivered.profileId, fixture.profiles[0]);
      assert.equal(delivered.message, 'Synthetic first explorer correction.', 'request retains its original explicit scope');
    } finally {finishReceipt(); await p.unroute('**/entry/requests');}

    // A different request must reconcile an uncertain earlier response instead
    // of reusing its operation ID for edited content and becoming stuck on 409.
    await p.locator('#parentRequestKind').selectOption('support');
    await p.locator('#parentRequestScope').selectOption('');
    await p.locator('#parentRequestTopic').selectOption('saving');
    await p.locator('#parentRequestMessage').fill('Synthetic uncertain support request.');
    await p.route('**/entry/requests', async route => {
      if (route.request().method() !== 'POST') {await route.continue(); return;}
      const response = await route.fetch(); assert.equal(response.status(), 200);
      await route.fulfill({status: 503, contentType: 'application/json', body: JSON.stringify({errorCode: 'SERVICE_UNAVAILABLE'})});
    });
    try {
      await p.locator('#parentRequestSubmit').click();
      await p.locator('#parentRequestStatus').filter({hasText: /could not be completed/}).waitFor();
      assert.equal(await p.evaluate(()=>sessionStorage.getItem('jems-parent-request-reference')),observed.posts.at(-1)!.body.operationId,'only the exact opaque identifier survives an uncertain response');
      const sent = observed.posts.length;
      await p.locator('#parentRequestAnother').click();
      await p.locator('#parentRequestStatus').filter({hasText: 'You can write a new request.'}).waitFor();
      assert.equal(observed.posts.length, sent, 'starting another request only reads history until the parent explicitly sends');
      assert.equal(await p.locator('#parentRequestHistory [data-request-id]').count(), 3, 'uncertain accepted request is reconciled into history');
      assert.equal(await p.locator('#parentRequestMessage').isDisabled(), false);
      assert.equal(await p.locator('#parentRequestMessage').inputValue(), '');
      assert.equal(await p.evaluate(()=>sessionStorage.getItem('jems-parent-request-reference')),null,'authenticated request history reconciles the pending reference');
      await p.locator('#parentRequestMessage').fill('Synthetic fresh draft, intentionally not sent.');
    } finally {await p.unroute('**/entry/requests');}

    // Refresh is delayed at the network boundary while the real UI returns to
    // child mode. A late response must not reopen the adult area or its history.
    let release!: () => void, held!: () => void;
    const delayed = new Promise<void>(resolve => {release = resolve;});
    const started = new Promise<void>(resolve => {held = resolve;});
    await p.route('**/entry/requests', async route => {
      if (route.request().method() !== 'GET') {await route.continue(); return;}
      const response = await route.fetch(); held(); await delayed;
      await route.fulfill({response});
    });
    try {
      await p.locator('#parentRequestsRefresh').click(); await boundaryStarted(started, 'History refresh');
      await p.locator('#parentReturnToPlay').click();
      await p.locator('#page-parent').waitFor({state: 'hidden'});
      const delivered = p.waitForResponse(response => response.url() === fixture.local + '/entry/requests' && response.request().method() === 'GET');
      release(); await delivered;
      await enterFromPlay(p);
      assert.equal(await p.locator('#familyControls').isVisible(), false);
      assert.equal(await p.locator('#parentRequestHistory [data-request-id]').count(), 0, 'late response does not restore protected request rows after return');
    } finally {release(); await p.unroute('**/entry/requests');}
    await unlockFamily(p);
    await section(p, 'account').click();
    assert.match(await p.locator('#devices').innerText(), /This device/);
    const nickname = p.locator('#devices').getByLabel('Device nickname').first();
    await nickname.fill('Synthetic kitchen tablet');
    await p.locator('#devices').getByRole('button', {name: 'Save device name'}).first().click();
    await p.locator('#devices h3').filter({hasText: 'Synthetic kitchen tablet'}).waitFor();

    for (const [name, viewport] of viewports) {
      await p.setViewportSize(viewport);
      for (const key of ['family', 'privacy', 'account', 'help'] as const) {
        await section(p, key).click(); await fits(p, 'family ' + name + ' ' + key);
        await screenshot(p, `family-${name}-${key}`);
      }
    }

    // Close the real local proof even when the protected remote request fails.
    await p.route('**/entry/parent-lock',route=>route.fulfill({status:503,contentType:'application/json',body:'{"errorCode":"SERVICE_UNAVAILABLE"}'}));
    try {
      await p.locator('#parentReturnToPlay').click();
      await p.locator('#page-parent').waitFor({state:'hidden'});
      await p.getByRole('status').filter({hasText:'Parent controls closed here. Reconnect to confirm the online lock.'}).first().waitFor();
      await enterFromPlay(p);
      assert.equal(await p.locator('#familyControls').isVisible(),false);
    } finally {await p.unroute('**/entry/parent-lock');}

    // The direct pre-play page uses the same built shell and still requires its
    // own explicit parent unlock. It does not fabricate local learning records.
    await p.goto(fixture.local + '/grown-ups');
    await p.locator('#parentAccessGate').waitFor({state: 'visible'});
    assert.equal(await p.locator('#familyControls').isVisible(), false);
    await p.locator('#parentCenterPassphrase').fill(parent);
    await p.locator('#parentUnlock').getByRole('button', {name: 'Unlock family controls'}).click();
    await p.locator('#parentFamilyProfiles [data-profile-position="1"]').waitFor();
    assert.equal(await p.locator('#parentCenterNavigation button').count(), Object.keys(sectionNames).length);
    await section(p, 'privacy').click();
    assert.equal(await p.locator('#parentArtworkProfile').inputValue(), '', 'pre-play recovery never guesses the first sibling');
    assert.equal(await p.locator('#parentArtworkRefresh').isDisabled(), true);
    await p.locator('#parentArtworkProfile').selectOption(fixture.profiles[1]);
    assert.equal(await p.locator('#parentArtworkRefresh').isDisabled(), false);
    assert.equal(await p.locator('#parentArtworkRetry').isVisible(), false, 'parent entrance cannot start an automatic empty upload');
    assert.match(await p.locator('#parentArtworkStatus').innerText(), /Check verified family copies/);
    await section(p, 'learning').click();
    assert.equal(await p.locator('[data-parent-domain]').count(), 0);
    await p.getByRole('link', {name: 'Open the workshop to review learning'}).waitFor();
    await fits(p, 'direct grown-ups'); await screenshot(p, 'direct-grown-ups');

    // A suspended family retains purpose-separated rights access. The actual
    // route and stored proof cannot restart play or open general account tools.
    await fixture.mutate('suspend', fixture.familyId);
    await p.goto(fixture.local + '/privacy-requests');
    await p.locator('#requestUnlock').getByLabel('Parent passphrase').fill(parent);
    await p.getByRole('button', {name: 'Unlock privacy requests', exact: true}).click();
    await p.locator('#parentRequests').waitFor({state: 'visible'});
    await p.locator('#message').filter({hasText: 'Play and optional processing remain unchanged.'}).waitFor();
    assert.ok((await context.request.get(fixture.local + '/play/', {maxRedirects: 0})).status() >= 400, 'rights access does not restart suspended play');
    assert.ok((await context.request.get(fixture.local + '/entry/account')).status() >= 400, 'rights access does not open general account tools');
    await p.locator('#parentRequestKind').selectOption('export');
    await p.locator('#parentRequestScope').selectOption('');
    await p.locator('#parentRequestMessage').fill('Synthetic privacy access while play is paused.');
    await p.locator('#parentRequestSubmit').click();
    await p.locator('#parentRequestStatus').filter({hasText: 'Request received'}).waitFor();
    await p.waitForFunction(() => document.querySelectorAll('#parentRequestHistory [data-request-id]').length === 4);
    await p.setViewportSize({width: 390, height: 844});
    await fits(p, 'suspended privacy requests'); await screenshot(p, 'suspended-privacy-requests-phone');
    const otherRights = await context.newPage(), otherObserved = watch(otherRights);
    try {
      await otherRights.goto(fixture.local + '/privacy-requests');
      await otherRights.locator('#requestUnlock').getByLabel('Parent passphrase').fill(parent);
      await otherRights.getByRole('button', {name: 'Unlock privacy requests', exact: true}).click();
      await otherRights.locator('#parentRequests').waitFor({state: 'visible'});
      await p.getByRole('button', {name: 'Lock privacy requests', exact: true}).click();
      await p.locator('#message').filter({hasText: 'Privacy requests locked.'}).waitFor();
      await otherRights.locator('#requestUnlock').waitFor({state: 'visible'});
      assert.equal(await p.locator('#parentRequests').isVisible(), false);
      assert.equal(await otherRights.locator('#parentRequests').isVisible(), false, 'one tab locks protected rights content in the other tab');
      assert.equal(await p.locator('#requestUnlock').isVisible(), true);
      assert.ok((await context.request.get(fixture.local + '/entry/requests')).status() >= 400, 'rights lock revokes further case reads');

      // Also hold a fresh unlock response until another tab has revoked it.
      await p.locator('#requestUnlock').getByLabel('Parent passphrase').fill(parent);
      await p.getByRole('button', {name: 'Unlock privacy requests', exact: true}).click();
      await p.locator('#parentRequests').waitFor({state: 'visible'});
      let releaseUnlock!: () => void, unlockStarted!: () => void;
      const unlockDelay = new Promise<void>(resolve => {releaseUnlock = resolve;});
      const unlockHeld = new Promise<void>(resolve => {unlockStarted = resolve;});
      await otherRights.route('**/entry/requests-unlock', async route => {
        const response = await route.fetch(); assert.equal(response.status(), 200); unlockStarted(); await unlockDelay;
        await route.fulfill({response});
      });
      try {
        await otherRights.locator('#requestUnlock').getByLabel('Parent passphrase').fill(parent);
        await otherRights.getByRole('button', {name: 'Unlock privacy requests', exact: true}).click();
        await boundaryStarted(unlockHeld, 'Privacy unlock');
        await p.getByRole('button', {name: 'Lock privacy requests', exact: true}).click();
        await p.locator('#message').filter({hasText: 'Privacy requests locked.'}).waitFor();
        const delivered = otherRights.waitForResponse(response => response.url() === fixture.local + '/entry/requests-unlock');
        releaseUnlock(); await delivered;
        await otherRights.locator('#requestUnlock').waitFor({state: 'visible'});
        assert.equal(await otherRights.locator('#parentRequests').isVisible(), false, 'late revoked unlock cannot reopen another tab');
        assert.equal(await otherRights.locator('#parentRequestHistory [data-request-id]').count(), 0);
        assert.ok((await context.request.get(fixture.local + '/entry/requests')).status() >= 400, 'a delayed pre-lock proof remains revoked on the actual server');
      } finally {releaseUnlock(); await otherRights.unroute('**/entry/requests-unlock');}
      assert.deepEqual(otherObserved.errors, []); assert.deepEqual(otherObserved.paid, []);
    } finally {await otherRights.close();}

    const signedOut = await browser.newContext({ignoreHTTPSErrors: true, viewport: {width: 390, height: 844}});
    try {
      const publicHelp = await signedOut.newPage();
      await publicHelp.goto(fixture.local + '/contact');
      await publicHelp.getByRole('heading', {name: 'Contact the jems team'}).waitFor();
      assert.equal(await publicHelp.getByRole('link', {name: 'operator@example.invalid'}).getAttribute('href'), 'mailto:operator@example.invalid');
      await publicHelp.getByRole('button', {name: 'Copy email address'}).waitFor();
      assert.match(await publicHelp.locator('main').innerText(), /no email app, copy the address/);
      await fits(publicHelp, 'signed-out contact'); await screenshot(publicHelp, 'signed-out-contact-phone');
    } finally {await signedOut.close();}
    assert.deepEqual(observed.errors, []); assert.deepEqual(observed.paid, []);
    results.push({journey: 'verified-family', status: 'passed', details: 'real synthetic family authority, per-child request, no implicit submission, immutable uncertain response/idempotent retry, explicit new-request history reconciliation, family-wide guardian change, busy composer/refresh, honest uncompleted closure, late response after relock, device nickname, three viewport layouts, direct grown-ups, suspended rights without play, two-tab relock, revoked delayed unlock and signed-out contact'});
  } catch (error) {
    if (page) await screenshot(page, 'failure-family').catch(() => {});
    results.push({journey: 'verified-family', status: 'failed', details: String(error)}); throw error;
  } finally {await context?.close(); await fixture.close();}
}

async function main() {
  mkdirSync(out, {recursive: true});
  const server = start(); if (!server.listening) await once(server, 'listening');
  const browser = await (browserName === 'webkit' ? webkit.launch({headless: true}) : chromium.launch({executablePath: process.env.CHROMIUM_PATH || (!process.env.CI && existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined), headless: true, args: ['--no-sandbox']}))
    .catch(async error => {await new Promise<void>(resolve => server.close(() => resolve())); throw error;});
  try {
    const base = `http://127.0.0.1:${(server.address() as AddressInfo).port}/arcade/`;
    const failures: unknown[] = [];
    try {await voiceSettingsJourney(browser,base);}
    catch(error){failures.push(error);console.error('FAIL parent center reading-voice-settings',error);}
    if(process.env.PARENT_CENTER_VOICE_ONLY==='1'){
      if(failures.length)throw failures[0];
      console.log('PASS Parent Center reading voice settings (synthetic voices, no audible-device claim)');return;
    }
    for (const [name, viewport] of viewports) {
      try {await localJourney(browser, base, name, viewport);}
      catch (error) {failures.push(error); console.error('FAIL parent center local-' + name, error);}
    }
    try {await standaloneWorkshopJourney(browser);}
    catch (error) {failures.push(error); console.error('FAIL parent center standalone-workshop', error);}
    try {await familyExitRecovery(browser);}
    catch (error) {failures.push(error);console.error('FAIL family exit recovery',error);}
    try {await familyJourney(browser);}
    catch (error) {failures.push(error); console.error('FAIL parent center verified-family', error);}
    if (failures.length) throw new AggregateError(failures, failures.length + ' independent Parent Center journeys failed.');
    console.log('PASS parent center browser (' + browserName + '):', results.map(result => result.journey).join(', '));
  } finally {
    writeFileSync(out + '/results.json', JSON.stringify({schema: 'jems.parent-center-browser.v1', browser: browserName, browserVersion: browser.version(), source: process.env.GITHUB_SHA ?? null, scope: process.env.PARENT_CENTER_VOICE_ONLY==='1'?'production Parent Center with synthetic device voice inventory/playback and unavailable narration configuration':'production builds with synthetic browser records and real fixture beta backend; selected network failure/delay and real-save completion-delay injection', limitations: ['No live provider or external message delivery', 'No legal/guardian/provider operating acceptance', 'No physical-device audio/touch or assistive-technology conformance claim'], results}, null, 2));
    await browser.close(); server.closeAllConnections(); await new Promise<void>(resolve => server.close(() => resolve()));
  }
}
main().catch(error => {console.error(error); process.exitCode = 1;});
