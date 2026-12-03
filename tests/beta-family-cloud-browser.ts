import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {createServer} from 'node:https';
import type {AddressInfo} from 'node:net';
import {mkdtempSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {build} from 'esbuild';
import {chromium,webkit,type Page} from 'playwright';
import {FamilyDirectory} from '../server/beta/store';
import {familyOrigin} from '../server/beta/model';
import {generatedRecoveryHttp} from '../server/beta/generated-recovery';
import {boundRevision} from './generated-art-fixtures';
import {previewContentDigest} from '../server/beta/preview-form';
import {betaRouter} from '../server/beta/router';
import {trustedDeviceHandler} from '../server/trusted-devices';
import type {BackupScheduleLedger} from '../server/storage/recovery-scheduler';
import {acknowledgments,fixtureKey,parent} from './beta-fixture';
import {syntheticHttpsTunnel} from './beta-https';

export async function familyCloudBrowser(d:FamilyDirectory,f:{id:string;cookies:string},first:string,ledger:BackupScheduleLedger,clearSourceArtifacts:()=>void){
 const second=randomUUID(),owners=[first,second],origin=familyOrigin(d.config,f.id);
 await d.withFamily(f.id,async(tx,family)=>{
  family.profiles=owners;tx.set(d.path(f.id),family);
  const path=d.path(f.id)+'/continuity/authorization',grant=await tx.get<object>(path);tx.set(path,{...grant,profiles:owners});
 });
 const bound=boundRevision(f.id,second),artReceipt={revision:bound.id,requestId:bound.artRequestId!,digest:previewContentDigest(bound)};
 await d.repository(f.id).transaction(state=>{state.revisions.push(bound);state.active[bound.projectId]=bound.id;});
 const script=await build({stdin:{resolveDir:process.cwd(),contents:`import './src/legacy/store.js';
 export * from './src/storage/complete-backup';export * from './src/rewards/service'; export * from './src/rewards/write-guard';
 export * from './src/game-art/edition'; export * from './src/game-art/resolve'; export * from './src/parent/access'; export * from './src/studio/notebook'; export * from './src/assets/private-drawings';`},
  bundle:true,write:false,format:'iife',globalName:'test',define:{'import.meta.env.MODE':'"test"'}});
 const dir=mkdtempSync(join(tmpdir(),'jems-family-copy-'));
 execFileSync('openssl',['req','-x509','-newkey','rsa:2048','-nodes','-keyout',dir+'/key','-out',dir+'/cert','-days','1','-subj','/CN=localhost'],{stdio:'ignore'});
 const router=betaRouter(d,fixtureKey,{surface:async(_req,res,ctx)=>{
  if(ctx.path!=='/play/')return false;
  res.writeHead(200,{'Content-Type':'text/plain'});res.end('Family play entered');return true;
 },runtime:async()=>trustedDeviceHandler(d.repository(f.id),{familyId:f.id,sessionKey:fixtureKey,appOrigin:origin,firstParty:true}),
  generatedRecovery:(id,req,res)=>generatedRecoveryHttp(d,id,req.headers.cookie,fixtureKey,req,res,()=>ledger)});
 let lost=false;
 const server=createServer({key:readFileSync(dir+'/key'),cert:readFileSync(dir+'/cert')},(req,res)=>{
  if(req.url==='/fixture.js'){res.writeHead(200,{'Content-Type':'text/javascript'});res.end(script.outputFiles[0].text);return;}
  if(req.url==='/fixture'){res.writeHead(200,{'Content-Type':'text/html'});res.end(`<!doctype html><html data-private-beta="true" data-family-profiles='${JSON.stringify(owners)}'><body><main><section class="panel"><button id="exportData">Download</button></section></main><script src="/fixture.js"></script></body></html>`);return;}
  // Lose the first successful response AFTER the real handler has committed.
  if(req.url==='/v1/recovery/generated/restore'&&!lost){
   const writeHead=res.writeHead.bind(res),end=res.end.bind(res);
   res.writeHead=function(status:number,...args:any[]){return (writeHead as any)(status===200?503:status,...args);} as typeof res.writeHead;
   res.end=function(...args:any[]){if(res.statusCode===503){lost=true;return end(JSON.stringify({errorCode:'SYNTHETIC_RECEIPT_LOST'}));}return (end as any)(...args);} as typeof res.end;
  }
  void router(req,res);
 });
 await new Promise<void>(ok=>server.listen(0,'127.0.0.1',ok));
 const tunnel=await syntheticHttpsTunnel((server.address() as AddressInfo).port,[new URL(origin).host]);
 const engine=process.env.STORAGE_BROWSER==='webkit'?webkit:chromium;
 let browser:Awaited<ReturnType<typeof chromium.launch>>|undefined;
 try{
  browser=await engine.launch({proxy:tunnel.proxy,...(engine===chromium?{executablePath:process.env.CHROMIUM_PATH??process.env.BETA_CHROMIUM_PATH,args:['--no-sandbox']}:{}),headless:true});
  const install=(page:Page)=>page.evaluate(async()=>{
   const api=(window as any).test;await api.installRewardWriteGuard();api.installCompleteRecovery(api.installRewards());
  });
  const open=async(page:Page)=>{
   await page.addInitScript('globalThis.__name=(value)=>value');
   await page.goto(origin+'/fixture');await install(page);
  };
  const post=async(page:Page,path:string,body:object)=>page.evaluate(async({path,body})=>{
   const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Factory-Request':'1'},body:JSON.stringify(body)});
   const value=await response.json();if(!response.ok)throw Error(path+' '+response.status+' '+value.errorCode);return value;
  },{path,body});
  const source=await browser.newContext({ignoreHTTPSErrors:true});
  for(const part of f.cookies.split('; ')){const at=part.indexOf('=');await source.addCookies([{name:part.slice(0,at),value:part.slice(at+1),url:origin,httpOnly:true,secure:true,sameSite:'Strict'}]);}
  const original=await source.newPage();await open(original);
  const exact=await original.evaluate(async({first,second,pass})=>{
   const {test,FG}=window as any,book=new test.StudioNotebook(localStorage);
   const sibling=book.create(first,'new','Sibling notebook');book.update(sibling.id,first,(s:any)=>{s.draft='Private sibling words';});
   FG.store.choose(second);
   const own=book.create(second,'new','Cloud game');book.update(own.id,second,(s:any)=>{s.remoteId='original-generated';s.draft='My exact workshop idea';});
   const canvas=document.createElement('canvas');canvas.width=37;canvas.height=23;canvas.getContext('2d')!.fillRect(1,2,17,9);
   const picture=await test.saveDrawing(second,'Original private art',await new Promise(resolve=>canvas.toBlob(resolve)));
   await test.unlockParentAccess(pass);return {id:picture.id,hash:picture.sha256,book:own.id,sibling:sibling.id};
  },{first,second,pass:parent});
  // A locally valid notebook can still point to an unavailable remote game.
  await original.evaluate(({exact,owner})=>{
   const {test}=window as any;new test.StudioNotebook(localStorage).update(exact.book,owner,(s:any)=>{s.remoteId='absent-original';});
  },{exact,owner:second});
  await original.locator('#recovery-cloud-save').click();
  await original.locator('#jemsRecoveryStatus').filter({hasText:'missing from this copy'}).waitFor();
  await original.locator('#recovery-cloud-check').click();
  await original.locator('#jemsRecoveryStatus').filter({hasText:'No complete cloud copy'}).waitFor();
  await original.evaluate(({exact,owner})=>{
   const {test}=window as any;new test.StudioNotebook(localStorage).update(exact.book,owner,(s:any)=>{s.remoteId='original-generated';});
  },{exact,owner:second});
  // The workshop also has a role-bound game whose picture edition lives on
  // this device. Having the picture bytes alone cannot close that dependency.
  await original.locator('#recovery-cloud-save').click();
  await original.locator('#jemsRecoveryStatus').filter({hasText:'original picture edition'}).waitFor();
  await original.evaluate(({exact,owner,artReceipt})=>{
   const {test}=window as any,book=new test.StudioNotebook(localStorage);
   book.update(exact.book,owner,(s:any)=>{
    const pin={role:'player',logicalId:exact.id,originalSha256:exact.hash,drawingId:exact.id,sha256:exact.hash,name:'My exact picture'};
    s.gameArt={version:1,pins:[pin],kept:null,tests:[],editions:[{api:location.origin,requestId:artReceipt.requestId,job:null,revision:artReceipt.revision,digest:artReceipt.digest,pins:[pin]}]};
   });
  },{exact,owner:second,artReceipt});
  const invitation=await post(original,'/v1/devices/invite',{});
  await original.locator('#recovery-cloud-save').click();
  const published=original.locator('[id^="cloud-review-"]');
  await published.first().waitFor({timeout:30000}).catch(async error=>{throw Error('Cloud capture: '+await original.locator('#jemsRecoveryStatus').textContent(),{cause:error});});
  await original.locator('#recovery-cloud-save:enabled').waitFor();
  await source.close();
  const repo=d.repository(f.id),before=await repo.snapshot();
  await repo.transaction(state=>{
   const old=state.revisions.find(r=>r.id==='original-generated')!;
   state.revisions=state.revisions.filter(r=>r.id!==old.id&&r.id!==bound.id);delete state.active[bound.projectId];
   state.revisions.push({...old,id:'later-generated',name:'Newer saved version',game:{kind:'star-catcher-v1',target:7,seconds:45}});
   state.active[old.projectId]='later-generated';
  });
  clearSourceArtifacts();
  const target=await browser.newContext({ignoreHTTPSErrors:true}),fresh=await target.newPage();
  await open(fresh);
  await post(fresh,'/v1/sessions/enroll',{invitation:invitation.invitation,parentPassphrase:parent,deviceName:'Fresh workshop tablet'});
  await post(fresh,'/entry/acknowledge',acknowledgments);
  assert.equal(await fresh.evaluate(async()=>(await fetch('/play/')).status),200);
  const unlock=()=>fresh.evaluate(pass=>(window as any).test.unlockParentAccess(pass),parent);
  await unlock();
  assert.equal(await fresh.evaluate(()=>(window as any).FG.store.current().id),first);
  const review=async()=>{
   await fresh.locator('#recovery-cloud-check').click();
   await fresh.locator('[id^="cloud-review-"]').first().click({timeout:6000}).catch(async error=>{throw Error('Fresh-device list: '+await fresh.locator('#jemsRecoveryStatus').textContent(),{cause:error});});
   await fresh.locator('[id^="recovery-preview-family-"]').click({timeout:6000}).catch(async error=>{throw Error('Fresh-device review: '+await fresh.locator('#jemsRecoveryStatus').textContent(),{cause:error});});
   await fresh.locator('#recovery-restore').waitFor();
   assert.match(await fresh.locator('#jemsRecoveryPreview').innerText(),/verified workshop originals/);
  };
  await review();
  await fresh.locator('#recovery-restore').click();
  await fresh.locator('#jemsRecoveryStatus[role="alert"]').waitFor({timeout:10000}).catch(async error=>{throw Error('Dropped receipt: '+lost+' '+await fresh.locator('body').innerText(),{cause:error});});assert.ok(lost);
  const afterLost=await repo.snapshot();assert.ok(afterLost.revisions.some(r=>r.id==='original-generated'));assert.equal(afterLost.active['original-project'],'later-generated');
  assert.equal(await fresh.evaluate(()=>(window as any).FG.store.current().id),first);
  await fresh.reload();await install(fresh);await unlock();await review();
  await Promise.all([fresh.waitForEvent('load'),fresh.locator('#recovery-restore').click()]);
  const records=await fresh.evaluate(async({first,second,exact,artReceipt})=>{
   const {test}=window as any,book=new test.StudioNotebook(localStorage);
   const art={owner:second,...artReceipt,roles:['player']};
   const edition=test.artEdition(book.get(exact.book,second).gameArt,location.origin,artReceipt.revision,second,art);
   const [asset]=await test.resolveGamePictures(second,edition.pins,()=>{});
   const bytes=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',asset.bytes)),v=>v.toString(16).padStart(2,'0')).join('');
   return {slot:asset.id,bytes,own:book.get(exact.book,second).draft,revision:book.get(exact.book,second).remoteId,sibling:book.get(exact.sibling,first).draft,
    hash:(await test.drawings(second)).find((image:any)=>image.id===exact.id)?.sha256,siblingArt:(await test.drawings(first)).length,
    journal:localStorage.getItem('jems-complete-restore-pending-v1')};
  },{first,second,exact,artReceipt});
  assert.deepEqual(records,{slot:'slot_player',bytes:exact.hash,own:'My exact workshop idea',revision:'original-generated',sibling:'Private sibling words',hash:exact.hash,siblingArt:0,journal:null});
  const after=await repo.snapshot();assert.deepEqual(after.revisions,afterLost.revisions);assert.deepEqual(after.revisions.find(r=>r.id==='original-generated'),before.revisions.find(r=>r.id==='original-generated'));assert.deepEqual(after.revisions.find(r=>r.id===bound.id),before.revisions.find(r=>r.id===bound.id));assert.deepEqual(after.jobs,before.jobs);assert.deepEqual(after.ledgers,before.ledgers);assert.equal(after.active['original-project'],'later-generated');
  const receipts=await d.db.run(tx=>tx.page(d.path(f.id)+'/generated-restores','',10),true);
  assert.equal(receipts.length,1,'same durable joined attempt recovered its lost server receipt');
 }finally{await browser?.close();await tunnel.close();server.closeAllConnections();await new Promise<void>(ok=>server.close(()=>ok()));rmSync(dir,{recursive:true,force:true});}
}
