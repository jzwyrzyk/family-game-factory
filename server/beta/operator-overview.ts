/** Read models for operations, not a product-tracking or child-content feed. */
import type {Documents} from './documents';
import type {FamilyDirectory,Usage} from './store';
import type {PipelineState,JobStatus} from '../pipeline/types';
import type {Family} from './model';
import {betaNotice,participationNotice,uuid} from './model';
import {operatorActions,operatorRefusals} from './operator-commands';

export const jobStates:JobStatus[]=['draft','queued','building','testing','ready','failed','cancelled'];
export interface OperationsProjection {schema:'jems.operations.v1';updatedAt:number;retainedJobs:Record<JobStatus,number>}
export function operationsProjection(state:PipelineState,now:number):OperationsProjection{
 const retainedJobs=Object.fromEntries(jobStates.map(status=>[status,0])) as Record<JobStatus,number>;
 for(const job of state.jobs){if(!jobStates.includes(job.status))throw Error('INVALID_JOB_STATUS');retainedJobs[job.status]++;}
 return {schema:'jems.operations.v1',updatedAt:now,retainedJobs};
}
const count=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0;
const ledger=(value:Usage|undefined)=>{if(value&&(!count(value.used)||!count(value.reserved)))throw Error('INVALID_LEDGER');return {used:value?.used??0,reserved:value?.reserved??0};};
function projection(raw:OperationsProjection|undefined):OperationsProjection|null{
 if(!raw||raw.schema!=='jems.operations.v1'||!count(raw.updatedAt)||jobStates.some(s=>!count(raw.retainedJobs?.[s])))return null;
 return {schema:raw.schema,updatedAt:raw.updatedAt,retainedJobs:Object.fromEntries(jobStates.map(s=>[s,raw.retainedJobs[s]])) as Record<JobStatus,number>};
}
function artworkHealth(raw:Record<string,unknown>|undefined,enabled:boolean){
 const unavailable={state:enabled?'unknown':'disabled',updatedAt:null,profilesCovered:null,snapshots:null,originals:null,bytes:null,pendingCount:null,lastVerifiedAt:null,recovery:{state:'unknown',lastVerifiedAt:null}};
 if(!enabled||!raw||raw.schema!=='jems.artwork-health.v1'||!['updatedAt','profilesCovered','snapshots','originals','bytes','pendingCount'].every(k=>count(raw[k]))||raw.lastVerifiedAt!==null&&!count(raw.lastVerifiedAt))return unavailable;
 const recovery=raw.recovery as {state?:unknown;lastVerifiedAt?:unknown}|undefined;
 return {state:'observed',updatedAt:raw.updatedAt as number,profilesCovered:raw.profilesCovered as number,snapshots:raw.snapshots as number,
  originals:raw.originals as number,bytes:raw.bytes as number,pendingCount:raw.pendingCount as number,lastVerifiedAt:raw.lastVerifiedAt as number|null,
  recovery:recovery?.state==='verified'&&count(recovery.lastVerifiedAt)?{state:'verified',lastVerifiedAt:recovery.lastVerifiedAt}:{state:'unknown',lastVerifiedAt:null}};
}
function invitation(f:Family,now:number){
 if(!f.invitation)return 'not-issued';
 if(f.invitation.revokedAt)return 'revoked';
 if(f.invitation.usedAt)return 'redeemed';
 return f.invitation.expiresAt<=now?'expired':'awaiting-redemption';
}
function nextStep(f:Family,now:number,openRequests:number|null){
 if(f.request?.kind==='deletion')return f.request.state==='completed'?'Account erased; retain only its permitted completion evidence.':f.request.state==='deleting'?'Restricted executor must complete the approved deletion case.':'Independently verify the deletion case and settle outstanding work.';
 if(f.status==='revoked')return 'Access permanently revoked. Do not reuse this workshop identity.';
 if(f.status==='suspended')return 'Review the pause; privacy rights remain a separate authorized route.';
 if(f.status==='pending')return 'Contact the invited adult independently and verify the pairing code.';
 if(f.status==='invited')return ['expired','revoked','not-issued'].includes(invitation(f,now))?'Review the approved adult contact and issue a fresh invitation.':'Waiting for the invited adult to redeem the private code.';
 if(f.guardian.noticeVersion!==betaNotice||f.guardian.participationVersion!==participationNotice)return 'The guardian must review the current family notices.';
 if(f.request?.state==='requested')return 'Independently verify and release this exact export case.';
 if(openRequests)return 'Review '+openRequests+' open parent '+(openRequests===1?'request':'requests')+' and record the scoped next step in Requests.';
 return 'Family participation is verified. Optional processing, copies and spending have separate gates.';
}
export async function readOperatorOverview(d:FamilyDirectory,tx:Documents,now:number){
 const ids=(await tx.get<{ids:string[]}>(d.root+'/metadata/directory'))?.ids??[];
 if(ids.length>40||new Set(ids).size!==ids.length||ids.some(id=>!uuid(id)))throw Error('BETA_CAPACITY');
 const month=new Date(now).toISOString().slice(0,7),policy=await d.policy(tx);
 const usage=ledger(await tx.get<Usage>(d.root+'/usage/'+month));
 const families=await Promise.all(ids.map(async id=>{
  const f=await d.family(tx,id),base=d.path(id);
  const [monthly,operations,requests,artwork]=await Promise.all([
   tx.get<Usage>(base+'/usage/'+month),tx.get<OperationsProjection>(base+'/metadata/operations'),
   tx.get<{open:number}>(base+'/metadata/request-activity'),tx.get<Record<string,unknown>>(base+'/metadata/artwork-health')]);
  const erased=f.request?.kind==='deletion'&&['deleting','completed'].includes(f.request.state);
  const openRequests=erased?0:requests&&count(requests.open)?requests.open:null;
  return {id:f.id,contactRef:f.guardian.contactRef,status:f.status,createdAt:f.createdAt,verifiedAt:f.guardian.verifiedAt??null,
   invitation:invitation(f,now),invitationExpiresAt:f.invitation?.expiresAt??null,nextStep:nextStep(f,now,openRequests),
   allowance:f.allowance,usage:ledger(monthly),paused:f.paused,generationPaused:f.generationPaused,
   pendingCase:f.request?{kind:f.request.kind,state:f.request.state,at:f.request.at}:null,
   openRequests,
   operations:erased?null:projection(operations),
   artwork:artworkHealth(erased?undefined:artwork,d.config.continuity?.enabled===true&&d.config.continuity.nativeArtworkCopies===true)};
 }));
 const observed=families.filter(f=>f.operations!==null),retainedJobs=Object.fromEntries(jobStates.map(s=>[s,observed.reduce((sum,f)=>sum+f.operations!.retainedJobs[s],0)]));
 return {asOf:now,environment:d.config.environment,mode:'PRIVATE_FAMILY_BETA',capacity:{records:families.length,limit:40},month,
  accounts:{verified:families.filter(f=>f.verifiedAt!==null).length,pendingVerification:families.filter(f=>f.status==='pending').length,
   awaitingInvitation:families.filter(f=>f.status==='invited'&&['not-issued','expired','revoked'].includes(f.invitation)).length,
   awaitingRedemption:families.filter(f=>f.invitation==='awaiting-redemption'&&f.status==='invited').length,
   suspended:families.filter(f=>f.status==='suspended').length,retired:families.filter(f=>f.status==='revoked').length},
  usage:{...usage,limit:policy.monthlyLimit,remaining:Math.max(0,policy.monthlyLimit-usage.used-usage.reserved),stopped:policy.stop,
   source:'transactional-usage-ledger',basis:'current UTC month; other periods and outstanding work remain visible in each family'},
  outcomes:{state:observed.length?'observed':'unknown',familiesObserved:observed.length,familiesTotal:families.length,retainedJobs,
   basis:'Retained server job states at each last committed workspace update, not lifetime builds, child play or learning achievement.'},
  productActivity:{state:'unavailable',reason:'Local activity, Keep, return and learning use are not collected by this operations view.'},
  billing:{state:'not-enabled',reason:'No billing ledger is connected. AI usage and reservations are not sales.'},
  service:{state:'not-observed',reason:'Configuration and stored receipts do not prove current service or provider availability.'},
  access:{model:'single-owner',authorization:'signed-IAP-and-operator-verifier',mfa:'deployment-verification-required',impersonation:false},families};
}
export async function readOperatorAudit(d:FamilyDirectory,tx:Documents){
 const rows=await tx.page<Record<string,unknown>>(d.root+'/audit','',51);
 const entries=rows.slice(0,50).flatMap<{at:number;actor:string;action:string;target:string|null;commandId:string|null;status:string;errorCode:string|null}>(({value})=>{
  if(!['operator-command-v1','operator-auth-v1'].includes(String(value.schema))||!count(value.at)||typeof value.actor!=='string'||!/^[a-f0-9]{64}$/.test(value.actor))return [];
  if(value.schema==='operator-auth-v1'&&value.action==='reauth-denied')return [{at:value.at,actor:value.actor,action:'reauth-denied',target:null,commandId:null,status:'refused',errorCode:'ADMIN_REQUIRED'}];
  if(!operatorActions.includes(value.action as never)||!uuid(value.commandId)||typeof value.target!=='string'||!(['platform','new'].includes(value.target)||uuid(value.target))||!['completed','refused'].includes(String(value.status))||value.errorCode!==null&&!operatorRefusals.has(String(value.errorCode)))return [];
  return [{at:value.at,actor:value.actor,action:String(value.action),target:value.target,commandId:value.commandId,status:String(value.status),errorCode:value.errorCode===null?null:String(value.errorCode)}];
 });
 return {entries,limit:50,more:rows.length>50,coverage:'Newest indexed operator outcomes since command receipts were introduced; legacy unordered audit remains retained separately.'};
}
