// Render the two settings mounts for the closed persistent DEV workshop. No cloud client.
import {createHash,createHmac} from 'node:crypto';
import {lstat,readFile,realpath,mkdir,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {familyDevTarget as t} from '../../server/beta/dev-family-target.mjs';
import {coachConfig} from '../../server/coach/http';
import {approved as coachApproved} from '../../server/coach/service';
import {devServiceOrigin} from '../../server/dev-access';
import {familySandboxImage,familyWorker,type FamilyGenerationReview} from '../../server/beta/dev-worker';
import type {DevFamilyAllocation} from '../../server/beta/dev-allocation';
import {validateBeta,type ProviderEvidence} from '../../server/beta/model';
import {familyDevAccess} from '../../server/beta/dev-host';
import {artworkRecoverySchedule,type ArtworkRecoveryScheduleConfig} from '../../server/beta/artwork-recovery';
import {hostingPlan,isPersistentFamilyDev,familyDevEnvironment} from './prepare-hosting.mjs';

export interface PrivateInputs {
  sessionKey:string;previewKey:string;operatorContact:string;subject:string;
  verifier:{salt:string;digest:string};
  supervisedCoach?:{allocation:DevFamilyAllocation;evidence:ProviderEvidence[];generation?:FamilyGenerationReview};
  artworkRecovery?:ArtworkRecoveryScheduleConfig;
  continuity: NonNullable<Parameters<typeof validateBeta>[0]>['continuity'];
}

export function renderDevFamilySettings(descriptor:any, source:string, inputs:PrivateInputs){
 hostingPlan(descriptor);
 if(!isPersistentFamilyDev(descriptor)||!/^[a-f0-9]{40}$/.test(source)||
   !inputs||Object.keys(inputs).sort().join()!==[...(inputs.artworkRecovery===undefined?[]:['artworkRecovery']),'continuity','operatorContact','previewKey','sessionKey','subject',...(inputs.supervisedCoach?['supervisedCoach']:[]),'verifier'].join()||
   ![inputs.sessionKey,inputs.previewKey].every(v=>typeof v==='string'&&v.length>=32&&v.length<=256)||
   inputs.sessionKey===inputs.previewKey||!inputs.verifier||Object.keys(inputs.verifier).sort().join()!=='digest,salt')
  throw Error('PRIVATE_DEV_FAMILY_INPUTS_REQUIRED');
 const env=(role:'gateway'|'preview')=>({K_SERVICE:t[role],...familyDevEnvironment(descriptor,role)});
 const common={platformMode:'PRIVATE_FAMILY_BETA' as const,projectId:t.projectId,artifactBucket:t.artifactBucket,
  previewOrigin:'https://'+descriptor.preview,previewKey:inputs.previewKey};
 const hubOrigin='https://'+descriptor.hub,familyId=descriptor.syntheticFamilyId,environment='dev-private';
 const coach=inputs.supervisedCoach;
 if(!!coach!==!!descriptor.familyCoach||!!coach?.generation!==!!descriptor.familyCoach?.includeGeneration)throw Error('DEV_FAMILY_COACH_POLICY_REQUIRED');
 const generation=coach?.generation;
 const gatewayEnv=env('gateway'),gateway={...common,appOrigin:hubOrigin,gatewayOrigin:hubOrigin,
  workspace:'dev-family-control',familyId:'dev-family-control',approvedSha:source,active:false,approval:{enabled:false},
  repository:'jzwyrzyk/family-game-factory',repositoryId:'1458033181',workflow:'factory-agent.yml',maxJobMicroUsd:1,
  ...(generation?{gameArtWorker:{sourceSha:source,workerSha:generation.workerSha,sandboxSourceSha:generation.sandboxSourceSha,sandboxImage:familySandboxImage(generation)},active:true,approval:generation.approval,maxJobMicroUsd:generation.maxJobMicroUsd,workerRepository:familyWorker.repository,workerRepositoryId:familyWorker.repositoryId,workerWorkflow:familyWorker.workflow,workerApprovedSha:generation.workerSha,githubAppId:generation.githubAppId,githubInstallationId:generation.githubInstallationId,githubPrivateKeyFile:'/var/secrets/family-worker/private-key'}:{}),
  sessionKey:inputs.sessionKey,storageEncoding:'private-game-v2' as const,
  ...(descriptor.recoveryScheduler?{schedulerEmail:t.schedulerIdentity}:{}),
  ...(inputs.artworkRecovery?{artworkRecovery:inputs.artworkRecovery}:{}),
  ...(coach?{coachPrivateOrigin:devServiceOrigin(t,'coach')}:{}),
  beta:{...(generation?{devGeneration:generation,workerRoute:familyWorker.route}:{}),hubOrigin,environment,devSyntheticFamilyId:familyId,earlyLearningPreview:true,parentGuidedCreation:true,
   ownerActivation:'private-family-beta-v1',operatorContact:inputs.operatorContact,providerEvidence:coach?.evidence??[],...(coach?{devCoachAllocation:coach.allocation}:{}),
   administrator:{subject:inputs.subject,audience:gatewayEnv.JEMS_DEV_FAMILY_IAP_AUDIENCE,verifier:inputs.verifier},continuity:inputs.continuity}};
 const preview={...common,environment,hubOrigin,devSyntheticFamilyId:familyId,devIapSubject:inputs.subject};
 validateBeta(gateway.beta,gateway.workspace);
 if(coach&&!coachApproved(coachConfig(gatewayEnv)))throw Error('DEV_FAMILY_COACH_POLICY_REQUIRED');
 const recovery=artworkRecoverySchedule(gateway.artworkRecovery,t.artifactBucket);
 if(recovery.enabled&&(!gateway.beta.continuity?.enabled||!gateway.beta.continuity.nativeArtworkCopies))throw Error('DEV_NATIVE_COPY_POLICY_REQUIRED');
 // Bind the same environment, hosts and audience the runtime reads before opening the database.
 familyDevAccess('gateway',gateway,gatewayEnv);
 familyDevAccess('preview',preview,env('preview'));
 if(!generation)return {gateway,preview};
 // The shared image constructs a gateway runtime but the machine service has no
 // browser route. Do not give it the real session, preview or operator verifier.
 const callbackValue=(purpose:string)=>createHmac('sha256',inputs.sessionKey).update('jems-dev-family-callback-v1/'+purpose).digest('hex');
 const callback={...gateway,sessionKey:callbackValue('session'),previewKey:callbackValue('preview'),
  beta:{...gateway.beta,administrator:{...gateway.beta.administrator,verifier:{salt:callbackValue('salt').slice(0,32),digest:callbackValue('verifier')}}}};
 familyDevAccess('callback',callback,{...gatewayEnv,K_SERVICE:familyWorker.service});
 return {gateway,preview,callback};
}

async function main(){
 const [descriptorPath,source,privatePath,output,...extra]=process.argv.slice(2);
 if(!descriptorPath||!source||!privatePath||!output||extra.length)throw Error('Four arguments required.');
 const input=resolve(privatePath),directory=resolve(output);
 const st=await lstat(input);
 if(!st.isFile()||st.uid!==process.getuid?.()||st.nlink!==1||(st.mode&0o077)||await realpath(input)!==input)throw Error('Owner-only private inputs required.');
 const configs=renderDevFamilySettings(JSON.parse(await readFile(descriptorPath,'utf8')),source,JSON.parse(await readFile(input,'utf8')));
 if(await realpath(resolve(directory,'..'))!==resolve(directory,'..'))throw Error('Private destination required.');
 await mkdir(directory,{mode:0o700});
 const hashes:Record<string,string>={};
 for(const [role,value] of Object.entries(configs)){
  const bytes=JSON.stringify(value)+'\n';await writeFile(join(directory,role+'.json'),bytes,{mode:0o600,flag:'wx'});
  hashes[role]=createHash('sha256').update(bytes).digest('hex');
 }
 console.log(JSON.stringify({source,hashes}));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(()=>{console.error('DEV settings preparation stopped. Check the reviewed descriptor, private input and new destination.');process.exitCode=1;});
