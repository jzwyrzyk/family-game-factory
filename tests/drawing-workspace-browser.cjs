/* Actual application drawing controls, long fill sessions and native touch gestures.
 * Uses synthetic artwork; emulation does not establish physical iPad acceptance. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {start}=require('./browser-server.cjs');
const output=path.resolve('test-results/drawing-workspace');fs.mkdirSync(output,{recursive:true});
async function reveal(details){if(!await details.evaluate(node=>node.open))await details.locator('summary').click();}
async function location(paper,x,y){const rect=await paper.boundingBox();const size=await paper.evaluate(c=>({width:c.width,height:c.height}));return {x:rect.x+x/size.width*rect.width,y:rect.y+y/size.height*rect.height};}
async function stroke(page,paper,points){const first=await location(paper,...points[0]);await page.mouse.move(first.x,first.y);await page.mouse.down();for(const p of points.slice(1)){const next=await location(paper,...p);await page.mouse.move(next.x,next.y,{steps:3});}await page.mouse.up();}
const pixel=(paper,x,y)=>paper.evaluate((c,[x,y])=>Array.from(c.getContext('2d').getImageData(x,y,1,1).data),[x,y]);
const raster=paper=>paper.evaluate(c=>c.toDataURL());
async function readSaved(page,name){return page.evaluate(async name=>{const db=await new Promise((res,rej)=>{const request=indexedDB.open('family-private-drawings-v1');request.onsuccess=()=>res(request.result);request.onerror=()=>rej(request.error)});try{const rows=await new Promise((res,rej)=>{const r=db.transaction('drawings').objectStore('drawings').getAll();r.onsuccess=()=>res(r.result);r.onerror=()=>rej(r.error)});const item=rows.filter(row=>row.name===name).at(-1),view=new DataView(item.bytes);return {id:item.id,hash:item.sha256,sourceId:item.sourceId,sheet:JSON.parse(new TextDecoder().decode(new Uint8Array(item.bytes,41,view.getUint32(33))))};}finally{db.close();}},name);}
async function open(page,base){await page.goto(base+'?art=1');await page.locator('#artDrawButton').click();await page.locator('.drawing-paint[open]').waitFor();const help=page.locator('[data-dismiss-help]');if(await help.isVisible())await help.click();}
async function run(){
 const server=start();await new Promise(r=>server.listening?r():server.once('listening',r));
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox']});
 const base='http://127.0.0.1:'+server.address().port+'/arcade/';
 try{
  const context=await browser.newContext({viewport:{width:1366,height:900},hasTouch:true}),page=await context.newPage(),errors=[],posts=[];
  page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()==='POST')posts.push(r.url())});await page.route('**/factory-config.json',r=>r.abort());
  await open(page,base);
  const editor=page.locator('.drawing-paint'),paper=editor.locator('[data-paper]');
  async function choose(tool){const button=editor.locator('[data-tool="'+tool+'"]');if(!await button.isVisible())await reveal(editor.locator('[data-more-tools]'));await button.click();}
  assert.deepEqual(await editor.locator('.dp-basic-tools button').allTextContents(),['Draw','Erase','Fill']);
  assert.equal(await editor.locator('[data-size]').count(),5);assert.equal(await editor.locator('[data-colors]').count(),1);
  assert.equal(await editor.locator('[data-more-tools]').evaluate(el=>el.open),false);
  assert.deepEqual(await pixel(paper,0,0),[0,0,0,0],'new paper has a transparent source and white display backing');
  await choose('rectangle');await stroke(page,paper,[[200,100],[700,450]]);
  await choose('fill');await editor.getByRole('button',{name:'Berry',exact:true}).click();await stroke(page,paper,[[450,280]]);
  assert.deepEqual(await pixel(paper,450,280),[219,86,121,255]);assert.equal((await pixel(paper,20,20))[3],0);
  for(let index=0;index<60;index++){await editor.getByRole('button',{name:index%2?'Berry':'Teal',exact:true}).click();await stroke(page,paper,[[450,280]]);}
  const beforeNoops=await raster(paper);
  for(let index=0;index<30;index++)await stroke(page,paper,[[450,280]]);
  assert.equal(await raster(paper),beforeNoops,'same-color fills are no-ops');
  assert.equal(await editor.locator('[data-message]').textContent(),'');
  await choose('eraser');await stroke(page,paper,[[440,280],[470,280]]);assert.equal((await pixel(paper,450,280))[3],0);
  const erased=await raster(paper);await editor.locator('[data-undo]').click();assert.equal(await raster(paper),beforeNoops);
  await editor.locator('[data-redo]').click();assert.equal(await raster(paper),erased);
  await editor.locator('[data-undo]').click();
  // Native second-touch onset must cancel Fill and must not start ink when the
  // first finger is released. Pan/zoom changes only the view, not stored marks.
  await choose('fill');await editor.getByRole('button',{name:'Tangerine',exact:true}).click();
  const cdp=await context.newCDPSession(page),center=await location(paper,450,280),beforePinch=await raster(paper);
  const point=(id,x,y)=>({id,x,y,radiusX:3,radiusY:3,force:.5});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[point(1,center.x-35,center.y)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[point(1,center.x-35,center.y),point(2,center.x+35,center.y)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[point(1,center.x-75,center.y-8),point(2,center.x+75,center.y+8)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[point(2,center.x+75,center.y+8)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[point(2,center.x+95,center.y+20)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  assert.ok(parseInt(await editor.locator('[data-zoom]').textContent())>150,'native pinch zooms the drawing');
  assert.equal(await raster(paper),beforePinch,'pinch, pan and leftover finger never paint or fill');
  const zoomBeforeThird=parseInt(await editor.locator('[data-zoom]').textContent());
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[point(4,center.x-80,center.y)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[point(4,center.x-80,center.y),point(5,center.x,center.y)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[point(4,center.x-80,center.y),point(5,center.x,center.y),point(6,center.x+80,center.y)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[point(5,center.x,center.y),point(6,center.x+80,center.y)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[point(5,center.x+1,center.y),point(6,center.x+80,center.y)]});
  assert.ok(Math.abs(parseInt(await editor.locator('[data-zoom]').textContent())-zoomBeforeThird)<10,'lifting a third finger rebases the pinch without a zoom jump');
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  assert.equal(await raster(paper),beforePinch);
  await choose('brush');await editor.getByRole('button',{name:'White',exact:true}).click();
  const at=await location(paper,450,280);await page.touchscreen.tap(at.x,at.y);
  assert.deepEqual(await pixel(paper,450,280),[255,255,255,255],'zoomed finger maps to source artwork coordinates');
  const beforeCancel=await raster(paper),cancelAt=await location(paper,420,250);
  await editor.getByRole('button',{name:'Cherry',exact:true}).click();
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[point(3,cancelAt.x,cancelAt.y)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[point(3,cancelAt.x+40,cancelAt.y+30)]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchCancel',touchPoints:[]});
  assert.equal(await raster(paper),beforeCancel,'cancelled touch restores the exact prior page');
  await editor.locator('[data-fit]').click();assert.equal(await editor.locator('[data-zoom]').textContent(),'100%');
  await editor.locator('[data-zoom-in]').click();assert.equal(await editor.locator('[data-zoom]').textContent(),'150%');await editor.locator('[data-fit]').click();
  assert.equal(await paper.evaluate(c=>getComputedStyle(c).touchAction),'none');
  // More than the old per-stroke ceiling continues drawing; a long gesture
  // can use several exact source segments while remaining one Undo action.
  await choose('brush');const beforeLong=await raster(paper),penStart=await location(paper,25,25);
  await paper.evaluate(c=>c.parentElement.addEventListener('pointerdown',event=>{window.longStrokePointer=event.pointerId;},{once:true,capture:true}));
  await cdp.send('Input.dispatchMouseEvent',{type:'mousePressed',...penStart,button:'left',buttons:1,clickCount:1,pointerType:'pen',force:.2});
  await paper.evaluate(c=>{const b=c.getBoundingClientRect();for(let index=0;index<8500;index++)c.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,pointerId:window.longStrokePointer,pointerType:'pen',buttons:1,pressure:index%2?.8:.2,clientX:b.x+(25+index%155)/c.width*b.width,clientY:b.y+(25+Math.floor(index/155)%120)/c.height*b.height}));});
  await cdp.send('Input.dispatchMouseEvent',{type:'mouseReleased',...penStart,button:'left',buttons:0,pointerType:'pen'});
  const afterLong=await raster(paper);assert.notEqual(afterLong,beforeLong);
  await editor.locator('[data-undo]').click();assert.equal(await raster(paper),beforeLong,'one Undo removes the entire long gesture');
  await editor.locator('[data-redo]').click();assert.equal(await raster(paper),afterLong,'Redo preserves every retained segment');
  const beforeRotation=await raster(paper);await page.setViewportSize({width:820,height:1180});await page.waitForTimeout(100);
  assert.equal(await raster(paper),beforeRotation,'rotation changes the view without clearing pixels or source orientation');
  // Optional naming does not occupy the canvas until requested.
  await reveal(editor.locator('[data-options]'));await editor.locator('[data-title]').fill('Tablet fill regression');await editor.locator('[data-options] summary').click();
  await editor.locator('[data-save]').click();await editor.waitFor({state:'detached'});
  const kept=await readSaved(page,'Tablet fill regression');assert.equal(kept.sheet.marks.filter(mark=>mark.tool==='fill').length,61,'thirty no-op taps consumed zero editable marks');
  assert.equal(kept.sheet.transparent,true);assert.ok(kept.sheet.marks.some(mark=>mark.tool==='brush'));assert.ok(kept.sheet.marks.reduce((total,mark)=>total+mark.points.length,0)>8500,'long touch/pen input is not truncated');assert.ok(kept.sheet.marks.some(mark=>mark.points.some(point=>point.p>0)),'pen pressure remains in the exact editable source');
  await page.reload();await page.locator('[data-art-id="'+kept.id+'"]').click();await page.getByRole('button',{name:'Keep drawing',exact:true}).click();
  await editor.waitFor();const reopened=await raster(paper);await editor.locator('[data-undo]').click();assert.notEqual(await raster(paper),reopened);await editor.locator('[data-redo]').click();assert.equal(await raster(paper),reopened,'saved long fill session reopens with exact pixels and undoable marks');
  await paper.press('Enter');await reveal(editor.locator('[data-options]'));await editor.locator('[data-title]').fill('Tablet fill revision');await editor.locator('[data-options] summary').click();
  await editor.locator('[data-save]').click();await editor.waitFor({state:'detached'});
  const revision=await readSaved(page,'Tablet fill revision');assert.equal(revision.sourceId,kept.id);assert.equal((await readSaved(page,'Tablet fill regression')).hash,kept.hash,'later editing preserves original bytes');
  await cdp.detach();assert.deepEqual(errors,[]);assert.deepEqual(posts,[]);await context.close();

  for(const [name,width,height] of [['tablet-portrait',820,1180],['tablet-landscape',1180,820],['phone',390,844],['desktop',1440,900]]){
   const ctx=await browser.newContext({viewport:{width,height},hasTouch:true}),view=await ctx.newPage();await view.route('**/factory-config.json',r=>r.abort());await open(view,base);
   const dialog=view.locator('.drawing-paint'),drawing=dialog.locator('[data-paper]');
   const dimensions=await drawing.evaluate(c=>({width:c.width,height:c.height}));
   await stroke(view,drawing,[[dimensions.width*.3,dimensions.height*.3],[dimensions.width*.7,dimensions.height*.3],[dimensions.width*.7,dimensions.height*.7],[dimensions.width*.3,dimensions.height*.7],[dimensions.width*.3,dimensions.height*.3]]);
   await dialog.getByRole('button',{name:'Teal',exact:true}).click();await dialog.locator('[data-tool=fill]').click();await stroke(view,drawing,[[dimensions.width*.5,dimensions.height*.5]]);
   for(const selector of ['[data-save]','[data-undo]','[data-redo]','[data-tool=fill]','[data-fit]']){
    const box=await dialog.locator(selector).boundingBox();assert.ok(box&&box.y>=0&&box.y+box.height<=height+1,name+' '+selector+' is within viewport');
   }
   const viewport=await dialog.locator('[data-viewport]').boundingBox();assert.ok(viewport.height>height*.42,name+' gives the paper meaningful working space');
   assert.ok(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth+1),name+' avoids horizontal page scrolling');
   await view.screenshot({path:path.join(output,name+'.png')});
   await ctx.close();
  }
  console.log('PASS simple tools and palette,61 real recolors+30 no-op taps, native pinch/cancel/zoom/rotation, exact Save/reopen/revision and four viewport layouts.');
 }finally{await browser.close();await new Promise(r=>server.close(r));}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
