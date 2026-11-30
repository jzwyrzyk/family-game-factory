const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const {openCrashFixture,crashRenderer}=require('./renderer-crash-fixture.cjs');
const {openArtMore}=require('./art-ui.cjs');
async function stored(page){return page.evaluate(async()=>{
  const request=r=>new Promise((resolve,reject)=>{r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
  const db=await request(indexedDB.open('family-private-drawings-v1'));
  try{
    const tx=db.transaction(['meta','drawings']),[meta,images]=await Promise.all([request(tx.objectStore('meta').getAll()),request(tx.objectStore('drawings').getAll())]);
    const drafts=meta.filter(row=>row.id.startsWith('sketch-draft:')).map(({draft})=>{
      const view=new DataView(draft.bytes);let strokes=-1;
      for(let at=8;at+12<=draft.bytes.byteLength;at+=view.getUint32(at)+12){if(view.getUint32(at+4)===0x6a654d53){strokes=view.getUint16(at+10);break;}}
      return {id:draft.id,name:draft.name,sha256:draft.sha256,revision:draft.revision,sourceKind:draft.sourceKind,sourceId:draft.sourceId,sourceSha256:draft.sourceSha256,strokes,bytes:[...new Uint8Array(draft.bytes)]};
    });
    return {drafts,images:images.map(row=>({id:row.id,name:row.name,sha256:row.sha256,sourceId:row.sourceId,sourceSha256:row.sourceSha256,bytes:[...new Uint8Array(row.bytes)]}))};
  }finally{db.close();}
});}
const saved=page=>page.locator('.legacy-crayons [data-draft-state]').filter({hasText:/^Saved on this device$/}).waitFor();
module.exports=async function crayonDraftRecovery(base,fixture){
  const {browser,context}=await openCrashFixture({viewport:{width:1280,height:900}}),errors=[],posts=[];
  try{
    await context.route('**/factory-config.json',r=>r.fulfill({contentType:'application/json',body:'{"version":1,"mode":"unavailable"}'}));
    context.on('page',page=>{page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()==='POST')posts.push(r.url());});});
    const output=path.resolve('test-results/sketch-drafts');await fs.mkdir(output,{recursive:true});
    let page=await context.newPage();
    const reopen=async()=>{
      page=await context.newPage();await page.goto(base);await page.locator('#artResumeDrafts').click();
      await page.locator('.dp-draft-picker').getByRole('button',{name:'Open my drawing',exact:true}).click();
      await page.locator('dialog.legacy-crayons').waitFor();
    };
    await page.goto(base);await page.locator('#artUpload').setInputFiles({name:'Original old Pebble.png',mimeType:'image/png',buffer:fixture});
    await openArtMore(page);
    await page.getByRole('button',{name:'Keep drawing',exact:true}).click();
    let editor=page.locator('dialog.legacy-crayons'),paper=editor.locator('[data-paper]');
    await editor.waitFor();const original=(await stored(page)).images[0];assert.deepEqual(Buffer.from(original.bytes),fixture);
    await editor.locator('[data-title]').fill('Protected old Pebble');
    await paper.focus();await page.keyboard.down('Space');await paper.press('ArrowRight');await paper.press('ArrowDown');await saved(page);
    const before=(await stored(page)).drafts[0];assert.equal(before.sourceKind,'crayon');assert.ok(before.strokes>0);
    assert.equal((await stored(page)).images.length,1,'legacy held-gesture checkpoint does not Keep a new original');
    await crashRenderer(context,page,'legacy-held-gesture');await reopen();editor=page.locator('dialog.legacy-crayons');paper=editor.locator('[data-paper]');
    assert.equal(await editor.locator('[data-title]').inputValue(),'Protected old Pebble');
    assert.deepEqual((await stored(page)).drafts[0],before,'legacy renderer crash resumes the exact acknowledged binary PNG without rewriting it');
    await page.evaluate(()=>{
      const native=IDBObjectStore.prototype.put;window.restoreCrayonWrites=()=>{IDBObjectStore.prototype.put=native;};
      IDBObjectStore.prototype.put=function(row,...args){if(this.name==='meta'&&row.id.startsWith('sketch-draft-size:'))throw new DOMException('The device storage is full','QuotaExceededError');return native.call(this,row,...args);};
    });
    await editor.locator('[data-undo]').click();await editor.locator('[data-draft-state]').filter({hasText:'Latest changes are not saved'}).waitFor();
    assert.deepEqual((await stored(page)).drafts[0],before,'failed legacy automatic write retains the prior binary source');
    const downloading=page.waitForEvent('download');await editor.locator('[data-draft-download]').click();
    const latestDownload=await fs.readFile(await (await downloading).path());
    assert.notDeepEqual(latestDownload,Buffer.from(before.bytes),'legacy failure download captures newest editable state');
    assert.equal(latestDownload.toString('ascii',latestDownload.length-8,latestDownload.length-4),'IEND');
    await page.evaluate(()=>window.restoreCrayonWrites());await editor.locator('[data-draft-retry]').click();await saved(page);
    assert.equal((await stored(page)).drafts[0].strokes,before.strokes-1);
    await editor.getByLabel('Clear background').uncheck();await saved(page);
    assert.equal(await paper.evaluate(canvas=>canvas.getContext('2d').getImageData(0,0,1,1).data[3]),255);
    page.once('dialog',dialog=>dialog.accept());await editor.locator('[data-clear]').click();await saved(page);
    assert.equal((await stored(page)).drafts[0].strokes,0,'cleared binary work remains a protected draft');
    await crashRenderer(context,page,'legacy-cleared-draft');await reopen();editor=page.locator('dialog.legacy-crayons');paper=editor.locator('[data-paper]');
    assert.equal(await editor.locator('[data-save]').isEnabled(),false,'reopened empty draft is not implicitly kept');
    await paper.press('Enter');await saved(page);
    const ready=(await stored(page)).drafts[0];
    await page.evaluate(()=>{
      const native=IDBObjectStore.prototype.add;
      IDBObjectStore.prototype.add=function(...args){if(this.name==='drawings'){IDBObjectStore.prototype.add=native;throw new DOMException('The device storage is full','QuotaExceededError');}return native.apply(this,args);};
    });
    await editor.locator('[data-save]').click();await editor.locator('[data-message]').filter({hasText:/full/i}).waitFor();
    assert.deepEqual((await stored(page)).drafts[0],ready,'failed explicit legacy Keep leaves the exact protected draft');
    assert.equal((await stored(page)).images.length,1);
    await crashRenderer(context,page,'legacy-interrupted-keep');await reopen();editor=page.locator('dialog.legacy-crayons');
    await page.screenshot({path:path.join(output,'legacy-resumed.png')});
    await editor.locator('[data-save]').click();await editor.waitFor({state:'detached'});
    const result=await stored(page),kept=result.images.find(row=>row.id===ready.id);
    assert.ok(kept);assert.deepEqual(kept.bytes,ready.bytes);assert.equal(kept.sha256,ready.sha256);
    assert.equal(kept.sourceId,original.id);assert.equal(kept.sourceSha256,original.sha256);
    assert.deepEqual(Buffer.from(result.images.find(row=>row.id===original.id).bytes),fixture,'all legacy recovery work leaves the original fixture unchanged');
    assert.deepEqual(result.drafts,[]);await page.getByRole('region',{name:'Your saved drawing'}).waitFor();
    assert.deepEqual(errors,[]);assert.deepEqual(posts,[]);
    console.log('PASS legacy binary held-gesture crash/reopen, quota/download/retry, clear/reopen, interrupted exact Keep and immutable original; zero POSTs');
  }finally{await browser.close();}
};
