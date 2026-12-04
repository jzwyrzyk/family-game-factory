const assert = require('node:assert/strict');
const { test } = require('node:test');
const { target, staticRequest, serving } = require('./persistent-dev-art.cjs');

const origin = 'https://jems-dev-app-123456789.us-east5.run.app';
const source = 'b'.repeat(40);
const env = { JEMS_UAT_BASE_URL: origin, JEMS_UAT_ALLOWED_ORIGIN: origin, JEMS_UAT_SOURCE_SHA: source,
  JEMS_UAT_IAP_TOKEN: 'synthetic-unit-test-value' };

test('the live entry requires the persistent native DEV app, exact approved origin, source, and IAP', () => {
  assert.equal(target(env).base.href, origin + '/');
  for (const url of ['https://jems-dev-pr-67.example.test/', 'http://localhost:3000/', origin + '/other',
    'https://jems-test-app-123456789.us-east5.run.app/']) {
    assert.throws(() => target({ ...env, JEMS_UAT_BASE_URL: url, JEMS_UAT_ALLOWED_ORIGIN: new URL(url).origin }));
  }
  for (const key of ['JEMS_UAT_IAP_TOKEN', 'JEMS_UAT_SOURCE_SHA', 'JEMS_UAT_ALLOWED_ORIGIN'])
    assert.throws(() => target({ ...env, [key]: '' }));
});

test('only bounded static route names qualify for browser authentication', () => {
  for (const path of ['/', '/assets/index-abc.js', '/jems-art/icons/jems-icons.svg'])
    assert(staticRequest(new URL(path, origin)));
  for (const path of ['/v1/jobs', '/v1/export.json', '/%761/jobs.json', '/unknown', '/index.html?target=foreign'])
    assert.equal(staticRequest(new URL(path, origin)), false);
});

test('protected serving readback binds actual entry bytes and rejects public or mismatched configuration', async t => {
  const config = target(env);
  const paths = {
    '/jems-dev.json': JSON.stringify({ version: 1, environment: 'development', sourceSha: source, adultsOnly: true,
      syntheticProfilesOnly: true, experiences: ['child','adult'], backendStatus: 'check-authorized-readiness' }),
    '/build-info.json': JSON.stringify({ sha: source, environment: 'development', dirty: false }),
    '/factory-config.json': JSON.stringify({ version: 1, mode: 'remote', apiBaseUrl: origin,
      previewOrigin: origin.replace('-app-', '-preview-') }),
    '/': '<link href="./assets/index-12.css"><script src="./assets/index-99.js"></script>',
    '/assets/index-12.css': 'body{}', '/assets/index-99.js': 'void 0;',
  };
  let anonymousStatus = 403;
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(url.origin, origin);
    assert.equal(options.redirect, 'manual');
    if (!options.headers?.authorization) return new Response('', { status: anonymousStatus });
    assert.equal(options.headers.authorization, 'Bearer ' + env.JEMS_UAT_IAP_TOKEN);
    assert(Object.hasOwn(paths, url.pathname));
    return new Response(paths[url.pathname]);
  });
  const first = await serving(config);
  assert.match(first, /^[0-9a-f]{64}$/);
  paths['/assets/index-99.js'] += '// revised';
  assert.notEqual(await serving(config), first);
  anonymousStatus = 200;
  await assert.rejects(serving(config), /ANONYMOUS_DEV_ACCESS/);
  anonymousStatus = 403;
  paths['/factory-config.json'] = JSON.stringify({ version: 1, mode: 'unavailable' });
  await assert.rejects(serving(config));
});

if (process.env.JEMS_WORKSHOP_FIXTURE_DIR) {
  test('real browser exercises the same drawing journey on a disposable fixture origin', {timeout: 120000}, async () => {
    const { once } = require('node:events');
    const { chromium } = require('playwright');
    const { start } = require('../browser-server.cjs');
    const { observe } = require('./persistent-dev-art.cjs');
    let local, authReads = 0, unauthorizedReads = 0, apiCalls = 0;
    const server = start(process.env.JEMS_WORKSHOP_FIXTURE_DIR, (req, res) => {
      if (req.headers.authorization !== 'Bearer synthetic-fixture') {
        unauthorizedReads++;
        res.writeHead(403).end();
        return true;
      }
      assert.equal(req.method, 'GET');
      authReads++;
      if (req.url.startsWith('/v1/')) {
        assert.equal(req.url, '/v1/sessions/status');
        apiCalls++;
        res.writeHead(403).end(JSON.stringify({ errorCode: 'DEV_ADULT_ACCESS_REQUIRED' }));
        return true;
      }
      const fake = {
        '/jems-dev.json': { version: 1, environment: 'development', sourceSha: source, adultsOnly: true, readOnlyWorkshop: true,
          syntheticProfilesOnly: true, experiences: ['child', 'adult'], backendStatus: 'check-authorized-readiness' },
        '/build-info.json': { environment: 'development', sha: source, dirty: false },
        '/factory-config.json': { version: 1, mode: 'remote', apiBaseUrl: local, previewOrigin: local },
      };
      if (!fake[req.url]) return false;
      res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(fake[req.url]));
      return true;
    });
    let browser;
    try {
      if (!server.listening) await once(server, 'listening');
      local = 'http://127.0.0.1:' + server.address().port;
      browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
      const report = await observe(browser, { local: true, base: new URL(local + '/'), token: 'synthetic-fixture', source, machineObserver: true });
      assert.equal(report.scope, 'loopback-workshop-fixture');
      assert.equal(report.status, 'passed', JSON.stringify(report));
      assert.equal(report.beforeSha256, report.afterSha256);
      assert.deepEqual(report.steps, ['menu-dismissal-and-focus', 'exact-editable-draft-before-keep',
        'reload-and-reopen-interrupted-draft', 'keep-preserves-original-and-owner', 'home-reload-and-reopen-original',
        'recover-interrupted-keep-to-exact-editable-revision', 'reload-and-reopen-pinned-original-after-revision']);
      assert.equal(report.completeUatPassed, false);
      assert(authReads > 10);
      assert.equal(unauthorizedReads, 2);
      assert.equal(apiCalls, 2);
      assert.equal(report.machineApiDenied, true);
    } finally {
      await browser?.close();
      server.closeAllConnections();
      await new Promise(resolve => server.close(resolve));
    }
  });
}
