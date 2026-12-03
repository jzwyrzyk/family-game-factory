const assert=require('node:assert/strict');
const {test}=require('node:test');
const {createHash}=require('node:crypto');
const {chromeEndpoint,tabletIdentity,olderOriginal,emptySyntheticShelf}=require('./persistent-dev-android.cjs');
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

if(process.env.JEMS_WORKSHOP_FIXTURE_DIR) test('disposable browser exercises the exact-original and edited-copy assertions; produces no device receipt', {timeout:120000},async()=>{
  const {chromium}=require('playwright');
  const {once}=require('node:events');
  const {start}=require('../browser-server.cjs');
  const {exercise}=require('./persistent-dev-art.cjs');
  const {readDrawingState}=require('../art-ui.cjs');
  const server=start(process.env.JEMS_WORKSHOP_FIXTURE_DIR);
  let browser;
  try{
    if(!server.listening)await once(server,'listening');
    const base='http://127.0.0.1:'+server.address().port+'/';
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined});
    const page=await browser.newPage();await page.goto(base);assert(await emptySyntheticShelf(page));
    const steps=[];await exercise(page,base,name=>steps.push(name),undefined,page=>readDrawingState(page,true));
    assert.equal(steps.length,5);
    await olderOriginal(page);assert.equal(await emptySyntheticShelf(page),false);
  }finally{await browser?.close();server.closeAllConnections();await new Promise(resolve=>server.close(resolve));}
});
