import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import test from 'node:test';
import type {IncomingMessage,ServerResponse} from 'node:http';
import {hostingPlan} from '../scripts/beta/prepare-hosting.mjs';
import {candidateRevisionSuffix,verifyBackend} from '../scripts/beta/environment-release.mjs';
import {renderDevFamilySettings} from '../scripts/beta/prepare-dev-settings';
import {familyDevAccess,guardFamilyDev} from '../server/beta/dev-host';
import {familyDevTarget as t} from '../server/beta/dev-family-target.mjs';
import {databaseFor} from '../server/storage/database';
import {betaFixture,fixtureConfig} from './beta-fixture';
import {familyOrigin,validateBeta} from '../server/beta/model';
import {earlyLearningAvailable} from '../src/learning/grades';

const source='a'.repeat(40),familyId=randomUUID(),hub='workshop.dev.example',preview='games.dev.example';
const descriptor={environment:'dev',project:t.projectId,projectNumber:t.projectNumber,region:t.region,hub,preview,
 syntheticFamilyId:familyId,iapBackendIds:{gateway:'123',preview:'456'},
 gatewayImage:t.region+'-docker.pkg.dev/'+t.projectId+'/jems-dev-images/family-gateway@sha256:'+'a'.repeat(64),
 previewImage:t.region+'-docker.pkg.dev/'+t.projectId+'/jems-dev-images/family-preview@sha256:'+'b'.repeat(64),
 services:Object.fromEntries((['gateway','preview'] as const).map(role=>[role,{name:t[role],identity:t[role]+'@'+t.projectId+'.iam.gserviceaccount.com',secret:t[role]+'-settings',version:'2'}])),
 backends:{deny:'jems-dev-family-deny',gateway:'jems-dev-family-gateway',preview:'jems-dev-family-preview'}};
const inputs={sessionKey:'synthetic-dev-family-signing-key-value',previewKey:'synthetic-dev-preview-signing-key-value',subject:'fixture-adult',operatorContact:'operator@example.invalid',
 verifier:fixtureConfig.administrator.verifier,continuity:{enabled:false,notice:'dev-copy-review',domains:[]}};
const plan=hostingPlan(descriptor) as any;
const env=(role:'gateway'|'preview')=>Object.fromEntries([['K_SERVICE',t[role]],...plan[role].spec.template.spec.containers[0].env.map((v:any)=>[v.name,v.value])]);

test('private persistent DEV renders only isolated services and exact authorized origins',()=>{
 assert.deepEqual(Object.keys(plan).sort(),['gateway','preview','urlMap']);
 assert.deepEqual(plan.urlMap.hostRules.flatMap((r:any)=>r.hosts),[hub,'f-'+familyId+'.'+hub,preview]);
 assert.ok(plan.urlMap.defaultService.endsWith('/jems-dev-family-deny'));
 for(const role of ['gateway','preview'] as const){
  assert.equal(plan[role].metadata.annotations['run.googleapis.com/default-url-disabled'],'true');
  assert.equal(env(role).FACTORY_ACTIONS_APPROVED,'false');
  const resource='projects/'+t.projectId,group=resource+'/regions/'+t.region+'/networkEndpointGroups/dev-test';
  const backend={name:t[role],id:descriptor.iapBackendIds[role],selfLink:resource+'/global/backendServices/'+t[role],iap:{enabled:true},
   protocol:'HTTP',loadBalancingScheme:'EXTERNAL_MANAGED',backends:[{group}]};
  const neg=()=>({name:'dev-test',networkEndpointType:'SERVERLESS',region:'https://compute.googleapis.com/compute/v1/'+resource+'/regions/'+t.region,cloudRun:{service:t[role]}});
  verifyBackend(backend,role,descriptor,neg);
  for(const bad of [{iap:{enabled:false}},{id:'999'}])assert.throws(()=>verifyBackend({...backend,...bad},role,descriptor,neg));
  assert.throws(()=>verifyBackend(backend,role,descriptor,()=>({...neg(),cloudRun:{service:'jems-dev-gateway'}})));
 }
 for(const change of [{projectNumber:'1092405124984'},{project:'jems-jzw-nonprod'},{region:'us-east4'},{syntheticFamilyId:'*'},{preview:'f-other.'+hub},
  {iapBackendIds:{gateway:'123',preview:'123'}},{services:{...descriptor.services,gateway:{...descriptor.services.gateway,name:'jems-dev-gateway'}}},
  {backends:{...descriptor.backends,gateway:'jems-dev-gateway'}},{household:'house.dev.example'},{testTrial:{}}])assert.throws(()=>hostingPlan({...descriptor,...change}));
 const rebinding=hostingPlan({...descriptor,services:{...descriptor.services,gateway:{...descriptor.services.gateway,version:'3'}}}) as any;
 assert.notEqual(candidateRevisionSuffix(descriptor,'gateway',source,plan.gateway),candidateRevisionSuffix(descriptor,'gateway',source,rebinding.gateway));
});

test('closed settings bind the per-service audience, synthetic host, offline data and unsigned entry denial',async()=>{
 const {gateway,preview:viewer}=renderDevFamilySettings(descriptor,source,inputs);
 const settings=familyDevAccess('gateway',gateway,env('gateway'))!;
 assert.equal(settings.workshop,'f-'+familyId+'.'+hub);
 assert.equal(familyDevAccess('preview',viewer,env('preview'))!.administrator.audience,env('preview').JEMS_DEV_FAMILY_IAP_AUDIENCE);
 assert.equal(gateway.active,false);assert.equal('githubPrivateKey' in gateway,false);assert.equal('sessionKey' in viewer,false);
 assert.equal(databaseFor(gateway,t.gateway).databaseId,t.database);assert.equal(databaseFor(viewer,undefined).databaseId,t.database);
 assert.throws(()=>databaseFor(gateway,'jems-dev-gateway'));assert.throws(()=>databaseFor({...viewer,artifactBucket:t.projectId+'-artifacts'},t.preview));
 assert.throws(()=>familyDevAccess('preview',{...viewer,devSyntheticFamilyId:randomUUID()},env('preview')));
 for(const change of [{active:true},{githubPrivateKeyFile:'/other'},{workerRepository:'another/repo'},{approval:{enabled:true}},{platformMode:'HOUSEHOLD'}])
  assert.throws(()=>familyDevAccess('gateway',{...gateway,...change} as any,env('gateway')));
 assert.throws(()=>familyDevAccess('gateway',gateway,{...env('gateway'),FACTORY_COACH_APPROVED:'true'}));
 assert.throws(()=>familyDevAccess('gateway',gateway,{...env('gateway'),K_SERVICE:'jems-dev-gateway'}));
 assert.throws(()=>validateBeta({...gateway.beta,environment:'test'},gateway.workspace));
 assert.throws(()=>renderDevFamilySettings(descriptor,source,{...inputs,previewKey:inputs.sessionKey}));
 let called=0,status=0;
 const serve=guardFamilyDev(settings,async()=>{called++;},async(assertion,{administrator})=>{
  if(assertion!=='fixture' || administrator.subject!==inputs.subject)throw Error();
  return inputs.subject;
 });
 const request=(host:string,assertion?:string)=>serve({headers:{host,'x-goog-iap-jwt-assertion':assertion}} as unknown as IncomingMessage,{writeHead:(code:number)=>{status=code;},end:()=>{}} as unknown as ServerResponse);
 for(const [host,assertion] of [[settings.workshop,undefined],[settings.hub,'bad'],['f-'+randomUUID()+'.'+hub,'fixture'],[preview,'fixture']]){
  await request(host!,assertion);assert.equal(status,403);assert.equal(called,0);
 }
 await request(settings.workshop,'fixture');assert.equal(called,1);
});

test('the DEV operator can enroll only its reviewed fixture with processing held',async()=>{
 const {d,mutate}=await betaFixture(undefined,'dev-private',familyId);
 await mutate('platform','platform',{invitations:true,participation:true,stop:true,monthlyCents:0});
 await assert.rejects(mutate('platform','platform',{invitations:true,participation:true,stop:false,monthlyCents:100}),/INVALID_AMOUNT/);
 await assert.rejects(mutate('create','new',{contactRef:'external'}),/INVALID_CONTACT_REFERENCE/);
 const created=await mutate('create','new',{contactRef:'dev-fixture'});assert.equal(created.familyId,familyId);
 assert.equal(familyOrigin(d.config,familyId),'https://f-'+familyId+'.'+new URL(d.config.hubOrigin).host);
 await assert.rejects(mutate('create','new',{contactRef:'dev-fixture'}),/BETA_CAPACITY/);
 assert.throws(()=>d.path(randomUUID()),/INVALID_FAMILY/);
 assert.equal(earlyLearningAvailable('production',{privateBeta:'true',devEarlyLearning:'true'}),true);
 assert.equal(earlyLearningAvailable('production',{privateBeta:'true',devEarlyLearning:'false'}),false);
 assert.equal(earlyLearningAvailable('production',undefined),false);
});

test('optional recovery routes one signed scheduler endpoint while browser, worker and preview routes stay private',async()=>{
 const descriptorWithSchedule={...descriptor,recoveryScheduler:true,backends:{...descriptor.backends,recovery:'jems-dev-family-recovery'}};
 const scheduled=hostingPlan(descriptorWithSchedule) as any;
 const hubRule=scheduled.urlMap.pathMatchers.find((match:any)=>match.name==='recovery-hub');
 assert.deepEqual(hubRule.pathRules[0].paths,['/v1/internal/dispatch']);
 assert.ok(hubRule.pathRules[0].service.endsWith('/jems-dev-family-recovery'));
 assert.deepEqual(scheduled.urlMap.hostRules.find((rule:any)=>rule.pathMatcher==='recovery-hub').hosts,[hub]);
 assert.deepEqual(JSON.parse(scheduled.gateway.metadata.annotations['run.googleapis.com/custom-audiences']),['https://'+hub]);
 const privateInputs={...inputs,continuity:{enabled:true,notice:'dev-copy-review',domains:[],nativeArtworkCopies:true,backupSchedule:{enabled:true,intervalMs:3600000,maxPointsPerRun:1}},
  artworkRecovery:{enabled:true,bucket:t.recoveryBucket,intervalMs:3600000,maxFamiliesPerRun:1}};
 const {gateway}=renderDevFamilySettings(descriptorWithSchedule,source,privateInputs);
 assert.equal(gateway.schedulerEmail,t.schedulerIdentity);assert.equal(gateway.artworkRecovery?.bucket,t.recoveryBucket);
 assert.throws(()=>renderDevFamilySettings(descriptor,source,privateInputs));
 assert.throws(()=>renderDevFamilySettings(descriptorWithSchedule,source,{...privateInputs,artworkRecovery:{enabled:true,bucket:t.artifactBucket}}));
 const access=familyDevAccess('gateway',gateway,{...env('gateway'),JEMS_DEV_FAMILY_SCHEDULER:t.schedulerIdentity})!;
 const forwarded:string[]=[];let status=0;
 const serve=guardFamilyDev(access,req=>forwarded.push(req.url!),async()=>{throw Error();});
 const request=(method:string,url:string,headers:Record<string,string>)=>serve({method,url,headers:{host:hub,...headers}} as unknown as IncomingMessage,{writeHead:(code:number)=>{status=code;},end:()=>{}} as unknown as ServerResponse);
 const bearer={authorization:'Bearer fixture'};
 await request('GET','/v1/internal/dispatch',bearer);
 await request('POST','/v1/internal/dispatch',{});
 await request('POST','/v1/internal/dispatch',{...bearer,cookie:'family=fixture'});
 await request('POST','/v1/internal/dispatch',{...bearer,host:access.workshop});
 await request('POST','/v1/worker/jobs/fixture/claim',bearer);
 assert.deepEqual(forwarded,[]);assert.equal(status,403);
 await request('POST','/v1/internal/dispatch',bearer);
 assert.deepEqual(forwarded,['/v1/internal/dispatch']); // The signature belongs to the existing scheduler handler.
});

test('both immutable mount and protected runtime values must agree before family Coach can open',async()=>{
 const {familyCoachDigest}=await import('../server/beta/dev-coach-policy.mjs');
 const {betaNotice}=await import('../server/beta/model');
 const expires=new Date();expires.setUTCMonth(expires.getUTCMonth()+1,1);expires.setUTCHours(0,0,0,0);
 const values=Object.fromEntries(Object.entries({APPROVED:'true',PRIVACY_APPROVED:'true',SAFEGUARDS_APPROVED:'true',ZDR_VERIFIED:'true',PRIVATE_EXECUTION_APPROVED:'true',
  MODEL:'fixture',MAX_MICRO_USD:'10000',INPUT_PRICE:'10',OUTPUT_PRICE:'10',PRICES_REVIEWED:new Date().toISOString(),INPUT_CHARS:'16000',OUTPUT_TOKENS:'800'}).map(([k,v])=>['FACTORY_COACH_'+k,v]));
 const evidence=[{scope:'conversation' as const,provider:'openai' as const,notice:betaNotice,expiresAt:expires.getTime(),privacyDigest:'a'.repeat(64),safetyDigest:'b'.repeat(64),zdrApproved:true}];
 const allocation={familyId,month:new Date().toISOString().slice(0,7),source,maxMicroUsd:10000,expiresAt:expires.getTime(),
  ownerApprovalSha256:'1'.repeat(64),householdManifestSha256:'2'.repeat(64),policySha256:''};
 allocation.policySha256=familyCoachDigest(allocation,evidence,values);
 const protectedDescriptor={...descriptor,familyCoach:{policySha256:allocation.policySha256,environment:values}},privateInputs={...inputs,supervisedCoach:{evidence,allocation}};
 const {gateway}=renderDevFamilySettings(protectedDescriptor,source,privateInputs);
 assert.equal(gateway.coachPrivateOrigin,'https://jems-dev-coach-300049441641.us-east5.run.app');assert.equal(gateway.active,false);
 assert.equal('githubPrivateKey' in gateway,false);
 assert.throws(()=>renderDevFamilySettings(descriptor,source,privateInputs));
 assert.throws(()=>renderDevFamilySettings(protectedDescriptor,source,inputs));
 assert.throws(()=>renderDevFamilySettings(protectedDescriptor,source,{...privateInputs,supervisedCoach:{evidence,allocation:{...allocation,maxMicroUsd:20000}}}));
 for(const override of [{FACTORY_COACH_ZDR_VERIFIED:'false'},{FACTORY_COACH_MODEL:'changed'},{FACTORY_NARRATION_APPROVED:'true'},{FACTORY_ACTIONS_APPROVED:'true'}])
  assert.throws(()=>renderDevFamilySettings({...protectedDescriptor,familyCoach:{...protectedDescriptor.familyCoach,environment:{...values,...override}}},source,privateInputs));
 const {familyGenerationReview}=await import('./dev-funding-fixture'),generation=familyGenerationReview();
 const combinedEvidence=[...evidence,{...evidence[0],scope:'generation' as const}];
 const combinedAllocation={...allocation,policySha256:familyCoachDigest(allocation,combinedEvidence,values,generation)};
 const descriptorWithWorker={...descriptor,services:{...descriptor.services,callback:{name:t.callback,identity:t.callback+'@'+t.projectId+'.iam.gserviceaccount.com',secret:t.callback+'-settings',version:'4'}},
  familyCoach:{policySha256:combinedAllocation.policySha256,environment:values,includeGeneration:true,workerKeyVersion:'8'}};
 const workerInputs={...inputs,supervisedCoach:{evidence:combinedEvidence,allocation:combinedAllocation,generation}};
 const configs=renderDevFamilySettings(descriptorWithWorker,source,workerInputs),hosting=hostingPlan(descriptorWithWorker) as any;
 assert.equal(hosting.callback.metadata.annotations['run.googleapis.com/default-url-disabled'],'false');
 assert.equal(hosting.callback.metadata.annotations['run.googleapis.com/ingress'],'all');
 assert.equal(hosting.gateway.metadata.annotations['run.googleapis.com/default-url-disabled'],'true');
 assert.equal(JSON.stringify(hosting.urlMap).includes(t.callback),false);
 assert.deepEqual(configs.callback?.gameArtWorker,{sourceSha:source,workerSha:generation.workerSha,sandboxSourceSha:generation.sandboxSourceSha,sandboxImage:t.region+'-docker.pkg.dev/'+t.projectId+'/jems-dev-sandbox/sandbox@'+generation.sandboxImageDigest});
 assert.deepEqual(configs.gateway.gameArtWorker,configs.callback?.gameArtWorker);
 assert.ok(configs.callback);
 assert.notEqual(configs.callback.sessionKey,configs.gateway.sessionKey);assert.notEqual(configs.callback.previewKey,configs.preview.previewKey);
 assert.notDeepEqual(configs.callback.beta.administrator.verifier,configs.gateway.beta.administrator.verifier);
 const {signSession,verifySession}=await import('../server/pipeline/auth');
 const forged=signSession({familyId,subject:'fixture',role:'designer',expiresAt:Date.now()+10000},configs.callback.sessionKey);
 assert.throws(()=>verifySession(forged,configs.gateway.sessionKey));
 assert.throws(()=>renderDevFamilySettings(descriptorWithWorker,source,{...workerInputs,supervisedCoach:{...workerInputs.supervisedCoach,evidence}}));
 assert.throws(()=>renderDevFamilySettings(descriptorWithWorker,source,{...workerInputs,supervisedCoach:{...workerInputs.supervisedCoach,generation:{...generation,sandboxSourceSha:source}}}));
 assert.throws(()=>hostingPlan({...descriptorWithWorker,familyCoach:{...descriptorWithWorker.familyCoach,workerKeyVersion:'latest'}}));

});

test('read-only recovery observation binds two current guardian devices to the serving private-family service pair',async()=>{
 const {environmentRelease}=await import('../scripts/beta/environment-release.mjs');
 const {observeFamilyRecoveryDevices}=await import('../scripts/beta/observe-family-recovery.mjs');
 const builds={gateway:{id:randomUUID(),trigger:randomUUID()},preview:{id:randomUUID(),trigger:randomUUID()}};
 const release={descriptor,source,builds},controller={enabled:true,projectId:t.projectId,projectNumber:t.projectNumber,region:t.region};
 const resource='projects/'+t.projectId,origin='https://f-'+familyId+'.'+hub;
 const roles=['gateway','preview'] as const,ids=[randomUUID(),randomUUID()],contexts=[{},{}];
 let change='',serviceReads=0;
 const commands:string[]=[];
 function io(args:string[]){
  const group=args.slice(0,3).join(' ');commands.push(group);
  const role=roles.find(key=>[builds[key].id,builds[key].trigger,t[key]].some(value=>args.includes(value)))??'gateway';
  const name=t[role],template=plan[role].spec.template,image=template.spec.containers[0].image;
  const revision=name+'-'+candidateRevisionSuffix(descriptor,role,source,plan[role]);
  if(group==='builds triggers describe')return {id:builds[role].trigger,github:{owner:'jzwyrzyk',name:'family-game-factory'}};
  if(args[0]==='builds'&&args[1]==='describe')return {id:builds[role].id,buildTriggerId:builds[role].trigger,status:'SUCCESS',
   sourceProvenance:{resolvedGitSource:{url:'https://github.com/jzwyrzyk/family-game-factory',revision:source}},
   substitutions:{REPO_FULL_NAME:'jzwyrzyk/family-game-factory'},results:{images:[{name:image.split('@')[0],digest:image.split('@')[1]}]}};
  if(group==='compute url-maps describe')return plan.urlMap;
  if(group==='compute backend-services describe'){
   const deny=args[3]===descriptor.backends.deny;
   return {name:args[3],selfLink:resource+'/global/backendServices/'+args[3],protocol:'HTTP',loadBalancingScheme:'EXTERNAL_MANAGED',
    id:descriptor.iapBackendIds[role],iap:{enabled:!deny},backends:deny?[]:[{group:resource+'/regions/'+t.region+'/networkEndpointGroups/'+name}]};
  }
  if(group==='compute network-endpoint-groups describe')return {name,networkEndpointType:'SERVERLESS',region:'https://compute.googleapis.com/compute/v1/'+resource+'/regions/'+t.region,cloudRun:{service:name}};
  if(group==='run services describe'){
   serviceReads++;
   const serving=change==='staged'||(change==='laterTraffic'&&serviceReads>4)?name+'-old':revision;
   return {...plan[role],metadata:{...plan[role].metadata,generation:3},spec:{...plan[role].spec,traffic:[{percent:100,latestRevision:true}]},
    status:{observedGeneration:change==='pending'?2:3,latestReadyRevisionName:serving,traffic:[{revisionName:serving,percent:100}],conditions:[{type:'Ready',status:'True'}]}};
  }
  if(group==='run revisions list')return change==='missing'?[]:[{metadata:{name:revision,labels:{'serving.knative.dev/service':name},annotations:template.metadata.annotations},spec:template.spec,status:{imageDigest:image,conditions:[{type:'Ready',status:'True'}]}}];
  throw Error('Unexpected cloud operation.');
 }
 const pages=(current=[0,1])=>current.map((id,index)=>{
  const frame={};
  return {context:()=>change==='oneContext'?contexts[0]:contexts[index],url:()=>change==='household'?'https://workshop.dev.example/play/':origin+'/grown-ups',mainFrame:()=>frame,
   waitForEvent:async(event:string,{predicate}:{predicate:(request:any)=>boolean})=>{
    const response={serverAddr:async()=>change==='intercepted'?null:{ipAddress:'192.0.2.5'},securityDetails:async()=>change==='plaintext'?null:{protocol:'TLS 1.3',issuer:'Synthetic fixture'},
     headers:()=>({'content-type':'application/json','cache-control':'no-store'}),status:()=>change==='denied'?403:200,fromServiceWorker:()=>change==='worker',
     body:async()=>Buffer.from(JSON.stringify({parentExpiresAt:Date.now()+(change==='expired'?-1:60000),
      devices:ids.map((value,i)=>({id:change==='unrelated'&&i!==id?randomUUID():value,current:i===id,name:'Synthetic private name',createdAt:Date.now()-1000,expiresAt:Date.now()+60000}))}))};
    const request={url:()=>origin+'/v1/devices',method:()=>'GET',serviceWorker:()=>null,frame:()=>frame,redirectedFrom:()=>change==='redirect'?{}:null,response:async()=>response};
    assert.equal(event,'requestfinished');assert.ok(predicate(request));return request;
   }};
 });
 const read=(list=pages())=>{serviceReads=0;return observeFamilyRecoveryDevices(release,controller,source,list,io);};
 const report=await read();
 assert.deepEqual(Object.keys(report).sort(),['familyServingSha256','finishedAt','guardianBoundDevices','restoreVerified','scope','sourceSha','startedAt','version']);
 assert.equal(report.guardianBoundDevices,2);assert.equal(report.restoreVerified,false);assert.match(report.familyServingSha256,/^[a-f0-9]{64}$/);
 for(const value of [...ids,familyId,hub,'Synthetic private name'])assert.ok(!JSON.stringify(report).includes(value));
 const opts={environment:'dev',source,mode:'verify-serving'};
 for(change of ['pending','staged','missing'])await assert.rejects(environmentRelease(release,controller,opts,io));
 change='';await assert.rejects(read(pages([0,0])),/could not be verified/);
 for(change of ['oneContext','household','laterTraffic','redirect','worker','intercepted','plaintext','denied','expired','unrelated'])await assert.rejects(read(),/could not be verified/);
 assert.ok(commands.every(command=>command.includes('describe')||command==='run revisions list'));
});
