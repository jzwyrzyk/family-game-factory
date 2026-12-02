/* Real codecs, original/derivative storage, and child background controls.
 * Synthetic artwork only. Browser touch emulation is not physical-device acceptance. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {build} = require('esbuild');
const {chromium} = require('playwright');
const {start} = require('./browser-server.cjs');

const output = path.resolve('test-results/tablet-art-journey');
const browserOptions = {headless:true, executablePath:process.env.CHROMIUM_PATH, args:['--no-sandbox']};
const pixel = (canvas,x,y) => canvas.evaluate((c,[x,y])=>Array.from(c.getContext('2d').getImageData(x,y,1,1).data),[x,y]);
const savedControlsInView = page => page.waitForFunction(()=>{
  const done=document.querySelector('[data-art-done]'),move=document.querySelector('.art-kept-options #artEditMovement'),keep=document.querySelector('.art-kept-options #artKeepDrawing');
  return [done,move,keep].every(button=>{if(!button)return false;const r=button.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight;});
},undefined,{timeout:5000});

const keptPicture=(page,id)=>page.evaluate(id=>new Promise((resolve,reject)=>{
  const request=indexedDB.open('family-private-drawings-v1');
  request.onerror=()=>reject(request.error);
  request.onsuccess=()=>{
    const db=request.result,read=db.transaction('drawings').objectStore('drawings').get(id);
    read.onerror=()=>{db.close();reject(read.error);};
    read.onsuccess=()=>{db.close();const image=read.result;resolve({...image,bytes:Array.from(new Uint8Array(image.bytes)),preview:undefined});};
  };
}),id);

async function touchAt(page,canvas,x,y) {
  await canvas.scrollIntoViewIfNeeded();
  const box = await canvas.boundingBox();
  const size = await canvas.evaluate(c=>({width:c.width,height:c.height}));
  assert.ok(box && box.width && box.height,'the artwork surface is usable');
  const session = await page.context().newCDPSession(page);
  const point = {x:box.x+x/size.width*box.width,y:box.y+y/size.height*box.height};
  try {
    await session.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{...point,id:1}]});
    await session.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  } finally { await session.detach(); }
}

async function backgroundGestures(page,editor,canvas) {
  await canvas.scrollIntoViewIfNeeded();
  await editor.locator('[data-restore]').click();
  const before=await canvas.evaluate(c=>c.toDataURL());
  assert.equal(await editor.locator('[data-undo]').isDisabled(),true);
  const bounds=await editor.locator('.art-bg-viewport').boundingBox(),art=await canvas.boundingBox();
  assert.ok(bounds&&art&&art.y>bounds.y+16,'the fixture has a visible margin above the fitted artwork');
  const session=await page.context().newCDPSession(page);
  const flush=()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(resolve)));
  const transform=()=>canvas.evaluate(c=>{const m=new DOMMatrix(getComputedStyle(c).transform);return {scale:m.a,x:m.e,y:m.f};});
  try {
    const margin={id:1,x:bounds.x+bounds.width/2,y:bounds.y+8};
    await session.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[margin]});
    await session.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await flush();
    assert.equal(await canvas.evaluate(c=>c.toDataURL()),before,'a margin tap never restores unrelated edge pixels');
    assert.equal(await editor.locator('[data-undo]').isDisabled(),true,'a margin tap creates no background edit');

    const center={x:bounds.x+bounds.width/2,y:bounds.y+bounds.height/2};
    let a={id:1,x:center.x-60,y:center.y},b={id:2,x:center.x+60,y:center.y};
    await session.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[a]});
    await session.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[a,b]});
    a={...a,x:center.x-90};b={...b,x:center.x+90};
    await session.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[a,b]});await flush();
    const zoomed=await transform();assert.ok(zoomed.scale>1.4&&zoomed.scale<1.6,'the real two-finger gesture zooms the artwork');
    let c={id:3,x:center.x+70,y:center.y+120};
    await session.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[a,b,c]});
    await session.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[b,c]});
    c={...c,x:c.x+1};
    await session.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[b,c]});await flush();
    const replaced=await transform();
    assert.ok(Math.abs(replaced.scale-zoomed.scale)<.03,'replacing the first finger with the third preserves pinch scale');
    assert.ok(Math.abs(replaced.x-zoomed.x)<2&&Math.abs(replaced.y-zoomed.y)<2,'the surviving touch pair does not jump the artwork');
    await session.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await flush();
    assert.equal(await canvas.evaluate(c=>c.toDataURL()),before,'a three-finger pinch never paints or removes pixels');
    assert.equal(await editor.locator('[data-undo]').isDisabled(),true,'gesture cancellation never creates an edit to undo');
  } finally { await session.detach(); }
  await editor.locator('[data-fit]').click();
}

async function fixtureServer() {
  const built = await build({stdin:{contents:`
    export {automaticCutout,editBackground} from './src/drawing/background-editor';
    export {parsePictureTransform,createPictureTransformBase,renderPictureTransform} from './src/drawing/picture-transform';
    export {saveDrawing,drawings,drawing,drawingBlob} from './src/assets/private-drawings';
    export {exportArtBundle,importArtBundle,validateArtBundle} from './src/drawing/transfer';
    export {captureSketchPng,readSketch} from './src/drawing/sketch';
    export {renderPaper,sheetSize} from './src/drawing/workspace-engine';
    export {validateArtworkManifest} from './src/family-beta/artwork-contract';
    import './src/brand/jems.css';
    import './src/drawing/studio.css';
  `,resolveDir:process.cwd()},bundle:true,write:false,format:'iife',globalName:'tabletArtTests',platform:'browser',outfile:'tablet-test.js',
    external:['/jems-*.svg','/art/creative-studio/*'],define:{'import.meta.env.MODE':'"test"'}});
  const script = built.outputFiles.find(file=>file.path.endsWith('.js')).text;
  const style = built.outputFiles.find(file=>file.path.endsWith('.css'))?.text || '';
  const server = start('public',(req,res)=>{
    if(req.url==='/test.js'){res.setHeader('Content-Type','text/javascript');res.end(script);return true;}
    if(req.url==='/test.css'){res.setHeader('Content-Type','text/css');res.end(style);return true;}
    if(req.url!=='/')return false;
    res.setHeader('Content-Type','text/html');
    res.end('<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/test.css"></head><body><button id="opener">My art</button><script src="/test.js"></script></body></html>');
    return true;
  });
  await new Promise(resolve=>server.listening?resolve():server.once('listening',resolve));
  return server;
}

async function backgroundContracts(browser) {
  const server = await fixtureServer();
  const context = await browser.newContext({viewport:{width:820,height:1180},hasTouch:true});
  const page = await context.newPage(), errors=[], posts=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{if(request.method()==='POST')posts.push(request.url());});
  try {
    await page.goto('http://127.0.0.1:'+server.address().port+'/');
    assert.deepEqual(await page.evaluate(async()=>{
      const image=new Image();image.src='/art/creative-studio/scene-and-code-v1.webp';await image.decode();
      return [image.naturalWidth,image.naturalHeight];
    }),[1080,692],'the isolated stylesheet uses the real approved public artwork');
    const automatic = await page.evaluate(async()=>{
      window.testOwner='tablet-owner';window.testView=true;
      window.FG={store:{current:()=>({id:window.testOwner})}};
      const f=tabletArtTests;
      window.makeNative=async(name,transparent=false,category='character')=>{
        const sheet={version:1,transparent,marks:[
          {tool:'rectangle',color:'#202b39',size:12,points:[{x:180,y:100},{x:720,y:460}]},
          {tool:'brush',color:'#db5679',size:28,points:[{x:250,y:170},{x:400,y:250}]},
        ]};
        const canvas=document.createElement('canvas'),size=f.sheetSize(sheet);canvas.width=size.width;canvas.height=size.height;
        f.renderPaper(canvas.getContext('2d'),sheet);
        return f.saveDrawing('tablet-owner',name,f.captureSketchPng(canvas,sheet),undefined,undefined,category);
      };
      window.source=await window.makeNative('White details stay');
      window.originalBytes=Array.from(new Uint8Array(window.source.bytes));
      window.cutout=await f.automaticCutout('tablet-owner',window.source,()=>window.testView);
      const decode=async drawing=>{
        const image=await createImageBitmap(f.drawingBlob(drawing)),canvas=document.createElement('canvas');
        canvas.width=image.width;canvas.height=image.height;canvas.getContext('2d').drawImage(image,0,0);image.close();return canvas;
      };
      window.decodeArtwork=decode;
      const canvas=await decode(window.cutout),ctx=canvas.getContext('2d');
      const transparent=await window.makeNative('Already transparent',true),world=await window.makeNative('Whole scene',false,'world');
      const beforeNoops=(await f.drawings('tablet-owner')).length;
      const transparentResult=await f.automaticCutout('tablet-owner',transparent,()=>true);
      const worldResult=await f.automaticCutout('tablet-owner',world,()=>true);
      const repeated=await f.automaticCutout('tablet-owner',window.cutout,()=>true);
      return {sourceId:window.source.id,sourceHash:window.source.sha256,childId:window.cutout.id,parentId:window.cutout.sourceId,parentHash:window.cutout.sourceSha256,
        recipe:window.cutout.pictureTransform,outside:Array.from(ctx.getImageData(30,30,1,1).data),inside:Array.from(ctx.getImageData(600,300,1,1).data),
        originalUnchanged:window.originalBytes.every((b,i)=>new Uint8Array(window.source.bytes)[i]===b),
        transparentUnchanged:transparentResult.id===transparent.id,worldUnchanged:worldResult.id===world.id,repeatedUnchanged:repeated.id===window.cutout.id,
        noExtraCopies:(await f.drawings('tablet-owner')).length===beforeNoops};
    });
    assert.notEqual(automatic.childId,automatic.sourceId);
    assert.equal(automatic.parentId,automatic.sourceId);
    assert.equal(automatic.parentHash,automatic.sourceHash);
    assert.equal(automatic.recipe.paper,true);
    assert.equal(automatic.recipe.smooth,false,'automatic cleanup does not soften or beautify the artwork');
    assert.equal(automatic.outside[3],0,'plain border paper is removed automatically');
    assert.deepEqual(automatic.inside,[255,255,255,255],'enclosed white remains part of the character');
    assert.ok(automatic.originalUnchanged&&automatic.transparentUnchanged&&automatic.worldUnchanged&&automatic.repeatedUnchanged&&automatic.noExtraCopies);

    await page.evaluate(async()=>{
      await tabletArtTests.editBackground('tablet-owner',window.cutout,saved=>{window.corrected=saved;},()=>window.testView);
    });
    const editor=page.locator('dialog.art-background'),canvas=editor.locator('[data-background-canvas]');
    await editor.waitFor({state:'visible'});
    assert.equal((await pixel(canvas,30,30))[3],0);
    await backgroundGestures(page,editor,canvas);
    await editor.locator('[data-restore]').click();await touchAt(page,canvas,30,30);
    assert.equal((await pixel(canvas,30,30))[3],255,'Restore brings exact source paper back under the finger');
    await editor.locator('[data-undo]').click();assert.equal((await pixel(canvas,30,30))[3],0);
    await editor.locator('[data-redo]').click();assert.equal((await pixel(canvas,30,30))[3],255);
    const oldInk=await pixel(canvas,300,197);
    assert.ok(oldInk[3]>0);
    await editor.locator('[data-remove]').click();await touchAt(page,canvas,300,197);
    assert.equal((await pixel(canvas,300,197))[3],0,'Remove changes only the selected mask');
    await editor.locator('[data-undo]').click();assert.deepEqual(await pixel(canvas,300,197),oldInk);
    await page.screenshot({path:path.join(output,'background-recovery-tablet.png')});

    await page.evaluate(async()=>{
      window.beforeFailedSave=(await tabletArtTests.drawings('tablet-owner')).length;
      const native=IDBObjectStore.prototype.add;
      IDBObjectStore.prototype.add=function(...args){
        if(this.name==='drawings'){IDBObjectStore.prototype.add=native;throw new DOMException('Synthetic storage full','QuotaExceededError');}
        return native.apply(this,args);
      };
    });
    await editor.locator('[data-save]').click();
    await page.waitForFunction(()=>document.querySelector('dialog.art-background [data-status]')?.textContent.includes('Synthetic storage full'));
    assert.equal(await editor.isVisible(),true,'a failed write keeps the child’s edited picture visible');
    assert.equal(await editor.locator('[data-save]').isEnabled(),true,'a failed save can be retried');
    assert.equal(await page.evaluate(async()=>(await tabletArtTests.drawings('tablet-owner')).length),await page.evaluate(()=>window.beforeFailedSave));
    assert.equal(await page.evaluate(()=>Boolean(window.corrected)),false,'failure never calls the saved callback');
    await editor.locator('[data-save]').click();await editor.waitFor({state:'detached'});

    const retained=await page.evaluate(async()=>{
      const f=tabletArtTests,source=await f.drawing('tablet-owner',window.source.id),saved=await f.drawing('tablet-owner',window.corrected.id);
      const parent=await f.drawing('tablet-owner',saved.sourceId),base=await window.decodeArtwork(parent),expected=document.createElement('canvas');
      f.renderPictureTransform(expected,base,saved.pictureTransform);
      const actual=await window.decodeArtwork(saved),a=expected.getContext('2d').getImageData(0,0,expected.width,expected.height).data,b=actual.getContext('2d').getImageData(0,0,actual.width,actual.height).data;
      const bundle=await f.exportArtBundle('tablet-owner');await f.validateArtBundle(bundle);
      window.testOwner='tablet-restore';
      let imported;try{imported=await f.importArtBundle('tablet-restore',bundle);}finally{window.testOwner='tablet-owner';}
      const copy=imported.drawings.find(d=>d.id===imported.drawingIds[saved.id]);
      const manifest={schema:'jems.family-artwork.v1',drawings:bundle.drawings.map(({data,...image})=>({...image,bytes:atob(data).length})),rigs:bundle.rigs,drafts:bundle.drafts||[],sketchDrafts:[],sketchTombstones:[],references:[],activeRigId:null};
      f.validateArtworkManifest(manifest);
      return {sameSource:source.sha256===window.source.sha256&&window.originalBytes.every((v,i)=>new Uint8Array(source.bytes)[i]===v),
        replay:expected.width===actual.width&&expected.height===actual.height&&a.length===b.length&&a.every((v,i)=>v===b[i]),
        mask:saved.pictureTransform.mask,matchingParent:saved.sourceSha256===parent.sha256,
        importedExact:copy.sha256===saved.sha256&&new Uint8Array(saved.bytes).every((v,i)=>new Uint8Array(copy.bytes)[i]===v),
        copiedRecipe:JSON.stringify(copy.pictureTransform)===JSON.stringify(saved.pictureTransform),
        successfulWrites:(await f.drawings('tablet-owner')).length-window.beforeFailedSave};
    });
    assert.ok(retained.sameSource&&retained.replay&&retained.matchingParent&&retained.importedExact&&retained.copiedRecipe);
    assert.ok(Array.isArray(retained.mask)&&retained.mask.some(stroke=>stroke.action==='include'),'the child’s Restore decision remains editable and portable');
    assert.equal(retained.successfulWrites,1,'retry writes exactly one derivative');

    // A rotated/flipped/cropped existing picture must still erase under the
    // finger. This exercises inverse view mapping rather than just parser data.
    const rotatedPoint=await page.evaluate(async()=>{
      const f=tabletArtTests,base=await window.decodeArtwork(window.source),canvas=document.createElement('canvas');
      const recipe={schema:'jems.picture-transform.v1',left:10,top:5,right:15,bottom:10,turns:1,flip:true,paper:true,smooth:false};
      f.renderPictureTransform(canvas,base,recipe);
      const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
      window.rotated=await f.saveDrawing('tablet-owner','Turned character',blob,window.source.id,undefined,'character',undefined,undefined,recipe);
      await f.editBackground('tablet-owner',window.rotated,saved=>{window.rotatedSaved=saved;},()=>window.testView);
      // Native artwork (300,197), after crop, flip, then clockwise quarter turn.
      const u=(300-90)/675,v=(197-28)/476;
      return {x:Math.floor((1-v)*476),y:Math.floor((1-u)*675)};
    });
    await editor.waitFor({state:'visible'});
    const beforeRotation=await pixel(canvas,rotatedPoint.x,rotatedPoint.y);
    assert.ok(beforeRotation[3]>0,'the rotated fixture retains the same pink artwork');
    await editor.locator('[data-zoom-in]').click();
    await touchAt(page,canvas,rotatedPoint.x,rotatedPoint.y);
    assert.equal((await pixel(canvas,rotatedPoint.x,rotatedPoint.y))[3],0,'zoomed mask follows the finger through crop, flip, and rotation');
    await editor.locator('[data-undo]').click();assert.deepEqual(await pixel(canvas,rotatedPoint.x,rotatedPoint.y),beforeRotation);
    await editor.locator('[data-redo]').click();
    await editor.locator('[data-save]').click();await editor.waitFor({state:'detached'});
    assert.equal(await page.evaluate(async()=>{
      const f=tabletArtTests,saved=window.rotatedSaved,parent=await f.drawing('tablet-owner',saved.sourceId);
      const base=await window.decodeArtwork(parent),expected=document.createElement('canvas'),actual=await window.decodeArtwork(saved);
      f.renderPictureTransform(expected,base,saved.pictureTransform);
      const a=expected.getContext('2d').getImageData(0,0,expected.width,expected.height).data,b=actual.getContext('2d').getImageData(0,0,actual.width,actual.height).data;
      return a.length===b.length&&a.every((v,i)=>v===b[i]);
    }),true,'cached zoomed/rotated edits reproduce the canonical server replay in every channel');
    await page.evaluate(async()=>{
      await tabletArtTests.editBackground('tablet-owner',window.rotatedSaved,()=>{},()=>window.testView);
    });
    await editor.waitFor({state:'visible'});
    assert.equal((await pixel(canvas,rotatedPoint.x,rotatedPoint.y))[3],0,'reopening the exact rotated recipe preserves the selected hole');
    await editor.locator('[data-close]').click();await editor.waitFor({state:'detached'});

    const invalid=await page.evaluate(()=>{
      const valid=window.corrected.pictureTransform,stroke={action:'exclude',radius:.02,points:[{x:.4,y:.4}]};
      return [
        {...valid,mask:[{...stroke,radius:Infinity}]},
        {...valid,mask:[{...stroke,radius:.16}]},
        {...valid,mask:[{...stroke,points:[{x:1.01,y:.4}]}]},
        {...valid,mask:[{...stroke,points:[]}]},
        {...valid,mask:Array.from({length:257},()=>stroke)},
        {...valid,mask:[{...stroke,points:Array.from({length:129},()=>({x:.4,y:.4}))}]},
        {...valid,mask:[{...stroke,url:'https://untrusted.invalid'}]},
      ].every(recipe=>{try{tabletArtTests.parsePictureTransform(recipe);return false;}catch{return true;}});
    });
    assert.ok(invalid,'nonfinite, out-of-bounds, excessive, empty, or unknown mask data is rejected');

    await page.evaluate(async()=>{
      window.lateSource=await window.makeNative('Do not cross profiles');
      window.beforeSwitch=(await tabletArtTests.drawings('tablet-owner')).length;
      const native=window.createImageBitmap;
      window.createImageBitmap=async(...args)=>{const image=await native(...args);return new Promise(resolve=>{window.finishDecode=()=>resolve(image);});};
      window.pendingCleanup=tabletArtTests.automaticCutout('tablet-owner',window.lateSource,()=>window.testView).catch(error=>{window.cancelMessage=error.message;});
      window.restoreDecode=()=>{window.createImageBitmap=native;};
    });
    await page.waitForFunction(()=>typeof window.finishDecode==='function');
    await page.evaluate(async()=>{
      window.testOwner='another-child';window.testView=false;window.dispatchEvent(new CustomEvent('factory-profile'));
      window.restoreDecode();window.finishDecode();await window.pendingCleanup;
    });
    assert.equal(await page.evaluate(async()=>(await tabletArtTests.drawings('tablet-owner')).length),await page.evaluate(()=>window.beforeSwitch));
    assert.equal(await page.evaluate(async()=>(await tabletArtTests.drawings('another-child')).length),0,'late cleanup does not save in another child’s profile');
    assert.deepEqual(errors,[]);assert.deepEqual(posts,[],'drawing cleanup never uploads art or calls a model');
    console.log('PASS tablet art: automatic cutout, enclosed whites, exact originals, touch Restore/Remove, Undo/Redo, inert margin taps, stable three-finger zoom, rotated mask, failed-save retry, portable mask replay, profile guard');
  } finally { await context.close();await new Promise(resolve=>server.close(resolve)); }
}

async function visibleJourney(browser) {
  const server=start(process.env.TABLET_ART_BUILD_DIR||'dist');await new Promise(resolve=>server.listening?resolve():server.once('listening',resolve));
  const context=await browser.newContext({viewport:{width:1180,height:820},hasTouch:true});
  const page=await context.newPage(),errors=[],posts=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{if(request.method()==='POST')posts.push(request.url());});
  await page.route('**/factory-config.json',route=>route.abort());
  try {
    await page.goto('http://127.0.0.1:'+server.address().port+'/arcade/?art=1');
    await page.locator('#artDrawButton').click();
    const draw=page.locator('dialog.drawing-paint'),paper=draw.locator('[data-paper]');
    await draw.waitFor({state:'visible'});
    const box=await paper.boundingBox();
    await page.mouse.move(box.x+box.width*.3,box.y+box.height*.3);await page.mouse.down();
    await page.mouse.move(box.x+box.width*.5,box.y+box.height*.5,{steps:8});await page.mouse.up();
    await draw.locator('[data-save]').click();await draw.waitFor({state:'detached'});
    const kept=page.getByRole('region',{name:'Your saved drawing'});
    await kept.waitFor({state:'visible'});
    assert.equal(await kept.getByRole('button',{name:'Make it move',exact:true}).isVisible(),true);
    assert.equal(await kept.locator('[data-art-done]').isVisible(),true);
    const keepDrawing=kept.getByRole('button',{name:'Keep drawing',exact:true});
    assert.equal(await keepDrawing.isVisible(),true,'continuing the drawing is available without opening More choices');
    assert.equal(await page.locator('#artDetails .art-more-choices').evaluate(details=>details.open),false);
    assert.equal(await kept.locator('input[type=number]').count(),0,'Save does not require numeric rig settings');
    await savedControlsInView(page);
    const savedLayout=await page.locator('#artDetails').evaluate(pane=>{
      const box=pane.getBoundingClientRect();
      return {width:box.width,overflow:pane.scrollWidth>pane.clientWidth+1,
        contained:[...pane.querySelectorAll('.art-kept-main button')].every(button=>button.getBoundingClientRect().right<=box.right)};
    });
    assert.ok(savedLayout.width>=600&&!savedLayout.overflow&&savedLayout.contained,'the saved drawing uses the available tablet width with contained actions');
    await page.screenshot({path:path.join(output,'saved-drawing-tablet-landscape.png')});
    await page.setViewportSize({width:820,height:1180});
    await savedControlsInView(page);
    await page.screenshot({path:path.join(output,'saved-drawing-tablet-portrait.png')});

    const originalId=await page.locator('#artDetails').getAttribute('data-drawing-id'),original=await keptPicture(page,originalId);
    await keepDrawing.tap();await draw.waitFor({state:'visible'});
    await touchAt(page,paper,700,120);
    await draw.locator('[data-save]').tap();await draw.waitFor({state:'detached'});
    await kept.waitFor({state:'visible'});
    const revisionId=await page.locator('#artDetails').getAttribute('data-drawing-id'),revision=await keptPicture(page,revisionId);
    assert.notEqual(revisionId,originalId,'continuing creates a separate kept revision');
    assert.equal(revision.sourceId,originalId);
    assert.equal(revision.sourceSha256,original.sha256);
    assert.deepEqual(await keptPicture(page,originalId),original,'the original pixels and ownership stay unchanged');
    await kept.getByRole('button',{name:'Make it move',exact:true}).click();
    const parts=page.locator('dialog.child-parts');await parts.waitFor({state:'visible'});
    assert.equal(await parts.locator('input[type=number]').count(),0,'the saved-page action opens the simple parts editor');
    await parts.locator('[data-cp-save]').click();await parts.waitFor({state:'detached'});
    await kept.locator('[data-art-done]').click();await kept.waitFor({state:'hidden'});
    assert.equal(await page.locator('dialog[open]').count(),0,'Done completes the journey without movement setup');
    assert.equal(await page.locator('#artDrawButton').isVisible(),true,'Done returns to the usable art library');
    await page.locator('[data-art-id="'+revisionId+'"]').click();
    await page.getByRole('button',{name:'Keep drawing',exact:true}).tap();await draw.waitFor({state:'visible'});
    await draw.locator('[data-exit]').tap();await draw.waitFor({state:'detached'});
    assert.deepEqual(await keptPicture(page,originalId),original,'opening the saved revision leaves the first drawing intact');

    const fixture=await page.evaluate(()=>{
      const canvas=document.createElement('canvas');canvas.width=300;canvas.height=240;
      const c=canvas.getContext('2d');c.fillStyle='#fff';c.fillRect(0,0,300,240);c.strokeStyle='#202b39';c.lineWidth=10;c.strokeRect(70,40,160,160);
      c.fillStyle='#db5679';c.fillRect(95,65,40,40);
      return canvas.toDataURL('image/png').split(',')[1];
    });
    await page.setInputFiles('#artUpload',{name:'Paper character.png',mimeType:'image/png',buffer:Buffer.from(fixture,'base64')});
    await kept.waitFor({state:'visible'});
    const background=kept.locator('details').filter({has:page.locator('summary').filter({hasText:/^Background$/})});
    await background.locator('summary').click();
    const cutoutId=await page.locator('#artDetails').getAttribute('data-drawing-id');
    await kept.locator('[data-undo-cleanup]').click();
    await page.waitForFunction(id=>document.getElementById('artDetails')?.dataset.drawingId!==id,cutoutId);
    await kept.waitFor({state:'visible'});
    const restored=await page.locator('#artDetails .art-detail-image img').evaluate(async image=>{
      await image.decode();const c=document.createElement('canvas');c.width=image.naturalWidth;c.height=image.naturalHeight;c.getContext('2d').drawImage(image,0,0);
      return Array.from(c.getContext('2d').getImageData(10,10,1,1).data);
    });
    assert.deepEqual(restored,[255,255,255,255],'Undo cleanup returns the saved original in the real child flow');
    await kept.locator('[data-art-done]').click();
    assert.deepEqual(errors,[]);assert.deepEqual(posts,[]);
    console.log('PASS tablet art: visible Keep drawing, touch Save → reopen → edit → Save → reopen with unchanged original, Done and uploaded paper → automatic cleanup → Undo cleanup');
  } finally {await context.close();await new Promise(resolve=>server.close(resolve));}
}

(async()=>{
  fs.mkdirSync(output,{recursive:true});
  const browser=await chromium.launch(browserOptions);
  try {await backgroundContracts(browser);if(!process.env.TABLET_ART_COMPONENT_ONLY)await visibleJourney(browser);}
  finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
