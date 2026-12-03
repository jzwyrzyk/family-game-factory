/* Actual async Studio; synthetic memory guidance and IndexedDB only.
 * This storage-preview fixture isolates authority revocation while persistence
 * waits. Its injected early learner and HTTP grant do not qualify Parent Center
 * authentication or release early-grade controls in an ordinary build. The real
 * passphrase/Start/return journey is in beta-early-browser.ts; server End,
 * consent and expiry barriers are covered by beta-guidance.test.ts. */
const assert=require('node:assert/strict'),{chromium,webkit}=require('playwright');
const {readFileSync}=require('node:fs'),{join}=require('node:path');
const {reloadPreparedStudio}=require('./prepared-studio-reload.cjs');
const {start}=require('./browser-server.cjs'),{exploreWelcome}=require('./studio-entry.cjs');
(async()=>{
 const root=process.env.STUDIO_BUILD_DIR||'test-results/storage-preview';
 assert.equal(JSON.parse(readFileSync(join(root,'factory-config.json'),'utf8')).mode,'unavailable');
 const html=readFileSync(join(root,'index.html'),'utf8').replace('<html','<html data-private-beta="true" data-parent-guidance="true"');
 // Serve the synthetic grant at its real same-origin HTTP boundary. Page
 // routing disables the browser HTTP cache and intercepts normal reloads.
 const server=start(root,(req,res)=>{
  const path=new URL(req.url,'http://localhost').pathname;
  if(path==='/arcade/'){res.writeHead(200,{'Content-Type':'text/html','Cache-Control':'no-store'});res.end(html);return true;}
  if(path!=='/entry/parent-guidance')return false;
  if(req.method!=='POST'){res.writeHead(405);res.end();return true;}
  let raw='';req.setEncoding('utf8');req.on('data',chunk=>{raw+=chunk;});req.on('end',()=>{
   const body=JSON.parse(raw);
   res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store'});
   res.end(JSON.stringify(body.supervise?{token:'synthetic-proof',profileId:body.profileId,expiresAt:Date.now()+60000}:{ended:true}));
  });return true;
 }),engine=process.env.STORAGE_BROWSER==='webkit'?webkit:chromium;
 const browser=await engine.launch({...(engine===chromium?{executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']}:{}),headless:true});
 try{
  const context=await browser.newContext({viewport:{width:1000,height:900}}),page=await context.newPage(),errors=[];let paid=0;
  page.on('pageerror',error=>errors.push(error.message));page.on('dialog',dialog=>dialog.accept());page.on('request',request=>{if(/\/v1\/(jobs|coach)(\/|$)/.test(new URL(request.url()).pathname)&&request.method()==='POST')paid++;});
  await page.goto(`http://127.0.0.1:${server.address().port}/arcade/?studio=1`);await page.waitForFunction(()=>FG.studio);await exploreWelcome(page);await page.click('#studioNew');await page.locator('#studioPrompt').waitFor({state:'visible'});await page.click('#homeBtn');
  const original=await page.evaluate(()=>FG.studio.captureNotebook());
  await Promise.all([page.waitForNavigation(),page.evaluate(()=>FG.studio.prepareIndexedNotebook())]);await page.waitForFunction(()=>FG.studio);
  const project=original.sessions[0];
  await page.locator('[data-session="'+project.id+'"] .studio-saved-open').click();
  await page.locator('#studioPrompt').waitFor({state:'visible'});
  await page.fill('#studioPrompt','A saved boat.');
  await page.evaluate(()=>FG.studio.flushDraft());
  // Hold one real IndexedDB notebook content digest so its write never
  // acknowledges while the child attempts to leave. Release after departure.
  await page.evaluate(()=>{
   const digest=crypto.subtle.digest.bind(crypto.subtle);
   crypto.subtle.digest=async(...args)=>{
    const result=await digest(...args);
    crypto.subtle.digest=digest;
    window.draftDigestBlocked=true;
    await new Promise(resolve=>{window.releaseDraftDigest=resolve;});
    return result;
   };
  });
  await page.fill('#studioPrompt','A boat with a long sail.');
  await page.waitForFunction(()=>window.draftDigestBlocked===true);
  await page.click('#homeBtn');
  const recovery=page.locator('#studioDraftRecovery');
  await recovery.waitFor({state:'visible',timeout:16000});
  assert.match(await recovery.innerText(),/longer than usual/);
  assert.equal(await page.inputValue('#studioPrompt'),'A boat with a long sail.');
  const copy=page.waitForEvent('download');
  await recovery.getByRole('button',{name:'Download my words'}).click();
  assert.equal((await copy).suggestedFilename(),'jems-studio-words.txt');
  await recovery.getByRole('button',{name:'Leave for My Games'}).click();
  await page.locator('#page-studio-library').waitFor({state:'visible'});
  await page.evaluate(()=>window.releaseDraftDigest());
  const recovered=await page.evaluate(()=>FG.studio.captureNotebook());
  const owned=recovered.sessions.find(s=>s.id===project.id&&s.owner===project.owner);
  assert.ok(['A saved boat.','A boat with a long sail.'].includes(owned.draft));
  assert.equal(await page.locator('#page-studio').isVisible(),false,'a late write cannot navigate back');
  for(const action of ['create','open']){
   await page.evaluate(()=>{FG.store.current().grade=0;document.getElementById('parentGuidanceStart').click();});
   // This deliberately short grant starts inside the final-two-minute warning.
   await page.waitForFunction(()=>document.getElementById('parentGuidanceStatus')?.textContent?.includes('Less than two minutes remain'));
   await page.click('#homeBtn');await page.locator('#studioNew').waitFor({state:'visible'});
   await page.evaluate(()=>{const digest=crypto.subtle.digest.bind(crypto.subtle);window.studioBlocked=false;let armed=true;crypto.subtle.digest=async(...args)=>{const result=await digest(...args);if(armed){armed=false;crypto.subtle.digest=digest;window.studioBlocked=true;await new Promise(resolve=>{window.releaseStudio=resolve;});}return result;};});
   if(action==='create')await page.click('#studioNew');else await page.evaluate(id=>{window.staleOpen=FG.studio.open(id,false).catch(()=>{});},original.sessions[0].id);
   await page.waitForFunction(()=>window.studioBlocked===true);
   await page.evaluate(()=>{document.getElementById('parentGuidanceEnd').click();window.releaseStudio();});
   if(action==='create')await page.waitForFunction(()=>document.getElementById('studioGlobalStatus')?.textContent?.includes('guided creation session ended'));
   else await page.evaluate(()=>window.staleOpen);
   assert.equal(await page.locator('#studioPrompt').isVisible(),false,'A revoked action must not reopen the composer');
   const settled=await page.evaluate(()=>FG.studio.captureNotebook());
   assert.equal(settled.sessions.length,original.sessions.length,'the revoked action leaves the persisted notebook intact before reload');
   await reloadPreparedStudio(page,{action:'revoke '+action},()=>page.waitForFunction(()=>window.FG?.studio));
   const after=await page.evaluate(()=>FG.studio.captureNotebook());
   assert.deepEqual(after,settled,'the new document must reopen the exact persisted notebook after guidance ends');
  }
  assert.equal(paid,0);assert.deepEqual(errors,[]);console.log(JSON.stringify({browser:process.env.STORAGE_BROWSER??'chromium',checks:['bounded draft recovery and exit during a pending indexed write','revocation while new idea waits','revocation while saved idea opens','no paid request or stale composer']}));await context.close();
 }finally{await browser.close();await new Promise(resolve=>server.close(resolve));}
})().catch(error=>{console.error(error);process.exitCode=1;});
