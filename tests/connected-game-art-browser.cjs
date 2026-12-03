// Real Studio/My Art, renderer and private family grants. Only coaching and generation are synthetic.
const assert=require('node:assert/strict');
const {createServer,request}=require('node:http');
const {readFile}=require('node:fs/promises');
const {resolve,extname,sep}=require('node:path');
const {randomUUID,createHash}=require('node:crypto');
const {chromium}=require('playwright');
const {build}=require('esbuild');
const {boundRevision,twoColorPNG}=require('./generated-art-fixtures.ts');
const {betaFixture,acknowledgments,cookieHeader,fixtureKey}=require('./beta-fixture.ts');
const {requirePlay,internalCookies,acknowledge}=require('../server/beta/access.ts');
const {betaNotice,familyOrigin,defaultCapabilities}=require('../server/beta/model.ts');
const {previewAdmission,claimFamilyArtPreview,familyPreview}=require('../server/beta/preview.ts');
const {submitParentPrivacyChoice}=require('../server/privacy/parent-consent.ts');
const {sendChildMessage}=require('./studio-entry.cjs');
const {openArtMore}=require('./art-ui.cjs');

async function main(){
 const {d,enroll,mutate}=await betaFixture(),family=await enroll('connected-pictures'),owner=randomUUID();
 const app=familyOrigin(d.config,family.id),previewOrigin='https://isolated.example',cfg={environment:d.config.environment,hubOrigin:d.config.hubOrigin,previewOrigin,previewKey:'synthetic-private-art-browser-key-32-bytes'};
 const repo=d.repository(family.id),r=boundRevision(family.id,owner);
 const session=(await requirePlay(d,family.id,family.cookies,fixtureKey,'check')).session;
 await d.withFamily(family.id,async(tx,f)=>{f.profiles=[owner];f.profileSettings={[owner]:{grade:3,version:1}};tx.set(d.path(f.id),f);});
 d.config.providerEvidence.push({scope:'generation',provider:'openai',notice:betaNotice,expiresAt:Date.now()+600000,privacyDigest:'a'.repeat(64),safetyDigest:'b'.repeat(64),zdrApproved:true});
 await mutate('policy',family.id,{capabilities:{...defaultCapabilities(),artwork:true,generation:true,conversation:true},paused:false,generationPaused:false,monthlyCents:50});
 const choice=await submitParentPrivacyChoice(repo,{...session,subject:'family-parent',role:'parent'},{guardianAffirmed:true,providerAcknowledged:true,noticeVersion:betaNotice,scopes:{generation:true,conversation:false,remoteSpeech:false}});
 await mutate('verify-consent',family.id,{choiceId:choice.choiceId,receipt:'fixture-source-art-browser'});
 const token=await acknowledge(d,family.id,acknowledgments,internalCookies(family.raw),fixtureKey);
 family.cookies=family.raw+'; '+cookieHeader([token]);await requirePlay(d,family.id,family.cookies,fixtureKey,'entry');
 const server=createServer(familyPreview(cfg,d.db,()=>undefined));
 await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
 let browser;
 try{
  browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox']});
  const context=await browser.newContext(),page=await context.newPage();
  page.setDefaultTimeout(15000);
  const source=twoColorPNG(),sourceHash=createHash('sha256').update(source).digest('hex'),label='Private two-color drawing';
  const root=resolve(process.env.CONNECTED_ART_BUILD||'dist');
  let admitted=0,launched=0,verified=0,kept=false;
  const issues=[];
  page.on('pageerror',e=>issues.push(e.message));
  const action='I tap to jump between clouds.',consequence='Catching a donut makes the cat grow.',goal='I win by reaching the moon tower.';
  const idea='I want a silly moon cat game. '+action+' '+consequence+' Missing a cloud sends it back to try again. '+goal+' I want a bright cartoon style.';
  const current=()=>page.evaluate(()=>{const book=FG.studio.exportNotebook();return book.sessions.find(s=>s.id===book.active[FG.store.current().id]);});
  await context.route(app+'/**',async route=>{
   const req=route.request(),url=new URL(req.url());
   try{
    const json=data=>route.fulfill({json:data});
    if(url.pathname.endsWith('/factory-config.json'))return json({version:1,mode:'remote',apiBaseUrl:app,previewOrigin,gameArtSlots:true});
    if(url.pathname.startsWith('/v1/')){
     const input=req.postDataJSON(),learner=req.headers()['x-jems-learner'];
     if(url.pathname==='/v1/sessions/status')return json({connected:true,trusted:true,expiresAt:Date.now()+60000});
     if(['/v1/coach/status','/v1/builder/status'].includes(url.pathname))return json({available:true});
     if(url.pathname.endsWith('/audio/status'))return json({available:false});
     if(url.pathname==='/v1/coach')return json({mode:'model',reply:{move:'listen',text:'Your moon cat jumps for donuts. You can build your game.',question:null,suggestions:[],proposedChange:null,planSuggestions:[],childDecisions:[],evidenceIds:[],creationReadiness:{ready:true,evidence:{action,consequence,experience:'silly',world:'moon cat game',goal,visualStyle:'bright cartoon style',mood:'silly'},unresolved:[]}}});
     if(url.pathname==='/v1/jobs'&&req.method()==='POST'){
      assert.deepEqual(Object.keys(input).sort(),['artRoles','baseRevisionId','clientRequestId','gameId','prompt']);
      assert.equal(learner,owner);assert.deepEqual(input.artRoles,['player']);assert.equal(++admitted,1);
      const saved=await current(),pin=saved.gameArt.editions[0].pins[0];assert.equal(pin.sha256,sourceHash);
      for(const privateValue of [sourceHash,label,pin.drawingId,source.toString('base64')])assert.ok(!req.postData().includes(privateValue));
      r.artRequestId=input.clientRequestId;await repo.transaction(s=>{s.revisions.push(r);});
      return json({jobId:'fixture-job',status:'ready',revisionId:r.id,adapter:'mock'});
     }
     if(url.pathname.endsWith('/preview')){
      assert.equal(learner,owner);try{return json(await previewAdmission(d,cfg,session,family.cookies,r.id,learner));}
      catch{return route.fulfill({status:403,json:{errorCode:'FORBIDDEN'}});}
     }
     if(url.pathname.endsWith('/art-claim')){
      assert.equal(learner,owner);const result=await claimFamilyArtPreview(d,cfg,session,family.cookies,r.id,learner,input);verified++;return json(result);
     }
     if(url.pathname.endsWith('/keep')){kept=true;return json({revisionId:r.id});}
     if(url.pathname==='/v1/jobs/fixture-job')return json({jobId:'fixture-job',status:'ready',revisionId:r.id,adapter:'mock'});
     return route.fulfill({status:404,json:{errorCode:'NOT_FOUND'}});
    }
    const filename=resolve(root,'.'+url.pathname.replace(/^\/play\//,'/').replace(/^\/$/,'/index.html'));
    if(!filename.startsWith(root+sep))throw Error('Fixture route outside build');
    let body;try{body=await readFile(filename);}catch{return route.fulfill({status:404,body:''});}
    if(extname(filename)==='.html')body=body.toString().replace('<html lang="en">','<html lang="en" data-private-beta="true" data-family-profiles=\''+JSON.stringify([owner])+'\' data-family-profile-settings=\''+JSON.stringify({[owner]:{grade:3,version:1}})+'\'>');
    return route.fulfill({body,contentType:({'.js':'text/javascript','.html':'text/html','.json':'application/json','.css':'text/css','.webp':'image/webp','.svg':'image/svg+xml'})[extname(filename)]||'application/octet-stream'});
   }catch(err){issues.push(err.message);return route.fulfill({status:500,json:{errorCode:'FIXTURE_FAILED'}});}
  });
  await context.route(previewOrigin+'/**',async route=>{
   const req=route.request();assert.equal(req.method(),'POST');
   const response=await new Promise((ok,no)=>{
    const q=request({host:'127.0.0.1',port:server.address().port,path:'/family-preview',method:'POST',headers:{host:'isolated.example',origin:req.headers().origin,'content-type':'application/x-www-form-urlencoded'}},res=>{
     const data=[];res.on('data',x=>data.push(x));res.on('end',()=>ok({status:res.statusCode,headers:res.headers,body:Buffer.concat(data)}));});q.on('error',no);q.end(req.postData());
   });
   assert.equal(response.status,200);assert.ok(!response.body.includes(source.toString('base64')));launched++;
   return route.fulfill({status:200,headers:{'content-security-policy':response.headers['content-security-policy'],'content-type':'text/html'},body:response.body});
  });
  await page.goto(app+'/play/?art=1');await page.locator('#artDrawButton').waitFor();
  const vault=await build({stdin:{contents:"export {saveDrawing} from './src/assets/private-drawings'",resolveDir:process.cwd()},bundle:true,format:'iife',globalName:'FixtureVault',write:false,define:{'import.meta.env.MODE':'"test"'}});
  await page.addScriptTag({content:vault.outputFiles[0].text});
  await page.evaluate(async({owner,label,bytes})=>{await FixtureVault.saveDrawing(owner,label,new Blob([Uint8Array.from(atob(bytes),c=>c.charCodeAt(0))],{type:'image/png'}));},{owner,label,bytes:source.toString('base64')});
  await page.reload();await page.locator('#artGrid .art-card').filter({hasText:label}).click();
  await openArtMore(page);await page.selectOption('#artGameRole','player');await page.click('#artPlanGame');
  await page.locator('#studioArtPlan').waitFor();await sendChildMessage(page,idea);
  await page.click('#studioSend');await page.waitForFunction(()=>document.getElementById('studioBuildHandoff')?.dataset.phase==='ready');
  await page.click('#studioBuildHandoffPlay');const frame=page.frameLocator('#studioRemoteHost iframe');
  await frame.locator('#game[data-assets-ready="true"]').waitFor();await frame.locator('#start').click();await frame.locator('#game[data-frames]').waitFor();
  const pixel=await frame.locator('#game').evaluate(canvas=>{
   const ctx=canvas.getContext('2d');return [125,235].map(x=>[...ctx.getImageData(x,180,1,1).data]).concat([[...ctx.getImageData(180,125,1,1).data]]);
  });
  assert.deepEqual(pixel,[[255,0,0,255],[0,0,255,255],[255,255,255,255]],'Original 2:1 drawing stays centered inside a square command');
  assert.equal(verified,1);assert.equal(launched,1);
  await page.locator('#studioKeep').click();await page.waitForFunction(id=>FG.studio.exportNotebook().sessions.some(s=>s.remoteId===id),r.id);assert.equal(kept,true);
  await page.reload();await page.locator('#page-studio').waitFor();if(!await page.locator('#studioRemoteHost iframe').count())await page.locator('#studioPlay').click();
  await frame.locator('#game[data-assets-ready="true"]').waitFor();assert.ok(verified>=2);assert.equal(admitted,1);
  await mutate('withdraw',family.id);await page.locator('#studioRemoteHost iframe').waitFor({state:'detached',timeout:35000});
  assert.deepEqual(issues,[]);
  console.log('PASS production Studio selection, role-only submission, signed preview, original pixels, proportional drawing, keep, reopen and server revocation; no provider call.');
 }finally{await browser?.close();server.closeAllConnections();await new Promise(ok=>server.close(ok));}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
