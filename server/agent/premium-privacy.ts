/** Non-ZDR authorization is available only to the isolated adult synthetic DEV
 * stack and its authenticated private hosted worker. A serialized approval is
 * not runtime authority. All other consumers retain mandatory ZDR. */
import {requireDevPolicy,type DevAccessPolicy} from '../dev-access';
import type {PipelineState} from '../pipeline/types';

export const SYNTHETIC_PREMIUM_MODE='jems-dev-adult-synthetic-standard-retention-v1' as const;
const projectId='jems-jzw-dev',projectNumber='300049441641',familyId='dev-synthetic';
const repository='family-game-factory-lab/family-game-factory-worker-dev',repositoryId='1476797549',ownerId='357047835';
const origin='https://jems-dev-gateway-300049441641.us-east5.run.app';
const sha=(value:unknown):value is string=>typeof value==='string'&&/^[a-f0-9]{40}$/.test(value);
export interface SyntheticPremiumPrivacy {
 mode:typeof SYNTHETIC_PREMIUM_MODE;
 projectId:typeof projectId;projectNumber:typeof projectNumber;familyId:typeof familyId;workspace:typeof familyId;
 applicationSha:string;workerSha:string;startsAtUtcMs:number;expiresAtUtcMs:number;
 adultOnly:true;syntheticDataOnly:true;standardRetentionAcknowledged:true;
}
export type SyntheticPremiumAuthorization=Readonly<SyntheticPremiumPrivacy>;
const proofs=new WeakSet<object>();
const fields=['mode','projectId','projectNumber','familyId','workspace','applicationSha','workerSha','startsAtUtcMs','expiresAtUtcMs','adultOnly','syntheticDataOnly','standardRetentionAcknowledged'] as const;
const denied=():never=>{throw Error('PREMIUM_PROVIDER_APPROVAL_REQUIRED');};
export function validateSyntheticPremiumPrivacy(value:unknown,now=Date.now()):asserts value is SyntheticPremiumPrivacy{
 const p=value as SyntheticPremiumPrivacy;
 if(!p||typeof p!=='object'||Array.isArray(p)||Object.keys(p).length!==fields.length||
  !fields.every(k=>Object.hasOwn(p,k))||p.mode!==SYNTHETIC_PREMIUM_MODE||
  p.projectId!==projectId||p.projectNumber!==projectNumber||p.familyId!==familyId||p.workspace!==familyId||
  p.adultOnly!==true||p.syntheticDataOnly!==true||p.standardRetentionAcknowledged!==true||
  !sha(p.applicationSha)||!sha(p.workerSha)||!Number.isSafeInteger(p.startsAtUtcMs)||
  !Number.isSafeInteger(p.expiresAtUtcMs)||p.startsAtUtcMs<=0||
  p.expiresAtUtcMs-p.startsAtUtcMs!==30*86400000||now>=p.expiresAtUtcMs)denied();
}
function mint(p:SyntheticPremiumPrivacy):SyntheticPremiumAuthorization{
 const proof=Object.freeze({...p});proofs.add(proof);return proof;
}
export function requireSyntheticPremiumAuthorization(p:SyntheticPremiumPrivacy,proof?:SyntheticPremiumAuthorization){
 validateSyntheticPremiumPrivacy(p);
 if(!proof||!proofs.has(proof)||!fields.every(k=>p[k]===proof[k]))denied();
}
interface GatewayBinding {
 applicationSha:string;workerSha?:string;workerRepository?:string;workerRepositoryId?:string;
 workerWorkflow?:string;gatewayOrigin:string;localFile?:string;
}
/** Call only after the gateway's existing Cloud Run metadata/project readback.
 * No local-file, TEST, production or family-beta route may mint this proof. */
export function syntheticPremiumGatewayAuthorization(p:SyntheticPremiumPrivacy,policy:DevAccessPolicy|undefined,
 binding:GatewayBinding,env:NodeJS.ProcessEnv=process.env){
 validateSyntheticPremiumPrivacy(p);
 if(!policy)denied();
 requireDevPolicy(policy!);
 if(env.FACTORY_ENVIRONMENT!=='development'||env.K_SERVICE!=='jems-dev-gateway'||binding.localFile!==undefined||
  policy!.projectId!==projectId||policy!.projectNumber!==projectNumber||
  policy!.environment!=='development'||policy!.syntheticDataOnly!==true||
  policy!.syntheticFamilyId!==familyId||policy!.syntheticWorkspace!==familyId||
  policy!.workerOwner!=='family-game-factory-lab'||policy!.workerOwnerId!==ownerId||
  !policy!.fullProviderWindowRequired||policy!.maxTotalMicroUsd>25_000_000||
  policy!.allowanceExpiresAt!==p.expiresAtUtcMs||
  binding.applicationSha!==p.applicationSha||binding.workerSha!==p.workerSha||
  binding.workerRepository!==repository||binding.workerRepositoryId!==repositoryId||
  binding.workerWorkflow!=='factory-private-dev.yml'||binding.gatewayOrigin!==origin)denied();
 return mint(p);
}
/** The claim is fetched from the pinned HTTPS gateway using the existing
 * signed GitHub OIDC identity. Its returned approval is not enough by itself:
 * require the exact DEV hosted workflow/source/repository environment as well. */
export function syntheticPremiumWorkerAuthorization(p:SyntheticPremiumPrivacy,stage:string,env:NodeJS.ProcessEnv=process.env){
 validateSyntheticPremiumPrivacy(p);
 if(Date.now()<p.startsAtUtcMs||!['generate','review'].includes(stage)||
  env.GITHUB_ACTIONS!=='true'||env.RUNNER_ENVIRONMENT!=='github-hosted'||
  env.GITHUB_EVENT_NAME!=='workflow_dispatch'||env.GITHUB_RUN_ATTEMPT!=='1'||
  !/^[1-9][0-9]*$/.test(env.GITHUB_RUN_ID||'')||
  env.GITHUB_REPOSITORY!==repository||env.GITHUB_REPOSITORY_ID!==repositoryId||
  env.GITHUB_REPOSITORY_OWNER_ID!==ownerId||env.GITHUB_REF!=='refs/heads/main'||
  env.GITHUB_SHA!==p.workerSha||env.GITHUB_WORKFLOW_SHA!==p.workerSha||
  env.GITHUB_WORKFLOW_REF!==repository+'/.github/workflows/factory-private-dev.yml@refs/heads/main'||
  env.FACTORY_REVIEWED_SOURCE_SHA!==p.applicationSha||env.FACTORY_GATEWAY_URL!==origin)denied();
 return mint(p);
}
/** Match the durable financial window rather than a browser-provided flag.
 * The existing transaction independently enforces concurrent-operation,
 * lineage and cumulative-spend caps. */
export function syntheticPremiumWindowOpen(state:PipelineState,proof:SyntheticPremiumAuthorization,now=Date.now()){
 const w=state.devSpend?.approvedWindow;
 return proofs.has(proof)&&!!w&&w.startsAt===proof.startsAtUtcMs&&w.expiresAt===proof.expiresAtUtcMs&&
  now>=proof.startsAtUtcMs&&now<proof.expiresAtUtcMs&&Number.isSafeInteger(w.totalMicroUsd)&&
  w.totalMicroUsd>0&&w.totalMicroUsd<=25_000_000&&!state.devSpend?.familyAllocation;
}
