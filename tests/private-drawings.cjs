const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const output=path.resolve('test-results/private-drawings');fs.mkdirSync(output,{recursive:true});

async function originals(page){return page.evaluate(async()=>{
 const db=await new Promise((resolve,reject)=>{const r=indexedDB.open('family-private-drawings-v1');r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
 try{return await new Promise((resolve,reject)=>{const r=db.transaction('drawings').objectStore('drawings').getAll();r.onsuccess=()=>resolve(r.result.filter(row=>row.owner===FG.store.current().id).map(row=>{const {archived,updatedAt,...original}=row;return {...original,bytes:Array.from(new Uint8Array(row.bytes)),...(row.preview?{preview:Array.from(new Uint8Array(row.preview))}:{})};}));r.onerror=()=>reject(r.error);});}finally{db.close();}
});}

async function rejectStaleExport(page,boundary){
 const downloads=[],observe=download=>downloads.push(download.suggestedFilename());page.on('download',observe);
 try{
  const result=await page.evaluate(boundary=>{
   const card=[...document.querySelectorAll('#drawingList article')].find(card=>card.querySelector('h3')?.textContent==='My robot');
   const captured=[...card.querySelectorAll('button')].find(button=>button.textContent==='Export original'),handler=captured.onclick;
   window.__staleDrawingExport=captured;
   const attempts=[],nativeClick=HTMLAnchorElement.prototype.click,owner=FG.store.current().id;
   HTMLAnchorElement.prototype.click=function(){attempts.push(this.download);return nativeClick.call(this);};
   try{
    if(boundary==='profile'){
     document.querySelectorAll('.profile-choice')[1].click();
     if(FG.store.current().id===owner)throw Error('The export fixture did not switch profiles.');
    }else{
     document.querySelector('nav [data-page="home"]').click();
     if(!document.getElementById('page-creations').classList.contains('hidden'))throw Error('The export fixture did not leave My Creations.');
    }
    if(boundary==='profile'){
     if(captured.isConnected||document.querySelectorAll('#drawingList article').length!==0)throw Error('Profile change must immediately clear the former child’s private cards.');
    }else if(!captured.isConnected)throw Error('The route fixture must exercise the retained hidden card before its next render.');
    handler.call(captured,new MouseEvent('click'));
    if(boundary==='profile')document.querySelectorAll('.profile-choice')[0].click();
    else document.querySelector('nav [data-page="creations"]').click();
    if(FG.store.current().id!==owner)throw Error('The export fixture did not restore its original profile.');
    handler.call(captured,new MouseEvent('click'));
    return attempts;
   }finally{HTMLAnchorElement.prototype.click=nativeClick;}
  },boundary);
  assert.deepEqual(result,[],boundary+' invalidation blocks the old handler, including after returning to the same child/page');
  await page.waitForFunction(()=>{const list=document.getElementById('drawingList');return !list.contains(window.__staleDrawingExport)&&list.querySelectorAll('article').length===2;});
  assert.deepEqual(downloads,[],boundary+' invalidation must not download captured original bytes');
  await page.evaluate(()=>delete window.__staleDrawingExport);
 }finally{page.off('download',observe);}
}

async function checkDrawings(browser,url,originalFirst){
 const page=await browser.newPage(),sent=[],errors=[];
 const order=originalFirst?'original-first':'cutout-first';
 page.on('request',request=>{if(request.method()==='POST')sent.push(request.url());});
 page.on('pageerror',error=>errors.push(error.message));
 page.on('dialog',dialog=>dialog.accept());
 try{
  await page.goto(url);await page.waitForFunction(()=>window.FG?.drawings);
  await page.getByRole('navigation').getByRole('button',{name:'My Creations',exact:true}).click();
  const cards=page.locator('#drawingList article');
  const card=name=>cards.filter({has:page.getByRole('heading',{name,exact:true})});
  const original=card('My robot'),cutout=card('My robot cutout');
  // IndexedDB returns primary-key order, not upload order. Bound only the two
  // image IDs so both legitimate orders exercise the same visible controls.
  const low='10000000-0000-4000-8000-000000000001',high='f0000000-0000-4000-8000-000000000002';
  await page.evaluate(ids=>{
   const randomUUID=crypto.randomUUID.bind(crypto);
   crypto.randomUUID=()=>{const id=ids.shift();if(!ids.length)crypto.randomUUID=randomUUID;return id;};
  },originalFirst?[low,high]:[high,low]);
  const png=await page.evaluate(()=>{
   const canvas=document.createElement('canvas');canvas.width=40;canvas.height=60;
   const context=canvas.getContext('2d');context.fillStyle='purple';context.fillRect(0,0,40,60);
   context.fillStyle='yellow';context.fillRect(10,10,20,20);return canvas.toDataURL().split(',')[1];
  });
  await page.setInputFiles('#drawingUpload',{name:'My robot.png',mimeType:'image/png',buffer:Buffer.from(png,'base64')});
  await original.locator('img').waitFor();assert.equal(await cards.count(),1);
  await original.getByRole('button',{name:'Trim, turn & clean up',exact:true}).click();
  const editor=page.locator('dialog.art-picture');await editor.waitFor({state:'visible'});
  for(const edge of ['top','bottom']){const trim=editor.locator('[data-edge="'+edge+'"]');await trim.fill('17');await trim.dispatchEvent('change');}
  await editor.locator('[data-name]').fill('My robot cutout');
  assert.equal(await cards.count(),1,'opening and previewing Picture tools creates no derivative');
  await editor.locator('[data-save]').click();await editor.waitFor({state:'detached'});
  await cutout.waitFor();assert.equal(await cards.count(),2);
  assert.equal(await cards.first().getByRole('heading').textContent(),originalFirst?'My robot':'My robot cutout',order+' exercises the intended IndexedDB order');
  const kept=await originals(page),source=kept.find(row=>row.name==='My robot'),derivative=kept.find(row=>row.name==='My robot cutout');
  assert.deepEqual(Buffer.from(source.bytes),Buffer.from(png,'base64'),'Picture tools preserve every original byte');
  assert.equal(derivative.sourceId,source.id);assert.equal(derivative.sourceSha256,source.sha256);
  assert.deepEqual(derivative.pictureTransform,{schema:'jems.picture-transform.v1',left:0,top:17,right:0,bottom:17,turns:0,flip:false,paper:false,smooth:false},'the legacy entry retains the same bounded transform recipe as My Art');
  await original.getByRole('button',{name:'Use on build body',exact:true}).click();
  await page.evaluate(()=>FG.app.openGame('gum',{config:{qualityVersion:0,originalRules:true,highlightMatches:false,extraDecoys:0}}));
  await page.getByRole('button',{name:'Add Bottle',exact:true}).click();
  await page.waitForSelector('[data-part=body] img');
  await page.waitForFunction(()=>document.querySelector('[data-part=body] img')?.naturalWidth>0);
  assert.deepEqual(await page.locator('[data-part=body] img').evaluate(image=>[image.naturalWidth,image.naturalHeight]),[40,60],'the construction uses the original, not the square cutout');
  await page.reload();await page.waitForFunction(()=>window.FG?.drawings);
  await page.getByRole('navigation').getByRole('button',{name:'My Creations',exact:true}).click();
  await original.locator('img').waitFor();assert.equal(await cards.count(),2);
  await page.locator('.profile-choice').nth(1).click();
  await page.waitForFunction(()=>document.querySelectorAll('#drawingList article').length===0);
  await page.locator('.profile-choice').first().click();
  await cutout.waitFor();assert.equal(await cards.count(),2);
  await rejectStaleExport(page,'profile');
  await rejectStaleExport(page,'route');
  const download=page.waitForEvent('download');
  await original.getByRole('button',{name:'Export original',exact:true}).click();
  const exported=await download;assert.equal(exported.suggestedFilename(),'my-drawing.png');
  const stream=await exported.createReadStream(),chunks=[];
  for await(const chunk of stream)chunks.push(chunk);
  assert.deepEqual(Buffer.concat(chunks),Buffer.from(png,'base64'),'export retains the exact original pixels');
  // A child can tidy either record without destroying the only local copy.
  assert.equal(await page.getByRole('button',{name:'Delete drawing',exact:true}).count(),0);
  assert.match(await page.locator('#drawingArchiveHelp').textContent(),/For parents → Privacy & data/);
  const decoration=await page.evaluate(()=>FG.store.current().drawingAssetId);
  await original.getByRole('button',{name:'Archive picture',exact:true}).click();
  await original.waitFor({state:'detached'});assert.equal(await cards.count(),1);
  assert.deepEqual(await originals(page),kept,'archiving a referenced original retains exact bytes and derivative lineage');
  assert.equal(await page.evaluate(()=>FG.store.current().drawingAssetId),decoration,'archiving preserves the saved construction choice');
  await page.locator('#drawingShowArchive').click();await original.waitFor();assert.equal(await cutout.count(),0);
  if(originalFirst){
   await original.screenshot({path:path.join(output,'archived-original-desktop.png')});
   await page.setViewportSize({width:390,height:844});await original.screenshot({path:path.join(output,'archived-original-phone.png')});
   await page.setViewportSize({width:1280,height:720});
  }
  await original.getByRole('button',{name:'Restore to My drawings',exact:true}).click();await original.waitFor({state:'detached'});
  await page.locator('#drawingShowArchive').click();await original.waitFor();await cutout.waitFor();
  await cutout.getByRole('button',{name:'Archive picture',exact:true}).click();await cutout.waitFor({state:'detached'});
  assert.equal(await original.count(),1,'archiving the cutout keeps its original available');
  await page.locator('#drawingShowArchive').click();await cutout.waitFor();
  await cutout.getByRole('button',{name:'Restore to My drawings',exact:true}).click();await cutout.waitFor({state:'detached'});
  await page.locator('#drawingShowArchive').click();await original.waitFor();await cutout.waitFor();
  assert.deepEqual(await originals(page),kept,'both archive/restore orders preserve all original and derivative bytes');
  await page.setInputFiles('#drawingUpload',{name:'bad.png',mimeType:'image/png',buffer:Buffer.from('<svg onload="alert(1)"></svg>')});
  await page.waitForFunction(()=>document.getElementById('drawingStatus').textContent.includes('not a supported'));
  assert.equal(await cards.count(),2);assert.deepEqual(sent,[]);assert.deepEqual(errors,[]);
  console.log('PASS private drawings '+order+': canonical picture editor and retained recipe, exact original export, stale profile/page export blocked, build decoration, scoped reload, reversible archive/restore, bad bytes rejected, no network uploads');
 }finally{await page.close();}
}

(async()=>{
 const server=require('./browser-server.cjs').start();
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox']});
 try{
  const url=`http://127.0.0.1:${server.address().port}/arcade/?arcade=1`;
  for(const originalFirst of [true,false])await checkDrawings(browser,url,originalFirst);
 }finally{await browser.close();server.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
