import {test} from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {createServer,request} from 'node:http';
import type {AddressInfo} from 'node:net';
import {betaFixture,fixtureKey,acknowledgments,cookieHeader} from './beta-fixture';
import {previewAdmission,claimFamilyArtPreview,familyPreview} from '../server/beta/preview';
import {betaNotice,defaultCapabilities,familyOrigin} from '../server/beta/model';
import {submitParentPrivacyChoice} from '../server/privacy/parent-consent';
import {requirePlay,acknowledge,internalCookies} from '../server/beta/access';
import {boundRevision} from './generated-art-fixtures';
import {protectedArt,renderArtPreview} from '../server/beta/game-art-preview';
import {artEdition,captureArtEdition} from '../src/game-art/edition';
import {emptyArtPlan} from '../src/game-art/bindings';
import {identifyBuildRequest} from '../src/builder/submission';

test('protected family artwork needs current consent, owner, live device and a fresh single-use grant',async()=>{
 const {d,enroll,mutate}=await betaFixture(),family=await enroll('game-art'),repo=d.repository(family.id);
 d.config.providerEvidence.push({scope:'generation',provider:'openai',notice:betaNotice,expiresAt:Date.now()+600000,privacyDigest:'a'.repeat(64),safetyDigest:'b'.repeat(64),zdrApproved:true});
 const owner=randomUUID(),sibling=randomUUID(),r=boundRevision(family.id,owner),cfg={environment:d.config.environment,hubOrigin:d.config.hubOrigin,previewOrigin:'https://isolated.example',previewKey:'synthetic-art-only-key-test-32-bytes-long'};
 const session=(await requirePlay(d,family.id,family.cookies,fixtureKey,'check')).session;
 await d.withFamily(family.id,async(tx,f)=>{f.profiles=[owner,sibling];tx.set(d.path(f.id),f);});
 const choose=(learner?:string)=>previewAdmission(d,cfg,session,family.cookies,r.id,learner);
 await repo.transaction(s=>{s.revisions.push(r);});
 await mutate('policy',family.id,{capabilities:{...defaultCapabilities(),artwork:true,generation:true},paused:false,generationPaused:false,monthlyCents:50});
 await assert.rejects(choose(owner));
 const parent={...session,role:'parent' as const,subject:'family-parent'};
 const consent=await submitParentPrivacyChoice(repo,parent,{guardianAffirmed:true,providerAcknowledged:true,noticeVersion:betaNotice,scopes:{generation:true,conversation:false,remoteSpeech:false}});
 await mutate('verify-consent',family.id,{choiceId:consent.choiceId,receipt:'fixture-private-art-receipt'});
 const play=await acknowledge(d,family.id,acknowledgments,internalCookies(family.raw),fixtureKey);
 family.cookies=family.raw+'; '+cookieHeader([play]);await requirePlay(d,family.id,family.cookies,fixtureKey,'entry');
 await assert.rejects(choose());await assert.rejects(choose(sibling));
 let denied='';
 const handler=familyPreview(cfg,{run:(op,readOnly)=>{
  assert.equal(readOnly,true,'viewer has read-only IAM');
  return d.db.run(op,readOnly).catch(error=>{denied=String(error);throw error;});
 }},()=>undefined),server=createServer(handler);
 await new Promise<void>(ok=>server.listen(0,'127.0.0.1',ok));
 const consume=(grant:string,from=familyOrigin(d.config,family.id))=>new Promise<number>((ok,no)=>{
  const q=request({host:'127.0.0.1',port:(server.address() as AddressInfo).port,path:'/family-preview',method:'POST',
   headers:{host:'isolated.example',origin:from,'content-type':'application/x-www-form-urlencoded'}},r=>{r.resume();ok(r.statusCode!);});
  q.on('error',no);q.end(new URLSearchParams({channel:randomUUID(),grant}).toString());
 });
 try{
  const first=await choose(owner);
  const fixture=renderArtPreview(r,first.art!,randomUUID(),familyOrigin(d.config,family.id),first.expiresAt);
  assert.match(fixture.csp,/connect-src 'none'/);
  assert.deepEqual(first.art?.roles,['player']);assert.equal(first.art?.owner,owner);
  assert.equal(await consume(first.grant,'https://other.example'),403);
  assert.equal(await consume(first.grant),200,denied);
  const claim=(grant:string,profile=owner)=>claimFamilyArtPreview(d,cfg,session,family.cookies,r.id,profile,{grant});
  await assert.rejects(claim(first.grant,sibling));
  assert.deepEqual((await Promise.allSettled([claim(first.grant),claim(first.grant)])).map(v=>v.status).sort(),['fulfilled','rejected']);
  assert.equal(await consume(first.grant),403);
  const second=await choose(owner);
  await d.withFamily(family.id,async(tx,f)=>{f.capabilities.artwork=false;tx.set(d.path(f.id),f);});
  assert.equal(await consume(second.grant),403);await assert.rejects(claim(second.grant));await assert.rejects(choose(owner));
  await d.withFamily(family.id,async(tx,f)=>{f.capabilities.artwork=true;tx.set(d.path(f.id),f);});
  await mutate('withdraw',family.id);await assert.rejects(choose(owner));assert.equal(await consume(second.grant),403);
 }finally{server.closeAllConnections();await new Promise<void>(ok=>server.close(()=>ok()));}
});
test('art build identity, original pixels and edition lookup remain scoped through selection changes',async()=>{
 const api='https://workshop.example',owner=randomUUID(),r=boundRevision('synthetic',owner),art=protectedArt(r,owner)!;
 const plan=emptyArtPlan(),pin={role:'player' as const,drawingId:'original',logicalId:'first',sha256:'a'.repeat(64),originalSha256:'b'.repeat(64),name:'private label',intent:'private note'};
 plan.pins=[pin];const input={gameId:'new',baseRevisionId:null,clientRequestId:art.requestId,prompt:'test program'};
 const bare=await identifyBuildRequest(input),role=await identifyBuildRequest({...input,artRoles:['player']});
 assert.notEqual(role.payloadHash,bare.payloadHash);assert.ok(!JSON.stringify(role).includes('private'));
 captureArtEdition(plan,[pin],api,art.requestId);plan.editions![0].revision=r.id;
 plan.editions![0].digest=art.digest;
 plan.pins[0].drawingId='replacement';
 assert.equal(artEdition(plan,api,r.id,owner,art)?.pins[0].drawingId,'original');
 for(const bad of [undefined,{...art,owner:'other'},{...art,requestId:'other'},{...art,digest:'0'.repeat(64)}])
  assert.throws(()=>artEdition(plan,api,r.id,owner,bad));
 assert.throws(()=>artEdition(plan,api+'2',r.id,owner,art));
 assert.throws(()=>protectedArt({...r,artRoles:undefined},owner));assert.throws(()=>protectedArt(r,'sibling'));
});
