import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {coachHandler,coachConfig} from '../server/coach/http';
import {CoachService,type CoachConfig} from '../server/coach/service';
import {MemoryRepository} from '../server/pipeline/repository';
import {signSession} from '../server/pipeline/auth';
import {lockParentSession} from '../server/trusted-devices';
async function main(){
 const now=Date.now(),repo=new MemoryRepository(),session={subject:'test-designer',familyId:'test-family',deviceId:'synthetic-coach-http-device',role:'designer' as const,expiresAt:now+60000},key='synthetic-test-signing-key-not-a-secret'.repeat(2),origin='https://studio.test';
 const config:CoachConfig={enabled:true,privacyApproved:true,moderationApproved:true,zdrVerified:true,privateExecutionApproved:true,model:'fixture-model',maxInputChars:16000,maxOutputTokens:500,maxTurnMicroUsd:10000,inputMicroUsdPerMillion:1,outputMicroUsdPerMillion:2,pricesReviewedAt:new Date().toISOString()};
 await repo.transaction(s=>{s.ledgers[session.familyId]={allowance:100000,used:0,reserved:0,paidEnabled:true,month:new Date().toISOString().slice(0,7)};s.coachConsent=[{familyId:session.familyId,guardianSubject:'synthetic-parent',confirmedAt:Date.now(),expiresAt:Date.now()+3600000,policyVersion:'owner-pilot-1',model:true,audio:false,verificationReceipt:'fixture_verified_consent_123'}];s.devices=[{id:session.deviceId,familyId:session.familyId,name:'Synthetic coach HTTP device',secretHash:'0'.repeat(64),rotation:0,parentVersion:0,createdAt:now,lastSeenAt:now,expiresAt:now+3600000}];return true;});
 let calls=0,reachable=true;const service=new CoachService(repo,config,{readiness:async()=>reachable,complete:async()=>{calls++;return {usedMicroUsd:10,reply:{move:'clarify',text:'Your preference matters, not just the score.',question:'Which part would you change?',suggestions:[],proposedChange:null,planSuggestions:[],childDecisions:[],evidenceIds:[]}};}});
 const handler=coachHandler(service,{appOrigin:origin,sessionKey:key},repo),server=createServer((req,res)=>void handler(req,res));
 await new Promise<void>(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+(server.address() as any).port;
 const cookie='factory_session='+signSession(session,key),context={message:'I won but it was boring',mode:'discuss',game:'dragon',rules:'Jump to reflect projectiles',plan:{},friction:'',helpLevel:0,support:'brief',conversation:[],observations:[],tests:[]};
 const headers={Origin:origin,Cookie:cookie,'Content-Type':'application/json','X-Factory-Request':'1'};
 try{
  assert.equal(coachConfig({}).enabled,false);
  assert.equal((await fetch(base+'/v1/coach/status',{headers:{Origin:origin}})).status,401);
  assert.equal((await fetch(base+'/v1/coach/status',{headers:{...headers,Origin:'https://other.test'}})).status,403);
  assert.equal((await fetch(base+'/v1/coach',{method:'POST',headers:{Origin:origin,Cookie:cookie,'Content-Type':'application/json'},body:JSON.stringify({requestId:'csrf',context})})).status,403);
  const status=await fetch(base+'/v1/coach/status',{headers});assert.deepEqual(await status.json(),{available:true,mode:'model'});
  reachable=false;
  const remoteUnavailable=await fetch(base+'/v1/coach/status',{headers});
  assert.deepEqual(await remoteUnavailable.json(),{available:false,mode:'unavailable'});
  assert.equal(calls,0,'readiness cannot generate a model reply');
  reachable=true;
  const r=await fetch(base+'/v1/coach',{method:'POST',headers,body:JSON.stringify({requestId:'turn',context})});assert.equal(r.status,200);assert.equal(r.headers.get('cache-control'),'no-store');assert.equal(r.headers.get('access-control-allow-origin'),origin);assert.equal((await r.json() as any).reply.proposedChange,null);
  const replay=await fetch(base+'/v1/coach',{method:'POST',headers,body:JSON.stringify({requestId:'turn',context})});assert.equal(replay.status,200);assert.equal(calls,1);
  const excessive=await fetch(base+'/v1/coach',{method:'POST',headers,body:JSON.stringify({requestId:'large',context:{...context,message:'x'.repeat(51000)}})});assert.equal(excessive.status,400);assert.equal(calls,1);
  const eraseBody=JSON.stringify({confirm:'ERASE_FAMILY_COACH_RECEIPTS'});
  const denied=await fetch(base+'/v1/coach/erase',{method:'POST',headers,body:eraseBody});
  assert.equal(denied.status,403,'children/designers cannot erase family server receipts');
  const oldParentCookie='factory_session='+signSession({...session,subject:'family-parent:0',role:'parent'},key);
  await repo.transaction(state=>{lockParentSession(state,session);return true;});
  const locked=await fetch(base+'/v1/coach/erase',{method:'POST',headers:{...headers,Cookie:oldParentCookie},body:eraseBody});
  assert.equal(locked.status,403,'a locked parent proof cannot erase receipts when copied into the play cookie');
  assert.equal((await repo.snapshot()).coachReceipts!.length,1,'the rejected proof preserves the existing receipt');
  const parentCookie='factory_session='+signSession({...session,subject:'family-parent:1',role:'parent'},key);
  const erased=await fetch(base+'/v1/coach/erase',{method:'POST',headers:{...headers,Cookie:parentCookie},body:eraseBody});
  assert.equal(erased.status,200);assert.equal((await erased.json() as any).erased,1);
  assert.equal((await repo.snapshot()).coachReceipts!.length,0);
  assert.ok((await repo.snapshot()).ledgers[session.familyId].used>0,'accounting totals remain even after content erasure');
  assert.equal((await repo.snapshot()).jobs.length,0);assert.deepEqual((await repo.snapshot()).active,{});
  console.log('PASS coach HTTP: disabled defaults, authentication, Origin/CSRF, private response headers, authorized fixture, idempotency, size limits, locked parent proof rejection and no game actions');
 }finally{await new Promise<void>(r=>server.close(()=>r()));}
}
void main().catch(e=>{console.error(e);process.exitCode=1;});
