// Follow the child-facing disclosures instead of forcing hidden controls.
async function openDetails(details) {
  await details.waitFor({state:'visible'});
  if(!await details.evaluate(node=>node.open))await details.locator(':scope > summary').click();
}

async function openArtImports(page) {
  await openDetails(page.locator('#artImportOptions'));
}

async function openArtLibraryOptions(page) {
  await openDetails(page.locator('.art-library-options'));
}

async function openArtMore(page) {
  await openDetails(page.locator('#artDetails .art-more-choices'));
}

async function openDrawingOptions(editor) {
  await openDetails(editor.locator('[data-options]'));
}

async function finishArtSave(page) {
  await page.locator('[data-art-done]').click();
  await page.locator('#artDrawButton').waitFor({state:'visible'});
}

async function openAdvancedParts(page,trigger='#artEditMovement') {
  await page.locator(trigger).click();
  await page.locator('#artChildParts[open], dialog.drawing-lab[open]').first().waitFor();
  const simple=page.locator('#artChildParts[open]');
  if(await simple.count()) {
    await openDetails(simple.locator('[data-cp-more]'));
    await simple.locator('[data-cp-advanced]').click();
  }
  await page.locator('dialog.drawing-lab[open]').waitFor();
}

/** Inspect exact local bytes in the disposable synthetic profile used by the browser suites. */
async function readDrawingState(page, bounded = false) {
  return page.evaluate(async bounded => {
    function request(operation) {
      return new Promise((resolve, reject) => {
        operation.onsuccess = () => resolve(operation.result);
        operation.onerror = () => reject(operation.error);
      });
    }
    async function hash(bytes) {
      const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
      return Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('');
    }
    async function pixels(bytes) {
      const bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
      try {
        const surface=new OffscreenCanvas(bitmap.width,bitmap.height);
        const context=surface.getContext('2d');
        context.drawImage(bitmap,0,0);
        return {width:bitmap.width,height:bitmap.height,
          pixelSha256:await hash(context.getImageData(0,0,bitmap.width,bitmap.height).data)};
      } finally {bitmap.close();}
    }
    const identifier = value => bounded ? hash(new TextEncoder().encode(value)) : value;
    const db = await request(indexedDB.open('family-private-drawings-v1'));
    try {
      const tx = db.transaction(['meta', 'drawings']);
      const [meta, drawings] = await Promise.all([
        request(tx.objectStore('meta').getAll()), request(tx.objectStore('drawings').getAll()),
      ]);
      const drafts = await Promise.all(meta.filter(row => row.id.startsWith('sketch-draft:')).map(async row => {
        const { id, owner, name, revision, sha256, bytes } = row.draft;
        // The native drawing's jeMS chunk immediately follows the PNG header.
        const source = new Uint8Array(bytes, 41, new DataView(bytes).getUint32(33));
        const sheet=JSON.parse(new TextDecoder().decode(source));
        if (bounded) {
          return {id: await identifier(id), owner: await identifier(owner),
            name: name === 'DEV workshop check' ? name : null, revision, sha256, actual: await hash(bytes),
            sheet: {markCount: sheet.marks.length, sourceSha256: await hash(source), pixelSha256:(await pixels(bytes)).pixelSha256}};
        }
        return { id, owner, name, revision, sha256, actual: await hash(bytes), sheet };
      }));
      const images = await Promise.all(drawings.map(async ({ id, owner, sha256, bytes, sourceId, sourceSha256 }) =>
        ({id: await identifier(id), owner: await identifier(owner), sha256, actual: await hash(bytes),
          ...(bounded ? await pixels(bytes) : {}),
          ...(sourceId && (!bounded || /^[a-f0-9]{64}$/.test(sourceSha256)) ? {sourceSha256} : {}), sourceId: sourceId && bounded ? await identifier(sourceId) : sourceId})));
      const tombstones = meta.filter(row => row.id.startsWith('sketch-draft-deleted:')).map(row => row.tombstone);
      return { drafts, images, tombstones:bounded?[]:tombstones };
    } finally { db.close(); }
  },bounded);
}

module.exports={readDrawingState,openDetails,openArtImports,openArtLibraryOptions,openArtMore,openDrawingOptions,finishArtSave,openAdvancedParts};
