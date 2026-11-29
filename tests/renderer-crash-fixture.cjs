/* Abrupt termination for synthetic local Chromium fixtures only. No reload,
 * navigation, editor close or beforeunload substitutes for a renderer crash.
 * SystemInfo enumerates this browser's RenderProcessHosts, not OS processes:
 * https://chromium.googlesource.com/chromium/src/+/ab65cf4c3e33db21fe0c7fb6b8c0238c8b4bce45/content/browser/devtools/protocol/system_info_handler.cc
 */
const assert=require('node:assert/strict');
const {mkdirSync,appendFileSync}=require('node:fs');
const path=require('node:path');
const {chromium}=require('playwright');
const owned=new WeakMap();

async function openCrashFixture(options){
  const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
  try{
    const context=await browser.newContext(options);
    owned.set(browser,context);browser.once('disconnected',()=>owned.delete(browser));
    return {browser,context};
  }catch(error){await browser.close();throw error;}
}

async function bounded(promise,label){
  let timer;
  try{return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error(label+' did not complete within 10 seconds')),10000);})]);}
  finally{clearTimeout(timer);}
}

async function crashRenderer(context,page,label){
  const browser=context.browser();
  assert.ok(browser&&owned.get(browser)===context,'Only a browser freshly launched by this fixture may be terminated');
  assert.deepEqual(browser.contexts(),[context],'The crash fixture must own exactly one context');
  assert.deepEqual(context.pages(),[page],'The crash fixture must own exactly one page');
  const record={label,trigger:'fixture-renderer-SIGKILL',browserVersion:browser.version(),rendererCount:0,nativeCrash:false,playwrightCrash:false,oldDocumentRejected:false,browserSurvived:false};
  let renderer,system,crashed;
  const onPageCrash=()=>{record.playwrightCrash=true;};
  const onNativeCrash=()=>{record.nativeCrash=true;crashed?.();};
  page.on('crash',onPageCrash);
  try{
    renderer=await context.newCDPSession(page);system=await browser.newBrowserCDPSession();
    renderer.on('Inspector.targetCrashed',onNativeCrash);await renderer.send('Inspector.enable');
    const notification=new Promise(resolve=>{crashed=resolve;});
    const {processInfo}=await system.send('SystemInfo.getProcessInfo');
    assert.equal(owned.get(browser),context,'Local browser ownership must still be current');
    assert.deepEqual(browser.contexts(),[context],'No context may join while the renderer inventory is read');
    assert.deepEqual(context.pages(),[page],'No page may join while the renderer inventory is read');
    const renderers=[...new Set(processInfo.filter(row=>row.type==='renderer').map(row=>row.id))];
    const protectedIds=new Set([process.pid,process.ppid,...processInfo.filter(row=>row.type!=='renderer').map(row=>row.id)]);
    assert.ok(renderers.length>0&&renderers.length<=16,'One fixture page must have a bounded, nonempty renderer process set');
    for(const id of renderers)assert.ok(Number.isSafeInteger(id)&&id>1&&id<2**31&&!protectedIds.has(id),'Only valid renderer PIDs reported by this owned browser may be terminated');
    record.rendererCount=renderers.length;
    // No process-name scan or browser/GPU/network kill. SIGKILL cannot run the
    // held gesture's keyup, pagehide or unload save handlers.
    for(const id of renderers)process.kill(id,'SIGKILL');
    await bounded(notification,'Native renderer crash notification');
    await bounded(assert.rejects(page.evaluate(()=>true),/crash|closed|detached/i,'The previous document must no longer execute'),'Crashed-document rejection');
    record.oldDocumentRejected=true;record.browserSurvived=browser.isConnected();
    assert.ok(record.browserSurvived,'The browser and its IndexedDB partition must survive the renderer');
    await page.close();
  }catch(error){record.error=String(error.message);throw error;}
  finally{
    page.off('crash',onPageCrash);renderer?.off('Inspector.targetCrashed',onNativeCrash);
    await Promise.allSettled([renderer?.detach(),system?.detach()]);
    const output=path.resolve('test-results/sketch-drafts');mkdirSync(output,{recursive:true});
    appendFileSync(path.join(output,'renderer-crashes.jsonl'),JSON.stringify(record)+'\n');
    console.log('RENDERER_CRASH_PROOF '+JSON.stringify(record));
  }
}

module.exports={openCrashFixture,crashRenderer};
