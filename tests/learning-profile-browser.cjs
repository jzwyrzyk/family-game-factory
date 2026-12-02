const {authorizeLearningParent}=require('./learning-parent-fixture.cjs');
const {parentSection}=require('./parent-mode-fixture.cjs');
/* Real profile controls and the same host selection used by all games.
 * Synthetic local profiles only; no remote coaching or generation. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {start}=require('./browser-server.cjs');
const {openProfiles,exploreWelcome,navigate}=require('./studio-entry.cjs');
const KEY='family-game-factory-state-v1';

async function editLevel(page){await parentSection(page,'learning',{settings:true});await page.locator('#parentGrade').waitFor({state:'visible'});}
async function choose(page,index){await openProfiles(page);await page.locator('#profile-choices .profile-choice').nth(index).click();}

(async()=>{
  let server,browser;
  try{
    server=start(process.env.TEST_BUILD_DIR||'dist');
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox']});
    fs.mkdirSync('test-results',{recursive:true});
    for(const [device,viewport] of [['desktop',{width:1280,height:900}],['phone',{width:390,height:844}]]){
      const context=await browser.newContext({viewport,hasTouch:device==='phone',reducedMotion:'reduce'}),page=await context.newPage();
      const errors=[],posts=[];page.setDefaultTimeout(12000);page.on('pageerror',error=>errors.push(error.message));
      page.on('dialog',dialog=>void dialog.accept());
      page.on('request',request=>{if(request.method()==='POST')posts.push(request.url());});
      await page.route('**/factory-config.json',route=>route.fulfill({contentType:'application/json',body:JSON.stringify({version:1,mode:'unavailable'})}));
      try{
        await page.goto(`http://127.0.0.1:${server.address().port}/arcade/`);
        await page.waitForFunction(()=>window.FG?.learningProfiles&&document.getElementById('page-studio-library')?.getAttribute('aria-busy')==='false');
        assert.equal(await page.locator('#learningProfileDialog').count(),0,'the duplicated child-header editor is gone');
        assert.equal(await page.locator('#profile-choices').isVisible(),false,'only the current explorer is visible before opening the chooser');
        assert.equal(await page.locator('#studioProfileMenu select').count(),0,'learning levels are absent from the explorer menu');
        await exploreWelcome(page);
        const caps=await page.evaluate(async()=>{
          const before=FG.store.current().grade;
          let save='',restore='';
          try{await FG.store.changeLearningProfile({grade:0});}catch(e){save=e.message;}
          const imported=structuredClone(FG.store.data);imported.profiles[0].grade=-1;
          try{FG.store.backupChangesGrades(imported);}catch(e){restore=e.message;}
          return {before,after:FG.store.current().grade,save,restore};
        });
        assert.equal(caps.before,caps.after);assert.match(caps.save,/preview/);assert.match(caps.restore,/preview/);
        await editLevel(page);
        assert.match(await page.locator('#parentLearningProfile').textContent(),/Explorer 1/);
        assert.equal(await page.locator('#parentGrade').inputValue(),'1');
        assert.equal(await page.locator('#parentIntensity').inputValue(),'gentle');
        assert.match(await page.locator('#parentLearningSummary').textContent(),/Grade 1 · Gentle/);
        const gradeBox=await page.locator('#parentGrade').boundingBox();
        assert.ok(gradeBox&&gradeBox.x>=0&&gradeBox.x+gradeBox.width<=viewport.width+1,'the actual parent grade control fits the viewport');
        await page.screenshot({path:`test-results/learning-profile-${device}.png`,fullPage:false});
        await page.selectOption('#parentIntensity','stretch');
        await page.locator('#saveParent').click();
        await page.waitForFunction(()=>FG.store.current().intensity==='stretch'&&FG.store.current().learningSetupComplete);
        const first=await page.evaluate(()=>({grade:FG.store.current().grade,intensity:FG.store.current().intensity,confirmed:FG.store.current().learningSetupComplete}));
        assert.deepEqual(first,{grade:1,intensity:'stretch',confirmed:true});

        await page.reload();await page.waitForFunction(()=>window.FG?.learningProfiles);
        await editLevel(page);assert.match(await page.locator('#parentLearningSummary').textContent(),/Grade 1 · Stretch/);
        await openProfiles(page);assert.doesNotMatch(await page.locator('#studioProfileMenu').innerText(),/Grade|Gentle|Stretch|learning level/);
        await page.keyboard.press('Escape');
        await choose(page,1);await editLevel(page);
        assert.match(await page.locator('#parentLearningProfile').textContent(),/Explorer 2/);
        assert.equal(await page.locator('#parentGrade').inputValue(),'1','the second child does not inherit an older demo grade');
        await authorizeLearningParent(page);
        await page.selectOption('#parentGrade','4');await page.selectOption('#parentIntensity','balanced');
        await page.locator('#saveParent').click();
        await page.waitForFunction(()=>FG.store.current().grade===4);
        await choose(page,0);
        assert.equal(await page.evaluate(()=>FG.store.current().grade),1,'the first child keeps their own grade');
        assert.equal(await page.evaluate(()=>FG.store.current().intensity),'stretch');
        const sampled=await page.evaluate(()=>{
          const p=structuredClone(FG.store.current());p.skillFocus=['g4-fractions'];p.factTargets=['mul:8x8'];p.languageFocus=['g4-theme'];
          return Array.from({length:60},()=>[FG.learning.selectItem(p).grade,FG.learning.selectLanguageItem(p).grade]);
        });
        assert.ok(sampled.flat().every(grade=>grade===1),'Math and English never pass the first-grade ceiling, even on Stretch');

        await editLevel(page);await page.selectOption('#parentGrade','3');
        await navigate(page,'#studioNavHome');await editLevel(page);
        assert.equal(await page.locator('#parentGrade').inputValue(),'1','leaving without Save discards unsaved form choices');
        assert.equal(await page.evaluate(()=>FG.store.current().grade),1);
        await page.evaluate(()=>{FG.store.choose('player2');FG.app.refreshProfiles();window.dispatchEvent(new Event('factory-profile'));});
        await editLevel(page);
        assert.equal(await page.locator('#parentGrade').inputValue(),'4','profile switching refreshes the one parent form');
        assert.equal(await page.evaluate(()=>FG.store.current().grade),4);
        const persisted=await page.evaluate(key=>JSON.parse(localStorage.getItem(key)).profiles.map(p=>({id:p.id,grade:p.grade,intensity:p.intensity})),KEY);
        assert.deepEqual(persisted.slice(0,2),[{id:'player1',grade:1,intensity:'stretch'},{id:'player2',grade:4,intensity:'balanced'}]);

        // The parent form is the only visible grade editor for the selected child.
        // The heading identifies that child before a parent changes the level.
        await parentSection(page,'learning',{settings:true});
        assert.equal(await page.locator('#parentLearningProfile').textContent(),'Learning settings for Explorer 2');
        assert.equal(await page.locator('#parentGrade').inputValue(),'4');
        assert.equal(await page.locator('#parentIntensity').inputValue(),'balanced');
        await authorizeLearningParent(page);
        await page.selectOption('#parentGrade','2');await page.selectOption('#parentIntensity','gentle');
        await page.locator('#saveParent').click();
        await page.waitForFunction(()=>FG.store.current().grade===2);
        await choose(page,0);
        await parentSection(page,'learning',{settings:true});
        assert.equal(await page.locator('#parentLearningProfile').textContent(),'Learning settings for Explorer 1');
        assert.equal(await page.locator('#parentGrade').inputValue(),'1','switching profiles refreshes the Grown-ups form');
        assert.equal(await page.locator('#parentIntensity').inputValue(),'stretch','the sibling save leaves this child unchanged');
        await page.reload();await page.waitForFunction(()=>window.FG?.learningProfiles);
        const parentSaved=await page.evaluate(key=>JSON.parse(localStorage.getItem(key)).profiles.slice(0,2).map(p=>({id:p.id,grade:p.grade,intensity:p.intensity,confirmed:p.learningSetupComplete})),KEY);
        assert.deepEqual(parentSaved,[{id:'player1',grade:1,intensity:'stretch',confirmed:true},{id:'player2',grade:2,intensity:'gentle',confirmed:true}]);
        await choose(page,1);await editLevel(page);
        assert.equal(await page.locator('#parentGrade').inputValue(),'2','the parent form reloads the saved grade');
        assert.equal(await page.locator('#parentIntensity').inputValue(),'gentle');
        await page.fill('#parentNickname','Explorer with long name');await page.click('#saveParent');
        await page.waitForFunction(()=>FG.store.current().name==='Explorer with long name');
        await navigate(page,'#studioNavHome');
        await page.waitForFunction(()=>document.querySelector('#studioProfileSummary .studio-profile-name')?.textContent==='Explorer with long name');
        const name=await page.locator('#studioProfileSummary .studio-profile-name').evaluate(node=>{
          const box=node.getBoundingClientRect();return {left:box.left,right:box.right,font:parseFloat(getComputedStyle(node).fontSize),clipped:node.scrollWidth>node.clientWidth+1};
        });
        assert.ok(name.left>=0&&name.right<=viewport.width+1);assert.ok(name.font>=18);assert.equal(name.clipped,false,'long explorer names wrap instead of shrinking or disappearing');
        await page.screenshot({path:`test-results/current-explorer-long-${device}.png`,fullPage:false});
        await page.evaluate(()=>FG.learningProfiles.open());
        await page.locator('#page-parent:not(.hidden)').waitFor();
        assert.equal(await page.locator('#familyControls').isVisible(),false,'the compatibility entry opens Parent Center without granting access');
        assert.deepEqual(errors,[]);assert.deepEqual(posts,[]);console.log(`${device}: current-explorer header, parent-only settings, save/reload, unsaved navigation, profile isolation and both-subject grade ceilings passed`);
      }finally{await context.close();}
    }
  }finally{if(browser)await browser.close();if(server)await new Promise(resolve=>server.close(resolve));}
})().catch(error=>{console.error(error);process.exitCode=1;});
