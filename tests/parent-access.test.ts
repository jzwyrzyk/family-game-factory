import assert from 'node:assert/strict';
import {test} from 'node:test';
import {ParentAccessController,ParentAccessError} from '../src/parent/access';
import {MemoryRepository} from '../server/pipeline/repository';
import {assertParentSession,lockParentSession} from '../server/trusted-devices';
import {PARENT_PRIVACY_NOTICE_VERSION,submitParentPrivacyChoice} from '../server/privacy/parent-consent';
import {CoachService} from '../server/coach/service';
import type {Repository} from '../server/pipeline/types';

const deferred=<T>()=>{let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};};
const phrase='synthetic parent passphrase';
function fixture(beta=false){
 let now=1_800_000_000_000,owner='child-one',revoked=false;
 const calls:string[]=[];
 const api=async(path:string)=>{calls.push(path);if(path.endsWith('/unlock'))return {unlocked:true,expiresAt:now+900000};
  if(path.endsWith('/lock')||path==='/entry/parent-lock'){revoked=true;return {locked:true};}
  if(revoked)throw Error('FORBIDDEN');return {devices:[],parentExpiresAt:now+900000};};
 const controller=new ParentAccessController({beta:()=>beta,owner:()=>owner,betaApi:api,now:()=>now});
 return {controller,api,calls,revoke:()=>{revoked=true;},advance:(ms:number)=>{now+=ms;},owner:(next:string)=>{owner=next;controller.ownerChanged();},now:()=>now};
}
test('local-device confirmation is explicit and never substitutes for a connected or beta grant',async()=>{
 const local=fixture();assert.equal((await local.controller.check()).mode,'loading');
 await assert.rejects(local.controller.require('read local reports'),/still opening/);
 local.controller.configure({mode:'local'});
 await assert.rejects(local.controller.require('read local reports'),/does not verify an adult/);
 local.controller.confirmLocal();assert.equal((await local.controller.require('read local reports')).scope,'local-device');
 const beta=fixture(true);beta.controller.configure({mode:'local'});
 assert.equal((await beta.controller.check()).mode,'remote');assert.throws(()=>beta.controller.confirmLocal(),ParentAccessError);
 beta.revoke();await assert.rejects(beta.controller.unlock(phrase),/parent passphrase/);
 assert.equal((await beta.controller.check()).unlocked,false);
});
test('remote mode requires the live family parent endpoint, with bounded expiry and no developer-session substitute',async()=>{
 const f=fixture();f.controller.configure({mode:'remote',api:f.api});
 assert.throws(()=>f.controller.confirmLocal(),ParentAccessError);
 await f.controller.unlock(phrase);const grant=await f.controller.require('download my copy');
 assert.equal(grant.scope,'verified-family');assert.deepEqual(f.calls,['/v1/devices/unlock','/v1/devices','/v1/devices']);
 const invalid=fixture();invalid.controller.configure({mode:'remote',api:async()=>({active:true,expiresAt:invalid.now()+900000})});
 await assert.rejects(invalid.controller.unlock(phrase),/could not be checked/);
 assert.equal((await invalid.controller.check()).unlocked,false);
});
test('a revoked remote parent grant stops an already-prepared download',async()=>{
 const f=fixture();f.controller.configure({mode:'remote',api:f.api});await f.controller.unlock(phrase);
 const grant=await f.controller.require('download');f.revoke();
 await assert.rejects(grant.recheck(),/parent passphrase/);assert.throws(grant.assertCurrent,/changed/);
});
test('a server clock ahead of the browser does not lengthen the local fifteen-minute view',async()=>{
 const f=fixture(),serverExpiry=f.now()+3600000;
 f.controller.configure({mode:'remote',api:async path=>path.endsWith('/unlock')?{unlocked:true,expiresAt:serverExpiry}:{devices:[],parentExpiresAt:serverExpiry}});
 const state=await f.controller.unlock(phrase);assert.equal(state.expiresAt,f.now()+900000);
 f.advance(900000);assert.equal((await f.controller.check()).unlocked,false);
});
test('parent lock waits for an outstanding unlock response before revoking it and cannot reopen from that response',async()=>{
 const f=fixture(),answer=deferred<any>();let locked=false;
 f.controller.configure({mode:'remote',api:async path=>{
  if(path.endsWith('/unlock'))return answer.promise;
  if(path.endsWith('/lock')){locked=true;return {locked:true};}
  return {devices:[]};
 }});
 const opening=f.controller.unlock(phrase),rejected=assert.rejects(opening,/changed/);
 const closing=f.controller.lock();await Promise.resolve();assert.equal(locked,false);
 await assert.rejects(f.controller.unlock(phrase),/changed/);
 answer.resolve({unlocked:true,expiresAt:f.now()+900000});await rejected;await closing;
 assert.equal(locked,true);assert.equal((await f.controller.check()).unlocked,false);
});
test('a late status response cannot revive closed access or authorize a previous player',async()=>{
 const f=fixture();let delayed=false;const answer=deferred<any>();
 f.controller.configure({mode:'remote',api:path=>delayed&&path==='/v1/devices'?answer.promise:f.api(path)});
 await f.controller.unlock(phrase);delayed=true;const checking=f.controller.check();
 f.owner('child-two');answer.resolve({devices:[]});
 assert.equal((await checking).unlocked,false);
 delayed=false;const grant=await f.controller.require('download');await f.controller.lock();
 assert.throws(grant.assertCurrent,/changed/);
});
test('an unlock arriving after an owner change or another-tab close revokes its unadopted cookie',async()=>{
 for(const reason of ['owner','other-tab'] as const){
  const f=fixture(),answer=deferred<any>();let revocations=0;
  f.controller.configure({mode:'remote',api:async path=>{
   if(path.endsWith('/unlock'))return answer.promise;
   if(path.endsWith('/lock')){revocations++;return {locked:true};}
   return {devices:[]};
  }});
  const opening=f.controller.unlock(phrase),rejected=assert.rejects(opening,/changed/);
  if(reason==='owner')f.owner('child-two');else f.controller.closeLocal();
  answer.resolve({unlocked:true,expiresAt:f.now()+900000});await rejected;
  assert.equal(revocations,1,reason);assert.equal((await f.controller.check()).unlocked,false);
 }
});
test('owner changes and expiry invalidate captured local work without silently carrying permission into another operation',async()=>{
 const f=fixture();f.controller.configure({mode:'local'});f.controller.confirmLocal();
 const old=await f.controller.require('clear observations');f.owner('child-two');assert.throws(old.assertCurrent,/changed/);
 const next=await f.controller.require('download');f.advance(900000);assert.throws(next.assertCurrent,/changed/);
 assert.equal((await f.controller.check()).unlocked,false);
});
test('sensitive handlers share an installed parent prompt and cancellation has no grant',async()=>{
 const f=fixture(),decision=deferred<boolean>();f.controller.configure({mode:'local'});let prompts=0;
 f.controller.setPrompt(async()=>{prompts++;return decision.promise;});
 const first=f.controller.require('read a report'),second=f.controller.require('save a copy');
 await Promise.resolve();assert.equal(prompts,1);f.controller.confirmLocal();decision.resolve(true);
 assert.equal((await first).scope,'local-device');assert.equal((await second).scope,'local-device');
 await f.controller.lock();f.controller.setPrompt(async()=>false);await assert.rejects(f.controller.require('clear'),/cancelled/);
});
test('a failed server lock closes the local surface and reports that online revocation is unconfirmed',async()=>{
 const f=fixture();f.controller.configure({mode:'remote',api:async path=>{if(path.endsWith('/lock'))throw Error('OFFLINE');return f.api(path);}});
 await f.controller.unlock(phrase);const grant=await f.controller.require('download');
 await assert.rejects(f.controller.lock(),/confirm that online parent access has ended/);
 assert.equal((await f.controller.check()).unlocked,false);assert.throws(grant.assertCurrent,/changed/);
});
test('versioned parent authorization rejects lock races inside privacy and receipt-erasure transactions',async()=>{
 const now=Date.now(),repo=new MemoryRepository(),session={familyId:'synthetic-family',deviceId:'synthetic-device',subject:'family-parent',role:'parent' as const,expiresAt:now+900000};
 await repo.transaction(s=>{s.devices=[{id:session.deviceId,familyId:session.familyId,name:'Synthetic fixture',secretHash:'0'.repeat(64),rotation:0,createdAt:now,lastSeenAt:now,expiresAt:now+86400000}];return true;});
 assertParentSession(await repo.snapshot(),session,session,now);
 let beforeWrite=true;
 const raced:Repository={snapshot:()=>repo.snapshot(),transaction:async update=>{
  if(beforeWrite){beforeWrite=false;await repo.transaction(s=>{lockParentSession(s,session,now);return true;});}
  return repo.transaction(update);
 }};
 await assert.rejects(submitParentPrivacyChoice(raced,session,{noticeVersion:PARENT_PRIVACY_NOTICE_VERSION,guardianAffirmed:true,providerAcknowledged:true,scopes:{generation:true,conversation:false,remoteSpeech:false}},now),/FORBIDDEN/);
 assert.equal((await repo.snapshot()).parentPrivacyChoices,undefined);
 await assert.rejects(new CoachService(repo,{} as any).eraseFamilyReceipts(session),/FORBIDDEN/);
 const current={...session,subject:'family-parent:1'};assertParentSession(await repo.snapshot(),current,current,now);
 const state=await repo.snapshot();assert.throws(()=>assertParentSession(state,session,session,now),/FORBIDDEN/);
});
test('operator receipt recovery remains a separate scoped capability and cannot masquerade as parent access',async()=>{
 const repo=new MemoryRepository(),now=Date.now(),month=new Date(now).toISOString().slice(0,7);
 await repo.transaction(state=>{state.coachReceipts=['selected-family','another-family'].map(familyId=>({id:'receipt-'+familyId,familyId,subject:'synthetic-designer',hash:'synthetic',month,reserved:10,at:now,state:'ready'}));
  state.ledgers['selected-family']={allowance:1000,paidEnabled:true,used:10,reserved:0,month};return true;});
 const service=new CoachService(repo,{} as any);
 await assert.rejects(service.eraseFamilyReceipts({subject:'owner-operator',familyId:'selected-family',role:'parent',expiresAt:now+60000}),/FORBIDDEN/);
 assert.equal((await repo.snapshot()).coachReceipts?.length,2);
 assert.deepEqual(await service.eraseFamilyReceiptsAsOperator('selected-family'),{erased:1});
 const after=await repo.snapshot();assert.deepEqual(after.coachReceipts?.map(row=>row.familyId),['another-family']);assert.equal(after.ledgers['selected-family'].used,10);
});
