/** Private, parent-authored requests. Intake never authorizes export or erasure.
 * No transcript, drawing, screenshot, device fingerprint or attachment is captured. */
import {randomUUID} from 'node:crypto';
import {signSession,verifySession} from '../pipeline/auth';
import {assertParentSession,checkParentPassphrase,cookieValue,firstPartyCookie,lockParentSession} from '../trusted-devices';
import {activeFamily,type Family,uuid} from './model';
import {digest,exact,internalCookies,liveSession,metadataParent,metadataSession,parentDevices} from './access';
import type {Documents} from './documents';
import type {FamilyDirectory} from './store';

export const requestKinds=['export','deletion','correction','guardian-change','support','safety'] as const;
export const requestTopics=['general','account','saving','learning','accessibility','inappropriate-content','privacy'] as const;
export const requestStatuses=['received','in-review','awaiting-parent','ready','closed'] as const;
export const coverageKinds=['localDevices','serverRecords','privateCopies','providers','backups','queuedWork'] as const;
type Kind=typeof requestKinds[number];
type Topic=typeof requestTopics[number];
type Status=typeof requestStatuses[number];
type Outcome='fulfilled'|'not-completed'|'cancelled';
export type Coverage=Record<typeof coverageKinds[number],'verified'|'not-applicable'|'remaining'>;
export interface ParentRequest {
 id:string;familyId:string;guardianId:string;kind:Kind;profileId:string|null;topic:Topic;message:string;
 status:Status;version:number;createdAt:number;updatedAt:number;response:string;outcome:Outcome|null;
 coverage:Coverage|null;fulfillmentRequestId:string|null;receiptDigest?:string;
}
interface RequestOperation {recordId:string;payloadHash:string}
interface RequestActivity {open:number;start:number;count:number}
const recordKey=(now:number,id:string)=>String(9999999999999-now).padStart(13,'0')+'-'+id;
const isRecordKey=(value:unknown):value is string=>typeof value==='string'&&/^\d{13}-[0-9a-f-]{36}$/.test(value)&&uuid(value.slice(14));
const collection=(d:FamilyDirectory,f:Family)=>d.path(f.id)+'/requests';
const operationPath=(d:FamilyDirectory,f:Family,id:string)=>d.path(f.id)+'/request-operations/'+id;
const activityPath=(d:FamilyDirectory,f:Family)=>d.path(f.id)+'/metadata/request-activity';
const requestsKey=(key:string)=>key+'\n'+'jems-parent-requests-v1';
const requestSubject=(f:Family,version:number)=>'requests:'+digest(JSON.stringify([f.guardian.id,f.guardian.verifiedAt,f.guardian.receiptDigest,version]));
const text=(value:unknown):value is string=>typeof value==='string'&&value.length<=1000&&Buffer.byteLength(value,'utf8')<=4000&&!/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(value);
function rightsGuardian(f:Family){
 if(!['active','suspended'].includes(f.status)||!f.guardian.verifiedAt||!f.guardian.receiptDigest||f.request?.kind==='deletion'&&['deleting','completed'].includes(f.request.state))throw Error('FAMILY_ACCESS_PAUSED');
}
async function authorize(d:FamilyDirectory,tx:Documents,f:Family,raw:string|undefined,key:string,now:number){
 rightsGuardian(f);
 const session=await metadataSession(d,tx,f,raw,key,now),proof=cookieValue(raw,'__Host-jems-requests');
 if(proof){
  const grant=verifySession(proof,requestsKey(key),now),devices=await parentDevices(d,tx,f),device=devices.find(x=>x.id===session.deviceId&&x.familyId===f.id);
  if(!device||grant.role!=='parent'||grant.familyId!==f.id||grant.deviceId!==session.deviceId||grant.subject!==requestSubject(f,device.parentVersion??0))throw Error('PARENT_UNLOCK_REQUIRED');
  return {session,parent:grant};
 }
 if(f.status!=='active')throw Error('PARENT_UNLOCK_REQUIRED');
 return metadataParent(d,tx,f,raw,key,now);
}
export async function unlockParentRequests(d:FamilyDirectory,id:string,input:unknown,raw:string|undefined,key:string,now=Date.now()){
 exact(input,['parentPassphrase']);
 if(typeof input.parentPassphrase!=='string'||input.parentPassphrase.length<12||input.parentPassphrase.length>128)throw Error('INVALID_PARENT_ACCESS');
 const passphrase=input.parentPassphrase;
 const result=await d.withFamily(id,async(tx,f,p)=>{
  rightsGuardian(f);
  const access=await d.inWorkspace(tx,f,p,state=>{
   const session=liveSession(f,state,internalCookies(raw),key,now);
   if(!checkParentPassphrase(state.parentAuth?.[id],passphrase,now))return null;
   const version=state.devices!.find(x=>x.id===session.deviceId)!.parentVersion??0;
   if(!Number.isSafeInteger(version)||version<0)throw Error('FORBIDDEN');return {session,version};
  },true);
  if(!access)return null; // Commit the existing shared failed-passphrase throttle.
  const expiresAt=Math.min(now+15*60000,access.session.expiresAt);
  const token=signSession({subject:requestSubject(f,access.version),familyId:id,deviceId:access.session.deviceId,role:'parent',expiresAt},requestsKey(key));
  return {expiresAt,cookie:`__Host-jems-requests=${token}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=${Math.floor((expiresAt-now)/1000)}`};
 });
 if(!result)throw Error('INVALID_PARENT_ACCESS');return result;
}
function nextStep(request:ParentRequest,status:Status){
 if(status==='ready')return 'Your approved server export is available for a limited time. Open the privacy export page; local work on other devices is separate.';
 if(status==='closed'){
  if(request.outcome==='cancelled')return 'This request was closed without changing your data or account.';
  if(request.outcome==='not-completed')return 'This request is not fully completed. Read the response and remaining scope, or contact Jems with the reference.';
  return request.kind==='deletion'?'Jems recorded a verified response for the scope shown. Read the response for device copies, providers and backup coverage.':'Jems recorded the response and its scope. Read the response or contact Jems if anything is missing.';
 }
 if(status==='awaiting-parent')return 'Jems needs information or verification from your grown-up. Contact Jems and include this reference; do not email a full child export.';
 return request.kind==='deletion'?'Your request is recorded for review. No data has been erased by this request. Jems will verify authority and the exact scope before fulfillment.':'Your request is recorded. Jems will review it and may contact your verified grown-up. No response deadline is promised here.';
}
export function publicParentRequest(request:ParentRequest,f:Family,now=Date.now()){
 if(request.familyId!==f.id)throw Error('FAMILY_UNAVAILABLE');
 const linked=f.request?.id===request.fulfillmentRequestId&&f.request.kind===request.kind?f.request:null;
 const ready=request.status!=='closed'&&linked?.kind==='export'&&['ready','completed'].includes(linked.state)&&!!linked.approvedAt&&linked.approvedAt+86400000>now;
 const status:Status=ready?'ready':request.status;
 const {receiptDigest:_receipt,guardianId:_guardian,familyId:_family,...publicRecord}=request;
 return {...publicRecord,status,reference:'JEMS-'+request.id.toUpperCase(),nextStep:nextStep(request,status),
  fulfillment:linked?{kind:linked.kind,state:linked.state,approvedUntil:linked.kind==='export'&&linked.approvedAt?linked.approvedAt+86400000:null}:null};
}
async function readPage(d:FamilyDirectory,tx:Documents,f:Family,after:string,now:number){
 if(after&&!isRecordKey(after))throw Error('INVALID_REQUEST_CURSOR');
 const rows=await tx.page<ParentRequest>(collection(d,f),after,20);
 return {requests:rows.map(r=>publicParentRequest(r.value,f,now)),next:rows.length===20?rows.at(-1)!.id:null};
}
/** Operator-only metadata includes the deliberately submitted parent message.
 * No child workspace or transcript is hydrated by a case-list read. */
export async function operatorRequestPage(d:FamilyDirectory,tx:Documents,f:Family,now=Date.now(),after=''){
 return readPage(d,tx,f,after,now);
}
export async function parentRequests(d:FamilyDirectory,id:string,raw:string|undefined,key:string,after='',now=Date.now()){
 return d.withFamily(id,async(tx,f)=>{
  const {parent}=await authorize(d,tx,f,raw,key,now),page=await readPage(d,tx,f,after,now);
  return {...page,kinds:requestKinds,topics:requestTopics,statuses:requestStatuses,operatorContact:d.config.operatorContact,
   profiles:f.profiles??[],parentExpiresAt:parent.expiresAt,nextStep:'Submit a category alone or an optional message you write. Leave out child names, recordings, drawings and private details. Jems may contact your verified grown-up.'};
 });
}
export async function createParentRequest(d:FamilyDirectory,id:string,input:unknown,raw:string|undefined,key:string,now=Date.now()){
 exact(input,['operationId','kind','profileId','topic','message']);
 if(!uuid(input.operationId)||!requestKinds.includes(input.kind as Kind)||!requestTopics.includes(input.topic as Topic)||
  input.profileId!==null&&!uuid(input.profileId)||!text(input.message))throw Error('INVALID_REQUEST');
 const requestId=input.operationId,kind=input.kind as Kind,profileId=input.profileId as string|null,topic=input.topic as Topic,message=input.message.trim();
 if(kind==='guardian-change'&&profileId!==null)throw Error('INVALID_REQUEST');
 const payloadHash=digest(JSON.stringify([kind,profileId,topic,message]));
 return d.withFamily(id,async(tx,f)=>{
  await authorize(d,tx,f,raw,key,now);
  const prior=await tx.get<RequestOperation>(operationPath(d,f,requestId));
  if(prior){
   if(prior.payloadHash!==payloadHash)throw Error('REQUEST_OPERATION_REUSED');
   const record=await tx.get<ParentRequest>(collection(d,f)+'/'+prior.recordId);
   if(!record||record.id!==requestId)throw Error('FAMILY_UNAVAILABLE');
   return {request:publicParentRequest(record,f,now),duplicate:true};
  }
  if(profileId!==null&&!f.profiles?.includes(profileId))throw Error('FORBIDDEN');
  const activity=await tx.get<RequestActivity>(activityPath(d,f))??{open:0,start:now,count:0};
  if(activity.open>=16||now-activity.start<60000&&activity.count>=6)throw Error('REQUEST_LIMIT');
  const record:ParentRequest={id:requestId,familyId:id,guardianId:f.guardian.id,kind,profileId,topic,message,status:'received',version:1,
   createdAt:now,updatedAt:now,response:'',outcome:null,coverage:null,fulfillmentRequestId:null};
  const recordId=recordKey(now,requestId);
  tx.create(collection(d,f)+'/'+recordId,record);
  tx.create(operationPath(d,f,requestId),{recordId,payloadHash});
  tx.set(activityPath(d,f),{open:activity.open+1,start:now-activity.start<60000?activity.start:now,count:now-activity.start<60000?activity.count+1:1});
  tx.create(d.path(id)+'/request-events/'+randomUUID(),{familyId:id,requestId,action:'received',version:1,at:now});
  return {request:publicParentRequest(record,f,now),duplicate:false};
 });
}
function checkedCoverage(value:unknown):Coverage|null{
 if(value===null)return null;exact(value,[...coverageKinds]);
 if(coverageKinds.some(k=>!['verified','not-applicable','remaining'].includes(String(value[k]))))throw Error('INVALID_REQUEST');
 return value as Coverage;
}
/** Called only inside the existing IAP + operator-reauthenticated transaction.
 * The case reference records external evidence; it does not invent that evidence. */
export async function reviewParentRequest(d:FamilyDirectory,tx:Documents,f:Family,input:unknown,now:number){
 exact(input,['requestId','expectedVersion','status','outcome','receipt','response','coverage','fulfillmentRequestId']);
 if(!uuid(input.requestId)||!Number.isSafeInteger(input.expectedVersion)||!['in-review','awaiting-parent','closed'].includes(String(input.status))||
  input.outcome!==null&&!['fulfilled','not-completed','cancelled'].includes(String(input.outcome))||!text(input.response)||
  input.fulfillmentRequestId!==null&&!uuid(input.fulfillmentRequestId))throw Error('INVALID_REQUEST');
 const op=await tx.get<RequestOperation>(operationPath(d,f,input.requestId));
 const record=op?await tx.get<ParentRequest>(collection(d,f)+'/'+op.recordId):undefined;
 if(!record||record.familyId!==f.id||record.id!==input.requestId)throw Error('NOT_FOUND');
 if(record.version!==input.expectedVersion||record.status==='closed')throw Error('REQUEST_VERSION_CONFLICT');
 const coverage=checkedCoverage(input.coverage),status=input.status as Status,outcome=input.outcome as Outcome|null;
 if(status==='closed'?!outcome:outcome!==null)throw Error('INVALID_REQUEST');
 let receiptDigest:string|undefined;
 if(status==='closed'&&outcome!=='cancelled'){
  if(typeof input.receipt!=='string'||!/^[-\w]{12,120}$/.test(input.receipt)||!input.response.trim())throw Error('VERIFICATION_REQUIRED');
  receiptDigest=digest(input.receipt);
  if(await tx.get(d.root+'/verification/'+receiptDigest))throw Error('RECEIPT_REUSED');
 }else if(input.receipt!==null)throw Error('INVALID_REQUEST');
 const linked=input.fulfillmentRequestId===null?record.fulfillmentRequestId:input.fulfillmentRequestId as string;
 const execution=linked&&f.request?.id===linked&&f.request.kind===record.kind?f.request:null;
 if(linked){
  if(record.profileId!==null||!['export','deletion'].includes(record.kind)||input.fulfillmentRequestId!==null&&!execution)throw Error('VERIFICATION_REQUIRED');
  if(execution?.parentRequestId&&execution.parentRequestId!==record.id)throw Error('REQUEST_PENDING');
  if(outcome==='cancelled'||outcome==='fulfilled'&&execution?.state!=='completed')throw Error('VERIFICATION_REQUIRED');
 }
 if(outcome==='fulfilled'&&['export','deletion','correction'].includes(record.kind)){
  if(!coverage||coverageKinds.some(k=>coverage[k]==='remaining')||record.profileId===null&&['export','deletion'].includes(record.kind)&&!linked)throw Error('VERIFICATION_REQUIRED');
 }
 if(outcome==='cancelled'&&coverage!==null)throw Error('INVALID_REQUEST');
 const activity=await tx.get<RequestActivity>(activityPath(d,f));
 if(execution)execution.parentRequestId=record.id;
 const next:ParentRequest={...record,status,outcome,coverage,response:input.response.trim(),fulfillmentRequestId:linked,version:record.version+1,updatedAt:now,...(receiptDigest?{receiptDigest}:{})};
 tx.set(collection(d,f)+'/'+op!.recordId,next);
 if(status==='closed'&&activity)tx.set(activityPath(d,f),{...activity,open:Math.max(0,activity.open-1)});
 if(receiptDigest)tx.create(d.root+'/verification/'+receiptDigest,{familyId:f.id,requestId:record.id,at:now});
 tx.create(d.path(f.id)+'/request-events/'+randomUUID(),{familyId:f.id,requestId:record.id,action:status,outcome,version:next.version,at:now});
 return {request:publicParentRequest(next,f,now)};
}
export async function parentAccount(d:FamilyDirectory,id:string,raw:string|undefined,key:string,now=Date.now()){
 return d.withFamily(id,async(tx,f,p)=>{
  activeFamily(f,p);const {session,parent}=await metadataParent(d,tx,f,raw,key,now);
  const metadata=await tx.get<{devices:{id:string;familyId:string;name:string;lastSeenAt:number;expiresAt:number;revokedAt:number|null}[]}>(d.path(id)+'/metadata/administration');
  return {contactRef:f.guardian.contactRef,singleGuardian:true,operatorContact:d.config.operatorContact,parentExpiresAt:parent.expiresAt,
   devices:(metadata?.devices??[]).filter(x=>x.familyId===id).map(x=>({id:x.id,name:x.name,current:x.id===session.deviceId,lastSeenAt:x.lastSeenAt,expiresAt:x.expiresAt,revoked:x.revokedAt!==null}))};
 });
}
export async function renameParentDevice(d:FamilyDirectory,id:string,input:unknown,raw:string|undefined,key:string,now=Date.now()){
 exact(input,['deviceId','name']);
 if(!uuid(input.deviceId)||typeof input.name!=='string'||input.name.trim().length<1||input.name.length>40||/[\u0000-\u001f\u007f<>]/.test(input.name))throw Error('INVALID_REQUEST');
 const name=input.name.trim();
 return d.withFamily(id,async(tx,f,p)=>{
  activeFamily(f,p);await metadataParent(d,tx,f,raw,key,now);
  return d.inWorkspace(tx,f,p,state=>{
   const device=state.devices?.find(x=>x.familyId===id&&x.id===input.deviceId);
   if(!device||device.revokedAt!==undefined||device.expiresAt<=now)throw Error('NOT_FOUND');
   device.name=name;return {renamed:true,deviceId:device.id,name};
  },true);
 });
}
export async function lockBetaParent(d:FamilyDirectory,id:string,raw:string|undefined,key:string,now=Date.now()){
 await d.withFamily(id,async(tx,f,p)=>{
  let session,closingParent=false;
  try{session=await metadataSession(d,tx,f,raw,key,now);}
  catch(error){
   if(!(error instanceof Error)||error.message!=='UNAUTHENTICATED')throw error;
   // A recently opened parent grant can outlive the designer cookie. Its own
   // current device/version proof may reduce privilege, never renew play.
   session=verifySession(cookieValue(internalCookies(raw),'factory_parent'),key,now);
   if(session.familyId!==id||session.role!=='parent')throw Error('UNAUTHENTICATED');
   assertParentSession({devices:await parentDevices(d,tx,f)},session,session,now);closingParent=true;
  }
  // An explicitly granted Make together session keeps its original learner,
  // device, consent and expiry bounds. Closing management grants neither starts
  // nor extends supervision; its own End/expiry/revocation lifecycle still applies.
  await d.inWorkspace(tx,f,p,state=>{if(closingParent)assertParentSession(state,session,session,now);lockParentSession(state,session,now);},true);
  tx.set(d.path(id),f);
 });
 return [firstPartyCookie('factory_parent=; Path=/v1/devices; Secure; HttpOnly; SameSite=None; Partitioned; Max-Age=0'),
  ...['requests','export'].map(name=>`__Host-jems-${name}=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0`)];
}
export async function exportRequestsPage(tx:Documents,path:string,f:Family,kind:'requests'|'request-events',after:unknown,now=Date.now()){
 if(typeof after!=='string'||after&&(kind==='requests'?!isRecordKey(after):!uuid(after)))throw Error('INVALID_REQUEST');
 const rows=await tx.page<Record<string,unknown>>(path+'/'+kind,after,20);
 return {rows:rows.map(({id,value})=>{
  if(value.familyId!==f.id)throw Error('FAMILY_UNAVAILABLE');
  if(kind==='requests')return publicParentRequest(value as unknown as ParentRequest,f,now);
  return {id,requestId:value.requestId,action:value.action,outcome:value.outcome??null,version:value.version,at:value.at};
 }),next:rows.length===20?rows.at(-1)!.id:null};
}
