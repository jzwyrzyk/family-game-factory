import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import type {IncomingMessage,ServerResponse} from 'node:http';
import {test} from 'node:test';
import {generateKeyPair,SignJWT} from 'jose';
import {GitHubOIDCVerifier} from '../server/actions/identity';
import {GitHubDispatcher} from '../server/actions/dispatcher';
import {requireArtWorkerPin} from '../server/actions/art-worker-pin';
import {assertRunJob} from '../server/beta/worker';
import {familyCallbackEdge,familyWorker as target} from '../server/beta/dev-worker';
import {checkFamilyJobLineage} from '../server/beta/dev-job';
import type {Job,PipelineState} from '../server/pipeline/types';

const sha='a'.repeat(40),job=randomUUID();
const identity={runId:'123',repositoryId:target.repositoryId,stage:'generate' as const,sha};
const run={id:123,repository:{id:Number(target.repositoryId)},head_sha:sha,run_attempt:1,event:'workflow_dispatch',display_title:`Private factory job ${job} / beta-dev / 1`};
const machine={host:new URL(target.origin).host,authorization:'Bearer synthetic.oidc.token'};

test('dedicated native host denies browser routes and credentials before routing; transient run lookup can retry',async()=>{
 let calls=0;
 const edge=familyCallbackEdge(async(_req,res)=>{if(++calls===1)throw Error('WORKER_RUN_UNAVAILABLE');res.writeHead(200);res.end();});
 async function call(path:string,method:string,headers:object=machine){let status=0;await edge({url:path,method,headers} as IncomingMessage,{writeHead:(n:number)=>{status=n;},end(){}} as ServerResponse);return status;}
 const path='/v1/worker/jobs/'+job;
 for(const [url,method,headers] of [
  ['/play/','GET',machine],['/manage','GET',machine],['/health','GET',machine],['/family-preview','POST',machine],['/v1/jobs','POST',machine],
  [path+'/claim?x','POST',machine],[path+'/claim','GET',machine],[path+'/status','POST',machine],[path+'/status','GET',{}],
  [path+'/claim','POST',{...machine,host:'family.dev.example'}],[path+'/report','POST',{...machine,cookie:'synthetic'}],[path+'/report','POST',{...machine,origin:target.origin}],
  [path+'/status','GET',{...machine,'x-goog-iap-jwt-assertion':'synthetic'}],[path+'/status','GET',{...machine,'x-serverless-authorization':'Bearer synthetic'}],
 ] as [string,string,object][])assert.equal(await call(url,method,headers),403);
 assert.equal(calls,0);
 assert.equal(await call(path+'/report','POST'),503);
 assert.equal(await call(path+'/report','POST'),200);
 assert.equal(await call(path+'/status','GET'),200);
});

test('family OIDC pins audience, subjects, private run, immutable repository, workflow, stage and runner class',async()=>{
 const {publicKey,privateKey}=await generateKeyPair('RS256');
 const verifier=new GitHubOIDCVerifier({audience:target.origin,repository:target.repository,repositoryId:target.repositoryId,workflow:target.workflow,approvedSha:sha,
  privateWorker:true,development:{owner:target.owner,ownerId:target.ownerId,familyCallback:true}},async()=>publicKey);
 const base={iss:'https://token.actions.githubusercontent.com',aud:target.origin,sub:`repo:${target.repository}:environment:jems-dev-generation`,
  repository:target.repository,repository_id:target.repositoryId,repository_owner:target.owner,repository_owner_id:target.ownerId,repository_visibility:'private',ref:'refs/heads/main',ref_type:'branch',sha,workflow_sha:sha,
  workflow_ref:`${target.repository}/.github/workflows/${target.workflow}@refs/heads/main`,event_name:'workflow_dispatch',run_attempt:'1',run_id:'123',environment:'jems-dev-generation',runner_environment:'github-hosted'};
 const sign=(changes:Record<string,unknown>)=>new SignJWT({...base,...changes}).setProtectedHeader({alg:'RS256'}).setIssuedAt().setExpirationTime('5m').sign(privateKey);
 for(const [environment,runner,stage] of [['generation','github-hosted','generate'],['sandbox','self-hosted','test'],['quality','github-hosted','review']]){
  const env='jems-dev-'+environment;
  assert.equal((await verifier.verify(await sign({environment:env,sub:`repo:${target.repository}:environment:${env}`,runner_environment:runner}))).stage,stage);
 }
 for(const change of [{aud:'https://adult.example'},{aud:[target.origin,'another']},{sub:'other'},{repository_id:'1458899834'},{repository:'other/repo'},{repository_owner_id:'1'},{repository_visibility:'public'},{runner_environment:'self-hosted'},{workflow_sha:'f'.repeat(40)},{run_attempt:'2'},{ref:'refs/heads/other'},{event_name:'push'}])await assert.rejects(verifier.verify(await sign(change)));
 const verify=(change:object={},id=job)=>assertRunJob(identity,id,target.repository,async()=>'synthetic','beta-dev',async()=>Response.json({...run,...change}),undefined,true);
 assert.equal(await verify(),1);
 for(const change of [{head_sha:'f'.repeat(40)},{repository:{id:1458899834}},{display_title:`Private factory job ${job} / beta-test / 1`},{run_attempt:2},{event:'push'}])await assert.rejects(verify(change),/FORBIDDEN/);
 await assert.rejects(verify({},randomUUID()),/FORBIDDEN/);
});

test('family dispatch rechecks tag, protected main and exact commit before sending only the job, attempt and route',async()=>{
 async function dispatch(protection:boolean,head:string,expect:boolean){
  const posts:unknown[]=[];
  const api:typeof fetch=async(url,options)=>{
   if(String(url).endsWith('/branches/main'))return Response.json({name:'main',protected:protection,commit:{sha:head}});
   if(options?.method==='POST'){posts.push(JSON.parse(String(options.body)));return new Response(null,{status:204});}
   return Response.json({object:{type:'commit',sha}});
  };
  const worker=new GitHubDispatcher({privateWorker:true,enabled:true,repository:target.repository,workflow:target.workflow,approvedSha:sha,callbackRoute:'beta-dev',familyDev:true},async()=>'synthetic',api);
  if(expect){await worker.dispatch(job,1);assert.deepEqual(posts,[{ref:'main',inputs:{job_id:job,attempt:'1',gateway_route:'beta-dev'}}]);}
  else{await assert.rejects(worker.dispatch(job,1),/DEV_PROTECTED_WORKER_REQUIRED/);assert.deepEqual(posts,[]);}
 }
 await dispatch(false,sha,false);await dispatch(true,'f'.repeat(40),false);await dispatch(true,sha,true);
});

test('family admission counts historical December admissions across a January fork and explicit retry, rejecting incomplete recovery provenance',()=>{
 const f=randomUUID(),base=randomUUID(),fork=randomUUID();
 const old={id:randomUUID(),familyId:f,baseRevisionId:null,status:'ready',revisionId:base,maxUnits:4_500_000,usedUnits:200} as Job;
 const next={id:randomUUID(),familyId:f,baseRevisionId:fork,retryOf:old.id,status:'queued',maxUnits:500_000,usedUnits:0} as Job;
 const state={jobs:[old,next],revisions:[{id:base,familyId:f,projectId:'original',parentId:null},{id:fork,familyId:f,projectId:'fork',sourceRevisionId:base,parentId:null}],ledgers:{[f]:{month:'2027-01'}}} as unknown as PipelineState;
 checkFamilyJobLineage(state,next);next.maxUnits++;assert.throws(()=>checkFamilyJobLineage(state,next),/GAME_BUDGET_EXHAUSTED/);
 next.maxUnits--;state.revisions[1].sourceRevisionId=randomUUID();assert.throws(()=>checkFamilyJobLineage(state,next),/LINEAGE_REQUIRED/);
 const seed='seed-'+'1'.repeat(64);state.revisions=[{id:seed,projectId:seed,familyId:f,parentId:null,game:null,sourceGame:'factory'}];
 const edit={...next,retryOf:undefined,baseRevisionId:seed};state.jobs=[edit];checkFamilyJobLineage(state,edit);
 state.revisions[0].projectId='detached';assert.throws(()=>checkFamilyJobLineage(state,edit),/LINEAGE_REQUIRED/);
});

test('trusted generated-art stages require independent OCI source provenance when bound by the family manifest',()=>{
 const pin={sourceSha:sha,workerSha:'b'.repeat(40),sandboxImage:'us-east5-docker.pkg.dev/jems-jzw-dev/jems-dev-sandbox/sandbox@sha256:'+'c'.repeat(64),sandboxSourceSha:'d'.repeat(40)};
 const env={FACTORY_REVIEWED_SOURCE_SHA:sha,GITHUB_SHA:pin.workerSha,FACTORY_SANDBOX_IMAGE:pin.sandboxImage,FACTORY_DEV_SANDBOX_SOURCE_SHA:pin.sandboxSourceSha};
 requireArtWorkerPin(pin,env);
 for(const name of Object.keys(env))assert.throws(()=>requireArtWorkerPin(pin,{...env,[name]:'other'}),/ART_WORKER_PIN_REQUIRED/);
});
