import {createHash,randomBytes,randomUUID} from 'node:crypto';
import {verifySession} from '../pipeline/auth';
import {assertActiveTrustedDevice,assertParentSession,checkParentPassphrase,cookieValue,deviceCredentials,firstPartyCookie,newParentAuth,newTrustedDevice} from '../trusted-devices';
import type {VerifiedSession} from '../contracts/api';
import type {PipelineState} from '../pipeline/types';
import {stopJobs} from './stop-jobs';
import {activeFamily,verifiedGuardian,needsNoticeRenewal,betaNotice,participationNotice,playIdle,playLifetime,type Family,type Play} from './model';
import type {FamilyDirectory} from './store';
import type {Documents} from './documents';

export const digest=(value:string)=>createHash('sha256').update(value).digest('hex');
export const secret=()=>randomBytes(32).toString('base64url');
export const playCookie=(value:string,age:number)=>`__Host-jems-play=${value}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=${age}`;
export function internalCookies(header:string|undefined){
 // Only host-prefixed cookies can enter the household-compatible handler.
 return (header??'').split(';').map(s=>s.trim()).filter(s=>/^__Host-factory_(session|device|parent|adult)=/.test(s)).map(s=>s.slice(7)).join('; ');
}
export function exact(input:unknown,keys:string[]):asserts input is Record<string,unknown>{
 if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).sort().join(',')!==[...keys].sort().join(','))throw Error('INVALID_REQUEST');
}
export function liveSession(f:Family,s:PipelineState,cookies:string|undefined,key:string,now:number){
 const session=verifySession(cookieValue(cookies,'factory_session'),key,now);
 if(session.familyId!==f.id||session.role!=='designer'||!session.deviceId)throw Error('UNAUTHENTICATED');
 assertActiveTrustedDevice(s,session,now);return session;
}
/** Credential-free device projection, updated atomically with workspace changes.
 * Absence is a denied admission, never a reason to hydrate child artifacts. */
export async function metadataSession(directory:FamilyDirectory,tx:Documents,f:Family,raw:string|undefined,key:string,now=Date.now()){
 const session=verifySession(cookieValue(internalCookies(raw),'factory_session'),key,now);
 if(session.familyId!==f.id||session.role!=='designer'||!session.deviceId)throw Error('UNAUTHENTICATED');
 const metadata=await tx.get<{devices:{id:string;familyId:string;revokedAt:number|null;lastSeenAt:number;expiresAt:number}[]}>(directory.path(f.id)+'/metadata/devices');
 const device=metadata?.devices.find(d=>d.id===session.deviceId&&d.familyId===f.id);
 if(!device||device.revokedAt!==null||device.expiresAt<=now||device.lastSeenAt+90*86400000<=now)throw Error('UNAUTHENTICATED');
 return session;
}
/** Parent grants are checked against the device's current revocation version.
 * The projection contains no artifact bytes or device credentials. */
export async function metadataParent(directory:FamilyDirectory,tx:Documents,f:Family,raw:string|undefined,key:string,now=Date.now()){
 const session=await metadataSession(directory,tx,f,raw,key,now);
 const parent=verifySession(cookieValue(internalCookies(raw),'factory_parent'),key,now);
 const devices=await parentDevices(directory,tx,f);
 assertParentSession({devices},parent,session,now);return {session,parent};
}
export async function parentDevices(directory:FamilyDirectory,tx:Documents,f:Family){
 const row=await tx.get<{devices:{id:string;familyId:string;expiresAt:number;lastSeenAt:number;revokedAt:number|null;parentVersion?:number}[]}>(directory.path(f.id)+'/metadata/devices');
 if(!row)throw Error('UNAUTHENTICATED');
 return row.devices.map(({revokedAt,...device})=>{
  if(!Number.isSafeInteger(device.parentVersion??0)||(device.parentVersion??0)<0)throw Error('FORBIDDEN');
  return {...device,...(revokedAt===null?{}:{revokedAt})};
 });
}
export async function metadataPlay(directory:FamilyDirectory,tx:Documents,f:Family,raw:string|undefined,key:string,now=Date.now()){
 const session=await metadataSession(directory,tx,f,raw,key,now),value=cookieValue(raw,'__Host-jems-play');
 const play=f.plays.find(row=>value&&row.digest===digest(value));
 if(!play||play.familyId!==f.id||play.deviceId!==session.deviceId||play.guardianId!==f.guardian.id||play.entryPending||
  play.notice!==betaNotice||play.terms!==participationNotice||play.expires<=now||play.lastActive+playIdle<=now)throw Error('PLAY_REQUIRED');
 return session;
}
export function issueInvitation(f:Family,purpose:'new-family'|'recovery',now:number){
 if(f.status!=='invited'||(purpose==='new-family'&&!!f.guardian.pairedDevice))throw Error('INVALID_LIFECYCLE');
 const value=secret();
 f.invitation={id:randomUUID(),purpose,digest:digest(value),issuedAt:now,expiresAt:now+24*3600000};
 return {invitation:value,expiresAt:f.invitation.expiresAt};
}
export async function redeem(directory:FamilyDirectory,id:string,input:unknown,key:string,now=Date.now()){
 exact(input,['invitation','passphrase','terms','notice','guardianAffirmed','purpose']);
 if(typeof input.invitation!=='string'||!/^[\w-]{43}$/.test(input.invitation)||input.terms!==participationNotice||
  input.notice!==betaNotice||input.guardianAffirmed!==true||!['new-family','recovery'].includes(String(input.purpose)))throw Error('INVALID_INVITATION');
 const hash=digest(input.invitation),pair=secret().slice(0,16);
 return directory.withFamily(id,async(tx,f,p)=>{
  const invite=f.invitation;
  if(!p.invitations||!p.participation||f.status!=='invited'||!invite||invite.digest!==hash||invite.purpose!==input.purpose||
   invite.usedAt!==undefined||invite.revokedAt!==undefined||invite.expiresAt<=now)throw Error('INVALID_INVITATION');
  const {device,secret:deviceSecret}=newTrustedDevice(id,'Family device',now);
  await directory.inWorkspace(tx,f,p,s=>{
   if(s.parentAuth?.[id])throw Error('INVALID_LIFECYCLE');
   s.parentAuth={[id]:newParentAuth(input.passphrase)};(s.devices??=[]).push(device);
  },true);
  f.status='pending';invite.usedAt=now;
  f.guardian.pairingDigest=digest(pair);f.guardian.pairedDevice=device.id;f.guardian.participationVersion=participationNotice;f.guardian.noticeVersion=betaNotice;
  tx.set(directory.path(id),f);
  return {pairingCode:pair,cookies:deviceCredentials(device,deviceSecret,key,now).map(firstPartyCookie)};
 });
}
export function verifyParticipation(f:Family,pair:unknown,receipt:unknown,now:number){
 if(f.status!=='pending'||typeof pair!=='string'||pair.length!==16||!f.guardian.pairingDigest||
  digest(pair)!==f.guardian.pairingDigest||typeof receipt!=='string'||!/^[-\w]{12,120}$/.test(receipt))throw Error('VERIFICATION_REQUIRED');
 f.guardian.verifiedAt=now;f.guardian.receiptDigest=digest(receipt);
 delete f.guardian.pairingDigest;f.status='active';
}
export async function acknowledge(directory:FamilyDirectory,id:string,input:unknown,cookies:string|undefined,key:string,now=Date.now()){
 exact(input,['adult','supervise','avoidIdentifying','notice','terms','passphrase']);
 if(input.adult!==true||input.supervise!==true||input.avoidIdentifying!==true||input.notice!==betaNotice||input.terms!==participationNotice||
  typeof input.passphrase!=='string'||input.passphrase.length<12||input.passphrase.length>128)throw Error('ACKNOWLEDGMENT_REQUIRED');
 const passphrase=input.passphrase,value=secret();
 const result=await directory.withFamily(id,async(tx,f,p)=>{
  activeFamily(f,p);
  const session=await directory.inWorkspace(tx,f,p,s=>{
   const session=liveSession(f,s,cookies,key,now);
   return checkParentPassphrase(s.parentAuth?.[id],passphrase,now)?session:null;
  },true);
  if(!session)return false; // The failed-attempt counter must commit.
  const play:Play={digest:digest(value),familyId:id,deviceId:session.deviceId!,guardianId:f.guardian.id,notice:betaNotice,terms:participationNotice,
   at:now,lastActive:now,expires:Math.min(now+playLifetime,session.expiresAt),entryPending:true};
  f.plays=f.plays.filter(row=>row.expires>now&&row.deviceId!==play.deviceId);
  f.plays.push(play);tx.set(directory.path(id),f);
  tx.create(directory.path(id)+'/acknowledgments/'+randomUUID(),{familyId:id,deviceId:play.deviceId,guardianId:play.guardianId,
   sessionDigest:play.digest,notice:betaNotice,terms:participationNotice,at:now,expiresAt:play.expires});
  return true;
 });
 if(!result)throw Error('INVALID_PARENT_ACCESS');
 return playCookie(value,playLifetime/1000);
}
export async function requirePlay(directory:FamilyDirectory,id:string,raw:string|undefined,key:string,action:'check'|'entry'|'activity',now=Date.now()){
 const value=cookieValue(raw,'__Host-jems-play');
 if(!value||!/^[-\w]{43}$/.test(value))throw Error('PLAY_REQUIRED');
 return directory.withFamily(id,async(tx,f,p)=>{
  activeFamily(f,p);
  const play=f.plays.find(row=>row.digest===digest(value));
  const session=verifySession(cookieValue(internalCookies(raw),'factory_session'),key,now);
  if(session.familyId!==id||session.role!=='designer'||!session.deviceId)throw Error('UNAUTHENTICATED');
  const metadata=await tx.get<{devices:{id:string;familyId:string;revokedAt:number|null;lastSeenAt:number;expiresAt:number}[]}>(directory.path(id)+'/metadata/devices');
  const device=metadata?.devices.find(d=>d.id===session.deviceId&&d.familyId===id);
  if(!device||device.revokedAt!==null||device.expiresAt<=now||device.lastSeenAt+90*86400000<=now)throw Error('UNAUTHENTICATED');
  if(!play||play.familyId!==id||play.deviceId!==session.deviceId||play.guardianId!==f.guardian.id||
   play.notice!==betaNotice||play.terms!==participationNotice||play.expires<=now||play.lastActive+playIdle<=now||
   action==='entry'&&!play.entryPending||action!=='entry'&&play.entryPending)throw Error('PLAY_REQUIRED');
  if(action==='entry'){play.entryPending=false;tx.set(directory.path(id),f);}
  if(action==='activity'&&now-play.lastActive>=60000){play.lastActive=now;tx.set(directory.path(id),f);}
  return {familyId:id,playDigest:play.digest,capabilities:f.capabilities,profiles:f.profiles??[],profileSettings:f.profileSettings??{},expires:play.expires,idleUntil:play.lastActive+playIdle,session};
 });
}
export async function logout(directory:FamilyDirectory,id:string,raw:string|undefined,key:string,forget:boolean,now=Date.now()){
 await directory.withFamily(id,async(tx,f,p)=>{
  let session:VerifiedSession|undefined;
  try{session=verifySession(cookieValue(internalCookies(raw),'factory_session'),key,now);}catch{/* Expired authentication can still end its matching play. */}
  const playHash=digest(cookieValue(raw,'__Host-jems-play')??'');
  const deviceId=session?.familyId===id?session.deviceId:f.plays.find(r=>r.digest===playHash)?.deviceId;
  f.plays=f.plays.filter(r=>r.digest!==playHash&&!(session?.familyId===id&&session.deviceId===r.deviceId));
  const guided=(f.parentGuidance??[]).some(g=>g.deviceId===deviceId);
  if(guided)f.parentGuidance=f.parentGuidance!.filter(g=>g.deviceId!==deviceId);
  if(guided||forget&&session?.familyId===id)await directory.inWorkspace(tx,f,p,s=>{
   if(forget&&session?.familyId===id){const d=s.devices?.find(d=>d.id===session?.deviceId&&d.familyId===id);if(d)d.revokedAt=now;}
  },true);
  tx.set(directory.path(id),f);
 });
 return [playCookie('',0),...(forget?['session','device','parent','adult'].map(name=>firstPartyCookie('factory_'+name+'=; Path=/; Secure; HttpOnly; SameSite=None; Partitioned; Max-Age=0')):[])];
}

/** Renew notices for the already independently verified guardian. This grants no processing scope. */
export async function renewParticipation(directory:FamilyDirectory,id:string,input:unknown,cookies:string|undefined,key:string,now=Date.now()){
 exact(input,['adult','notice','terms','passphrase']);
 if(input.adult!==true||input.notice!==betaNotice||input.terms!==participationNotice||typeof input.passphrase!=='string'||input.passphrase.length<12||input.passphrase.length>128)throw Error('ACKNOWLEDGMENT_REQUIRED');
 const passphrase=input.passphrase;
 const result=await directory.withFamily(id,async(tx,f,p)=>{
  verifiedGuardian(f,p);const needsRenewal=needsNoticeRenewal(f);
  const session=await directory.inWorkspace(tx,f,p,s=>{
   const session=liveSession(f,s,cookies,key,now);
   if(!checkParentPassphrase(s.parentAuth?.[id],passphrase,now))return null;
   if(needsRenewal){
    for(const choice of s.parentPrivacyChoices??[])if(choice.familyId===id&&choice.revokedAt===undefined)choice.revokedAt=now;
    s.coachConsent=(s.coachConsent??[]).filter(choice=>choice.familyId!==id);stopJobs(s);
   }
   return session;
  },true);
  if(!session)return false; // Persist failed-passphrase throttling.
  if(needsRenewal){
   f.guardian.participationVersion=participationNotice;f.guardian.noticeVersion=betaNotice;f.guardian.participationRenewedAt=now;f.plays=[];f.parentGuidance=[];
   tx.set(directory.path(id),f);
   tx.create(directory.path(id)+'/acknowledgments/'+randomUUID(),{kind:'notice-renewal',familyId:id,deviceId:session.deviceId,guardianId:f.guardian.id,notice:betaNotice,terms:participationNotice,at:now,expiresAt:now});
  }
  return true;
 });
 if(!result)throw Error('INVALID_PARENT_ACCESS');
 return {renewed:true,processingConsent:'not-granted'};
}
