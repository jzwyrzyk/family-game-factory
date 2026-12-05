/** Protected operator only. Each database has a separate serializable transaction.
 * A failure between them holds funds. Replaying the same approval completes the transfer. */
import {readWorkspace,writeSerializedWorkspace} from '../../server/pipeline/workspace-state';
import type {PrivateArtifacts} from '../../server/storage/artifacts';
import type {AtomicStore,Documents} from '../../server/beta/documents';
import {allocationPath,checkAllocation,sameAllocation,type AllocationRecord,type DevFamilyAllocation} from '../../server/beta/dev-allocation';
import {validateDevAccess} from '../../server/dev-access';
import {reserveDevSpend} from '../../server/dev-test-policy';
import type {setProviderAllowance} from './dev_provider_ledger';

import {familyWorkerBindingDigest,type FamilyWorkerBinding} from '../../server/beta/dev-worker';

type HouseholdInput=Parameters<typeof setProviderAllowance>[0]&{familyGeneration?:FamilyWorkerBinding};
const household='dev-synthetic';
const scope={projectId:'jems-jzw-dev',workspace:household,familyId:household,artifactBucket:'jems-jzw-dev-artifacts',iapService:'jems-dev-app'} as const;
export async function transferFamilyAllocation(mode:'reserve'|'settle',a:DevFamilyAllocation,input:HouseholdInput,source:AtomicStore,families:AtomicStore,artifacts?:PrivateArtifacts){
 checkAllocation(a);
 const policy=validateDevAccess(input.devAccess,scope,input.providerEnv),path=allocationPath(a);
 if(!['reserve','settle'].includes(mode)||input.manifestSha256!==a.householdManifestSha256||input.month!==a.month||
   policy.projectNumber!=='300049441641'||policy.iapAudience!=='/projects/300049441641/locations/us-east5/services/jems-dev-app'||
   input.providerEnv.FACTORY_COACH_APPROVED!=='true'||a.expiresAt>policy.allowanceExpiresAt||a.maxMicroUsd>input.allowance||
   (input.familyGeneration!==undefined&&(input.capabilities!=='full-synthetic-ai'))||
   !['full-synthetic-ai','chat-read-aloud'].includes(input.capabilities??''))throw Error('DEV_FAMILY_RELEASE_REQUIRED');
 const ownerPath='factoryWorkspaces/'+household+'/familyAllocations/'+a.familyId+'-'+a.month;
 const generationPolicySha256=input.familyGeneration?a.policySha256:undefined;
 const workerBindingSha256=input.familyGeneration?familyWorkerBindingDigest(input.familyGeneration):undefined;
 const policyRecord={allocation:a,state:'reserved' as const,...(generationPolicySha256?{generationPolicySha256,workerBindingSha256}:{})};
 const priorMatches=(r:AllocationRecord|undefined)=>{if(r&&(!sameAllocation(r.allocation,a)||r.generationPolicySha256!==generationPolicySha256||r.workerBindingSha256!==workerBindingSha256))throw Error('DEV_FAMILY_ALLOCATION_CONFLICT');};
 if(mode==='settle'){
  const spent=await families.run(async tx=>{
   const r=await tx.get<AllocationRecord>(path);priorMatches(r);
   if(!r||r.state==='settled')throw Error('DEV_FAMILY_ALLOCATION_UNAVAILABLE');
   if(r.state==='closed')return r.spent!;
   const usage=await tx.get<{used:number;reserved:number}>('factoryBeta/dev-private/families/'+a.familyId+'/usage/'+a.month);
   if(usage&&(usage.reserved!==0||!Number.isSafeInteger(usage.used)||usage.used<0||usage.used>a.maxMicroUsd))throw Error('DEV_FAMILY_SETTLEMENT_PENDING');
   const spent=usage?.used??0;tx.set(path,{...r,state:'closed',spent});return spent;
  });
  if(!Number.isSafeInteger(spent)||spent<0||spent>a.maxMicroUsd)throw Error('DEV_FAMILY_SETTLEMENT_PENDING');
  await source.run(async tx=>{
   const prior=await tx.get<AllocationRecord>(ownerPath);priorMatches(prior);
   if(prior?.state==='settled'&&prior.spent===spent)return;
   if(prior?.state!=='reserved')throw Error('DEV_FAMILY_RESERVATION_MISSING');
   const loaded=await readWorkspace(tx,household,artifacts),ledger=loaded.state.ledgers[household];
   if(loaded.state.devSpend?.familyAllocation!==a.policySha256||!ledger||!Number.isSafeInteger(ledger.reserved)||ledger.reserved<a.maxMicroUsd||ledger.month<a.month||!Number.isSafeInteger(ledger.used)||ledger.used<0||!Number.isSafeInteger(ledger.used+spent))throw Error('DEV_FAMILY_RESERVATION_MISSING');
   ledger.reserved-=a.maxMicroUsd;if(ledger.month===a.month)ledger.used+=spent;
   const original=JSON.parse(loaded.originalParts.join(''));original.ledgers[household]=ledger;
   delete original.devSpend.familyAllocation;writeSerializedWorkspace(tx,loaded,JSON.stringify(original));tx.set(ownerPath,{...prior,state:'settled',spent});
  });
  return {state:'settled' as const,spent};
 }
 const inspectDestination=async(tx:Documents)=>{
  const record=await tx.get<AllocationRecord>(path);priorMatches(record);
  if(record){if(record.state!=='reserved')throw Error('DEV_FAMILY_ALLOCATION_CLOSED');return true;}
  const usage=await tx.get<{used:number;reserved:number}>('factoryBeta/dev-private/families/'+a.familyId+'/usage/'+a.month);
  if(usage&&(usage.used!==0||usage.reserved!==0))throw Error('DEV_FAMILY_USAGE_RECONCILIATION_REQUIRED');
  return false;
 };
 await families.run(inspectDestination,true);
 await source.run(async tx=>{
  const prior=await tx.get<AllocationRecord>(ownerPath);priorMatches(prior);
  if(prior){if(prior.state!=='reserved')throw Error('DEV_FAMILY_ALLOCATION_CLOSED');return;}
  const now=Date.now();if(now>=a.expiresAt||new Date(now).toISOString().slice(0,7)!==a.month)throw Error('DEV_FAMILY_ALLOCATION_EXPIRED');
  const receipt=await tx.get<{manifestSha256:string;allowance:number;capabilities?:string}>('factoryWorkspaces/'+household+'/providerAllowances/'+a.month+'-'+input.manifestSha256);
  const loaded=await readWorkspace(tx,household,artifacts),s=loaded.state,ledger=s.ledgers[household];
  const window=s.devSpend?.approvedWindow;
  if(window&&a.expiresAt>window.expiresAt||input.capabilities==='full-synthetic-ai'&&!window)throw Error('DEV_FAMILY_RELEASE_REQUIRED');
  if(!receipt||receipt.manifestSha256!==input.manifestSha256||receipt.allowance!==input.allowance||
   (receipt.capabilities??'chat-read-aloud')!==input.capabilities||!ledger?.paidEnabled||s.platformSpendingStopped||
   ledger.month!==a.month||ledger.allowance!==input.allowance||![ledger.used,ledger.reserved].every(v=>Number.isSafeInteger(v)&&v>=0)||
   ledger.reserved!==0||ledger.used+ledger.reserved+a.maxMicroUsd>ledger.allowance)throw Error('DEV_HOUSEHOLD_FUNDS_UNAVAILABLE');
  reserveDevSpend(s,policy,a.maxMicroUsd);s.devSpend!.familyAllocation=a.policySha256;ledger.reserved+=a.maxMicroUsd;
  const original=JSON.parse(loaded.originalParts.join(''));original.devSpend=s.devSpend;original.ledgers[household]=ledger;
  writeSerializedWorkspace(tx,loaded,JSON.stringify(original));tx.create(ownerPath,policyRecord);
 });
 await families.run(async tx=>{
  if(await inspectDestination(tx))return;
  // A source reservation acquired before expiry still needs a destination
  // record so settlement can release an unused hold after an interrupted transfer.
  tx.create(path,policyRecord);
 });
 return {state:'reserved' as const};
}

import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {firestoreStore} from '../../server/beta/documents';
import {databaseFor} from '../../server/storage/database';
import {familyDevTarget} from '../../server/beta/dev-family-target.mjs';
import {GcsPrivateArtifacts} from '../../server/storage/artifacts';
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
 (async()=>{
  if(process.env.K_SERVICE||process.env.FIRESTORE_EMULATOR_HOST)throw Error('DEV_FINANCIAL_OPERATOR_REQUIRED');
  const {operation,allocation,householdInput}=JSON.parse(readFileSync(0,'utf8'));
  const primary=databaseFor(scope),destination=databaseFor(familyDevTarget);
  try{
   const result=await transferFamilyAllocation(operation,allocation,householdInput,firestoreStore(primary),firestoreStore(destination),new GcsPrivateArtifacts(scope.artifactBucket,household));
   console.log(JSON.stringify(result));
  }finally{await Promise.all([primary.terminate(),destination.terminate()]);}
 })().catch(()=>{console.error('DEV family allocation was not confirmed. Retry with the same protected inputs and read back both records.');process.exitCode=1;});
}
