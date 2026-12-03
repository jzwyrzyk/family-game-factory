/* Exercise the actual compact navigation and its existing guarded routes.
 * Synthetic browser-local work only; config is unavailable and no builds run. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { start } = require('./browser-server.cjs');
const { waitForWelcome, exploreWelcome, navigate, openProfiles } = require('./studio-entry.cjs');

const {assertSurfaceAccess, assertLabelSize, assertLibraryReading, assertDrawingAccess} = require('./helpers/child-surface-access.cjs');

const NOTEBOOK = 'family-game-factory-studio-v1';
const SECONDARY = [
  'studioNavNotifications', 'studioNavScenes', 'studioNavJourney', 'studioNavRewards',
  'studioNavPals', 'studioNavPowers', 'studioNavProblemSolving',
];

async function open(browser, base, viewport) {
  const context = await browser.newContext({ viewport, hasTouch: viewport.width < 800, reducedMotion: 'reduce' });
  const page = await context.newPage(), errors = [], posts = [];
  page.setDefaultTimeout(15000);
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => { if (request.method() === 'POST') posts.push(request.url()); });
  await page.route('**/factory-config.json', route => route.fulfill({
    contentType: 'application/json', body: JSON.stringify({ version: 1, mode: 'unavailable' }),
  }));
  await page.goto(base);
  await page.waitForFunction(() => window.FG?.studio && document.getElementById('studioNavMenu'));
  await waitForWelcome(page);
  return { context, page, errors, posts };
}

async function drawer(page) {
  await page.locator('#studioNavMenu').click();
  await page.locator('#studioMenuDialog').waitFor({ state: 'visible' });
  assert.equal(await page.locator('#studioNavMenu').getAttribute('aria-expanded'), 'true');
}

async function menuGeometry(page, viewport) {
  const geometry = await page.evaluate(() => {
    const dialog = document.getElementById('studioMenuDialog');
    const rect = dialog.getBoundingClientRect();
    return {
      left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom,
      overflow: document.documentElement.scrollWidth > innerWidth + 1,
      controls: [...dialog.querySelectorAll('button')]
        .filter(element => element.getClientRects().length > 0)
        .map(element => ({ id: element.id, height: element.getBoundingClientRect().height,
          width: element.getBoundingClientRect().width, font: parseFloat(getComputedStyle(element).fontSize) })),
    };
  });
  assert.ok(geometry.left >= -1 && geometry.right <= viewport.width + 1, 'drawer fits the horizontal viewport');
  assert.ok(geometry.top >= -1 && geometry.bottom <= viewport.height + 1, 'drawer fits the visible height and scrolls within it');
  assert.equal(geometry.overflow, false, 'the menu creates no horizontal overflow');
  for (const control of geometry.controls) {
    assert.ok(control.height >= 44 && control.width >= 44, `${control.id} remains a complete touch target`);
    assert.ok(control.font >= 16, `${control.id} keeps readable menu text`);
  }
}

async function shellJourney(browser, base, viewport) {
  const { context, page, errors, posts } = await open(browser, base, viewport);
  const accessibility = await context.newCDPSession(page);
  try {
    // Parents can find session access before character selection. This must not
    // reveal a play-first shortcut or imply that opening a menu grants access.
    await page.locator('#studioWelcome').waitFor({ state: 'visible' });
    assert.equal(await page.locator('#studioNavHome').isVisible(), false);
    assert.equal(await page.locator('#studioNavCreate').isVisible(), false);
    assert.equal(await page.locator('#profile-choices').isVisible(), false, 'other explorers are hidden by default');
    assert.equal(await page.locator('#learningProfileSummary').count(), 0, 'the header does not duplicate parent learning settings');
    const name = await page.locator('#studioProfileSummary .studio-profile-name').evaluate(node => ({text: node.textContent, clipped: node.scrollWidth > node.clientWidth + 1, font: parseFloat(getComputedStyle(node).fontSize)}));
    assert.equal(name.text, 'Explorer 1'); assert.equal(name.clipped, false, 'the active name is readable instead of an ellipsis'); assert.ok(name.font >= 18);
    await page.locator('#studioProfileMenu > summary').focus();
    await page.keyboard.press('Enter');
    const choices = await page.locator('#studioProfileMenu .profile-choices').boundingBox();
    assert.ok(choices && choices.x >= 0 && choices.x + choices.width <= viewport.width + 1,
      'first-visit profile choices remain inside the viewport beside Menu');
    assert.doesNotMatch(await page.locator('#profile-choices').innerText(), /Grade|Gentle|learning level/, 'the chooser contains explorers, not parent learning controls');
    if (viewport.width === 390) await page.screenshot({path: 'test-results/explorer-switch-phone.png', fullPage: false});
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#studioProfileMenu').evaluate(node => node.open), false);
    assert.equal(await page.evaluate(() => document.activeElement.id), 'studioProfileSummary', 'Escape closes profiles and restores the current explorer');
    await drawer(page);
    assert.equal(await page.locator('#studioMenuParentSession').isVisible(), true);
    assert.equal(await page.locator('#studioMenuParent').isVisible(), true);
    assert.equal(await page.locator('#studioMenuCreate').isVisible(), false);
    await menuGeometry(page, viewport);
    await page.keyboard.press('Escape');
    await page.locator('#studioMenuDialog').waitFor({ state: 'hidden' });
    assert.equal(await page.evaluate(() => document.activeElement.id), 'studioNavMenu', 'Escape returns focus to Menu');
    assert.equal(await page.locator('#studioNavMenu').getAttribute('aria-expanded'), 'false');
    await exploreWelcome(page);
    await assertSurfaceAccess(accessibility, page, 'My Games');
    await assertLibraryReading(page);

    const primary = page.locator('.studio-shell-navigation > button');
    assert.deepEqual(await primary.evaluateAll(buttons => buttons.filter(button => button.getClientRects().length).map(button => button.id)),
      ['studioNavHome', 'studioNavCreate', 'studioNavMenu'], 'only three primary navigation controls are shown');
    for (const id of SECONDARY) {
      assert.equal(await page.locator('#' + id).count(), 1, `${id} retains a single authoritative control`);
      assert.equal(await page.locator('#' + id).isVisible(), false, `${id} is out of the crowded header`);
    }
    if (viewport.width <= 760) {
      const bounds = await page.locator('.studio-shell-navigation').boundingBox();
      assert.ok(bounds && bounds.y + bounds.height <= viewport.height + 1 && bounds.y > viewport.height - 100,
        'ordinary phone screens keep the three navigation actions in the bottom dock');
    }
    await page.locator('#studioProfileMenu summary').click();
    assert.equal(await page.locator('#studioProfileMenu').evaluate(element => element.open), true,
      'the compact navigation never obstructs the profile control');
    await page.mouse.click(2, viewport.height / 2);
    assert.equal(await page.locator('#studioProfileMenu').evaluate(node => node.open), false, 'tapping away dismisses the explorer menu');
    await page.screenshot({path: `test-results/current-explorer-${viewport.width}.png`, fullPage: false});

    await drawer(page);
    for (const id of SECONDARY) assert.equal(await page.locator('#' + id).isVisible(), ['studioNavNotifications','studioNavScenes','studioNavJourney','studioNavPowers'].includes(id), `${id} follows consolidated navigation`);
    assert.equal(await page.locator('#studioMenuArt').isVisible(), true);
    assert.equal(await page.locator('#studioJourneyHelp').isVisible(), true);
    assert.equal(await page.locator('#studioMenuConcern').isVisible(), true);
    assert.equal(await page.locator('#jemsRewardsWidget').isVisible(), false,'gems belong inside My Journey');
    await menuGeometry(page, viewport);
    // Native modal focus stays inside the menu in both directions.
    await page.locator('#studioMenuClose').focus();
    await page.keyboard.press('Shift+Tab');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'studioMenuConcern');
    await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'studioMenuClose');
    await page.keyboard.press('Escape');
    await drawer(page);
    await page.screenshot({ path: `test-results/navigation-menu-${viewport.width}.png`, fullPage: false });

    for (const [id, target] of [
      ['studioNavNotifications', '#studioNotifications'],
      ['studioNavJourney', '#page-jems-journey'],
      ['studioNavRewards', '#page-jems-rewards'],
      ['studioNavPals', '#page-jems-pals'],
      ['studioNavPowers', '#page-lab'],
      ['studioNavScenes', '#page-creation'],
      ['studioMenuArt', '#page-art-studio'],
      ['studioNavProblemSolving', '#page-problem-solving'],
    ]) {
      await navigate(page, '#' + id);
      await page.locator(target).waitFor({ state: 'visible' });
      await assertSurfaceAccess(accessibility, page, target);
      if (id === 'studioNavJourney') await assertLabelSize(page, '#jemsJourneyCreate');
      if (id === 'studioNavPowers') await assertLabelSize(page, '.practice-activity .learning-subject-switch button');
      if (id === 'studioNavRewards') await assertLabelSize(page, '.jems-rewards-maker-state, .jems-rewards-maker-next, .jems-rewards-milestone-state, #jemsRewardsExplanationTitle');
      if (id === 'studioMenuArt') {
        assert.match(await page.locator('#artHome').innerText(), /scene/i, 'My Art retains its contextual return');
        await assertDrawingAccess(accessibility, page);
      }
      assert.equal(await page.locator('#studioMenuDialog').isVisible(), false, `${id} closes the menu before navigating`);
      if (id.startsWith('studioNav')) {
        assert.equal(await page.locator('#' + id).getAttribute('aria-current'), 'page', `${id} retains current-route semantics`);
        assert.equal(await page.locator('#studioNavMenu').getAttribute('data-current-destination'), ({studioNavPals:'studioNavJourney',studioNavRewards:'studioNavJourney',studioNavProblemSolving:'studioNavScenes'})[id]||id);
      }
    }
    await navigate(page, '#studioMenuParent');
    await page.locator('#page-parent').waitFor({ state: 'visible' });
    await assertSurfaceAccess(accessibility, page, 'Parent gate');
    await navigate(page, '#studioNavHome');
    await page.locator('[data-starter="factory"]').click();
    await page.waitForFunction(() => window.FG.runtime.snapshot()?.config.orderSize === 2);
    assert.equal(await page.locator('.site-header').isVisible(), false, 'active play replaces duplicate global navigation');
    assert.equal(await page.locator('#studioHome').isVisible(), true, 'the game retains a visible My Games exit');
    await openProfiles(page);
    assert.equal(await page.locator('#studioProfileMenu').evaluate(element => !!element.closest('#studioMore')), true,
      'the original profile picker remains available inside More');
    await page.locator('#studioProfileMenu > summary').click();
    await page.locator('#studioMore > summary').click();
    await navigate(page, '#studioNavHome');
    assert.equal(await page.locator('.site-header').isVisible(), true, 'leaving play restores the ordinary header');
    assert.equal(await page.locator('#studioProfileMenu').evaluate(element => !!element.closest('.site-header')), true,
      'leaving play restores the same profile picker to the header');
    assert.deepEqual(errors, [], 'no runtime errors while navigating real pages');
    assert.deepEqual(posts, [], 'navigation and choosing a character never submit a build');
    console.log(`PASS compact navigation ${viewport.width}px: parent entry before onboarding, three primary controls, named controls across destinations, child label sizes and contrast, drawing keyboard and touch controls, game-safe placement`);
  } catch (error) {
    await page.screenshot({ path: `test-results/navigation-shell-${viewport.width}-failure.png`, fullPage: false, timeout: 5000 }).catch(() => {});
    throw error;
  } finally { await context.close(); }
}

async function unavailableWriter(browser,base){
  const context=await browser.newContext();
  try{
    await context.addInitScript(()=>Object.defineProperty(navigator,'locks',{value:undefined,configurable:true}));
    const page=await context.newPage();await page.goto(base);
    const notice=page.getByRole('dialog',{name:'One Jems tab at a time'});
    const help=notice.locator('summary');
    await help.waitFor();await help.focus();await page.keyboard.press('Enter');
    assert.equal(await notice.getByText(/Use the browser and device/).isVisible(),true);
    assert.equal(await notice.getByRole('button',{name:'Try this tab'}).count(),0);
    assert.equal(await page.locator('#app').evaluate(node=>node.inert),true);
    console.log('PASS unsupported safe saving exposes keyboard help while the workshop stays inert');
  }finally{await context.close();}
}

async function retainedArcadeHistory(browser,base){
  const context=await browser.newContext();
  try{
    const page=await context.newPage();await page.goto(base+'?arcade=1');
    await page.waitForFunction(()=>history.state?.jemsPage?.page==='home');
    await page.locator('.nav[data-page="feedback"]').first().click();
    await page.locator('#newLiveGame').click();
    await page.locator('#livePlay').click();
    const game=page.locator('#page-game');
    await game.waitFor({state:'visible'});
    const version=await page.locator('#playedVersion').innerText();
    await page.goBack();await page.locator('#page-feedback').waitFor({state:'visible'});
    await page.goForward();await game.waitFor({state:'visible'});
    assert.equal(await page.locator('#playedVersion').innerText(),version);
    await page.reload();await game.waitFor({state:'visible'});
    assert.equal(await page.locator('#playedVersion').innerText(),version);
    console.log('PASS retained Arcade reopens an owned saved version on Forward and reload');
  }finally{await context.close();}
}

async function historyJourney(browser,base) {
  const initial=base+'?source=history-fixture#saved-work';
  const {context,page,errors,posts}=await open(browser,initial,{width:390,height:844});
  try {
    await exploreWelcome(page,{firstVisit:true});
    assert.equal(page.url(),initial,'the first history entry preserves the query and existing fragment');
    await navigate(page,'#studioNavJourney');
    await page.locator('#page-jems-journey').waitFor({state:'visible'});
    const journey=page.url();
    await navigate(page,'#studioMenuArt');
    await page.locator('#page-art-studio').waitFor({state:'visible'});
    const art=page.url();
    for(const address of [journey,art]){
      const url=new URL(address);
      assert.match(url.hash,/^#jems-view-[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/);
      url.hash='saved-work';assert.equal(url.href,initial,'routing leaves the original path and query intact');
    }
    assert.notEqual(journey,art,'each browser entry gets its own URL');
    await page.goBack();
    await page.locator('#page-jems-journey').waitFor({state:'visible'});
    assert.equal(page.url(),journey);
    await page.goBack();
    await page.locator('#page-studio-library').waitFor({state:'visible'});
    assert.equal(page.url(),initial,'Back restores the original anchor');
    await page.goForward();
    await page.locator('#page-jems-journey').waitFor({state:'visible'});
    await page.goForward();
    await page.locator('#page-art-studio').waitFor({state:'visible'});
    assert.equal(page.url(),art);
    await page.reload();
    await page.locator('#page-art-studio').waitFor({state:'visible'});
    assert.equal(page.url(),art);
    await page.goBack();
    await page.locator('#page-jems-journey').waitFor({state:'visible'});
    await navigate(page,'#studioMenuParent');
    await page.locator('#parentAccessGate').waitFor({state:'visible'});
    await page.goBack();
    await page.locator('#page-jems-journey').waitFor({state:'visible'});
    await page.goForward();
    await page.locator('#parentAccessGate').waitFor({state:'visible'});
    assert.equal(await page.locator('#familyControls').isVisible(),false);
    const parentUrl=page.url();
    await openProfiles(page);
    await page.locator('#profile-choices .profile-choice').nth(1).click();
    await page.waitForFunction(()=>history.state.jemsPage.owner==='player2');
    await page.goBack();
    await page.waitForFunction(()=>history.state.jemsPage.owner==='player2'&&history.state.jemsPage.page==='page-studio-library');
    assert.equal(page.url(),parentUrl);
    assert.equal(await page.locator('#page-parent').isVisible(),false,'an old explorer entry reopens the current explorer’s Home');

    const copied=await browser.newContext();
    try{
      const other=await copied.newPage();
      // The clock suppresses Performance Navigation Timing entries. A fresh
      // document still has no authority to reopen another tab's private view.
      await other.clock.install();await other.goto(parentUrl);
      await other.waitForFunction(()=>history.state?.jemsPage?.page==='page-studio-library');
      assert.equal(await other.locator('#page-parent').isVisible(),false,'a pasted private view marker grants no parent access');
      const direct=new URL(parentUrl);direct.searchParams.set('art','1');
      await other.goto(direct.href);await other.locator('#page-art-studio').waitFor({state:'visible'});
      assert.equal(other.url(),direct.href,'the explicit My Art query remains the initial entry even with a stale marker');
      // Reload at the first native traversal event, before hashchange. The
      // ordinary entry query still points at Art, so it cannot satisfy this check.
      await other.evaluate(()=>addEventListener('popstate',()=>location.reload(),{once:true,capture:true}));
      const documentResponse=other.waitForResponse(response=>response.request().isNavigationRequest()&&response.frame()===other.mainFrame());
      await navigate(other,'#studioNavJourney');
      assert.ok((await documentResponse).ok());
      await other.waitForFunction(()=>window.navigation?.activation?.navigationType==='reload'&&document.readyState==='complete');
      await other.locator('#page-jems-journey').waitFor({state:'visible'});
      assert.equal(await other.evaluate(()=>history.state?.jemsPage?.page),'page-jems-journey');
    }finally{await copied.close();}
    assert.deepEqual(errors,[]);assert.deepEqual(posts,[]);
    console.log('PASS browser Back, Forward and reload preserve guarded destinations, original anchors and current owners; copied fragments reopen the ordinary entrance');
  } finally {await context.close();}
}

async function saveGuardJourney(browser, base) {
  const { context, page, errors, posts } = await open(browser, base, { width: 390, height: 844 });
  try {
    await exploreWelcome(page);
    await navigate(page, '#studioNavCreate');
    await page.fill('#studioPrompt', 'Fixture: a little leaf boat game.');
    await page.waitForFunction(() => window.FG.studio.exportNotebook().sessions.some(session => session.draft === 'Fixture: a little leaf boat game.'));
    const workUrl=page.url();
    await navigate(page,'#studioNavJourney');
    await page.locator('#page-jems-journey').waitFor({state:'visible'});
    await page.goBack();
    await page.locator('#studioPrompt').waitFor({state:'visible'});
    assert.equal(page.url(),workUrl);
    await page.evaluate(key => {
      window.navigationShellSetItem = Storage.prototype.setItem;
      Storage.prototype.setItem = function(name, value) {
        if (this === localStorage && name === key) throw new DOMException('Fixture storage fault', 'QuotaExceededError');
        return window.navigationShellSetItem.call(this, name, value);
      };
    }, NOTEBOOK);
    const draft = 'Fixture: keep these new words when navigation cannot save.';
    await page.fill('#studioPrompt', draft);
    await page.waitForFunction(() => document.getElementById('studioDraftStatus').textContent.includes('Could not save'));
    for(const direction of ['goBack','goForward']){
      await page.evaluate(()=>{
        window.navigationShellTraversal=[];
        function observed(){window.navigationShellTraversal.push(location.href);if(window.navigationShellTraversal.length===2)removeEventListener('popstate',observed);}
        addEventListener('popstate',observed);
      });
      await page[direction]();
      await page.waitForFunction(()=>window.navigationShellTraversal.length===2);
      const [refused,restored]=await page.evaluate(()=>window.navigationShellTraversal);
      assert.notEqual(refused,workUrl);assert.equal(restored,workUrl);
      assert.equal(await page.inputValue('#studioPrompt'),draft,'a refused browser traversal preserves the exact current words');
    }
    await openProfiles(page);
    await page.locator('#profile-choices .profile-choice').nth(1).click();
    assert.equal(await page.evaluate(() => FG.store.current().id), 'player1', 'switching explorer obeys the same unsaved-work guard');
    assert.equal(await page.locator('#studioProfileMenu').evaluate(node => node.open), false, 'a refused switch still closes the chooser');
    await navigate(page, '#studioNavJourney');
    assert.equal(await page.locator('#page-studio').isVisible(), true, 'the drawer route obeys the existing save guard');
    assert.equal(await page.inputValue('#studioPrompt'), draft, 'an unsuccessful route retains the exact unsaved words');
    assert.equal(await page.locator('#page-jems-journey').isVisible(), false);
    const recovery = page.locator('#studioDraftRecovery');
    await recovery.waitFor({state: 'visible'});
    // A previously rendered experiments shelf can still be mounted but hidden.
    // Its text is not part of this project's private recovery download.
    await page.evaluate(() => {
      const card = document.createElement('article'), note = document.createElement('textarea');
      card.className = 'experiment-card'; card.dataset.owner = 'player2'; card.dataset.project = 'other-project';
      card.hidden = true; note.value = 'Another explorer’s private test note.';
      card.append(note); document.getElementById('page-studio').append(card);
    });
    const downloadEvent = page.waitForEvent('download');
    await recovery.getByRole('button', {name: 'Download my words'}).click();
    const download = await downloadEvent;
    const savedText = fs.readFileSync(await download.path(), 'utf8');
    assert.equal(download.suggestedFilename(), 'jems-studio-words.txt');
    assert.ok(!savedText.includes('Another explorer'), 'a stale experiment from another project stays private');
    assert.ok(savedText.includes(draft), 'the device download contains the exact current words under quota failure');
    page.once('dialog', dialog => dialog.dismiss());
    await recovery.getByRole('button', {name: 'Leave for My Games'}).click();
    assert.equal(await page.inputValue('#studioPrompt'), draft, 'canceling leave retains the editable words');
    await recovery.getByRole('button', {name: 'Try saving again'}).click();
    assert.equal(await recovery.isVisible(), true, 'a second failure keeps the recovery actions usable');
    await page.evaluate(() => { Storage.prototype.setItem = window.navigationShellSetItem; });
    await navigate(page, '#studioNavJourney');
    await page.locator('#page-jems-journey').waitFor({ state: 'visible' });
    assert.ok(await page.evaluate(text => window.FG.studio.exportNotebook().sessions.some(session => session.draft === text), draft),
      'retrying the guarded navigation saves the draft');
    const saved = await page.evaluate(text => window.FG.studio.exportNotebook().sessions.find(s => s.draft === text), draft);
    await page.evaluate(id => window.FG.studio.open(id), saved.id);
    await page.locator('#studioPrompt').waitFor({state:'visible'});
    await page.evaluate(key => {
      Storage.prototype.setItem = function(name, value) {
        if (this === localStorage && name === key) throw new DOMException('Persistent notebook fault', 'QuotaExceededError');
        return window.navigationShellSetItem.call(this, name, value);
      };
    }, NOTEBOOK);
    await page.fill('#studioPrompt', 'A separate unsaved thought.');
    await recovery.waitFor({state:'visible'});
    page.once('dialog', dialog => dialog.accept());
    await recovery.getByRole('button', {name: 'Leave for My Games'}).click();
    await page.locator('#page-studio-library').waitFor({state:'visible'});
    assert.equal(await page.evaluate(id => window.FG.studio.exportNotebook().sessions.find(s => s.id === id).draft, saved.id),
      draft, 'leaving after persistent failure preserves the previous durable version');
    assert.deepEqual(errors, []); assert.deepEqual(posts, []);
    console.log('PASS failed draft save blocks Back, Forward and drawer navigation, restores the original entry and preserves the exact draft');
  } finally { await context.close(); }
}

(async () => {
  const server = start(process.env.TEST_BUILD_DIR || 'dist'); let browser;
  fs.mkdirSync('test-results', { recursive: true });
  try {
    browser = await chromium.launch({
      executablePath: process.env.CHROMIUM_PATH || (!process.env.CI && fs.existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
      headless: true, args: ['--no-sandbox'],
    });
    const base = `http://127.0.0.1:${server.address().port}/arcade/`;
    await retainedArcadeHistory(browser,base);
    await unavailableWriter(browser,base);
    await historyJourney(browser, base);
    for (const viewport of [{ width: 1280, height: 900 }, { width: 768, height: 1024 }, { width: 390, height: 844 }, { width: 320, height: 740 }]) {
      await shellJourney(browser, base, viewport);
    }
    await saveGuardJourney(browser, base);
  } finally { await browser?.close(); server.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
