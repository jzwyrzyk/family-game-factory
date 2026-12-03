/* Built application acceptance for the explicitly selected storage-preview. */
const assert=require('node:assert/strict'),fs=require('node:fs'),{build}=require('esbuild'),{chromium,webkit}=require('playwright');
const {start}=require('./browser-server.cjs');
const assertionTimeout=30_000;
async function boundedDiagnostic(read) {
  let timer;
  try{return await Promise.race([read(),new Promise(resolve=>{timer=setTimeout(()=>resolve({unavailable:'diagnostic deadline'}),2_000);})]);}
  catch{return {unavailable:'document unavailable'};}
  finally{clearTimeout(timer);}
}

// Receipts contain only this fixture's phase and structural state, never saved
// artwork, localStorage, request bodies, cookies or authentication material.
function phaseRecorder(page,layout,browserName,failures) {
  const phases=[],output='test-results/storage-native-ui';fs.mkdirSync(output,{recursive:true});
  const save=()=>fs.writeFileSync(`${output}/${browserName}-${layout}.json`,JSON.stringify({suite:'storage-native-ui',browser:browserName,layout,phases},null,2)+'\n');
  return async(name,run)=>{
    const receipt={phase:name,status:'started',startedAt:new Date().toISOString()};phases.push(receipt);save();
    console.log('STORAGE_NATIVE_PHASE '+JSON.stringify({browser:browserName,layout,...receipt}));
    const started=Date.now();let timer;
    try{
      // evaluate() has no Playwright assertion timeout. Bound complete fixture
      // phases too, so a stalled storage promise cannot consume the whole job.
      const result=await Promise.race([run(),new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('Native storage phase deadline: '+name)),assertionTimeout);})]);
      receipt.status='passed';return result;
    }catch(error){
      receipt.status='failed';receipt.error=error.message;receipt.failures={...failures};
      receipt.state=await boundedDiagnostic(()=>page.evaluate(async()=>({
        navigation:performance.getEntriesByType('navigation')[0]?.type,
        writerNotice:!!document.getElementById('jemsWriterNotice'),startupRecovery:!!document.getElementById('jemsStartupRecovery'),
        factoryReady:!!window.FG?.factory,builderReady:!!window.FG?.builder,
        indexedStoragePreview:window.FG?.factory?.indexedStoragePreview===true,
        workerControlsPage:!!navigator.serviceWorker?.controller,
        locks:typeof navigator.locks?.query==='function'?await navigator.locks.query():null
      })));
      throw error;
    }finally{
      clearTimeout(timer);receipt.durationMs=Date.now()-started;save();
      console.log('STORAGE_NATIVE_PHASE '+JSON.stringify({browser:browserName,layout,...receipt}));
    }
  };
}
// A child can start a press as soon as the new game is painted. Capture the
// button's actual visible position, then keep that point through a held press.
async function observeReturnTarget(page) {
  await page.evaluate(() => {
    window.firstPaintReturnTarget = null;
    window.addEventListener('factory-game', () => {
      requestAnimationFrame(() => {
        const button = document.getElementById('returnLive');
        let bounds = button.getBoundingClientRect();
        if (bounds.top < 0 || bounds.bottom > innerHeight) {
          button.scrollIntoView({block:'center', behavior:'instant'});
          bounds = button.getBoundingClientRect();
        }
        const x = bounds.left + bounds.width / 2, y = bounds.top + bounds.height / 2;
        window.firstPaintReturnTarget = {x, y, hit:document.elementFromPoint(x, y)?.closest('button')?.id, scrollY};
      });
    }, {once:true});
  });
}
async function pressReturnTarget(page) {
  const captured = await page.waitForFunction(() => window.firstPaintReturnTarget);
  const point = await captured.jsonValue();
  await captured.dispose();
  assert.equal(point.hit, 'returnLive', 'the return control is visible under the initial pointer');
  await page.mouse.move(point.x, point.y);
  await page.mouse.down();
  const releasedOn = await page.evaluate(async ({x, y}) => {
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const button = document.getElementById('returnLive');
    return {hit:document.elementFromPoint(x, y)?.closest('button')?.id, scrollY, buttonTop:button.getBoundingClientRect().top};
  }, point);
  await page.mouse.up();
  assert.equal(releasedOn.hit, 'returnLive', 'the return control stays under the held pointer: '+JSON.stringify({point,releasedOn}));
}

// A reload can see the departing document's writer lock. Exercise the same
// explicit recovery a player sees, only after the real origin lock is free.
async function waitForNativeReload(page, failures, deadline=Date.now()+30_000) {
  const remaining=()=>{const ms=deadline-Date.now();assert.ok(ms>0,'Native reload deadline elapsed');return ms;};
  try {
    await page.waitForFunction(()=>!!(window.FG?.factory&&window.FG?.builder)||
      !!document.getElementById('jemsWriterNotice')||!!document.getElementById('jemsStartupRecovery'),
      undefined,{timeout:remaining()});
    if(await page.evaluate(()=>!!(window.FG?.factory&&window.FG?.builder)))return;
    assert.equal(await page.evaluate(()=>performance.getEntriesByType('navigation')[0]?.type),'reload');
    assert.equal(page.context().pages().length,1,'Another tab is still present');
    const retry=page.getByRole('dialog',{name:'One Jems tab at a time'}).getByRole('button',{name:'Try this tab'});
    assert.ok(await retry.isVisible()&&await retry.isEnabled(),'Single-writer recovery is unavailable');
    const free=await page.evaluate(async()=>typeof navigator.locks?.query==='function'&&
      !(await navigator.locks.query()).held.some(lock=>lock.name==='jems-source-writer-v1'));
    assert.ok(free,'The source writer is still held');
    await Promise.all([page.waitForEvent('domcontentloaded',{timeout:remaining()}),retry.click({timeout:remaining()})]);
    await page.waitForFunction(()=>!!(window.FG?.factory&&window.FG?.builder),undefined,{timeout:remaining()});
  } catch (error) {
    const state=await page.evaluate(()=>({
      navigation:performance.getEntriesByType('navigation')[0]?.type,
      writerNotice:!!document.getElementById('jemsWriterNotice'),recovery:!!document.getElementById('jemsStartupRecovery'),
      factoryPanel:!!document.getElementById('liveFactory'),factoryReady:!!window.FG?.factory,
      builderPanel:!!document.getElementById('builderPanel'),builderReady:!!window.FG?.builder,
      workerControlsPage:!!navigator.serviceWorker?.controller,
      configLoaded:performance.getEntriesByType('resource').some(r=>new URL(r.name).pathname.endsWith('/factory-config.json'))
    })).catch(()=>({documentUnavailable:true}));
    throw new Error('Native reload readiness '+JSON.stringify({...state,...failures}),{cause:error});
  }
}

async function exerciseWriterRecovery(page,failures){
  const holder=await page.context().newPage();
  const url=new URL('/native-writer-fixture',page.url()).href;
  await holder.route(url,route=>route.fulfill({status:200,contentType:'text/html',body:'<!doctype html><title>Writer fixture</title>'}));
  try{
    await holder.goto(url);
    // A second real document queues behind the current application. Once it
    // holds the lock during reload, the app must stay blocked exactly as usual.
    await holder.evaluate(()=>{
      void navigator.locks.request('jems-source-writer-v1',async()=>{
        await new Promise(resolve=>{window.releaseFixtureWriter=resolve;});
      });
    });
    await holder.waitForFunction(async()=>(await navigator.locks.query()).pending.some(l=>l.name==='jems-source-writer-v1'));
    await page.bringToFront();
    await page.reload();
    const deadline=Date.now()+30_000;
    await page.getByRole('dialog',{name:'One Jems tab at a time'}).waitFor({timeout:deadline-Date.now()});
    assert.equal(await page.evaluate(()=>!!(window.FG?.factory||window.FG?.builder)),false);
    assert.equal(await holder.evaluate(()=>typeof window.releaseFixtureWriter),'function');
    await assert.rejects(waitForNativeReload(page,failures,deadline),error=>error.cause?.message.includes('Another tab is still present'));
    await holder.evaluate(()=>window.releaseFixtureWriter());
    await holder.close();
    await waitForNativeReload(page,failures,deadline);
    assert.equal(await page.evaluate(async()=>(await navigator.locks.query()).held.filter(l=>l.name==='jems-source-writer-v1').length),1);
  }finally{if(!holder.isClosed())await holder.close();}
}

// Hold publication after the real storage read. The read still uses IndexedDB
// and the exact project values, versions and cursor supplied by the application.
async function holdGamePage(page,firstPage){
  await page.evaluate(first=>{
    const indexed=FG.factory.privateCopyStore(),original=indexed.page;
    window.gameReadHeld=false;
    indexed.page=async function(after,...rest){
      const result=await original.call(this,after,...rest);
      if((after==null)===first&&!window.gameReadHeld){
        indexed.page=original;
        await new Promise(resolve=>{window.releaseGamePage=resolve;window.gameReadHeld=true;});
      }
      return result;
    };
  },firstPage);
}

async function paginateCollection(page,keyboard){
  const library=page.locator('#savedRemixes'),cards=library.locator('button:not(#liveMoreGames)');
  const more=library.getByRole('button',{name:'Show more games'});
  await holdGamePage(page,true);
  await page.getByRole('navigation').getByRole('button',{name:'My Creations',exact:true}).click();
  await page.waitForFunction(()=>window.gameReadHeld);
  try{
    assert.equal(await more.isVisible(),false,'Previous collection cannot accept pagination during refresh');
  }finally{await page.evaluate(()=>window.releaseGamePage());}
  await more.waitFor({state:'visible'});
  const first=await cards.allTextContents();
  assert.equal(first.length,24);
  await holdGamePage(page,false);
  if(keyboard){await more.focus();await more.press('Enter');}
  else await more.click();
  await page.waitForFunction(()=>window.gameReadHeld);
  try{
    assert.equal(await more.getAttribute('aria-disabled'),'true');
    assert.equal(await cards.count(),24);
    if(keyboard)await page.keyboard.press('Space');
  }finally{await page.evaluate(()=>window.releaseGamePage());}
  await page.waitForFunction(()=>document.querySelectorAll('#savedRemixes button').length===30);
  const all=await cards.allTextContents();
  assert.equal(all.length,30);
  assert.equal(new Set(all).size,30);
  assert.deepEqual(all.slice(0,24),first);
  if(keyboard)assert.ok(await cards.nth(24).evaluate(button=>document.activeElement===button),'Keyboard lands on the first newly loaded game');
}

(async()=>{
 const directory=process.env.STUDIO_BUILD_DIR||'test-results/storage-preview';if(!fs.existsSync(directory+'/index.html'))throw Error('Build with vite build --mode storage-preview --outDir test-results/storage-preview first.');
 const fixture=await build({stdin:{contents:`export * from './src/factory/workspace';export * from './src/runtime/manifests';`,resolveDir:process.cwd()},bundle:true,write:false,format:'iife',globalName:'nativeFixture',platform:'browser'});
 const server=start(directory);await new Promise(resolve=>server.listening?resolve():server.once('listening',resolve));let browser,engine;
 engine=process.env.STORAGE_BROWSER==='webkit'?webkit:chromium;
 const lifecycle=phaseRecorder(null,'suite',engine===webkit?'webkit':'chromium',{});
 try{browser=await lifecycle('launch browser',()=>engine.launch({...(engine===chromium?{executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']}:{}),headless:true}));
  for(const [name,viewport]of [['desktop',{width:1280,height:900}],['tablet',{width:820,height:1180}]]){
   const context=await lifecycle('open '+name+' context',()=>browser.newContext({viewport}));context.setDefaultTimeout(assertionTimeout);context.setDefaultNavigationTimeout(assertionTimeout);
   const page=await lifecycle('open '+name+' page',()=>context.newPage()),errors=[];const failures={pageErrors:0,failedRequests:0,failedConfig:0};page.on('pageerror',error=>{errors.push(error.message);failures.pageErrors++;});page.on('requestfailed',request=>{failures.failedRequests++;if(new URL(request.url()).pathname.endsWith('/factory-config.json'))failures.failedConfig++;});page.on('dialog',dialog=>dialog.accept());
   const phase=phaseRecorder(page,name,engine===webkit?'webkit':'chromium',failures);
   const seeded=await phase('open and seed legacy originals',async()=>{
   await page.goto(`http://127.0.0.1:${server.address().port}/arcade/?arcade=1`);await page.waitForFunction(()=>window.FG?.factory&&window.FG?.builder);await page.addScriptTag({content:fixture.outputFiles[0].text});
   return page.evaluate(()=>{const store=new nativeFixture.RevisionStore(localStorage),owner=FG.store.current().id;let first;
    for(let i=0;i<30;i++){const project=store.create(owner,i===1?'dragon':'buckets','Saved game '+String(i).padStart(2,'0'));if(i===0){first=project;let head=project.headId;for(let j=0;j<125;j++)head=store.commit(project.id,owner,nativeFixture.defaults('buckets'),'Saved edition '+j,'',undefined,head).id;}}
    FG.store.changeProfile({rate:1});FG.store.current().mathWindow=[Date.now()];FG.store.save();return {first:first.id,raw:localStorage.getItem(nativeFixture.WORKSPACE_KEY)};
   });
   });
   await phase('reload legacy originals',async()=>{await page.reload();await waitForNativeReload(page,failures);});
   if(name==='tablet')await phase('exercise held writer recovery',()=>exerciseWriterRecovery(page,failures));
   await phase('prepare indexed authority',async()=>{
   assert.equal(await page.evaluate(()=>FG.factory.indexedStoragePreview),true);await page.evaluate(()=>FG.factory.prepareIndexedWorkspace());
   });
   await phase('paginate collection',()=>paginateCollection(page,name==='tablet'));
   await phase('play retained game',async()=>{
   await page.getByRole('button',{name:'Saved game 29',exact:true}).click();await page.locator('#livePlay').click();await page.waitForFunction(()=>FG.runtime.snapshot()?.config?.bucketCount===3);await page.locator('#returnLive').click();
   });
   // Choose the long retained history, including versions outside the first page.
   await phase('read all retained versions',async()=>{
   await page.getByRole('navigation').getByRole('button',{name:'My Creations',exact:true}).click();if(!await page.getByRole('button',{name:'Saved game 00',exact:true}).count())await page.locator('#liveMoreGames').click();await page.getByRole('button',{name:'Saved game 00',exact:true}).click();await page.waitForFunction(()=>document.getElementById('liveName').textContent==='Saved game 00'&&document.querySelectorAll('#compareVersion option').length>=24&&document.getElementById('liveEditor').getAttribute('aria-busy')!=='true');
   await page.locator('#versionTools').evaluate(element=>element.open=true);while(await page.locator('#liveMoreVersions').isVisible()){const count=await page.locator('#compareVersion option').count();await page.locator('#liveMoreVersions').click();await page.waitForFunction(count=>document.getElementById('liveMoreVersions').hidden||document.querySelectorAll('#compareVersion option').length>count,count);}assert.equal(await page.locator('#compareVersion option').count(),126);
   });
   await phase('edit and Keep exact mechanics',async()=>{
   await observeReturnTarget(page);
   await page.fill('#livePrompt','Give me four buckets');await page.locator('#livePromptForm button[type=submit]').click();await page.waitForFunction(()=>FG.runtime.snapshot()?.config?.bucketCount===4);
   await pressReturnTarget(page);
   await page.locator('#page-feedback:not(.hidden) #liveKeep').waitFor({state:'visible'});
   await page.locator('#liveKeep').click();await page.waitForFunction(()=>document.getElementById('liveStatus').textContent.includes('pinned'));
   });
   await phase('fork and preserve legacy originals',async()=>{
   await page.locator('#versionTools').evaluate(element=>element.open=true);await page.fill('#forkName','Recovered indexed copy');await page.locator('#liveForkForm button[type=submit]').click();await page.waitForFunction(()=>document.getElementById('liveStatus').textContent.includes('Saved as a new game'));
   const capture=await page.evaluate(()=>FG.factory.captureWorkspace());assert.equal(capture.projects.length,31);assert.equal(await page.evaluate(()=>localStorage.getItem('family-game-factory-workspace-v2')),seeded.raw,'legacy originals retained exactly');
   });
   await phase('reload and play kept revision',async()=>{
   await page.reload();await waitForNativeReload(page,failures);await page.getByRole('navigation').getByRole('button',{name:'My Creations',exact:true}).click();if(!await page.getByRole('button',{name:'Recovered indexed copy',exact:true}).count())await page.locator('#liveMoreGames').click();await page.getByRole('button',{name:'Recovered indexed copy',exact:true}).click();await page.locator('#livePlay').click();await page.waitForFunction(()=>FG.runtime.snapshot()?.config?.bucketCount===4);assert.deepEqual(errors,[]);
   });
   console.log('PASS '+name+': 30-game pagination, 126 retained versions, exact mechanics, Keep, Fork, reload, preserved legacy originals');
   await phase('close synthetic context',()=>context.close());
  }
 }finally{
  try{if(browser)await lifecycle('close browser',()=>browser.close());}
  finally{await lifecycle('close fixture server',()=>new Promise(resolve=>{server.close(resolve);server.closeAllConnections();}));}
 }
})().catch(error=>{
 console.error(error);process.exitCode=1;
 // A timed-out browser close can leave a driver handle alive. Evidence has
 // already been flushed; failed cleanup must not keep this command running.
 setTimeout(()=>process.exit(1),1_000).unref();
});
