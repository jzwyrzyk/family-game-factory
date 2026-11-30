import test from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {createServer,request} from 'node:http';
import type {AddressInfo} from 'node:net';
import {betaFixture,fixtureKey,operator} from './beta-fixture';
import {FixtureDocuments,type AtomicStore,type Documents} from '../server/beta/documents';
import {commandPath,type CommandReceipt,commandReceiptLifetime} from '../server/beta/operator-commands';
import {defaultCapabilities,familyOrigin,validateBeta} from '../server/beta/model';
import {betaRouter} from '../server/beta/router';

test('concurrent duplicate creation commits one family and one bounded receipt; changed reuse is refused',async()=>{
 const x=await betaFixture(),body=await x.command('create','new',{contactRef:'private-contact-reference'});
 const [first,replay]=await Promise.all([x.admin.change('test-owner',body),x.admin.change('test-owner',body)]);
 assert.equal(first.familyId,replay.familyId);assert.equal(replay.replayed,true);
 const state=await x.admin.view('test-owner');assert.equal('families' in state&&state.families?.length,1);
 await assert.rejects(x.admin.change('test-owner',{...body,params:{contactRef:'different-contact'}}),/COMMAND_ID_REUSED/);
 const receipt=await x.d.db.run(tx=>tx.get<CommandReceipt>(commandPath(x.d,'test-owner',body.commandId)));
 assert.equal(receipt?.status,'completed');
 const serialized=JSON.stringify(receipt);for(const secret of [operator,'private-contact-reference','different-contact'])assert.ok(!serialized.includes(secret));
 for(const call of [()=>x.admin.change('not-the-owner',body),()=>x.admin.commandStatus('not-the-owner',{commandId:body.commandId,passphrase:operator}),()=>x.admin.overview('not-the-owner'),()=>x.admin.audit('not-the-owner')])await assert.rejects(call,/ADMIN_REQUIRED/);
 await assert.rejects(x.admin.change('test-owner',{...body,commandId:undefined}),/COMMAND_IDENTITY_REQUIRED/);
});

test('lost invitation response resolves a committed receipt without retaining or rotating its secret',async()=>{
 const x=await betaFixture(),created=await x.mutate('create','new',{contactRef:'invitation-review'}),id=created.familyId!;
 const command=await x.command('invite',id),first=await x.admin.change('test-owner',command);
 assert.equal(first.invitation?.length,43);
 const before=await x.d.withFamily(id,async(_tx,f)=>f.invitation);
 const replay=await x.admin.change('test-owner',command),lookup=await x.admin.commandStatus('test-owner',{commandId:command.commandId,passphrase:operator});
 assert.equal(replay.invitation,undefined);assert.equal(replay.invitationUnavailable,true);assert.equal(lookup.status,'completed');
 assert.deepEqual(await x.d.withFamily(id,async(_tx,f)=>f.invitation),before);
 const receipt=await x.d.db.run(tx=>tx.get(commandPath(x.d,'test-owner',command.commandId)));
 const audit=await x.admin.audit('test-owner');
 assert.ok(!JSON.stringify([receipt,audit]).includes(first.invitation!));assert.ok(!JSON.stringify([receipt,audit]).includes(operator));
 const replacement=await x.mutate('invite',id);assert.notEqual(replacement.invitation,first.invitation);
});

test('stale reviews and invalid late fields cannot partly apply policies or stopped jobs',async()=>{
 const x=await betaFixture(),a=await x.enroll('policy-reviewed');
 const params={capabilities:defaultCapabilities(),monthlyCents:20,paused:true,generationPaused:true};
 const stale=await x.command('policy',a.id,params);
 await x.mutate('policy',a.id,{...params,monthlyCents:30});
 await assert.rejects(x.admin.change('test-owner',stale),/COMMAND_VERSION_CONFLICT/);
 assert.equal((await x.d.withFamily(a.id,async(_tx,f)=>f)).allowance,300000);
 await x.d.repository(a.id).transaction(s=>{s.jobs.push({id:randomUUID(),familyId:a.id,gameId:'synthetic',baseRevisionId:null,prompt:'never in metrics',clientRequestId:randomUUID(),status:'queued',adapter:'mock',maxUnits:0,usedUnits:0,retryCount:0});});
 const invalid=await x.command('policy',a.id,{...params,monthlyCents:-1});
 await assert.rejects(x.admin.change('test-owner',invalid),/INVALID_AMOUNT/);
 assert.equal((await x.d.repository(a.id).snapshot()).jobs[0].status,'queued');
 const status=await x.admin.commandStatus('test-owner',{commandId:invalid.commandId,passphrase:operator});
 assert.equal(status.status,'refused');assert.equal('errorCode' in status&&status.errorCode,'INVALID_AMOUNT');
});

test('atomic cancellation fences late commands; receipt expiry cannot make an old command executable',async()=>{
 const x=await betaFixture(),now=Date.now(),body=await x.command('create','new',{contactRef:'cancelled-creation'},now);
 const cancel={commandId:body.commandId,action:body.action,target:body.target,passphrase:operator,cancelIfMissing:true};
 assert.equal((await x.admin.commandStatus('test-owner',{commandId:body.commandId,passphrase:operator},now)).status,'not-found');
 const result=await x.admin.commandStatus('test-owner',cancel,now);assert.equal('errorCode' in result&&result.errorCode,'COMMAND_CANCELLED');
 await assert.rejects(x.admin.change('test-owner',body,now),/COMMAND_CANCELLED/);
 let state=await x.admin.view('test-owner');assert.equal('families' in state&&state.families?.length,0);
 const later=now+commandReceiptLifetime+86400000;
 assert.equal((await x.admin.commandStatus('test-owner',{commandId:body.commandId,passphrase:operator},later)).status,'not-found');
 await assert.rejects(x.admin.change('test-owner',body,later),/COMMAND_VERSION_CONFLICT/);
 state=await x.admin.view('test-owner',undefined,later);assert.equal('families' in state&&state.families?.length,0);
 const fresh=await x.command('create','new',{contactRef:'completed-before-cancel'},later),completed=await x.admin.change('test-owner',fresh,later);
 const already=await x.admin.commandStatus('test-owner',{...cancel,commandId:fresh.commandId},later);
 assert.equal(already.status,'completed');assert.equal('familyId' in already&&already.familyId,completed.familyId);
 await assert.rejects(x.admin.commandStatus('test-owner',{...cancel,commandId:fresh.commandId,action:'platform',target:'platform'},later),/COMMAND_ID_REUSED/);
});

class RetryingStore implements AtomicStore {
 readonly inner=new FixtureDocuments();retryCommand=false;
 async run<T>(operation:(tx:Documents)=>Promise<T>,_readOnly?:boolean):Promise<T>{
  const retry=Error('synthetic transaction retry');
  const run=()=>this.inner.run(async tx=>{
   let wrote=false,command=false;
   const wrapped:Documents={...tx,
    get:async path=>{assert.equal(wrote,false,'all native reads precede writes');return tx.get(path);},
    page:async(path,after,limit)=>{assert.equal(wrote,false,'all native queries precede writes');return tx.page(path,after,limit);},
    set:(path,value)=>{wrote=true;tx.set(path,value);},delete:path=>{wrote=true;tx.delete(path);},
    create:(path,value)=>{wrote=true;command||=path.includes('/operatorCommands/');tx.create(path,value);}};
   const result=await operation(wrapped);if(command&&this.retryCommand){this.retryCommand=false;throw retry;}return result;
  });
  try{return await run();}catch(error){if(error!==retry)throw error;return run();}
 }
}
test('transaction callback retry preserves one command outcome and Firestore read-before-write ordering',async()=>{
 const store=new RetryingStore(),x=await betaFixture(store),body=await x.command('create','new',{contactRef:'transaction-retry'});
 store.retryCommand=true;const result=await x.admin.change('test-owner',body);
 const state=await x.admin.view('test-owner');assert.equal('families' in state&&state.families?.length,1);
 assert.equal((await x.admin.change('test-owner',body)).familyId,result.familyId);
});

test('operational counts reconcile committed states while unknown coverage and forbidden payloads stay explicit',async()=>{
 const x=await betaFixture(),a=await x.enroll('observed-family'),b=await x.mutate('create','new',{contactRef:'unobserved-family'});
 const canary='PRIVATE_CHILD_CONTENT_MUST_NEVER_REACH_OPERATIONS';
 await x.d.repository(a.id).transaction(s=>{
  for(const status of ['ready','failed','queued'] as const)s.jobs.push({id:randomUUID(),familyId:a.id,gameId:'synthetic',baseRevisionId:null,prompt:canary,clientRequestId:randomUUID(),status,adapter:'mock',maxUnits:0,usedUnits:0,retryCount:0});
 });
 x.d.config.continuity={enabled:true,nativeArtworkCopies:true,notice:'synthetic-copies',domains:['artwork']};
 await x.d.db.run(async tx=>{
  const month=new Date().toISOString().slice(0,7);
  tx.set(x.d.root+'/usage/'+month,{used:10,reserved:20,secret:canary});
  tx.set(x.d.path(a.id)+'/usage/'+month,{used:10,reserved:20,secret:canary});
  tx.set(x.d.path(a.id)+'/metadata/request-activity',{open:1});
  tx.set(x.d.path(a.id)+'/metadata/artwork-health',{schema:'jems.artwork-health.v1',updatedAt:Date.now(),profilesCovered:1,snapshots:2,originals:3,bytes:100,pendingCount:0,lastVerifiedAt:Date.now(),recovery:{state:'unknown',lastVerifiedAt:null,content:canary},content:canary});
 });
 const overview=await x.admin.overview('test-owner');
 assert.equal(overview.outcomes.familiesObserved,1);assert.equal(overview.outcomes.familiesTotal,2);
 assert.deepEqual(overview.outcomes.retainedJobs,{draft:0,queued:1,building:0,testing:0,ready:1,failed:1,cancelled:0});
 assert.equal(overview.families.find(f=>f.id===b.familyId)!.operations,null);
 assert.equal(overview.families.find(f=>f.id===b.familyId)!.artwork.state,'unknown');
 assert.match(overview.families.find(f=>f.id===a.id)!.nextStep,/Review 1 open parent request/);
 assert.equal(overview.billing.state,'not-enabled');assert.equal(overview.productActivity.state,'unavailable');
 assert.ok(!JSON.stringify(overview).includes(canary));assert.ok(!JSON.stringify(await x.admin.audit('test-owner')).includes(canary));
 await assert.rejects(x.d.repository(a.id).transaction(s=>{s.jobs[0].status='cancelled';throw Error('do not commit');}),/do not commit/);
 assert.equal((await x.admin.overview('test-owner')).outcomes.retainedJobs.ready,1);
 assert.throws(()=>validateBeta({...x.d.config,continuity:{...x.d.config.continuity!,nativeArtworkCopies:'true' as never}},'household'),/STORAGE_POLICY_REQUIRED/);
});

test('operator HTTP reads and command lookup retain IAP, exact origin and private-host boundaries',async()=>{
 const x=await betaFixture(),a=await x.enroll('http-operator');
 const handler=betaRouter(x.d,fixtureKey,{runtime:async()=>{throw Error('UNEXPECTED');},adminIdentity:async assertion=>{if(assertion!=='synthetic-operator')throw Error('ADMIN_REQUIRED');return 'test-owner';}});
 const server=createServer((req,res)=>{void handler(req,res);});await new Promise<void>(resolve=>server.listen(0,'127.0.0.1',resolve));
 const call=(path:string,body?:unknown,identity='synthetic-operator',host=new URL(x.d.config.hubOrigin).host,origin=x.d.config.hubOrigin)=>new Promise<{status:number;body:any}>((resolve,reject)=>{
  const req=request({host:'127.0.0.1',port:(server.address() as AddressInfo).port,path,method:body===undefined?'GET':'POST',headers:{Host:host,Origin:origin,'X-Goog-IAP-JWT-Assertion':identity,'Content-Type':'application/json','X-Factory-Request':'1'}},res=>{let data='';res.on('data',chunk=>data+=chunk);res.on('end',()=>resolve({status:res.statusCode!,body:JSON.parse(data)}));});req.on('error',reject);req.end(body===undefined?undefined:JSON.stringify(body));
 });
 try{
  for(const path of ['/manage/overview','/manage/audit']){assert.equal((await call(path)).status,200);assert.equal((await call(path,undefined,'forged')).status,403);assert.notEqual((await call(path,undefined,'synthetic-operator',new URL(familyOrigin(x.d.config,a.id)).host)).status,200);}
  const body=await x.command('create','new',{contactRef:'http-command'});
  assert.equal((await call('/manage/action',body,'synthetic-operator',new URL(x.d.config.hubOrigin).host,'https://other.example')).status,403);
  const saved=await call('/manage/action',body);assert.equal(saved.status,200);
  assert.equal((await call('/manage/command',{commandId:body.commandId,passphrase:operator})).body.status,'completed');
  assert.equal((await call('/manage/action',{...body,params:{contactRef:'changed-command'}})).status,409);
 }finally{server.closeAllConnections();await new Promise<void>(resolve=>server.close(()=>resolve()));}
});
