import type {PipelineState} from './types';

export const DEV_GAME_LINEAGE_MICRO_USD=5_000_000;

/** Follow durable ownership and provenance links, including pre-pilot records.
 * A fork has a new project ID but retains its source revision. A failed initial
 * Build may have only a job ID, which its explicit retry retains. */
export function committedGameUnits(state:PipelineState,familyId:string,profileId:string|undefined,baseId:string|null,jobId?:string,
 accounting:'premium-settled'|'all-admitted'='premium-settled'):number {
 if(!baseId&&!jobId)return 0;
 const links=new Map<string,string[]>();
 function connect(a:string,b:string){
  if(!links.has(a))links.set(a,[]);
  if(!links.has(b))links.set(b,[]);
  links.get(a)!.push(b);
  links.get(b)!.push(a);
 }
 for(const rev of state.revisions){
  if(rev.familyId!==familyId||rev.adultPilotProfileId!==profileId)continue;
  const id='revision/'+rev.id;
  connect(id,'project/'+rev.projectId);
  if(rev.sourceRevisionId)connect(id,'revision/'+rev.sourceRevisionId);
 }
 const jobs=state.jobs.filter(j=>j.familyId===familyId&&j.adultPilotProfileId===profileId);
 for(const job of jobs){
  const id='job/'+job.id;
  if(job.baseRevisionId)connect(id,'revision/'+job.baseRevisionId);
  if(job.revisionId)connect(id,'revision/'+job.revisionId);
  if(job.retryOf)connect(id,'job/'+job.retryOf);
 }
 const pending=baseId?['revision/'+baseId]:[];
 if(jobId)pending.push('job/'+jobId);
 const seen=new Set<string>();
 while(pending.length){
  const node=pending.pop()!;
  if(seen.has(node))continue;
  seen.add(node);
  for(const next of links.get(node)||[])pending.push(next);
 }
 let committed=0;
 for(const job of jobs){
  if(!seen.has('job/'+job.id)||(accounting==='premium-settled'&&!job.premiumPolicy))continue;
  const terminal=job.status==='ready'||job.status==='failed'||job.status==='cancelled';
  const units=accounting==='premium-settled'&&terminal?job.usedUnits:job.maxUnits;
  if(!Number.isSafeInteger(units)||units<0)throw Error('MODEL_POLICY_UNAVAILABLE');
  committed+=units;
 }
 return committed;
}
