/* Actual storage-preview Creation Studio with retained legacy originals. */
const {runCreationExitChecks}=require('./helpers/creation-exit.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),{build}=require('esbuild'),{chromium,webkit}=require('playwright'),{start}=require('./browser-server.cjs'),{navigate,exploreWelcome}=require('./studio-entry.cjs');
// A prepared library reads many retained revisions before offering its intro.
async function openSceneShelf(page){
 await navigate(page,'#studioNavScenes');
 await page.waitForFunction(()=>document.activeElement?.matches('#creationHeading, #creationIntroduction h2'));
 if(await page.locator('#creationIntroSkip').isVisible()) await page.locator('#creationIntroSkip').click();
 await page.locator('#creationSavedSection').waitFor({state:'visible'});
}
// Hold one real, completed first-page read across the transition out of the intro.
// Its data and transaction remain untouched. The test releases the UI callback.
async function openSceneShelfWithPendingRead(page) {
 await page.evaluate(() => {
  const onSkip = event => {
   if (!event.target.closest('#creationIntroSkip')) return;
   document.removeEventListener('click', onSkip, true);
   const openCursor = IDBObjectStore.prototype.openCursor;
   IDBObjectStore.prototype.openCursor = function(range, ...rest) {
    if (this.name === 'records' && typeof range?.lower === 'string' &&
        range.lower.endsWith('"creation-projects",')) {
     IDBObjectStore.prototype.openCursor = openCursor;
     const transaction = this.transaction;
     transaction.addEventListener('complete', event => {
      event.stopImmediatePropagation();
      window.releaseSceneShelfRead = () => transaction.oncomplete(event);
     }, {once:true});
    }
    return openCursor.call(this, range, ...rest);
   };
  };
  document.addEventListener('click', onSkip, true);
 });
 await Promise.all([
  openSceneShelf(page),
  (async () => {
   await page.waitForFunction(() => typeof window.releaseSceneShelfRead === 'function');
   try {
    assert.equal(await page.locator('#creationMoreScenesPage').isVisible(), false,
      'The previous page must not offer More scenes during a shelf refresh');
   } finally {
    await page.evaluate(() => { window.releaseSceneShelfRead(); delete window.releaseSceneShelfRead; });
   }
  })()
 ]);
}

// Some native keyboard preferences reserve ordinary Tab for text fields.
// Measure the all-controls chord on existing buttons before testing pagination.
async function sceneTraversalKeys(page, controls) {
 for (const [forward, backward] of [['Tab','Shift+Tab'], ['Alt+Tab','Alt+Shift+Tab']]) {
  await controls.nth(0).focus();
  await page.keyboard.press(forward);
  if (await controls.nth(1).evaluate(button => button === document.activeElement)) return {forward, backward};
 }
 throw Error('Cannot traverse the first two native saved scene controls with the keyboard');
}

// Reopening after the copy gives the library 31 scenes. Keyboard pagination
// should keep the first 24 in order and lead directly to the next named scene.
async function readNextPageWithKeyboard(page) {
 const cards = page.locator('#creationSaved [data-scene]');
 const sceneIds = () => cards.evaluateAll(elements => elements.map(element => element.dataset.scene));
 const firstPage = await sceneIds();
 assert.equal(firstPage.length, 24);
 const controls = page.locator('#creationSaved button');
 const {forward, backward} = await sceneTraversalKeys(page, controls);
 const more = page.getByRole('button', {name:'More scenes', exact:true});
 await more.focus();
 await page.keyboard.press('Enter');
 await page.waitForFunction(() => document.querySelectorAll('#creationSaved [data-scene]').length === 31);
 const all = await sceneIds();
 assert.deepEqual(all.slice(0, firstPage.length), firstPage);
 assert.equal(new Set(all).size, 31);
 assert.equal(await more.count(), 0);
 const firstNew = cards.nth(firstPage.length);
 assert.ok(await firstNew.evaluate(card => card === document.activeElement),
   'Keyboard pagination must place focus on the first newly loaded scene');
 const firstNewIndex = await firstNew.evaluate(card => [...card.closest('#creationSaved').querySelectorAll('button')].indexOf(card));
 for (const [key, index] of [[forward,firstNewIndex + 1], [backward,firstNewIndex],
                             [backward,firstNewIndex - 1], [forward,firstNewIndex]]) {
  await page.keyboard.press(key);
  assert.ok(await controls.nth(index).evaluate(button => button === document.activeElement),
    'Focus must traverse the saved scene buttons in document order');
 }
 const title = await firstNew.locator('strong').innerText();
 assert.ok(title);
 assert.equal(await firstNew.and(page.getByRole('button', {name:title})).count(), 1);
}

(async()=>{const directory=process.env.STUDIO_BUILD_DIR||'test-results/storage-preview';if(!fs.existsSync(directory+'/index.html'))throw Error('Build storage-preview first.');const fixture=await build({stdin:{contents:`export * from './src/creation/storage';export * from './src/creation/projects';`,resolveDir:process.cwd()},bundle:true,write:false,format:'iife',globalName:'sceneFixture',platform:'browser'});const server=start(directory);await new Promise(resolve=>server.listening?resolve():server.once('listening',resolve));let browser;try{const engine=process.env.STORAGE_BROWSER==='webkit'?webkit:chromium;browser=await engine.launch({headless:true,...(engine===chromium?{executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']}:{})});for(const [layout,viewport]of [['desktop',{width:1360,height:1000}],['tablet',{width:820,height:1180}]]){const context=await browser.newContext({viewport,reducedMotion:'reduce'}),page=await context.newPage(),errors=[];page.on('pageerror',e=>{errors.push(e.message);console.error(e.message);});page.on('dialog',d=>d.accept());await page.goto(`http://127.0.0.1:${server.address().port}/arcade/`);await page.waitForFunction(()=>window.FG?.creation&&window.FG?.studio);await exploreWelcome(page);await page.addScriptTag({content:fixture.outputFiles[0].text});const seeded=await page.evaluate(()=>{const store=new sceneFixture.CreationStore(localStorage),owner=FG.store.current().id;let first;for(let i=0;i<30;i++){const p=store.create(owner,sceneFixture.createStarterProject('dragon','Scene '+String(i).padStart(2,'0')));if(!i){first=p.id;let head=p.headId;for(let n=0;n<50;n++)head=store.save(p.id,owner,store.load(p.id,owner).scene,head).id;}}FG.store.changeProfile({rate:1});FG.store.current().mathWindow=[Date.now()];FG.store.save();return {first,raw:localStorage.getItem(sceneFixture.CREATION_KEY)};});await page.evaluate(()=>FG.creation.prepareIndexedCreation());
 await openSceneShelfWithPendingRead(page);
 const savedScenes = page.locator('#creationSaved [data-scene]');
 assert.equal(await savedScenes.count(), 24);
 await page.locator('#creationMoreScenesPage').click();
 await page.waitForFunction(()=>document.querySelectorAll('#creationSaved [data-scene]').length===30);
 assert.equal(await savedScenes.evaluateAll(cards => new Set(cards.map(card => card.dataset.scene)).size), 30);
 await page.locator(`[data-scene="${seeded.first}"]`).click();await page.locator('#creationWorkspace').waitFor({state:'visible'});await page.locator('#creationTitle').fill('My durable indexed scene');await page.locator('#creationTitle').press('Tab');await page.waitForFunction(()=>document.getElementById('creationSaveState').textContent.includes('Draft saved'));await page.locator('#creationKeep').click();await page.waitForFunction(()=>document.getElementById('creationSaveState').textContent==='Your kept version');await page.locator('#creationMore').evaluate(el=>el.open=true);await page.locator('#creationHistory').click();await page.locator('#creationVersions').waitFor({state:'visible'});await page.waitForFunction(()=>document.querySelectorAll('#creationVersionList button').length>=24);while(await page.locator('#creationMoreVersions').isVisible()){const count=await page.locator('#creationVersionList button').count();await page.locator('#creationMoreVersions').click();await page.waitForFunction(count=>!document.getElementById('creationMoreVersions')||document.querySelectorAll('#creationVersionList button').length>count,count);}assert.equal(await page.locator('#creationVersionList button').count(),52);await page.locator('#creationCloseHistory').click();await page.locator('#creationMore').evaluate(el=>el.open=true);await page.locator('#creationCopy').click();await page.waitForFunction(()=>FG.creation.scene()?.title==='My durable indexed scene copy');const snapshot=await page.evaluate(()=>FG.creation.captureWorkspace());assert.equal(snapshot.projects.length,31);const copied=await page.evaluate(()=>FG.creation.scene().id);assert.equal(await page.evaluate(()=>localStorage.getItem('family-game-factory-creation-v1')),seeded.raw);await page.reload();await page.waitForFunction(()=>window.FG?.creation&&window.FG?.studio);await openSceneShelf(page);await readNextPageWithKeyboard(page);await page.locator(`[data-scene="${copied}"]`).click();await page.waitForFunction(()=>FG.creation.scene()?.title==='My durable indexed scene copy');await page.locator('#creationRun').click();await page.waitForFunction(()=>FG.creation.snapshot()?.status==='running'||FG.creation.snapshot()?.status==='completed');assert.deepEqual(errors,[]);console.log('PASS '+layout+': prepared scene authority, 30 paged scenes, 52 versions, autosave, Keep, copy, reload/play, exact retained legacy bytes');await context.close();}await runCreationExitChecks(browser,`http://127.0.0.1:${server.address().port}/arcade/`,fixture.outputFiles[0].text);}finally{await browser?.close();await new Promise(resolve=>server.close(resolve));}})().catch(e=>{console.error(e);process.exitCode=1;});
