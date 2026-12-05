import {familyCallbackEdge,familyWorker} from './dev-worker';
import {withFamilyWorkerJob} from './dev-job';
import {workerHandler} from '../actions/http';
import type {ActionCoordinator} from '../actions/coordinator';
import type {GitHubOIDCVerifier} from '../actions/identity';
import type {WorkerIdentity} from '../actions/identity';
import {testWorkerRepository,type TestProvider} from '../actions/test-execution';
import {uuid} from './model';

/** The pinned private workflow includes its opaque job and attempt in the run name. */
export async function assertRunJob(identity:WorkerIdentity,jobId:string,repository:string,token:()=>Promise<string>,route:'beta-dev'|'beta-test'|'beta-prod',transport:typeof fetch=fetch,testMode?:TestProvider,familyDev=false){
 if(!uuid(jobId)||!/^\d+$/.test(identity.runId)||familyDev&&(testMode||route!==familyWorker.route||identity.repositoryId!==familyWorker.repositoryId)||repository!==(familyDev?familyWorker.repository:testMode?testWorkerRepository:'family-game-factory-lab/family-game-factory-worker')||testMode&&route!=='beta-test')throw Error('WORKER_FORBIDDEN');
 const r=await transport(`https://api.github.com/repos/${repository}/actions/runs/${identity.runId}`,{redirect:'error',signal:AbortSignal.timeout(8000),
  headers:{Authorization:'Bearer '+await token(),Accept:'application/vnd.github+json'}});
 if(!r.ok)throw Error('WORKER_RUN_UNAVAILABLE');
 const run=await r.json();
 const attempt=[0,1,2].find(n=>run.display_title===`Private factory job ${jobId} / ${route} / ${n}`+(testMode?' / '+testMode:''));
 if(String(run.id)!==identity.runId||String(run.repository?.id)!==identity.repositoryId||run.head_sha!==identity.sha||run.run_attempt!==1||
  run.event!=='workflow_dispatch'||attempt===undefined)throw Error('WORKER_FORBIDDEN');
 return attempt;
}


/** The native machine service resolves identity and ownership before constructing
 * the same family-scoped coordinator used for a guardian-authorized submission. */
export function devFamilyCallback(options:{
 familyId:string;verifier:Pick<GitHubOIDCVerifier,'verify'>;token:()=>Promise<string>;transport?:typeof fetch;
 owner:(jobId:string)=>Promise<string|undefined>;coordinator:(familyId:string)=>Promise<ActionCoordinator>;
}){
 return familyCallbackEdge(async(req,res)=>{
  const id=req.url!.split('/')[4];
  const identity=await options.verifier.verify(req.headers.authorization!.slice(7));
  const attempt=await assertRunJob(identity,id,familyWorker.repository,options.token,familyWorker.route,options.transport,undefined,true);
  if(await options.owner(id)!==options.familyId)throw Error('FORBIDDEN');
  const coordinator=await options.coordinator(options.familyId);
  const scope={id,...(req.method==='GET'?{status:{attempt,runId:identity.runId}}:{})};
  await withFamilyWorkerJob(scope,()=>workerHandler(coordinator,{verify:async()=>({...identity,dispatchAttempt:attempt})})(req,res));
  if(res.statusCode===200)void coordinator.tick().catch(()=>{});
 });
}
