const assert=require('node:assert/strict');
const {test}=require('node:test');
const {createHash}=require('node:crypto');
const {chromeEndpoint,tabletIdentity,androidDrawing,emptySyntheticShelf,olderOriginal}=require('./persistent-dev-android.cjs');
const normal={serial:'fixture-serial',type:'user',debuggable:'0',verified:'green',qemu:'',bootQemu:'0',usb:'usb:1-5.4',
  state:'device',characteristics:'tablet,nosdcard',size:'Physical size: 1600x2560',density:'Physical density: 320',sdk:'34'};
const pin=createHash('sha256').update(normal.serial).digest('hex');

test('the physical transport rejects a substituted device, emulator, phone, display override or unverified OS',()=>{
  assert.deepEqual(tabletIdentity(normal,pin),{androidApi:34});
  for(const change of [{serial:'different-fixture'},{usb:'tcp:5555'},{type:'userdebug'},{verified:'orange'},
    {qemu:'1'},{bootQemu:'1'},{debuggable:'1'},{state:'offline'},{characteristics:'default'},{size:'Physical size: 600x800'},
    {size:normal.size+'\nOverride size: 1600x2560'},{density:normal.density+'\nOverride density: 320'}]){
    assert.throws(()=>tabletIdentity({...normal,...change},pin));
  }
});

test('the Chrome browser connection stays on the allocated USB port and stock package',()=>{
  const port='43219', prefix='ws://127.0.0.1:'+port;
  const version={'Android-Package':'com.android.chrome',Browser:'Chrome/148.0.3.2'};
  for(const path of ['/devtools/browser','/devtools/browser/1122-aa']){
    assert.equal(chromeEndpoint({...version,webSocketDebuggerUrl:prefix+path},port),prefix+path);
  }
  for(const url of ['ws://127.0.0.2:43219/devtools/browser',prefix+'/devtools/page/123',prefix+'/devtools/browser?key=123']){
    assert.throws(()=>chromeEndpoint({...version,webSocketDebuggerUrl:url},port));
  }
  assert.throws(()=>chromeEndpoint({...version,'Android-Package':'org.chromium.webview',webSocketDebuggerUrl:prefix+'/devtools/browser'},port));
});

if(process.env.JEMS_WORKSHOP_FIXTURE_DIR) test('disposable touchscreen browser recovers the exact edited and original drawings without a device receipt', {timeout:120000},async()=>{
  const {chromium}=require('playwright');
  const {once}=require('node:events');
  const {start}=require('../browser-server.cjs');
  const server=start(process.env.JEMS_WORKSHOP_FIXTURE_DIR);
  let browser;
  try{
    if(!server.listening)await once(server,'listening');
    const base='http://127.0.0.1:'+server.address().port+'/';
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined});
    const context=await browser.newContext({hasTouch:true});
    const page=await context.newPage();await page.goto(base);assert(await emptySyntheticShelf(page));
    const steps=[];
    const taps=async()=>{
      for(const [title,fraction] of [['DEV workshop check',0.4],['DEV workshop revision',0.6]]){
        await page.waitForFunction(name=>{
          const editor=document.querySelector('dialog.drawing-paint');
          return editor?.querySelector('[data-title]')?.value===name && !!editor.querySelector('[data-paper]')?.jemsAttendedTouch;
        },title);
        const paper=page.locator('dialog.drawing-paint [data-paper]');
        const position=await paper.evaluate((canvas,fraction)=>({x:canvas.clientWidth*fraction,y:canvas.clientHeight/2}),fraction);
        await paper.tap({position});
      }
    };
    await assert.rejects(androidDrawing(page,base,steps,'0'.repeat(64)),/ENROLLED_SYNTHETIC_PROFILE_REQUIRED/);
    assert(await emptySyntheticShelf(page));assert.deepEqual(steps,[]);
    const fixtureProfile=await page.evaluate(()=>window.FG.store.current().id);
    const profilePin=createHash('sha256').update(fixtureProfile).digest('hex');
    await Promise.all([androidDrawing(page,base,steps,profilePin),taps()]);
    assert.deepEqual(steps,['menu-dismissal-and-focus','actual-touch-on-drawing-paper','exact-editable-draft-before-keep',
      'reload-and-reopen-interrupted-draft','keep-preserves-original-and-owner','home-reload-and-reopen-original',
      'actual-touch-edit-on-kept-drawing','recover-interrupted-keep-to-exact-editable-revision',
      'reload-and-reopen-pinned-original-after-revision','turned-copy-preserves-earlier-original']);
    assert.equal(await emptySyntheticShelf(page),false);

    // Both re-encoding and turning the wrong way produce valid new PNGs.
    const {reopenSavedArt}=require('./persistent-dev-art.cjs');
    for(const substituteTurns of [0,3]){
      await reopenSavedArt(page,'DEV workshop check');
      await page.evaluate(turns=>{
        document.addEventListener('click',event=>{
          const button=event.target.closest('dialog.art-picture [data-turn]');
          if(!event.isTrusted||!button)return;
          event.stopImmediatePropagation();
          for(let i=0;i<turns;i++)button.click();
        },{capture:true});
      },substituteTurns);
      await assert.rejects(olderOriginal(page),/TURNED_PICTURE_PIXELS_REQUIRED/);
    }
  }finally{await browser?.close();server.closeAllConnections();await new Promise(resolve=>server.close(resolve));}
});
