/** A fresh synthetic browser checks the deployed household drawing workshop. */
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { writeFile } = require('node:fs/promises');
const { exploreWelcome, navigate } = require('../studio-entry.cjs');
const { finishArtSave, openDrawingOptions, readDrawingState } = require('../art-ui.cjs');
const {
  anonymousDenied, blockServiceWorkerRegistration, configuration, handleJourneyRequest, installJourneyRoutes,
} = require('./protected-browser.cjs');

const sha = bytes => createHash('sha256').update(bytes).digest('hex');

function target(env) {
  const config = configuration(env);
  assert(/^https:\/\/jems-dev-app-[1-9][0-9]+\.[a-z]+-[a-z]+[0-9]+\.run\.app\/$/.test(config.base.href),
    'PERSISTENT_DEV_NATIVE_ORIGIN_REQUIRED');
  assert(config.token, 'AUTHORIZED_DEV_IAP_TOKEN_REQUIRED');
  assert(['true', undefined].includes(env.JEMS_UAT_MACHINE_OBSERVER), 'INVALID_MACHINE_MODE');
  return { ...config, machineObserver: env.JEMS_UAT_MACHINE_OBSERVER === 'true' };
}

function staticRequest(url) {
  return !url.search && !url.hash && !url.pathname.includes('%')
    && !url.pathname.startsWith('/v1/')
    && (url.pathname === '/' || /^\/(?:[\w-]+\/)*[\w.-]+\.(?:html|js|css|json|svg|png|webp|jpg|jpeg|gif|woff2?|mp3|wav|webm|ico|webmanifest)$/.test(url.pathname));
}

async function read(config, pathname, limit) {
  const url = new URL(pathname, config.base);
  assert.equal(url.origin, config.base.origin);
  const response = await fetch(url, {
    headers: { authorization: 'Bearer ' + config.token, 'cache-control': 'no-cache' },
    signal: AbortSignal.timeout(20000), redirect: 'manual',
  });
  assert.equal(response.status, 200, 'DEV_PROTECTED_READ_FAILED');
  const chunks = [];
  let size = 0;
  for await (const chunk of response.body) {
    size += chunk.length;
    assert(size <= limit, 'DEV_RESPONSE_TOO_LARGE');
    chunks.push(chunk);
  }
  assert(size > 0, 'DEV_EMPTY_READBACK');
  return Buffer.concat(chunks);
}

async function serving(config) {
  const denied = await fetch(new URL('jems-dev.json', config.base), {
    signal: AbortSignal.timeout(20000), redirect: 'manual',
  });
  try { assert(anonymousDenied(denied), 'ANONYMOUS_DEV_ACCESS'); }
  finally { await denied.body?.cancel(); }
  if (config.machineObserver) {
    const response = await fetch(new URL('v1/sessions/status', config.base), {
      headers: { authorization: 'Bearer ' + config.token }, signal: AbortSignal.timeout(20000), redirect: 'manual',
    });
    try {
      assert.equal(response.status, 403, 'MACHINE_API_DENIAL_REQUIRED');
      const chunks = [];
      let bytes = 0;
      for await (const chunk of response.body) {
        bytes += chunk.length;
        assert(bytes <= 1024, 'INVALID_MACHINE_DENIAL_BODY');
        chunks.push(chunk);
      }
      assert.deepEqual(JSON.parse(Buffer.concat(chunks)), { errorCode: 'DEV_ADULT_ACCESS_REQUIRED' });
    } finally { if (!response.bodyUsed) await response.body?.cancel(); }
  }
  return entryFingerprint(config, (name,limit)=>read(config,name,limit), async name=>sha(await read(config,name,16*1024*1024)));
}

async function entryFingerprint(config, readBytes, hashBundle) {
  const [dev, build, factory, shell] = await Promise.all([
    readBytes('jems-dev.json', 4096), readBytes('build-info.json', 65536),
    readBytes('factory-config.json', 4096), readBytes('/', 512 * 1024),
  ]);
  const marker = JSON.parse(dev);
  if (config.machineObserver) assert.equal(marker.readOnlyWorkshop, true, 'DEV_STATIC_MACHINE_MARKER_REQUIRED');
  assert.deepEqual(marker, { version: 1, environment: 'development', sourceSha: config.source,
    adultsOnly: true, syntheticProfilesOnly: true, experiences: ['child', 'adult'], backendStatus: 'check-authorized-readiness',
    ...('readOnlyWorkshop' in marker ? { readOnlyWorkshop: true } : {}) });
  const info = JSON.parse(build);
  assert.equal(info.environment, 'development');
  assert.equal(info.sha, config.source);
  assert.equal(info.dirty, false);
  assert.deepEqual(JSON.parse(factory), { version: 1, mode: 'remote', apiBaseUrl: config.base.origin,
    previewOrigin: config.base.origin.replace('://jems-dev-app-', '://jems-dev-preview-') });
  const paths = [...shell.toString('utf8').matchAll(/(?:src|href)="(?:\.\/|\/)?(assets\/index-[\w-]+\.(?:js|css))"/g)]
    .map(match => match[1]).sort();
  assert(paths.some(p => p.endsWith('.js')) && paths.some(p => p.endsWith('.css')), 'DEV_ENTRY_BUNDLE_MISSING');
  assert.equal(new Set(paths).size, paths.length);
  const entries = await Promise.all(paths.map(async p => [p, await hashBundle(p)]));
  // This fingerprint covers the shell and entry files. Other images, services,
  // the worker and budget require their own protected observations.
  return sha(JSON.stringify([sha(dev), sha(build), sha(factory), sha(shell), entries]));
}

async function exercise(page, base, complete, markPaper = paper => paper.press('Enter'), stateReader = readDrawingState, checkProfile) {
  const name = 'DEV workshop check';
  const art = page.locator('#page-art-studio');
  const editor = page.locator('dialog.drawing-paint');
  const saved = () => editor.locator('[data-draft-state]').filter({ hasText: /^Saved on this device$/ }).waitFor();
  await page.goto(base, { waitUntil: 'domcontentloaded' });
  if (checkProfile) await checkProfile(page);
  await exploreWelcome(page);
  await page.locator('#studioNavMenu').click();
  await page.locator('#studioMenuDialog').waitFor({ state: 'visible' });
  await page.keyboard.press('Escape');
  await page.locator('#studioMenuDialog').waitFor({ state: 'hidden' });
  assert.equal(await page.evaluate(() => document.activeElement.id), 'studioNavMenu');
  complete('menu-dismissal-and-focus');

  await navigate(page, 'studioMenuArt');
  await art.locator('#artDrawButton').click();
  await openDrawingOptions(editor);
  await editor.locator('[data-title]').fill(name);
  await markPaper(editor.locator('[data-paper]'));
  await saved();
  const first = await stateReader(page);
  assert.equal(first.drafts.length, 1);
  assert.equal(first.images.length, 0);
  const draft = first.drafts[0];
  assert.equal(draft.name, name);
  assert.equal(draft.sheet.markCount ?? draft.sheet.marks.length, 1);
  assert.equal(draft.actual, draft.sha256);
  complete('exact-editable-draft-before-keep');

  await page.reload({ waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => window.FG?.studio);
  if (!await art.isVisible()) await navigate(page, 'studioMenuArt');
  await art.locator('#artResumeDrafts').click();
  await page.getByRole('button', { name: 'Open my drawing', exact: true }).click();
  await saved();
  assert.deepEqual((await stateReader(page)).drafts, [draft]);
  assert.equal(await editor.locator('[data-title]').inputValue(), name);
  complete('reload-and-reopen-interrupted-draft');

  await editor.locator('[data-save]').click();
  await editor.waitFor({ state: 'detached' });
  await page.locator('#artDetailTitle').filter({ hasText: name }).waitFor();
  const retained = await stateReader(page);
  assert.equal(retained.drafts.length, 0);
  assert.equal(retained.images.length, 1);
  const kept = retained.images[0];
  assert.equal(kept.id, draft.id);
  assert.equal(kept.owner, draft.owner);
  assert.equal(kept.actual, draft.sha256);
  assert.equal(kept.sha256, draft.sha256);
  complete('keep-preserves-original-and-owner');

  await finishArtSave(page);
  await art.locator('#artHome').click();
  await page.locator('#page-studio-library').waitFor({ state: 'visible' });
  await page.reload({ waitUntil: 'domcontentloaded' });
  await navigate(page, 'studioMenuArt');
  await art.locator('#artGrid .art-card').filter({ hasText: name }).click();
  await art.locator('#artDetailTitle').filter({ hasText: name }).waitFor();
  assert.deepEqual((await stateReader(page)).images, [kept]);
  complete('home-reload-and-reopen-original');
}

// Hold only a native read lock in a separate, disposable same-origin tab. Its
// transaction reads one missing key and never writes or substitutes artwork.
// The app can seal its recovery journal but its final image write must queue.
async function interruptKeep(page, editor, base) {
  const locker = await page.context().newPage();
  try {
    await locker.goto(new URL('jems-dev.json', base).href);
    await locker.evaluate(() => new Promise((resolve, reject) => {
      const open = indexedDB.open('family-private-drawings-v1');
      open.onerror = () => reject(open.error);
      open.onsuccess = () => {
        const read = open.result.transaction('drawings', 'readonly');
        window.jemsWorkshopLockReleased = false;
        read.oncomplete = read.onabort = () => { window.jemsWorkshopLockReleased = true; };
        const store = read.objectStore('drawings');
        const deadline = performance.now() + 20000;
        function hold() {
          store.getKey('dev-workshop-unused-lock-key').onsuccess = () => {
            resolve();
            if (performance.now() < deadline) hold();
          };
        }
        hold();
      };
    }));
    // Observe the actual transaction creation. The original method still owns
    // the transaction, its requests, durability and completion events.
    await page.evaluate(() => {
      const nativeTransaction = IDBDatabase.prototype.transaction;
      IDBDatabase.prototype.transaction = function (...args) {
        const tx = nativeTransaction.apply(this, args);
        if (this.name === 'family-private-drawings-v1' && tx.mode === 'readwrite' && tx.objectStoreNames.contains('drawings')) {
          window.jemsWorkshopKeepQueued = true;
          IDBDatabase.prototype.transaction = nativeTransaction;
        }
        return tx;
      };
    });
    await page.bringToFront();
    await editor.locator('[data-save]').click();
    await page.waitForFunction(() => window.jemsWorkshopKeepQueued === true);
    await page.reload({waitUntil:'commit'});
    assert.equal(await locker.evaluate(() => window.jemsWorkshopLockReleased), false);
  } finally {
    await locker.close();
  }
}

async function reopenSavedArt(page, name) {
  await page.reload({waitUntil:'domcontentloaded'});
  await page.waitForFunction(() => !!window.FG?.studio);
  const art = page.locator('#page-art-studio');
  if (!await art.isVisible()) await navigate(page, 'studioMenuArt');
  await art.locator('#artGrid .art-card').filter({has:page.getByText(name,{exact:true})}).click();
  await art.getByRole('heading',{name,exact:true}).and(art.locator('#artDetailTitle')).waitFor();
}

async function interruptedRevision(page, base, complete, markEdit = async paper => {
  await paper.press('ArrowRight');
  await paper.press('Enter');
}) {
  const originalName = 'DEV workshop check', revisedName = 'DEV workshop revision';
  const art = page.locator('#page-art-studio');
  const editor = page.locator('dialog.drawing-paint');
  const original = (await readDrawingState(page, true)).images[0];
  const pixels = () => editor.locator('[data-paper]').evaluate(async canvas => {
    const image = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', image.data)),b=>b.toString(16).padStart(2,'0')).join('');
  });
  await page.getByRole('button', {name:'Keep drawing', exact:true}).click();
  const originalPixels = original.pixelSha256;
  assert.equal(await pixels(), originalPixels);
  await openDrawingOptions(editor);
  await editor.locator('[data-title]').fill(revisedName);
  const paper = editor.locator('[data-paper]');
  await markEdit(paper);
  await editor.locator('[data-draft-state]').filter({hasText:/^Saved on this device$/}).waitFor();
  const [draft] = (await readDrawingState(page, true)).drafts;
  assert.equal(draft.sheet.markCount, 2);
  // The keyboard cursor is a temporary overlay on the currently edited canvas.
  // Compare the reopened canvas to the acknowledged PNG's actual decoded pixels.
  const editedPixels = draft.sheet.pixelSha256;
  assert.notEqual(editedPixels, originalPixels);
  assert.notEqual(draft.actual, original.actual);
  assert.equal(draft.sha256, draft.actual);
  await interruptKeep(page, editor, base);
  await page.waitForFunction(() => window.FG?.studio);
  if (!await art.isVisible()) await navigate(page, 'studioMenuArt');
  const interrupted = await readDrawingState(page, true);
  assert.deepEqual(interrupted.images, [original]);
  assert.deepEqual(interrupted.drafts, [draft]);
  await art.locator('#artDrawButton').click();
  await page.locator('dialog.dp-recovery').getByRole('button', {name:'Keep this picture'}).click();
  await page.locator('#artDetailTitle').filter({hasText:revisedName}).waitFor();
  const after = await readDrawingState(page, true);
  const revision = after.images.find(row => row.sourceId === original.id);
  assert.equal(after.drafts.length, 0);
  assert.equal(after.images.length, 2);
  assert.equal(revision.id, draft.id);
  assert.equal(revision.owner, original.owner);
  assert.equal(revision.actual, draft.actual);
  assert.equal(revision.sha256, draft.actual);
  assert.equal(revision.sourceSha256, original.actual);
  assert.deepEqual(after.images.find(row => row.id === original.id), original);
  await finishArtSave(page);
  await reopenSavedArt(page, revisedName);
  await page.getByRole('button', {name:'Keep drawing',exact:true}).click();
  assert.equal(await editor.locator('[data-title]').inputValue(), revisedName);
  assert.equal(await pixels(), editedPixels);
  complete('recover-interrupted-keep-to-exact-editable-revision');
  await reopenSavedArt(page, originalName);
  const reopened = await readDrawingState(page, true);
  assert.deepEqual(reopened.images, after.images);
  assert.deepEqual(reopened.drafts, []);
  await page.getByRole('button', {name:'Keep drawing', exact:true}).click();
  assert.equal(await editor.locator('[data-title]').inputValue(), originalName);
  assert.equal(await pixels(), originalPixels);
  complete('reload-and-reopen-pinned-original-after-revision');
}

async function observe(browser, config) {
  const report = { version: 2, scope: config.local ? 'loopback-workshop-fixture' : 'persistent-dev-local-drawing', sourceSha: config.source,
    startedAt: Date.now(), status: 'failed', stage: 'authenticated-entry', steps: [],
    completeUatPassed: false, authorizesMutation: false };
  let context, close;
  try {
    report.beforeSha256 = await serving(config);
    report.stage = 'browser-start';
    context = await browser.newContext({ viewport: { width: 820, height: 1180 } });
    await blockServiceWorkerRegistration(context);
    const page = await context.newPage();
    page.setDefaultTimeout(15000);
    let pageErrors = 0, failedReads = 0;
    page.on('response', response => { if (response.status() >= 400) failedReads++; });
    page.on('pageerror', () => { pageErrors++; });
    const result = { blockedRequests: 0 };
    await context.routeWebSocket('**/*', socket => { result.blockedRequests++; socket.close(); });
    close = await installJourneyRoutes(context, 'dev', async (route, closing) => {
      const url = new URL(route.request().url());
      // In a fresh context the live client may check session/coach availability.
      // This workshop uses local storage only. No API request receives a token.
      if (url.origin === config.base.origin && /^\/v1(?:\/|$)/.test(url.pathname))
        return route.abort('blockedbyclient');
      if (!staticRequest(url)) {
        result.blockedRequests++;
        return route.abort('blockedbyclient');
      }
      await handleJourneyRequest(route, closing, config, result);
    });
    report.stage = 'workshop';
    const complete = step => { report.steps.push(step); };
    await exercise(page, config.base.href, complete);
    await interruptedRevision(page, config.base.href, complete);
    report.stage = 'browser-teardown';
    await close();
    close = null;
    context = null;
    if (result.blockedRequests > 0) throw Error('DISALLOWED_BROWSER_REQUEST');
    if (pageErrors > 0) throw Error('WORKSHOP_PAGE_ERROR');
    if (failedReads > 0) throw Error('WORKSHOP_ASSET_UNAVAILABLE');
    report.stage = 'final-readback';
    report.afterSha256 = await serving(config);
    assert.equal(report.afterSha256, report.beforeSha256, 'SERVING_CHANGED_DURING_JOURNEY');
    if (config.machineObserver) report.machineApiDenied = true;
    report.status = 'passed';
  } catch (error) {
    if (['DISALLOWED_BROWSER_REQUEST', 'WORKSHOP_PAGE_ERROR', 'WORKSHOP_ASSET_UNAVAILABLE',
      'UAT_DEV_ROUTE_FAILED', 'UAT_DEV_ROUTE_DRAIN_TIMED_OUT'].includes(error.message))
      report.stage = error.message;
    // Retain the last completed step. URLs, IAP material, page text and artwork
    // are excluded even when Playwright reports a rich assertion error.
  } finally {
    if (context) await (close ? close() : context.close()).catch(() => {});
    report.finishedAt = Date.now();
  }
  return report;
}

async function main() {
  const config = target(process.env);
  const output = process.argv[2];
  assert(process.argv.length === 3 && output, 'NEW_PRIVATE_RECEIPT_PATH_REQUIRED');
  const { chromium } = require('playwright');
  const browserEnv = Object.fromEntries(Object.entries(process.env).filter(([key]) =>
    ['PATH', 'HOME', 'TMPDIR', 'LANG', 'DISPLAY', 'XAUTHORITY', 'LD_LIBRARY_PATH', 'CHROME_DEVEL_SANDBOX',
      'HTTPS_PROXY', 'HTTP_PROXY', 'NO_PROXY', 'https_proxy', 'http_proxy', 'no_proxy'].includes(key) || key.startsWith('XDG_')));
  const browser = await chromium.launch({ executablePath: config.chromiumPath, env: browserEnv });
  try {
    const report = await observe(browser, config);
    await writeFile(output, JSON.stringify(report, null, 2) + '\n', { flag: 'wx', mode: 0o600 });
    console.log(JSON.stringify({ scope: report.scope, status: report.status, stage: report.stage, steps: report.steps }));
    if (report.status !== 'passed') process.exitCode = 1;
  } finally { await browser.close(); }
}

module.exports = { target, staticRequest, serving, entryFingerprint, exercise, interruptedRevision, reopenSavedArt, observe };
if (require.main === module) main().catch(() => { console.error('DEV_WORKSHOP_PROBE_FAILED'); process.exitCode = 1; });
