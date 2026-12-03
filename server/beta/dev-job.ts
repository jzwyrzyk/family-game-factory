import {isGameId} from '../../src/runtime/manifests';
import {AsyncLocalStorage} from 'node:async_hooks';
import {verifiedParentScope} from '../privacy/parent-consent';
import {committedGameUnits,DEV_GAME_LINEAGE_MICRO_USD} from '../pipeline/premium-policy';
import type {Job,PipelineState} from '../pipeline/types';
import {liveJobGuidance} from './guidance';
import {betaNotice,participationNotice,playIdle,type BetaConfig,type Family} from './model';

interface CallbackScope {id:string;status?:{attempt:number;runId:string}}
const callbacks=new AsyncLocalStorage<CallbackScope>();
export const withFamilyWorkerJob=<T>(scope:CallbackScope,work:()=>T)=>callbacks.run(scope,work);
export const activeFamilyJob=(job:Job)=>['queued','building','testing'].includes(job.status);
export function currentFamilyJob(family:Family,state:PipelineState,config:BetaConfig,job:Job,now=Date.now()){
 const pin=job.devFamilyAuthority;
 const choice=state.parentPrivacyChoices?.filter(c=>c.familyId===family.id&&c.revokedAt===undefined).at(-1);
 return !!pin&&state.betaScopes?.generation===true&&state.ledgers[family.id]?.paidEnabled===true&&liveJobGuidance(family,state,config,job,now)&&job.familyId===family.id&&family.id===config.devSyntheticFamilyId&&pin.policySha256===config.devCoachAllocation?.policySha256&&
  !!job.learnerId&&family.profiles?.includes(job.learnerId)&&verifiedParentScope(state,family.id,'generation',now)&&!!choice&&choice.id===pin.choiceId&&
  family.plays.some(p=>p.digest===pin.playDigest&&p.deviceId===pin.deviceId&&p.guardianId===family.guardian.id&&!p.entryPending&&p.notice===betaNotice&&p.terms===participationNotice&&p.expires>now&&p.lastActive+playIdle>now)&&
  state.devices?.some(d=>d.familyId===family.id&&d.id===pin.deviceId&&d.revokedAt===undefined&&d.expiresAt>now&&d.lastSeenAt+90*86400000>now);
}
export function requireFamilyWorkerJob(family:Family,state:PipelineState,config:BetaConfig,now:number){
 const scope=callbacks.getStore();if(!scope)return;
 const job=state.jobs.find(j=>j.id===scope.id);
 if(scope.status&&(job?.execution?.attempt!==scope.status.attempt||job?.execution?.runId!==scope.status.runId))throw Error('WORKER_FORBIDDEN');
 if(!job||!currentFamilyJob(family,state,config,job,now)||job.guidedCreation&&job.errorCode==='PARENT_GUIDANCE_ENDED')throw Error('DEV_FAMILY_JOB_AUTHORITY_REQUIRED');
}
/** Historical private copies retain source links. Reject detached/recovered paid bases
 * whose upstream reservation cannot be accounted for in this family repository. */
export function checkFamilyJobLineage(state:PipelineState,job:Job){
 if(job.retryOf&&!state.jobs.some(other=>other.id===job.retryOf&&other.familyId===job.familyId))throw Error('DEV_FAMILY_JOB_LINEAGE_REQUIRED');
 const revisions=new Map(state.revisions.filter(r=>r.familyId===job.familyId).map(r=>[r.id,r]));
 const visited=new Set<string>(),pending=job.baseRevisionId?[job.baseRevisionId]:[];
 while(pending.length){
  const id=pending.pop()!;if(visited.has(id))throw Error('DEV_FAMILY_JOB_LINEAGE_REQUIRED');visited.add(id);
  const revision=revisions.get(id);
  if(!revision||revision.recoveryProvenance)throw Error('DEV_FAMILY_JOB_LINEAGE_REQUIRED');
  if(revision.sourceRevisionId)pending.push(revision.sourceRevisionId);
  else{
   // registerBase creates a server-owned, unpaid manifest seed. Generated and
   // restored revisions cannot be reclassified as a seed to bypass paid history.
   const seed=revision.game===null&&revision.parentId===null&&revision.projectId===id&&/^seed-[a-f0-9]{64}$/.test(id)&&isGameId(revision.sourceGame);
   if(!seed&&!state.jobs.some(previous=>previous.familyId===job.familyId&&previous.revisionId===id))throw Error('DEV_FAMILY_JOB_LINEAGE_REQUIRED');
  }
  if(revision.parentId)pending.push(revision.parentId);
 }
 // The job under admission is already present. This includes its entire reservation
 // and all prior paid admissions across forks, failed retries and UTC-month changes.
 if(committedGameUnits(state,job.familyId,undefined,job.baseRevisionId,job.id,'all-admitted')>DEV_GAME_LINEAGE_MICRO_USD)throw Error('GAME_BUDGET_EXHAUSTED');
}
