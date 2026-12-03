const assert = require('node:assert/strict');
const {assertTextContrast} = require('./text-contrast.cjs');

const activeRoles = new Set([
  'button', 'link', 'textbox', 'searchbox', 'checkbox', 'combobox',
  'radio', 'slider', 'spinbutton', 'switch', 'tab', 'dialog', 'DisclosureTriangle',
]);

// Read the browser accessibility tree. Nested text, hidden SVG labels and native
// form-label associations can produce a different name from element.textContent.
async function assertSurfaceAccess(client, page, surface) {
  const {nodes} = await client.send('Accessibility.getFullAXTree');
  const controls = nodes.filter(node => !node.ignored && activeRoles.has(node.role.value));
  assert.ok(controls.length, surface + ' exposes controls');
  assert.deepEqual(controls.filter(node => !node.name?.value.trim()).map(node => node.role.value), [],
    surface + ' exposes a name for every interactive control');
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
    surface + ' fits without horizontal page scrolling');
}

async function assertLabelSize(page, selector) {
  const sizes = await page.locator(selector).evaluateAll(elements => elements
    .filter(element => element.checkVisibility() && element.getClientRects().length)
    .map(element => ({text: element.textContent.trim(), size: parseFloat(getComputedStyle(element).fontSize)})));
  assert.ok(sizes.length, 'expected visible labels for ' + selector);
  assert.deepEqual(sizes.filter(row => row.size < 18), [], 'child labels at ' + selector);
}

async function assertReachable(control, label) {
  await control.evaluate(element => element.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'}));
  const geometry = await control.evaluate(element => {
    const {left, top, right, width, height} = element.getBoundingClientRect();
    const hit = document.elementFromPoint(left + width / 2, top + height / 2);
    return {left, right, width, height, viewport: innerWidth, receivesPointer: element.contains(hit)};
  });
  assert.ok(geometry.left >= -1 && geometry.right <= geometry.viewport + 1 &&
    geometry.width >= 44 && geometry.height >= 44 && geometry.receivesPointer,
  label + ' has a reachable 44px target ' + JSON.stringify(geometry));
}

async function assertLibraryReading(page) {
  const status = page.locator('#studioCreationNote');
  await status.filter({hasText: /offline/i}).waitFor();
  await assertLabelSize(page, '#studioCreationNote, #studioStarters .studio-card-state, .jems-world-chip');
  await assertTextContrast(page, '#studioCreationNote, #studioStarters .studio-card-state, .jems-world-chip',
    'library status and illustrated starter labels');
}

async function assertDrawingAccess(client, page) {
  const open = page.getByRole('button', {name: 'Draw here', exact: true});
  await assertReachable(page.locator('#artHome'), 'contextual My Art return');
  await open.focus();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', {name: 'Draw something new'});
  await dialog.waitFor();
  await assertSurfaceAccess(client, page, 'Drawing tools');
  await assertReachable(dialog.getByRole('button', {name: 'Zoom in', exact: true}), 'Zoom in');
  await assertReachable(dialog.getByRole('button', {name: 'Zoom out', exact: true}), 'Zoom out');
  const close = dialog.getByRole('button', {name: 'Close drawing page'});
  await assertReachable(close, 'Close drawing page');
  await close.focus();
  await page.keyboard.press('Tab');
  assert.ok(await dialog.evaluate(element => element.contains(document.activeElement)), 'drawing retains keyboard focus');
  await page.keyboard.press('Escape');
  await dialog.waitFor({state: 'hidden'});
  assert.equal(await open.evaluate(element => element === document.activeElement), true, 'drawing returns focus to Draw here');
}

module.exports = {assertSurfaceAccess, assertLabelSize, assertLibraryReading, assertDrawingAccess};
