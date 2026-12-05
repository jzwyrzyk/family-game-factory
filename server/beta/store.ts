import {approvedFamilyWorkerBinding} from './dev-worker';
import {activeFamilyJob,checkFamilyJobLineage,currentFamilyJob,requireFamilyWorkerJob} from './dev-job';
import {activeAllocation,allocationPath,sameAllocation,type AllocationRecord} from './dev-allocation';
import {privacyStatus} from '../privacy/parent-consent';
import {pendingReservations} from './portability';
import {currentArtLearner,assertLearnerWrite,attributeLearnerJobs,reconcileGuidedJobs} from './guidance';
import {stopJobs} from './stop-jobs';
import type {AtomicStore,Documents} from './documents';
import {closedPolicy,remoteAllowed,remoteScopes,uuid,workspaceOf,type BetaConfig,type Family,type Policy} from './model';
import type {PipelineState,Repository} from '../pipeline/types';
import type {PrivateArtifacts} from '../storage/artifacts';
import {readWorkspace,writeWorkspace} from '../pipeline/workspace-state';
import {operationsProjection} from './operator-overview';

export interface Usage {used:number;reserved:number}
export class FamilyDirectory {
 readonly root:string;
 constructor(readonly db:AtomicStore,readonly config:BetaConfig,private artifacts:(workspace:string)=>PrivateArtifacts|undefined=()=>undefined,private encoding:{splitGamePayloads?:boolean}={},private synthetic?:{familyId:string;expiresAt:number}){
  this.root='factoryBeta/'+config.environment;
 }
 path(id:string){if(!uuid(id)||this.config.devSyntheticFamilyId&&id!==this.config.devSyntheticFamilyId)throw Error('INVALID_FAMILY');return this.root+'/families/'+id;}
 /** Server recovery only. Its caller must hold the operation barrier and recheck
  * current grants before each immutable object write. */
 recoveryArtifacts(id:string){this.path(id);return this.artifacts('beta-'+id);}
 async family(tx:Documents,id:string){
  const f=await tx.get<Family>(this.path(id));
  if(!f||f.id!==id)throw Error('FAMILY_UNAVAILABLE');
  workspaceOf(f);return f;
 }
 async policy(tx:Documents){
  const p=await tx.get<Policy>(this.root)??closedPolicy();
  if(p.version!==1||!['invitations','participation','stop'].every(k=>typeof p[k as keyof Policy]==='boolean')||
    !Number.isSafeInteger(p.monthlyLimit)||p.monthlyLimit<0)throw Error('INVALID_PLATFORM_POLICY');
  if(this.config.devSyntheticFamilyId){
   const a=this.config.devCoachAllocation;
   if(!a||!await activeAllocation(tx,a,Date.now(),approvedFamilyWorkerBinding(this.config.devGeneration)))return {...p,stop:true,monthlyLimit:0};
   return {...p,monthlyLimit:Math.min(p.monthlyLimit,a.maxMicroUsd)};
  }
  return p;
 }
 withFamily<T>(id:string,op:(tx:Documents,f:Family,p:Policy)=>Promise<T>){
  return this.db.run(async tx=>op(tx,await this.family(tx,id),await this.policy(tx)));
 }
 async inWorkspace<T>(tx:Documents,f:Family,p:Policy,update:(s:PipelineState)=>T,write:boolean){
  if(f.request?.kind==='deletion'&&['deleting','completed'].includes(f.request.state))throw Error('FAMILY_UNAVAILABLE');
  const workspace=workspaceOf(f),art=this.artifacts(workspace);
  const loaded=await readWorkspace(tx,workspace,art),s=loaded.state;
  const assertOwnership=()=>{const owned=[...s.jobs,...s.revisions,...s.audit,...s.devices??[],...s.invitations??[],...s.parentPrivacyChoices??[],
   ...s.coachConsent??[],...s.audioReceipts??[],...s.coachReceipts??[],...s.narrationReceipts??[]];
  if(owned.some(row=>row.familyId!==f.id)||Object.keys(s.ledgers).some(id=>id!==f.id)||
    Object.keys(s.parentAuth??{}).some(id=>id!==f.id)||s.adultPilotPermits?.length||s.adultPilotSessions?.length)throw Error('WORKSPACE_OWNER_MISMATCH');};
  assertOwnership();
  const now=Date.now(),month=new Date(now).toISOString().slice(0,7);
  const previous=s.ledgers[f.id],period=previous?.reserved?previous.month:month;
  const previousMonth=previous?.month===period;
  const before={used:previousMonth?previous!.used:0,reserved:previousMonth?previous!.reserved:0};
  const globalPath=this.root+'/usage/'+period;
  s.ledgers[f.id]={...before,month:period,allowance:f.allowance,paidEnabled:!p.stop&&!f.paused&&p.participation&&f.status==='active'};
  s.betaScopes=Object.fromEntries(remoteScopes.map(scope=>[scope,remoteAllowed(f,p,this.config.providerEvidence,scope,now,this.synthetic)])) as PipelineState['betaScopes'];
  s.betaArtAccess={enabled:f.capabilities.artwork===true&&s.betaScopes?.generation===true,owner:currentArtLearner(f)};
  const deviceStatus=()=>(s.devices??[]).map(({id,familyId,expiresAt,lastSeenAt,revokedAt,parentVersion})=>({id,familyId,expiresAt,lastSeenAt,parentVersion:parentVersion??0,revokedAt:revokedAt??null}));
  const devicesBefore=JSON.stringify(deviceStatus());
  const administration=()=>({pending:pendingReservations(s),devices:(s.devices??[]).map(({id,familyId,name,expiresAt,lastSeenAt,revokedAt})=>({id,familyId,name,expiresAt,lastSeenAt,revokedAt:revokedAt??null})),
   choices:s.parentPrivacyChoices??[]});
  const administrationBefore=JSON.stringify(administration());
  const consentChoices=()=>JSON.stringify((s.parentPrivacyChoices??[]).map(c=>[c.id,c.revokedAt??null]));
  const priorConsent=consentChoices();
  const devAllocation=this.config.devCoachAllocation;
  const priorCoach=devAllocation?new Set(s.coachReceipts?.filter(r=>r.state==='running').map(r=>r.id+'/'+r.reservationId)):undefined;
  const priorJobs=this.config.devGeneration?new Map(s.jobs.map(job=>[job.id,job.maxUnits])):undefined;
  const count=s.jobs.length;
  if(write)assertLearnerWrite(f,s,this.config);
  if(write||this.config.devGeneration)reconcileGuidedJobs(f,s,this.config);
  if(this.config.devGeneration){
   requireFamilyWorkerJob(f,s,this.config,now);
   for(const job of s.jobs)if(activeFamilyJob(job)&&!currentFamilyJob(f,s,this.config,job,now))stopJobs(s,row=>row.id===job.id);
  }
  const result=update(s);
  if(write)attributeLearnerJobs(f,s,count,this.config);
  if(write){
   let commitAdmission:(()=>void)|undefined;
   assertOwnership();
   if(priorConsent!==consentChoices())stopJobs(s);
   if(devAllocation&&priorCoach){
    const running=(s.coachReceipts??[]).filter(r=>r.state==='running'),added=running.filter(r=>!priorCoach.has(r.id+'/'+r.reservationId));
    const increases=priorJobs?s.jobs.filter(job=>job.maxUnits>(priorJobs.get(job.id)??0)):[];
    if(added.length||increases.length){
     const record=await tx.get<AllocationRecord>(allocationPath(devAllocation));
     const admitted=record?.admitted??0;
     if(added.length+increases.length!==1||running.length+s.jobs.filter(activeFamilyJob).length!==1||
      s.audioReceipts?.some(r=>r.state==='running')||s.narrationReceipts?.some(r=>r.state==='running'))throw Error('DEV_PROVIDER_BUSY');
     const job=increases[0];
     if(job){
      if(!activeFamilyJob(job)||!currentFamilyJob(f,s,this.config,job,now)||record?.generationPolicySha256!==devAllocation.policySha256)throw Error('DEV_FAMILY_JOB_AUTHORITY_REQUIRED');
      checkFamilyJobLineage(s,job);
     }
     const amount=job?job.maxUnits-(priorJobs!.get(job.id)??0):added[0].reserved;
     if(!job&&!uuid(added[0].reservationId)||record?.state!=='reserved'||!sameAllocation(record.allocation,devAllocation)||now>=devAllocation.expiresAt||
      !Number.isSafeInteger(amount)||amount<=0||!Number.isSafeInteger(admitted)||admitted<0||admitted+amount>devAllocation.maxMicroUsd)throw Error('SPENDING_CUTOFF');
     // Count admitted maxima permanently, including failed or uncertain calls.
     // Defer the write until after the global usage document has been read.
     commitAdmission=()=>tx.set(allocationPath(devAllocation),{...record,admitted:admitted+amount});
    }
   }
   const ledger=s.ledgers[f.id],used=ledger.used-before.used,reserved=ledger.reserved-before.reserved;
   if(ledger.month!==period||ledger.allowance!==f.allowance||!Number.isSafeInteger(ledger.reserved)||!Number.isSafeInteger(ledger.used)||
    ledger.reserved<0||used<0)throw Error('INVALID_LEDGER');
   if(used||reserved){
    const total=await tx.get<Usage>(globalPath)??{used:0,reserved:0};
    const next={used:total.used+used,reserved:total.reserved+reserved};
    if(!Number.isSafeInteger(next.used)||!Number.isSafeInteger(next.reserved)||next.reserved<0||
     (reserved>0&&(!ledger.paidEnabled||period!==month||next.used+next.reserved>p.monthlyLimit||ledger.used+ledger.reserved>f.allowance)))throw Error('SPENDING_CUTOFF');
    tx.set(globalPath,next);
    tx.set(this.path(f.id)+'/usage/'+period,{used:ledger.used,reserved:ledger.reserved});
   }
   commitAdmission?.();
   for(const job of s.jobs.slice(count)){
    if(job.familyId!==f.id||!uuid(job.id))throw Error('JOB_OWNER_MISMATCH');
    tx.create(this.root+'/jobs/'+job.id,{familyId:f.id});
   }
   const devices=deviceStatus();
   if(JSON.stringify(devices)!==devicesBefore)tx.set(this.path(f.id)+'/metadata/devices',{devices});
   const detail=administration();if(JSON.stringify(detail)!==administrationBefore||devicesBefore==='[]')tx.set(this.path(f.id)+'/metadata/administration',detail);
   // Counts only, committed with their source. Legacy/missing projections stay
   // unknown in Operations; this timestamp is not a child's activity signal.
   tx.set(this.path(f.id)+'/metadata/operations',operationsProjection(s,now));
   delete s.betaScopes;delete s.betaArtAccess;
   await writeWorkspace(tx,loaded,art,this.encoding);
  }
  return result;
 }
 async administration(tx:Documents,f:Family,p:Policy,now:number){
  const summary=await tx.get<{pending:ReturnType<typeof pendingReservations>;devices:{id:string;familyId:string;name:string;expiresAt:number;lastSeenAt:number;revokedAt:number|null}[];choices:PipelineState['parentPrivacyChoices']}>(this.path(f.id)+'/metadata/administration');
  if(!summary)return this.inWorkspace(tx,f,p,s=>({pending:pendingReservations(s),privacy:privacyStatus(s,f.id,now),devices:(s.devices??[]).map(d=>({id:d.id,name:d.name,expiresAt:d.expiresAt,revoked:!!d.revokedAt}))}),false);
  const state={parentPrivacyChoices:summary.choices,devices:summary.devices.map(({revokedAt,...d})=>({...d,...(revokedAt===null?{}:{revokedAt})}))} as PipelineState;
  return {pending:summary.pending,privacy:privacyStatus(state,f.id,now),devices:summary.devices.map(d=>({id:d.id,name:d.name,expiresAt:d.expiresAt,revoked:d.revokedAt!==null}))};
 }
 repository(id:string):Repository {
  return {
   snapshot:()=>this.withFamily(id,(tx,f,p)=>this.inWorkspace(tx,f,p,s=>s,false)),
   transaction:update=>this.withFamily(id,(tx,f,p)=>this.inWorkspace(tx,f,p,update,true))
  };
 }
}
