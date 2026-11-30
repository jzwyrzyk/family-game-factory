/* Real browser storage, downloads and source handlers. Synthetic local fixtures;
 * live parent-cookie authorization is covered separately by server tests. */
const assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs');
const {build}=require('esbuild'),{chromium}=require('playwright');
(async()=>{
 const bundle=await build({stdin:{contents:`import './src/legacy/store.js'; export * from './src/parent/access'; export * from './src/storage/complete-backup'; export * from './src/rewards/backup'; export * from './src/rewards/service'; export * from './src/rewards/store'; export * from './src/rewards/write-guard'; export * from './src/drawing/store'; export * from './src/drawing/library'; export * from './src/assets/private-drawings';`,resolveDir:process.cwd()},bundle:true,write:false,format:'iife',globalName:'fixture',platform:'browser',define:{'import.meta.env.MODE':'"parent-backup-fixture"'}});
 const server=http.createServer((request,response)=>{response.setHeader('Content-Type',request.url==='/fixture.js'?'text/javascript':'text/html');response.end(request.url==='/fixture.js'?bundle.outputFiles[0].text:`<!doctype html><html${request.url.includes('beta')?' data-private-beta="true"':''}><body><p id="studioGlobalStatus"></p><main><section class="panel"><button id="exportData">Export progress</button><label for="importData">Restore progress</label><input id="importData" type="file" hidden></section></main><script src="/fixture.js"></script></body></html>`);}).listen(0,'127.0.0.1');
 await new Promise(resolve=>server.listening?resolve():server.once('listening',resolve));let browser;
 try{
  browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox'],headless:true});
  const page=await browser.newPage({acceptDownloads:true});let downloads=0;page.on('download',()=>downloads++);
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  await page.evaluate(async()=>{await fixture.installRewardWriteGuard();FG.studio={flushDraft(){}};FG.creation={flush(){}};window.rewards=fixture.installRewards();fixture.installRewardBackupControls(rewards);fixture.registerParentAccessTransport({mode:'local'});});
  await page.locator('#exportData').click();await page.waitForFunction(()=>document.getElementById('studioGlobalStatus').textContent.includes('grown-up view'));assert.equal(downloads,0);
  const reset=await page.evaluate(async()=>{const before=JSON.stringify(FG.store.data);try{await FG.store.reset();return {denied:false};}catch(error){return {denied:true,unchanged:before===JSON.stringify(FG.store.data),message:error.message};}});assert.equal(reset.denied,true);assert.equal(reset.unchanged,true);
  await page.evaluate(()=>fixture.confirmLocalParentAccess());
  const progressPending=page.waitForEvent('download');await page.locator('#exportData').click();const progress=await progressPending;assert.ok(JSON.parse(fs.readFileSync(await progress.path(),'utf8')).profiles.length);
  const readablePending=page.waitForEvent('download');await page.locator('#downloadLocalCopyGuide').click();const readable=await readablePending;assert.match(fs.readFileSync(await readable.path(),'utf8'),/progress-only copy for this device/);
  const original=await page.evaluate(async()=>{const canvas=document.createElement('canvas');canvas.width=32;canvas.height=32;canvas.getContext('2d').fillRect(1,1,20,20);const bytes=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));const picture=await fixture.saveDrawing(FG.store.current().id,'Synthetic exact picture',bytes);window.archive=await fixture.captureCompleteRecovery(rewards);return {sha256:picture.sha256,id:archive.manifest.id,checksum:archive.manifest.checksum};});
  await page.locator('#recovery-show').click();await page.locator('#recovery-preview-'+original.id).waitFor();await page.locator('#recovery-preview-'+original.id).click();await page.locator('#recovery-download').waitFor();
  const archivePending=page.waitForEvent('download');await page.locator('#recovery-download').click();const complete=await archivePending;const archive=JSON.parse(fs.readFileSync(await complete.path(),'utf8'));assert.equal(archive.manifest.checksum,original.checksum);
  const completeGuidePending=page.waitForEvent('download');await page.locator('#recovery-guide').click();const completeGuide=await completeGuidePending,guide=fs.readFileSync(await completeGuide.path(),'utf8');assert.ok(guide.includes(original.sha256));assert.ok(guide.includes(original.checksum));assert.match(guide,/1 picture records/);
  assert.equal(await page.evaluate(()=>archive.manifest.checksum),original.checksum,'readable guide leaves the actual recovery archive unchanged');
  // Hold the actual payload read across a Parent Mode close. No download can
  // escape on completion even though capture began in an authorized view.
  const beforeLate=downloads;
  await page.evaluate(()=>{const original=fixture.RewardsStore.prototype.export;fixture.RewardsStore.prototype.export=async function(){window.captureStarted=true;await new Promise(resolve=>window.finishCapture=resolve);return original.call(this);};});
  await page.locator('#exportData').click();await page.waitForFunction(()=>window.captureStarted);
  await page.evaluate(async()=>{await fixture.clearParentAccess();window.finishCapture();});
  await page.waitForFunction(()=>document.getElementById('studioGlobalStatus').textContent.includes('changed'));assert.equal(downloads,beforeLate);
  assert.equal(await page.locator('#jemsRecoveryPreview').isVisible(),false);
  const context=await browser.newContext(),beta=await context.newPage();await beta.goto(`http://127.0.0.1:${server.address().port}/beta`);
  await beta.evaluate(async()=>{await fixture.installRewardWriteGuard();window.rewards=fixture.installRewards();fixture.installRewardBackupControls(rewards);});
  assert.equal(await beta.locator('#recovery-import').count(),0);assert.equal(await beta.locator('#recovery-import-file').count(),0);
  assert.equal(await beta.locator('label[for="importData"]').isVisible(),false);assert.equal(await beta.locator('#importData').isDisabled(),true);
  assert.match(await beta.locator('#recovery-beta-import-note').innerText(),/approved cloud and workshop recovery/);
  const results={synthetic:true,closedProgressExportDenied:true,closedResetDeniedWithoutMutation:true,progressGuideScope:true,completeGuideExactArtFingerprint:true,archiveUnchanged:true,lateDownloadStoppedAfterLock:true,betaFileRecoveryHiddenWithAlternatives:true};
  fs.mkdirSync('test-results/parent-backup',{recursive:true});fs.writeFileSync('test-results/parent-backup/results.json',JSON.stringify(results,null,2));console.log(JSON.stringify(results,null,2));
 }finally{await browser?.close();await new Promise(resolve=>server.close(resolve));}
})().catch(error=>{console.error(error);process.exitCode=1;});
