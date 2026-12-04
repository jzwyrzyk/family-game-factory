import {randomUUID} from 'node:crypto';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {FixtureDocuments,type AtomicStore} from '../server/beta/documents';
import {activeAllocation,allocationPath,type DevFamilyAllocation} from '../server/beta/dev-allocation';
import {readWorkspace,writeWorkspace} from '../server/pipeline/workspace-state';
import {betaNotice,defaultCapabilities} from '../server/beta/model';
import {CoachService} from '../server/coach/service';
import {coachConfig} from '../server/coach/http';
import {setOwnerCoachConsent} from '../server/coach/consent';
import {submitParentPrivacyChoice,recordExternalGuardianVerification} from '../server/privacy/parent-consent';
import {changeLearnerSetting,parentGuidance,withLearnerRequest} from '../server/beta/guidance';
import {requirePlay,internalCookies} from '../server/beta/access';
import {signSession} from '../server/pipeline/auth';
import {betaFixture,fixtureKey} from './beta-fixture';
import {devCapacityAvailable} from '../server/dev-test-policy';
import {validateDevAccess} from '../server/dev-access';
import {setProviderAllowance} from '../scripts/deployment/dev_provider_ledger';
import {transferFamilyAllocation} from '../scripts/deployment/dev_family_allocation';
import {familyCoachDigest} from '../server/beta/dev-coach-policy.mjs';
const house='dev-synthetic',source='a'.repeat(40),month=new Date().toISOString().slice(0,7);
const expires=Math.min(Date.now()+600000,new Date(Date.UTC(new Date().getUTCFullYear(),new Date().getUTCMonth()+1,1)).getTime());
export const terms={FACTORY_COACH_APPROVED:'true',FACTORY_COACH_PRIVACY_APPROVED:'true',FACTORY_COACH_SAFEGUARDS_APPROVED:'true',
 FACTORY_COACH_ZDR_VERIFIED:'true',FACTORY_COACH_PRIVATE_EXECUTION_APPROVED:'true',FACTORY_COACH_MODEL:'fixture-model',FACTORY_COACH_MAX_MICRO_USD:'10000',
 FACTORY_COACH_INPUT_PRICE:'10',FACTORY_COACH_OUTPUT_PRICE:'10',FACTORY_COACH_PRICES_REVIEWED:new Date().toISOString(),FACTORY_COACH_INPUT_CHARS:'16000',FACTORY_COACH_OUTPUT_TOKENS:'800'};
async function setup(){
 const primary=new FixtureDocuments(),families=new FixtureDocuments(),id=randomUUID();
 const evidence=[{provider:'openai' as const,scope:'conversation' as const,notice:betaNotice,privacyDigest:'3'.repeat(64),safetyDigest:'4'.repeat(64),zdrApproved:true,expiresAt:expires}];
 const a:DevFamilyAllocation={month,expiresAt:expires,maxMicroUsd:10000,familyId:id,source,ownerApprovalSha256:'b'.repeat(64),householdManifestSha256:'c'.repeat(64),policySha256:''};
 a.policySha256=familyCoachDigest(a,evidence,terms);
 const input={manifestSha256:a.householdManifestSha256,capabilities:'chat-read-aloud',devAccess:{
  environment:'development' as const,projectNumber:'300049441641',iapAudience:'/projects/300049441641/locations/us-east5/services/jems-dev-app',
  allowedAdults:[{subject:'accounts.google.com:123456789',email:'adult@example.invalid',operatorConfirmedAdult:true as const}],syntheticDataOnly:true as const,
  syntheticFamilyId:house,syntheticWorkspace:house,workerOwner:'fixture-owner',workerOwnerId:'1234',maxTotalMicroUsd:40000,allowanceExpiresAt:expires},
  providerEnv:{...terms,FACTORY_ENVIRONMENT:'development',FACTORY_ACTIONS_APPROVED:'false'},month,allowance:30000,apply:true};
 const scope={projectId:'jems-jzw-dev',workspace:house,familyId:house,artifactBucket:'jems-jzw-dev-artifacts',iapService:'jems-dev-app' as const};
 const policy=validateDevAccess(input.devAccess,scope,input.providerEnv);
 await setProviderAllowance(input,primary);
 return {a,input,policy,primary,families,id,evidence};
}
const snapshot=(db:AtomicStore)=>db.run(async tx=>(await readWorkspace(tx,house)).state,true);

test('one parent-independent financial hold survives interruption and closes before settlement',async()=>{
 const {a,input,policy,primary,families}=await setup();
 const interrupted:AtomicStore={run:(op,readOnly)=>{if(!readOnly)throw Error('offline');return families.run(op);}};
 await assert.rejects(transferFamilyAllocation('reserve',a,input,primary,interrupted),/offline/);
 let state=await snapshot(primary);
 assert.equal(state.devSpend?.admittedMicroUsd,a.maxMicroUsd);assert.equal(state.ledgers[house].reserved,a.maxMicroUsd);
 assert.equal(devCapacityAvailable(state,policy,1),false);
 await Promise.all([1,2].map(()=>transferFamilyAllocation('reserve',a,input,primary,families)));
 assert.equal((await snapshot(primary)).devSpend?.admittedMicroUsd,a.maxMicroUsd);
 await assert.rejects(transferFamilyAllocation('reserve',{...a,maxMicroUsd:11000},input,primary,families),/CONFLICT/);
 await assert.rejects(transferFamilyAllocation('reserve',{...a,familyId:randomUUID(),policySha256:'d'.repeat(64)},input,primary,families));
 await families.run(async tx=>tx.set('factoryBeta/dev-private/families/'+a.familyId+'/usage/'+a.month,{used:4000,reserved:100}));
 await assert.rejects(transferFamilyAllocation('settle',a,input,primary,families),/PENDING/);
 await families.run(async tx=>tx.set('factoryBeta/dev-private/families/'+a.familyId+'/usage/'+a.month,{used:4000,reserved:0}));
 await assert.rejects(transferFamilyAllocation('settle',a,input,{run:async()=>{throw Error('offline');}},families),/offline/);
 assert.equal(await families.run(tx=>activeAllocation(tx,a)),false);
 await transferFamilyAllocation('settle',a,input,primary,families);await transferFamilyAllocation('settle',a,input,primary,families);
 state=await snapshot(primary);assert.equal(state.ledgers[house].used,4000);assert.equal(state.ledgers[house].reserved,0);
 assert.deepEqual(state.devSpend,{admittedMicroUsd:10000});assert.equal(devCapacityAvailable(state,policy,1),true);
 await assert.rejects(transferFamilyAllocation('reserve',a,input,primary,families),/CLOSED/);
});
test('funded private repository enforces missing/expired receipt, local stop and permanent turn maximum',async()=>{
 const {a,input,primary,families,id,evidence}=await setup(),{d,mutate,enroll}=await betaFixture(families,'dev-private',id);
 d.config.devCoachAllocation=a;d.config.providerEvidence=evidence;d.config.earlyLearningPreview=true;d.config.parentGuidedCreation=true;
 const f=await enroll('dev-fixture');
 await assert.rejects(mutate('platform','platform',{invitations:true,participation:true,stop:false,monthlyCents:1}),/INVALID_AMOUNT/);
 await transferFamilyAllocation('reserve',a,input,primary,families);
 await mutate('platform','platform',{invitations:true,participation:true,stop:false,monthlyCents:1});
 await mutate('policy',id,{capabilities:{...defaultCapabilities(),conversation:true},paused:false,generationPaused:true,monthlyCents:1});
 await assert.rejects(mutate('policy',id,{capabilities:{...defaultCapabilities(),generation:true},paused:false,generationPaused:false,monthlyCents:1}),/FEATURE_RELEASE_REQUIRED/);
 // Ledger admission alone creates neither a guardian consent record nor a guidance grant.
 const repo=d.repository(f.id),start=await repo.snapshot();assert.equal(start.parentPrivacyChoices?.length??0,0);
 const add=()=>repo.transaction(s=>{s.ledgers[id].reserved+=10000;(s.coachReceipts??=[]).push({id:randomUUID(),reservationId:randomUUID(),familyId:id,
  subject:'fixture',month,at:Date.now(),hash:'0'.repeat(64),reserved:10000,state:'running'});});
 await add();
 await repo.transaction(s=>{s.coachReceipts![0].state='failed';s.ledgers[id].reserved-=10000;});
 await assert.rejects(add(),/SPENDING_CUTOFF/);
 assert.equal((await families.run(tx=>tx.get<{admitted:number}>(allocationPath(a))))?.admitted,10000);
 assert.equal(await families.run(tx=>activeAllocation(tx,a,a.expiresAt)),false);
 await mutate('platform','platform',{invitations:true,participation:true,stop:true,monthlyCents:0});
 assert.equal((await repo.snapshot()).ledgers[id].paidEnabled,false);
});
test('unapproved household funds and existing work cannot be reused',async()=>{
 const {a,input,primary,families}=await setup();
 await assert.rejects(transferFamilyAllocation('reserve',a,{...input,allowance:40000},primary,families));
 await primary.run(async tx=>{const w=await readWorkspace(tx,house);w.state.ledgers[house].reserved=1;await writeWorkspace(tx,w);});
 await assert.rejects(transferFamilyAllocation('reserve',a,input,primary,families),/FUNDS_UNAVAILABLE/);
 assert.equal(await families.run(tx=>tx.get(allocationPath(a))),undefined);
});

test('real Coach service requires the verified guardian, current early learner grant and paid receipt',async()=>{
 const {a,input,primary,families,id,evidence}=await setup(),{d,mutate,enroll}=await betaFixture(families,'dev-private',id);
 d.config.devCoachAllocation=a;d.config.providerEvidence=evidence;d.config.earlyLearningPreview=true;d.config.parentGuidedCreation=true;
 const f=await enroll('dev-fixture'),profileId=randomUUID();
 await d.withFamily(id,async(tx,family)=>{family.profiles=[profileId];tx.set(d.path(id),family);});
 const session=(await requirePlay(d,id,f.cookies,fixtureKey,'check')).session;
 const parent={...session,subject:'family-parent',role:'parent' as const};
 const cookies=internalCookies(f.cookies)+'; factory_parent='+signSession(parent,fixtureKey);
 await changeLearnerSetting(d,id,{profileId,grade:-1,expectedVersion:0},cookies,fixtureKey);
 await transferFamilyAllocation('reserve',a,input,primary,families);
 await mutate('platform','platform',{invitations:true,participation:true,stop:false,monthlyCents:1});
 await mutate('policy',id,{capabilities:{...defaultCapabilities(),conversation:true},paused:false,generationPaused:true,monthlyCents:1});
 const repo=d.repository(id),context={message:'Make a spaceship bounce',mode:'discuss',game:'new',plan:{},rules:'',friction:'',
  helpLevel:0,support:'balanced',conversation:[],observations:[],tests:[]};
 let calls=0;
 const service=new CoachService(repo,{...coachConfig(terms),requireVerifiedParentPrivacy:true},{complete:async()=>{
  calls++;return {usedMicroUsd:50,reply:{move:'clarify',text:'A bouncing spaceship sounds playful.',question:'How high should it bounce?',
   suggestions:[],proposedChange:null,planSuggestions:[],childDecisions:[],evidenceIds:[]}};
 }});
 const turn=(token?:string)=>withLearnerRequest({session,profileId,token,scope:'conversation'},()=>service.respond(session,{requestId:randomUUID(),context}));
 await assert.rejects(turn());assert.equal(calls,0);
 const choice=await submitParentPrivacyChoice(repo,parent,{noticeVersion:betaNotice,guardianAffirmed:true,providerAcknowledged:true,
  scopes:{generation:false,conversation:true,remoteSpeech:false}});
 await recordExternalGuardianVerification(repo,{familyId:id,choiceId:choice.choiceId,receipt:'synthetic-guardian-verified',verifiedByOwner:true});
 await setOwnerCoachConsent(repo,parent,{familyId:id,model:true,audio:false,verifiedByAdult:true,verificationReceipt:'synthetic-coach-receipt',expiresAt:expires});
 await assert.rejects(turn(),/PARENT_GUIDANCE_REQUIRED/);assert.equal(calls,0);
 const grant=await parentGuidance(d,id,{profileId,supervise:true},cookies,fixtureKey);
 assert.ok('token' in grant);if(!('token' in grant))throw Error();
 const response=await turn(grant.token);assert.equal(response.mode,'model');assert.equal(calls,1);
 const ledger=(await repo.snapshot()).ledgers[id];assert.equal(ledger.reserved,0);assert.equal(ledger.used,50);
 await parentGuidance(d,id,{profileId,supervise:false},cookies,fixtureKey);
 await assert.rejects(turn(grant.token),/PARENT_GUIDANCE_REQUIRED/);assert.equal(calls,1);
 await transferFamilyAllocation('settle',a,input,primary,families);
 assert.equal((await snapshot(primary)).ledgers[house].used,50);
});

test('verified family entry hands off one funded job through all three private worker stages and closes on withdrawal',async()=>{
 const {fullInputs,familyGenerationReview}=await import('./dev-funding-fixture');
 const {stickerLaunchFixture}=await import('../server/testing/working-game-fixtures');
 const {productionFixture,compiledPipelineFixture}=await import('./quality-pipeline-fixtures');
 const {syntheticQualityEvidence,syntheticQualityReview}=await import('../server/testing/presentation-quality-fixtures');
 const {familyWorker,familyWorkerBinding,familyWorkerBindingDigest}=await import('../server/beta/dev-worker'),{devFamilyCallback}=await import('../server/beta/worker');
 const {GitHubOIDCVerifier}=await import('../server/actions/identity'),{ActionCoordinator}=await import('../server/actions/coordinator');
 const {JobService}=await import('../server/pipeline/service'),{generateKeyPair,SignJWT}=await import('jose');
 const {acknowledge}=await import('../server/beta/access'),{cookieHeader,acknowledgments}=await import('./beta-fixture');
 const {revokeParentPrivacyChoice}=await import('../server/privacy/parent-consent');
 const {a,families,id,evidence}=await setup(),primary=new FixtureDocuments(),review=familyGenerationReview();
 const combined=[...evidence,{...evidence[0],scope:'generation' as const}];
 a.policySha256=familyCoachDigest(a,combined,terms,review);
 const funds={...fullInputs(),manifestSha256:a.householdManifestSha256,allowance:30000,familyGeneration:familyWorkerBinding(review)};
 await setProviderAllowance(funds,primary);
 await transferFamilyAllocation('reserve',a,funds,primary,families);
 assert.equal(await families.run(tx=>activeAllocation(tx,a,Date.now(),familyWorkerBindingDigest({...funds.familyGeneration,sandboxSourceSha:'1'.repeat(40)}))),false);
 const {d,enroll,mutate}=await betaFixture(families,'dev-private',id);
 Object.assign(d.config,{devCoachAllocation:a,devGeneration:review,providerEvidence:combined,earlyLearningPreview:true,parentGuidedCreation:true,workerRoute:'beta-dev'});
 const enrolled=await enroll('dev-fixture'),profileId=randomUUID();
 await mutate('platform','platform',{invitations:true,participation:true,stop:false,monthlyCents:1});
 await mutate('policy',id,{capabilities:{...defaultCapabilities(),generation:true,conversation:true},paused:false,generationPaused:false,monthlyCents:1});
 await d.withFamily(id,async(tx,family)=>{family.profiles=[profileId];tx.set(d.path(id),family);});
 const play=await acknowledge(d,id,acknowledgments,internalCookies(enrolled.raw),fixtureKey);
 const cookies=enrolled.raw+'; '+cookieHeader([play]),access=await requirePlay(d,id,cookies,fixtureKey,'entry'),session=access.session;
 const parent={...session,subject:'family-parent',role:'parent' as const};
 const parentCookies=internalCookies(cookies)+'; factory_parent='+signSession(parent,fixtureKey);
 await changeLearnerSetting(d,id,{profileId,grade:-1,expectedVersion:0},parentCookies,fixtureKey);
 const repo=d.repository(id),prompt='Make a pixel game where I attach stickers to a rocket and launch it.';
 const service=new JobService(repo,{kind:'metered-api',available:true,generate:async()=>{throw Error('unexpected provider execution');}},
  {test:async()=>{throw Error('unexpected local game execution');}},{allowMock:false,maxUnits:2000,timeoutMs:30000,maxRetries:2,requireVerifiedParentPrivacy:true});
 const submit=(token?:string,baseRevisionId:string|null=null)=>withLearnerRequest({session,scope:'generation',profileId,playDigest:access.playDigest,token},
  ()=>service.submit(session,{gameId:baseRevisionId?'generated-module':'new',baseRevisionId,prompt,clientRequestId:randomUUID()}));
 await assert.rejects(submit(),/GUARDIAN_CONSENT_REQUIRED/);
 const choice=await submitParentPrivacyChoice(repo,parent,{noticeVersion:betaNotice,guardianAffirmed:true,providerAcknowledged:true,scopes:{generation:true,conversation:true,remoteSpeech:false}});
 await recordExternalGuardianVerification(repo,{familyId:id,choiceId:choice.choiceId,receipt:'synthetic-family-generation',verifiedByOwner:true});
 await assert.rejects(submit(),/PARENT_GUIDANCE_REQUIRED/);
 const grant=await parentGuidance(d,id,{profileId,supervise:true},parentCookies,fixtureKey);
 if(!('token' in grant))throw Error('Synthetic guidance missing');
 const {jobId}=await submit(grant.token),dispatches:unknown[]=[];
 const coordinator=new ActionCoordinator(repo,{dispatch:async(job,attempt)=>{dispatches.push({job,attempt});}},review.approval,900000,true);
 await coordinator.enqueue(jobId);await coordinator.tick();assert.deepEqual(dispatches,[{job:jobId,attempt:0}]);
 await assert.rejects(submit(grant.token),/DEV_PROVIDER_BUSY/);
 await assert.rejects(repo.transaction(state=>{state.ledgers[id].reserved+=5;(state.coachReceipts??=[]).push({id:randomUUID(),reservationId:randomUUID(),familyId:id,subject:'fixture',month,at:Date.now(),hash:'0'.repeat(64),reserved:5,state:'running'});}),/DEV_PROVIDER_BUSY/);
 const {privateKey,publicKey}=await generateKeyPair('RS256'),runId='123';
 const verifier=new GitHubOIDCVerifier({audience:familyWorker.origin,repository:familyWorker.repository,repositoryId:familyWorker.repositoryId,workflow:familyWorker.workflow,approvedSha:review.workerSha,
  privateWorker:true,development:{owner:familyWorker.owner,ownerId:familyWorker.ownerId,familyCallback:true}},async()=>publicKey);
 const run={id:Number(runId),repository:{id:Number(familyWorker.repositoryId)},head_sha:review.workerSha,run_attempt:1,event:'workflow_dispatch',display_title:'Private factory job '+jobId+' / beta-dev / 0'};
 let unavailable=true;
 const callback=devFamilyCallback({familyId:id,verifier,token:async()=>'synthetic-installation',transport:async()=>Response.json(run),
  owner:async job=>{if(unavailable){unavailable=false;throw Object.assign(Error('temporary database error'),{code:14});}
   return families.run(async tx=>(await tx.get<{familyId:string}>(d.root+'/jobs/'+job))?.familyId);},
  coordinator:async family=>{assert.equal(family,id);return coordinator;}});
 const {Readable}=await import('node:stream');
 async function call(stage:'generate'|'test'|'review',action:'claim'|'status'|'report',report?:object,path=jobId,attempt=0){
  const environment='jems-dev-'+({generate:'generation',test:'sandbox',review:'quality'}[stage]);
  const bearer=await new SignJWT({repository:familyWorker.repository,repository_id:familyWorker.repositoryId,repository_owner:familyWorker.owner,repository_owner_id:familyWorker.ownerId,
   repository_visibility:'private',ref:'refs/heads/main',ref_type:'branch',sha:review.workerSha,workflow_sha:review.workerSha,workflow_ref:familyWorker.repository+'/.github/workflows/'+familyWorker.workflow+'@refs/heads/main',event_name:'workflow_dispatch',run_attempt:'1',run_id:runId,
   environment,runner_environment:stage==='test'?'self-hosted':'github-hosted'}).setProtectedHeader({alg:'RS256'}).setIssuer('https://token.actions.githubusercontent.com').setAudience(familyWorker.origin)
   .setSubject('repo:'+familyWorker.repository+':environment:'+environment).setIssuedAt().setExpirationTime('5m').sign(privateKey);
  const req=Object.assign(Readable.from(action==='status'?[]:[JSON.stringify({stage,attempt,...(report?{report}:{})})]),{url:'/v1/worker/jobs/'+path+'/'+action,method:action==='status'?'GET':'POST',headers:{host:new URL(familyWorker.origin).host,authorization:'Bearer '+bearer}});
  let body='';const res={statusCode:0,writeHead(code:number){this.statusCode=code;},end(text?:string){body=text??'';}};
  await callback(req as unknown as import('node:http').IncomingMessage,res as unknown as import('node:http').ServerResponse);
  return {code:res.statusCode,body:body?JSON.parse(body):null};
 }
 assert.equal((await call('generate','claim',undefined,randomUUID())).code,403);
 assert.equal((await call('generate','claim')).code,503);
 assert.equal((await call('generate','claim',undefined,jobId,1)).code,403);
 const generation=await call('generate','claim');assert.equal(generation.code,200);assert.equal(generation.body.input.childIntent,prompt);
 assert.equal((await call('generate','status')).body.status,'building');
 run.display_title=run.display_title.replace(' / 0',' / 1');assert.equal((await call('generate','status')).code,403);run.display_title=run.display_title.replace(' / 1',' / 0');
 const game=productionFixture(stickerLaunchFixture,prompt),compiled=compiledPipelineFixture(game),captures=syntheticQualityEvidence(compiled);
 assert.equal((await call('generate','report',{candidate:{format:'generated-source-v1',game},usageUnits:11})).body.accepted,true);
 assert.equal((await call('test','claim')).body.captureQuality,true);
 assert.equal((await call('test','report',{ok:true,game:compiled,qualityEvidence:captures})).body.reviewRequired,true);
 assert.deepEqual((await call('review','claim')).body.qualityEvidence,captures);
 const verdict={review:syntheticQualityReview(compiled,captures),usageUnits:7};
 assert.equal((await call('review','report',verdict)).body.accepted,true);assert.equal((await call('review','report',verdict)).body.accepted,true);
 assert.equal((await call('review','status')).body.status,'ready');
 const state=await repo.snapshot();assert.equal(state.revisions.length,1);assert.equal(state.ledgers[id].used,18);assert.equal(state.ledgers[id].reserved,0);
 await service.keep(session,state.revisions[0].id);assert.equal((await service.list(session))[0].id,state.revisions[0].id);
 const copy=await service.fork(session,state.revisions[0].id,'My private edition',randomUUID());
 const next=await submit(grant.token,copy.revisionId);
 await revokeParentPrivacyChoice(repo,parent);
 assert.equal((await call('review','status')).code,403);assert.equal((await call('review','report',verdict)).code,403);
 assert.equal((await repo.snapshot()).jobs.find(j=>j.id===next.jobId)?.status,'cancelled');
 await assert.rejects(submit(grant.token),/GUARDIAN_CONSENT_REQUIRED/);
 await transferFamilyAllocation('settle',a,funds,primary,families);
 assert.equal((await snapshot(primary)).ledgers[house].reserved,0);
 assert.equal((await snapshot(primary)).devSpend?.admittedMicroUsd,a.maxMicroUsd);
 assert.equal(await families.run(tx=>activeAllocation(tx,a,Date.now(),familyWorkerBindingDigest(funds.familyGeneration))),false);
});
