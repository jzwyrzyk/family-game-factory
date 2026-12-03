import {confirmExit,pendingExit} from '/entry/session-exit.js';
const $=id=>document.getElementById(id);
const status=text=>{$('message').textContent=text;};
const errors={REQUEST_OPERATION_REUSED:'This request changed after an earlier attempt. Check its history before starting another.',REQUEST_VERSION_CONFLICT:'Another review updated this request. Refresh its history before continuing.',REQUEST_LIMIT:'Several requests are already open. Check their progress or contact jems with your reference.',INVALID_REQUEST_CURSOR:'The request list changed. Refresh it to continue.',PARENT_UNLOCK_REQUIRED:'Unlock with your parent passphrase to continue.',STORAGE_CONSENT_REQUIRED:'Review your private copy choices again.',CONTINUITY_DISABLED:'Private copies are not enabled for this workshop.',STORAGE_DOMAIN_DENIED:'This kind of work is not approved for private copies.',INVALID_INVITATION:'This code cannot be used. Ask your operator for a fresh private code.',INVALID_PARENT_ACCESS:'Check your parent passphrase and try again.',PARENT_LOCKED:'Too many attempts. Try again in 15 minutes.',UNAUTHENTICATED:'Connect this device or sign in again.',FAMILY_ACCESS_PAUSED:'Your workshop is awaiting approval or has been paused. Contact your operator.',CURRENT_NOTICE_REQUIRED:'Review the updated family notices before continuing.',PLAY_REQUIRED:'Start a new supervised play session.',RATE_LIMIT:'Please wait a minute before trying again.'};
export async function request(path,data){
 const res=await fetch(path,{method:data===undefined?'GET':'POST',credentials:'same-origin',cache:'no-store',redirect:'error',headers:data===undefined?{}:{'Content-Type':'application/json','X-Factory-Request':'1'},body:data===undefined?undefined:JSON.stringify(data)});
 const result=await res.json();if(!res.ok){const error=Error(errors[result.errorCode]||'This action could not be completed. Check your access or contact the operator.');error.code=result.errorCode;throw error;}
 return result;
}
function act(fn){return async event=>{event?.preventDefault();const btn=event?.submitter??event?.currentTarget;if(btn)btn.disabled=true;
 try{status('');await fn();}catch(e){status(e.message);}finally{if(btn)btn.disabled=false;}};}
function bind(id,fn){
 const el=$(id);if(!el)return;
 el.onsubmit=act(()=>fn(el,new FormData(el)));
 const submit=el.querySelector('[data-await-handler]');if(submit)submit.disabled=false;
}
const here=location.pathname;
// A 303 inherits the old URL fragment. The workshop's opaque history marker
// has no destination on a new guardian entry document. Keep recovery fragments.
const workshopView=/^#jems-view-(?:[0-9]{1,16}|[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12})$/;
if((here==='/acknowledge'||here==='/renew-participation')&&workshopView.test(location.hash)){
 history.replaceState(null,'',location.pathname+location.search);
}
if(here==='/acknowledge'&&location.hash==='#parent-lock-unconfirmed')status('Parent controls closed here. Reconnect to confirm the online lock.');
let exportEpoch=0;
addEventListener('pagehide',()=>{exportEpoch++;});
let policy;
const current=async()=>policy??=await request('/entry/status');
bind('workshop',async(_,v)=>{const {origin}=await request('/entry/workshop',{code:String(v.get('code')).trim()});location.assign(origin+here);});
bind('redeem',async(f,v)=>{const {notice,terms}=await current();const result=await request('/entry/redeem',{invitation:String(v.get('invitation')).trim(),purpose:here==='/recovery'?'recovery':'new-family',passphrase:v.get('passphrase'),guardianAffirmed:v.has('guardianAffirmed'),notice,terms});
 f.reset();f.hidden=true;$('paired').hidden=false;$('paired').querySelector('output').textContent=result.pairingCode;});
bind('device',async(f,v)=>{await request('/v1/sessions/enroll',{invitation:String(v.get('invitation')).trim(),parentPassphrase:v.get('passphrase'),deviceName:'Family device'});f.reset();location.replace('/login');});
bind('renewParticipation',async(f,v)=>{const {notice,terms}=await current();await request('/entry/renew-participation',{adult:v.has('adult'),passphrase:v.get('passphrase'),notice,terms});f.reset();location.replace('/grown-ups');});
bind('ack',async(f,v)=>{const {notice,terms}=await current();await request('/entry/acknowledge',{adult:v.has('adult'),supervise:v.has('supervise'),avoidIdentifying:v.has('avoidIdentifying'),passphrase:v.get('passphrase'),notice,terms});f.reset();location.replace('/play/');});
async function checkLogin(){
 try{
 let s=await current();if(!s.connected){try{await request('/v1/sessions/renew',{});s=policy=await request('/entry/status');}catch{/* Show enrollment choices. */}}
 if(s.connected&&s.status==='suspended'&&s.exportReady){location.replace('/privacy-export');return;}
 if(s.connected&&s.status==='active'){location.replace(s.needsNoticeRenewal?'/renew-participation':s.needsProfile?'/grown-ups':'/acknowledge');return;}
 $('checking').textContent=s.connected?'Your workshop is waiting for operator approval.':'This browser needs a trusted-device invitation.';$('loginChoices').hidden=false;
 }catch{
  $('checking').textContent='Could not check this device. Reconnect and try again.';
  $('loginChoices').hidden=false;
  const retry=document.createElement('button');retry.type='button';retry.textContent='Check this device again';
  retry.onclick=()=>{retry.remove();policy=undefined;void checkLogin();};$('checking').append(' ',retry);retry.focus();
 }
}
const exit=pendingExit()??(location.hash==='#exit-unconfirmed'?'/entry/end':location.hash==='#forget-device-unconfirmed'?'/entry/logout':null);
if(exit&&['/login','/acknowledge'].includes(here)){
 // Refreshing /play/ normally requires a new supervised acknowledgment. Finish
 // a previous exit without creating or renewing another play session.
 if($('ack'))$('ack').hidden=true;
 const hereStatus=$('checking')??$('message');
 hereStatus.textContent='Play closed on this device. Online sign-out is unconfirmed. Reconnect to finish.';
 const retry=document.createElement('button');retry.type='button';retry.textContent=exit==='/entry/logout'?'Confirm forgetting this device':'Check sign-out';
 retry.onclick=async()=>{
  retry.disabled=true;
  try{await confirmExit(exit);location.replace('/login');}
  catch{hereStatus.firstChild.textContent='Online sign-out is unconfirmed. Reconnect and try again. ';retry.disabled=false;retry.focus();}
 };hereStatus.append(' ',retry);
}else if($('checking'))void checkLogin();
let storageChoices;
const copyLabels={profiles:'Explorer settings',games:'Games and saved versions',creative:'Coding and creative projects',learning:'Learning history',artwork:'Original artwork',conversation:'Conversations and notebooks',rewards:'Rewards and Gem Pals',notifications:'Notifications',backups:'Complete recovery copies (requires all included categories)'};
function choices(region,rows,selected){
 const fieldset=$(region);for(const child of [...fieldset.children])if(child.tagName!=='LEGEND')child.remove();
 for(const [key,label] of rows){const wrap=document.createElement('label');wrap.className='check';const input=document.createElement('input');input.type='checkbox';input.name=key;input.checked=selected.includes(key);wrap.append(input,document.createTextNode(label));fieldset.append(wrap);}
}
async function showStorage(){
 storageChoices=await request('/entry/storage-consent');const c=storageChoices;
 $('storageState').textContent=c.enabled?(c.available.length?(c.reviewRequired?'Your earlier copy choices are no longer active. Review the current choices before restarting transfers.':'Choose what may be copied. Every unchecked category stays local.'):'Your operator has not approved private copies for this family.'):'Private copies are not enabled. Work stays on this device.';
 $('storageConsent').hidden=!c.enabled||!c.available.length;$('withdrawStorage').hidden=!c.withdrawable;
 const selected=c.selected?.notice===c.notice&&!c.selected?.revokedAt?c.selected:{profiles:[],domains:[]};
 choices('storageProfiles',c.profiles.map((id,i)=>[id,'Explorer '+(i+1)]),selected.profiles);
 choices('storageDomains',c.available.map(id=>[id,copyLabels[id]]),selected.domains);
}
bind('storageConsent',async(_,values)=>{
 await request('/entry/storage-consent',{notice:storageChoices.notice,profiles:storageChoices.profiles.filter(id=>values.has(id)),domains:storageChoices.available.filter(id=>values.has(id)),acknowledged:values.has('acknowledged')});await showStorage();status('Your private copy choices are saved.');
});
if($('withdrawStorage'))$('withdrawStorage').onclick=act(async()=>{await request('/entry/storage-consent',{notice:storageChoices.notice,profiles:[],domains:[],acknowledged:true});await showStorage();status('Private transfers have stopped. Existing copies remain available through the privacy request process.');});
async function showControls(){
 const [devices,privacy,profiles]=await Promise.all([request('/v1/devices'),request('/v1/devices/privacy'),request('/entry/profiles')]);
 await showStorage();
 $('privacyState').textContent='Processing consent: '+privacy.status+'.';$('profiles').textContent=profiles.ids.length+' explorer profiles.';
 const region=$('devices');region.replaceChildren();for(const d of devices.devices){const p=document.createElement('p');p.append(d.name+' ');const btn=document.createElement('button');btn.textContent='Revoke device';btn.onclick=act(async()=>{if(confirm('Revoke this trusted device?')){await request('/v1/devices/revoke',{deviceId:d.id});location.replace('/login');}});p.append(btn);region.append(p);}
}
bind('parentUnlock',async(f,v)=>{await request('/v1/devices/unlock',{parentPassphrase:v.get('passphrase')});f.reset();await showControls();$('familyControls').hidden=false;});
bind('exportUnlock',async(f,v)=>{await request('/entry/privacy-export-unlock',{parentPassphrase:v.get('passphrase')});f.reset();$('familyControls').hidden=false;});
if($('addProfile'))$('addProfile').onclick=act(async()=>{await request('/entry/profiles',{});await showControls();});
if($('inviteDevice'))$('inviteDevice').onclick=act(async()=>{$('deviceCode').textContent=(await request('/v1/devices/invite',{})).invitation;});
if($('withdraw'))$('withdraw').onclick=act(async()=>{if(confirm('Withdraw remote processing consent for this family?')){await request('/v1/devices/privacy/revoke',{});await showControls();}});
bind('privacyChoice',async(_,v)=>{const {notice}=await current();await request('/v1/devices/privacy',{noticeVersion:notice,guardianAffirmed:v.has('guardianAffirmed'),providerAcknowledged:v.has('providerAcknowledged'),scopes:Object.fromEntries(['generation','conversation','remoteSpeech'].map(k=>[k,v.has(k)]))});await showControls();});
addEventListener('pagehide',()=>{for(const f of document.forms)f.reset();for(const out of document.querySelectorAll('output'))out.textContent='';if($('familyControls'))$('familyControls').hidden=true;});
addEventListener('pageshow',e=>{if(e.persisted)location.reload();});

if($('familyExport'))$('familyExport').onclick=act(async()=>{
 const at=exportEpoch;
 status('Preparing your approved copy. Keep this page open.');
 const {prepareFamilyExport,saveDownload}=await import('/entry/parent-data.js');
 const data=await prepareFamilyExport();
 // Recheck the purpose-limited release after local capture, including expiry/revocation.
 await request('/entry/export',{});
 if(at!==exportEpoch)return;
 saveDownload('jems-private-family-export.json',JSON.stringify(data,null,2),'application/json');
 status(data.deviceExportIncomplete?'Server records were downloaded. This browser needs separate recovery; keep this device and contact jems.':'Download requested. The readable index explains which records are included. Keep this copy private.');
});

if($('copyOperatorContact'))$('copyOperatorContact').onclick=act(async()=>{
 const email=$('copyOperatorContact').dataset.email;
 try{await navigator.clipboard.writeText(email);status('Email address copied.');}
 catch{status('Select and copy the email address shown above.');}
});
