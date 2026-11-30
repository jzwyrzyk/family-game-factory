import assert from 'node:assert/strict';
import {test,before,after} from 'node:test';
import {createHmac} from 'node:crypto';
import {createServer,request,type IncomingHttpHeaders,type RequestListener} from 'node:http';
import {mkdtemp,rm,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {generateKeyPair,SignJWT} from 'jose';
import {createGateway,type GatewayConfig} from '../server/gateway';
import {createPreview,type PreviewConfig} from '../server/preview-server';
import {MemoryRepository} from '../server/pipeline/repository';
import {signSession} from '../server/pipeline/auth';
import {beginAdultPilotSession,grantAdultPilot} from '../server/adult-pilot';
import {DevIapVerifier,validateDevAccess,type DevAccessConfig} from '../server/dev-access';
import {createDevSite} from '../server/dev-site';

const number='234567890123',region='us-east1',familyId='dev-synthetic',projectId='jems-fixture-dev';
const origin=(name:string)=>`https://jems-dev-${name}-${number}.${region}.run.app`;
const audience=(name:string)=>`/projects/${number}/locations/${region}/services/jems-dev-${name}`;
const devAccess:DevAccessConfig={environment:'development',projectNumber:number,iapAudience:audience('app'),
 allowedAdults:[{subject:'accounts.google.com:123456789012345678901',email:'adult@example.com',operatorConfirmedAdult:true}],
 syntheticDataOnly:true,syntheticFamilyId:familyId,syntheticWorkspace:'dev-synthetic',workerOwner:'fixture-lab',
 workerOwnerId:'987654321',allowanceExpiresAt:Date.now()+86400000,maxTotalMicroUsd:5000000};
const changed=['FACTORY_ENVIRONMENT','FACTORY_ADULT_PILOT_MODE','FACTORY_ADULT_PILOT_OWNER_APPROVED',
 'FACTORY_ADULT_PILOT_PROFILE_ACCESS_VERIFIED','FACTORY_ACTIONS_APPROVED','K_SERVICE'] as const;
const previous=changed.map(k=>process.env[k]);let directory:string;
before(async()=>{
 process.env.FACTORY_ENVIRONMENT='development';
 process.env.FACTORY_ADULT_PILOT_MODE='true';process.env.FACTORY_ADULT_PILOT_OWNER_APPROVED='true';
 process.env.FACTORY_ADULT_PILOT_PROFILE_ACCESS_VERIFIED='true';process.env.FACTORY_ACTIONS_APPROVED='false';delete process.env.K_SERVICE;
 directory=await mkdtemp(join(tmpdir(),'dev-gateway-fixture-'));
});
after(async()=>{
 changed.forEach((k,i)=>{if(previous[i]===undefined)delete process.env[k];else process.env[k]=previous[i];});
 await rm(directory,{recursive:true,force:true});
});
const config=():GatewayConfig=>({active:false,appOrigin:origin('app'),gatewayOrigin:origin('gateway'),previewOrigin:origin('preview'),
 sessionKey:'synthetic-dev-session-key-not-a-real-secret',previewKey:'synthetic-dev-preview-key-not-a-real-secret',familyId,
 repository:'jzwyrzyk/family-game-factory',repositoryId:'1458033181',workflow:'factory-agent.yml',approvedSha:'a'.repeat(40),
 workerRepository:'fixture-lab/worker-dev',workerRepositoryId:'2222222222',workerWorkflow:'factory-private-dev.yml',workerApprovedSha:'b'.repeat(40),
 githubAppId:'1',githubInstallationId:'2',githubPrivateKey:'not-used-by-inactive-fixture',
 approval:{enabled:false,approvalId:'fixture',model:'fixture',inputUsdPerMillion:1,outputUsdPerMillion:1,maxInputTokens:2000,
  maxOutputTokens:1000,priceReviewedOn:new Date().toISOString().slice(0,10)},
 maxJobMicroUsd:10000,workspace:'dev-synthetic',projectId,artifactBucket:projectId+'-artifacts',
 localFile:join(directory,'state.json'),devAccess});
async function server(handler:RequestListener,host:string){
 const s=createServer(handler);await new Promise<void>(resolve=>s.listen(0,'127.0.0.1',resolve));
 const port=(s.address() as {port:number}).port;
 const call=(path:string,headers:Record<string,string>={},method='GET',body?:string)=>new Promise<{status:number;body:string;headers:IncomingHttpHeaders}>((resolve,reject)=>{
  const req=request({hostname:'127.0.0.1',port,path,method,headers:{host,...headers}},res=>{
   let text='';res.on('data',c=>{text+=c;});res.on('end',()=>resolve({status:res.statusCode!,body:text,headers:res.headers}));
  });req.on('error',reject);req.end(body);
 });
 return {call,close:()=>new Promise<void>(resolve=>s.close(()=>resolve()))};
}
async function signer(){
 const pair=await generateKeyPair('ES256');
 const token=(service='app',email=devAccess.allowedAdults[0].email)=>new SignJWT({email}).setProtectedHeader({alg:'ES256'})
  .setSubject(devAccess.allowedAdults[0].subject).setIssuer('https://cloud.google.com/iap').setAudience(audience(service))
  .setIssuedAt().setExpirationTime('10m').sign(pair.privateKey);
 return {pair,token};
}

test('gateway browser routes require signed adult IAP plus trusted sessions, while machine callbacks retain separate authentication',async()=>{
 const c=config(),keys=await signer(),gateway=await createGateway(c,undefined,{iapKeys:async()=>keys.pair.publicKey});
 const now=Date.now(),deviceId='00000000-aaaa-bbbb-cccc-000000000111';
 const session={familyId,deviceId,subject:'family-designer',role:'designer' as const,expiresAt:now+86400000};
 await gateway.repo.transaction(s=>{s.devices=[{id:deviceId,familyId,name:'Fixture',secretHash:'a'.repeat(64),rotation:0,
  createdAt:now,lastSeenAt:now,expiresAt:now+86400000}];return true;});
 const http=await server((req,res)=>void gateway.handler(req,res),new URL(c.gatewayOrigin).host);
 const cookie='factory_session='+signSession(session,c.sessionKey),iap=await keys.token();
 const trusted={cookie,origin:c.appOrigin,'x-goog-iap-jwt-assertion':iap};
 try{
  assert.equal((await http.call('/health')).status,200);
  for(const path of ['/v1/builder/status','/v1/coach/status','/v1/coach/audio/status','/v1/sessions/status','/v1/creations']){
   assert.equal((await http.call(path,{cookie})).status,403,path);
   assert.equal((await http.call(path,{cookie,'x-goog-authenticated-user-email':'accounts.google.com:adult@example.com'})).status,403);
   assert.equal((await http.call(path,{...trusted,'x-goog-iap-jwt-assertion':await keys.token('preview')})).status,403);
   assert.equal((await http.call(path,trusted)).status,200,path);
  }
  assert.equal((await http.call('/v1/builder/status',{'x-goog-iap-jwt-assertion':iap})).status,401);
  const relay = 'x-jems-dev-iap-assertion';
  const readiness = '/v1/coach/narration/status';
  assert.equal((await http.call(readiness, {...trusted, [relay]: iap})).status, 200);
  assert.equal((await http.call(readiness, {cookie, [relay]: await keys.token('preview')})).status, 403);
  assert.equal((await http.call(readiness, {cookie, [relay]: await keys.token('app','other@example.com')})).status, 403);
  assert.equal((await http.call(readiness, {...trusted, [relay]: 'invalid'})).status, 403);
  assert.equal((await http.call('/v1/builder/status',{...trusted,origin:'https://hostile.example'})).status,403);
  assert.equal((await http.call('/v1/builder/status',{...trusted,'x-factory-adult-session':'invalid'})).status,403);
  assert.equal((await http.call('/v1/builder/status',{...trusted,host:'factory-gateway-ola734esta-ul.a.run.app'})).status,403);
  const state=await gateway.repo.snapshot();assert.equal(state.devTestGrants?.length,1);
  assert.equal(state.parentPrivacyChoices,undefined);assert.equal(state.adultPilotPermits,undefined);
  assert.equal((await http.call('/v1/internal/dispatch',trusted,'POST')).status,403);
  assert.equal((await http.call('/v1/worker/claim',trusted,'POST','{}')).status,403);
 }finally{await http.close();}
});

test('the signed-in DEV app can check chat and narration across a second Google frontend', async t => {
 const c = config();
 const keys = await signer();
 const getKey = async () => keys.pair.publicKey;
 const gateway = await createGateway(c, undefined, {iapKeys: getKey});
 const backend = await server((req, res) => void gateway.handler(req, res), new URL(c.gatewayOrigin).host);
 t.after(backend.close);
 const assets = await mkdtemp(join(directory, 'dev-site-'));
 await writeFile(join(assets, 'build-info.json'), JSON.stringify({sha: c.approvedSha, dirty: false}));
 const policy = validateDevAccess(devAccess, {projectId, workspace: c.workspace, familyId,
  artifactBucket: c.artifactBucket, iapService: 'jems-dev-app'});
 const handler = await createDevSite({version: 1, environment: 'development', projectId,
  appOrigin: c.appOrigin, gatewayServiceOrigin: c.gatewayOrigin, previewOrigin: c.previewOrigin, devAccess}, assets, {
  verifier: new DevIapVerifier(policy, getKey),
  async fetchGateway(input, init) {
   const url = new URL(String(input));
   assert.equal(url.origin, c.gatewayOrigin);
   assert.equal(init?.method, 'GET');
   const headers = new Headers(init.headers);
   // A second Google frontend strips client-supplied IAP headers at ingress.
   headers.delete('x-goog-iap-jwt-assertion');
   const result = await backend.call(url.pathname, Object.fromEntries(headers));
   return new Response(result.body, {status: result.status, headers: {'Content-Type': 'application/json'}});
  }
 });
 const app = await server((req, res) => void handler(req, res), new URL(c.appOrigin).host);
 t.after(app.close);
 const now = Date.now(), deviceId = '00000000-aaaa-bbbb-cccc-000000000333';
 await gateway.repo.transaction(state => {
  (state.devices ??= []).push({id: deviceId, familyId, name: 'Readiness fixture', secretHash: 'a'.repeat(64),
   rotation: 0, createdAt: now, lastSeenAt: now, expiresAt: now + 86400000});
  return true;
 });
 const cookie = 'factory_session=' + signSession({familyId, deviceId, subject: 'family-designer',
  role: 'designer', expiresAt: now + 86400000}, c.sessionKey);
 const signed = {'x-goog-iap-jwt-assertion': await keys.token()};
 const browserRelay = {'x-jems-dev-iap-assertion': signed['x-goog-iap-jwt-assertion'], cookie};
 assert.equal((await app.call('/v1/coach/status', browserRelay)).status, 403);
 for (const path of ['/v1/coach/status', '/v1/coach/narration/status']) {
  const result = await app.call(path, {...signed, cookie});
  assert.equal(result.status, 200, path + ' ' + result.body);
  assert.deepEqual(JSON.parse(result.body), {available: false, mode: 'unavailable'});
  assert.equal((await app.call(path, signed)).status, 401);
 }
});

test('DEV coach dispatches authenticated synthetic-child and Adult turns to the private model route with separate receipts',async t=>{
 const coachEnvironment={FACTORY_COACH_APPROVED:'true',FACTORY_COACH_PRIVACY_APPROVED:'true',
  FACTORY_COACH_SAFEGUARDS_APPROVED:'true',FACTORY_COACH_PRIVATE_EXECUTION_APPROVED:'true',
  FACTORY_COACH_MODEL:'synthetic-model',FACTORY_COACH_MAX_MICRO_USD:'10000',
  FACTORY_COACH_INPUT_PRICE:'100',FACTORY_COACH_OUTPUT_PRICE:'100',FACTORY_COACH_PRICES_REVIEWED:new Date().toISOString()};
 const previousCoach=Object.keys(coachEnvironment).map(key=>[key,process.env[key]] as const);
 Object.assign(process.env,coachEnvironment);
 t.after(()=>{
  for(const [key,value] of previousCoach){if(value===undefined)delete process.env[key];else process.env[key]=value;}
 });
 const coachOrigin=origin('coach'),coachToken='a'.repeat(40)+'.'+'b'.repeat(40)+'.'+'c'.repeat(40);
 const context={message:'Make a spaceship bounce',mode:'discuss',game:'new',plan:{},rules:'',friction:'',
  helpLevel:0,support:'brief',conversation:[],observations:[],tests:[]};
 let statusCalls=0,modelCalls=0;
 t.mock.method(globalThis,'fetch',async(input:RequestInfo|URL,options?:RequestInit)=>{
  const url=new URL(String(input)),headers=new Headers(options?.headers);
  if(url.hostname==='metadata.google.internal'){
   assert.equal(url.searchParams.get('audience'),coachOrigin);
   assert.equal(headers.get('Metadata-Flavor'),'Google');
   return new Response(coachToken);
  }
  assert.equal(url.origin,coachOrigin);
  assert.equal(headers.get('Authorization'),'Bearer '+coachToken);
  if(url.pathname==='/v1/private-coach/status'){
   assert.equal(options?.method,'GET');
   statusCalls++;
   return Response.json({available:true,mode:'model'});
  }
  assert.equal(url.pathname,'/v1/private-coach/complete');
  assert.equal(options?.method,'POST');
  assert.deepEqual(JSON.parse(String(options?.body)),{version:1,context});
  return Response.json({usedMicroUsd:50,reply:{move:'listen',text:`Synthetic reply ${++modelCalls}`,
   question:'How high?',suggestions:[],proposedChange:null,planSuggestions:[],childDecisions:[],evidenceIds:[]}});
 });
 const c={...config(),coachPrivateOrigin:coachOrigin,localFile:join(directory,'coach-state.json')},keys=await signer();
 const gateway=await createGateway(c,undefined,{iapKeys:async()=>keys.pair.publicKey});
 const now=Date.now(),deviceId='00000000-aaaa-bbbb-cccc-000000000112';
 const session={familyId,deviceId,subject:'family-designer',role:'designer' as const,expiresAt:now+86400000};
 await gateway.repo.transaction(state=>{
  state.devices=[{id:deviceId,familyId,name:'Fixture',secretHash:'a'.repeat(64),rotation:0,
   createdAt:now,lastSeenAt:now,expiresAt:session.expiresAt}];
  state.ledgers[familyId]={month:new Date(now).toISOString().slice(0,7),allowance:100000,used:0,reserved:0,paidEnabled:true};
  return true;
 });
 await grantAdultPilot(gateway.repo,{familyId,deviceId,receipt:'synthetic-operator-verified-adult-fixture',
  operatorConfirmedAdult:true,expiresAt:session.expiresAt});
 const adult=await gateway.repo.transaction(state=>beginAdultPilotSession(state,session));
 const http=await server((req,res)=>void gateway.handler(req,res),new URL(c.gatewayOrigin).host);
 t.after(()=>http.close());
 const cookie='factory_session='+signSession(session,c.sessionKey)+'; factory_adult='+adult.cookieValue;
 const childHeaders={cookie,origin:c.appOrigin,'x-goog-iap-jwt-assertion':await keys.token(),
  'x-factory-request':'1','content-type':'application/json'};
 const adultHeaders={...childHeaders,'x-factory-adult-session':adult.sessionToken};
 const body=JSON.stringify({requestId:'same-turn',context});
 assert.equal((await http.call('/v1/coach',{...adultHeaders,'x-goog-iap-jwt-assertion':''},'POST',body)).status,403);
 assert.equal((await http.call('/v1/coach',{...adultHeaders,'x-factory-adult-session':'invalid'},'POST',body)).status,403);
 for(const headers of [childHeaders,adultHeaders]){
  const status=await http.call('/v1/coach/status',headers);
  assert.equal(status.status,200);
  assert.deepEqual(JSON.parse(status.body),{available:true,mode:'model'});
 }
 assert.equal(statusCalls,2);
 assert.equal(modelCalls,0,'availability and denied requests do not dispatch a turn');
 for(const [index,headers] of [childHeaders,adultHeaders].entries()){
  const posted=await http.call('/v1/coach',headers,'POST',body);
  assert.equal(posted.status,200,posted.body);
  const result=JSON.parse(posted.body);
  assert.equal(result.mode,'model');
  assert.equal(result.reply.text,`Synthetic reply ${index+1}`);
  const replay=await http.call('/v1/coach',headers,'POST',body);
  assert.equal(replay.status,200);
  assert.equal(replay.body,posted.body);
 }
 assert.equal(modelCalls,2,'each role has one upstream turn and its own idempotent replay');
 const state=await gateway.repo.snapshot();
 assert.deepEqual(state.coachReceipts?.map(receipt=>[receipt.subject,receipt.state]),[
  [`family-designer:dev:${state.devTestGrants?.[0].id}`,'ready'],[`family-adult:adult:${adult.grant.id}`,'ready']]);
 assert.deepEqual(state.devSpend,{admittedMicroUsd:20000});
 assert.equal(state.jobs.length,0);
});

test('DEV configuration cannot start with production destinations, public workers, or an omitted independent target',async()=>{
 for(const patch of [{devAccess:undefined},{projectId:'family-game-factory-jzw'},
  {artifactBucket:'production-artifacts'},{appOrigin:'https://jzwyrzyk.github.io'},
  {workerRepositoryId:'1458899834'},{workerRepository:'family-game-factory-lab/family-game-factory-worker'},
  {workerWorkflow:'factory-private.yml'},{workerApprovedSha:undefined},{workerRepository:undefined},
  {sessionKey:config().previewKey},{schedulerEmail:'factory-scheduler@family-game-factory-jzw.iam.gserviceaccount.com'}])await assert.rejects(createGateway({...config(),...patch}));
});

test('generated preview requires its own signed adult IAP and the existing scoped ticket before returning game data',async()=>{
 const keys=await signer(),repo=new MemoryRepository(),previewKey=config().previewKey,id='synthetic-preview';
 await repo.transaction(s=>{s.revisions.push({id,familyId,parentId:null,projectId:id,
  game:{kind:'star-catcher-v1',target:5,seconds:15},devTestPolicyId:'fixture-provenance'});return true;});
 const c:PreviewConfig={previewOrigin:origin('preview'),previewKey,projectId,artifactBucket:projectId+'-artifacts',workspace:'dev-synthetic',
  devAccess:{...devAccess,iapAudience:audience('preview')}};
 const handler=createPreview(c,repo,async()=>keys.pair.publicKey),http=await server((req,res)=>void handler(req,res),new URL(c.previewOrigin).host);
 const expires=Date.now()+60000,cap=createHmac('sha256',previewKey).update(`${id}\n${familyId}\n${expires}`).digest('base64url');
 const url=`/preview/${id}?scope=${familyId}&expires=${expires}&cap=${cap}&channel=fixture-channel`;
 const headers={'x-goog-iap-jwt-assertion':await keys.token('preview')};
 try{
  assert.equal((await http.call('/health')).status,200);
  assert.equal((await http.call(url)).status,403);
  assert.equal((await http.call(url,{'x-goog-authenticated-user-email':'accounts.google.com:adult@example.com'})).status,403);
  assert.equal((await http.call(url,{'x-goog-iap-jwt-assertion':await keys.token('app')})).status,403);
  assert.equal((await http.call(url,{'x-goog-iap-jwt-assertion':await keys.token('preview','not-allowed@example.com')})).status,403);
  const ready=await http.call(url,headers);assert.equal(ready.status,200);assert.match(String(ready.headers['content-security-policy']),/default-src 'none'/);
  assert.equal((await http.call(url.replace(cap,'wrong-capability'),headers)).status,403);
  assert.equal((await http.call(url,{...headers,host:'production.example'})).status,403);
  assert.throws(()=>createPreview({...c,sessionKey:'forbidden-extra-secret'} as PreviewConfig,repo),/PREVIEW_CONFIG_MUST_NOT_CONTAIN_GATEWAY_SECRETS/);
 }finally{await http.close();}
});
