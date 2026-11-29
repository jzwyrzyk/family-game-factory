import test from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {createServer,request} from 'node:http';
import type {AddressInfo} from 'node:net';
import {betaFixture,cookieHeader,fixtureKey,parent as passphrase,operator} from './beta-fixture';
import {createParentRequest,parentRequests,parentAccount,renameParentDevice,unlockParentRequests,lockBetaParent,coverageKinds,type Coverage} from '../server/beta/requests';
import {internalCookies,metadataParent,requirePlay} from '../server/beta/access';
import {cookieValue} from '../server/trusted-devices';
import {signSession,verifySession} from '../server/pipeline/auth';
import {betaRouter} from '../server/beta/router';
import {exportReceiptPage,authorizeFamilyExport,unlockFamilyExport} from '../server/beta/portability';
import {familyOrigin} from '../server/beta/model';

async function fixture(){
 const base=await betaFixture(),a=await base.enroll('requests-a'),b=await base.enroll('requests-b');
 const child=randomUUID(),sibling=randomUUID();
 await base.d.withFamily(a.id,async(tx,f)=>{f.profiles=[child,sibling];tx.set(base.d.path(a.id),f);});
 const session=verifySession(cookieValue(internalCookies(a.cookies),'factory_session'),fixtureKey);
 const raw=a.cookies+'; __Host-factory_parent='+signSession({...session,subject:'family-parent',role:'parent',expiresAt:Date.now()+900000},fixtureKey);
 return {...base,a,b,child,sibling,session,raw};
}
const input=(extra:Record<string,unknown>={})=>({operationId:randomUUID(),kind:'support',profileId:null,topic:'saving',message:'A parent-written synthetic problem.',...extra});
const evidence=():Coverage=>Object.fromEntries(coverageKinds.map(k=>[k,'verified'])) as Coverage;
const review=(requestId:string,expectedVersion=1,extra:Record<string,unknown>={})=>({requestId,expectedVersion,status:'in-review',outcome:null,receipt:null,response:'',coverage:null,fulfillmentRequestId:null,...extra});

test('intake is parent-only, scope-bound, strictly shaped and idempotent without changing child records',async()=>{
 const x=await fixture(),body=input({kind:'deletion',profileId:x.child,topic:'privacy'});
 await assert.rejects(createParentRequest(x.d,x.a.id,body,x.a.cookies,fixtureKey));
 await assert.rejects(createParentRequest(x.d,x.a.id,body,x.b.cookies,fixtureKey));
 await assert.rejects(createParentRequest(x.d,x.a.id,{...body,profileId:randomUUID()},x.raw,fixtureKey),/FORBIDDEN/);
 for(const bad of [{...body,transcript:'never accepted'},{...body,kind:'delete-everything'},{...body,message:'x'.repeat(1001)},{...body,message:'bad\u0000text'}]){
  await assert.rejects(createParentRequest(x.d,x.a.id,bad,x.raw,fixtureKey),/INVALID_REQUEST/);
 }
 const [a,b]=await Promise.all([1,2].map(()=>createParentRequest(x.d,x.a.id,body,x.raw,fixtureKey)));
 assert.equal(a.request.id,b.request.id);assert.equal([a,b].filter(x=>x.duplicate).length,1);
 await assert.rejects(createParentRequest(x.d,x.a.id,{...body,message:'Changed scope'},x.raw,fixtureKey),/REQUEST_OPERATION_REUSED/);
 const state=await x.d.withFamily(x.a.id,async(_tx,f)=>f);
 assert.deepEqual(state.profiles,[x.child,x.sibling]);assert.equal(state.status,'active');assert.equal(state.request,undefined);
 const list=await parentRequests(x.d,x.a.id,x.raw,fixtureKey);
 assert.equal(list.requests.length,1);assert.match(list.requests[0].nextStep,/No data has been erased/);
 assert.equal(list.requests[0].message,body.message);assert.ok(list.requests[0].reference.startsWith('JEMS-'));
 assert.equal(list.operatorContact,x.d.config.operatorContact);assert.equal('receiptDigest'in list.requests[0],false);
 const audit=await x.d.db.run(tx=>tx.page(x.d.path(x.a.id)+'/request-events','',20));
 assert.ok(!JSON.stringify(audit).includes(body.message));
});

test('requests-only unlock survives processing suspension, persists failed guesses and cannot become parent management',async()=>{
 const x=await fixture();await x.mutate('suspend',x.a.id);
 await x.mutate('platform','platform',{invitations:false,participation:false,stop:true,monthlyCents:0});
 await assert.rejects(unlockParentRequests(x.d,x.a.id,{parentPassphrase:'wrong synthetic passphrase'},x.a.cookies,fixtureKey),/INVALID_PARENT_ACCESS/);
 assert.equal((await x.d.repository(x.a.id).snapshot()).parentAuth![x.a.id].failedAttempts,1);
 const unlocked=await unlockParentRequests(x.d,x.a.id,{parentPassphrase:passphrase},x.a.cookies,fixtureKey);
 const raw=x.a.cookies+'; '+cookieHeader([unlocked.cookie]);
 assert.equal((await createParentRequest(x.d,x.a.id,input({kind:'export',topic:'privacy'}),raw,fixtureKey)).request.kind,'export');
 await assert.rejects(parentAccount(x.d,x.a.id,raw,fixtureKey),/PAUSED/);
 await assert.rejects(requirePlay(x.d,x.a.id,raw,fixtureKey,'check'),/PAUSED/);
 await assert.rejects(parentRequests(x.d,x.a.id,raw,fixtureKey,'',unlocked.expiresAt+1));
 const renamed=raw.replace('__Host-jems-requests=','__Host-factory_parent=');
 await assert.rejects(x.d.withFamily(x.a.id,(tx,f)=>metadataParent(x.d,tx,f,renamed,fixtureKey)));
 await x.mutate('revoke',x.a.id);await assert.rejects(parentRequests(x.d,x.a.id,raw,fixtureKey),/PAUSED/);
});

test('operator updates require exact family/version and scoped external completion evidence',async()=>{
 const x=await fixture(),created=await createParentRequest(x.d,x.a.id,input({kind:'deletion',profileId:x.child,topic:'privacy'}),x.raw,fixtureKey),id=created.request.id;
 await assert.rejects(x.admin.change('not-the-operator',{}),/ADMIN_REQUIRED/);
 await assert.rejects(x.mutate('review-request',x.b.id,review(id)),/NOT_FOUND/);
 await x.mutate('review-request',x.a.id,review(id));
 await assert.rejects(x.mutate('review-request',x.a.id,review(id)),/REQUEST_VERSION_CONFLICT/);
 const complete=review(id,2,{status:'closed',outcome:'fulfilled',receipt:'scoped-manual-external-proof',response:'Verified scope is recorded privately; independently held copies were addressed.',coverage:evidence()});
 await assert.rejects(x.mutate('review-request',x.a.id,{...complete,coverage:null}),/VERIFICATION_REQUIRED/);
 await assert.rejects(x.mutate('review-request',x.a.id,{...complete,coverage:{...evidence(),backups:'remaining'}}),/VERIFICATION_REQUIRED/);
 await x.mutate('review-request',x.a.id,complete);
 const list=await parentRequests(x.d,x.a.id,x.raw,fixtureKey);assert.equal(list.requests[0].outcome,'fulfilled');
 assert.match(list.requests[0].nextStep,/verified response for the scope shown/);assert.doesNotMatch(list.requests[0].nextStep,/all data.*deleted/i);
 // Recording the externally verified response cannot silently delete siblings or invent an automatic child erasure.
 assert.deepEqual(await x.d.withFamily(x.a.id,async(_tx,f)=>f.profiles),[x.child,x.sibling]);
 const other=await createParentRequest(x.d,x.a.id,input(),x.raw,fixtureKey);
 await assert.rejects(x.mutate('review-request',x.a.id,review(other.request.id,1,{status:'closed',outcome:'fulfilled',receipt:complete.receipt,response:'A support reply.'})),/RECEIPT_REUSED/);
});

test('whole-family fulfillment cannot substitute a review click for existing export or erasure execution',async()=>{
 const x=await fixture(),created=await createParentRequest(x.d,x.a.id,input({kind:'deletion',topic:'privacy'}),x.raw,fixtureKey),id=created.request.id;
 const complete=review(id,1,{status:'closed',outcome:'fulfilled',receipt:'whole-family-external-proof',response:'Review completion.',coverage:evidence()});
 await assert.rejects(x.mutate('review-request',x.a.id,complete),/VERIFICATION_REQUIRED/);
 await x.mutate('request-deletion',x.a.id);
 const requestId=(await x.d.withFamily(x.a.id,async(_tx,f)=>f.request))!.id;
 await x.mutate('review-request',x.a.id,review(id,1,{fulfillmentRequestId:requestId}));
 await assert.rejects(x.mutate('review-request',x.a.id,{...complete,expectedVersion:2,fulfillmentRequestId:requestId}),/VERIFICATION_REQUIRED/);
 await x.mutate('confirm-deletion',x.a.id,{requestId,receipt:'verified-family-executor-case'});
 await assert.rejects(x.mutate('review-request',x.a.id,{...complete,expectedVersion:2,fulfillmentRequestId:requestId}),/VERIFICATION_REQUIRED/);
 const family=await x.d.withFamily(x.a.id,async(_tx,f)=>f);
 assert.equal(family.request!.state,'deleting');assert.equal(family.request!.parentRequestId,id);
});

test('approved exports include parent-authored requests and events but not private verification digests',async()=>{
 const x=await fixture(),created=await createParentRequest(x.d,x.a.id,input(),x.raw,fixtureKey);
 await x.mutate('review-request',x.a.id,review(created.request.id,1,{status:'closed',outcome:'fulfilled',receipt:'external-support-response',response:'The parent received a verified response.'}));
 const data=await x.d.withFamily(x.a.id,(tx,f)=>exportReceiptPage(tx,x.d.path(x.a.id),f,'requests',''));
 assert.equal(data.rows.length,1);assert.match(JSON.stringify(data),/parent-written synthetic problem/);
 assert.ok(!JSON.stringify(data).includes('receiptDigest'));assert.ok(!JSON.stringify(data).includes('external-support-response'));
 const events=await x.d.withFamily(x.a.id,(tx,f)=>exportReceiptPage(tx,x.d.path(x.a.id),f,'request-events',''));
 assert.equal(events.rows.length,2);assert.ok(!JSON.stringify(events).includes('parent-written'));
});

test('operator pagination retains access to an older open request behind newer closed cases',async()=>{
 const x=await fixture(),start=Date.now();
 const oldest=await createParentRequest(x.d,x.a.id,input(),x.raw,fixtureKey,start);
 for(let i=1;i<=20;i++){
  const now=start+Math.floor(i/5)*61000+i*100;
  const record=await createParentRequest(x.d,x.a.id,input(),x.raw,fixtureKey,now);
  await x.admin.change(x.d.config.administrator.subject,{action:'review-request',target:x.a.id,confirm:'review-request '+x.a.id,passphrase:operator,
   params:review(record.request.id,1,{status:'closed',outcome:'cancelled'})},now);
 }
 const now=start+300000,first=await x.admin.requestPage(x.d.config.administrator.subject,{familyId:x.a.id,after:''},now);
 assert.equal(first.requests.length,20);assert.ok(first.next);assert.ok(first.requests.every(r=>r.id!==oldest.request.id&&r.status==='closed'));
 const next=await x.admin.requestPage(x.d.config.administrator.subject,{familyId:x.a.id,after:first.next},now);
 assert.equal(next.requests.length,1);assert.equal(next.requests[0].id,oldest.request.id);assert.equal(next.requests[0].status,'received');assert.equal(next.next,null);
 await assert.rejects(x.admin.requestPage('not-the-operator',{familyId:x.a.id,after:first.next},now),/ADMIN_REQUIRED/);
 await assert.rejects(x.admin.requestPage(x.d.config.administrator.subject,{familyId:x.a.id,after:'../other-family'},now),/INVALID_REQUEST_CURSOR/);
 const other=await x.admin.requestPage(x.d.config.administrator.subject,{familyId:x.b.id,after:first.next},now);assert.deepEqual(other.requests,[]);
});

test('device labels remain scoped and parent lock revokes copied management, request and export proofs while preserving play',async()=>{
 const x=await fixture(),unlocked=await unlockParentRequests(x.d,x.a.id,{parentPassphrase:passphrase},x.a.cookies,fixtureKey);
 const requestRaw=x.raw+'; '+cookieHeader([unlocked.cookie]);
 await x.mutate('request-export',x.a.id);let family=await x.d.withFamily(x.a.id,async(_tx,f)=>f);
 await x.mutate('release-export',x.a.id,{requestId:family.request!.id,receipt:'external-export-verification'});
 const exported=await unlockFamilyExport(x.d,x.a.id,{parentPassphrase:passphrase},x.a.cookies,fixtureKey),exportRaw=x.a.cookies+'; '+cookieHeader([exported.cookie]);
 let account=await parentAccount(x.d,x.a.id,x.raw,fixtureKey);assert.ok(account.devices.some(d=>d.current&&typeof d.lastSeenAt==='number'));
 await renameParentDevice(x.d,x.a.id,{deviceId:x.session.deviceId,name:'Kitchen tablet'},x.raw,fixtureKey);
 account=await parentAccount(x.d,x.a.id,x.raw,fixtureKey);assert.equal(account.devices.find(x=>x.current)!.name,'Kitchen tablet');
 const otherDevice=(await x.d.repository(x.b.id).snapshot()).devices![0].id;
 await assert.rejects(renameParentDevice(x.d,x.a.id,{deviceId:otherDevice,name:'Other tablet'},x.raw,fixtureKey),/NOT_FOUND/);
 const cleared=await lockBetaParent(x.d,x.a.id,x.raw,fixtureKey);assert.ok(cleared.every(c=>c.includes('Max-Age=0')));
 await assert.rejects(parentAccount(x.d,x.a.id,x.raw,fixtureKey));
 await assert.rejects(parentRequests(x.d,x.a.id,requestRaw,fixtureKey),/PARENT_UNLOCK_REQUIRED/);
 family=await x.d.withFamily(x.a.id,async(_tx,f)=>f);
 const policy=await x.d.db.run(tx=>x.d.policy(tx));
 assert.throws(()=>authorizeFamilyExport(family,policy,x.session,exportRaw,fixtureKey,Date.now(),1),/FORBIDDEN/);
 assert.equal((await requirePlay(x.d,x.a.id,x.a.cookies,fixtureKey,'check')).familyId,x.a.id);
 const fresh=await unlockParentRequests(x.d,x.a.id,{parentPassphrase:passphrase},x.a.cookies,fixtureKey);
 assert.ok((await parentRequests(x.d,x.a.id,x.a.cookies+'; '+cookieHeader([fresh.cookie]),fixtureKey)).parentExpiresAt>Date.now());
});

test('a current parent grant can revoke itself after designer expiry without granting anonymous lock success',async()=>{
 const x=await fixture(),now=Date.now();
 const expiredDesigner=signSession({...x.session,expiresAt:now-1},fixtureKey);
 const raw=x.raw.replace(/__Host-factory_session=[^;]+/,'__Host-factory_session='+expiredDesigner);
 await assert.rejects(parentAccount(x.d,x.a.id,raw,fixtureKey,now),/UNAUTHENTICATED/);
 await assert.rejects(lockBetaParent(x.d,x.a.id,undefined,fixtureKey,now),/UNAUTHENTICATED/);
 await lockBetaParent(x.d,x.a.id,raw,fixtureKey,now);
 await assert.rejects(parentAccount(x.d,x.a.id,x.raw,fixtureKey,now),/FORBIDDEN/);
 await assert.rejects(lockBetaParent(x.d,x.a.id,raw,fixtureKey,now),/FORBIDDEN/);
 assert.equal((await x.d.repository(x.a.id).snapshot()).devices![0].parentVersion,1);
});

test('HTTP intake rejects missing parent authority, cross-origin posts, unexpected data and repeated changed operation IDs',async()=>{
 const x=await fixture(),handler=betaRouter(x.d,fixtureKey,{runtime:async()=>async(_req,res)=>{res.writeHead(404);res.end();}}),server=createServer((req,res)=>void handler(req,res));
 await new Promise<void>(ok=>server.listen(0,'127.0.0.1',ok));
 try{
  const base='http://127.0.0.1:'+(server.address() as AddressInfo).port,origin=familyOrigin(x.d.config,x.a.id),host=new URL(origin).host;
  const send=(body:unknown,cookies=x.raw,requestOrigin=origin)=>new Promise<{status:number;body:any}>((ok,no)=>{
   const req=request(base+'/entry/requests',{method:'POST',headers:{host,origin:requestOrigin,'content-type':'application/json','x-factory-request':'1',cookie:cookies}},res=>{let body='';res.on('data',chunk=>body+=chunk);res.on('end',()=>ok({status:res.statusCode!,body:JSON.parse(body)}));});req.on('error',no);req.end(JSON.stringify(body));
  });
  const body=input();assert.equal((await send(body,x.a.cookies)).status,401);assert.equal((await send(body,x.raw,'https://untrusted.example')).status,403);
  assert.equal((await send({...body,attachment:'not-accepted'})).status,400);
  assert.equal((await send(body)).status,200);assert.equal((await send(body)).body.duplicate,true);
  assert.equal((await send({...body,message:'different'})).status,409);
 }finally{server.closeAllConnections();await new Promise<void>(ok=>server.close(()=>ok()));}
});
