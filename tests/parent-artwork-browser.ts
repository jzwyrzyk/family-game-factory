/** Built pre-play Parent Center with the real synthetic family/copy services.
 * Only response timing is intercepted. No live account, provider or child data,
 * renderer stub, fabricated copy receipt or physical-device claim is involved. */
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {existsSync,mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {chromium,webkit,type BrowserContext,type Download,type Page,type Route} from 'playwright';
import {parent} from './beta-fixture';
import {parentFamilyFixture} from './parent-center-fixture';
import {png,sha} from './artwork-copy-fixture';

const browserName=process.env.PARENT_ARTWORK_BROWSER??'chromium';
if(browserName!=='chromium'&&browserName!=='webkit')throw Error('PARENT_ARTWORK_BROWSER must be chromium or webkit.');
const out=browserName==='webkit'?'test-results/parent-artwork-webkit':'test-results/parent-artwork';
const shell='/home/agent/.cache/ms-playwright/chromium_headless_shell-1194/chrome-linux/headless_shell';
const result:{journey:string;status:'passed'|'failed';details?:string}[]=[];
function writeResults(browserVersion:string|null){
 writeFileSync(out+'/results.json',JSON.stringify({schema:'jems.parent-artwork-browser.v1',browser:browserName,browserVersion,source:process.env.GITHUB_SHA??null,scope:'actual built pre-play Parent Center; real synthetic family/copy services; approved synthetic PNG; delayed network completion only',limitations:['No real families, live provider calls or external messages','No native-renderer or physical-device acceptance claim'],result},null,2));
}
async function boundary(pending:Promise<unknown>,label:string){
 let timer:ReturnType<typeof setTimeout>|undefined;
 try{await Promise.race([pending,new Promise<never>((_,reject)=>{timer=setTimeout(()=>reject(Error(label+' did not complete')),15000);})]);}finally{clearTimeout(timer);}
}
async function unlock(page:Page){
 await page.locator('#parentCenterPassphrase').fill(parent);
 await page.locator('#parentUnlock').getByRole('button',{name:'Unlock family controls'}).click();
 await page.locator('#familyControls').waitFor({state:'visible'});
 await page.locator('#parentArtworkProfile option').nth(2).waitFor({state:'attached'});
 await page.locator('[data-parent-section="privacy"]').click();
}
async function localArt(page:Page){
 return page.evaluate(async()=>{
  if(!(await indexedDB.databases()).some(db=>db.name==='family-private-drawings-v1'))return [];
  const db=await new Promise<IDBDatabase>((resolve,reject)=>{const request=indexedDB.open('family-private-drawings-v1');request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);});
  try{if(!db.objectStoreNames.contains('drawings'))return [];const rows=await new Promise<any[]>((resolve,reject)=>{const request=db.transaction('drawings').objectStore('drawings').getAll();request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);});return rows.map(row=>({id:row.id,owner:row.owner,sha256:row.sha256,bytes:[...new Uint8Array(row.bytes)]})).sort((a,b)=>a.id.localeCompare(b.id));}finally{db.close();}
 });
}
async function seedLocalArt(page:Page,profiles:readonly [string,string]){
 const rows=profiles.map((owner,index)=>{const bytes=png(false,index===0);return {id:randomUUID(),owner,name:'Synthetic local explorer '+(index+1),mime:'image/png',sha256:sha(bytes),bytes:[...bytes],createdAt:'2026-11-29T00:00:00.000Z',category:'other'};});
 await page.evaluate(async rows=>{
  // Existing supported original format. The actual art library performs its
  // normal schema upgrade/catalog initialization on the first restore.
  const db=await new Promise<IDBDatabase>((resolve,reject)=>{const request=indexedDB.open('family-private-drawings-v1');request.onupgradeneeded=()=>request.result.createObjectStore('drawings',{keyPath:'id'});request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);});
  try{const tx=db.transaction('drawings','readwrite'),done=new Promise<void>((resolve,reject)=>{tx.oncomplete=()=>resolve();tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);});for(const row of rows){const bytes=new Uint8Array(row.bytes).buffer;tx.objectStore('drawings').put({...row,bytes,preview:bytes.slice(0)});}await done;}finally{db.close();}
 },rows);
 return rows;
}
async function downloadJson(pending:Promise<Download>){const download=await pending,path=await download.path();assert.ok(path);return JSON.parse(readFileSync(path,'utf8'));}
const row=(page:Page,operation:string)=>page.locator('[data-artwork-snapshot="'+operation+'"]');
async function list(page:Page,profile:string,operation:string){
 await page.locator('#parentArtworkProfile').selectOption(profile);
 await page.locator('#parentArtworkRefresh').click();
 await row(page,operation).waitFor({state:'visible'});
}
async function restore(page:Page,operation:string){
 const button=row(page,operation).getByRole('button',{name:'Recover artwork on this browser',exact:true}),handle=await button.elementHandle();assert.ok(handle);
 await button.click();await page.locator('#parentAccessDialog').getByRole('button',{name:'Continue',exact:true}).click();return handle;
}
async function holdRead(page:Page,operation:string){
 let release!:()=>void,started!:()=>void,finished!:()=>void,held=false;
 const delay=new Promise<void>(resolve=>{release=resolve;}),waiting=new Promise<void>(resolve=>{started=resolve;}),done=new Promise<void>(resolve=>{finished=resolve;});
 const handler=async(route:Route)=>{
  if(held||route.request().postDataJSON().snapshot!==operation){await route.continue();return;}
  held=true;
  try{const response=await route.fetch();assert.equal(response.status(),200,'read was genuinely authorized before the boundary changed');started();await delay;await route.fulfill({response}).catch(()=>{/* Client invalidation may already have aborted this request. */});}finally{finished();}
 };
 await page.route('**/v1/artwork/read',handler);
 return {waiting,async release(){release();await boundary(done,'Delayed artwork read');await page.unroute('**/v1/artwork/read',handler);}};
}
async function screenshot(page:Page,name:string){await page.evaluate(()=>document.fonts.ready);await page.locator('#parentArtworkRecovery').screenshot({path:out+'/'+name+'.png'});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'Parent artwork view has no horizontal page overflow');}

async function main(){
 mkdirSync(out,{recursive:true});const fixture=await parentFamilyFixture();await fixture.enableArtworkCopies();
 const browser=await (browserName==='webkit'?webkit.launch({headless:true}):chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||(existsSync(shell)?shell:undefined)})).catch(async error=>{
  result.push({journey:'browser-launch',status:'failed',details:'Browser could not launch; no application journey executed. '+String(error)});writeResults(null);await fixture.close();throw error;
 });
 const errors:string[]=[],posts:{name:string;profile?:string}[]=[],paid:string[]=[];let page:Page|undefined,context:BrowserContext|undefined;
 try{
  context=await browser.newContext({ignoreHTTPSErrors:true,acceptDownloads:true,viewport:{width:1280,height:900}});
  await fixture.connect(context);page=await context.newPage();
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{if(request.method()!=='POST')return;const path=new URL(request.url()).pathname;if(/^\/v1\/artwork\//.test(path))posts.push({name:path.split('/').at(-1)!,profile:request.postDataJSON().profile});if(/^\/v1\/(jobs|coach)(\/|$)/.test(path)||/api\.openai\.com/.test(request.url()))paid.push(request.url());});
  await page.goto(fixture.local+'/grown-ups');await unlock(page);
  assert.equal(await page.locator('#parentArtworkProfile').inputValue(),'','pre-play entry never guesses a sibling');
  assert.equal(await page.locator('#parentArtworkRefresh').isDisabled(),true);
  assert.equal(await page.locator('#parentArtworkDeviceCapacity').isHidden(),true,'parent-only entry does not scan a local workshop for capacity');
  assert.equal(posts.length,0,'opening Parent Center neither scans nor uploads artwork');
  assert.equal(await fixture.artworkUsage(),undefined);
  await assert.rejects(fixture.seedArtwork(1),/FIXTURE_ARTWORK_CONSENT_REQUIRED/);
  await page.locator('#parentArtworkProfile').selectOption(fixture.profiles[1]);await page.locator('#parentArtworkRefresh').click();
  await page.locator('#parentArtworkStatus').filter({hasText:'Private artwork copies are off'}).waitFor();
  assert.deepEqual(posts.map(p=>p.name),['status']);
  await screenshot(page,'copies-off-desktop');
  await page.locator('#storageConsent input[name="'+fixture.profiles[1]+'"]').check();
  assert.equal(await page.locator('#storageConsent input[name="'+fixture.profiles[0]+'"]').isChecked(),false);
  await page.locator('#storageConsent input[name="artwork"]').check();await page.locator('#storageConsent input[name="acknowledged"]').check();
  await page.locator('#storageConsent').getByRole('button',{name:'Save my copy choices'}).click();
  await page.locator('#parentCenterStatus').filter({hasText:'Your private-copy choices are saved.'}).waitFor();
  await assert.rejects(fixture.seedArtwork(0),/FIXTURE_ARTWORK_CONSENT_REQUIRED/);
  const copied=await fixture.seedArtwork(1),local=await seedLocalArt(page,fixture.profiles);
  await list(page,fixture.profiles[1],copied.receipt.operation);
  assert.equal(await page.locator('#parentArtworkDeviceCapacity').isHidden(),true,'selecting a sibling and seeding local originals does not enable a pre-play scan');
  assert.match(await page.locator('#parentArtworkRecovery').innerText(),/Last verified family copy:.*Family artwork storage:/s);
  assert.equal(await page.locator('#parentArtworkCopies [data-artwork-snapshot]').count(),1);
  const download=page.waitForEvent('download');await row(page,copied.receipt.operation).getByRole('button',{name:'Download this artwork copy',exact:true}).click();
  const bundle=await downloadJson(download);assert.equal(bundle.schema,'jems.art-bundle.v1');assert.equal(bundle.drawings.length,1);assert.equal(bundle.drawings[0].id,copied.id);assert.deepEqual([...Buffer.from(bundle.drawings[0].data,'base64')],copied.bytes,'download preserves every original PNG byte');
  await restore(page,copied.receipt.operation);await page.locator('#parentArtworkMessage').filter({hasText:'Artwork recovered on this browser.'}).waitFor();
  const restored=await localArt(page);assert.equal(restored.length,3);assert.deepEqual(restored.find(r=>r.id===copied.id),{id:copied.id,owner:fixture.profiles[1],sha256:copied.sha256,bytes:copied.bytes});
  for(const prior of local)assert.deepEqual(restored.find(r=>r.id===prior.id),{id:prior.id,owner:prior.owner,sha256:prior.sha256,bytes:prior.bytes},'restore preserves both siblings’ existing originals');
  await page.locator('#parentArtworkRecovery summary').click();
  const beforeDownload=page.waitForEvent('download');await page.locator('#parentArtworkBeforeRestore').click();const before=await downloadJson(beforeDownload);
  assert.equal(before.drawings.length,1);assert.equal(before.drawings[0].id,local[1].id);assert.deepEqual([...Buffer.from(before.drawings[0].data,'base64')],local[1].bytes);assert.ok(!JSON.stringify(before).includes(local[0].id),'safety download excludes the other sibling');
  await restore(page,copied.receipt.operation);await page.locator('#parentArtworkMessage').filter({hasText:'Artwork recovered on this browser.'}).waitFor();
  assert.deepEqual(await localArt(page),restored,'same-copy retry does not duplicate or replace local work');
  const retriedDownload=page.waitForEvent('download');await page.locator('#parentArtworkBeforeRestore').click();assert.deepEqual(await downloadJson(retriedDownload),before,'retry preserves the original recovery safety copy');
  await screenshot(page,'selected-sibling-desktop');await page.setViewportSize({width:390,height:844});await screenshot(page,'selected-sibling-phone');await page.setViewportSize({width:1280,height:900});
  result.push({journey:'explicit-copy-and-recovery',status:'passed',details:'real pre-play parent authority; explicit sibling/domain choice; copies-off status; exact-byte server download; additive selected-sibling restore; private before-image; idempotent retry; desktop/phone layout'});

  const later=await fixture.seedArtwork(1,true);await list(page,fixture.profiles[1],later.receipt.operation);
  const reads=()=>posts.filter(p=>p.name==='read').length,priorReads=reads();
  await row(page,later.receipt.operation).getByRole('button',{name:'Recover artwork on this browser',exact:true}).click();
  // Inject a real selection event while a confirmation is outstanding, as can
  // occur from a host/profile update. Do not replace the production handler.
  await page.locator('#parentArtworkProfile').selectOption(fixture.profiles[0],{force:true});
  await page.locator('#parentAccessDialog').getByRole('button',{name:'Continue',exact:true}).click();
  await page.locator('#parentArtworkMessage').filter({hasText:'The explorer or parent access changed.'}).waitFor();
  assert.equal(reads(),priorReads,'stale confirmation starts no read for either sibling');assert.deepEqual(await localArt(page),restored);

  await list(page,fixture.profiles[1],later.receipt.operation);const changed=await holdRead(page,later.receipt.operation);
  try{const button=await restore(page,later.receipt.operation);await boundary(changed.waiting,'Profile-change read boundary');assert.equal(await button.evaluate(el=>(el as HTMLButtonElement).disabled),true);await page.locator('#parentArtworkProfile').selectOption(fixture.profiles[0]);await changed.release();await page.waitForFunction(el=>!(el as HTMLButtonElement).disabled,button);assert.deepEqual(await localArt(page),restored,'late read cannot apply after profile selection changes');}finally{await changed.release();}

  await list(page,fixture.profiles[1],later.receipt.operation);const locked=await holdRead(page,later.receipt.operation);
  try{const button=await restore(page,later.receipt.operation);await boundary(locked.waiting,'Lock read boundary');
   // Keep this synthetic signed authority only in memory to prove that lock
   // revokes the server grant, independently of the browser clearing its cookie.
   const oldCookies=(await context.cookies(fixture.local)).map(cookie=>cookie.name+'='+cookie.value).join('; ');
   await page.locator('#parentLock').click();await page.locator('#parentCenterStatus').filter({hasText:'Parent area locked.'}).waitFor();await locked.release();await page.waitForFunction(el=>!(el as HTMLButtonElement).disabled,button);assert.deepEqual(await localArt(page),restored,'late authorized bytes cannot restore after Parent Mode locks');assert.equal(await page.locator('#familyControls').isVisible(),false);
   const read={profile:fixture.profiles[1],snapshot:later.receipt.operation},headers={Origin:fixture.local,'X-Factory-Request':'1'};
   const denied=await context.request.post(fixture.local+'/v1/artwork/read',{headers,data:read});assert.equal(denied.status(),401,'locked browser has no parent cookie');assert.deepEqual(await denied.json(),{errorCode:'UNAUTHENTICATED'});
   const replay=await context.request.post(fixture.local+'/v1/artwork/read',{headers:{...headers,Cookie:oldCookies},data:read});assert.equal(replay.status(),403,'old signed parent authority is revoked at the server');assert.deepEqual(await replay.json(),{errorCode:'FORBIDDEN'});
  }finally{await locked.release();}
  assert.ok(posts.every(p=>!['begin','chunk','verify','commit'].includes(p.name)),'parent-only entrance never starts an automatic upload');
  assert.deepEqual(errors,[]);assert.deepEqual(paid,[]);assert.equal((await fixture.artworkUsage())?.snapshots,2);
  result.push({journey:'interrupted-recovery',status:'passed',details:'confirmation bound to listed sibling; delayed authorized read fenced by selection change and relock; actual server denies subsequent reads; no browser upload or provider call'});
  console.log('PASS parent artwork browser ('+browserName+'): real copy choices, downloads, recovery, safety copy and interrupted-authority fences');
 }catch(error){if(page)await page.screenshot({path:out+'/failure.png',fullPage:true}).catch(()=>{});result.push({journey:'parent-artwork',status:'failed',details:String(error)});throw error;}
 finally{writeResults(browser.version());await context?.close();await browser.close();await fixture.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
