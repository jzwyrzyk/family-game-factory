import {checkFamilyGenerationReview,familySandboxImage,familyWorker} from './dev-worker';
import {familyCoachDigest,selectedCoachEnvironment} from './dev-coach-policy.mjs';
import {devServiceOrigin} from '../dev-access';
import type {IncomingMessage,ServerResponse} from 'node:http';
import type {GatewayConfig} from '../gateway';
import type {PreviewRouting} from './preview';
import {verifyAdministrator} from './iap';
import {familyOrigin,uuid} from './model';
import {familyDevTarget as target} from './dev-family-target.mjs';

type FamilyPreviewSettings = PreviewRouting & {projectId:string;artifactBucket:string;platformMode?:string;
  devSyntheticFamilyId?:string;devIapSubject?:string;householdViewer?:unknown};
// Closed DEV settings intentionally omit GitHub dispatch credentials.
type ClosedGatewaySettings = Omit<GatewayConfig,'approval'|'githubAppId'|'githubInstallationId'|'githubPrivateKey'> & {approval:{enabled:boolean}} &
 Partial<Pick<GatewayConfig,'githubAppId'|'githubInstallationId'|'githubPrivateKey'>>;
type Role = 'gateway'|'preview'|'callback';
export const familyGatewayRole=(env:NodeJS.ProcessEnv=process.env)=>env.K_SERVICE===familyWorker.service?'callback':'gateway';

export function familyDevAccess(role:Role, settings:ClosedGatewaySettings|FamilyPreviewSettings, env:NodeJS.ProcessEnv=process.env){
 const gateway=role!=='preview'?settings as ClosedGatewaySettings:undefined;
 const preview=role==='preview'?settings as FamilyPreviewSettings:undefined;
 const environment=gateway?.beta?.environment??preview?.environment;
 const familyId=gateway?.beta?.devSyntheticFamilyId??preview?.devSyntheticFamilyId;
 const bound=env.K_SERVICE===(role==='callback'?familyWorker.service:target[role]);
 const requested=bound||env.JEMS_DEV_FAMILY_HOST!==undefined||environment==='dev-private'||familyId!==undefined||
  settings.artifactBucket===target.artifactBucket||settings.projectId===target.projectId&&settings.platformMode==='PRIVATE_FAMILY_BETA';
 if(!requested)return;
 const hubOrigin=gateway?.beta?.hubOrigin??preview?.hubOrigin,previewOrigin=settings.previewOrigin;
 const subject=gateway?.beta?.administrator.subject??preview?.devIapSubject;
 const audience=env.JEMS_DEV_FAMILY_IAP_AUDIENCE;
 if(!bound||settings.projectId!==target.projectId||settings.artifactBucket!==target.artifactBucket||
  settings.platformMode!=='PRIVATE_FAMILY_BETA'||environment!=='dev-private'||!uuid(familyId)||!hubOrigin||
  env.JEMS_DEV_FAMILY_HUB!==hubOrigin||env.JEMS_DEV_FAMILY_PREVIEW!==previewOrigin||
  ![hubOrigin,previewOrigin].every(o=>/^https:\/\/[a-z0-9-]+(?:\.[a-z0-9-]+)+$/.test(o))||
  hubOrigin===previewOrigin||previewOrigin.endsWith('.'+new URL(hubOrigin).host)||hubOrigin.endsWith('.'+new URL(previewOrigin).host)||
  env.JEMS_DEV_FAMILY_HOST!==new URL(familyOrigin({hubOrigin},familyId)).host||
  !audience||!new RegExp('^/projects/'+target.projectNumber+'/global/backendServices/[1-9][0-9]{0,19}$').test(audience)||
  typeof subject!=='string'||!(/^[\w:.@-]{1,200}$/).test(subject)||preview?.householdViewer)
  throw Error('DEV_FAMILY_BINDING_REQUIRED');
 const allocation=gateway?.beta?.devCoachAllocation;
 const funded=!!allocation, generation=gateway?.beta?.devGeneration;
 if(role==='callback'&&!generation)throw Error('DEV_FAMILY_WORKER_BINDING_REQUIRED');
 if(generation&&gateway){
  checkFamilyGenerationReview(generation);
  if(!funded||gateway.workerApprovedSha!==generation.workerSha||gateway.workerWorkflow!==familyWorker.workflow||gateway.workerRepository!==familyWorker.repository||gateway.workerRepositoryId!==familyWorker.repositoryId||gateway.beta?.workerRoute!==familyWorker.route||
   gateway.githubAppId!==generation.githubAppId||gateway.githubInstallationId!==generation.githubInstallationId||gateway.githubPrivateKeyFile!=='/var/secrets/family-worker/private-key'||
   gateway.gameArtWorker?.sourceSha!==gateway.approvedSha||gateway.gameArtWorker?.workerSha!==generation.workerSha||gateway.gameArtWorker?.sandboxImage!==familySandboxImage(generation)||gateway.gameArtWorker?.sandboxSourceSha!==generation.sandboxSourceSha||gateway.maxJobMicroUsd!==generation.maxJobMicroUsd||JSON.stringify(gateway.approval)!==JSON.stringify(generation.approval)||env.FACTORY_ACTIONS_APPROVED!=='true')throw Error('DEV_FAMILY_WORKER_BINDING_REQUIRED');
 }
 if(funded){
  const values=selectedCoachEnvironment(env);
  if(allocation.source!==gateway?.approvedSha||allocation.familyId!==familyId||gateway.coachPrivateOrigin!==devServiceOrigin(target,'coach')||
   Number(values.FACTORY_COACH_MAX_MICRO_USD)>allocation.maxMicroUsd||
   allocation.policySha256!==env.JEMS_DEV_FAMILY_COACH_POLICY_SHA256||familyCoachDigest(allocation,gateway.beta!.providerEvidence,values,generation)!==allocation.policySha256)
   throw Error('DEV_FAMILY_COACH_POLICY_REQUIRED');
 }
 if(!funded&&env.JEMS_DEV_FAMILY_COACH_POLICY_SHA256!==undefined)throw Error('DEV_FAMILY_COACH_POLICY_REQUIRED');
 if(gateway&&(gateway.beta?.administrator.audience!==audience||gateway.active!==!!generation||gateway.approval?.enabled!==!!generation||
  gateway.premiumApproval||gateway.testExecution||!generation&&gateway.beta?.workerRoute||!funded&&gateway.beta?.providerEvidence.length||
  !generation&&(gateway.workerRepository||gateway.workerApprovedSha||gateway.workerWorkflow||gateway.workerRepositoryId||
  gateway.githubPrivateKey||gateway.githubPrivateKeyFile||gateway.githubAppId||gateway.githubInstallationId)||
  gateway.devAccess||gateway.testTrial||gateway.householdPrivateHost||gateway.schedulerEmail!==env.JEMS_DEV_FAMILY_SCHEDULER||
  (gateway.schedulerEmail!==undefined&&gateway.schedulerEmail!==target.schedulerIdentity)||
  (gateway.artworkRecovery?.enabled||gateway.beta?.continuity?.backupSchedule?.enabled)&&!gateway.schedulerEmail||!funded&&gateway.coachPrivateOrigin||gateway.householdRecovery||gateway.householdBudgetBinding||
  gateway.artworkRecovery?.enabled&&gateway.artworkRecovery.bucket!==target.recoveryBucket||
  Object.entries(env).some(([name,value])=>value==='true'&&/^FACTORY_.*(?:APPROVED|PILOT_MODE)$/.test(name)&&!(funded&&Object.hasOwn(selectedCoachEnvironment(env),name))&&!(generation&&name==='FACTORY_ACTIONS_APPROVED'))))
  throw Error('DEV_FAMILY_ACTIVATION_HELD');
 return {role,scheduler:gateway?.schedulerEmail,hub:new URL(hubOrigin).host,workshop:env.JEMS_DEV_FAMILY_HOST,preview:new URL(previewOrigin).host,administrator:{audience,subject}};
}

export function guardFamilyDev(access:NonNullable<ReturnType<typeof familyDevAccess>>,
 handler:(req:IncomingMessage,res:ServerResponse)=>unknown,verify=verifyAdministrator){
 return async(req:IncomingMessage,res:ServerResponse)=>{
  const host=req.headers.host;
  if(access.role==='callback'){res.writeHead(403);res.end();return;}
  try{
   if(access.role==='preview'?host!==access.preview:host!==access.hub&&host!==access.workshop)throw Error();
   if(access.role==='preview'&&req.url==='/family-preview'&&req.headers.origin!=='https://'+access.workshop)throw Error();
   if(access.scheduler&&host===access.hub&&req.url==='/v1/internal/dispatch'){
    if(req.method!=='POST'||req.headers.origin||req.headers.cookie||!/^Bearer [^\s]+$/.test(req.headers.authorization??''))throw Error();
    // Only the existing scheduler handler receives this route. It verifies Google's
    // signature, issuer, exact audience, email and verified-email claim before any work.
    return handler(req,res);
   }
   const assertion=req.headers['x-goog-iap-jwt-assertion'];
   if(typeof assertion!=='string')throw Error();
   await verify(assertion,access);
  }catch{res.writeHead(403,{'Cache-Control':'no-store'});res.end('Private DEV access required');return;}
  return handler(req,res);
 };
}
