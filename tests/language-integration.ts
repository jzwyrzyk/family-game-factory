import {assertQuestionEntry} from './learning-entry-viewport.cjs';
import {answerLanguageChoice} from './language-choice-fixture.cjs';
import {authorizeLearningParent} from './learning-parent-fixture.cjs';
import {parentSection} from './parent-mode-fixture.cjs';
/** Production Family Game Factory ELA journeys; only audited local games and fixtures. */
import assert from 'node:assert/strict';
import {existsSync,mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import type {AddressInfo} from 'node:net';
import {build} from 'esbuild';
import {chromium,type Browser,type Page} from 'playwright';
import {start} from './browser-server.cjs';
import {renderPreview} from '../server/pipeline/artifacts';

const STORE='family-game-factory-state-v1';
const devices=[['desktop',{width:1250,height:900}],['mobile',{width:390,height:844}]] as const;
const active=(page:Page)=>page.locator('.language-activity:visible');
const saved=(page:Page)=>page.evaluate(()=>window.FG.store.current());
const errorsFor=(page:Page)=>{const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));return errors;};
async function answer(page:Page){
  const question=await page.evaluate(()=>window.FG.learning.activeItem);
  if(question.kind==='choice'){
    await answerLanguageChoice(active(page), question.answer);
    await page.waitForFunction(()=>!window.FG.learning.active,null,{timeout:8000});
    return;
  }
  await active(page).locator('.workspace-help-menu > summary').click();
  await active(page).locator('[data-action="show-solution"]').click();
  await active(page).locator('[data-action="continue-supported"]').click();
  await page.waitForFunction(()=>!window.FG.learning.active);
}
async function subjectAndNative(browser:Browser,base:string,device:typeof devices[number]){
  const [name,viewport]=device,context=await browser.newContext({viewport,hasTouch:name==='mobile',reducedMotion:'reduce'}),page=await context.newPage();
  const errors=errorsFor(page);page.on('dialog',d=>void d.accept());
  try{
    await page.goto(base);
    await page.waitForFunction(()=>window.FG?.learning&&window.FG?.app);
    // Record an actual math attempt first, to test preservation of nonempty learner history.
    await page.evaluate(()=>{
      const p=window.FG.store.current(),q=window.FG.math.select(p,Date.now(),()=>0.23);
      window.FG.math.record(p,q,true,false,Date.now(),1);
      window.FG.store.save();
    });
    await parentSection(page,'learning',{settings:true});
    // Parent reports may legitimately initialize the empty legacy math-v2 record.
    // Compare after initial parent view, before any subject edit, to test actual preservation.
    const oldMath=await page.evaluate(()=>JSON.stringify(window.FG.store.current().learning||null));
    assert.deepEqual(await page.locator('#parentSubject option').evaluateAll(els=>els.map(el=>(el as HTMLOptionElement).value)),['math','language','both']);
    await authorizeLearningParent(page);
    await page.selectOption('#parentGrade','2');
    await page.selectOption('#parentSubject','language');
    assert.equal(await page.locator('#parentLanguageSettings').isVisible(),true);
    assert.equal(await page.locator('#parentMathSettings').isVisible(),false);
    assert.equal(await page.locator('#parentPunish').isVisible(),false);
    const skills=await page.locator('#parentLanguageSkill option').evaluateAll(els=>els.map(el=>(el as HTMLOptionElement).value).filter(Boolean));
    assert.ok(skills.length>=24);
    assert.ok(skills.every(id=>Number(id[1])<=2));
    await page.selectOption('#parentLanguageSkill','g2-cause-effect');
    await page.click('#saveParent');
    await page.waitForFunction(()=>window.FG.store.current().learningSubject==='language');
    assert.equal((await saved(page)).learningSubject,'language');
    assert.deepEqual((await saved(page)).languageFocus,['g2-cause-effect']);
    assert.equal(await page.evaluate(()=>JSON.stringify(window.FG.store.current().learning||null)),oldMath,'math data is unchanged');
    assert.equal(await page.evaluate(()=>{try{window.FG.store.changeProfile({learningSubject:'off'});return false;}catch{return true;}}),true,'no parent API learning-off escape');
    await page.screenshot({path:'test-results/language-parent-'+name+'.png',fullPage:true});
    await page.reload();await page.waitForFunction(()=>window.FG?.learning);
    assert.equal(await page.evaluate(()=>window.FG.learning.subject),'language');
    await page.getByRole('button',{name:'Practice',exact:true}).click();
    assert.equal(await page.evaluate(()=>window.FG.learning.active),false,'English opens at the Start button');
    assert.equal(await page.locator('#labSubjectMath').isVisible(),true,'optional Practice shows Math without changing an English-only game preference');
    await page.click('#lab-next');
    await active(page).waitFor({state:'visible'});
    await assertQuestionEntry(active(page));
    const item=await page.evaluate(()=>window.FG.learning.activeItem);
    assert.equal(item.source,'reviewed-local');
    assert.equal(item.grade<=2,true);
    assert.equal(await active(page).getAttribute('data-skill-id'),'g2-cause-effect');
    assert.equal(await active(page).locator('.language-passage').isVisible(),true);
    await answer(page);
    assert.equal((await saved(page)).language.totals.presentations,1);
    await page.getByRole('button',{name:'Play',exact:true}).click();
    assert.equal((await saved(page)).language.attempts[0].context.gameId,'language-lab');
    await page.clock.install();
    await page.evaluate(()=>{
      window.FG.store.current().mathWindow=[];
      window.FG.store.save();
      window.FG.app.openGame('gum',{config:{originalRules:true,qualityVersion:0,gumBudget:10,jointStrength:1,highlightMatches:false,extraDecoys:0}});
    });
    const mode=page.locator('#gameMathMode select');
    assert.deepEqual(await mode.locator('option').evaluateAll(nodes=>nodes.map(n=>(n as HTMLOptionElement).value)),['checkpoint','interaction','both']);
    assert.match(await page.locator('#gameMathMode').textContent()||'',/Language Arts in this game/);
    assert.equal(await page.evaluate(()=>{try{window.FG.learning.setMode('gum','off');return false;}catch{return true;}}),true);
    const game=page.locator('#game-mount');
    await page.getByRole('button',{name:'Add Bottle',exact:true}).click();
    const before=await page.evaluate(()=>window.FG.runtime.snapshot().state.parts[0].x);
    await page.clock.runFor(91_000);
    await page.waitForSelector('#stage-overlay .language-activity');
    assert.equal(await page.evaluate(()=>window.FG.learning.subject),'language');
    const geometry=await page.locator('#stage-overlay').evaluate(el=>{
      const r=el.getBoundingClientRect(),activity=el.querySelector('.language-activity')!.getBoundingClientRect();
      const text=getComputedStyle(el.querySelector('.language-question')!).color;
      return {position:getComputedStyle(el).position,top:r.top,left:r.left,width:r.width,height:r.height,
        questWidth:activity.width,questLeft:activity.left,questRight:activity.right,questTop:activity.top,text};
    });
    assert.equal(geometry.position,'fixed','native learning is a viewport dialog rather than clipped inside the game stage');
    assert.ok(Math.abs(geometry.top)<2&&Math.abs(geometry.left)<2);
    assert.ok(geometry.width>=viewport.width-2&&geometry.height>=viewport.height-2);
    assert.ok(geometry.questWidth>=Math.min(330,viewport.width-30),'child has usable reading width on mobile');
    assert.ok(geometry.questLeft>=0&&geometry.questRight<=viewport.width+1);
    assert.ok(!/rgb\(213, 222, 243\)|rgb\(255, 255, 255\)/.test(geometry.text),'the question must not inherit pale text from a dark result card');
    const exit = page.locator('#stage-overlay .language-activity [data-action="leave-game"]');
    assert.equal(await exit.isVisible(),true,'the active native checkpoint shows its exit');
    assert.equal(await exit.isEnabled(),true,'the child can leave without solving or cheating');
    assert.equal(await game.evaluate(el=>(el as HTMLElement).inert),true);
    await page.keyboard.press('ArrowLeft');
    assert.equal(await page.evaluate(()=>window.FG.runtime.snapshot().state.parts[0].x),before,'paused game cannot change while reading');
    const id=await page.evaluate(()=>window.FG.learning.activeAttemptId);
    await page.screenshot({path:'test-results/language-native-'+name+'.png',fullPage:true});
    await active(page).locator('.workspace-help-menu > summary').click();
    await active(page).locator('[data-action="show-solution"]').click();
    await active(page).locator('[data-action="continue-supported"]').click();
    assert.equal(await page.locator('#stage-overlay').isVisible(),false);
    assert.equal(await game.evaluate(el=>(el as HTMLElement).inert),false);
    const record=await page.evaluate(id=>window.FG.store.current().language.attempts.find((a:any)=>a.id===id),id);
    assert.equal(record.context.gameId,'gum');
    assert.equal(record.context.versionId,'original-gum');
    assert.equal(record.context.opportunity,'mid-play');
    assert.equal(record.outcome,'shown');
    assert.equal(record.independent,false);
    assert.equal(await page.evaluate(()=>window.FG.math.canAsk(window.FG.store.current())),false,'subject uses existing rolling budget');
    assert.equal(await page.evaluate(()=>JSON.stringify(window.FG.store.current().learning||null)),oldMath,'ELA does not mutate math learner model');
    // A full-screen native quest must allow a child to leave the game without
    // fabricating an incorrect answer or bypassing the next learning checkpoint.
    await page.evaluate(()=>{
      // Continue the SAME resumed construction; opening the same saved level
      // again can legitimately load a state with no unused bottle budget.
      window.FG.store.current().mathWindow=[];
      window.FG.store.save();
    });
    await page.clock.runFor(91_000);
    await page.waitForSelector('#stage-overlay .language-activity');
    const abandoned=await page.evaluate(()=>window.FG.learning.activeAttemptId);
    await page.locator('#stage-overlay [data-action="leave-game"]').click();
    assert.equal(await page.locator('#page-home').isVisible(),true);
    assert.equal(await page.evaluate(()=>window.FG.learning.active),false);
    const exited=await page.evaluate(id=>window.FG.store.current().language.attempts.find((a:any)=>a.id===id),abandoned);
    assert.equal(exited.outcome,'interrupted','leaving a game cannot invent a wrong response');
    assert.equal(exited.answers.length,0);
    assert.equal(await page.evaluate(()=>window.FG.math.canAsk(window.FG.store.current())),true,
      'An unanswered exit cannot consume a ten-minute checkpoint and create a learning-free game');
    await parentSection(page,'learning',{settings:true});
    await page.selectOption('#parentSubject','math');
    await page.click('#saveParent');
    await page.waitForFunction(()=>window.FG.learning.subject==='math');
    assert.equal(await page.evaluate(()=>window.FG.learning.subject),'math');
    assert.equal((await saved(page)).language.totals.presentations,3,'language evidence including an interrupted exit persists through the switch back');
    assert.equal(await page.evaluate(()=>JSON.stringify(window.FG.store.current().learning||null)),oldMath,'switch back restores math without resetting');
    // Parent enables both subjects without changing the existing wire-format enum.
    await page.selectOption('#parentSubject','both');
    assert.equal(await page.locator('#parentLanguageSettings').isVisible(),true);
    assert.equal(await page.locator('#parentMathSettings').isVisible(),true);
    await page.click('#saveParent');
    await page.waitForFunction(()=>window.FG.store.current().allowSubjectSwitch===true);
    assert.equal((await saved(page)).allowSubjectSwitch,true);
    assert.equal(await page.evaluate(()=>window.FG.learning.subject),'math');
    // This production regression exercises the explicit ?arcade=1 legacy rollback.
    // Studio's homepage toggle is covered separately by homepage-entry.cjs.
    await page.getByRole('button',{name:'Practice',exact:true}).click();
    assert.equal(await page.evaluate(()=>window.FG.learning.active),false);
    await page.click('#labSubjectLanguage');
    assert.equal(await page.locator('#labSubjectLanguage').getAttribute('aria-pressed'),'true');
    assert.equal(await page.evaluate(()=>window.FG.learning.subject),'math','Practice choice preserves the saved in-game subject');
    assert.equal(await page.evaluate(()=>JSON.stringify(window.FG.store.current().learning||null)),oldMath,'switching does not erase Math progress');
    await page.reload();await page.waitForFunction(()=>window.FG?.learning);
    assert.equal((await saved(page)).allowSubjectSwitch,true);
    assert.equal(await page.evaluate(()=>window.FG.learning.subject),'math','the saved game subject survives refresh');
    await page.getByRole('button',{name:'Practice',exact:true}).click();
    assert.equal(await page.evaluate(()=>window.FG.learning.active),false,'Both allows choice before beginning a question');
    await page.click('#labSubjectLanguage');
    assert.equal(await page.locator('#labSubjectLanguage').getAttribute('aria-pressed'),'true');
    await page.click('#lab-next');
    await active(page).waitFor({state:'visible'});
    assert.equal(await page.evaluate(()=>{try{window.FG.learning.setSubject('math');return false;}catch{return true;}}),true,'no subject switch while active');
    assert.equal(await page.locator('#labSubjectMath').isDisabled(),false,'optional Practice may change subjects before answering');
    await answer(page);
    assert.equal(await page.locator('#labSubjectMath').isDisabled(),false);
    await page.click('#labSubjectMath');
    assert.equal(await page.evaluate(()=>window.FG.learning.subject),'math');
    await page.click('#lab-next');
    await page.waitForFunction(()=>window.FG.learning.active&&window.FG.learning.subject==='math');
    assert.equal(await page.evaluate(()=>window.FG.learning.activeItem!==null),true,'math engine still works after language practice');
    assert.deepEqual(errors,[]);
    console.log('PASS Language Arts '+name+': parent selection, required checkpoints, lab, original game, safe pause, shared budget, separate history');
  }catch(error){
    const location='test-results/language-integration-'+name+'-failure';
    await page.screenshot({path:location+'.png',fullPage:true}).catch(()=>{});
    writeFileSync(location+'.json',JSON.stringify({errors,subject:await page.evaluate(()=>window.FG?.learning.subject).catch(()=>null)},null,2));
    throw error;
  }finally{await context.close();}
}
async function interruptedWriting(browser:Browser,base:string){
  const context=await browser.newContext({viewport:{width:390,height:844},hasTouch:true});
  const page=await context.newPage(),errors=errorsFor(page);
  let discard=false;
  page.on('dialog',dialog=>void (discard?dialog.accept():dialog.dismiss()));
  const practice=()=>page.getByRole('button',{name:'Practice',exact:true}).click();
  const resume=()=>page.getByRole('button',{name:'Continue my writing',exact:true}).click();
  const field=page.locator('.language-creative-input');
  const text='  A paper dragon tucked a star away.\nIts paper wings unfolded.  ';
  try{
    await page.goto(base);await authorizeLearningParent(page);
    await page.evaluate(()=>window.FG.store.changeLearningProfile({grade:4,learningSubject:'language',languageFocus:['g4-revision']}));
    await practice();
    // Only the first mount is interrupted. Retry must exercise the real activity.
    await page.evaluate(()=>{
      const host=window.FG.learning,original=host.mount;
      host.mount=()=>{host.mount=original;throw Error('synthetic interrupted mount');};
    });
    await page.click('#lab-next');
    await page.getByRole('button',{name:'Try practice again'}).click();
    await field.fill(text);
    await page.locator('#labSubjectMath').click();
    const record=await page.evaluate(key=>{
      const data=JSON.parse(localStorage.getItem(key)!);
      return data.profiles.find((p:any)=>p.id===data.activeProfile).language.attempts[0];
    },STORE);
    assert.equal(record.draft,text);assert.equal(record.outcome,'interrupted');
    assert.deepEqual(record.answers,[]);assert.equal(record.independent,false);
    await page.locator('#labSubjectLanguage').click();await resume();
    assert.equal(await field.inputValue(),text);
    await active(page).locator('[data-action="leave-game"]').click();
    await practice();await resume();
    assert.equal(await field.inputValue(),text);
    await page.reload();await page.waitForFunction(()=>window.FG?.learning);
    await practice();await resume();
    assert.equal(await field.inputValue(),text);
    // Persistent rejection must allow Keep writing, retry, or a deliberate exit.
    await page.evaluate(key=>{
      const set=Storage.prototype.setItem;
      (window as any).restoreWritingStore=()=>Storage.prototype.setItem=set;
      Storage.prototype.setItem=function(k,v){if(k===key)throw new DOMException('Device full','QuotaExceededError');set.call(this,k,v);};
    },STORE);
    const edited=text+' The star shone.';
    await field.fill(edited);
    assert.ok(await active(page).locator('.language-save-warning').isVisible());
    await page.click('#labSubjectMath');assert.equal(await field.inputValue(),edited);
    await page.getByRole('button',{name:/Save my writing/}).click();
    assert.equal(await page.evaluate(()=>window.FG.store.current().language.totals.explored),0);
    await page.evaluate(()=>(window as any).restoreWritingStore());
    await active(page).getByRole('button',{name:'Retry saving draft'}).click();
    assert.equal(await page.evaluate(()=>window.FG.store.current().language.totals.explored),0);
    await page.click('#labSubjectMath');await page.click('#labSubjectLanguage');await resume();
    assert.equal(await field.inputValue(),edited);
    await page.getByRole('button',{name:/Save my writing/}).click();
    const result=await saved(page);
    assert.equal(result.language.totals.explored,1);assert.equal(result.language.totals.independent,0);
    assert.equal(result.language.attempts[0].draft,edited);
    await page.click('#labSubjectMath');await page.click('#labSubjectLanguage');
    assert.equal(await page.getByRole('button',{name:'Continue my writing'}).count(),0);
    assert.deepEqual(errors,[]);
    console.log('PASS optional Practice retries mounting and reopens exact unsubmitted writing after subject change, exit, reload and storage rejection.');
  }finally{discard=true;await context.close();}
}
async function generatedPreview(browser:Browser,base:string){
  const channel='ela-fixture-channel',artifactId='ela-fixture-artifact';
  const preview=renderPreview({kind:'star-catcher-v1',target:2,seconds:60},artifactId,channel).html;
  const script=(await build({entryPoints:['src/learning/remote.ts'],bundle:true,format:'iife',globalName:'PreviewLearningTest',platform:'browser',write:false})).outputFiles[0].text;
  const context=await browser.newContext({viewport:{width:1100,height:850},reducedMotion:'reduce'}),page=await context.newPage(),errors=errorsFor(page);
  try{
    await page.goto(base);await page.waitForFunction(()=>window.FG?.learning);
    await page.addScriptTag({content:script});
    await authorizeLearningParent(page);
    await page.evaluate(async ({html,channel,artifactId})=>{
      const w=window as any;
      await window.FG.store.changeLearningProfile({learningSubject:'language',grade:2,rate:1,hints:false});
      window.FG.store.current().mathWindow=[];window.FG.store.save();
      w.elaPreviewRounds=[];
      const host=document.createElement('section');host.id='ela-preview-host';host.style.cssText='position:relative;height:720px;width:100%;max-width:760px;margin:auto;';
      const frame=document.createElement('iframe');frame.id='ela-preview-frame';frame.title='Audited ELA preview fixture';frame.sandbox.add('allow-scripts');
      frame.style.cssText='width:100%;height:720px;border:0';host.append(frame);document.getElementById('page-home')!.prepend(host);
      w.elaPreviewBridge=w.PreviewLearningTest.attachPreviewLearning(frame,{
        channel,artifactId,ownerId:window.FG.store.current().id,gameId:'ela-preview',
        projectId:'ela-preview',mode:'checkpoint',onRound(result:any){w.elaPreviewRounds.push(result);}
      });
      frame.srcdoc=html;
    },{html:preview,channel,artifactId});
    const frame=page.frameLocator('#ela-preview-frame');
    await frame.locator('#restart').waitFor();
    await page.waitForFunction(()=>(window as any).elaPreviewBridge.ready===true);
    assert.equal(await page.locator('#ela-preview-frame').evaluate(el=>(el as HTMLIFrameElement).inert),false);
    assert.equal(await frame.locator('body').evaluate(()=>{try{return !!parent.document.body;}catch{return false;}}),false,'sandbox cannot read child history');
    // A spoofed window packet is not trusted, despite knowing the visible protocol.
    await page.evaluate(({channel,artifactId})=>window.postMessage({type:'factory-preview',channel,artifactId,event:'round-complete',roundId:1,won:true,score:2},'*'),{channel,artifactId});
    assert.equal(await page.evaluate(()=>window.FG.learning.active),false);
    for(let i=0;i<2;i++)await frame.getByRole('button',{name:'Catch star',exact:true}).first().click();
    await page.waitForSelector('.learning-preview-cover .language-activity');
    assert.equal(await page.locator('#ela-preview-frame').evaluate(el=>(el as HTMLIFrameElement).inert),true);
    const attempt=await page.evaluate(()=>window.FG.learning.activeAttemptId);
    await page.screenshot({path:'test-results/language-generated-preview.png',fullPage:true});
    await page.locator('.learning-preview-cover .language-activity .workspace-help-menu > summary').click();
    await page.locator('.learning-preview-cover .language-activity [data-action="show-solution"]').click();
    await page.locator('.learning-preview-cover .language-activity [data-action="continue-supported"]').click();
    await page.waitForFunction(()=>(window as any).elaPreviewRounds.length===1);
    assert.equal(await page.locator('.learning-preview-cover').count(),0);
    const stored=await page.evaluate(id=>window.FG.store.current().language.attempts.find((a:any)=>a.id===id),attempt);
    assert.equal(stored.context.gameId,'ela-preview');
    assert.equal(stored.context.opportunity,'round-end');
    assert.equal(stored.outcome,'shown');
    assert.equal(stored.independent,false);
    assert.deepEqual(errors,[]);
    console.log('PASS generated preview: isolated worker, channel validation, required ELA, replay release and provenance');
  }finally{await context.close();}
}
async function main(){
  mkdirSync('test-results',{recursive:true});
  const server=start();let browser:Browser|undefined;
  try{
    if(!server.listening)await new Promise<void>(resolve=>server.once('listening',resolve));
    const base='http://127.0.0.1:'+((server.address() as AddressInfo).port)+'/arcade/?arcade=1';
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||(!process.env.CI&&existsSync('/usr/bin/chromium')?'/usr/bin/chromium':undefined),headless:true,args:['--no-sandbox']});
    const failures:Error[]=[];
    for(const device of devices)try{await subjectAndNative(browser,base,device);}catch(e){console.error('FAIL Language Arts '+device[0],e);failures.push(e as Error);}
    try{await interruptedWriting(browser,base);}catch(e){console.error('FAIL writing recovery',e);failures.push(e as Error);}
    try{await generatedPreview(browser,base);}catch(e){console.error('FAIL Language Arts preview',e);failures.push(e as Error);}
    if(failures.length)throw new AggregateError(failures,failures.length+' Language Arts journeys failed');
  }finally{
    await browser?.close();
    await new Promise<void>(resolve=>server.close(()=>resolve()));
  }
}
void main().catch(error=>{console.error(error);process.exitCode=1;});
