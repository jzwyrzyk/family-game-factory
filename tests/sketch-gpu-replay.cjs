// Exercise the built editor on Chromium's accelerated Canvas2D raster path, including on GPU-less CI.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {once} = require('node:events');
const fs = require('node:fs/promises');
const {chromium} = require('playwright');
const {buildSync} = require('esbuild');
const {start} = require('./browser-server.cjs');
const {openDrawingOptions, openArtMore} = require('./art-ui.cjs');

const hash = bytes => createHash('sha256').update(bytes).digest('hex');

async function keptPictures(page) {
  return page.evaluate(async () => {
    const request = r => new Promise((resolve, reject) => {
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
    });
    const db = await request(indexedDB.open('family-private-drawings-v1'));
    try {
      const rows = await request(db.transaction('drawings').objectStore('drawings').getAll());
      return rows.map(({id, owner, name, sha256, sourceId, sourceSha256, bytes}) =>
        ({id, owner, name, sha256, sourceId, sourceSha256, bytes: Array.from(new Uint8Array(bytes))}));
    } finally { db.close(); }
  });
}

// Change precisely one alpha sample and retain the original, checksum-valid marks.
async function alterOnePixel(page, bytes) {
  const raster = await page.evaluate(async encoded => {
    const image = await createImageBitmap(new Blob([Uint8Array.from(encoded)], {type:'image/png'}));
    const canvas = document.createElement('canvas');
    canvas.width = image.width;
    canvas.height = image.height;
    const context = canvas.getContext('2d', {willReadFrequently:true});
    context.drawImage(image, 0, 0);
    image.close();
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
    if (pixels.data[3] !== 0) throw Error('Expected a clear corner of the test drawing');
    pixels.data[3] = 1;
    context.putImageData(pixels, 0, 0);
    const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
    const check = await createImageBitmap(blob);
    context.clearRect(0, 0, canvas.width, canvas.height);
    context.drawImage(check, 0, 0);
    check.close();
    const actual = context.getImageData(0, 0, canvas.width, canvas.height);
    if (!actual.data.every((value, i) => value === pixels.data[i])) throw Error('Unexpected changed raster samples');
    return Array.from(new Uint8Array(await blob.arrayBuffer()));
  }, Array.from(bytes));
  return withOriginalMarks(bytes, raster);
}

function withOriginalMarks(original, raster) {
  assert.equal(original.toString('ascii', 37, 41), 'jeMS');
  const sourceChunk = original.subarray(33, 33 + 12 + original.readUInt32BE(33));
  const png = Buffer.from(raster);
  return Buffer.concat([png.subarray(0, 33), sourceChunk, png.subarray(33)]);
}

async function sameCanvasPixels(paper, original) {
  return paper.evaluate(async (canvas, bytes) => {
    const displayed = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
    async function decode(blob) {
      const bitmap = await createImageBitmap(blob);
      const reader = document.createElement('canvas');
      reader.width = bitmap.width;
      reader.height = bitmap.height;
      const context = reader.getContext('2d', {willReadFrequently:true});
      context.drawImage(bitmap, 0, 0);
      bitmap.close();
      return context.getImageData(0, 0, reader.width, reader.height).data;
    }
    const expected = await decode(new Blob([Uint8Array.from(bytes)], {type:'image/png'}));
    const actual = await decode(displayed);
    return expected.length === actual.length && expected.every((channel, i) => channel === actual[i]);
  }, Array.from(original));
}

async function assertEditorPixels(paper, original) {
  // Loading the local stamps also triggers the editor's initial full repaint.
  await paper.page().waitForFunction(() => document.querySelector('dialog.drawing-paint [data-stamp=blue]:enabled'));
  assert.equal(await sameCanvasPixels(paper, original), true, 'The editable canvas must actually display every original RGBA sample');
}

// Simulate the older whole-page redraw using the real renderer and the same
// captured marks, on an isolated fixture page without changing the application.
async function wholePageOriginal(browser, sheet, original) {
  const fixture = await browser.newPage();
  try {
    const renderer = buildSync({entryPoints:[require.resolve('../src/drawing/workspace-engine.ts')],
      bundle:true, format:'iife', globalName:'testPaper', write:false});
    await fixture.addScriptTag({content:renderer.outputFiles[0].text});
    const raster = await fixture.evaluate(async sheet => {
      const {width, height} = testPaper.sheetSize(sheet);
      for (const mode of ['per-mark', 'whole-page']) {
        const canvas = document.createElement('canvas');
        canvas.id = mode;
        canvas.width = width;
        canvas.height = height;
        document.body.append(canvas);
        testPaper.renderPaper(canvas.getContext('2d'), sheet, mode);
      }
      const png = await new Promise(resolve => document.getElementById('whole-page').toBlob(resolve, 'image/png'));
      return Array.from(new Uint8Array(await png.arrayBuffer()));
    }, sheet);
    assert.equal(await sameCanvasPixels(fixture.locator('#per-mark'), original), true);
    const sameRaster = await sameCanvasPixels(fixture.locator('#whole-page'), original);
    console.log(sameRaster ? 'Canvas2D produced identical samples for both rendering modes on this browser'
      : 'Canvas2D produced distinct per-mark and whole-page samples for the same strokes');
    return withOriginalMarks(original, raster);
  } finally { await fixture.close(); }
}

async function acceleratedSketchReplay(base) {
  // The full Playwright Chromium channel includes ANGLE+SwiftShader. CDP must confirm
  // Canvas2D is actually accelerated, otherwise a software-only run would mask the defect.
  const browser = await chromium.launch({
    channel:'chromium', executablePath:process.env.CHROMIUM_PATH, headless:true, args:['--use-angle=swiftshader'],
  });
  try {
    const cdp = await browser.newBrowserCDPSession();
    const {gpu} = await cdp.send('SystemInfo.getInfo');
    assert.equal(gpu.featureStatus['2d_canvas'], 'enabled', 'Chromium must use accelerated Canvas2D');
    const page = await browser.newPage({viewport:{width:1280, height:900}});
    const errors = [], posts = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', req => { if (req.method() === 'POST') posts.push(req.url()); });
    await page.route('**/factory-config.json', route => route.abort());
    await page.goto(base);
    await page.locator('#artDrawButton').click();
    const editor = page.locator('dialog.drawing-paint'), paper = editor.locator('[data-paper]');
    await openDrawingOptions(editor);
    await editor.locator('[data-background]').selectOption('clear');
    await editor.locator('[data-title]').fill('Accelerated crayon');
    await editor.locator('[data-options] > summary').click();
    const bounds = await paper.boundingBox();
    const move = (x, y) => page.mouse.move(bounds.x + bounds.width*x, bounds.y + bounds.height*y);
    async function stroke(points) {
      await move(...points[0]);
      await page.mouse.down();
      for (const point of points.slice(1)) await move(...point);
      await page.mouse.up();
    }
    await stroke([[0.31,0.42], [0.36,0.38], [0.43,0.46], [0.49,0.41]]);
    await stroke([[0.52,0.38], [0.52,0.42], [0.56,0.41], [0.57,0.45]]);
    await stroke([[0.51,0.40]]);
    await stroke([[0.46,0.58], [0.49,0.61], [0.56,0.56]]);
    await editor.locator('[data-draft-state]').filter({hasText:/^Saved on this device$/}).waitFor();
    await page.reload();
    await page.locator('#artResumeDrafts').click();
    const picker = page.locator('.dp-draft-picker');
    const downloaded = page.waitForEvent('download');
    await picker.getByRole('button', {name:'Download drawing'}).click();
    const original = await fs.readFile(await (await downloaded).path());
    const sheet = JSON.parse(original.toString('utf8', 41, 41 + original.readUInt32BE(33)));
    assert.equal(sheet.marks.length, 4, 'All four separate pointer strokes must be in the checkpoint');
    assert.ok(sheet.marks.some(mark => mark.tool === 'brush' && mark.points.length >= 3));
    await picker.getByRole('button', {name:'Open my drawing'}).click();
    await page.waitForFunction(() => document.querySelector('dialog.drawing-paint[open]') ||
      document.querySelector('[data-draft-error]')?.textContent);
    assert.equal(await editor.count(), 1, 'An unchanged accelerated freehand draft must reopen: ' +
      (await page.locator('[data-draft-error]').allTextContents()).join(' '));
    assert.equal(await editor.locator('[data-title]').inputValue(), 'Accelerated crayon');
    await assertEditorPixels(paper, original);
    await editor.locator('[data-save]').click();
    await editor.waitFor({state:'detached'});
    const [first] = await keptPictures(page);
    assert.equal(first.sha256, hash(original));
    assert.deepEqual(Buffer.from(first.bytes), original, 'Keep preserves the acknowledged PNG bytes');
    const keepDrawing = page.getByRole('button', {name:'Keep drawing', exact:true});
    async function openKept(id) {
      await page.reload();
      await page.locator('[data-art-id="'+id+'"]').click();
      await keepDrawing.click();
      await editor.waitFor();
    }
    async function editAndReopen(parent) {
      await openKept(parent.id);
      await assertEditorPixels(paper, parent.bytes);
      await paper.press('Enter');
      await editor.locator('[data-save]').click();
      await editor.waitFor({state:'detached'});
      const rows = await keptPictures(page);
      const revised = rows.find(row => row.sourceId === parent.id);
      assert.ok(revised, 'Keep drawing creates a linked new version');
      assert.equal(revised.owner, parent.owner);
      assert.equal(revised.sourceSha256, parent.sha256);
      assert.notEqual(revised.sha256, parent.sha256);
      assert.deepEqual(rows.find(row => row.id === parent.id), parent);
      await openKept(revised.id);
      await assertEditorPixels(paper, revised.bytes);
      await editor.locator('[data-exit]').click();
    }
    await editAndReopen(first);
    const whole = await wholePageOriginal(browser, sheet, original);
    await page.reload();
    await page.locator('#artUpload').setInputFiles({name:'Whole page.png', mimeType:'image/png', buffer:whole});
    await page.locator('#artDetailTitle').filter({hasText:'Whole page'}).waitFor();
    const wholeKept = (await keptPictures(page)).find(row => row.name === 'Whole page');
    assert.deepEqual(Buffer.from(wholeKept.bytes), whole);
    await editAndReopen(wholeKept);
    const saved = await keptPictures(page);
    const altered = await alterOnePixel(page, original);
    await page.reload();
    await page.locator('#artUpload').setInputFiles({name:'Changed alpha.png', mimeType:'image/png', buffer:altered});
    await page.locator('#artDetailTitle').filter({hasText:'Changed alpha'}).waitFor();
    await openArtMore(page);
    await keepDrawing.click();
    await page.getByText('These marks could not reopen exactly.', {exact:false}).first().waitFor({state:'attached'});
    assert.equal(await editor.count(), 0, 'A one-channel mismatch must remain raster-only');
    const afterRefusal = await keptPictures(page);
    assert.deepEqual(Buffer.from(afterRefusal.find(row => row.name === 'Changed alpha').bytes), altered);
    assert.deepEqual(afterRefusal.filter(row => row.name !== 'Changed alpha'), saved);
    assert.deepEqual(errors, []);
    assert.deepEqual(posts, []);
    console.log('PASS accelerated Canvas2D draft reopen, exact Keep, editing and reopening both render modes, and one-alpha mismatch refusal');
  } finally { await browser.close(); }
}

module.exports = acceleratedSketchReplay;

if (require.main === module) {
  (async () => {
    const server = start(process.env.ART_TEST_DIST || 'dist');
    try {
      if (!server.listening) await once(server, 'listening');
      await acceleratedSketchReplay('http://127.0.0.1:'+server.address().port+'/arcade/?art=1');
    } finally { await new Promise(resolve => server.close(resolve)); }
  })().catch(error => { console.error(error); process.exitCode = 1; });
}
