const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const {openCrashFixture,crashRenderer}=require('./renderer-crash-fixture.cjs');
const {openDrawingOptions}=require('./art-ui.cjs');

async function stored(page) {
  return page.evaluate(async()=>{
    const request=r=>new Promise((resolve,reject)=>{r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
    const db=await request(indexedDB.open('family-private-drawings-v1'));
    try {
      const tx=db.transaction(['meta','drawings']),[meta,images]=await Promise.all([request(tx.objectStore('meta').getAll()),request(tx.objectStore('drawings').getAll())]);
      const drafts=await Promise.all(meta.filter(row=>row.id.startsWith('sketch-draft:')).map(async row=>{
        const d=row.draft,v=new DataView(d.bytes),sheet=JSON.parse(new TextDecoder().decode(new Uint8Array(d.bytes,41,v.getUint32(33))));
        const actual=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',d.bytes)),b=>b.toString(16).padStart(2,'0')).join('');
        return {id:d.id,owner:d.owner,name:d.name,revision:d.revision,sha256:d.sha256,actual,sheet};
      }));
      return {drafts,images:images.map(row=>({id:row.id,owner:row.owner,sha256:row.sha256,sourceId:row.sourceId})),tombstones:meta.filter(row=>row.id.startsWith('sketch-draft-deleted:')).map(row=>row.tombstone)};
    } finally {db.close();}
  });
}
async function saved(page) {
  await page.locator('[data-draft-state]').filter({hasText:/^Saved on this device$/}).waitFor();
}

module.exports=async function sketchDraftRecovery(base) {
  const {browser,context}=await openCrashFixture({viewport:{width:1280,height:900},hasTouch:true});
  try {
    const errors=[],posts=[];
    await context.route('**/factory-config.json',r=>r.fulfill({contentType:'application/json',body:'{"version":1,"mode":"unavailable"}'}));
    context.on('page',page=>{page.on('pageerror',error=>errors.push(error.message));page.on('request',request=>{if(request.method()==='POST')posts.push(request.url());});});
    const output=path.resolve('test-results/sketch-drafts');await fs.mkdir(output,{recursive:true});
    let page=await context.newPage();
    await page.goto(base);await page.locator('#artDrawButton').click();
    let editor=page.locator('dialog.drawing-paint'),paper=editor.locator('[data-paper]');
    const owners=await page.evaluate(()=>({first:FG.store.current().id,second:FG.store.familyProfiles().find(p=>p.id!==FG.store.current().id).id}));
    await openDrawingOptions(editor);await editor.locator('[data-title]').fill('Sleepy comet');
    await context.setOffline(true);
    await paper.focus();await page.keyboard.down('Space');await paper.press('ArrowRight');await paper.press('ArrowDown');
    await saved(page);
    const beforeCrash=await stored(page),protectedDraft=beforeCrash.drafts.find(row=>row.owner===owners.first);
    assert.equal(protectedDraft.name,'Sleepy comet');assert.equal(protectedDraft.sha256,protectedDraft.actual);
    assert.ok(protectedDraft.sheet.marks[0].points.length>=3,'long held gesture checkpoints before pointer/key completion');
    assert.deepEqual(beforeCrash.images,[],'pre-Keep drawing creates no kept picture');
    await page.screenshot({path:path.join(output,'desktop-saved.png')});
    // Terminate the renderer without keyup, Close, visibility or unload flush.
    await crashRenderer(context,page,'modern-held-gesture');
    await context.setOffline(false);
    page=await context.newPage();await page.goto(base);
    await page.locator('#artResumeDrafts').click();
    await page.locator('.dp-draft-picker').getByRole('button',{name:'Open my drawing',exact:true}).click();
    editor=page.locator('dialog.drawing-paint');paper=editor.locator('[data-paper]');
    assert.equal(await editor.locator('[data-title]').inputValue(),'Sleepy comet');
    assert.deepEqual((await stored(page)).drafts.find(row=>row.id===protectedDraft.id),protectedDraft,'renderer crash preserves exact acknowledged checkpoint and stable identity');
    const rewardKeys=await page.evaluate(()=>Object.fromEntries(Object.keys(localStorage).filter(key=>/rewards|pals/.test(key)).map(key=>[key,localStorage.getItem(key)])));

    await page.evaluate(()=>{
      const native=IDBObjectStore.prototype.put;window.restoreDraftWrites=()=>{IDBObjectStore.prototype.put=native;};
      IDBObjectStore.prototype.put=function(row,...rest){if(this.name==='meta' && row.id.startsWith('sketch-draft-size:'))throw new DOMException('The device storage is full','QuotaExceededError');return native.call(this,row,...rest);};
    });
    await paper.press('Enter');
    await editor.locator('[data-draft-state]').filter({hasText:'Latest changes are not saved'}).waitFor();
    assert.deepEqual((await stored(page)).drafts.find(row=>row.id===protectedDraft.id),protectedDraft,'failed automatic replacement leaves prior exact checkpoint');
    assert.deepEqual((await stored(page)).images,[]);
    await page.screenshot({path:path.join(output,'desktop-retry.png')});
    await page.setViewportSize({width:390,height:844});await editor.locator('[data-draft-retry]').scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(output,'phone-retry.png')});await page.setViewportSize({width:1280,height:900});
    const download=page.waitForEvent('download');await editor.locator('[data-draft-download]').click();
    const exported=await fs.readFile(await (await download).path());
    const marks=JSON.parse(exported.subarray(41,41+exported.readUInt32BE(33)).toString('utf8')).marks;
    assert.equal(marks.length,2,'failure download retains newest uncommitted editable marks');
    await page.evaluate(()=>window.restoreDraftWrites());
    await editor.locator('[data-draft-retry]').click();await saved(page);
    const retried=(await stored(page)).drafts.find(row=>row.id===protectedDraft.id);
    assert.ok(retried.revision>protectedDraft.revision);assert.equal(retried.sheet.marks.length,2);
    assert.equal(retried.sha256,retried.actual);
    await editor.locator('[data-undo]').click();await saved(page);
    assert.equal((await stored(page)).drafts.find(row=>row.id===protectedDraft.id).sheet.marks.length,1,'Undo checkpoints its actual selected state');
    await editor.locator('[data-redo]').click();await saved(page);
    assert.equal((await stored(page)).drafts.find(row=>row.id===protectedDraft.id).sheet.marks.length,2,'Redo remains protected independently of Keep');
    assert.deepEqual(await page.evaluate(()=>Object.fromEntries(Object.keys(localStorage).filter(key=>/rewards|pals/.test(key)).map(key=>[key,localStorage.getItem(key)]))),rewardKeys,'autosave and retries never award rewards');
    await editor.locator('[data-exit]').click();await editor.waitFor({state:'detached'});
    await page.locator('#artResumeDrafts').waitFor();
    await page.evaluate(async id=>{if(!FG.store.choose(id))throw Error('Profile switch blocked');window.dispatchEvent(new Event('factory-profile'));await FG.artStudio.open();},owners.second);
    assert.equal(await page.locator('#artResumeDrafts').isVisible(),false,'sibling shelf does not reveal private unfinished art');
    await page.locator('#artDrawButton').click();editor=page.locator('dialog.drawing-paint');
    await openDrawingOptions(editor);await editor.locator('[data-title]').fill('Sibling ship');await editor.locator('[data-paper]').press('Enter');await saved(page);
    await editor.locator('[data-exit]').click();await editor.waitFor({state:'detached'});
    await page.evaluate(async id=>{if(!FG.store.choose(id))throw Error('Profile switch blocked');window.dispatchEvent(new Event('factory-profile'));await FG.artStudio.open();},owners.first);
    await page.setViewportSize({width:390,height:844});
    await page.locator('#artResumeDrafts').click();
    const picker=page.locator('.dp-draft-picker');await picker.waitFor();assert.equal(await picker.locator('.dp-draft-card').count(),1);
    assert.equal(await picker.getByText('Sibling ship').count(),0);
    await page.screenshot({path:path.join(output,'phone-resume.png')});
    await picker.getByRole('button',{name:'Open my drawing',exact:true}).click();editor=page.locator('dialog.drawing-paint');
    await editor.locator('[data-save]').scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(output,'phone-saved.png')});
    await page.setViewportSize({width:844,height:390});await editor.locator('[data-focus]').click();
    await page.screenshot({path:path.join(output,'landscape-focus.png')});
    const latest=(await stored(page)).drafts.find(row=>row.id===protectedDraft.id);
    await editor.locator('[data-save]').click();await editor.waitFor({state:'detached'});
    const kept=await stored(page);
    assert.equal(kept.images.length,1);assert.equal(kept.images[0].id,protectedDraft.id);assert.equal(kept.images[0].sha256,latest.sha256);
    assert.equal(kept.drafts.length,1);assert.equal(kept.drafts[0].owner,owners.second,'Keep consumes only initiating child’s draft');
    assert.ok(kept.tombstones.some(row=>row.id===protectedDraft.id && row.reason==='kept'));
    assert.deepEqual(errors,[]);assert.deepEqual(posts,[]);
    console.log('PASS held-gesture crash/reopen, offline local save, quota/download/retry, Undo/Redo, sibling isolation and explicit exact Keep; no POSTs or rewards');
  } finally {await browser.close();}
};
