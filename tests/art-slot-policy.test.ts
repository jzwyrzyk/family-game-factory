import test from 'node:test';
import assert from 'node:assert/strict';
import type {GameArtWorkerPin,Job} from '../server/pipeline/types';
import {requireArtWorkerPin} from '../server/actions/art-worker-pin';
import {revisionArtBinding} from '../server/pipeline/art-binding';
import {approvedArtWorker,type GatewayConfig} from '../server/gateway';
import {requireProductionCandidate} from '../server/quality/quality-policy';
import {qualityArtifactHash} from '../server/quality/game-quality';
import {validateCompiled,validateGenerated} from '../server/agent/generated';
import {validateBuildRequest,JobService} from '../server/pipeline/service';
import {MemoryRepository} from '../server/pipeline/repository';
import {compileArtFixture,pixelGame} from './generated-art-fixtures';
import {requireResourceAudience} from '../server/pipeline/audience';
import type {VerifiedSession} from '../server/contracts/api';

const pin:GameArtWorkerPin={sourceSha:'a'.repeat(40),workerSha:'b'.repeat(40),sandboxImage:'registry.example/sandbox@sha256:'+'c'.repeat(64)};
const build={gameId:'new',baseRevisionId:null,prompt:'Move the car through a maze',clientRequestId:'original-request',artRoles:['player']};
const session:VerifiedSession={subject:'fixture-session',familyId:'family',role:'designer',expiresAt:Date.now()+60000};
test('generation requires matching application, worker and capture image with protected hosting',()=>{
 const config={active:true,approval:{enabled:true},beta:{},gameArtWorker:pin,approvedSha:pin.sourceSha,workerApprovedSha:pin.workerSha,workerRepository:'private/dev'} as GatewayConfig;
 assert.deepEqual(approvedArtWorker(config),pin);
 assert.equal(approvedArtWorker({...config,beta:undefined}),undefined);
 assert.equal(approvedArtWorker({...config,workerApprovedSha:'d'.repeat(40)}),undefined);
 const env={FACTORY_REVIEWED_SOURCE_SHA:pin.sourceSha,GITHUB_SHA:pin.workerSha,FACTORY_SANDBOX_IMAGE:pin.sandboxImage};
 requireArtWorkerPin(pin,env);
 for(const key of Object.keys(env))assert.throws(()=>requireArtWorkerPin(pin,{...env,[key]:''}),/ART_WORKER_PIN_REQUIRED/);
});
test('only public roles enter a request and reviewed evidence binds visible slots in order',()=>{
 const game=pixelGame();game.artRoles=['player'];
 assert.deepEqual(validateBuildRequest(build).artRoles,['player']);
 for(const invalid of [[],['player','player'],['vehicle','player'],['owner'],[{role:'player',name:'private drawing'}]])
  assert.throws(()=>validateBuildRequest({...build,artRoles:invalid}),/INVALID_REQUEST/);
 assert.throws(()=>validateGenerated({...game,assets:{...game.assets,assets:game.assets!.assets.map(a=>({...a,id:'slot_player'}))}}),/ART_SLOT_BINDING_MISMATCH/);
 const tested=compileArtFixture(game);
 assert.throws(()=>validateCompiled(game,tested),/ART_SLOT_ATTESTATION_REQUIRED/);
 tested.compiled!.tests.artSlots=true;validateCompiled(game,tested);
 const changed={...game,artRoles:['vehicle'] as const};
 assert.notEqual(qualityArtifactHash(game),qualityArtifactHash({...changed,artRoles:[...changed.artRoles]}));
 assert.throws(()=>requireProductionCandidate({prompt:build.prompt,baseRevisionId:null,artRoles:['vehicle']},game),/ART_SLOT_BINDING_MISMATCH/);
});
test('owner, original retry receipt and art permission remain server owned',async()=>{
 const repo=new MemoryRepository(),service=new JobService(repo,{kind:'metered-api',available:true,generate:async()=>{throw Error('fixture failure');}},
  {test:async()=>{}},{allowMock:false,maxUnits:100,timeoutMs:5000,maxRetries:2,artWorker:pin});
 await repo.transaction(s=>{s.ledgers.family={paidEnabled:true,allowance:1000,reserved:0,used:0,month:new Date().toISOString().slice(0,7)};return true;});
 await assert.rejects(service.submit(session,build),/FORBIDDEN/);
 assert.equal((await repo.snapshot()).ledgers.family.reserved,0);
 await repo.transaction(s=>{s.betaArtAccess={enabled:true,owner:'learner-one'};return true;});
 const first=await service.submit(session,build);
 await repo.transaction(s=>{const job=s.jobs[0];job.learnerId='learner-one';job.status='failed';return true;});
 const retry=await service.retry(session,first.jobId,'retry-request');
 const job=(await repo.snapshot()).jobs.find(j=>j.id===retry.jobId)!;
 assert.equal(job.artRequestId,'original-request');assert.deepEqual(job.artRoles,['player']);
 assert.deepEqual(revisionArtBinding({...job,learnerId:'learner-one'}),{artOwner:'learner-one',artRoles:['player'],artRequestId:'original-request'});
 assert.throws(()=>revisionArtBinding({...job,learnerId:undefined} as Job),/ART_SLOT_BINDING_MISMATCH/);
 await repo.transaction(s=>{s.betaArtAccess={enabled:true,owner:'learner-two'};return true;});
 const state=await repo.snapshot(),resource={id:'revision',familyId:'family',...revisionArtBinding({...job,learnerId:'learner-one'})};
 assert.throws(()=>requireResourceAudience(state,session,resource),/FORBIDDEN/);
 await assert.rejects(service.submit(session,{...build,clientRequestId:'another-retry',retryOf:first.jobId}),/FORBIDDEN/);
});
