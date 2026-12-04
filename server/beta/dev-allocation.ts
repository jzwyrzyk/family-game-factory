import type {Documents} from './documents';

// One allocation per synthetic family and UTC month. The protected operator
// debits the household before it can install the same record in the family DB.
export interface DevFamilyAllocation {
 familyId:string;month:string;maxMicroUsd:number;expiresAt:number;source:string;
 householdManifestSha256:string;ownerApprovalSha256:string;policySha256:string;
}
export interface AllocationRecord {allocation:DevFamilyAllocation;state:'reserved'|'closed'|'settled';admitted?:number;spent?:number;generationPolicySha256?:string;workerBindingSha256?:string}
const fields=['expiresAt','familyId','householdManifestSha256','maxMicroUsd','month','ownerApprovalSha256','policySha256','source'];
export function checkAllocation(a:DevFamilyAllocation){
 if(!a||Object.keys(a).sort().join()!==fields.join()||
  typeof a.familyId!=='string'||!/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(a.familyId)||
  !/^\d{4}-(?:0[1-9]|1[0-2])$/.test(a.month)||!Number.isSafeInteger(a.maxMicroUsd)||a.maxMicroUsd<1||a.maxMicroUsd>50_000_000||
  !Number.isSafeInteger(a.expiresAt)||new Date(a.expiresAt-1).toISOString().slice(0,7)!==a.month||
  !/^[a-f0-9]{40}$/.test(a.source)||[a.householdManifestSha256,a.ownerApprovalSha256,a.policySha256].some(d=>typeof d!=='string'||!/^[a-f0-9]{64}$/.test(d)))
  throw Error('DEV_FAMILY_ALLOCATION_REQUIRED');
 return a;
}
export const allocationPath=(a:DevFamilyAllocation)=>'factoryBeta/dev-private/allocations/'+a.familyId+'-'+a.month;
export function sameAllocation(left:DevFamilyAllocation,right:DevFamilyAllocation){
 return fields.every(k=>left?.[k as keyof DevFamilyAllocation]===right[k as keyof DevFamilyAllocation]);
}
export async function activeAllocation(tx:Documents,a:DevFamilyAllocation,now=Date.now(),workerBindingSha256?:string){
 if(now>=a.expiresAt||new Date(now).toISOString().slice(0,7)!==a.month)return false;
 const record=await tx.get<AllocationRecord>(allocationPath(a));
 return record?.state==='reserved'&&(!workerBindingSha256||record.generationPolicySha256===a.policySha256&&record.workerBindingSha256===workerBindingSha256)&&sameAllocation(record.allocation,a);
}
