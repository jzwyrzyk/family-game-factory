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

module.exports={openDetails,openArtImports,openArtLibraryOptions,openArtMore,openDrawingOptions,finishArtSave,openAdvancedParts};
