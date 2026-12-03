const {openArtLibraryOptions}=require('./art-ui.cjs');
/* Real production UI with synthetic art. No cloud service or child image. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {start}=require('./browser-server.cjs');
const {exploreWelcome,waitForWelcome,navigate}=require('./studio-entry.cjs');
const {openArtMore,finishArtSave,openAdvancedParts}=require('./art-ui.cjs');
const output=path.resolve('test-results/art-studio');
fs.mkdirSync(output,{recursive:true});
const ready=page=>page.waitForFunction(()=>window.FG?.artStudio&&window.FG?.creation);
async function fixture(page,kind='car'){
 return Buffer.from(await page.evaluate(kind=>{
  const c=document.createElement('canvas');c.width=600;c.height=420;const g=c.getContext('2d');g.fillStyle='white';g.fillRect(0,0,600,420);g.lineJoin='round';g.lineWidth=8;g.strokeStyle='#22304d';
  if(kind==='car'){
   g.fillStyle='#53bfab';g.beginPath();g.roundRect(65,150,470,135,35);g.fill();g.stroke();g.fillStyle='#4db7a6';g.beginPath();g.moveTo(155,153);g.lineTo(205,80);g.lineTo(360,80);g.lineTo(435,155);g.closePath();g.fill();g.stroke();
   g.fillStyle='#cff0ff';g.fillRect(220,95,57,50);g.fillRect(290,95,58,50);g.fillStyle='#ffd45e';g.beginPath();g.arc(490,185,18,0,Math.PI*2);g.fill();
   for(const x of [175,425]){g.fillStyle='#293958';g.beginPath();g.arc(x,290,55,0,Math.PI*2);g.fill();g.fillStyle='#f9b6c6';g.beginPath();g.arc(x,290,32,0,Math.PI*2);g.fill();g.fillStyle='#fff2ce';g.beginPath();g.arc(x,290,12,0,Math.PI*2);g.fill();}
  }else if(kind==='character'){
   g.fillStyle='#b397e7';g.beginPath();g.roundRect(155,90,290,255,100);g.fill();g.stroke();g.fillStyle='#b397e7';for(const x of [190,400]){g.beginPath();g.moveTo(x,115);g.lineTo(x+25,40);g.lineTo(x+55,125);g.fill();g.stroke();}
   for(const x of [245,355]){g.fillStyle='white';g.beginPath();g.arc(x,190,31,0,Math.PI*2);g.fill();g.fillStyle='#20314e';g.beginPath();g.arc(x+5,190,13,0,Math.PI*2);g.fill();}
   g.strokeStyle='#4c3764';g.beginPath();g.arc(300,230,38,.1*Math.PI,.9*Math.PI);g.stroke();g.fillStyle='#ffbfd1';g.beginPath();g.arc(202,233,22,0,Math.PI*2);g.arc(398,233,22,0,Math.PI*2);g.fill();
  }else{g.fillStyle='#8db977';g.fillRect(289,170,18,200);for(const [x,y]of [[235,120],[300,70],[365,120],[345,190],[255,190]]){g.fillStyle='#ed9bb9';g.beginPath();g.arc(x,y,50,0,Math.PI*2);g.fill();}g.fillStyle='#ffd36d';g.beginPath();g.arc(300,140,43,0,Math.PI*2);g.fill();}
  return c.toDataURL('image/png').split(',')[1];
 },kind),'base64');
}
async function upload(page,name,kind){if(await page.locator('[data-art-done]').isVisible())await finishArtSave(page);await page.setInputFiles('#artUpload',{name,mimeType:'image/png',buffer:await fixture(page,kind)});await page.waitForFunction(()=>document.getElementById('artStatus').textContent==='Saved in My Art.');}
async function count(page){return page.evaluate(async()=>{const db=await new Promise((resolve,reject)=>{const r=indexedDB.open('family-private-drawings-v1');r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});try{return await new Promise((resolve,reject)=>{const r=db.transaction('drawings').objectStore('drawings').getAll();r.onsuccess=()=>resolve(r.result.filter(x=>x.owner===window.FG.store.current().id));r.onerror=()=>reject(r.error);});}finally{db.close();}});}
async function retainedArt(page,id){
 return page.evaluate(async id=>{
  const db=await new Promise((resolve,reject)=>{const r=indexedDB.open('family-private-drawings-v1');r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
  try{
   const owner=FG.store.current().id,names=['drawings','rigs','drafts','active','usage'],tx=db.transaction(names,'readonly');
   const records=await Promise.all(names.map(name=>new Promise((resolve,reject)=>{const r=tx.objectStore(name).getAll();r.onsuccess=()=>resolve(r.result.filter(item=>item.owner===owner));r.onerror=()=>reject(r.error);})));
   const drawing=records[0].find(item=>item.id===id);if(!drawing)throw Error('The retained original is missing.');
   const {archived,updatedAt,...original}=drawing;
   original.bytes=Array.from(new Uint8Array(original.bytes));if(original.preview)original.preview=Array.from(new Uint8Array(original.preview));
   return {archived:!!archived,original,rigs:records[1],drafts:records[2],active:records[3],usage:records[4]};
  }finally{db.close();}
 },id);
}
async function archiveAndRestore(page,id){
 // The ordinary device-only build has no copy grants or artwork service. Archive
 // must protect the only original even when no second copy can rescue it.
 assert.notEqual(await page.evaluate(()=>document.documentElement.dataset.privateBeta),'true');
 const before=await retainedArt(page,id),workspace=await page.evaluate(()=>localStorage.getItem('family-game-factory-workspace-v2'));
 assert.ok(before.rigs.some(rig=>rig.assembly.sourceId===id),'the fixture has retained movement versions');
 await page.locator('[data-art-id="'+id+'"]').click();await page.locator('.art-detail-tools summary').click();
 assert.equal(await page.getByRole('button',{name:/Delete unused picture|Delete drawing/i}).count(),0,'child artwork has no permanent-delete control');
 assert.match(await page.locator('.art-detail-tools').textContent(),/For parents → Privacy & data/,'permanent removal points to the existing parent authority');
 await page.getByRole('button',{name:'Archive picture',exact:true}).click();
 await page.waitForFunction(()=>document.getElementById('artStatus').textContent==='Picture archived. Saved games and scenes can still use it.');
 assert.equal(await page.locator('[data-art-id="'+id+'"]').count(),0,'Archive removes only the current-shelf card');
 assert.deepEqual(await retainedArt(page,id),{...before,archived:true},'Archive preserves exact original bytes, previews, movement versions, drafts and references');
 assert.equal(await page.evaluate(()=>localStorage.getItem('family-game-factory-workspace-v2')),workspace,'Archive does not rewrite retained game versions');
 await page.reload();await ready(page);await page.locator('#page-art-studio').waitFor({state:'visible'});
 assert.equal(await page.locator('[data-art-id="'+id+'"]').count(),0,'an archived picture stays archived after reload');
 await page.locator('.art-library-more summary').click();await page.locator('#artShowArchive').click();await page.locator('.art-library-more summary').click();
 await page.locator('[data-art-id="'+id+'"]').click();await page.locator('.art-detail-tools summary').click();
 assert.deepEqual(await retainedArt(page,id),{...before,archived:true},'reopening the archive retains the exact original and every movement version');
 await page.locator('#artDetails').screenshot({path:path.join(output,'archived-art-desktop.png')});
 await page.setViewportSize({width:390,height:844});await noOverflow(page,'archived picture phone');
 await page.locator('#artDetails').screenshot({path:path.join(output,'archived-art-phone.png')});
 await page.getByRole('button',{name:'Restore to My art',exact:true}).click();
 await page.waitForFunction(()=>document.getElementById('artStatus').textContent==='Picture returned to My art.');
 assert.deepEqual(await retainedArt(page,id),before,'Restore returns the same original, rigs, drafts and references without a cloud copy');
 await page.locator('.art-library-more summary').click();await page.locator('#artShowArchive').click();await page.locator('.art-library-more summary').click();
 await page.locator('[data-art-id="'+id+'"]').click();await openArtMore(page);await page.locator('#artUseRally').waitFor({state:'visible'});
 assert.equal(await page.evaluate(()=>localStorage.getItem('family-game-factory-workspace-v2')),workspace,'Restore keeps earlier game bindings unchanged');
 await page.setViewportSize({width:1360,height:950});
 console.log('PASS Art Studio archive: device-only exact bytes, movement versions, retained game pins, reload, phone Restore and parent-removal guidance');
}
async function changeRallyCar(page,projectId,originalBinding,originalArt){
 const workspace=()=>page.evaluate(()=>JSON.parse(localStorage.getItem('family-game-factory-workspace-v2')));
 const openMore=async()=>{const menu=page.locator('#studioMore');if(!await menu.evaluate(node=>node.open))await menu.locator(':scope > summary').click();};
 const original=await workspace(),starting=original.revisions.find(revision=>revision.id===original.projects.find(project=>project.id===projectId).headId);
 assert.equal(starting.drawingRigId,originalBinding);
 await openMore();await page.getByRole('button',{name:'Use my picture',exact:true}).click();
 const picker=page.getByRole('dialog',{name:'Choose game artwork'});
 await picker.getByLabel('Art collection').selectOption('versions');
 const replacement=picker.locator('[data-private-art^="art:rig:"]:enabled').filter({hasNotText:'Latest saved cutout design'});
 assert.equal(await replacement.count(),1,'the earlier saved car can be explicitly selected');
 const selectedRig=(await replacement.getAttribute('data-private-art')).split(':')[2];
 assert.notEqual(selectedRig,originalBinding);
 await replacement.click();
 const confirm=picker.getByRole('button',{name:'Keep this car version',exact:true});
 await confirm.waitFor({state:'visible'});
 assert.deepEqual((await workspace()).revisions,original.revisions,'selecting a thumbnail creates no game revision');
 await picker.screenshot({path:path.join(output,'rally-choose-car-version.png')});
 await confirm.click();
 await page.waitForFunction(id=>FG.runtime.snapshot()?.state.drawingRigId===id,selectedRig);
 const changed=await workspace(),current=changed.projects.find(project=>project.id===projectId);
 assert.equal(changed.projects.length,original.projects.length,'the existing adventure receives the change');
 assert.equal(changed.revisions.length,original.revisions.length+1);
 const kept=changed.revisions.find(revision=>revision.id===current.headId);
 assert.equal(kept.parentId,starting.id);
 assert.equal(kept.drawingRigId,selectedRig);
 assert.deepEqual(kept.config,starting.config,'changing the car keeps every configured mechanic');
 assert.deepEqual(changed.revisions.find(revision=>revision.id===starting.id),starting,'the prior revision remains immutable');
 await openMore();await page.locator('#studioUndo').click();
 await page.waitForFunction(id=>FG.runtime.snapshot()?.state.drawingRigId===id,originalBinding);
 const undone=await workspace();
 assert.equal(undone.projects.find(project=>project.id===projectId).headId,starting.id);
 assert.deepEqual(undone.revisions,changed.revisions,'Undo moves only the head and retains the alternative car revision');
 assert.equal(await page.evaluate(async id=>{
  const db=await new Promise((resolve,reject)=>{const request=indexedDB.open('family-private-drawings-v1');request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);});
  try{
   const image=await new Promise((resolve,reject)=>{const request=db.transaction('drawings').objectStore('drawings').get(id);request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);});
   return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',image.bytes)),byte=>byte.toString(16).padStart(2,'0')).join('');
  }finally{db.close();}
 },originalArt.id),originalArt.sha256,'the original artwork bytes remain intact after Keep and Undo');
}
async function noOverflow(page,label){assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),label+' has no horizontal overflow');}
(async()=>{
 const server=start();await new Promise(resolve=>server.listening?resolve():server.once('listening',resolve));
 const base=`http://127.0.0.1:${server.address().port}/arcade/`,browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
 let page;
 try{
  const context=await browser.newContext({viewport:{width:1360,height:950}});page=await context.newPage();page.setDefaultTimeout(20000);
  const errors=[],posts=[];page.on('pageerror',error=>errors.push(error.message));page.on('request',request=>{if(request.method()==='POST')posts.push(request.url());});page.on('dialog',dialog=>void dialog.accept());
  await page.route('**/factory-config.json',route=>route.fulfill({contentType:'application/json',body:JSON.stringify({version:1,mode:'unavailable'})}));
  await page.goto(base+'?art=1');await ready(page);await page.locator('#page-art-studio').waitFor({state:'visible'});await page.locator('#artEmpty').waitFor({state:'visible'});
  await noOverflow(page,'empty desktop studio');
  await upload(page,'Jellybean racer.png','car');const uploaded=await count(page),before=uploaded.find(item=>!item.sourceId);assert.equal(before.name,'Jellybean racer');
  assert.equal(uploaded.length,2,'upload retains the exact original and automatic paper cleanup');
  assert.equal(uploaded.find(item=>item.sourceId)?.sourceId,before.id,'automatic cleanup keeps its original lineage');
  // The historical physical-car journey deliberately edits the retained original.
  // Automatic cleanup is a separate immutable picture and remains in the shelf.
  await finishArtSave(page);await page.locator('[data-art-id="'+before.id+'"]').click();await openArtMore(page);
  await page.getByLabel('Artwork collection',{exact:true}).selectOption('vehicle');
  await page.evaluate(()=>{const original=IDBIndex.prototype.openCursor;window.__restoreArtRead=()=>{IDBIndex.prototype.openCursor=original;};IDBIndex.prototype.openCursor=function(...args){if(this.objectStore.name==='drawingMetadata'&&this.objectStore.transaction.mode==='readonly'){window.__restoreArtRead();throw Error('Art shelf could not refresh. Try opening it again.');}return original.apply(this,args);};});
  await page.getByRole('button',{name:'Save details',exact:true}).click();await page.waitForFunction(()=>document.getElementById('artStatus').textContent==='Art shelf could not refresh. Try opening it again.');
  assert.equal((await count(page)).find(item=>item.id===before.id).category,'vehicle','metadata remains saved when shelf refresh fails');
  assert.equal(await page.locator('#artStatus').getAttribute('role'),'alert','refresh error stays visible instead of false success');
  await page.evaluate(()=>window.FG.artStudio.refresh());
  // A saved drawing establishes a returning creator before any game or scene
  // exists. The presence check must not manufacture work or a dismissed tip.
  const artOnlyNotebook=await page.evaluate(()=>FG.studio.exportNotebook());
  assert.equal(artOnlyNotebook.sessions.length,0);
  assert.equal(await page.evaluate(()=>FG.creation.export().projects.length),0);
  await page.locator('#artHome').click();await waitForWelcome(page);
  assert.equal(await page.locator('#studioWelcome').isVisible(),false,'an art-only creator returns Home without the first-creation welcome');
  assert.equal(await page.locator('#studioArt').isVisible(),true,'the creator can return to saved artwork without Explore');
  await page.goto(base);await ready(page);await waitForWelcome(page);
  assert.equal(await page.locator('#studioWelcome').isVisible(),false,'default entry recognizes existing private artwork');
  await page.reload();await ready(page);await waitForWelcome(page);
  assert.equal(await page.locator('#studioWelcome').isVisible(),false,'an art-only creator remains recognized after default reload');
  assert.equal((await count(page)).length,2,'the original artwork and reversible cleanup remain available');
  assert.equal((await count(page)).find(item=>item.id===before.id).sha256,before.sha256,'reload retains the exact uploaded original');
  assert.deepEqual(await page.evaluate(()=>FG.studio.exportNotebook()),artOnlyNotebook,'art presence changes no projects, making evidence or guidance preferences');
  assert.equal(await page.evaluate(()=>FG.creation.export().projects.length),0);
  await page.locator('#studioArt').click();await page.locator('[data-art-id="'+before.id+'"]').click();
  await openAdvancedParts(page);
  // Suggestions are editable guesses. Prepare this known synthetic drawing
  // through the same visible outline controls available to the maker.
  await page.locator('.dl-advanced summary').click();
  for(const [wheel,left]of [['Back wheel',20],['Front wheel',370/6]]){
   await page.locator('[data-piece-list]').getByRole('button',{name:wheel+' · wheel',exact:true}).click();
   for(const [field,value]of Object.entries({x:left,y:235/4.2,w:110/6,h:110/4.2})){
    const input=page.locator('[data-region="'+field+'"]');await input.fill(String(value));await input.press('Tab');
   }
  }
  await page.locator('[data-piece-list]').getByRole('button',{name:'Car body · body',exact:true}).click();await page.locator('.dl-advanced summary').click();
  await page.locator('dialog.drawing-lab').screenshot({path:path.join(output,'movement-editor.png')});
  await page.locator('[data-save]').click();await page.waitForFunction(()=>document.querySelector('[data-use]')?.disabled===false);
  await page.locator('[data-close]').click();await page.locator('dialog.drawing-lab').waitFor({state:'detached'});
  await openAdvancedParts(page);
  await page.locator('[data-piece-name]').fill('My unfinished car body');await page.locator('[data-piece-name]').dispatchEvent('change');
  await page.locator('[data-close]').click();await page.locator('dialog.drawing-lab').waitFor({state:'detached'});
  await page.locator('#artResumeDraft').waitFor({state:'visible'});await openAdvancedParts(page,'#artResumeDraft');
  assert.equal(await page.locator('[data-piece-name]').inputValue(),'My unfinished car body','dedicated shelf resumes an unfinished edit even with saved versions');
  await page.locator('[data-save]').click();await page.waitForFunction(()=>document.querySelector('[data-use]')?.disabled===false);
  await page.locator('[data-close]').click();await page.locator('dialog.drawing-lab').waitFor({state:'detached'});
  await openArtMore(page);await page.locator('#artUseRally').waitFor({state:'visible'});
  const beforeRally=await page.evaluate(()=>({workspace:localStorage.getItem('family-game-factory-workspace-v2'),notebook:localStorage.getItem('family-game-factory-studio-v1')}));
  await page.evaluate(()=>{const original=Storage.prototype.setItem,before=JSON.parse(localStorage.getItem('family-game-factory-studio-v1')||'{"sessions":[]}').sessions.length;window.__restoreArtNotebook=()=>{Storage.prototype.setItem=original;};Storage.prototype.setItem=function(key,value){if(key==='family-game-factory-studio-v1'&&JSON.parse(value).sessions.length>before)throw new DOMException('Notebook quota fixture','QuotaExceededError');return original.call(this,key,value);};});
  await page.locator('#artUseRally').click();await page.waitForFunction(()=>document.getElementById('artStatus').textContent.includes('Could not save the new game. Your earlier work is unchanged.'));
  assert.deepEqual(await page.evaluate(()=>({workspace:localStorage.getItem('family-game-factory-workspace-v2'),notebook:localStorage.getItem('family-game-factory-studio-v1')})),beforeRally,'failed notebook save restores both source stores exactly without an orphan Rally game');
  await page.evaluate(()=>{window.__restoreArtNotebook();const original=IDBObjectStore.prototype.put;window.__restoreArtUsage=()=>{IDBObjectStore.prototype.put=original;};IDBObjectStore.prototype.put=function(...args){if(this.name==='usage')throw new DOMException('Usage index quota fixture','QuotaExceededError');return original.apply(this,args);};});
  await page.locator('#artUseRally').click();
  await page.waitForFunction(()=>window.FG.runtime.snapshot()?.state.drawingRigId);
  await page.evaluate(()=>window.__restoreArtUsage());
  const recovered=await page.evaluate(()=>({projects:JSON.parse(localStorage.getItem('family-game-factory-workspace-v2')).projects,sessions:JSON.parse(localStorage.getItem('family-game-factory-studio-v1')).sessions}));
  assert.equal(recovered.projects.length,1,'retry creates exactly one Rally game after the compensated save');assert.equal(recovered.sessions.filter(s=>s.projectId===recovered.projects[0].id).length,1,'failed supplementary index cannot hide or duplicate the saved game');
  const ride=await page.evaluate(()=>window.FG.runtime.snapshot().state);assert.ok(ride.drawingRigId,'Rally uses immutable selected art');
  const originalBinding=await page.evaluate(()=>JSON.parse(localStorage.getItem('family-game-factory-workspace-v2')).revisions.find(r=>r.drawingRigId)?.drawingRigId);assert.equal(originalBinding,ride.drawingRigId);
  await page.screenshot({path:path.join(output,'rally-with-my-art.png'),fullPage:true});
  await changeRallyCar(page,recovered.projects[0].id,originalBinding,before);
  await navigate(page,'#studioNavHome');await page.locator('#studioArt').click();
  await archiveAndRestore(page,before.id);
  await page.locator('[data-art-id="'+before.id+'"]').click();await page.locator('.art-detail-tools summary').click();await page.getByRole('button',{name:'Trim, turn & clean up',exact:true}).click();
  await page.locator('.art-picture').waitFor({state:'visible'});await page.locator('[data-edge="left"]').fill('10');await page.locator('[data-edge="left"]').dispatchEvent('change');
  await page.locator('[data-turn]').click();await page.locator('.art-picture [data-name]').fill('Jellybean close-up');
  await page.locator('.art-picture [data-save]').click();await page.locator('.art-picture').waitFor({state:'detached'});
  await page.waitForFunction(()=>document.activeElement?.id==='artDetailTitle');
  assert.equal(await page.locator('#artDetailTitle').textContent(),'Jellybean close-up','saving a picture returns focus to its new artwork, after the editor closes');
  const after=await count(page);assert.equal(after.length,3);const original=after.find(item=>item.id===before.id),copy=after.find(item=>item.sourceId===before.id&&item.name==='Jellybean close-up');assert.equal(original.sha256,before.sha256,'picture editing preserves original hash');assert.ok(copy&&copy.sha256!==before.sha256,'picture tools save actual transformed bytes as a distinct derivative');
  assert.equal(after.find(item=>item.id===uploaded.find(item=>item.sourceId).id).sha256,uploaded.find(item=>item.sourceId).sha256,'manual transformation also preserves the earlier automatic cleanup');
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('family-game-factory-workspace-v2')).revisions.find(r=>r.drawingRigId)?.drawingRigId),originalBinding,'picture edits leave saved ride binding unchanged');
  await openArtMore(page);await page.getByLabel('What is it?', {exact:false}).fill('Star machine');
  await page.getByRole('button',{name:'Save details',exact:true}).click();
  await page.waitForFunction(()=>document.getElementById('artStatus').textContent==='Artwork details saved.');
  const family=await count(page);
  assert.deepEqual(family.map(item=>item.semanticIdentity), ['Star machine', 'Star machine', 'Star machine']);
  assert.equal(family.find(item=>item.id===before.id).sha256,before.sha256);
  await openArtLibraryOptions(page);
  await page.locator('#artSearch').fill('star machine');
  await page.waitForFunction(()=>document.querySelectorAll('.art-card').length===3 && document.getElementById('artGrid').getAttribute('aria-busy')!=='true');
  await page.locator('#artSearch').fill('');
  await upload(page,'Mochi monster.png','character');await openArtMore(page);await page.getByLabel('Artwork collection',{exact:true}).selectOption('character');await page.getByRole('button',{name:'Save details',exact:true}).click();await page.waitForFunction(()=>document.getElementById('artStatus').textContent==='Artwork details saved.');
  await upload(page,'Moonflower.png','flower');await openArtMore(page);await page.getByLabel('Artwork collection',{exact:true}).selectOption('prop');await page.getByRole('button',{name:'Save details',exact:true}).click();await page.waitForFunction(()=>document.getElementById('artStatus').textContent==='Artwork details saved.');
  const selectedBeforeClose=await page.locator('#artDetails').getAttribute('data-drawing-id');
  await page.getByRole('button',{name:'Close artwork details'}).click();
  assert.equal(await page.evaluate(()=>document.activeElement.dataset.artId),selectedBeforeClose);
  await noOverflow(page,'library desktop');await page.screenshot({path:path.join(output,'art-library-desktop.png'),fullPage:true});
  await page.locator('[data-category="character"]').click();await page.waitForFunction(()=>document.getElementById('artGrid').getAttribute('aria-busy')!=='true');assert.equal(await page.locator('.art-card').count(),1);await page.locator('.art-card').click();
  await openAdvancedParts(page);assert.equal(await page.locator('[data-kind]').inputValue(),'character','the selected collection starts the appropriate editor');
  await page.locator('.drawing-lab [data-save]').click();await page.waitForFunction(()=>document.querySelector('.drawing-lab [data-history]')?.options.length>1&&!document.querySelector('.drawing-lab [data-history]')?.disabled);
  await page.locator('.drawing-lab [data-close]').click();await page.locator('dialog.drawing-lab').waitFor({state:'detached'});
  if(!await page.locator('#artUseScene').isVisible())await openArtMore(page);await page.locator('#artUseScene').click();await page.locator('#creationWorkspace').waitFor({state:'visible'});assert.ok((await page.locator('#creationTitle').inputValue()).includes('Mochi'),'drawing starts its own editable scene');
  assert.ok(await page.evaluate(()=>window.FG.creation.scene().actors[0].assetId.startsWith('art:rig:')),'the scene uses the selected saved character cutout');
  await page.waitForFunction(()=>document.querySelector('#creationActors canvas'));await page.screenshot({path:path.join(output,'my-art-in-create-and-code.png'),fullPage:true});
  await navigate(page,'#studioNavHome');await page.locator('#studioArt').click();await page.locator('[data-category="all"]').click();
  await openArtLibraryOptions(page);const download=page.waitForEvent('download');await page.locator('#artExport').click();const artifact=await download;assert.equal(artifact.suggestedFilename(),'my-jems-art.json');const artBundle=JSON.parse(fs.readFileSync(await artifact.path(),'utf8'));assert.equal(artBundle.drawings.length,7);assert.equal(artBundle.drawings.filter(item=>!item.sourceId).length,3,'export includes all three exact uploaded originals');assert.ok(artBundle.rigs.length>=1);
  await page.locator('.art-library-more summary').click();
  await page.setViewportSize({width:390,height:844});await noOverflow(page,'390px library');const closeIcon=await page.getByRole('button',{name:'Close artwork details'}).locator('svg').boundingBox();assert.ok(closeIcon.width>=16&&closeIcon.height>=16,'icon-only close remains visible');await page.screenshot({path:path.join(output,'art-library-phone.png'),fullPage:true});
  await page.setViewportSize({width:320,height:740});await noOverflow(page,'320px library');
  await page.locator('#artUpload').setInputFiles({name:'fake.png',mimeType:'image/png',buffer:Buffer.from('<svg onload="alert(1)"></svg>')});await page.waitForFunction(()=>document.getElementById('artStatus').classList.contains('is-error'));assert.equal((await count(page)).length,7,'invalid images add no original or cleanup record');
  await page.setViewportSize({width:1360,height:950});await page.locator('#artHome').click();const menu=page.locator('#studioProfileMenu');if(!await menu.evaluate(e=>e.open))await menu.locator('summary').click();await page.locator('#profile-choices .profile-choice').nth(1).click();await waitForWelcome(page);
  assert.equal(await page.locator('#studioWelcome').isVisible(),true,'another player’s saved artwork does not dismiss this fresh sibling’s welcome');
  await exploreWelcome(page);await page.locator('#studioArt').click();await page.locator('#artEmpty').waitFor({state:'visible'});assert.equal(await page.locator('.art-card').count(),0,'another player cannot see prior art');
  assert.deepEqual(posts,[],'private artwork makes no POST or model request');assert.deepEqual(errors,[],'no browser exceptions');
  console.log('PASS Art Studio: default navigation, upload, private shelf, truthful refresh failure, metadata/filter, recovered movement draft, notebook quota retry, optional usage-index failure, saved physical ride, device-only archive/reload/restore with exact bytes and rigs, picture transform/original preservation, cross-scene use, art export, mobile reflow, invalid image and profile isolation');
 }catch(error){if(page)await page.screenshot({path:path.join(output,'failure.png'),fullPage:true}).catch(()=>{});throw error;}
 finally{await browser.close();server.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
