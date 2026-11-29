/* Actual product routes, real local scene/art engines, no remote services. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const {start}=require('./browser-server.cjs');
const {assertTextContrast}=require('./helpers/text-contrast.cjs');
const {exploreWelcome,navigate,openProfiles}=require('./studio-entry.cjs');
(async()=>{const server=start(),browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||(!process.env.CI&&fs.existsSync('/usr/bin/chromium')?'/usr/bin/chromium':undefined),args:['--no-sandbox']});const out='test-results/child-modernization';fs.mkdirSync(out,{recursive:true});const results=[];
try{for(const [name,width,height]of [['desktop',1440,1000],['landscape',1180,820],['portrait',820,1180],['phone',390,844]]){
 const context=await browser.newContext({viewport:{width,height},hasTouch:width<1200,reducedMotion:'reduce'}),page=await context.newPage(),errors=[],posts=[];page.setDefaultTimeout(15000);page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()==='POST')posts.push(r.url());});await page.route('**/factory-config.json',r=>r.fulfill({contentType:'application/json',body:'{"version":1,"mode":"unavailable"}'}));
 await page.addInitScript(()=>{
  if(window.speechSynthesis)window.speechSynthesis.getVoices=()=>[];
  window.playedStudioReadings=0;
  window.Audio=class extends Audio {
   constructor(...args){super(...args);this.addEventListener('playing',()=>window.playedStudioReadings++);}
  };
 });
 await page.goto('http://127.0.0.1:'+server.address().port+'/arcade/');await page.waitForFunction(()=>!!FG.studio&&!!FG.creation);await exploreWelcome(page);
 const back=async()=>{if(await page.locator('#creationBack').isVisible())await page.locator('#creationBack').click();else{if(!await page.locator('#creationMore').evaluate(e=>e.open))await page.locator('#creationMore summary').click();await page.locator('#creationMoreScenes').click();}};
 const capture=async label=>{await page.evaluate(()=>document.fonts.ready);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false,label+' fits '+name);await page.screenshot({path:out+'/'+name+'-'+label+'.png',fullPage:true});};
 await page.locator('#studioDestinations img').evaluateAll(images=>Promise.all(images.map(image=>image.decode())));
 await page.mouse.move(1,1);await capture('home');
 assert.deepEqual(await page.locator('#studioDestinations strong').allTextContents(),['My Journey','Practice','My Art','Creative Studio']);
 const order=await page.evaluate(()=>{const q=s=>document.querySelector(s).getBoundingClientRect().top;return [q('.studio-home-hero'),q('#studioDestinations'),q('#studioFavoritesSection'),q('#studioSavedSection')]});assert.ok(order.every((x,i)=>!i||x>order[i-1]),'hero, destinations, curated games, personal games');
 assert.equal(await page.locator('.studio-home-hero button:visible').count(),1);assert.equal(await page.locator('#studioStarters [data-starter]').count(),4);assert.equal(await page.locator('#studioOriginals [data-starter]').count(),2);
 const original=await page.evaluate(()=>JSON.stringify(FG.studio.exportNotebook().sessions));
 await page.locator('#studioJourneyTile').click();await assertTextContrast(page,'.jems-rank-details>summary','rank disclosure');await capture('journey');await page.locator('.jems-rank-details>summary').click();await capture('maker-ranks');await page.locator('.jems-rank-details>summary').click();
 assert.deepEqual(await page.locator('#page-jems-journey [data-journey-section]').evaluateAll(tabs=>tabs.map(tab=>tab.dataset.journeySection)),['overview','pals','rewards']);
 assert.equal(await page.locator('#journeyPowers').count(),0,'Journey has no Practice card');
 for(const [key,target]of [['pals','#page-jems-pals'],['rewards','#page-jems-rewards']]){await page.locator('.page:not(.hidden) [data-journey-section="'+key+'"]').click();await page.locator(target).waitFor({state:'visible'});await capture(key);}
 assert.equal(await page.evaluate(()=>JSON.stringify(FG.studio.exportNotebook().sessions)),original,'browsing progress creates no game records');
 await navigate(page,'#studioNavHome');
 const attemptCount=await page.evaluate(()=>FG.store.current().learning?.attempts?.length||0);
 await page.locator('#studioPracticeTile').click();await page.locator('#page-lab').waitFor({state:'visible'});
 assert.equal(await page.locator('#jemsPowersTitle').textContent(),'Practice');
 assert.equal(await page.locator('#page-lab [data-journey-section]').count(),0);
 assert.equal(await page.evaluate(()=>document.activeElement.id),'jemsPowersTitle');
 assert.deepEqual(await page.locator('#labLearningAdventure button:visible').allTextContents().then(text=>text.map(s=>s.trim())),['Math']);
 assert.equal(await page.evaluate(()=>FG.learning.active),false,'opening Practice leaves the question closed');
 assert.equal(await page.evaluate(()=>FG.store.current().learning?.attempts?.length||0),attemptCount,'browsing Practice creates no attempts');
 assert.equal(await page.locator('#page-lab .practice-progress').evaluate(progress=>progress.open),false);
 await page.mouse.move(1,1);await capture('practice');
 await page.locator('#lab-next').click();await page.locator('#lab-question .math-activity').waitFor();
 assert.equal(await page.evaluate(()=>FG.learning.active),true,'Start is required to open the activity');
 await navigate(page,'#studioNavHome');await page.locator('#studioScenes').click();await page.locator('#creationIntroduction').waitFor({state:'visible'});await assertTextContrast(page,'.creation-intro-heading h2,.creation-intro-heading p,#creationIntroResult','movement instructions');
 const backdropPixels=await page.evaluate(async()=>{
  const picture=new Image();picture.src=new URL('art/creative-studio/v1/intro-backdrop.webp',document.baseURI).href;await picture.decode();
  const expected=document.createElement('canvas');expected.width=800;expected.height=450;
  const context=expected.getContext('2d');
  const scale=Math.max(expected.width/picture.width,expected.height/picture.height);
  const width=picture.width*scale,height=picture.height*scale;
  context.drawImage(picture,(expected.width-width)/2,(expected.height-height)/2,width,height);
  return [...context.getImageData(352,52,64,16).data];
 });
 await page.waitForFunction(expected=>{
  const stage=document.querySelector('#creationIntroduction canvas');
  const actual=stage.getContext('2d').getImageData(352,52,64,16).data;
  return actual.every((channel,index)=>channel===expected[index]);
 },backdropPixels);
 await capture('introduction');
 const read=page.locator('#creationRead');
 assert.equal(await page.evaluate(()=>window.playedStudioReadings),0,'reading requires a tap');
 await read.click();await page.waitForFunction(()=>window.playedStudioReadings===1);
 assert.equal(await read.getAttribute('data-voice-mode'),'recorded','directions play without installed voices or a remote backend');
 await read.click();assert.equal(await read.getAttribute('aria-pressed'),'false');
 const before=await page.evaluate(()=>FG.creation.rawSnapshot());
 for(let i=0;i<3;i++)await page.locator('[data-intro-move="right"]').click();await page.locator('#creationIntroPlay').click();await page.waitForFunction(()=>document.querySelector('#creationIntroResult').textContent.includes('You reached it'));
 await read.click();await page.waitForFunction(()=>window.playedStudioReadings===2);await read.click();
 assert.equal(await page.evaluate(()=>FG.creation.rawSnapshot()),before,'intro does not save projects or assessment');
 await page.locator('#creationIntroDone').click();await capture('creative-studio');await page.locator('#creationHome').click();await page.locator('#studioScenes').click();assert.equal(await page.locator('#creationIntroduction').isVisible(),false,'returning child skips intro');
 await page.locator('#creationFreeMode').click();await page.locator('#creationArtStudio').click();await page.locator('#artHome').click();assert.equal(await page.locator('#creationFreeShelf').isVisible(),true,'art returns to the originating character/world choice');await capture('make-scene');await page.locator('[data-creation-starter="blank"]').click();await page.locator('[data-add-block="jump"]').click();assert.ok(await page.evaluate(()=>FG.creation.scene().programs.some(p=>p.actions.some(a=>a.type==='jump'))));await capture('scene-editor');await page.locator('#creationKeep').click();const sceneId=await page.evaluate(()=>FG.creation.scene().id);await back();await page.locator('[data-scene="'+sceneId+'"]').click();assert.ok(await page.evaluate(()=>FG.creation.scene().programs.some(p=>p.actions.some(a=>a.type==='jump'))),'saved sequence reopens');
 await back();await page.locator('#creationChallengeMode').click();await page.locator('[data-challenge]').first().click();await capture('rebuild-scene');assert.equal(await page.locator('#creationCheck').isVisible(),true);assert.equal(await page.locator('#creationWatchTarget').isVisible(),true);
 await page.locator('#creationHome').click();await page.locator('#studioScenes').click();await page.locator('#creationTryIdea').click();await capture('experiment');await page.locator('#psHome').click();await page.locator('#creationWelcome').waitFor({state:'visible'});
 await page.locator('#creationHome').click();await page.locator('#studioArt').click();await capture('art');await page.locator('#artDrawButton').click();await capture('draw');await page.keyboard.press('Escape');await navigate(page,'#studioNavHome');
 await page.locator('#studioNavMenu').click();await capture('menu');assert.deepEqual(await page.locator('#studioMenuDialog [aria-labelledby="studioMenuMakeTitle"] button').allTextContents().then(a=>a.map(s=>s.trim())),['Invent a game','Creative Studio','My Art']);await page.keyboard.press('Escape');assert.equal(await page.evaluate(()=>document.activeElement.id),'studioNavMenu');
 await openProfiles(page);await page.locator('#profile-choices .profile-choice').nth(1).click();await exploreWelcome(page);await page.locator('#studioScenes').click();assert.equal(await page.locator('#creationIntroduction').isVisible(),true,'intro preference belongs to the player');
 assert.deepEqual(errors,[]);assert.deepEqual(posts,[]);results.push({name,width,height,passed:true});await context.close();console.log('PASS modernization '+name);
}}finally{await browser.close();server.close();fs.writeFileSync(out+'/results.json',JSON.stringify(results,null,2));}})().catch(e=>{console.error(e);process.exitCode=1});
