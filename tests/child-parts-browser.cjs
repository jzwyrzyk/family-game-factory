const assert=require('node:assert/strict');
const http=require('node:http');
const fs=require('node:fs');
const {build}=require('esbuild');
const {chromium}=require('playwright');

(async()=>{
 const bundle=await build({stdin:{contents:`export {openChildParts} from './src/drawing/child-parts';
 export {saveDrawing,drawing} from './src/assets/private-drawings';export {listRigs} from './src/drawing/store';
 export {assemblyLayers} from './src/drawing/segmentation';export {exportArtBundle,validateArtBundle} from './src/drawing/transfer';`,resolveDir:process.cwd()},
  bundle:true,write:false,format:'iife',globalName:'childPartsTest',platform:'browser',define:{'import.meta.env.MODE':'"test"'},outfile:'test-results/child-parts-contract.js'});
 const script=bundle.outputFiles.find(file=>file.path.endsWith('.js')).text;
 const css=fs.readFileSync('src/design-system/tokens.css','utf8')+'\n'+bundle.outputFiles.filter(file=>file.path.endsWith('.css')).map(file=>file.text).join('\n');
 const server=http.createServer((req,res)=>{res.setHeader('Content-Type','text/html');res.end('<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><button id="open">Open movement</button></body></html>');}).listen(0,'127.0.0.1');
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox']});
 fs.mkdirSync('test-results',{recursive:true});
 try{
  for(const viewport of [{width:1024,height:768},{width:820,height:1180},{width:390,height:844}]){
   const context=await browser.newContext({viewport,hasTouch:true}),page=await context.newPage(),errors=[];
   page.on('pageerror',error=>errors.push(error.message));
   await page.goto('http://127.0.0.1:'+server.address().port);await page.addStyleTag({content:css});await page.addScriptTag({content:script});
   await page.evaluate(async()=>{
    window.owner='child-a';window.saved=[];window.FG={store:{current:()=>({id:window.owner})}};
    const paper=document.createElement('canvas');paper.width=paper.height=300;const c=paper.getContext('2d');
    c.beginPath();for(let i=0;i<10;i++){const angle=-Math.PI/2+i*Math.PI/5,r=i%2?60:138;const x=150+Math.cos(angle)*r,y=150+Math.sin(angle)*r;i?c.lineTo(x,y):c.moveTo(x,y);}c.closePath();c.fillStyle='#f0b432';c.fill();
    c.fillStyle='white';c.beginPath();c.arc(137,130,9,0,2*Math.PI);c.fill();
    c.fillStyle='#202b39';c.beginPath();c.arc(138,130,3,0,2*Math.PI);c.fill();
    const png=await new Promise(resolve=>paper.toBlob(resolve,'image/png'));
    window.source=await childPartsTest.saveDrawing('child-a','My star',png,undefined,()=>true,'character');window.sourceBytes=Array.from(new Uint8Array(source.bytes));
    window.openParts=options=>childPartsTest.openChildParts('child-a',source,()=>owner==='child-a',rig=>saved.push(rig),options);
    await openParts();
   });
   const dialog=page.locator('#artChildParts'),canvas=dialog.locator('[data-cp-canvas]');await dialog.waitFor({state:'visible'});
   const point=async(x,y,zoom=1)=>{await canvas.scrollIntoViewIfNeeded();const b=await canvas.boundingBox(),size=Math.min(b.width-24,b.height-24)*zoom;return {x:b.x+b.width/2+(x-.5)*size,y:b.y+b.height/2+(y-.5)*size};};
   const lasso=async(points)=>{const positions=[];for(const p of points)positions.push(await point(...p));await page.mouse.move(positions[0].x,positions[0].y);await page.mouse.down();for(const p of positions.slice(1))await page.mouse.move(p.x,p.y,{steps:5});await page.mouse.up();};
   await lasso([[.02,.28],[.4,.28],[.4,.53],[.02,.53],[.02,.28]]);
   await page.waitForFunction(()=>document.querySelector('#artChildParts').dataset.partCount==='1');
   assert.equal(await dialog.locator('[data-cp-part]').count(),1);
   await dialog.locator('[data-cp-close]').click();await dialog.waitFor({state:'detached'});
   await page.evaluate(()=>openParts());await dialog.waitFor({state:'visible'});
   assert.equal(await dialog.getAttribute('data-part-count'),'1','close/reopen resumes real stored draft');

   // A second finger turns the entire action into navigation, never another cutout.
   await dialog.locator('[data-cp-add]').click();
   const session=await context.newCDPSession(page),a=await point(.65,.30),b=await point(.88,.50);
   await session.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[a]});
   await session.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:a.x+8,y:a.y+10}]});
   await session.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:a.x+8,y:a.y+10},b]});
   await session.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:a.x-12,y:a.y-8},{x:b.x+12,y:b.y+8}]});
   await session.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[b]});
   await session.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await session.detach();
   assert.equal(await dialog.getAttribute('data-part-count'),'1','pinch creates no ghost limb');
   await dialog.locator('[data-cp-zoom=fit]').click();

   // Two taps offer the same region action without drawing a path.
   const first=await point(.60,.28),last=await point(.98,.53);await page.touchscreen.tap(first.x,first.y);await page.touchscreen.tap(last.x,last.y);
   await page.waitForFunction(()=>document.querySelector('#artChildParts').dataset.partCount==='2');
   await dialog.locator('[data-cp-undo]').click();assert.equal(await dialog.getAttribute('data-part-count'),'1');
   await dialog.locator('[data-cp-redo]').click();assert.equal(await dialog.getAttribute('data-part-count'),'2');
   await dialog.locator('[data-cp-preview]').click();
   assert.equal(await dialog.getAttribute('data-preview'),'true');
   const still=await canvas.evaluate(node=>node.toDataURL());
   await page.waitForFunction(before=>document.querySelector('[data-cp-canvas]').toDataURL()!==before,still);
   await dialog.locator('[data-cp-preview]').click();
   assert.equal(await dialog.getAttribute('data-preview'),'false');
   assert.ok(await dialog.evaluate(node=>node.scrollWidth<=node.clientWidth+1),'no horizontal overflow at '+viewport.width);
   assert.equal(await dialog.locator('input[type=number]').count(),0);
   await page.screenshot({path:`test-results/child-parts-${viewport.width}.png`});

   if(viewport.width===1024){
    // Force a real IndexedDB write failure, retain the editor and all parts, then retry.
    await page.evaluate(()=>{const add=IDBObjectStore.prototype.add;window.restoreAdd=()=>{IDBObjectStore.prototype.add=add;};IDBObjectStore.prototype.add=function(...args){if(this.name==='rigs')throw new DOMException('Synthetic save failure','QuotaExceededError');return add.apply(this,args);};});
    await dialog.locator('[data-cp-save]').click();await page.waitForFunction(()=>document.querySelector('[data-cp-status]')?.textContent.includes('Could not save yet'));
    assert.equal(await dialog.getAttribute('data-part-count'),'2');assert.equal(await page.evaluate(()=>saved.length),0);
    await page.evaluate(()=>restoreAdd());
   }
   await dialog.locator('[data-cp-save]').click();await dialog.waitFor({state:'detached'});
   const result=await page.evaluate(async()=>{
    const retained=await childPartsTest.drawing('child-a',source.id),rig=saved.at(-1);
    const image=await createImageBitmap(new Blob([retained.bytes],{type:retained.mime})),canvas=document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;canvas.getContext('2d').drawImage(image,0,0);image.close();
    const sourcePixels=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
    const layers=childPartsTest.assemblyLayers(canvas,rig.assembly),composite=document.createElement('canvas');composite.width=canvas.width;composite.height=canvas.height;const ctx=composite.getContext('2d');
    for(const part of rig.assembly.pieces){const r=part.region;ctx.drawImage(layers.get(part.id),r.x*canvas.width,r.y*canvas.height,r.w*canvas.width,r.h*canvas.height);}
    const output=ctx.getImageData(0,0,canvas.width,canvas.height).data;
    let different=0;for(let i=0;i<sourcePixels.length;i++)if(sourcePixels[i]!==output[i])different++;
    const body=layers.get('body').getContext('2d').getImageData(0,0,300,300).data;
    const leftTipAlpha=body[(110*300+30)*4+3],rightTipAlpha=body[(110*300+270)*4+3];
    const exported=await childPartsTest.exportArtBundle('child-a'),checked=await childPartsTest.validateArtBundle(exported);
    return {sameBytes:JSON.stringify(sourceBytes)===JSON.stringify(Array.from(new Uint8Array(retained.bytes))),different,leftTipAlpha,rightTipAlpha,
      regions:rig.assembly.pieces.map(piece=>({region:piece.region,layer:[layers.get(piece.id).width,layers.get(piece.id).height]})),
      sample:Array.from({length:sourcePixels.length/4},(_,i)=>i).filter(i=>[0,1,2,3].some(k=>sourcePixels[i*4+k]!==output[i*4+k])).slice(0,5).map(i=>({x:i%300,y:Math.floor(i/300),source:Array.from(sourcePixels.slice(i*4,i*4+4)),output:Array.from(output.slice(i*4,i*4+4))})),
      polygonCount:checked.rigs[0].assembly.pieces.filter(piece=>piece.outline).length,sourceHash:retained.sha256,rigHash:rig.assembly.sourceSha256};
   });
   if(result.different)console.log(JSON.stringify(result));
   assert.equal(result.sameBytes,true);assert.equal(result.different,0,'all RGBA pixels reassemble exactly at rest');
   assert.equal(result.leftTipAlpha,0);assert.equal(result.rightTipAlpha,0,'body has no ghost arms');
   assert.equal(result.polygonCount,2,'portable backup preserves both editable polygons');assert.equal(result.sourceHash,result.rigHash);
   await page.evaluate(()=>openParts({rigId:saved[0].id}));await dialog.waitFor({state:'visible'});
   assert.equal(await dialog.getAttribute('data-part-count'),'2','saved parts reopen intact');
   if(viewport.width===1024){
    await page.evaluate(()=>{
      const put=IDBObjectStore.prototype.put;
      window.restoreDraftWrites=()=>{IDBObjectStore.prototype.put=put;};
      IDBObjectStore.prototype.put=function(...args){
        if(this.name==='drafts')throw new DOMException('Draft quota fixture','QuotaExceededError');
        return put.apply(this,args);
      };
    });
    await dialog.locator('[data-cp-more] summary').click();
    await dialog.locator('[data-cp-part]').first().click();
    await dialog.locator('[data-cp-remove]').click();
    await page.keyboard.press('Escape');
    const recovery=dialog.locator('[data-movement-recovery]');
    await recovery.waitFor({state:'visible'});
    const receipt=page.waitForEvent('download');
    await recovery.getByRole('button',{name:'Download my changes'}).click();
    const file=await receipt;
    const copy=JSON.parse(fs.readFileSync(await file.path(),'utf8'));
    await page.evaluate(bundle=>childPartsTest.validateArtBundle(bundle),copy);
    assert.equal(copy.drafts.length,1);
    assert.equal(copy.drafts[0].assembly.pieces.length,2);
    assert.equal(copy.drafts[0].parentId,copy.rigs[0].id);
    page.once('dialog',prompt=>prompt.accept());
    await recovery.getByRole('button',{name:'Leave editor'}).click();
    await dialog.waitFor({state:'detached'});
    await page.evaluate(()=>{restoreDraftWrites();return openParts({rigId:saved[0].id});});
    assert.equal(await dialog.getAttribute('data-part-count'),'2','prior version survives explicit leave');
   }
   await page.evaluate(()=>{window.owner='child-b';window.dispatchEvent(new Event('factory-profile'));});
   await dialog.waitFor({state:'detached'});assert.equal(await page.evaluate(()=>saved.length),1,'profile switch creates no new saved version');
   assert.deepEqual(errors,[]);await context.close();
   console.log('Child parts actual canvas, draft, save, pixels, backup and touch passed at '+viewport.width+'×'+viewport.height);
  }
 }finally{await browser.close();server.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
