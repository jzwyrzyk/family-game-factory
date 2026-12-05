import {documentRecovery} from './pages';
import {continuityHttp,storageConsent} from './continuity';
import {ArtworkCopies,artworkHttp,exportArtworkPage} from './artwork-copies';
import type {NativeArtworkVerifier} from './native-art';
import {changeLearnerSetting,parentGuidance,withLearnerRequest} from './guidance';
import {randomUUID} from 'node:crypto';
import type {IncomingMessage,ServerResponse} from 'node:http';
import {readJsonBody} from '../http-json';
import {verifySession} from '../pipeline/auth';
import {cookieValue} from '../trusted-devices';
import {acknowledge,renewParticipation,exact,internalCookies,metadataParent,metadataSession,parentDevices,logout,redeem,requirePlay} from './access';
import {activeFamily,verifiedGuardian,needsNoticeRenewal,betaNotice,familyOrigin,participationNotice,uuid,type Capabilities} from './model';
import {exportGuardian,authorizeFamilyExport,unlockFamilyExport,exportReceiptPage,exportStorageMetadataPage,exportWorkspace} from './portability';
import {previewAdmission,claimFamilyArtPreview,type PreviewRouting} from './preview';
import {BetaAdministration,verifyAdministrator} from './admin';
import type {FamilyDirectory} from './store';
import {createParentRequest,parentRequests,parentAccount,renameParentDevice,unlockParentRequests,lockBetaParent} from './requests';

type Handler=(req:IncomingMessage,res:ServerResponse)=>Promise<void>;
export type Surface=(req:IncomingMessage,res:ServerResponse,context:{path:string;family?:string;capabilities?:Capabilities;administrator?:boolean;guardianTool?:boolean;expires?:number;idleUntil?:number;profiles?:string[];profileSettings?:Record<string,{grade:number;version:number}>})=>Promise<boolean>;
export function json(res:ServerResponse,status:number,data:unknown,cookies?:string[]){
 res.writeHead(status,{'Content-Type':'application/json; charset=utf-8',...(cookies?{'Set-Cookie':cookies}:{})});res.end(JSON.stringify(data));
}
const read=(req:IncomingMessage)=>readJsonBody(req,4096,{invalidJsonError:'INVALID_REQUEST',emptyObject:true});
export function betaRouter(d:FamilyDirectory,key:string,options:{
 runtime:(id:string)=>Promise<Handler>;reset?:(subject:string,input:unknown)=>Promise<unknown>;operatorReadiness?:{jobCeilingMicroUsd:number;generationDispatch:boolean;coachBridge:boolean;speechBridge:boolean};preview?:PreviewRouting;worker?:Handler;scheduler?:Handler;generatedRecovery?:(id:string,req:IncomingMessage,res:ServerResponse)=>Promise<void>;surface?:Surface;adminIdentity?:typeof verifyAdministrator;artworkVerifier?:NativeArtworkVerifier;
}):Handler {
 const hub=new URL(d.config.hubOrigin),admin=new BetaAdministration(d),artwork=new ArtworkCopies(d,key,options.artworkVerifier);
 return async(req,res)=>{
  res.setHeader('Cache-Control','private, no-store');res.setHeader('Referrer-Policy','no-referrer');res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('X-Frame-Options','DENY');res.setHeader('Permissions-Policy','camera=(), geolocation=(), payment=()');
  try{
   const host=req.headers.host??'',origin='https://'+host,raw=req.headers.cookie;
   const id=host.endsWith('.'+hub.host)&&host.startsWith('f-')?host.slice(2,-(hub.host.length+1)):undefined;
   if(host!==hub.host&&(!uuid(id)||origin!==familyOrigin(d.config,id)))throw Error('NOT_FOUND');
   if(!req.url?.startsWith('/')||req.url.startsWith('//')||/[\\%]/.test(req.url.split('?')[0]))throw Error('NOT_FOUND');
   const url=new URL(req.url,origin),path=url.pathname;
   const lookup=/^\/v1\/job-requests\/[\w-]+$/.test(path)&&/^\?payloadHash=[0-9a-f]{64}$/.test(url.search);
   if(url.origin!==origin||url.search&&!lookup)throw Error('NOT_FOUND');
   if(path==='/health'&&req.method==='GET'){await d.db.run(tx=>d.policy(tx));json(res,200,{ready:true,mode:'PRIVATE_FAMILY_BETA'});return;}
   if(!id&&path.startsWith('/v1/worker/')&&options.worker){await options.worker(req,res);return;}
   if(!id&&path==='/v1/internal/dispatch'&&options.scheduler){await options.scheduler(req,res);return;}
   if(req.method!=='GET'&&req.method!=='POST')throw Error('FORBIDDEN');
   if((req.headers.origin&&req.headers.origin!==origin)||(req.method==='POST'&&
    (req.headers.origin!==origin||req.headers['x-factory-request']!=='1'||!(path==='/v1/coach/audio'?/^audio\/(?:webm|mp4|ogg)(?:;|$)/i:/^application\/json(?:;|$)/i).test(req.headers['content-type']??''))))throw Error('FORBIDDEN');
   if(!id&&(path==='/manage'||path.startsWith('/manage/'))){
    const assertion=req.headers['x-goog-iap-jwt-assertion'];
    if(req.method==='POST'&&path==='/manage/test-reset'){
     const reset=d.config.testReset;
     if(d.config.environment!=='test'||!reset||!options.reset)throw Error('NOT_FOUND');
     const sub=await (options.adminIdentity??verifyAdministrator)(typeof assertion==='string'?assertion:undefined,{administrator:{audience:d.config.administrator.audience,subject:reset.subject}});
     json(res,200,await options.reset(sub,await read(req)));return;
    }
    const sub=await (options.adminIdentity??verifyAdministrator)(typeof assertion==='string'?assertion:undefined,d.config);
    if(req.method==='POST'&&path==='/manage/action'){json(res,200,await admin.change(sub,await read(req)));return;}
    if(req.method==='POST'&&path==='/manage/command'){json(res,200,await admin.commandStatus(sub,await read(req)));return;}
    if(req.method==='GET'&&path==='/manage/overview'){json(res,200,await admin.overview(sub));return;}
    if(req.method==='GET'&&path==='/manage/audit'){json(res,200,await admin.audit(sub));return;}
    if(req.method==='POST'&&path==='/manage/requests-page'){json(res,200,await admin.requestPage(sub,await read(req)));return;}
    if(req.method==='GET'&&(path==='/manage/state'||path.startsWith('/manage/family/'))){
     const result=await admin.view(sub,path==='/manage/state'?undefined:path.slice('/manage/family/'.length));
     json(res,200,path==='/manage/state'?{...result,runtime:options.operatorReadiness??null}:result);return;
    }
    if(await options.surface?.(req,res,{path,administrator:true}))return;
    throw Error('NOT_FOUND');
   }
   if(req.method==='GET'&&path==='/entry/status'){
    if(!id){json(res,200,{family:false});return;}
    const state=await d.withFamily(id,async(tx,f,p)=>{
     let connected=false;
     try{
      const session=verifySession(cookieValue(internalCookies(raw),'factory_session'),key);
      if(session.deviceId&&session.familyId===id){await metadataSession(d,tx,f,raw,key);connected=true;}
     }catch{/* No authenticated device. */}
     let exportReady=false;if(connected)try{exportGuardian(f);exportReady=true;}catch{/* No approved case. */}
     return {family:true,connected,status:connected?f.status:undefined,exportReady,needsNoticeRenewal:connected&&needsNoticeRenewal(f),needsProfile:connected&&!f.profiles?.length,notice:betaNotice,terms:participationNotice};
    });json(res,200,state);return;
   }
   if(req.method==='POST'&&!id&&path==='/entry/workshop'){
    const input:unknown=await read(req);exact(input,['code']);if(!uuid(input.code))throw Error('INVALID_REQUEST');
    json(res,200,{origin:familyOrigin(d.config,input.code)});return;
   }
   if(req.method==='GET'&&['/acknowledge','/grown-ups','/renew-participation'].includes(path)){
    if(!id)throw Error('NOT_FOUND');
    try{const renewal=await d.withFamily(id,async(tx,f,p)=>{verifiedGuardian(f,p);await metadataSession(d,tx,f,raw,key);return needsNoticeRenewal(f);});if(renewal&&path!=='/renew-participation'){res.writeHead(303,{Location:'/renew-participation'});res.end();return;}}
    catch{res.writeHead(303,{Location:'/login'});res.end();return;}
   }
   if(req.method==='GET'&&path==='/privacy-export'){
    if(!id)throw Error('NOT_FOUND');
    await d.withFamily(id,async(tx,f)=>{exportGuardian(f);await metadataSession(d,tx,f,raw,key);});
   }
   if(req.method==='GET'&&!path.startsWith('/play/')&&!path.startsWith('/v1/')&&await options.surface?.(req,res,{path,family:id}))return;
   if(!id)throw Error('NOT_FOUND');
   if(req.method==='POST'&&path==='/entry/redeem'){
    const {pairingCode,cookies}=await redeem(d,id,await read(req),key);json(res,200,{pairingCode},cookies);return;
   }
   if(req.method==='POST'&&path==='/entry/renew-participation'){json(res,200,await renewParticipation(d,id,await read(req),internalCookies(raw),key));return;}
   if(req.method==='POST'&&path==='/entry/privacy-export-unlock'){
    const result=await unlockFamilyExport(d,id,await read(req),raw,key);json(res,200,{unlocked:true,expiresAt:result.expiresAt},[result.cookie]);return;
   }
   if(req.method==='POST'&&path==='/entry/requests-unlock'){
    const result=await unlockParentRequests(d,id,await read(req),raw,key);json(res,200,{unlocked:true,expiresAt:result.expiresAt},[result.cookie]);return;
   }
   if(path==='/entry/requests'){
    json(res,200,req.method==='POST'?await createParentRequest(d,id,await read(req),raw,key):await parentRequests(d,id,raw,key));return;
   }
   if(req.method==='POST'&&path==='/entry/requests/page'){
    const body=await read(req);exact(body,['after']);if(typeof body.after!=='string')throw Error('INVALID_REQUEST');
    json(res,200,await parentRequests(d,id,raw,key,body.after));return;
   }
   if(req.method==='GET'&&path==='/entry/account'){json(res,200,await parentAccount(d,id,raw,key));return;}
   if(req.method==='POST'&&path==='/entry/device-name'){json(res,200,await renameParentDevice(d,id,await read(req),raw,key));return;}
   if(req.method==='POST'&&(path==='/entry/parent-lock'||path==='/v1/devices/lock')){
    exact(await read(req),[]);json(res,200,{locked:true},await lockBetaParent(d,id,raw,key));return;
   }
   if(req.method==='POST'&&path==='/entry/acknowledge'){
    const cookie=await acknowledge(d,id,await read(req),internalCookies(raw),key);json(res,200,{enter:'/play/'},[cookie]);return;
   }
   if(req.method==='POST'&&(path==='/entry/logout'||path==='/entry/end')){
    exact(await read(req),[]);json(res,200,{ended:true},await logout(d,id,raw,key,path==='/entry/logout'));return;
   }
   if(path.startsWith('/v1/recovery/generated/')){if(!options.generatedRecovery)throw Error('NOT_FOUND');await options.generatedRecovery(id,req,res);return;}
   if(path==='/entry/storage-consent'){json(res,200,await storageConsent(d,id,raw,key,req.method==='POST'?await read(req):undefined));return;}
   if(path.startsWith('/v1/artwork/')){await artworkHttp(artwork,id,raw,req,res);return;}
   if(path.startsWith('/v1/storage/')){await continuityHttp(d,id,raw,key,req,res);return;}
   if(req.method==='POST'&&(path==='/entry/profile-settings'||path==='/entry/parent-guidance')){json(res,200,await (path==='/entry/profile-settings'?changeLearnerSetting:parentGuidance)(d,id,await read(req),internalCookies(raw),key));return;}
   if(path==='/entry/profiles'||path==='/entry/review-art'||['/entry/export','/entry/export-receipts','/entry/export-storage-metadata','/entry/export-storage','/entry/export-artwork','/entry/export-device.js'].includes(path)){

    const body=req.method==='POST'?await read(req):{};
    exact(body,path==='/entry/review-art'?['digest']:['/entry/export-receipts','/entry/export-storage-metadata'].includes(path)?['kind','after']:path==='/entry/export-storage'?['after']:path==='/entry/export-artwork'?['profile','kind','after','operation']:[]);
    const result=await d.withFamily(id,async(tx,f,p)=>{
     const isExport=path.startsWith('/entry/export');if(!isExport)activeFamily(f,p);
     const now=Date.now();
     const session=await metadataSession(d,tx,f,raw,key,now);
     if(isExport){
      const devices=await parentDevices(d,tx,f),version=devices.find(x=>x.id===session.deviceId)?.parentVersion??0;
      authorizeFamilyExport(f,p,session,raw,key,now,version);
      if(!cookieValue(raw,'__Host-jems-export'))await metadataParent(d,tx,f,raw,key,now);
      if(path==='/entry/export-device.js'){if(req.method!=='GET')throw Error('FORBIDDEN');return {guardianTool:true};}
      if(req.method!=='POST')throw Error('FORBIDDEN');
      if(path==='/entry/export-artwork')return exportArtworkPage(tx,d,f,body);
      if(path==='/entry/export-storage'){
       if(typeof body.after!=='string'||body.after&&!/^[a-f0-9]{64}$/.test(body.after))throw Error('INVALID_REQUEST');
       const rows=await tx.page('factoryContinuity/beta-'+id+'/continuityRecordsV1',body.after,4);
       return {rows:rows.map(r=>r.value),next:rows.length===4?rows.at(-1)!.id:null};
      }
      if(path==='/entry/export-storage-metadata')return exportStorageMetadataPage(tx,d.path(id),f,body.kind,body.after);
      if(path==='/entry/export-receipts')return exportReceiptPage(tx,d.path(id),f,body.kind,body.after);
      const data=await d.inWorkspace(tx,f,p,s=>exportWorkspace(f,s,now),false);
      f.request!.state='completed';tx.set(d.path(id),f);return data;
     }
     await metadataParent(d,tx,f,raw,key,now);
     if(path==='/entry/review-art'){
      if(req.method!=='POST'||typeof body.digest!=='string'||!f.capabilities.artwork||!f.approvedArt?.includes(body.digest))throw Error('ART_REVIEW_REQUIRED');
      return {approved:true};
     }
     if(req.method==='POST'){f.profiles??=[];if(f.profiles.length>=6)throw Error('PROFILE_LIMIT');f.profiles.push(randomUUID());tx.set(d.path(id),f);}
     return {ids:f.profiles??[]};
    });
    if(path==='/entry/export-device.js'){if(await options.surface?.(req,res,{path,family:id,guardianTool:true}))return;throw Error('NOT_FOUND');}
    json(res,200,result);return;
   }
   if(path.startsWith('/play/')&&req.method==='GET'){
    let access;
    try{access=await requirePlay(d,id,raw,key,path==='/play/'?'entry':'check');}
    catch(error){
     if(path!=='/play/'||!(error instanceof Error)||!['PLAY_REQUIRED','CURRENT_NOTICE_REQUIRED'].includes(error.message))throw error;
     await d.withFamily(id,async(tx,f,p)=>{verifiedGuardian(f,p);await metadataSession(d,tx,f,raw,key);});
     res.writeHead(303,{Location:error.message==='CURRENT_NOTICE_REQUIRED'?'/renew-participation':'/acknowledge'});res.end();return;
    }
    if(await options.surface?.(req,res,{path,family:id,capabilities:access.capabilities,profiles:access.profiles,profileSettings:access.profileSettings,expires:access.expires,idleUntil:access.idleUntil}))return;
    throw Error('NOT_FOUND');
   }
   if(path==='/entry/activity'&&req.method==='POST'||path==='/entry/check'&&req.method==='GET'){
    if(req.method==='POST')exact(await read(req),[]);
    const {expires,idleUntil,capabilities}=await requirePlay(d,id,raw,key,req.method==='POST'?'activity':'check');json(res,200,{expires,idleUntil,capabilities});return;
   }
   const entryRoutes=['/v1/sessions/enroll','/v1/sessions/renew','/v1/sessions/status','/v1/devices/unlock','/v1/devices/lock','/v1/devices/privacy','/v1/devices/privacy/revoke','/v1/devices','/v1/devices/invite','/v1/devices/revoke'];
   if(!path.startsWith('/v1/')||path==='/v1/sessions'||path.startsWith('/v1/sessions/adult/')||path.startsWith('/v1/worker/')||
    path.startsWith('/v1/internal/')||req.headers['x-factory-adult-session']!==undefined)throw Error('FORBIDDEN');
   if(entryRoutes.includes(path)){
    await d.withFamily(id,async(_tx,f,p)=>{if(path==='/v1/sessions/renew'){if(f.status==='pending'&&p.participation)return;if(f.status==='suspended'){exportGuardian(f);return;}verifiedGuardian(f,p);return;}
     activeFamily(f,p);if(['/v1/sessions/enroll','/v1/devices/invite'].includes(path)&&!p.invitations)throw Error('INVITATIONS_PAUSED');});
   }else{
    const access=await requirePlay(d,id,raw,key,'check'),preview=path.match(/^\/v1\/revisions\/([\w-]+)\/preview$/);
    const claim=path.match(/^\/v1\/revisions\/([\w-]+)\/art-claim$/);
    if(claim){if(req.method!=='POST'||!options.preview)throw Error('FORBIDDEN');
     json(res,200,await claimFamilyArtPreview(d,options.preview,access.session,raw,claim[1],req.headers['x-jems-learner'],await read(req)));return;}
    if(preview){if(req.method!=='GET'||!options.preview)throw Error('FORBIDDEN');
     json(res,200,await previewAdmission(d,options.preview,access.session,raw,preview[1],req.headers['x-jems-learner']));return;}
   }
   req.headers.cookie=internalCookies(raw);
   const creative=req.method==='POST'&&(/^(?:\/v1\/jobs(?:\/[^/]+\/retry)?|\/v1\/revisions(?:\/[^/]+\/(?:fork))?|\/v1\/coach(?:\/audio)?)$/.test(path));
   const identifiedArtAccess=!creative&&!!req.headers['x-jems-learner']&&/^\/v1\/(?:jobs|job-requests|creations|revisions)(?:\/|$)/.test(path);
   if(creative||identifiedArtAccess){
    const access=await requirePlay(d,id,raw,key,'check'),profileId=req.headers['x-jems-learner'],token=req.headers['x-jems-parent-guidance'];
    if(typeof profileId!=='string'||!access.profiles.includes(profileId)||token!==undefined&&typeof token!=='string')throw Error('LEARNER_REQUIRED');
    await withLearnerRequest({identityOnly:identifiedArtAccess,session:access.session,playDigest:access.playDigest,profileId,token,scope:path==='/v1/coach'?'conversation':path==='/v1/coach/audio'?'remoteSpeech':'generation'},async()=>{await (await options.runtime(id))(req,res);});
   }else await (await options.runtime(id))(req,res);
  }catch(e){
   if(res.headersSent){res.end();return;}
   const jwtCode=e&&typeof e==='object'&&'code'in e?String(e.code):'';
   const reason=req.url?.startsWith('/v1/worker/')&&(e instanceof Error&&e.message==='WORKER_FORBIDDEN'||/^ERR_(?:JWT_|JWS_|JOSE_ALG_NOT_ALLOWED$|JWKS_NO_MATCHING_KEY$)/.test(jwtCode))?'FORBIDDEN':e instanceof Error?e.message:'';
   const status=reason==='NOT_FOUND'||reason==='FAMILY_UNAVAILABLE'?404:
    ['PLAY_REQUIRED','UNAUTHENTICATED'].includes(reason)?401:['COMMAND_CANCELLED','COMMAND_VERSION_CONFLICT','COMMAND_ID_REUSED','ARTWORK_OPERATION_REUSED','ARTWORK_IMMUTABLE_CONFLICT','ARTWORK_OBJECT_PENDING','ARTWORK_BASE_UNAVAILABLE','ARTWORK_DRAFT_REMOVED','ARTWORK_OPERATION_EXPIRED','ARTWORK_BRANCH_LIMIT','PROFILE_VERSION_CONFLICT','STORAGE_CONFLICT','STORAGE_OPERATION_REUSED','STORAGE_CONSENT_CHANGED','TEST_RESET_CONFLICT','TEST_RESET_BUSY','REQUEST_OPERATION_REUSED','REQUEST_VERSION_CONFLICT'].includes(reason)?409:['RATE_LIMIT','PARENT_LOCKED','REQUEST_LIMIT','ARTWORK_VALIDATOR_BUSY','ARTWORK_RATE_LIMIT','ARTWORK_VALIDATION_RATE_LIMIT','ARTWORK_VALIDATION_BUSY'].includes(reason)?429:
    /^(FORBIDDEN|ADMIN_REQUIRED|INVALID_(PARENT_ACCESS|INVITATION)|.*_REQUIRED|FAMILY_ACCESS_PAUSED|INVITATIONS_PAUSED|INVALID_LIFECYCLE|DELETION_PENDING|CONTINUITY_DISABLED|CONTINUITY_DENIED|STORAGE_DOMAIN_DENIED|ARTWORK_COPIES_DISABLED|ARTWORK_ERASED|STORAGE_SCOPE_DENIED|ARTWORK_SOURCE_REJECTED|ARTWORK_SOURCE_MISMATCH)$/.test(reason)?403:
    /^(INVALID_|STORAGE_(?:CURSOR|PAGE|RECORD|OPERATION)_|BETA_CAPACITY|RECEIPT_REUSED|REQUEST_PENDING)/.test(reason)?400:503;
   const path=req.url?.split('?')[0]??'';
   if(req.method==='GET'&&req.headers.accept?.includes('text/html')&&!/^\/(?:v1|entry|health)(?:\/|$)/.test(path)&&!path.startsWith('/manage/')&&!/\.[a-z0-9]+$/i.test(path)){
    res.writeHead(status,{'Content-Type':'text/html; charset=utf-8','Content-Security-Policy':"default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"});
    res.end(documentRecovery());return;
   }
   json(res,status,{errorCode:status===503?'SERVICE_UNAVAILABLE':reason});
  }
 };
}
