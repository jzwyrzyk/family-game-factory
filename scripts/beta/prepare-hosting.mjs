import {familyCoachEnvironment} from '../../server/beta/dev-coach-policy.mjs';
import {familyDevTarget} from '../../server/beta/dev-family-target.mjs';
import {readFile,writeFile,mkdir,readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const projectPattern=/^[a-z][a-z0-9-]{4,28}[a-z0-9]$/;
const namePattern=/^[a-z][a-z0-9-]{1,48}[a-z0-9]$/;
const hostPattern=/^[a-z0-9-]+(?:\.[a-z0-9-]+)+$/;
const assert=(ok,msg)=>{if(!ok)throw Error(msg);};
function exact(obj,keys){assert(obj&&Object.keys(obj).sort().join()===keys.sort().join(),'Unexpected plan fields');}
function fundedTrial(c){
 const trial=c.testTrial;
 if(trial===undefined)return [];
 const approvals=['JEMS_TEST_FUNDED_HOUSEHOLD','FACTORY_ADULT_PILOT_MODE','FACTORY_ADULT_PILOT_OWNER_APPROVED','FACTORY_ADULT_PILOT_PROFILE_ACCESS_VERIFIED','FACTORY_COACH_APPROVED','FACTORY_COACH_PRIVACY_APPROVED','FACTORY_COACH_SAFEGUARDS_APPROVED','FACTORY_COACH_PRIVATE_EXECUTION_APPROVED'];
 const rates=['FACTORY_COACH_INPUT_PRICE','FACTORY_COACH_OUTPUT_PRICE','FACTORY_COACH_MAX_MICRO_USD'];
 exact(trial,[...approvals,...rates,'JEMS_TEST_TRIAL_AUTHORIZATION_SHA256','JEMS_TEST_TRIAL_EXPIRES_AT','FACTORY_COACH_PRICES_REVIEWED','FACTORY_COACH_MODEL']);
 assert(c.environment==='test'&&c.project==='jems-jzw-nonprod'&&c.services.household.name==='jems-test-household'&&approvals.every(k=>trial[k]==='true'),'Dedicated funded TEST household required');
 assert(/^[a-f0-9]{64}$/.test(trial.JEMS_TEST_TRIAL_AUTHORIZATION_SHA256)&&/^[a-zA-Z0-9._-]{1,100}$/.test(trial.FACTORY_COACH_MODEL),'Exact funded approval and Coach model required');
 const expires=Date.parse(trial.JEMS_TEST_TRIAL_EXPIRES_AT),review=Date.parse(trial.FACTORY_COACH_PRICES_REVIEWED),now=Date.now();
 assert([trial.JEMS_TEST_TRIAL_EXPIRES_AT,trial.FACTORY_COACH_PRICES_REVIEWED].every(v=>typeof v==='string'&&v.endsWith('Z'))&&expires>now&&review<=now&&review>now-31*86400000,'Funded TEST authority or pricing expired');
 assert(rates.every(k=>typeof trial[k]==='string'&&/^[1-9]\d*$/.test(trial[k])&&Number.isSafeInteger(Number(trial[k])))&&Number(trial.FACTORY_COACH_MAX_MICRO_USD)<=100000,'Positive reviewed prices and bounded Coach turn required');
 return Object.entries(trial).map(([name,value])=>({name,value}));
}
export function isPersistentFamilyDev(c){
 return c.project===familyDevTarget.projectId||c.projectNumber===familyDevTarget.projectNumber;
}
export function familyDevEnvironment(c,role){
 const gateway=role==='gateway'||role==='callback';
 return {
  ...(gateway&&c.familyCoach?.includeGeneration===true?{FACTORY_ACTIONS_APPROVED:'true'}:{}),
  ...(gateway&&c.familyCoach?{...familyCoachEnvironment(c.familyCoach.environment),JEMS_DEV_FAMILY_COACH_POLICY_SHA256:c.familyCoach.policySha256}:{}),
  JEMS_DEV_FAMILY_HUB:'https://'+c.hub,JEMS_DEV_FAMILY_PREVIEW:'https://'+c.preview,
  JEMS_DEV_FAMILY_HOST:'f-'+c.syntheticFamilyId+'.'+c.hub,
  JEMS_DEV_FAMILY_IAP_AUDIENCE:'/projects/'+c.projectNumber+'/global/backendServices/'+c.iapBackendIds[gateway?'gateway':role],
  ...(gateway&&c.recoveryScheduler===true?{JEMS_DEV_FAMILY_SCHEDULER:familyDevTarget.schedulerIdentity}:{})
 };
}
function checkFamilyDev(c){
 assert(c.project===familyDevTarget.projectId&&c.projectNumber===familyDevTarget.projectNumber&&c.region===familyDevTarget.region&&c.environment==='dev','Persistent DEV family project binding required');
 if(c.familyCoach!==undefined){
  exact(c.familyCoach,['policySha256','environment',...(c.familyCoach.includeGeneration===true?['includeGeneration','workerKeyVersion']:[])]);
  if(c.familyCoach.includeGeneration)assert(typeof c.familyCoach.workerKeyVersion==='string'&&/^[1-9][0-9]*$/.test(c.familyCoach.workerKeyVersion),'Immutable private worker key version required');
  assert(typeof c.familyCoach.policySha256==='string'&&/^[a-f0-9]{64}$/.test(c.familyCoach.policySha256),'DEV family Coach policy digest required');
  familyCoachEnvironment(c.familyCoach.environment);
 }
 assert(c.recoveryScheduler===undefined||typeof c.recoveryScheduler==='boolean','Explicit DEV recovery scheduler required');
 exact(c.iapBackendIds,['gateway','preview']);
 assert(Object.values(c.iapBackendIds).every(id=>typeof id==='string'&&/^[1-9]\d{0,19}$/.test(id))&&c.iapBackendIds.gateway!==c.iapBackendIds.preview,'Two distinct numeric IAP backend IDs required');
 assert(typeof c.syntheticFamilyId==='string'&&/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(c.syntheticFamilyId),'Exact synthetic DEV family required');
 for(const role of ['gateway','preview',...(c.familyCoach?.includeGeneration?['callback']:[])]){
  const name=familyDevTarget[role],service=c.services[role];
  assert(service?.name===name&&service.identity===name+'@'+familyDevTarget.projectId+'.iam.gserviceaccount.com'&&service.secret===name+'-settings','Dedicated DEV family service, identity and settings required');
 }
 assert(Object.entries(c.backends).every(([role,name])=>name==='jems-dev-family-'+role),'Dedicated family backends required');
}
export function hostingPlan(c){
 const privateDev=isPersistentFamilyDev(c);
 exact(c,['environment','project','projectNumber','region','hub','preview',...(privateDev?['syntheticFamilyId','iapBackendIds',...(Object.hasOwn(c,'recoveryScheduler')?['recoveryScheduler']:[]),...(Object.hasOwn(c,'familyCoach')?['familyCoach']:[])]:['household']),'gatewayImage','previewImage','services','backends',...(!privateDev&&Object.hasOwn(c,'testTrial')?['testTrial']:[])]);
 if(privateDev)checkFamilyDev(c);
 const paid=fundedTrial(c);
 assert(['dev','test'].includes(c.environment)&&projectPattern.test(c.project)&&c.project!=='family-game-factory-jzw'&&/^\d{6,16}$/.test(c.projectNumber)&&c.projectNumber!=='1054529152893','Dedicated nonproduction project and environment required');
 assert(/^[a-z]+-[a-z]+\d$/.test(c.region),'Invalid region');const origins=privateDev?[c.hub,c.preview]:[c.hub,c.preview,c.household];
 assert(origins.every(o=>hostPattern.test(o)&&!o.startsWith('f-'))&&new Set(origins).size===origins.length&&!origins.some(a=>origins.some(b=>a!==b&&a.endsWith('.'+b))),'Independent exact hosts required');
 for(const image of [c.gatewayImage,c.previewImage])assert(image.startsWith(c.region+'-docker.pkg.dev/'+c.project+'/')&&/^[a-z0-9./_-]+@sha256:[a-f0-9]{64}$/.test(image),'Digest-pinned nonproduction image required');
 assert(c.gatewayImage!==c.previewImage,'Gateway and preview images must be distinct');
 const roles=privateDev?['gateway','preview',...(c.familyCoach?.includeGeneration?['callback']:[])]:['gateway','preview','household'];exact(c.services,roles.slice());
 const backendRoles=privateDev?['deny','gateway','preview',...(c.recoveryScheduler?['recovery']:[])]:['deny','gateway','management','preview','household','machine'];exact(c.backends,backendRoles.slice());
 assert(Object.values(c.backends).every(n=>namePattern.test(n))&&new Set(Object.values(c.backends)).size===backendRoles.length,'Distinct existing backends required');
 const workshop=privateDev?'f-'+c.syntheticFamilyId+'.'+c.hub:null;
 const names=new Set(),accounts=new Set(),secrets=new Set(),out={};
 for(const role of roles){
  const funded=paid.length>0&&role==='household';
  const familyGeneration=privateDev&&c.familyCoach?.includeGeneration===true&&role!=='preview';
  const fixtureAdult=c.project==='jems-jzw-nonprod'&&c.environment==='test'&&role==='household'&&!funded;
  const s=c.services[role];exact(s,['name','identity','secret','version']);
  assert(namePattern.test(s.name)&&s.name.includes(c.environment)&&namePattern.test(s.secret)&&typeof s.version==='string'&&/^[1-9]\d*$/.test(s.version)&&s.identity.endsWith('@'+c.project+'.iam.gserviceaccount.com')&&namePattern.test(s.identity.split('@')[0]),'Reviewed service, identity and immutable secret version required');
  names.add(s.name);accounts.add(s.identity);secrets.add(s.secret);
  out[role]={apiVersion:'serving.knative.dev/v1',kind:'Service',metadata:{name:s.name,namespace:c.projectNumber,labels:{'cloud.googleapis.com/location':c.region,'jems-environment':c.environment},annotations:{'run.googleapis.com/ingress':role==='callback'?'all':'internal-and-cloud-load-balancing','run.googleapis.com/default-url-disabled':role==='callback'?'false':'true',...(privateDev&&c.recoveryScheduler&&role==='gateway'?{'run.googleapis.com/custom-audiences':JSON.stringify(['https://'+c.hub])}:{}),...(c.project==='jems-jzw-nonprod'&&c.environment==='test'?{'run.googleapis.com/invoker-iam-disabled':'true'}:{})}},spec:{template:{metadata:{annotations:{'autoscaling.knative.dev/minScale':'0','autoscaling.knative.dev/maxScale':'1'}},spec:{
   serviceAccountName:s.identity,containerConcurrency:20,timeoutSeconds:60,containers:[{image:role==='preview'?c.previewImage:c.gatewayImage,ports:[{containerPort:8080}],resources:{limits:{cpu:'1',memory:'1Gi'}},
    env:[{name:'FACTORY_PRIVATE_CONFIG',value:'/var/run/jems/config.json'},...(familyGeneration?[]:[{name:'FACTORY_ACTIONS_APPROVED',value:String(funded)}]),{name:'FACTORY_PREMIUM_BUILDER_APPROVED',value:String(funded)},
      ...(privateDev?Object.entries(familyDevEnvironment(c,role)).map(([name,value])=>({name,value})):[]),
      ...(c.environment==='test' && role!=='preview' ? [{name:'JEMS_TEST_PROJECT_NUMBER',value:c.projectNumber}] : []),...(fixtureAdult?['FACTORY_ADULT_PILOT_MODE','FACTORY_ADULT_PILOT_OWNER_APPROVED','FACTORY_ADULT_PILOT_PROFILE_ACCESS_VERIFIED'].map(name=>({name,value:'true'})):[]),...(funded?paid:[])],
    volumeMounts:[{name:'config',mountPath:'/var/run/jems'},...(familyGeneration?[{name:'worker-key',mountPath:'/var/secrets/family-worker'}]:[])]}],volumes:[{name:'config',secret:{secretName:s.secret,items:[{key:s.version,path:'config.json'}]}},...(familyGeneration?[{name:'worker-key',secret:{secretName:'jems-dev-family-worker-installation-key',items:[{key:c.familyCoach.workerKeyVersion,path:'private-key'}]}}]:[])]}}}};
 }
 assert(names.size===roles.length&&accounts.size===roles.length&&secrets.size===roles.length,'Services may not share identities, configurations or names');
 const backend=role=>'https://www.googleapis.com/compute/v1/projects/'+c.project+'/global/backendServices/'+c.backends[role];
 if(privateDev){
  out.urlMap={kind:'compute#urlMap',name:'jems-dev-family-origins',defaultService:backend('deny'),
   hostRules:[...(c.recoveryScheduler?[{hosts:[c.hub],pathMatcher:'recovery-hub'},{hosts:[workshop],pathMatcher:'authorized-workshop'}]:[{hosts:[c.hub,workshop],pathMatcher:'authorized-workshop'}]),{hosts:[c.preview],pathMatcher:'authorized-preview'}],
   pathMatchers:[...(c.recoveryScheduler?[{name:'recovery-hub',defaultService:backend('gateway'),pathRules:[{paths:['/v1/internal/dispatch'],service:backend('recovery')}]}]:[]),{name:'authorized-workshop',defaultService:backend('gateway')},{name:'authorized-preview',defaultService:backend('preview')}]};
  return out;
 }
 out.urlMap={kind:'compute#urlMap',name:'jems-'+c.environment+'-private-origins',defaultService:backend('deny'),hostRules:[
  {hosts:[c.hub],pathMatcher:'public-hub'},{hosts:['*.'+c.hub],pathMatcher:'workshops'},{hosts:[c.preview],pathMatcher:'preview'},{hosts:[c.household],pathMatcher:'household'}],
  pathMatchers:[{name:'public-hub',defaultService:backend('gateway'),pathRules:[{paths:['/manage','/manage/*'],service:backend('management')}]},
   {name:'workshops',defaultService:backend('gateway')},{name:'preview',defaultService:backend('preview')},
   {name:'household',defaultService:backend('household'),pathRules:[{paths:['/v1/worker/jobs/*','/v1/internal/dispatch'],service:backend('machine')}]}]};
 return out;
}
async function main(){
 const [config,output,...extra]=process.argv.slice(2);if(!config||!output||extra.length)throw Error('Supply one reviewed JSON configuration and an empty output directory.');
 const plan=hostingPlan(JSON.parse(await readFile(config,'utf8')));await mkdir(output,{recursive:true});if((await readdir(output)).length)throw Error('Choose an empty output directory.');
 for(const [name,value] of Object.entries(plan))await writeFile(output+'/'+name+'.json',JSON.stringify(value,null,2)+'\n',{flag:'wx'});
 console.log('Prepared private service manifests and a URL map. No resources or traffic were changed.');
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e.message);process.exitCode=1;});
