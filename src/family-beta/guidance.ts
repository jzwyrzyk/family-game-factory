import {isEarlyGrade,isGrade,type Grade} from '../learning/grades';
const beta=()=>typeof document!=='undefined'&&document.documentElement.dataset.privateBeta==='true';
type Setting={grade:Grade;version:number};
type Guidance={token:string;profileId:string;expiresAt:number};
let requestGeneration=0;
let guidance:Guidance|undefined,timer:ReturnType<typeof setTimeout>|undefined,warningTimer:ReturnType<typeof setTimeout>|undefined;
let sessionExpired=false;
const settings:Record<string,Setting>={};
export function betaProfileSettings(){
 if(!beta())return settings;
 const raw=document.documentElement.dataset.familyProfileSettings;
 if(raw){const value=JSON.parse(raw);for(const [id,entry] of Object.entries(value)){const s=entry as Setting;if(isGrade(s.grade)&&Number.isSafeInteger(s.version)&&s.version>0)settings[id]=s;}delete document.documentElement.dataset.familyProfileSettings;}
 return settings;
}
const owner=()=>String((window as any).FG?.store?.current?.().id??'');
function changed(){window.dispatchEvent(new Event('factory-parent-guidance'));}
function clear(){sessionExpired=!!guidance&&guidance.expiresAt<=Date.now();requestGeneration++;guidance=undefined;clearTimeout(timer);clearTimeout(warningTimer);changed();}
export function hasParentGuidance(id=owner()){if(guidance&&guidance.expiresAt<=Date.now())clear();return beta()&&guidance?.profileId===id;}
export function learnerHeaders(headers:Headers,id:string){
 headers.delete('X-Jems-Learner');headers.delete('X-Jems-Parent-Guidance');
 if(!beta())return;
 headers.set('X-Jems-Learner',id);
 if(hasParentGuidance(id))headers.set('X-Jems-Parent-Guidance',guidance!.token);
}
async function command(path:string,body:unknown){
 const response=await fetch('/entry/'+path,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',signal:AbortSignal.timeout(15000),headers:{'Content-Type':'application/json','X-Factory-Request':'1'},body:JSON.stringify(body)});
 const result=await response.json();if(!response.ok){
 const messages:Record<string,string>={PROFILE_VERSION_CONFLICT:'This learning setting changed on another device. Reload to review it.',PARENT_UNLOCK_REQUIRED:'Unlock Parent Controls before changing this setting.',UNAUTHENTICATED:'Unlock Parent Controls before changing this setting.',EARLY_RELEASE_REQUIRED:'Parent-guided creation is not enabled for this preview.',GUIDED_CREATION_SCOPE_REQUIRED:'A separately verified conversation or generation choice is required before supervised creation.'};
 throw Error(messages[result.errorCode]??'The family setting could not be saved. Try again from Parent Controls.');}
 return result;
}
export async function saveBetaLearningGrade(profileId:string,grade:Grade){
 if(!beta())return;
 const before=betaProfileSettings()[profileId];
 const next=await command('profile-settings',{profileId,grade,expectedVersion:before?.version??0});
 settings[profileId]=next;if(owner()===profileId||guidance?.profileId===profileId)clear();
}
export function installParentGuidance(){
 if(!beta()||document.getElementById('parentGuidance'))return;
 // Parent settings is installed with the local app. The builder connection is
 // created only after remote configuration arrives, so it cannot host a local
 // guardian control that must also work while that request is pending.
 const host=document.getElementById('parentPanel-settings');if(!host)return;
 const panel=document.createElement('section');panel.id='parentGuidance';panel.className='panel';
 panel.innerHTML='<h3>Make together</h3><p>A grown-up can stay with an early learner for a short creation session. This does not grant any optional processing permission.</p><p role="status" id="parentGuidanceStatus"></p><button type="button" class="btn secondary" id="parentGuidanceStart">Start parent-guided creation</button><button type="button" class="btn secondary" id="parentGuidanceEnd">End guided creation</button>';
 host.prepend(panel);
 const together=document.createElement('p');together.id='guidedCreationTogether';together.className='notice';together.setAttribute('role','status');together.textContent='Making together. Stay with your grown-up while creating.';document.getElementById('page-studio')?.prepend(together);
 const status=panel.querySelector<HTMLElement>('#parentGuidanceStatus')!,start=panel.querySelector<HTMLButtonElement>('#parentGuidanceStart')!,end=panel.querySelector<HTMLButtonElement>('#parentGuidanceEnd')!;
 const unconfirmedEnd=new Set<string>();
 const endingRequests=new Set<string>();
 const render=()=>{
  const current=(window as any).FG.store.current(),active=hasParentGuidance(current.id),remaining=active?Math.max(0,guidance!.expiresAt-Date.now()):0;
  panel.hidden=!isEarlyGrade(current.grade);together.hidden=panel.hidden||(!active&&!sessionExpired);start.hidden=active;end.hidden=!active;start.disabled=document.documentElement.dataset.parentGuidance!=='true';
  if(unconfirmedEnd.has(current.id)){
   start.hidden=true;end.hidden=false;end.disabled=endingRequests.has(current.id);
   end.textContent='Retry ending guided creation';
   status.textContent=end.disabled?'Checking that guided creation has ended…':'This tab stopped making together. Reconnect and retry to confirm that the guided session ended online.';
   return;
  }
  end.disabled=false;end.textContent='End guided creation';
  start.textContent=sessionExpired?'Start another guided session':'Start parent-guided creation';
  const ending=active&&remaining<=120000;
  together.textContent=ending?'Making together ends soon. Keep your idea, then ask your grown-up before starting more online work.':active?'Making together. Stay with your grown-up while creating.':'Making together has ended. Your saved idea is still here. Ask your grown-up to start another session.';
  status.textContent=active?(ending?'Less than two minutes remain. A new session needs a grown-up to unlock Parent Controls again. Expiry can stop an unfinished online build; check that build before trying again. ':'Stay together while creating. This session lasts up to 15 minutes. ')+ 'Reloading or switching explorers closes this tab’s access; already submitted work may need separate cancellation.':start.disabled?'Supervised remote creation remains closed in this preview.':sessionExpired?'This guided session ended. Saved local work stays here. Unlock Parent Controls to start another session, and check any unfinished build before sending another request.':'Unlock Parent Controls, then start a session for this explorer. Separately verified processing choices are still required.';
  clearTimeout(warningTimer);if(active&&!ending)warningTimer=setTimeout(render,Math.max(0,remaining-120000));
 };
 start.onclick=async()=>{const profileId=owner(),request=++requestGeneration;start.disabled=true;try{const result=await command('parent-guidance',{profileId,supervise:true});if(request!==requestGeneration||owner()!==profileId)return;if(typeof result.token!=='string'||result.profileId!==profileId||!Number.isSafeInteger(result.expiresAt)||result.expiresAt<=Date.now())throw Error('Guided access could not be verified. Ask your grown-up to try again.');sessionExpired=false;guidance={...result,expiresAt:Math.min(result.expiresAt,Date.now()+15*60000)};clearTimeout(timer);timer=setTimeout(clear,Math.max(0,guidance!.expiresAt-Date.now()));changed();}catch(error){if(request===requestGeneration)status.textContent=(error as Error).message;}finally{if(request===requestGeneration)start.disabled=document.documentElement.dataset.parentGuidance!=='true';}};
 end.onclick=async()=>{
  const profileId=owner();
  if(endingRequests.has(profileId))return;
  unconfirmedEnd.add(profileId);endingRequests.add(profileId);clear();
  try{
   const result=await command('parent-guidance',{profileId,supervise:false});
   if(result?.ended===true)unconfirmedEnd.delete(profileId);
  }catch{/* Keep the explicit retry until the server acknowledges the end. */}
  finally{endingRequests.delete(profileId);render();}
 };
 window.addEventListener('factory-profile-changing',clear);window.addEventListener('pagehide',clear);
 for(const event of ['factory-parent-guidance','factory-profile','factory-learning-settings'])window.addEventListener(event,render);
 render();
}
