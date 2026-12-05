/** Attended native Chrome probe. The enrolled tablet retains its existing IAP and Jems sessions. */
const assert = require('node:assert/strict');
const {execFile} = require('node:child_process');
const {promisify} = require('node:util');
const {createHash} = require('node:crypto');
const {writeFile} = require('node:fs/promises');
const {anonymousDenied} = require('./protected-browser.cjs');
const {entryFingerprint, exercise, interruptedRevision, reopenSavedArt, staticRequest} = require('./persistent-dev-art.cjs');
const {openDetails, readDrawingState} = require('../art-ui.cjs');

const origin = 'https://jems-dev-app-300049441641.us-east5.run.app';
const sha = raw => createHash('sha256').update(raw).digest('hex');
const execute = promisify(execFile);
const androidSteps = ['usb-tablet-and-native-chrome', 'authenticated-trusted-synthetic-entry',
  'actual-touch-on-drawing-paper', 'turned-copy-preserves-earlier-original'];

async function adb(selector,...args) {
  // Fixed local ADB server. Only its physical USB transport may be selected.
  const {stdout} = await execute('adb',['-H','127.0.0.1','-P','5037',...selector,...args],{
    env:Object.fromEntries(['PATH','HOME','TMPDIR','SYSTEMROOT'].filter(k=>process.env[k]).map(k=>[k,process.env[k]])),
    timeout:10000,maxBuffer:8192});
  return stdout.trim();
}

function tabletIdentity(info, pinnedSerial) {
  assert(/^[a-f0-9]{64}$/.test(pinnedSerial) && /^[\w.-]{3,96}$/.test(info.serial) && sha(info.serial)===pinnedSerial);
  assert(/^usb:[-.\w]+$/.test(info.usb) && info.state==='device');
  assert(info.type==='user' && info.debuggable==='0' && info.verified==='green');
  assert([info.qemu,info.bootQemu].every(value=>value===''||value==='0'));
  assert(info.characteristics.split(',').includes('tablet'));
  const size=/^Physical size: ([1-9]\d{2,4})x([1-9]\d{2,4})$/.exec(info.size);
  const density=/^Physical density: ([1-9]\d{1,3})$/.exec(info.density);
  assert(size && density && Math.min(Number(size[1]),Number(size[2]))*160/Number(density[1])>=600);
  assert(/^\d{1,2}$/.test(info.sdk) && Number(info.sdk)>=24);
  return {androidApi:Number(info.sdk)};
}

async function deviceInfo(serial,pinnedSerial) {
  const onDevice=(...args)=>adb(['-s',serial],...args);
  const properties={type:'ro.build.type',debuggable:'ro.debuggable',verified:'ro.boot.verifiedbootstate',
    characteristics:'ro.build.characteristics',qemu:'ro.kernel.qemu',bootQemu:'ro.boot.qemu',sdk:'ro.build.version.sdk'};
  const values=Object.fromEntries(await Promise.all(Object.entries(properties).map(async ([key,prop])=>[key,await onDevice('shell','getprop',prop)])));
  const [state,observedSerial,usb,size,density]=await Promise.all([
    onDevice('get-state'),onDevice('get-serialno'),onDevice('get-devpath'),onDevice('shell','wm','size'),onDevice('shell','wm','density')]);
  return tabletIdentity({...values,state,serial:observedSerial,usb,size,density},pinnedSerial);
}

async function digestOnTablet(page, name, limit, asDigest) {
  assert(name==='/' || ['jems-dev.json','build-info.json','factory-config.json','v1/sessions/status'].includes(name)
    || /^assets\/index-[\w-]+\.(js|css)$/.test(name));
  return page.evaluate(async ({name,limit,asDigest,origin})=>{
    if(location.origin!==origin || navigator.serviceWorker?.controller)throw Error('DIRECT_DEV_PAGE_REQUIRED');
    const response=await fetch(new URL(name,origin),{mode:'same-origin',credentials:'same-origin',cache:'no-store',
      redirect:'error',signal:AbortSignal.timeout(20000)});
    if(response.status!==200 || new URL(response.url).origin!==origin)throw Error('DEV_RESPONSE_REQUIRED');
    const reader=response.body.getReader(), chunks=[];
    let length=0;
    try {
      for(;;){const {done,value}=await reader.read();if(done)break;
        length+=value.byteLength;if(length>limit)throw Error('RESPONSE_LIMIT');chunks.push(value);}
    } finally {await reader.cancel();}
    if(!length)throw Error('EMPTY_RESPONSE');
    const bytes=new Uint8Array(length);let offset=0;
    for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}
    if(name==='v1/sessions/status'){
      const status=JSON.parse(new TextDecoder().decode(bytes));
      // No token, account, device identifier or session document leaves Chrome.
      return status.trusted===true&&Number.isSafeInteger(status.expiresAt)&&status.expiresAt>Date.now();
    }
    if(asDigest){
      return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
    }
    // These four exact files are the static signed-in application shell/markers.
    return new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  },{name,limit,asDigest,origin});
}

async function servingOnTablet(page,source) {
  const anon=await fetch(origin+'/jems-dev.json',{redirect:'manual',signal:AbortSignal.timeout(15000)});
  try{assert(anonymousDenied(anon));}finally{await anon.body?.cancel();}
  assert.equal(await digestOnTablet(page,'v1/sessions/status',4096,false),true);
  return entryFingerprint({base:new URL(origin),source,machineObserver:false},
    async(name,limit)=>Buffer.from(await digestOnTablet(page,name,limit,false)),
    name=>digestOnTablet(page,name,16*1024*1024,true));
}

async function emptySyntheticShelf(page) {
  // Count only; refuse before writing or inspecting any existing creative record.
  return page.evaluate(async()=>{
    const rows=await indexedDB.databases();
    if(!rows.some(row=>row.name==='family-private-drawings-v1'))return true;
    const req=op=>new Promise((yes,no)=>{op.onsuccess=()=>yes(op.result);op.onerror=()=>no(op.error);});
    const db=await req(indexedDB.open('family-private-drawings-v1'));
    try {
      const tx=db.transaction(['drawings','meta']);
      const [images,drafts]=await Promise.all([req(tx.objectStore('drawings').count()),
        req(tx.objectStore('meta').count(IDBKeyRange.bound('sketch-draft:','sketch-draft:\uffff')))]);
      return images===0&&drafts===0;
    } finally {db.close();}
  });
}

async function requireSyntheticProfile(page, pin) {
  assert(/^[a-f0-9]{64}$/.test(pin),'ENROLLED_SYNTHETIC_PROFILE_REQUIRED');
  await page.waitForFunction(()=>typeof window.FG?.store?.current==='function');
  const matches=await page.evaluate(async expected=>{
    const id=window.FG.store.current()?.id;
    if(typeof id!=='string'||!id)return false;
    const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(id)));
    return Array.from(bytes,value=>value.toString(16).padStart(2,'0')).join('')===expected;
  },pin);
  assert(matches,'ENROLLED_SYNTHETIC_PROFILE_REQUIRED');
}

async function touchPaper(paper, instruction) {
  const options=paper.page().locator('dialog.drawing-paint [data-options]');
  if(await options.evaluate(details=>details.open))await options.locator(':scope > summary').click();
  await paper.evaluate(() => document.activeElement?.blur());
  await paper.scrollIntoViewIfNeeded();
  await paper.evaluate(el=>{
    el.jemsAttendedTouch = new Promise(resolve=>{
      const abort=new AbortController();
      const timer=setTimeout(()=>{abort.abort();resolve(false);},60000);
      let start;
      el.addEventListener('pointerdown',event=>{
        if(event.isTrusted && event.isPrimary && event.pointerType==='touch')start={id:event.pointerId,x:event.clientX,y:event.clientY};
      },{signal:abort.signal});
      // The drawing viewport captures the pointer after it starts on paper.
      document.addEventListener('pointerup',event=>{
        if(event.isTrusted && event.isPrimary && event.pointerType==='touch' && event.pointerId===start?.id && Math.hypot(event.clientX-start.x,event.clientY-start.y)<=12){
          clearTimeout(timer);abort.abort();resolve(true);
        }
      },{capture:true,signal:abort.signal});
    });
  });
  console.log(instruction);
  assert(await paper.evaluate(el=>el.jemsAttendedTouch), 'ATTENDED_TOUCH_REQUIRED');
}

async function olderOriginal(page) {
  const before=(await readDrawingState(page,true)).images;
  const originals=before.filter(row=>!row.sourceId);
  assert.equal(originals.length,1);
  const [original]=originals;
  await openDetails(page.locator('#artDetails .art-detail-tools'));
  await page.getByRole('button',{name:'Trim, turn & clean up'}).click();
  const editor=page.locator('dialog.art-picture[open]');
  const turn=await editor.locator('[data-preview]').evaluate(async canvas=>{
    const {width,height}=canvas;
    const {data}=canvas.getContext('2d').getImageData(0,0,width,height);
    const source=new Uint32Array(data.buffer,data.byteOffset,width*height);
    const rotated=new Uint32Array(source.length);
    // Move the original RGBA pixels without using the editor's transform implementation.
    for(let y=0;y<height;y++){
      for(let x=0;x<width;x++)rotated[x*height+height-1-y]=source[y*width+x];
    }
    async function fingerprint(bytes){
      const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
      return Array.from(digest,value=>value.toString(16).padStart(2,'0')).join('');
    }
    return {width,height,source:await fingerprint(source),rotated:await fingerprint(rotated)};
  });
  assert.deepEqual([turn.width,turn.height,turn.source],[original.width,original.height,original.pixelSha256],
    'ORIGINAL_PICTURE_PIXELS_REQUIRED');
  await editor.locator('[data-turn]').click();await editor.locator('[data-save]').click();
  await editor.waitFor({state:'detached'});
  await page.reload({waitUntil:'domcontentloaded'});await page.waitForFunction(()=>!!window.FG?.studio);
  const {images}=await readDrawingState(page,true);
  assert.equal(images.length,before.length+1);
  for(const kept of before)assert.deepEqual(images.find(row=>row.id===kept.id),kept);
  const copy=images.find(row=>before.every(kept=>kept.id!==row.id));
  assert.equal(copy?.sourceId,original.id);
  assert.equal(copy.sourceSha256,original.actual);
  assert.deepEqual([copy.width,copy.height,copy.pixelSha256],[turn.height,turn.width,turn.rotated],
    'TURNED_PICTURE_PIXELS_REQUIRED');
  assert(copy && copy.id!==original.id && copy.owner===original.owner && copy.actual===copy.sha256 && copy.sha256!==original.sha256);
}

async function androidDrawing(page, base, steps, profilePin) {
  const checkProfile=page=>requireSyntheticProfile(page,profilePin);
  const checkedState=async page=>{
    await checkProfile(page);
    const state=await readDrawingState(page,true);
    assert([...state.images,...state.drafts].every(row=>row.owner===profilePin),'SYNTHETIC_ART_OWNER_REQUIRED');
    return state;
  };
  await exercise(page,base,step=>steps.push(step),async paper=>{
    await checkProfile(page);
    await touchPaper(paper,'On the enrolled tablet, tap once on the blank drawing paper.');
    steps.push(androidSteps[2]);
  },checkedState,checkProfile);
  await interruptedRevision(page,base,step=>steps.push(step),async paper=>{
    await checkProfile(page);
    await touchPaper(paper,'On the enrolled tablet, tap once in a different, unmarked part of the drawing.');
    steps.push('actual-touch-edit-on-kept-drawing');
  });
  await reopenSavedArt(page,'DEV workshop check');
  await olderOriginal(page);
  await checkedState(page);
  steps.push(androidSteps[3]);
}

function chromeEndpoint(version,port) {
  assert.equal(version['Android-Package'],'com.android.chrome');
  assert(/^Chrome\/\d+\.\d+\.\d+\.\d+$/.test(version.Browser));
  const ws=new URL(version.webSocketDebuggerUrl);
  assert.equal(ws.origin,'ws://127.0.0.1:'+port);
  assert(/^\/devtools\/browser(?:\/[\w-]+)?$/.test(ws.pathname)&&!ws.search&&!ws.hash&&!ws.username&&!ws.password);
  return ws.href;
}

async function observe(source,pinnedSerial,probeSha,profilePin) {
  assert(/^[0-9a-f]{40}$/.test(source) && /^[0-9a-f]{40}$/.test(probeSha));
  const {chromium}=require('playwright');
  const serial=await adb(['-d'],'get-serialno');
  assert(/^[\w.-]{3,96}$/.test(serial)&&sha(serial)===pinnedSerial);
  const beforeDevice=await deviceInfo(serial,pinnedSerial);
  const port=await adb(['-s',serial],'forward','tcp:0','localabstract:chrome_devtools_remote');
  assert(/^\d{1,5}$/.test(port) && Number(port)>0 && Number(port)<=65535);
  let browser, page, stopRouting;
  try {
    const version=await (await fetch('http://127.0.0.1:'+port+'/json/version',{redirect:'error',signal:AbortSignal.timeout(10000)})).json();
    browser=await chromium.connectOverCDP(chromeEndpoint(version,port),{timeout:12000});
    const [context]=browser.contexts();assert.equal(browser.contexts().length,1);[page]=context.pages();assert.equal(context.pages().length,1);
    const initial=new URL(page.url());assert(initial.origin===origin&&initial.pathname==='/'&&!initial.search);
    assert(await page.evaluate(()=>navigator.maxTouchPoints>0&&matchMedia('(pointer:coarse)').matches&&Math.min(screen.width,screen.height)>=600));
    await requireSyntheticProfile(page,profilePin);
    assert(await emptySyntheticShelf(page));
    assert(!await page.evaluate(()=>!!navigator.serviceWorker?.controller));
    const guard=route=>{
      const request=route.request(),url=new URL(request.url());
      if(url.origin===origin&&request.method()==='GET'&&(staticRequest(url)||url.pathname==='/v1/sessions/status'&&!url.search))return route.continue();
      return route.abort('blockedbyclient');
    };
    await context.route('**/*',guard);stopRouting=()=>context.unroute('**/*',guard);
    const startedAt=Date.now(),beforeSha256=await servingOnTablet(page,source),steps=[...androidSteps.slice(0,2)];
    await androidDrawing(page,origin+'/',steps,profilePin);
    const afterSha256=await servingOnTablet(page,source);assert.equal(afterSha256,beforeSha256);
    assert.deepEqual(await deviceInfo(serial,pinnedSerial),beforeDevice);
    return {version:2,scope:'persistent-dev-attended-android-drawing',sourceSha:source,probeSha,startedAt,finishedAt:Date.now(),
      beforeSha256,afterSha256,steps,androidApi:beforeDevice.androidApi,chromeVersion:version.Browser.slice(7),
      completeUatPassed:false,authorizesMutation:false,status:'passed',stage:'final-readback'};
  } finally {
    try{await stopRouting?.();}finally{
      // connectOverCDP disconnects from the dedicated, already-running Chrome.
      try{await browser?.close();}finally{await adb(['-s',serial],'forward','--remove','tcp:'+port);}
    }
  }
}

async function main(){
  assert(process.argv.length===3 && process.env.JEMS_ANDROID_DEVICE_SHA256 && !process.env.DEBUG && !process.env.PWDEBUG);
  const probeSha=process.env.JEMS_ANDROID_PROBE_SHA;
  assert(/^[0-9a-f]{40}$/.test(probeSha));
  const {stdout}=await execute('git',['rev-parse','HEAD'],{cwd:__dirname,timeout:5000,maxBuffer:512});
  assert.equal(stdout.trim(),probeSha);
  const report=await observe(process.env.JEMS_ANDROID_SOURCE_SHA,process.env.JEMS_ANDROID_DEVICE_SHA256,probeSha,process.env.JEMS_ANDROID_PROFILE_SHA256);
  await writeFile(process.argv[2],JSON.stringify(report)+'\n',{flag:'wx',mode:0o600});
  console.log('Android drawing workshop completed on the enrolled tablet.');
}
module.exports={chromeEndpoint,tabletIdentity,olderOriginal,androidDrawing,emptySyntheticShelf,observe};
if(require.main===module)main().catch(()=>{console.error('ANDROID_WORKSHOP_INCOMPLETE');process.exitCode=1;});
