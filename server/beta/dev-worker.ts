import {createHash} from 'node:crypto';
import type {IncomingMessage,ServerResponse} from 'node:http';
import {validateApproval,type AgentApproval} from '../agent/model-policy';
import {familyDevTarget} from './dev-family-target.mjs';

export const familyWorker = Object.freeze({
 service:familyDevTarget.callback,
 origin:`https://${familyDevTarget.callback}-${familyDevTarget.projectNumber}.${familyDevTarget.region}.run.app`,
 owner:'family-game-factory-lab',ownerId:'357047835',
 repository:'family-game-factory-lab/family-game-factory-worker-dev',repositoryId:'1476797549',
 workflow:'factory-private-dev.yml',route:'beta-dev' as const,
});
export interface FamilyGenerationReview {
 workerSha:string; sandboxSourceSha:string; sandboxImageDigest:string; ownerApprovalSha256:string;
 githubAppId:string;githubInstallationId:string;maxJobMicroUsd:number;approval:AgentApproval;
}
export function checkFamilyGenerationReview(review:FamilyGenerationReview){
 if(!review||Object.keys(review).sort().join()!=='approval,githubAppId,githubInstallationId,maxJobMicroUsd,ownerApprovalSha256,sandboxImageDigest,sandboxSourceSha,workerSha'||
  !/^[a-f0-9]{40}$/.test(review.workerSha)||!/^[a-f0-9]{40}$/.test(review.sandboxSourceSha)||!/^sha256:[a-f0-9]{64}$/.test(review.sandboxImageDigest)||!/^([a-f0-9]{64})$/.test(review.ownerApprovalSha256)||
  ![review.githubAppId,review.githubInstallationId].every(v=>typeof v==='string'&&/^[1-9][0-9]*$/.test(v)&&Number.isSafeInteger(Number(v)))||
  !Number.isSafeInteger(review.maxJobMicroUsd)||review.maxJobMicroUsd<=0||review.maxJobMicroUsd>1_000_000||
  !review.approval||review.approval.images||Object.keys(review.approval).some(k=>!['enabled','approvalId','model','inputUsdPerMillion','outputUsdPerMillion','maxInputTokens','maxOutputTokens','priceReviewedOn','reasoningEffort'].includes(k)))throw Error('DEV_FAMILY_GENERATION_REVIEW_REQUIRED');
 validateApproval(review.approval);
 return review;
}
export const familySandboxImage=(review:FamilyGenerationReview)=>`${familyDevTarget.region}-docker.pkg.dev/${familyDevTarget.projectId}/jems-dev-sandbox/sandbox@${review.sandboxImageDigest}`;
export interface FamilyWorkerBinding {
 workerSha:string;sandboxSourceSha:string;sandboxImage:string;githubAppId:string;githubInstallationId:string;maxJobMicroUsd:number;
}
export const familyWorkerBinding=(r:FamilyGenerationReview):FamilyWorkerBinding=>({workerSha:r.workerSha,sandboxSourceSha:r.sandboxSourceSha,
 sandboxImage:familySandboxImage(r),githubAppId:r.githubAppId,githubInstallationId:r.githubInstallationId,maxJobMicroUsd:r.maxJobMicroUsd});
export function familyWorkerBindingDigest(b:FamilyWorkerBinding){
 const fields=['githubAppId','githubInstallationId','maxJobMicroUsd','sandboxImage','sandboxSourceSha','workerSha'] as const;
 if(!b||Object.keys(b).sort().join()!==fields.join()||![b.workerSha,b.sandboxSourceSha].every(v=>typeof v==='string'&&/^[a-f0-9]{40}$/.test(v))||
  !/^us-east5-docker[.]pkg[.]dev\/jems-jzw-dev\/jems-dev-sandbox\/sandbox@sha256:[a-f0-9]{64}$/.test(b.sandboxImage)||
  ![b.githubAppId,b.githubInstallationId].every(v=>typeof v==='string'&&/^[1-9][0-9]*$/.test(v)&&Number.isSafeInteger(Number(v)))||
  !Number.isSafeInteger(b.maxJobMicroUsd)||b.maxJobMicroUsd<=0||b.maxJobMicroUsd>1_000_000)throw Error('DEV_FAMILY_WORKER_BINDING_REQUIRED');
 return createHash('sha256').update(JSON.stringify(fields.map(k=>b[k]))).digest('hex');
}
export const approvedFamilyWorkerBinding=(review?:FamilyGenerationReview)=>review?familyWorkerBindingDigest(familyWorkerBinding(review)):undefined;
const jobRoute=/^\/v1\/worker\/jobs\/([a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12})\/(claim|report|status)$/;
/** The native callback service exposes a single machine protocol, before the family router. */
export function familyCallbackEdge(worker:(req:IncomingMessage,res:ServerResponse)=>Promise<void>){
 return async(req:IncomingMessage,res:ServerResponse)=>{
  const path=jobRoute.exec(req.url??'');
  if(req.headers.host!==new URL(familyWorker.origin).host||!path||req.method!==(path[2]==='status'?'GET':'POST')||
   req.headers.cookie!==undefined||req.headers.origin!==undefined||req.headers['x-goog-iap-jwt-assertion']!==undefined||
   req.headers['x-serverless-authorization']!==undefined||!/^Bearer [A-Za-z0-9_.-]+$/.test(req.headers.authorization??'')){
   res.writeHead(403,{'Cache-Control':'no-store'});res.end();return;
  }
  try{await worker(req,res);}catch(error){
   const code=(error as {code?:string})?.code??'';
   const rejected=error instanceof Error&&['FORBIDDEN','WORKER_FORBIDDEN','NOT_FOUND','DEV_FAMILY_JOB_AUTHORITY_REQUIRED'].includes(error.message)||/^ERR_(?:JWT_|JWS_|JOSE_ALG_NOT_ALLOWED$|JWKS_NO_MATCHING_KEY$)/.test(code);
   res.writeHead(rejected?403:503,{'Cache-Control':'no-store'});res.end();
  }
 };
}
