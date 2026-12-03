import assert from 'node:assert/strict';
import {createServer,type ServerOptions} from 'node:https';
import type {AddressInfo} from 'node:net';
import {chromium,webkit} from 'playwright';
import {betaFixture,fixtureKey,operator,parent,cookieHeader} from './beta-fixture';
import {randomUUID} from 'node:crypto';
import {createParentRequest,parentRequests,unlockParentRequests} from '../server/beta/requests';
import {betaRouter} from '../server/beta/router';
import {betaHosting} from '../server/beta/hosting';
import {syntheticHttpsTunnel} from './beta-https';

export async function operatorBrowser(tls:ServerOptions,engine:'chromium'|'webkit'){
 const {d,enroll}=await betaFixture(),existing=await enroll('operator-existing');
 const unlock=await unlockParentRequests(d,existing.id,{parentPassphrase:parent},existing.cookies,fixtureKey),parentCookies=existing.cookies+'; '+cookieHeader([unlock.cookie]);
 const intake=await createParentRequest(d,existing.id,{operationId:randomUUID(),kind:'support',profileId:null,topic:'saving',message:'A parent asks for help with a missing save. <script>window.unsafeSupport=true</script>'},parentCookies,fixtureKey);
 const origin=d.config.hubOrigin;
 const handler=betaRouter(d,fixtureKey,{runtime:async()=>{throw Error('Unexpected runtime request');},
  adminIdentity:async assertion=>{if(assertion!=='synthetic-iap-identity')throw Error('ADMIN_REQUIRED');return d.config.administrator.subject;},
  surface:betaHosting('dist-family-beta',d.config,'https://preview.example')});
 const server=createServer(tls,(req,res)=>{void handler(req,res);});await new Promise<void>(ok=>server.listen(0,'127.0.0.1',ok));
 const tunnel=await syntheticHttpsTunnel((server.address() as AddressInfo).port,[new URL(origin).host]);
 try{
  const browser=await (engine==='webkit'?webkit:chromium).launch({proxy:tunnel.proxy,...(engine==='chromium'&&process.env.BETA_CHROMIUM_PATH?{executablePath:process.env.BETA_CHROMIUM_PATH}:{})});
  try{
   const ctx=await browser.newContext({ignoreHTTPSErrors:true,extraHTTPHeaders:{'X-Goog-IAP-JWT-Assertion':'synthetic-iap-identity'}}),page=await ctx.newPage();
   const errors:string[]=[],requests:string[]=[];page.on('pageerror',error=>errors.push(error.message));page.on('request',req=>requests.push(req.url()));
   let lostAction='create',receiptAttempts=0;
   await page.route('**/manage/command',async route=>{
    receiptAttempts++;
    if(receiptAttempts===1)await route.abort('failed');
    else if(receiptAttempts===2)await route.fulfill({status:429,json:{errorCode:'RATE_LIMIT'}});
    else await route.continue();
   });
   await page.route('**/manage/action',async route=>{const body=route.request().postDataJSON();if(body.action===lostAction){lostAction='';await route.fetch();await route.abort('failed');}else await route.continue();});
   const confirm=async()=>{await page.getByLabel('Operator passphrase').fill(operator);await page.getByRole('button',{name:'Confirm change',exact:true}).click();await page.locator('dialog').waitFor({state:'detached'});};
   await page.goto(origin+'/manage');await page.getByRole('heading',{name:'Operations overview',exact:true}).waitFor();
   await page.getByRole('link',{name:'Families',exact:true}).click();await page.getByLabel('New family’s private contact reference').fill('operator-new');await page.getByRole('button',{name:'Create family',exact:true}).click();await confirm();
   const recovery=page.getByRole('button',{name:'Check pending command',exact:true});
   await recovery.focus();await page.keyboard.press('Enter');
   const pendingDialog=page.getByRole('dialog',{name:'Resolve the previous command',exact:true});
   await pendingDialog.getByLabel('Operator passphrase').fill(operator);
   await pendingDialog.getByRole('button',{name:'Check command result',exact:true}).click();
   await pendingDialog.getByRole('status').filter({hasText:'Too many operator confirmations'}).waitFor();
   await page.keyboard.press('Escape');await pendingDialog.waitFor({state:'hidden'});
   assert.equal(await recovery.evaluate(button=>button===document.activeElement),true,'Escape returns to the surviving pending-command trigger');
   await page.keyboard.press('Enter');await pendingDialog.getByLabel('Operator passphrase').fill(operator);
   await pendingDialog.getByRole('button',{name:'Check command result',exact:true}).click();
   await pendingDialog.waitFor({state:'hidden'});
   await page.getByRole('button',{name:'Issue or replace invitation',exact:true}).click();await confirm();await page.locator('output').waitFor();
   assert.equal((await page.locator('output').textContent())!.length,43);
   lostAction='invite';await page.getByRole('button',{name:'Issue or replace invitation',exact:true}).click();await confirm();
   await page.getByText('Invitation issuance committed.',{exact:false}).waitFor();assert.equal(await page.locator('output').count(),0,'a recovered receipt cannot disclose an invitation secret');
   await page.getByRole('button',{name:'Issue or replace invitation',exact:true}).click();await confirm();await page.locator('output').waitFor();
   await page.getByRole('button',{name:'Revoke current invitation',exact:true}).click();await confirm();
   await page.getByLabel('Family monthly limit (USD)').fill('0.21');await page.getByRole('button',{name:'Save family policy',exact:true}).click();await confirm();
   const created=await d.db.run(async tx=>{const directory=await tx.get<{ids:string[]}>(d.root+'/metadata/directory');return Promise.all(directory!.ids.map(id=>d.family(tx,id)));});
   const newly=created.find(f=>f.guardian.contactRef==='operator-new')!;assert.equal(newly.allowance,210000);assert.equal(newly.paused,true);assert.equal(newly.capabilities.adultPrivate,false);assert.ok(newly.invitation?.revokedAt);
   assert.equal(created.filter(f=>f.guardian.contactRef==='operator-new').length,1,'a lost create response cannot create another family');
   for(const destination of ['Overview','Usage and costs','Saved work','Service and access']){
    await page.getByRole('link',{name:destination,exact:true}).click();
    await page.screenshot({path:'test-results/family-beta/'+engine+'-operator-'+destination.toLowerCase().replaceAll(' ','-')+'.png',fullPage:true});
    if(destination==='Usage and costs')await page.getByRole('heading',{name:'Billing not enabled',exact:true}).waitFor();
   }
   await page.getByRole('link',{name:'Families',exact:true}).click();
   for(const [width,height] of [[1440,900],[768,1024]]){
    await page.setViewportSize({width,height});
    const layout=await page.evaluate(()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth,overflow:[...document.querySelectorAll<HTMLElement>('main *')].map(node=>({tag:node.tagName,id:node.id,text:node.textContent?.trim().slice(0,100),left:node.getBoundingClientRect().left,right:node.getBoundingClientRect().right,width:node.getBoundingClientRect().width})).filter(box=>box.left<0||box.right>innerWidth)}));
    await page.screenshot({path:'test-results/family-beta/'+engine+'-operator-'+width+'.png',fullPage:true});
    assert.ok(layout.scrollWidth<=layout.width,JSON.stringify(layout));
    assert.ok(await page.locator('.check input').evaluateAll(inputs=>inputs.every(input=>input.getBoundingClientRect().width<=24)),'Checkboxes retain their compact control box.');
   }
   await page.getByLabel('Choose a family').selectOption(existing.id);
   await page.getByRole('link',{name:'Requests',exact:true}).click();
   const caseCard=page.locator('article[data-request-id="'+intake.request.id+'"]');
   await caseCard.getByRole('heading',{name:'Help request · Received',exact:true}).waitFor();
   assert.equal(await page.evaluate(()=>Boolean((window as any).unsafeSupport)),false);
   assert.match(await caseCard.textContent()??'',/<script>window.unsafeSupport=true<\/script>/);
   await caseCard.getByText('Review request and record response',{exact:true}).click();
   await caseCard.getByLabel('Review state',{exact:true}).selectOption('awaiting-parent');
   await caseCard.getByLabel('Response for the parent',{exact:true}).fill('Please tell us whether the save was on this tablet or another device. Leave out child names and private content.');
   await caseCard.getByRole('button',{name:'Save review and response',exact:true}).click();await confirm();
   await caseCard.getByRole('heading',{name:'Help request · Waiting for the parent',exact:true}).waitFor();
   const visible=await parentRequests(d,existing.id,parentCookies,fixtureKey);assert.equal(visible.requests[0].status,'awaiting-parent');assert.match(visible.requests[0].response,/whether the save was on this tablet/);
   for(const [width,height] of [[1440,900],[768,1024]]){
    await page.setViewportSize({width,height});await page.locator('#parentRequestQueue').screenshot({path:'test-results/family-beta/'+engine+'-operator-requests-'+width+'.png'});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Request queue stays within the operator viewport.');
   }
   await caseCard.getByText('Review request and record response',{exact:true}).click();
   await caseCard.screenshot({path:'test-results/family-beta/'+engine+'-operator-request-review.png'});
   await page.getByRole('link',{name:'Families',exact:true}).click();
   await page.getByRole('button',{name:'Request family deletion',exact:true}).click();await confirm();
   await page.getByRole('heading',{name:'Deletion in progress',exact:true}).waitFor();
   for(const action of ['Resume verified family','Start credential recovery','Save family policy','Withdraw processing consent','Request family export'])assert.equal(await page.getByRole('button',{name:action,exact:true}).count(),0);
   await page.getByLabel('Independent privacy-request verification reference').fill('synthetic-owner-erasure-receipt');await page.getByRole('button',{name:'Confirm irreversible deletion',exact:true}).click();
   const deletionDialog=page.getByRole('dialog');assert.ok(await deletionDialog.getAttribute('aria-label'));
   assert.equal(await deletionDialog.locator('form').getAttribute('method'),'post');
   await deletionDialog.getByRole('button',{name:'Cancel',exact:true}).click();
   assert.equal(await page.getByRole('button',{name:'Confirm irreversible deletion',exact:true}).evaluate(button=>button===document.activeElement),true,'Cancel restores the original action without submitting it');
   const f=await d.withFamily(existing.id,async(_tx,f)=>f);assert.equal(f.request?.state,'requested');assert.equal(f.status,'suspended');
   assert.deepEqual(errors,[]);assert.ok(requests.every(url=>url.startsWith(origin+'/')),'Operations sends no third-party analytics, replay or console payloads');
   console.log(engine+' operator UI recovered lost create/invite replies without duplicate work or secret receipts, showed honest operating/billing states, handled a scoped parent response, and isolated pending deletion controls');
  }finally{await browser.close();}
 }finally{await tunnel.close();server.closeAllConnections();await new Promise<void>(ok=>server.close(()=>ok()));}
}
