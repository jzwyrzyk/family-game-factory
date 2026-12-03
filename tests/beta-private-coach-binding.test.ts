import assert from 'node:assert/strict';
import {test} from 'node:test';
import {generateKeyPair,SignJWT} from 'jose';
import {createServer} from 'node:http';
import type {AddressInfo} from 'node:net';
import {familyDevTarget as target} from '../server/beta/dev-family-target.mjs';
import {familyCoachTermsDigest,selectedCoachEnvironment} from '../server/beta/dev-coach-policy.mjs';
import {dedicatedCoachRuntime,googleCallerVerifier,privateCoachHandler,type PrivateCoachRuntime} from '../server/coach/private-executor';
import {devServiceOrigin} from '../server/dev-access';

test('shared DEV Coach keeps household and family identities separate and limits family calls to the reviewed policy',async()=>{
 const family=target.gateway+'@'+target.projectId+'.iam.gserviceaccount.com',household='jems-dev-gateway@'+target.projectId+'.iam.gserviceaccount.com';
 const audience=devServiceOrigin(target,'coach'),digest='d'.repeat(64),expiresAt=Date.now()+60000;
 const env:Record<string,string>={K_SERVICE:'jems-dev-coach',FACTORY_ENVIRONMENT:'development',FACTORY_DEV_PROJECT_ID:target.projectId,FACTORY_DEV_PROJECT_NUMBER:target.projectNumber,
  FACTORY_DEV_REGION:target.region,FACTORY_COACH_GATEWAY_SERVICE_ACCOUNT:household,FACTORY_COACH_PRIVATE_AUDIENCE:audience,FACTORY_COACH_EXECUTION_ENV:'dedicated-cloud-run',
  FACTORY_COACH_PRIVATE_OPENAI_API_KEY:'synthetic-fixture-unused-key',FACTORY_COACH_APPROVED:'true',FACTORY_COACH_PRIVACY_APPROVED:'true',FACTORY_COACH_SAFEGUARDS_APPROVED:'true',
  FACTORY_COACH_ZDR_VERIFIED:'true',FACTORY_COACH_PRIVATE_EXECUTION_APPROVED:'true',FACTORY_COACH_MODEL:'fixture',FACTORY_COACH_MAX_MICRO_USD:'10000',
  FACTORY_COACH_INPUT_PRICE:'10',FACTORY_COACH_OUTPUT_PRICE:'10',FACTORY_COACH_PRICES_REVIEWED:new Date().toISOString(),FACTORY_COACH_INPUT_CHARS:'16000',FACTORY_COACH_OUTPUT_TOKENS:'800'};
 const ordinary:PrivateCoachRuntime=dedicatedCoachRuntime(env);assert.equal(ordinary.familyCaller,undefined);
 const protectedEnv={...env,JEMS_DEV_FAMILY_COACH_POLICY_SHA256:digest,JEMS_DEV_FAMILY_COACH_TERMS_SHA256:familyCoachTermsDigest(selectedCoachEnvironment(env)),JEMS_DEV_FAMILY_COACH_EXPIRES_AT:String(expiresAt)};
 const runtime:PrivateCoachRuntime=dedicatedCoachRuntime(protectedEnv);
 assert.ok(runtime.familyCaller);assert.throws(()=>dedicatedCoachRuntime({...protectedEnv,FACTORY_COACH_MODEL:'other'}));
 assert.throws(()=>dedicatedCoachRuntime({...protectedEnv,FACTORY_COACH_GATEWAY_SERVICE_ACCOUNT:family}));
 assert.throws(()=>googleCallerVerifier(audience,family,env,undefined,true));
 const keys=await generateKeyPair('RS256');
 const issued=(email:string,aud=audience)=>new SignJWT({email,email_verified:true}).setProtectedHeader({alg:'RS256'})
  .setIssuer('https://accounts.google.com').setAudience(aud).setIssuedAt().setExpirationTime('1m').sign(keys.privateKey);
 const familyToken=await issued(family),standardToken=await issued(household);
 const familyCheck=googleCallerVerifier(audience,family,protectedEnv,async()=>keys.publicKey,true);
 assert.equal(await familyCheck(familyToken),true);assert.equal(await familyCheck(standardToken),false);
 await assert.rejects(familyCheck(await issued(family,'https://other.invalid')));
 const {familyCaller}=runtime;familyCaller.verify=familyCheck;
 let prompts=0;
 const handler=privateCoachHandler({...runtime,verifyCaller:googleCallerVerifier(audience,household,protectedEnv,async()=>keys.publicKey),
  provider:{readiness:async()=>true,complete:async()=>{prompts++;throw Error('Synthetic provider refused');}}});
 const server=createServer((req,res)=>{void handler(req,res);});await new Promise<void>(resolve=>server.listen(0,'127.0.0.1',resolve));
 try{
  const origin='http://127.0.0.1:'+(server.address() as AddressInfo).port;
  const check=(path:string,token:string,policy?:string)=>fetch(origin+path,{headers:{Authorization:'Bearer '+token,'X-Factory-Request':'1',...(policy?{'X-Jems-Family-Coach-Policy':policy}:{})}});
  assert.equal((await check('/v1/private-coach/status',standardToken)).status,200);
  assert.equal((await check('/v1/private-coach/status',familyToken)).status,403);
  assert.equal((await check('/v1/private-coach/status',standardToken,digest)).status,403);
  assert.equal((await check('/v1/private-coach/status',familyToken,'e'.repeat(64))).status,403);
  assert.equal((await check('/v1/private-coach/status',familyToken,digest)).status,200);
  assert.equal((await check('/v1/private-coach/audio/status',familyToken,digest)).status,403);
  familyCaller.expiresAt=Date.now()-1;
  assert.equal((await check('/v1/private-coach/status',familyToken,digest)).status,403);assert.equal(prompts,0);
 }finally{server.closeAllConnections();await new Promise<void>(resolve=>server.close(()=>resolve()));}
});
