const assert = require('node:assert/strict');
const {existsSync} = require('node:fs');
const {resolve} = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const {openDetails, openArtMore, openDrawingOptions, finishArtSave} = require('../../tests/art-ui.cjs');

async function stroke(page, canvas, points) {
  const box = await canvas.boundingBox();
  const at = ([x, y]) => ({x: box.x + x * box.width, y: box.y + y * box.height});
  const first = at(points[0]);
  await page.mouse.move(first.x, first.y);
  await page.mouse.down();
  for (const point of points.slice(1)) {
    const next = at(point);
    await page.mouse.move(next.x, next.y, {steps: 4});
  }
  await page.mouse.up();
}

async function library(app) {
  return app.locator('#page-art-studio').evaluate(async () => {
    const db = await new Promise((resolve, reject) => {
      const request = indexedDB.open('family-private-drawings-v1');
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    try {
      const records = name => new Promise((resolve, reject) => {
        const request = db.transaction(name).objectStore(name).getAll();
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      });
      const [drawings, rigs] = await Promise.all([records('drawings'), records('rigs')]);
      return {
        drawings: await Promise.all(drawings.map(async drawing => {
          const bytes = new Uint8Array(drawing.bytes), view = new DataView(drawing.bytes);
          let sheet;
          for (let at = 8; at + 12 <= bytes.length;) {
            const length = view.getUint32(at);
            if (String.fromCharCode(...bytes.subarray(at + 4, at + 8)) === 'jeMS') {
              sheet = JSON.parse(new TextDecoder().decode(bytes.subarray(at + 8, at + 8 + length)));
              break;
            }
            at += length + 12;
          }
          const image = await createImageBitmap(new Blob([drawing.bytes], {type: drawing.mime}));
          const canvas = document.createElement('canvas');
          canvas.width = image.width; canvas.height = image.height;
          canvas.getContext('2d').drawImage(image, 0, 0); image.close();
          return {id: drawing.id, name: drawing.name, hash: drawing.sha256, sourceId: drawing.sourceId,
            sourceSha256: drawing.sourceSha256, sheet, raster: canvas.toDataURL()};
        })), rigs
      };
    } finally {db.close();}
  });
}

async function selectPart(canvas, points, sourceSize) {
  // The parts page fits the original image inside its canvas with a 12px inset.
  // Include the review shell's display scaling when choosing actual hit points.
  const box = await canvas.boundingBox();
  const local = await canvas.evaluate(element => {
    const rect = element.getBoundingClientRect();
    return {width: rect.width, height: rect.height};
  });
  const scale = Math.min((local.width - 24) / sourceSize.width, (local.height - 24) / sourceSize.height);
  const width = sourceSize.width * scale, height = sourceSize.height * scale;
  for (const [x, y] of points) await canvas.click({position: {
    x: ((local.width - width) / 2 + x * width) * box.width / local.width,
    y: ((local.height - height) / 2 + y * height) * box.height / local.height
  }});
}

async function main() {
  const file = resolve(process.argv[2] || 'dist-review/jems-drawing-review.html');
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH ||
    (!process.env.CI && existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined)});
  try {
    const page = await browser.newPage({viewport: {width: 1280, height: 900}});
    const departures = [], errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const url = process.env.UI_REVIEW_INLINE_HARNESS === '1' ? 'http://localhost:43199/' : pathToFileURL(file).href;
    if (url.startsWith('http:')) await page.route(url, route => route.fulfill({contentType: 'text/html', path: file}));
    page.on('request', request => {
      if (request.url() !== url && /^https?:/.test(request.url())) departures.push(request.url());
    });
    await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 120000});
    await page.locator('#loading').waitFor({state: 'hidden'});
    await page.locator('#device').selectOption('landscape');
    await page.locator('#hide').click();
    const app = page.frameLocator('#appFrame');
    const sketch = 'Offline stamp fixture';
    assert.ok(await app.locator('#artDrawButton strong').evaluate(label => parseFloat(getComputedStyle(label).fontSize) >= 18));
    await app.locator('#artDrawButton').click();
    const editor = app.getByRole('dialog', {name: 'Draw something new'});
    await editor.waitFor({state: 'visible'});
    assert.deepEqual(await editor.locator('.dp-basic-tools button').allTextContents(), ['Draw', 'Erase', 'Fill']);
    assert.equal(await editor.locator('[data-size]').count(), 5);
    assert.equal(await editor.locator('[data-colors]').count(), 1);
    assert.equal(await editor.locator('[data-more-tools]').evaluate(element => element.open), false);
    const paper = editor.locator('[data-paper]');
    const sourceSize = await paper.evaluate(canvas => ({width: canvas.width, height: canvas.height}));
    const tip = editor.locator('[data-dismiss-help]');
    if (await tip.isVisible()) await tip.click();
    await openDetails(editor.locator('[data-more-tools]'));
    await editor.locator('[data-tool=rectangle]').click();
    await stroke(page, paper, [[.2, .2], [.8, .8]]);
    await editor.locator('[data-tool=fill]').click();
    await editor.getByRole('button', {name: 'Teal', exact: true}).click();
    await stroke(page, paper, [[.5, .5]]);
    await openDetails(editor.locator('[data-more-tools]'));
    await editor.locator('[data-stamp=blue]').click();
    await stroke(page, paper, [[.65, .35], [.73, .55]]);
    await openDrawingOptions(editor);
    await editor.locator('[data-title]').fill(sketch);
    await editor.locator('[data-options] > summary').click();
    const originalRaster = await paper.evaluate(canvas => canvas.toDataURL());
    await editor.locator('[data-save]').click();
    await editor.waitFor({state: 'detached'});
    await app.locator('#artDetailTitle').filter({hasText: sketch}).waitFor();
    const saved = app.getByRole('region', {name: 'Your saved drawing'});
    await saved.waitFor({state: 'visible'});
    assert.equal(await saved.getByRole('button', {name: 'Make it move', exact: true}).isVisible(), true);
    assert.equal(await saved.locator('input[type=number]').count(), 0);
    const firstLibrary = await library(app), original = firstLibrary.drawings.find(item => item.name === sketch);
    assert.ok(original?.sheet, 'Save retains editable source inside the PNG');
    assert.equal(original.sheet.transparent, true, 'new drawings save with the blank background removed');
    assert.deepEqual(original.sheet.marks.map(mark => mark.tool), ['rectangle', 'fill', 'stamp']);
    assert.equal(original.sheet.marks.at(-1).stamp, 'blue');
    assert.equal(original.raster, originalRaster, 'Save keeps the authored pixels exactly');
    assert.equal(firstLibrary.rigs.length, 0, 'saving a drawing does not require a movement version');
    await finishArtSave(app);
    await page.reload({waitUntil: 'domcontentloaded', timeout: 120000});
    await page.locator('#loading').waitFor({state: 'hidden'});
    await page.locator('#device').selectOption('landscape');
    await page.locator('#hide').click();
    await app.locator('#artGrid .art-card').filter({hasText: sketch}).click();
    await openArtMore(app);
    await app.getByRole('button', {name: 'Keep drawing'}).click();
    const reopened = app.getByRole('dialog', {name: 'Keep drawing'});
    await reopened.waitFor({state: 'visible'});
    const reopenedPaper = reopened.locator('[data-paper]');
    assert.equal(await reopenedPaper.evaluate(canvas => canvas.toDataURL()), originalRaster,
      'reloading and reopening preserve every saved pixel');
    await reopened.locator('[data-tool=brush]').click();
    await stroke(page, reopenedPaper, [[.4, .45], [.6, .55]]);
    const revisedRaster = await reopenedPaper.evaluate(canvas => canvas.toDataURL());
    assert.notEqual(revisedRaster, originalRaster);
    await reopened.locator('[data-undo]').click();
    assert.equal(await reopenedPaper.evaluate(canvas => canvas.toDataURL()), originalRaster);
    await reopened.locator('[data-redo]').click();
    assert.equal(await reopenedPaper.evaluate(canvas => canvas.toDataURL()), revisedRaster);
    await reopened.locator('[data-save]').click();
    await reopened.waitFor({state: 'detached'});
    await saved.waitFor({state: 'visible'});
    const secondLibrary = await library(app), revision = secondLibrary.drawings.find(item => item.sourceId === original.id);
    assert.equal(secondLibrary.drawings.length, 2);
    assert.deepEqual(secondLibrary.drawings.find(item => item.id === original.id), original,
      'saving a revision leaves the original pixels, source and hash unchanged');
    assert.ok(revision?.sheet, 'the revised PNG also retains editable source');
    assert.equal(revision.sourceSha256, original.hash);
    assert.equal(revision.sheet.marks.length, original.sheet.marks.length + 1);
    assert.equal(revision.raster, revisedRaster);

    await saved.getByRole('button', {name: 'Make it move', exact: true}).click();
    const parts = app.getByRole('dialog', {name: 'Make it move', exact: true});
    await parts.waitFor({state: 'visible'});
    assert.equal(await parts.locator('input[type=number]').count(), 0);
    await selectPart(parts.locator('[data-cp-canvas]'), [[.2, .2], [.39, .75]], sourceSize);
    assert.equal(await parts.getAttribute('data-part-count'), '1', 'two corner taps select a moving part');
    await parts.locator('[data-cp-undo]').click();
    assert.equal(await parts.getAttribute('data-part-count'), '0');
    await parts.locator('[data-cp-redo]').click();
    assert.equal(await parts.getAttribute('data-part-count'), '1');
    await parts.locator('[data-cp-preview]').click();
    assert.equal(await parts.getAttribute('data-preview'), 'true');
    await parts.locator('[data-cp-preview]').click();
    await parts.locator('[data-cp-save]').click();
    await parts.waitFor({state: 'detached'});
    await saved.waitFor({state: 'visible'});
    const afterParts = await library(app);
    assert.deepEqual(afterParts.drawings, secondLibrary.drawings, 'movement keeps both original drawings immutable');
    assert.equal(afterParts.rigs.length, 1);
    assert.equal(afterParts.rigs[0].assembly.sourceId, revision.id);
    assert.equal(afterParts.rigs[0].assembly.sourceSha256, revision.hash);
    assert.equal(afterParts.rigs[0].assembly.pieces.length, 2);
    assert.equal(afterParts.rigs[0].assembly.cutoutMode, 'selected-parts');
    await finishArtSave(app);
    assert.equal(await app.locator('dialog[open]').count(), 0);
    assert.equal(await app.locator('#artGrid .art-card').count(), 2);
    // Open the saved movement from the ordinary gallery. A real IndexedDB
    // transaction holds the library reads until the editor's native close
    // event, as can happen when another tab has an active transaction.
    await app.locator(`[data-art-id="${revision.id}"]`).click();
    await app.locator('#artEditMovement').click();
    await parts.waitFor({state: 'visible'});
    await parts.evaluate(async dialog => {
      const db = await new Promise((resolve, reject) => {
        const request = indexedDB.open('family-private-drawings-v1');
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      });
      let closed = false;
      dialog.addEventListener('close', () => { closed = true; }, {once: true});
      const transaction = db.transaction('drawings', 'readwrite');
      transaction.oncomplete = transaction.onabort = () => db.close();
      await new Promise((resolve, reject) => {
        function hold() {
          const read = transaction.objectStore('drawings').count();
          read.onerror = () => reject(read.error);
          read.onsuccess = () => {
            resolve();
            if (!closed) hold();
          };
        }
        hold();
      });
    });
    await parts.locator('[data-cp-save]').click();
    await parts.waitFor({state: 'detached'});
    await saved.waitFor({state: 'visible'});
    assert.deepEqual(await library(app), afterParts, 'confirming an existing movement retains the exact drawing and movement versions');
    await finishArtSave(app);
    const assets = await app.locator('#page-art-studio img:visible').evaluateAll(images =>
      images.every(image => image.complete && image.naturalWidth > 0));
    assert.ok(assets, 'visible My Art images load');
    const mappedFile = await app.locator('#page-art-studio').evaluate(async () => {
      const image = new Image();
      image.src = 'file:///review-folder/jems-art/gem_blue.webp';
      await image.decode();
      return image.src.startsWith('blob:') && image.naturalWidth > 0;
    });
    assert.ok(mappedFile, 'file-host asset names resolve to embedded stamp bytes');
    assert.deepEqual(departures, []);
    assert.deepEqual(errors, []);
    const source = await page.locator('#baseline').textContent();
    console.log('PASS drawing review: Draw/Fill/stamp → Save → Done, reload, exact editable source, Undo/Redo, immutable revision, optional moving part/Preview/Done, zero errors or external requests.', url.startsWith('http:') ? 'In-memory transport.' : 'Direct file navigation.', source);
  } finally {await browser.close();}
}
main().catch(error => {console.error(error); process.exitCode = 1;});
