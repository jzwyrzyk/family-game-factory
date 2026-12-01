const {exploreWelcome,navigate}=require('./studio-entry.cjs');
const {chromium}=require('playwright'),assert=require('node:assert/strict');
const {once}=require('node:events');
const fs=require('node:fs'),path=require('node:path');
const vm=require('node:vm');
const {createHash}=require('node:crypto');
// Playwright 1.56 treats a Promise as a truthy poll result, even if it resolves
// false. Start native decode once per image and check its outcome on a later
// synchronous poll, resolving the whole card again after any collection refresh.
function offlineStarterReady({url,owner,observation}) {
 const waiting=reason=>{observation.reason=reason;return false;};
 const visible=node=>node instanceof HTMLElement&&node.getBoundingClientRect().width>0&&node.getBoundingClientRect().height>0
  &&node.checkVisibility({checkOpacity:true,checkVisibilityCSS:true});
 const panel=document.getElementById('page-jems-pals');
 if(!visible(panel))return waiting('collection hidden');
 if(document.getElementById('jemsWriterNotice')||panel.closest('[inert]'))return waiting('collection blocked');
 if(panel.getAttribute('aria-busy')!=='false')return waiting('collection busy');
 if(visible(panel.querySelector('#jemsPalsStatus.is-error')))return waiting('collection error');
 if(panel.dataset.owner!==owner||String(window.FG?.store?.current()?.id)!==owner||window.FG?.pals?.view()?.owner!==owner)
  return waiting('profile changed or unavailable');
 const card=panel.querySelector('.pals-card[data-pal="navi"]');
 if(!visible(card))return waiting('card missing or hidden');
 card.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});
 const starters=panel.querySelectorAll('[data-pals-focus="starter-navi"]'),starter=starters[0];
 if(starters.length!==1||!card.contains(starter)||!(starter instanceof HTMLButtonElement)||!visible(starter)||starter.disabled)
  return waiting('visible starter unavailable');
 const image=card.querySelector('img'),expected=new URL(url,document.baseURI).href;
 if(!(image instanceof HTMLImageElement))return waiting('image missing');
 if(image.src!==expected||image.currentSrc!==expected||!image.complete||image.naturalWidth===0
  ||!visible(image)||image.closest('.pals-portrait')?.dataset.state!=='ready')return waiting('approved pixels unavailable');
 if(observation.decode?.image!==image){
  const decode={image,status:'pending'};observation.decode=decode;
  image.decode().then(()=>{decode.status='ready';},()=>{decode.status='failed';});
 }
 return observation.decode.status==='ready'||waiting(observation.decode.status==='failed'?'native decode failed':'decoding');
}

async function checkOfflineStarter(page,url,owner) {
 const observation=await page.evaluateHandle(()=>({}));
 try{
  const result=await page.waitForFunction(offlineStarterReady,{url,owner,observation},{timeout:30_000});
  assert.equal(await result.jsonValue(),true,'a current visible starter and decoded approved portrait share the same card and profile');
  await result.dispose();
 }catch(error){
  if(error.name==='TimeoutError'){
   const reason=await observation.evaluate(value=>value.reason).catch(()=>'document unavailable');
   error.message+='; offline Navi: '+(reason||'no sample');
  }
  throw error;
 }finally{await observation.dispose();}
}

// A separate synthetic page drives the same poll with a genuinely missing,
// delayed, then replaced portrait. The actual offline journey runs independently.
async function checkOfflineStarterPolling(browser,base,url) {
 const page=await browser.newPage(),releaseResponse=Promise.withResolvers();
 try{
  await page.goto(new URL('build-info.json',base).href);
  await page.setContent('<section id="page-jems-pals" data-owner="fixture" aria-busy="false"><article class="pals-card" data-pal="navi"><span class="pals-portrait" data-state="ready"></span><button data-pals-focus="starter-navi">Choose Navi</button></article></section>');
  await page.evaluate(()=>{window.FG={store:{current:()=>({id:'fixture'})},pals:{view:()=>({owner:'fixture'})}};});
  const observation=await page.evaluateHandle(()=>({}));
  const input={url,owner:'fixture',observation};
  const poll=timeout=>page.waitForFunction(offlineStarterReady,input,{timeout});
  await assert.rejects(poll(200),{name:'TimeoutError'},'a missing portrait must keep polling');
  const asset=new URL(url,base).href;
  await page.route(asset,async route=>{await releaseResponse.promise;await route.continue();});
  const requested=page.waitForRequest(asset);
  await page.evaluate(url=>{
   const image=new Image();image.src=url;document.querySelector('.pals-portrait').append(image);
  },asset);
  await requested;
  await assert.rejects(poll(200),{name:'TimeoutError'},'a pending response cannot prove native pixels');
  releaseResponse.resolve();
  await page.evaluate(async()=>{
   const image=document.querySelector('img');await image.decode();
   const native=image.decode.bind(image);
   image.decode=async()=>{await native();await new Promise(resolve=>{window.releaseOldDecode=resolve;});};
  });
  assert.equal(await page.evaluate(offlineStarterReady,input),false);
  await page.waitForFunction(()=>!!window.releaseOldDecode);
  await page.evaluate(()=>{
   const old=document.querySelector('img'),replacement=old.cloneNode();
   const native=replacement.decode.bind(replacement);
   replacement.decode=()=>new Promise(resolve=>{window.releaseNewDecode=()=>resolve(native());});
   old.replaceWith(replacement);window.releaseOldDecode();
  });
  await assert.rejects(poll(200),{name:'TimeoutError'},'a detached image cannot certify its replacement');
  await page.waitForFunction(()=>!!window.releaseNewDecode);
  await page.evaluate(()=>window.releaseNewDecode());
  assert.equal(await (await poll(5_000)).jsonValue(),true,'the replacement must finish its own native decode');
 }finally{releaseResponse.resolve();await page.close();}
}
// The cache/game smoke test starts after a recent question; math stays enabled.
(async()=>{
 const root=path.resolve(__dirname,'..');
 const palManifest=JSON.parse(fs.readFileSync(path.join(root,'public/jems-pals/manifest.json'),'utf8'));
 const palAssets=palManifest.characters.flatMap(character=>Object.values(character.forms).flatMap(form=>Object.values(form.expressions)));
 assert.equal(palAssets.length,168,'offline policy covers the complete approved core artwork set');
 const sw=fs.readFileSync(path.join(root,'dist/sw.js'),'utf8');
 const swLists=sw.match(/^const paths=(.*),precachePaths=(.*),version=[^\n]+;/);
 assert.ok(swLists,'built service worker exposes its exact public-path and precache allowlists');
 const allowedPaths=JSON.parse(swLists[1]),precachePaths=JSON.parse(swLists[2]);
 const worldArt=require('../docs/creation-studio/world-art-manifest.json').assets;
 const worldFiles=new Set(worldArt.map(asset=>asset.file));
 assert.equal(worldFiles.size,48,'the reviewed collection has 48 unique public files');
 for(const asset of worldArt){
  assert.match(asset.file,/^art\/creative-worlds\/v1\/[a-z0-9-]+\.webp$/);
  const bytes=fs.readFileSync(path.join(root,'dist',asset.file));
  assert.equal(createHash('sha256').update(bytes).digest('hex'),asset.sha256,asset.file);
 }
 assert.deepEqual(allowedPaths.filter(file=>file.split('/').includes('v1')).sort(),[...worldFiles].sort(),
  'only the manifest-pinned world files may use a v1 path in the public fetch allowlist');
 assert.ok(!allowedPaths.some(file=>/factory-config|(?:^|\/)preview/.test(file)),'config and preview routes stay outside the fetch allowlist');
 const historicalArt=require('../src/pals/historical-scene-art.json');
 assert.equal(historicalArt.length,4);
 for(const asset of [...palAssets,...historicalArt])assert.ok(allowedPaths.includes(asset.url),asset.url+' remains available for on-demand offline caching');
 assert.ok(!precachePaths.some(asset=>asset.startsWith('jems-pals/')&&asset.endsWith('.webp')),'service-worker installation must not download the 168-image Gem Pal library');
 assert.ok(precachePaths.includes('jems-pals/manifest.json'),'small versioned Pal metadata remains available offline');
 assert.ok(!precachePaths.some(asset=>asset.startsWith('jems-pals-extra/')),'Brio neutral artwork is also requested on demand');
 // Exercise the built worker's fetch handler with unavailable cache capacity.
 // A network response remains usable even when saving it for offline use fails.
 let fetchHandler,networkRequests=0,cacheWrites=0;
 const workerScope='https://offline-fixture.test/arcade/';
 const networkResponse=new Response('available Pal image',{headers:{'content-type':'image/webp'}});
 vm.runInNewContext(sw,{
  URL,
  self:{location:{origin:new URL(workerScope).origin},registration:{scope:workerScope},addEventListener(type,handler){if(type==='fetch')fetchHandler=handler;}},
  caches:{async open(){return {async match(){return undefined;},async put(){cacheWrites++;throw new DOMException('Offline cache is full','QuotaExceededError');}};}},
  async fetch(){networkRequests++;return networkResponse;},
 });
 assert.equal(typeof fetchHandler,'function');
 let quotaResponse;
 fetchHandler({request:{method:'GET',mode:'cors',url:new URL(palAssets[0].url,workerScope).href},respondWith(response){quotaResponse=response;}});
 assert.equal(await quotaResponse,networkResponse,'cache quota cannot discard a successful online Pal response');
 assert.equal(await(await quotaResponse).text(),'available Pal image','the response body remains intact after failed caching');
 assert.equal(cacheWrites,1,'the worker attempts one optional cache write');
 for(const request of [
  {method:'POST',mode:'cors',url:new URL(palAssets[0].url,workerScope).href},
  {method:'GET',mode:'cors',url:new URL('v1/jobs',workerScope).href},
  {method:'GET',mode:'cors',url:new URL('art/creative-worlds/v1/unreviewed.webp',workerScope).href},
  {method:'GET',mode:'cors',url:new URL('factory-config.json',workerScope).href},
  {method:'GET',mode:'cors',url:new URL('preview/private',workerScope).href},
  {method:'GET',mode:'cors',url:'https://another-origin.test/arcade/'+palAssets[0].url},
 ])fetchHandler({request,respondWith(){assert.fail('quota recovery must not intercept private, state-changing or foreign requests');}});
 assert.equal(networkRequests,1,'only the allowlisted public image reaches the worker network/cache path');
 const server=require('./browser-server.cjs').start();if(!server.listening)await once(server,'listening');
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox']});
 const base=`http://127.0.0.1:${server.address().port}/arcade/`;
 try{
  const context=await browser.newContext(),page=await context.newPage();
  await page.goto(base+'?arcade=1');await page.waitForFunction(()=>navigator.serviceWorker.controller);
  const owner=await page.evaluate(()=>{FG.store.changeProfile({rate:1});FG.store.current().mathWindow=[Date.now()];FG.store.save();return String(FG.store.current().id);});
  const cached=await page.evaluate(async()=>{const c=await caches.open((await caches.keys())[0]);return (await c.keys()).map(r=>r.url)});
  assert.ok(cached.some(x=>x.endsWith('queen.png')));
  const worldUrls=new Set([...worldFiles].map(file=>new URL(file,base).href));
  assert.deepEqual(cached.filter(url=>url.includes('/v1/')).sort(),[...worldUrls].sort(),
   'only the exact reviewed world URLs are installed under versioned paths');
  assert.ok(!cached.some(url=>/factory-config|\/preview/.test(url)));
  const activeArt=['hero_workshop','spot_first_idea','character_spark_wave','character_spark_think','character_spark_rest','character_spark_celebrate','character_spark_recover','spot_work_in_progress','spot_reconnect','spot_safe_storage'].map(id=>'jems-art/'+id+'.webp');
  const creativeStudioArt=['scene-and-code','scene-and-code-tile','intro-backdrop']
   .map(asset=>`art/creative-studio/${asset}-v1.webp`);
  const activeBrand=['jems-art/icons/jems-icons.svg',...activeArt,...creativeStudioArt];
  for(const asset of activeBrand)assert.ok(cached.includes(new URL(asset,base).href),asset+' is installed before a child first needs it offline');
  assert.ok(!cached.some(x=>x.endsWith('jems-art/hero_gembots.webp')),'unused cover is not downloaded during installation');
  assert.ok(cached.includes(new URL('jems-pals/manifest.json',base).href),'the plain Pal manifest URL is installed for offline selection');
  assert.ok(!cached.some(x=>/\/jems-pals\/.*\.webp$/.test(x)),'no Pal portrait is downloaded by service-worker installation');
  const selectedPal=palManifest.characters.find(character=>character.slug==='navi').forms.base.expressions.neutral;
  const viewedPal=await page.evaluate(async asset=>{
   const url=new URL(asset.url,document.baseURI).href;
   const response=await fetch(url),bytes=await response.arrayBuffer();
   const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(value=>value.toString(16).padStart(2,'0')).join('');
   const c=await caches.open((await caches.keys())[0]);
   return {ok:response.ok,bytes:bytes.byteLength,sha,cached:!!await c.match(url)};
  },selectedPal);
  assert.deepEqual(viewedPal,{ok:true,bytes:selectedPal.exportedBytes,sha:selectedPal.exportedSHA256,cached:true},'viewing one exact Pal asset caches only its approved bytes');
  const optional=await page.evaluate(async()=>{
   const response=await fetch('./jems-art/hero_gembots.webp');const c=await caches.open((await caches.keys())[0]);
   return response.ok&&!!await c.match(new URL('./jems-art/hero_gembots.webp',document.baseURI).href);
  });
  assert.ok(optional,'an explicitly requested known static cover is cached for subsequent offline use');
  const info=await page.evaluate(()=>fetch('./build-info.json').then(r=>r.json()));assert.match(info.sha,/^[a-f0-9]{40}$/);
  await context.setOffline(true);
  const lunarLayers=worldArt.filter(asset=>asset.worlds.includes('world-moon-v1')&&['back','middle','foreground'].includes(asset.layer));
  assert.equal(lunarLayers.length,3,'the selected world has three stage layers');
  for(const layer of lunarLayers){
   const decoded=await page.evaluate(async file=>{
    const response=await fetch(new URL(file,document.baseURI));
    if(!response.ok)throw Error('Offline world picture unavailable');
    const blob=await response.blob(),bitmap=await createImageBitmap(blob);
    try{
     const digest=await crypto.subtle.digest('SHA-256',await blob.arrayBuffer());
     const sha=Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('');
     return {dimensions:[bitmap.width,bitmap.height],sha};
    }finally{bitmap.close();}
   },layer.file);
   assert.deepEqual(decoded,{dimensions:layer.dimensions,sha:layer.sha256},layer.name+' decodes from its exact cached bytes offline');
  }
  const offlinePalManifest=await page.evaluate(()=>fetch(new URL('jems-pals/manifest.json',document.baseURI)).then(response=>response.json()));
  assert.deepEqual(offlinePalManifest,palManifest,'offline lookup returns the complete exact manifest without a query-string exception');
  const offlinePal=await page.evaluate(async asset=>{
   const response=await fetch(new URL(asset.url,document.baseURI)),bytes=await response.arrayBuffer();
   const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(value=>value.toString(16).padStart(2,'0')).join('');
   return {ok:response.ok,bytes:bytes.byteLength,sha};
  },selectedPal);
  assert.deepEqual(offlinePal,{ok:true,bytes:selectedPal.exportedBytes,sha:selectedPal.exportedSHA256},'a previously viewed Pal remains available with exact bytes offline');
  assert.equal(await page.evaluate(()=>fetch('./jems-art/hero_gembots.webp').then(r=>r.ok)),true,'previously used optional art remains available offline');
  const offlineAssets=await page.evaluate(async paths=>Promise.all(paths.map(async path=>{
   const response=await fetch(new URL(path,document.baseURI));return {path,ok:response.ok,size:(await response.arrayBuffer()).byteLength};
  })),activeBrand);
  assert.ok(offlineAssets.every(asset=>asset.ok&&asset.size>0),'every active icon and state illustration has real offline bytes');
  await page.reload();await page.waitForFunction(()=>window.FG?.app);
  await page.evaluate(()=>FG.app.openGame('dragon'));await page.waitForFunction(()=>FG.runtime.snapshot().state.assets===22);
  await page.locator('#startBtn').click();assert.equal(await page.evaluate(()=>FG.runtime.snapshot().state.dragonHP),2);
  await page.locator('#game-mount').screenshot({path:'test-results/offline-original-dragon.png'});
  await page.goto(base);await page.waitForFunction(()=>window.FG?.studio);await exploreWelcome(page);
  await page.waitForFunction(()=>document.querySelector('#studioNavHome svg')?.getBBox().width>0);
  assert.match(await page.locator('#studioNavHome use').getAttribute('href'),/\/arcade\/jems-art\/icons\/jems-icons\.svg#jems-home$/,'offline navigation resolves the same sprite below the site base');
  await page.waitForFunction(()=>!!FG.pals?.view());
  await navigate(page,'#studioNavPals');
  await checkOfflineStarter(page,selectedPal.url,owner);
  await page.locator('#jemsPalsBack').click();
  await navigate(page,'#studioNavCreate');
  await page.waitForFunction(()=>document.querySelector('[data-helper-pose="wave"]')?.naturalWidth>0);
  assert.equal(await page.locator('[data-helper-pose="wave"]').isVisible(),true,'the idle helper also renders after an offline navigation');
  await page.evaluate(async()=>{await Promise.all([...document.querySelectorAll('#studioCreationHero > img,.jems-helper-mark')].map(img=>img.decode()));await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));});
  await page.screenshot({path:'test-results/offline-branded-studio.png',fullPage:false});
  await checkOfflineStarterPolling(browser,base,selectedPal.url);
  console.log('PASS offline: reviewed three-layer Moon Adventure, native game, base-path SVG icons, active state art, on-demand Pal pixels and manifest, cache-quota recovery, excluded private endpoints and build identity');
  await context.close();
 }finally{await browser.close();await new Promise(resolve=>server.close(resolve));}
})().catch(e=>{console.error(e);process.exitCode=1});
