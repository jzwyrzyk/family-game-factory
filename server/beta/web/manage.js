import {request} from '/entry.js';
const root=document.getElementById('console'),msg=document.getElementById('message');
const labels={games:'Approved local games',learning:'Math and English',coding:'Coding studio',problemSolving:'Problem solving',conversation:'AI conversation coaching',generation:'AI game generation and revision',remoteSpeech:'Remote speech',artwork:'Reviewed adult artwork',adultImport:'Adult game importing',adultPrivate:'Adult Private development'};
const operatorErrors={REQUEST_VERSION_CONFLICT:'This request changed or was already closed. Reload the family and review its latest status before saving.',REQUEST_PENDING:'An existing controlled case must be handled before this request can be linked or a new case started.',VERIFICATION_REQUIRED:'Verify the exact scope and external receipt. A completed whole-family response also requires its linked execution case to be completed.',RECEIPT_REUSED:'This private verification reference has already been used. Check the evidence and record a distinct reference for this response.',INVALID_REQUEST_CURSOR:'This request page could not be loaded. Reload the family to see the current queue.',REQUEST_OPERATION_REUSED:'This submission reference was already used for a different request. Reload and review the saved request.',REQUEST_LIMIT:'This family has reached the current request limit. Review its existing requests before creating another.',DELETION_PENDING:'Whole-family deletion is awaiting verification. Only request review and the controlled deletion confirmation are available.',ADMIN_REQUIRED:'Operator authentication or passphrase confirmation is required. Check your access and try again.'};
const operatorError=error=>operatorErrors[error?.code]||error?.message||'The action could not be completed. Check your operator access and try again.';
Object.assign(operatorErrors,{COMMAND_VERSION_CONFLICT:'This family or platform state changed since you reviewed it. Refresh and review the current values before making a new change.',COMMAND_ID_REUSED:'This command ID belongs to a different action. Check its recorded result; do not repeat it with different details.',COMMAND_CANCELLED:'This uncommitted command was cancelled safely. Refresh before starting a new action.',COMMAND_IDENTITY_REQUIRED:'Reload Operations to obtain a current reviewed command version.',RATE_LIMIT:'Too many operator confirmations. Wait a minute, then check the existing command result.'});
function el(tag,txt){const e=document.createElement(tag);if(tag==='form'){e.method='post';e.addEventListener('submit',event=>event.preventDefault());}if(txt!==undefined)e.textContent=txt;return e;}
function field(form,label,type='text',value=''){const wrap=el('label',label),input=el('input');input.type=type;if(type==='checkbox'){wrap.className='check';input.checked=value===true;}else{input.value=value;input.required=true;}wrap.append(input);form.append(wrap);return input;}
function card(title){const section=el('section');section.className='ops';section.dataset.opsSection=renderGroup;section.hidden=renderGroup!==currentSection;section.append(el('h2',title));root.append(section);return section;}
let selected='',refreshEpoch=0,pendingPayload=null,currentSection='overview',renderGroup='overview';
const versions=new Map(),familyLabels=new Map(),pendingKey='jems.operator.pending.v1';
let pending=null;
try{const saved=JSON.parse(sessionStorage.getItem(pendingKey)||'null');if(saved&&/^[a-f0-9-]{36}$/.test(saved.commandId)&&typeof saved.action==='string'&&typeof saved.target==='string')pending={commandId:saved.commandId,action:saved.action,target:saved.target};}catch{/* Storage unavailable: retain this tab's in-memory command only. */}
function rememberPending(command){pending={commandId:command.commandId,action:command.action,target:command.target};try{sessionStorage.setItem(pendingKey,JSON.stringify(pending));}catch{/* No secret parameters are persisted. */}}
function clearPending(){pending=null;pendingPayload=null;try{sessionStorage.removeItem(pendingKey);}catch{}}
function errorFor(code){return Object.assign(Error(operatorErrors[code]||'The recorded action was refused. Review its state and request details.'),{code});}
async function showResult(result){
 clearPending();if(result.familyId)selected=result.familyId;
 if(result.familyId||result.invitation||result.invitationUnavailable)currentSection='families';
 await refresh();
 if(result.status==='refused'){msg.textContent=operatorError(errorFor(result.errorCode));return;}
 if(result.invitation){
  const c=card('Private invitation');c.append(el('p','Send this workshop address and code separately through your approved private contact. The code is shown once.'),el('p',result.origin),el('output',result.invitation),el('p','Purpose: '+result.purpose+' · Expires '+new Date(result.expiresAt).toLocaleString()));c.scrollIntoView();
 }else msg.textContent=result.invitationUnavailable?'Invitation issuance committed. Its secret is not stored in the command receipt. Check the family state and deliberately replace the invitation if the original code was not received.':result.replayed?'The previously committed result was found. No action was repeated.':'Change saved.';
}
function openCommandDialog(dialog,heading) {
 const trigger=document.activeElement;
 dialog.setAttribute('aria-label',heading.textContent);
 document.body.append(dialog);
 dialog.addEventListener('close',()=>{
  dialog.remove();
  if(trigger instanceof HTMLElement&&trigger.isConnected)trigger.focus();
 },{once:true});
 dialog.showModal();
}
function pendingDialog(){
 if(!pending)return;
 const command={...pending},dialog=el('dialog'),form=el('form'),heading=el('h2','Resolve the previous command');dialog.append(form);
 form.append(heading,el('p',command.action+' · '+(familyLabels.get(command.target)||command.target)),el('p','A missing response does not mean the change failed. Check its receipt before starting another command.'));
 const password=field(form,'Operator passphrase','password');password.autocomplete='current-password';
 const status=el('p');status.setAttribute('role','status');form.append(status);
 const resolve=async(cancel=false)=>{
  if(!form.reportValidity())return;
  const result=await request('/manage/command',{commandId:command.commandId,passphrase:password.value,...(cancel?{cancelIfMissing:true,action:command.action,target:command.target}:{})});
  if(result.status==='not-found'){status.textContent='No committed receipt was found yet. The original may still be running. You may retry the exact in-memory command or atomically cancel it if it has not committed.';return;}
  password.value='';dialog.close();await showResult(result);
 };
 button(form,'Check command result',()=>resolve(),status);
 if(pendingPayload)button(form,'Retry the same command',async()=>{if(!form.reportValidity())return;const result=await request('/manage/action',{...pendingPayload,passphrase:password.value});password.value='';dialog.close();await showResult(result);},status);
 button(form,'Cancel only if not committed',()=>resolve(true),status);
 form.append(el('p','Cancellation competes atomically with the original. If the action already committed, its result is shown instead.'));
 button(form,'Close',()=>dialog.close());openCommandDialog(dialog,heading);
}
function button(parent,title,fn,feedback=msg){
 const b=el('button',title);b.type='button';
 b.onclick=async()=>{
  const dialog=b.closest('dialog');
  try{
   // A recovery link inside the page status remains the return target on Escape.
   if(!feedback.contains(b))feedback.textContent='';
   const work=fn();
   if(work&&typeof work.then==='function'){b.disabled=true;await work;}
  }catch(error){
   const destination=feedback.isConnected&&(!dialog||dialog.open)?feedback:msg;
   destination.textContent=operatorError(error);
   if(destination===msg&&pending)button(msg,'Check pending command',pendingDialog);
  }finally{
   b.disabled=false;
   if(dialog?.open&&document.activeElement===document.body)b.focus();
  }
 };
 parent.append(b);return b;
}
function confirmAction(action,target,params,description){
 if(pending){pendingDialog();return;}
 const expectedVersion=versions.get(target);if(!expectedVersion)throw Error('Refresh Operations before making this change.');
 const command={commandId:crypto.randomUUID(),expectedVersion,action,target,confirm:action+' '+target,params};
 const dialog=el('dialog'),form=el('form'),heading=el('h2',description);dialog.append(form);form.append(heading,el('p','Confirm this change for '+(familyLabels.get(target)||target)+'.'),el('p','Exact target: '+target));
 if(action==='policy'||action==='platform')form.append(el('p','Proposed monthly limit: '+displayMoney(params.monthlyCents*10000)+'. Recorded use and outstanding reservations are preserved. An allowance does not approve processing or provider access.'));
 const pw=field(form,'Operator passphrase','password');pw.autocomplete='current-password';const submit=el('button','Confirm change');form.append(submit);
 button(form,'Cancel',()=>dialog.close());openCommandDialog(dialog,heading);
 form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;try{
  rememberPending(command);pendingPayload=command;
  let result;
  try{result=await request('/manage/action',{...command,passphrase:pw.value});}
  catch(error){
   if(['ADMIN_REQUIRED','CONFIRMATION_REQUIRED','COMMAND_IDENTITY_REQUIRED'].includes(error?.code)){clearPending();throw error;}
   result=await request('/manage/command',{commandId:command.commandId,passphrase:pw.value});
   if(result.status==='not-found')throw Error('The command result is not yet known. Use Check pending command; do not start a replacement action.');
  }
  pw.value='';dialog.close();await showResult(result);
 }catch(error){pw.value='';dialog.close();msg.textContent=operatorError(error);if(pending)button(msg,'Check pending command',pendingDialog);}finally{submit.disabled=false;}};
}
const displayMoney=n=>new Intl.NumberFormat(undefined,{style:'currency',currency:'USD',minimumFractionDigits:2,maximumFractionDigits:4}).format(n/1000000);
function dollars(form,caption,micro){const input=field(form,caption,'number',(micro/1000000).toFixed(2));input.min='0';input.step='.01';return ()=>Math.round(Number(input.value)*100);}
const requestLabels={export:'Copy of information',deletion:'Delete information',correction:'Correct information','guardian-change':'Guardian or contact change',support:'Help request',safety:'Content or safety concern'};
const requestStates={received:'Received','in-review':'In review','awaiting-parent':'Waiting for the parent',ready:'Approved export available',closed:'Closed'};
const requestOutcomes={fulfilled:'Verified scoped response completed','not-completed':'Not fully completed',cancelled:'Cancelled without fulfillment'};
const coverageLabels={localDevices:'Local devices and downloaded copies',serverRecords:'Jems server records',privateCopies:'Private cloud copies',providers:'Service providers',backups:'Backups and restored copies',queuedWork:'Queued or running work'};
function choice(parent,label,options,value=''){
 const wrap=el('label',label),select=el('select');
 select.setAttribute('aria-label',label);
 for(const [key,name] of options){const item=el('option',name);item.value=key;select.append(item);}select.value=value;wrap.append(select);parent.append(wrap);return select;
}
function paragraph(parent,title,value){if(!value)return;parent.append(el('h4',title),el('p',value));}
function requestReview(container,record,f){
 const article=el('article');article.className='ops';article.dataset.requestId=record.id;container.append(article);
 article.append(el('h3',(requestLabels[record.kind]??record.kind)+' · '+(requestStates[record.status]??record.status)),el('output',record.reference),
  el('p',record.profileId?'One child · '+record.profileId:'Whole family'),el('p','Received '+new Date(record.createdAt).toLocaleString()+' · Topic: '+record.topic));
 paragraph(article,'Message written by the parent',record.message);paragraph(article,'Response for the parent',record.response);
 article.append(el('p',record.nextStep));
 if(record.coverage){const list=el('ul');for(const [key,label] of Object.entries(coverageLabels))list.append(el('li',label+': '+record.coverage[key]));article.append(list);}
 if(record.status==='closed'){article.append(el('p',requestOutcomes[record.outcome]??'Closed'));return;}
 if(record.kind==='deletion'&&record.profileId){article.append(el('p','This request concerns one child. Use the verified child-specific procedure and preserve siblings. A whole-family deletion cannot fulfill this scope. A review entry records your external evidence; it does not run a child erasure.'));}
 if(record.kind==='safety')article.append(el('p','Follow the documented safety response and escalation process. Request only the minimum additional information; do not ask for an entire child transcript or backup.'));
 const details=el('details'),summary=el('summary','Review request and record response');details.append(summary);article.append(details);
 const form=el('form');details.append(form);
 const status=choice(form,'Review state',[['in-review','In review'],['awaiting-parent','Waiting for the parent'],['closed','Close with a recorded outcome']],record.status==='awaiting-parent'?'awaiting-parent':'in-review');
 const outcome=choice(form,'Outcome',[['','Choose an outcome'],...Object.entries(requestOutcomes)]);
 const responseLabel=el('label','Response for the parent'),response=el('textarea');response.rows=4;response.maxLength=1000;response.value=record.response??'';responseLabel.append(response);form.append(responseLabel);
 form.append(el('p','Write the next step and exact scope in plain language. Leave out child names, private conversation excerpts and credentials. This response is visible to the family.'));
 const receipt=field(form,'Private external verification or fulfillment reference','password');receipt.required=false;receipt.autocomplete='off';receipt.minLength=12;receipt.maxLength=120;receipt.pattern='[A-Za-z0-9_\\-]{12,120}';
 form.append(el('p','Use the reference to the documented verification and response held in your approved private records. The app stores a digest, not the underlying evidence.'));
 const scope=el('fieldset');scope.append(el('legend','Reviewed scope'));form.append(scope);const coverage={};
 for(const [key,label] of Object.entries(coverageLabels))coverage[key]=choice(scope,label,[['','Not yet checked'],['verified','Verified in the private evidence'],['not-applicable','Not applicable to this request'],['remaining','Still outstanding']],record.coverage?.[key]??'');
 const choices=[['','Keep any existing case link']];
 const matching=f.request&&record.profileId===null&&f.request.kind===record.kind;
 if(matching)choices.push([f.request.id,`${f.request.kind} · ${f.request.state} · ${f.request.id}`]);
 const link=choice(form,'Existing controlled family case',choices,matching&&record.fulfillmentRequestId===f.request.id?f.request.id:'');
 if(record.fulfillmentRequestId)form.append(el('p','Linked execution case: '+record.fulfillmentRequestId));
 if(record.profileId!==null||!['export','deletion'].includes(record.kind))link.disabled=true;
 if(record.profileId===null&&['export','deletion'].includes(record.kind)){
  form.append(el('p','Use the existing controlled export or deletion action, then link its exact case here. Approval and execution stay separate from this review. Whole-family deletion removes this request history; deliver the final verified receipt through the established outside-account contact.'));
  const canStart=!f.request||f.request.state==='completed'||f.request.kind==='export'&&f.request.approvedAt&&f.request.approvedAt+86400000<=Date.now();
  if(canStart)button(form,record.kind==='export'?'Start controlled family export':'Start controlled whole-family deletion',()=>confirmAction('request-'+record.kind,f.id,{},record.kind==='export'?'Start the controlled export case; link it after review':'Suspend family access and begin a whole-family deletion case'));
 }
 const updateRequired=()=>{const closed=status.value==='closed';outcome.disabled=!closed;outcome.required=closed;receipt.required=closed&&outcome.value!=='cancelled';response.required=closed&&outcome.value!=='cancelled';};
 status.onchange=updateRequired;outcome.onchange=updateRequired;updateRequired();
 button(form,'Save review and response',()=>{
  if(!form.reportValidity())return;
  const selectedCoverage=Object.fromEntries(Object.entries(coverage).map(([key,select])=>[key,select.value]));
  const values=Object.values(selectedCoverage),hasCoverage=values.some(Boolean);
  if(hasCoverage&&values.some(value=>!value))throw Error('Choose an evidence status for every scope, or leave all scope fields unselected.');
  const closed=status.value==='closed',result=closed?outcome.value:null;
  if(result==='cancelled'&&hasCoverage)throw Error('A cancelled request does not record fulfillment coverage. Clear the scope fields or choose Not fully completed.');
  if(result==='fulfilled'&&['export','deletion','correction'].includes(record.kind)&&(!hasCoverage||values.includes('remaining')))throw Error('Verify all applicable scope before recording a completed response. Use Not fully completed while anything is outstanding.');
  return confirmAction('review-request',f.id,{requestId:record.id,expectedVersion:record.version,status:status.value,outcome:result,
   receipt:closed&&result!=='cancelled'?receipt.value:null,response:response.value,coverage:hasCoverage?selectedCoverage:null,fulfillmentRequestId:link.value||null},'Save the reviewed request and parent response');
 });
}
function requestsQueue(f){
 renderGroup='requests';
 const section=card('Family help and privacy requests');section.id='parentRequestQueue';
 section.append(el('p','These are messages a parent deliberately submitted. No child artwork, recording or transcript is attached automatically. Intake is an acknowledgment, not fulfillment.'));
 if(f.request?.kind==='deletion'&&f.request.state==='completed')section.append(el('p','This family’s private request history was erased. Deliver the final verified receipt through the established outside-account contact.'),el('p','Execution case: '+f.request.id+(f.request.parentRequestId?' · Parent reference: JEMS-'+f.request.parentRequestId.toUpperCase():'')));
 const list=el('div');section.append(list);
 for(const record of f.requests??[])requestReview(list,record,f);
 if(!f.requests?.length)list.append(el('p','No retained requests in this page.'));
 let after=f.next;
 const older=button(section,'Load older requests',async()=>{
  const page=await request('/manage/requests-page',{familyId:f.id,after});
  if(selected!==f.id||!section.isConnected)return;
  for(const record of page.requests)requestReview(list,record,f);after=page.next;older.hidden=!after;
 });older.hidden=!after;
 renderGroup='families';
}
function showSections(){
 for(const section of root.querySelectorAll('[data-ops-section]'))section.hidden=section.dataset.opsSection!==currentSection;
 for(const link of root.querySelectorAll('[data-ops-destination]')){if(link.dataset.opsDestination===currentSection)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current');}
}
function navigation(){
 const nav=el('nav');nav.className='ops-navigation';nav.setAttribute('aria-label','Operations sections');
 for(const [id,title] of [['overview','Overview'],['families','Families'],['usage','Usage and costs'],['saved','Saved work'],['requests','Requests'],['access','Service and access']]){const a=el('a',title);a.href='#ops-'+id;a.dataset.opsDestination=id;a.onclick=event=>{event.preventDefault();currentSection=id;showSections();};nav.append(a);}root.append(nav);
 root.append(el('p',selected?'Selected family: '+(familyLabels.get(selected)||selected)+'. Change it in Families.':'Choose a family in Families for its controls, costs and requests.'));
}
const when=value=>value===null||value===undefined?'Not observed':new Date(value).toLocaleString();
function dataTable(parent,headers,rows){const table=el('table'),thead=el('thead'),head=el('tr');for(const title of headers){const th=el('th',title);th.scope='col';head.append(th);}thead.append(head);table.append(thead);const body=el('tbody');for(const values of rows){const row=el('tr');for(const value of values)row.append(el('td',String(value)));body.append(row);}table.append(body);const scroll=el('div');scroll.className='ops-table';scroll.append(table);parent.append(scroll);return table;}
function overviewCards(data){
 renderGroup='overview';
 const section=card('Operations overview');section.id='ops-overview';
 if(pending){section.append(el('p','A previous command needs a recorded outcome before another change.'));button(section,'Check pending command',pendingDialog);}
 if(!data){button(section,'Refresh operational summaries',()=>refresh().catch(refreshFailed));section.append(el('p','Operational summaries are unavailable. Family controls retain their own authorization; no missing metric is treated as zero.'));for(const [group,title] of [['usage','Usage and costs unavailable'],['saved','Saved-work summaries unavailable'],['requests','Request summary unavailable']]){renderGroup=group;const unavailable=card(title);button(unavailable,'Refresh this summary',()=>refresh().catch(refreshFailed));unavailable.append(el('p','Refresh to read the authoritative snapshot. No missing count is treated as zero.'));if(group==='usage')unavailable.append(el('h3','Billing not enabled'),el('p','No billing ledger is connected.'));}return;}
 section.append(el('p','Private family beta · '+data.environment+' · Read '+when(data.asOf)),el('p',data.capacity.records+' of '+data.capacity.limit+' family identity records. Public enrollment is not enabled. Retired identities are not reused.'));
 const list=el('dl');list.className='ops-counts';
 for(const [label,value] of [['Verified guardian records',data.accounts.verified],['Awaiting independent verification',data.accounts.pendingVerification],['Invitation needs attention',data.accounts.awaitingInvitation],['Awaiting redemption',data.accounts.awaitingRedemption],['Suspended families',data.accounts.suspended]]){list.append(el('dt',label),el('dd',String(value)));}section.append(list);
 const attention=data.families.filter(f=>f.status==='pending'||f.status==='invited'||f.pendingCase&&f.pendingCase.state!=='completed'||(f.openRequests??0)>0);
 section.append(el('h3','Needs attention'));
 if(!attention.length)section.append(el('p','No pending onboarding or case state was observed in this snapshot. This is not a guarantee of service health.'));
 for(const family of attention){const item=el('div');item.className='ops-attention';item.append(el('strong',family.contactRef),el('p',family.nextStep));button(item,'Open '+family.contactRef,async()=>{selected=family.id;currentSection='families';await refresh();document.getElementById('ops-family-detail')?.scrollIntoView();});section.append(item);}
 renderGroup='usage';
 const usage=card('Usage and outcomes');usage.id='ops-usage';
 usage.append(el('p',data.month+' UTC · Recorded use '+displayMoney(data.usage.used)+' · Reservations '+displayMoney(data.usage.reserved)+' · Remaining monthly capacity '+displayMoney(data.usage.remaining)),el('p',data.usage.basis+'. These are allowance-accounting amounts, not reconciled provider invoices or customer sales.'));
 const outcomes=data.outcomes;usage.append(el('h3','Retained server build states'),el('p',outcomes.familiesObserved+' of '+outcomes.familiesTotal+' family records have a committed operations projection. Missing projections are unknown.'));
 if(outcomes.state==='observed')dataTable(usage,['State','Observed retained jobs'],Object.entries(outcomes.retainedJobs));else usage.append(el('p','Build outcomes are not yet observed.'));
 usage.append(el('p',outcomes.basis),el('p',data.productActivity.reason));
 const billing=el('section');billing.className='ops-notice';billing.append(el('h3','Billing not enabled'),el('p',data.billing.reason));usage.append(billing);
 renderGroup='saved';const copies=card('Saved work and recovery');copies.id='ops-copies';
 copies.append(el('p','Family-level receipt counts only. A copied original and an independently tested service restore are different facts. No artwork gallery or restore bypass is provided.'));
 dataTable(copies,['Family','Copy state','Observed originals','Last verified copy','Independent restore'],data.families.map(f=>[f.contactRef,f.artwork.state,f.artwork.originals??'Unknown',when(f.artwork.lastVerifiedAt),f.artwork.recovery.state==='verified'?when(f.artwork.recovery.lastVerifiedAt):'Not observed']));
 renderGroup='requests';const requests=card('Requests needing review');requests.id='ops-requests';
 requests.append(el('p','Open counts come from the committed request desk. Select a family to review the exact parent-authored case. No universal legal deadline or staffed response is implied.'));
 dataTable(requests,['Family','Open parent requests','Controlled privacy case'],data.families.map(f=>[f.contactRef,f.openRequests??'Unknown',f.pendingCase?f.pendingCase.kind+' · '+f.pendingCase.state:'None recorded']));
}
function accessCard(data,audit){
 renderGroup='access';
 const section=card('Service, access and audit');section.id='ops-access';
 section.append(el('p','One configured operator identity. Signed IAP and the separate operator verifier protect this console. Delegated roles, impersonation and child-content browsing are not enabled.'),el('p','MFA, effective ingress policy, live provider availability and independent restoration require deployed acceptance. They are not marked healthy by this source configuration.'));
 if(data)section.append(el('p',data.service.reason));
 section.append(el('h3','Recent control outcomes'));
 if(!audit)section.append(el('p','Audit view unavailable. This does not mean no changes occurred.'));
 else{section.append(el('p',audit.coverage));dataTable(section,['Time','Action','Target','Outcome'],audit.entries.map(row=>[when(row.at),row.action,row.target??'Operator sign-in',row.status+(row.errorCode?' · '+row.errorCode:'')]));if(audit.more)section.append(el('p','Showing the newest '+audit.limit+' indexed records. Older retained audit requires the approved operations process.'));}
}
function refreshFailed(error){
 // Do not leave a stale control surface interactive after access changes.
 root.replaceChildren();msg.textContent=operatorError(error);
 button(root,'Check operator access again',()=>refresh().catch(refreshFailed));
}
async function refresh(){
 const epoch=++refreshEpoch,chosen=selected;
 const [stateResult,metricsResult,auditResult]=await Promise.allSettled([request('/manage/state'),request('/manage/overview'),request('/manage/audit')]);
 if(epoch!==refreshEpoch)return;if(stateResult.status!=='fulfilled')throw stateResult.reason;
 const overview=stateResult.value,metrics=metricsResult.status==='fulfilled'?metricsResult.value:null,audit=auditResult.status==='fulfilled'?auditResult.value:null;
 versions.clear();versions.set('platform',overview.version);versions.set('new',overview.createVersion);familyLabels.clear();for(const family of overview.families)familyLabels.set(family.id,family.contactRef);
 root.replaceChildren();document.title='Jems Operations';document.querySelector('main h1').textContent='Jems Operations';root.closest('main').classList.add('operations');navigation();overviewCards(metrics);accessCard(metrics,audit);
 const platform=card('Platform controls');
 platform.append(el('p','Private Family Beta · '+(overview.policy.participation?'Family access on':'Family access paused')));
 platform.append(el('p','Global use: '+displayMoney(overview.globalUsage.used)+' · Reserved: '+displayMoney(overview.globalUsage.reserved)+' · Household budget '+(overview.householdMapped?'linked':'awaiting explicit mapping')));
 const form=el('form');platform.append(form);const invites=field(form,'Allow new invitations','checkbox',overview.policy.invitations),access=field(form,'Allow external family participation','checkbox',overview.policy.participation),stop=field(form,'Stop all beta AI spending','checkbox',overview.policy.stop),globalLimit=dollars(form,'Global monthly limit (USD)',overview.policy.monthlyLimit);
 button(form,'Save platform controls',()=>confirmAction('platform','platform',{invitations:invites.checked,participation:access.checked,stop:stop.checked,monthlyCents:globalLimit()},'Update platform controls'));
 platform.append(el('h3','Provider readiness'),el('p',overview.evidence.length?overview.evidence.map(e=>e.scope+' · '+e.provider+' · '+(e.current?'evidence current':'review expired')).join(', '):'No provider evidence is configured. Remote child processing is closed.'));
 if(overview.runtime){const r=overview.runtime;platform.append(el('p','Configured per-game ceiling '+displayMoney(r.jobCeilingMicroUsd)+'. Generation dispatch '+(r.generationDispatch?'configured':'closed')+'. Coaching connection '+(r.coachBridge?'configured':'closed')+'. Speech connection '+(r.speechBridge?'configured':'closed')+'. Live provider acceptance is recorded separately.'));}
 platform.append(el('p','Before invitations open, verify private hosting, operator contact, trusted-device recovery, privacy notices and DEV/TEST acceptance in the activation checklist.'));
 renderGroup='families';const families=card('Families');families.id='ops-families';const filter=field(families,'Find a family by private contact reference','search');filter.required=false;
 const select=el('select');select.setAttribute('aria-label','Choose a family');const first=el('option','Choose a family');first.value='';select.append(first);
 for(const f of overview.families){const opt=el('option',f.contactRef+' · '+f.status);opt.value=f.id;select.append(opt);}families.append(select);select.value=selected;select.onchange=()=>{selected=select.value;refresh().catch(refreshFailed);};
 filter.oninput=()=>{const term=filter.value.trim().toLowerCase();for(const option of select.options)option.hidden=!!option.value&&!option.textContent.toLowerCase().includes(term);};
 const create=el('form');families.append(create);const ref=field(create,'New family’s private contact reference');ref.pattern='[-A-Za-z0-9_]{3,48}';ref.placeholder='e.g. workshop-04';
 button(create,'Create family',()=>{if(create.reportValidity())return confirmAction('create','new',{contactRef:ref.value},'Create this family');});
 showSections();if(!chosen)return;const id=chosen,f=await request('/manage/family/'+id);if(epoch!==refreshEpoch||selected!==id)return;versions.set(id,f.version);const account=card(f.contactRef);account.id='ops-family-detail';
 account.append(el('p','Status: '+f.status),el('p','Workshop: '+f.origin),el('p','Guardian participation: '+(f.verifiedAt?'verified '+new Date(f.verifiedAt).toLocaleDateString():'awaiting verification')));
 const summary=metrics?.families.find(family=>family.id===id);if(summary)account.append(el('p',summary.nextStep),el('p','Invitation: '+summary.invitation+' · Family facts read '+when(f.asOf)));
 requestsQueue(f);
 if(f.request?.kind==='deletion'){
  const privacy=card(f.request.state==='completed'?'Deletion completed':'Deletion in progress');
  privacy.append(el('p','Access stays closed while this verified deletion case is handled. Family recovery and feature changes are unavailable.'),el('p','Case: '+f.request.id+' · '+f.request.state));
  if(f.request.state==='requested'){
   const ref=field(privacy,'Independent privacy-request verification reference','password');
   button(privacy,'Confirm irreversible deletion',()=>confirmAction('confirm-deletion',id,{requestId:f.request.id,receipt:ref.value},'Confirm irreversible deletion for this request'));
   const pending=f.pending??[];privacy.append(el('p',pending.length?'Outstanding reservations must settle before confirmation.':'No outstanding reservations.'));
  }
  return;
 }
 if(f.status==='invited')button(account,'Issue or replace invitation',()=>confirmAction('invite',id,{},'Issue private invitation'));
 if(f.invitation&&!f.invitation.used&&!f.invitation.revoked)button(account,'Revoke current invitation',()=>confirmAction('revoke-invite',id,{},'Revoke invitation'));
 if(f.status==='pending'){const pair=field(account,'Code provided by the independently contacted adult','password'),receipt=field(account,'External verification reference','password');button(account,'Confirm guardian participation',()=>confirmAction('verify',id,{pairingCode:pair.value,receipt:receipt.value},'Record independent verification'));}
 if(['pending','active','suspended'].includes(f.status))button(account,'Start credential recovery',()=>confirmAction('recover',id,{},'Revoke devices and issue a recovery code'));
 if(f.status==='active')button(account,'Suspend access',()=>confirmAction('suspend',id,{},'Suspend family access'));
 if(f.status==='suspended')button(account,'Resume verified family',()=>confirmAction('resume',id,{},'Resume family access'));
 if(f.status!=='revoked')button(account,'Permanently revoke access',()=>confirmAction('revoke',id,{},'Permanently revoke family access'));
 const budget=card('Features and spending'),features={};for(const [key,name] of Object.entries(labels)){features[key]=field(budget,name,'checkbox',f.capabilities[key]);if(['adultPrivate','adultImport'].includes(key))features[key].disabled=true;}
 const cap=dollars(budget,'Family monthly limit (USD)',f.allowance),pause=field(budget,'Pause all remote AI','checkbox',f.paused),gen=field(budget,'Pause generation','checkbox',f.generationPaused);
 button(budget,'Save family policy',()=>confirmAction('policy',id,{capabilities:Object.fromEntries(Object.entries(features).map(([k,v])=>[k,v.checked])),monthlyCents:cap(),paused:pause.checked,generationPaused:gen.checked},'Change features and spending'));
 renderGroup='saved';const copies=card('Private device copies');copies.append(el('p','This permits a separate guardian choice. Enrollment and AI consent do not authorize copying local work.'));
 if(overview.storage?.enabled){const options={};for(const domain of overview.storage.domains)options[domain]=field(copies,domain,'checkbox',f.storageDomains.includes(domain));button(copies,'Save allowed copy categories',()=>confirmAction('storage-domains',id,{domains:Object.entries(options).filter(([,input])=>input.checked).map(([domain])=>domain)},'Change allowed private copy categories'));}else copies.append(el('p','Private copies are disabled by the release configuration.'));
 const reviewed=field(budget,'SHA-256 of independently reviewed non-identifying artwork');button(budget,'Approve exact artwork',()=>confirmAction('approve-art',id,{digest:reviewed.value},'Authorize this reviewed image'));
 renderGroup='usage';const usage=card('Usage and pending reservations'),table=el('table');usage.append(table);const head=el('tr');for(const title of ['Month','Used','Reserved'])head.append(el('th',title));table.append(head);for(const u of f.usage){const row=el('tr');for(const val of [u.month,displayMoney(u.used),displayMoney(u.reserved)])row.append(el('td',val));table.append(row);}
 const pending=f.pending??[];usage.append(el('p',pending.length?'Outstanding work':'No outstanding reservations.'));for(const item of pending)usage.append(el('p',item.kind+' · '+item.stage+' · '+displayMoney(item.microUsd)+' · '+item.reference));
 renderGroup='families';const privacy=card('Privacy and devices');privacy.append(el('p','Consent: '+f.privacy.status+' · '+f.privacy.noticeVersion),el('p','Requested processing: '+Object.keys(f.privacy.scopes).filter(k=>f.privacy.scopes[k]).join(', ')));
 if(f.privacy.status==='pending'){const receipt=field(privacy,'Verification reference for this exact choice','password');button(privacy,'Record verified consent',()=>confirmAction('verify-consent',id,{choiceId:f.privacy.choiceId,receipt:receipt.value},'Verify the requested processing scopes'));}
 button(privacy,'Withdraw processing consent',()=>confirmAction('withdraw',id,{},'Withdraw consent and stop affected work'));
 for(const device of f.devices){const row=el('p',device.name+' · '+(device.revoked?'revoked':'expires '+new Date(device.expiresAt).toLocaleDateString())+' ');privacy.append(row);if(!device.revoked)button(row,'Revoke device',()=>confirmAction('revoke-device',id,{deviceId:device.id},'Revoke this device'));}
 if(f.request)privacy.append(el('p','Privacy request: '+f.request.kind+' · '+f.request.state+' · '+f.request.id));
 if(f.request?.state==='requested'){const ref=field(privacy,'Independent privacy-request verification reference','password');const deletion=f.request.kind==='deletion';
 button(privacy,deletion?'Confirm irreversible deletion':'Release export to guardian',()=>confirmAction(deletion?'confirm-deletion':'release-export',id,{requestId:f.request.id,receipt:ref.value},deletion?'Confirm irreversible deletion for this request':'Release family export for 24 hours'));}
 button(privacy,'Request family export',()=>confirmAction('request-export',id,{},'Start a controlled export'));
 button(privacy,'Request family deletion',()=>confirmAction('request-deletion',id,{},'Suspend access and start controlled deletion'));
}
refresh().catch(refreshFailed);
addEventListener('pagehide',()=>{root.replaceChildren();for(const d of document.querySelectorAll('dialog'))d.remove();});
