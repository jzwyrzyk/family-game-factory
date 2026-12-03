import {rigById} from '../drawing/store';
import {installPageHistory} from '../design-system/interactions/page-history';
import {requireParentAccess} from '../parent/access';
import {closeGameDirections,openGameDirections} from '../learning/early/game-directions';
import {showPracticeRecovery} from '../learning/workspace/practice-recovery';
import {earlyLearningAvailable,selectableGrades, gradeLabel, parseGradeOption, withinGrade, isEarlyGrade} from '../learning/grades';
/* UI orchestration: game/learning engines remain independent. */
import {createIcon,iconMarkup,setIconLabel} from '../brand/icons';
(function(){
'use strict';
const FG=window.FG;
const $=id=>document.getElementById(id);
let activeGame=null,activeGameId=null,arcadeGameItem=null,gameSession=0,learningContext={},checkpointTimer=null,checkpointCount=0;
let practiceOwner='',practiceSubject='math';
function escapeHtml(str){return String(str).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]))}
function page(which){if(!window.dispatchEvent(new Event('factory-before-navigation',{cancelable:true})))return false;closeGameDirections();if(isEarlyGrade(FG.store.current().grade)&&['create','feedback'].includes(which)){
 const handled=!window.dispatchEvent(new CustomEvent('factory-early-handoff',{cancelable:true}));if(handled)return;which='parent';
}FG.learning?.dispose();dismiss();clearInterval(checkpointTimer);checkpointTimer=null;window.dispatchEvent(new CustomEvent('factory-page',{detail:which}));if(which!=='game'&&activeGame){gameSession++;activeGame.unmount();activeGame=null;activeGameId=null}document.querySelectorAll('.page').forEach(p=>p.classList.add('hidden'));$('page-'+which).classList.remove('hidden');document.querySelectorAll('.nav').forEach(n=>{const selected=n.dataset.page===which;n.classList.toggle('active',selected);if(selected)n.setAttribute('aria-current','page');else n.removeAttribute('aria-current')});if(which==='creations')renderFeedback();if(which==='feedback')loadRemix();if(which==='parent')loadParent();window.scrollTo({top:0,behavior:'instant'});
 // A mounted learning activity scrolls its focused question into view.
 if(which==='lab')loadLab();
}
function profiles(){const box=$('profile-choices');box.replaceChildren();FG.store.familyProfiles().forEach(p=>{const b=document.createElement('button');b.type='button';const selected=FG.store.current().id===p.id;b.className='profile-choice'+(selected?' active':'');b.setAttribute('aria-pressed',String(selected));b.textContent=`${p.icon||'⭐'} ${p.name}`;b.addEventListener('click',()=>{if(!FG.store.choose(p.id))return;profiles();window.dispatchEvent(new Event('factory-profile'));if(!$('page-lab').classList.contains('hidden'))loadLab();if(!$('page-parent').classList.contains('hidden'))loadParent();if(!$('page-feedback').classList.contains('hidden'))loadRemix();if(activeGame)page('home')});box.append(b)});window.dispatchEvent(new Event('factory-profile-choices'));}
function gameOpen(id,options={}){if(!window.dispatchEvent(new Event('factory-before-navigation',{cancelable:true})))return;if(FG.store.loadError){page('parent');return}FG.learning?.dispose();gameSession++;checkpointCount=0;learningContext={gameId:id,versionId:options.stateKey||'original-'+id,projectId:options.projectId||id};const g=FG.games[id];if(!g)return;window.dispatchEvent(new CustomEvent('factory-game',{detail:{live:!!options.onOutcome,game:id,stateKey:options.stateKey||'original-'+id,config:options.config}}));if(activeGame)activeGame.unmount();activeGameId=id;
 arcadeGameItem=options.projectId&&options.stateKey?JSON.stringify([options.projectId,options.stateKey]):options.drawingRigId?JSON.stringify(['drawing',options.drawingRigId]):id;
 page('game');$('game-title').textContent=g.name;$('game-type').textContent=g.type;$('game-instructions').textContent=g.instructions;$('game-control-hint').textContent=g.controls;$('game-status').textContent=FG.store.current().icon+' '+FG.store.current().name+(id==='buckets'?' · '+(!isEarlyGrade(FG.store.current().grade)&&FG.store.current().punish?'Original Challenge: wrong math ends the run':'Practice: hints and recovery'):'');$('stage-overlay').classList.add('hidden');activeGame=new g.build($('game-mount'),{difficulty:FG.store.current().remixes?.[id]||'classic',config:options.config,drawingRigId:options.drawingRigId,stateKey:options.stateKey||'original-'+id,finish:result=>{finish(id,result);options.onOutcome?.(result)}});let modeBox=$('gameMathMode');if(!modeBox){modeBox=document.createElement('div');modeBox.id='gameMathMode';$('page-game').querySelector('.game-bottom').append(modeBox);}FG.learning.modeControl(modeBox,learningContext.projectId);startCheckpointClock();openGameDirections(id,options.config,!!options.onOutcome);}
// Safe event boundaries and active play share one per-child learning budget.
function deepFocus(){let node=document.activeElement;while(node?.shadowRoot?.activeElement)node=node.shadowRoot.activeElement;return node;}
function restorePlayFocus(prior){
 const mount=$('game-mount');if(!mount.isConnected||!mount.getClientRects().length||mount.inert)return;
 if(prior?.isConnected&&prior.getClientRects?.().length&&(mount.contains(prior)||prior.getRootNode?.().host&&mount.contains(prior.getRootNode().host))&&!prior.disabled){prior.focus({preventScroll:true});return;}
 const target=mount.querySelector('canvas,button:not(:disabled)')||Array.from(mount.children).map(child=>child.shadowRoot?.querySelector('canvas,button:not(:disabled)')).find(Boolean);
 if(target){if(target.tagName==='CANVAS'&&target.tabIndex<0)target.tabIndex=0;target.focus({preventScroll:true});}
}
function safeCheckpoint(kind){
 const session=gameSession,profile=FG.store.current(),game=activeGame;
 if(!game||FG.learning.active||document.hidden||!$('stage-overlay').classList.contains('hidden')||!FG.math.canAsk(profile))return false;
 const prior=deepFocus();if(!game.pause?.())return false;
 const token=`${session}:${kind}:${++checkpointCount}`;
 const complete=()=>{if(session!==gameSession||activeGame!==game||FG.store.current()!==profile)return;dismiss();game.resume?.();restorePlayFocus(prior);};
 const open=()=>{
  if(session!==gameSession||activeGame!==game||FG.store.current()!==profile)return;
  const overlay=overlayHtml('<div id="native-learning-activity" class="learning-modal-card"></div>');
  try{if(!FG.learning.checkpoint(overlay.firstElementChild,{...learningContext,opportunity:'mid-play'},complete,{roundId:token,legacyIds:true,onLeave:()=>$('homeBtn').click()}))complete();}
  catch{const box=overlay.firstElementChild;box.replaceChildren();const title=document.createElement('h2'),copy=document.createElement('p'),retry=document.createElement('button');title.textContent='Your game is paused';copy.textContent='A learning activity could not open. Try again, or leave this game and ask a grown-up for help.';retry.className='btn primary';setIconLabel(retry,'retry','Try learning again');retry.onclick=open;box.append(title,copy,retry);retry.focus();}
 };
 open();return true;
}
function startCheckpointClock(){
 let activeSeconds=0;const session=gameSession;
 checkpointTimer=setInterval(()=>{
  if(session!==gameSession||document.hidden||FG.learning.active||!activeGame?.isPlaying?.()||!$('stage-overlay').classList.contains('hidden'))return;
  activeSeconds++;if(activeSeconds>=90&&safeCheckpoint('active-play'))activeSeconds=0;
 },1000);
}
window.addEventListener('factory-game-event',event=>{
 const data=event.detail;if(!data||data.type!=='checkpoint'||data.game!==activeGameId||!activeGame)return;
 safeCheckpoint('game-event');
});
function overlayHtml(html){$('game-mount').inert=true;const el=$('stage-overlay');el.innerHTML=html;el.classList.remove('hidden');return el}
function dismiss(){$('game-mount').inert=false;const el=$('stage-overlay');el.classList.add('hidden');el.replaceChildren()}
function finish(game,result){
 if(activeGameId!==game)return;
 const session=gameSession,p=FG.store.current();
 const el=overlayHtml('<div id="native-learning-activity" class="learning-modal-card"></div>');
 const asked=FG.learning.checkpoint(el.firstElementChild,{...learningContext,opportunity:'round-end'},response=>{
   if(session!==gameSession)return;
   const outcome=activeGameId==='buckets'&&!isEarlyGrade(p.grade)&&p.punish&&p.learningSubject!=='language'&&!response.independent?{...result,won:false,title:'Run complete',description:'Original Challenge: this answer ended the run. Try again when ready.'}:result;
   showResult(outcome,response.independent);
 },{legacyIds:true,challenge:activeGameId==='buckets'&&!isEarlyGrade(p.grade)&&p.punish&&p.learningSubject!=='language',onLeave:()=>$('homeBtn').click()});
 if(!asked)showResult(result,true);
}
function showResult(result,mathFirstTry){if(!activeGame)return;const p=FG.store.current();const penalty=!isEarlyGrade(p.grade)&&!!p.punish&&p.learningSubject!=='language'&&!mathFirstTry&&result.won;const won=!!result.won&&!penalty;FG.store.recordGame(activeGameId,won,result.level);let txt=penalty?'Math challenge missed on the first try. Parent challenge mode means repeating this level.':result.description;
 const el=overlayHtml(`<div class="modal-card"><div class="big-icon" aria-hidden="true">${iconMarkup(won?'check':'star')}</div><div class="eyebrow">${won?'LEVEL CLEARED':'TRY AGAIN'}</div><h2 id="native-result-title" tabindex="-1">${escapeHtml(penalty?'One more try!':result.title)}</h2><p>${escapeHtml(txt||'')}</p><div class="modal-actions"><button class="btn primary" id="resultNext">${iconMarkup(won?'arrow':'retry')} ${won?'Next level':'Retry level'}</button><button class="btn secondary" id="resultHome">${iconMarkup('home')} Arcade</button></div></div>`);
 $('resultNext').addEventListener('click',()=>{dismiss();if(won)activeGame.next();else if(typeof activeGame.retry==='function')activeGame.retry();else activeGame.restart()});$('resultHome').addEventListener('click',()=>page('home'));$('native-result-title').focus();
}
function renderLabSubjectPicker(){
 const subject=practiceSubject;
 for(const [id,value] of [['labSubjectMath','math'],['labSubjectLanguage','language']]){
   const button=$(id);button.setAttribute('aria-pressed',String(subject===value));
   button.hidden=false;
   button.disabled=!!FG.store.loadError;
 }
 $('labAdventureTitle').textContent='Choose what to practice';
 $('labSubjectNote').textContent='';
}
function selectLabSubject(subject){
 if(!['math','language'].includes(subject)||FG.store.loadError||practiceSubject===subject)return;
 // Practice is optional: changing subject interrupts the current attempt;
 // it never submits an empty answer or changes the saved in-game subject.
 if(FG.learning.active&&!FG.learning.optionalPractice)return;
 if(!window.dispatchEvent(new Event('factory-before-navigation',{cancelable:true})))return;
 FG.learning.dispose();practiceSubject=subject;loadLab();
}
function loadLab(){
 if(practiceOwner!==FG.store.current().id){practiceOwner=FG.store.current().id;practiceSubject=FG.learning.subject;}
 renderLabReport();renderLabSubjectPicker();
 if(FG.store.loadError){$('lab-question').textContent=FG.store.loadError;$('lab-controls').replaceChildren();return}
 $('lab-question').replaceChildren();
 const button=document.createElement('button');button.id='lab-next';button.className='btn primary';setIconLabel(button,'play','Start practicing');button.onclick=()=>nextLab();
 $('lab-controls').replaceChildren(button);
 if(practiceSubject==='language'&&FG.learning.hasUnfinishedWriting()){
   const resume=document.createElement('button');resume.type='button';resume.className='btn secondary';
   setIconLabel(resume,'edit','Continue my writing');resume.onclick=()=>nextLab(true);$('lab-controls').append(resume);
 }
}
function renderLabReport(){FG.learning.renderReport($('skill-report'),FG.store.current(),practiceSubject);}
function nextLab(continueWriting=false){
 $('lab-controls').replaceChildren();
 try{
   FG.learning.mount($('lab-question'),{profile:FG.store.current(),practiceSubject,continueWriting,context:{gameId:practiceSubject==='language'?'language-lab':'math-lab',projectId:practiceSubject==='language'?'language-lab':'math-lab',mode:'both',opportunity:'practice'},mode:'both',legacyIds:false,onLeave:()=>$('homeBtn').click(),onSave:renderLabReport,onComplete:()=>{
     renderLabReport();renderLabSubjectPicker();const next=document.createElement('button');next.id='lab-next';next.className='btn primary';setIconLabel(next,'retry','Try another');next.onclick=()=>nextLab();$('lab-controls').replaceChildren(next);next.focus();
   }});renderLabSubjectPicker();
 }catch{
   showPracticeRecovery($('lab-question'),()=>nextLab(continueWriting),()=>$('homeBtn').click(),'Back to Games');
 }
}
function renderFeedback(){const box=$('feedbackList');box.replaceChildren();const list=FG.store.data.feedback;
 if(!list.length){const p=document.createElement('p');p.className='muted';p.textContent='Your treasure chest is ready! Tap Create to save your first game dream.';box.append(p);return}
 list.slice(0,30).forEach(i=>{const node=document.createElement('div');node.className='idea';const title=document.createElement('b');title.textContent=`${i.game.toUpperCase()} · ${i.type}`;const desc=document.createElement('p');desc.textContent=i.idea;const stamp=document.createElement('small');stamp.textContent=new Date(i.createdAt).toLocaleDateString();const actions=document.createElement('div');actions.className='idea-actions';
  node.append(title,desc,stamp,actions);box.append(node)})}

function populateSkills(){
 const selected=$('parentSkill').value,grade=parseGradeOption($('parentGrade').value);$('parentSkill').replaceChildren();
 const all=document.createElement('option');all.value='';all.textContent='Let the learning model choose';$('parentSkill').append(all);
 for(const skill of FG.learning.mathSkills.filter(x=>withinGrade(x.grade,grade)&&(isEarlyGrade(grade)||!isEarlyGrade(x.grade)))){const o=document.createElement('option');o.value=skill.id;o.textContent=`${gradeLabel(skill.grade)} · ${skill.title}`;$('parentSkill').append(o);}
 if([...$('parentSkill').options].some(x=>x.value===selected))$('parentSkill').value=selected;
 const lang=$('parentLanguageSkill'),prior=lang.value;lang.replaceChildren();const auto=document.createElement('option');auto.value='';auto.textContent='Let the language model choose';lang.append(auto);
 for(const skill of FG.learning.languageSkills.filter(x=>withinGrade(x.grade,grade)&&(isEarlyGrade(grade)||!isEarlyGrade(x.grade)))){const option=document.createElement('option');option.value=skill.id;option.textContent=gradeLabel(skill.grade)+' · '+skill.title;lang.append(option);}
 if([...lang.options].some(x=>x.value===prior))lang.value=prior;
 const choice=$('parentSubject').value;$('parentMathSettings').hidden=choice==='language';$('parentLanguageSettings').hidden=choice==='math';
 $('parentPunish').closest('label').hidden=choice==='language';
 const multiplication=withinGrade(3,grade);for(const o of $('parentFocus').options)if(['times8','mul','div'].includes(o.value))o.disabled=!multiplication;
 $('parentFacts').disabled=!multiplication;if(!multiplication&&['times8','mul','div'].includes($('parentFocus').value))$('parentFocus').value='adaptive';
}
function loadParent(){
 const p=FG.store.current();$('parentLearningProfile').textContent='Learning settings for '+p.name;$('parentLearningSummary').textContent=gradeLabel(p.grade)+' · '+({gentle:'Gentle',balanced:'Balanced',stretch:'Stretch'}[p.intensity]||'Gentle')+(p.learningSetupComplete?'':' · Choose a level and save to finish setup.');$('parentSubject').value=p.allowSubjectSwitch?'both':p.learningSubject||'math';$('parentFacts').value=(p.factTargets||[]).map(x=>x.replace('mul:','')).join(', ');$('parentNickname').value=p.name;$('parentGrade').value=String(p.grade);$('parentFocus').value=p.focus;$('parentIntensity').value=p.intensity;$('parentRate').value=String(Math.max(1,p.rate||3));$('parentRateValue').textContent=$('parentRate').value;$('parentHint').checked=!!p.hints;$('parentPunish').checked=!!p.punish;
 populateSkills();$('parentSkill').value=p.skillFocus?.[0]||'';$('parentLanguageSkill').value=p.languageFocus?.[0]||'';renderParentReports(JSON.parse(JSON.stringify(p)));$('parentStats').after($('copyFeedback'));setIconLabel($('copyFeedback'),'book','Copy saved game ideas for a developer');
 FG.parentDashboard?.refresh();
}
function renderParentReports(p){
 const target=$('parentStats');target.replaceChildren();
 if(!p.allowSubjectSwitch){FG.learning.renderReport(target,p);return;}
 const tabs=document.createElement('div');tabs.className='parent-subject-tabs';tabs.setAttribute('role','group');tabs.setAttribute('aria-label','Which subject to review');
 const sections=new Map(),buttons=new Map();
 for(const [subject,title] of [['math','🔢 Math'],['language','📚 English']]){
   const button=document.createElement('button');button.type='button';button.textContent=title;button.setAttribute('aria-pressed','false');tabs.append(button);buttons.set(subject,button);
   const section=document.createElement('section');section.className='parent-subject-report';section.setAttribute('aria-label',title+' practice');section.hidden=true;
   const details=document.createElement('div');section.append(details);sections.set(subject,section);
   FG.learning.renderReport(details,p,subject);
   button.onclick=()=>{for(const [name,node] of sections)node.hidden=name!==subject;for(const [name,node] of buttons)node.setAttribute('aria-pressed',String(name===subject));};
 }
 target.append(tabs,...sections.values());
 buttons.get(p.learningSubject==='language'?'language':'math').click();
}
async function saveParent(){
 let grant; try {grant=await requireParentAccess('save learning settings');grant.assertCurrent();} catch(error){alert(error.message);return;}
 const grade=parseGradeOption($('parentGrade').value),choice=$('parentSubject').value,subject=choice==='both'?FG.learning.subject:choice,facts=choice!=='language'&&withinGrade(3,grade)?$('parentFacts').value.split(',').map(x=>x.trim().replace('×','x')).filter(Boolean):(FG.store.current().factTargets||[]).map(x=>x.replace('mul:',''));
 if(facts.length>20||facts.some(x=>!/^(?:[1-9]|1[0-2])x(?:[1-9]|1[0-2])$/.test(x))){alert('Use up to 20 facts like 8x7, with numbers from 1 to 12. Settings have not changed.');return;}
 try{await FG.store.changeLearningProfile({name:$('parentNickname').value,grade,learningSetupComplete:true,focus:$('parentFocus').value,skillFocus:$('parentSkill').value?[$('parentSkill').value]:[],intensity:$('parentIntensity').value,rate:Number($('parentRate').value),hints:$('parentHint').checked,punish:$('parentPunish').checked,factTargets:facts.map(x=>'mul:'+x),learningSubject:subject,allowSubjectSwitch:choice==='both',languageFocus:$('parentLanguageSkill').value?[$('parentLanguageSkill').value]:[]});profiles();loadParent();alert('Learning settings saved on this browser. Every game requires checkpoints.');}catch(error){alert(error.message);}
}
function download(text,name){const blob=new Blob([text],{type:'application/json'}),url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1200)}
let wizardStep=0;
function designCard(){return ['My game: '+$('inventIdea').value.trim(),'Players: '+$('inventAction').value,'Win: '+($('inventWin').value.trim()||'Find a joyful goal together'),'Surprise: '+($('inventFunny').value.trim()||'Dream one up later'),'Art: '+$('inventArt').value].join('\n')}
function showWizard(){document.querySelectorAll('[data-step]').forEach(el=>el.hidden=Number(el.dataset.step)!==wizardStep);$('wizardProgress').textContent=`Step ${wizardStep+1} of 3 · ${['Dream','Choose','Save'][wizardStep]}`;$('wizardBack').hidden=wizardStep===0;$('wizardNext').hidden=wizardStep===2;$('wizardSave').hidden=wizardStep!==2;$('ideaPreview').textContent=designCard();const legend=document.querySelector(`[data-step="${wizardStep}"] legend`);legend.tabIndex=-1;legend.focus()}
function loadRemix(){$('remixDifficulty').value=FG.store.current().remixes?.[$('remixGame').value]||'classic';$('remixStatus').textContent='';describeRemix()}
function describeRemix(){const descriptions={gum:{gentle:'Stronger gum and gentler gravity help your invention hold together.',classic:'Build, test and change your machine.',stretch:'Stretchier gum makes balance matter more.'},hill:{gentle:'Gentler acceleration and grippy tires.',classic:'Find your rhythm over the hills.',stretch:'More motor power and less tire grip.'},buckets:{gentle:'A star shows the safe bucket. Follow the clue!',classic:'Pick a bucket and see what happens!',stretch:'Four buckets and only one keeps you dry!'},dragon:{gentle:'More time between fireballs and a wider shield.',classic:'The original dragon adventure.',stretch:'More frequent fireballs and a smaller shield.'}};$('remixDescription').textContent=descriptions[$('remixGame').value][$('remixDifficulty').value]}
function bind(){
 // Static page declarations use the same approved sprite as dynamic controls.
 document.querySelectorAll('[data-brand-icon]').forEach(target=>{
  const icon=createIcon(target.dataset.brandIcon,target.dataset.brandIconClass||'');
  if(target.dataset.brandIconPosition==='after')target.append(document.createTextNode(' '),icon);
  else target.prepend(icon,...(target.childNodes.length?[document.createTextNode(' ')]:[]));
 });
 document.querySelectorAll('[data-page]').forEach(b=>b.addEventListener('click',()=>page(b.dataset.page)));document.querySelectorAll('[data-game]').forEach(b=>b.addEventListener('click',()=>gameOpen(b.dataset.game)));$('homeBtn').onclick=()=>page('home');$('playFeatured').onclick=()=>gameOpen('gum');$('exitGame').onclick=()=>page('home');$('improveThis').onclick=()=>{if(activeGameId)window.dispatchEvent(new CustomEvent('factory-remix-request',{cancelable:true,detail:{game:activeGameId}}))};$('gameHelp').onclick=()=>alert(FG.games[activeGameId]?.controls||'Use the controls shown in the game');
 if(FG.store.loadError){const notice=document.createElement('section');notice.id='storageRecovery';notice.className='panel learning-save-warning';notice.setAttribute('role','alert');const message=document.createElement('p');message.textContent=FG.store.loadError;const exportButton=document.createElement('button');exportButton.className='btn secondary';setIconLabel(exportButton,'download','Save original progress for recovery');exportButton.onclick=async()=>{try{const grant=await requireParentAccess('save recovery data');grant.assertCurrent();download(FG.store.recoveryRaw,'family-game-factory-recovery.json');}catch(error){alert(error.message)}};notice.append(message,exportButton);document.querySelector('main').prepend(notice);}
 $('labSubjectMath').onclick=()=>selectLabSubject('math');$('labSubjectLanguage').onclick=()=>selectLabSubject('language');
 $('parentGrade').replaceChildren(...selectableGrades(earlyLearningAvailable(import.meta.env.MODE,document.documentElement.dataset)).map(g=>new Option(gradeLabel(g),String(g))));
 $('parentGrade').onchange=populateSkills;$('parentSubject').onchange=populateSkills;$('parentRate').oninput=e=>$('parentRateValue').textContent=e.target.value;$('saveParent').onclick=saveParent;
 $('feedbackForm').onsubmit=e=>{e.preventDefault();const worked=FG.store.addFeedback({game:$('feedbackGame').value,type:$('feedbackType').value,idea:$('feedbackText').value});if(!worked)$('feedbackStatus').textContent='Could not save. Keep your idea here and try again.';if(worked){$('feedbackText').value='';setIconLabel($('feedbackStatus'),'check','Saved! Find it in My Creations.')}};
 $('inventForm').onsubmit=e=>{e.preventDefault();if(wizardStep!==2)return;const worked=FG.store.addFeedback({game:'new',type:'new game design',idea:designCard()});if(worked){$('inventForm').reset();wizardStep=0;showWizard();page('creations')}else $('createStatus').textContent='Your idea could not be saved. Keep it here and try again.'};
 $('wizardNext').onclick=()=>{if(wizardStep===0&&!$('inventIdea').reportValidity())return;wizardStep=Math.min(2,wizardStep+1);showWizard()};$('wizardBack').onclick=()=>{wizardStep=Math.max(0,wizardStep-1);showWizard()};showWizard();
 $('remixGame').onchange=loadRemix;$('remixDifficulty').onchange=describeRemix;
 $('playRemix').onclick=()=>{const p=FG.store.current(),before=p.remixes;p.remixes={...p.remixes,[$('remixGame').value]:$('remixDifficulty').value};if(!FG.store.save()){p.remixes=before;$('remixStatus').textContent='Could not save your remix. Please try again.';return}gameOpen($('remixGame').value)};
 $('copyFeedback').onclick=async()=>{try{const grant=await requireParentAccess('copy saved development ideas');grant.assertCurrent();}catch(error){alert(error.message);return;}const data=FG.store.data.feedback;if(!data.length){alert('Save an idea first.');return}const txt=FG.bridge.developmentBrief(data);try{await navigator.clipboard.writeText(txt);alert('Copied! Paste into your ChatGPT game development conversation.')}catch(e){window.prompt('Copy these ideas:',txt)}};
 // The shared backup coordinator installs these controls after writer-lock and
 // startup recovery checks. It owns all source replacement and rollback.
}
async function restoreArcadeGame(item){
 if(Object.hasOwn(FG.games,item)){gameOpen(item);return;}
 const ref=JSON.parse(item);
 if(!Array.isArray(ref)||ref.length!==2||!ref.every(value=>typeof value==='string'))throw Error('Choose your saved game again.');
 if(ref[0]==='drawing'){
  const owner=FG.store.current().id;
  if(!await rigById(owner,ref[1])||owner!==FG.store.current().id)throw Error('Open your drawing again in My Creations.');
  gameOpen('hill',{drawingRigId:ref[1],stateKey:'art-rally-'+ref[1]});
 }else await FG.factory.reopenRevision(ref[0],ref[1]);
}
function installArcadeHistory(){
 const entry=new URLSearchParams(location.search);
 if(entry.get('arcade')!=='1'&&entry.get('studio')!=='0')return;
 const pages=new Set(['home','create','feedback','creations','parent','lab','game']);
 installPageHistory({
  owner:()=>FG.store.current().id,home:{page:'home'},current:()=>{
   const id=document.querySelector('main > .page:not(.hidden):not([hidden])')?.id.slice(5);
   if(!id||!pages.has(id))return null;
   return id==='game'&&arcadeGameItem?{page:id,item:arcadeGameItem}:{page:id};
  },
  open:async target=>{
   if(!pages.has(target.page))return;
   if(FG.learning.active&&!FG.learning.optionalPractice&&target.page!=='home'){
    FG.learning.focus?.();throw Error('Finish learning, or choose Home to leave the game.');
   }
   if(target.page==='game')await restoreArcadeGame(target.item);
   else page(target.page);
  },
  report:text=>{
   const view=document.querySelector('main > .page:not(.hidden):not([hidden])');
   if(view){let notice=view.querySelector('.arcade-history-status');if(!notice){notice=document.createElement('p');notice.className='arcade-history-status';notice.setAttribute('role','status');view.prepend(notice);}notice.textContent=text;}
  },
 });
}
function startShell(){bind();profiles();page('home');}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',startShell);else startShell();
FG.app={page,installArcadeHistory,restoreArcadeGame,arcadeGameItem:()=>arcadeGameItem,openGame:gameOpen,refreshProfiles:profiles,choosePracticeSubject:selectLabSubject};
// Adult entry/expiry uses the profile event without the family chooser's callback.
// Refresh original controls as well as reports so no prior learner's values remain.
window.addEventListener('factory-profile',loadParent);
window.addEventListener('factory-learning-settings',loadParent);
window.addEventListener('factory-learning-subject',()=>{
 if($('page-lab').classList.contains('hidden'))return;
 renderLabSubjectPicker();renderLabReport();
});
})();
