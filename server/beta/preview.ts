import type {IncomingMessage,ServerResponse} from 'node:http';
import {SignJWT,jwtVerify} from 'jose';
import type {FamilyDirectory} from './store';
import type {AtomicStore} from './documents';
import {activeFamily,betaNotice,participationNotice,playIdle,uuid,workspaceOf,familyOrigin,type Family,type Policy} from './model';
import {previewContentDigest,previewForm,sendPreview} from './preview-form';
import {digest} from './access';
import {cookieValue} from '../trusted-devices';
import type {VerifiedSession} from '../contracts/api';
import {requireResourceAudience,requireSessionAudience} from '../pipeline/audience';
import {readWorkspace} from '../pipeline/workspace-state';
import {isGeneratedGame} from '../agent/generated';
import {renderGenerated} from '../sandbox/preview.cjs';
import {renderPreview} from '../pipeline/artifacts';
import type {PrivateArtifacts} from '../storage/artifacts';

import {withLearnerRequest} from './guidance';
import {protectedArt,consumeArtLaunch,claimToken,unspentArtLaunch,renderArtPreview} from './game-art-preview';
import {verifiedParentScope} from '../privacy/parent-consent';
import type {PipelineState} from '../pipeline/types';
function requireFamilyArt(f:Family,s:PipelineState,owner:unknown){
 if(typeof owner!=='string'||!f.profiles?.includes(owner)||!f.capabilities.artwork||!f.capabilities.generation||
    !verifiedParentScope(s,f.id,'generation'))throw Error('ART_PREVIEW_FORBIDDEN');
}
function requirePreviewPlay(f:Family,device:unknown,play:unknown,now=Date.now()){
 const ack=f.plays.find(a=>a.digest===play&&a.deviceId===device&&a.familyId===f.id&&a.guardianId===f.guardian.id);
 if(!ack||ack.entryPending||ack.notice!==betaNotice||ack.terms!==participationNotice||ack.expires<=now||ack.lastActive+playIdle<=now)throw Error('PLAY_REQUIRED');
}
export interface PreviewRouting {environment:string;hubOrigin:string;previewOrigin:string;previewKey:string}
export async function previewAdmission(d:FamilyDirectory,routing:PreviewRouting,session:VerifiedSession,raw:string|undefined,id:string,owner?:unknown){
 const read=()=>d.withFamily(session.familyId,(tx,f,p)=>d.inWorkspace(tx,f,p,s=>{
  const r=s.revisions.find(v=>v.id===id&&v.game);
  if(!r||!session.deviceId)throw Error('NOT_FOUND');
  requireResourceAudience(s,session,r);
  const art=protectedArt(r,owner);
  if(art){activeFamily(f,p);requirePreviewPlay(f,session.deviceId,digest(cookieValue(raw,'__Host-jems-play')??''));requireFamilyArt(f,s,owner);}
  return {r,art};
 },false));
 const {r,art}=typeof owner==='string'?await withLearnerRequest({session,profileId:owner,scope:'generation',identityOnly:true},read):await read();
 const expiresAt=Math.min(Date.now()+120000,session.expiresAt),play=digest(cookieValue(raw,'__Host-jems-play')??'');
 const grant=await new SignJWT({family:session.familyId,device:session.deviceId,play,revision:id,contentDigest:previewContentDigest(r),...(art?{artOwner:art.owner,artNonce:art.nonce}:{})})
  .setProtectedHeader({alg:'HS256',typ:'jems-play-preview'}).setIssuer(routing.hubOrigin).setAudience(routing.previewOrigin)
  .setIssuedAt().setExpirationTime(Math.floor(expiresAt/1000)).sign(new TextEncoder().encode(routing.previewKey));
 return {...(art?{art}:{}),artifactId:id,projectId:r.projectId,expiresAt,url:routing.previewOrigin+'/family-preview',grant,
  kind:r.game!.kind,title:isGeneratedGame(r.game)?r.game.title:'Catch the Stars',adapter:r.adapter??'metered-api'};
}
export async function claimFamilyArtPreview(d:FamilyDirectory,config:PreviewRouting,session:VerifiedSession,raw:string|undefined,id:string,owner:unknown,body:unknown){
 const {payload}=await jwtVerify(claimToken(body),new TextEncoder().encode(config.previewKey),{
  algorithms:['HS256'],typ:'jems-play-preview',issuer:config.hubOrigin,audience:config.previewOrigin,maxTokenAge:'2m'});
 if(!uuid(payload.artNonce)||typeof owner!=='string'||payload.artOwner!==owner||payload.family!==session.familyId||
    payload.device!==session.deviceId||payload.revision!==id||payload.play!==digest(cookieValue(raw,'__Host-jems-play')??''))throw Error('FORBIDDEN');
 return withLearnerRequest({session,profileId:owner,scope:'generation',identityOnly:true},()=>d.withFamily(session.familyId,(tx,f,p)=>d.inWorkspace(tx,f,p,state=>{
  activeFamily(f,p);requirePreviewPlay(f,session.deviceId,payload.play);requireFamilyArt(f,state,owner);
  const r=state.revisions.find(r=>r.id===id&&r.familyId===f.id);
  if(!r)throw Error('FORBIDDEN');
  requireResourceAudience(state,session,r);
  const art=protectedArt(r,owner,payload.artNonce as string);
  if(!art||art.digest!==payload.contentDigest)throw Error('FORBIDDEN');
  consumeArtLaunch(state,art,payload.exp!*1000);
  return {claimed:true};
 },true)));
}
export function familyPreview(config:PreviewRouting,db:AtomicStore,artifacts:(workspace:string)=>PrivateArtifacts|undefined){
 if(!/^[-a-z0-9]{1,30}$/.test(config.environment)||config.previewKey.length<32||
  ![config.hubOrigin,config.previewOrigin].every(o=>/^https:\/\/[a-z0-9-]+(?:\.[a-z0-9-]+)+$/.test(o))||
  config.hubOrigin===config.previewOrigin||config.previewOrigin.endsWith('.'+new URL(config.hubOrigin).hostname))throw Error('PREVIEW_CONFIGURATION_REQUIRED');
 return async(req:IncomingMessage,res:ServerResponse)=>{
  res.setHeader('Cache-Control','private, no-store');res.setHeader('Referrer-Policy','no-referrer');
  try{
   if(req.headers.host!==new URL(config.previewOrigin).host)throw Error();
   if(req.url==='/health'&&req.method==='GET'){await db.run(tx=>tx.get('factoryBeta/'+config.environment),true);res.end('{"ready":true}');return;}
   if(req.url!=='/family-preview')throw Error();
   const {channel,grant}=await previewForm(req);
   const {payload}=await jwtVerify(grant,new TextEncoder().encode(config.previewKey),{
    algorithms:['HS256'],typ:'jems-play-preview',issuer:config.hubOrigin,audience:config.previewOrigin,maxTokenAge:'2m'});
   const {family,device,play,revision}=payload;
   if(!uuid(family)||!uuid(device)||typeof play!=='string'||!/^[a-f0-9]{64}$/.test(play)||typeof revision!=='string'||!/^[\w-]{1,100}$/.test(revision))throw Error();
   const authorizedOrigin=familyOrigin(config,family);if(req.headers.origin!==authorizedOrigin)throw Error();
   const root='factoryBeta/'+config.environment;
   const artifact=await db.run(async tx=>{
    const f=await tx.get<Family>(root+'/families/'+family),policy=await tx.get<Policy>(root);
    if(!f||f.id!==family||!policy||policy.participation!==true)throw Error();activeFamily(f,policy);
    requirePreviewPlay(f,device,play);
    const workspace=workspaceOf(f),{state}=await readWorkspace(tx,workspace,artifacts(workspace));
    const r=state.revisions.find(r=>r.id===revision&&r.game);if(!r||!r.game)throw Error();
    const session={subject:'family-preview',familyId:family,deviceId:device,role:'designer' as const,expiresAt:payload.exp!*1000};
    if(payload.contentDigest!==previewContentDigest(r))throw Error('PREVIEW_CONTENT_CHANGED');
    const art=protectedArt(r,payload.artOwner,typeof payload.artNonce==='string'?payload.artNonce:'');
    if(art){
     if(!uuid(payload.artNonce)||policy.stop||f.paused||f.generationPaused)throw Error();
     // This viewer has read-only IAM. The gateway already signed this exact
     // learner and independently rechecks its complete audience in the one-use claim.
     requireSessionAudience(state,session,r);
     unspentArtLaunch(state,art);
     requireFamilyArt(f,state,art.owner);
     return renderArtPreview(r,art,channel,authorizedOrigin,payload.exp!*1000);
    }
    requireResourceAudience(state,session,r);
    return isGeneratedGame(r.game)?renderGenerated(r.game,revision,channel):renderPreview(r.game,revision,channel);
   },true);
   sendPreview(res,authorizedOrigin,artifact);
  }catch{res.writeHead(403,{'Content-Type':'text/plain'});res.end('Private preview unavailable');}
 };
}
