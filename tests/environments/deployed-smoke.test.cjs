const { after, before, describe, test } = require('node:test');
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { configuration, identity, requestAllowed, anonymousDenied, closeJourneyContext, installJourneyRoutes, handleJourneyRequest, INCOMPLETE } = require('./deployed-smoke.cjs');
const SOURCE = 'a'.repeat(40);
const env = overrides => ({ JEMS_UAT_BASE_URL: 'https://jems-dev.example.test/',
  JEMS_UAT_ALLOWED_ORIGIN: 'https://jems-dev.example.test', JEMS_UAT_SOURCE_SHA: SOURCE, ...overrides });
const manifest = overrides => Buffer.from(JSON.stringify({ version: 1, environment: 'dev', sourceSha: SOURCE,
  frontendSha256: 'b'.repeat(64), prNumber: 123, backendPolicy: 'disconnected', ...overrides }));

test('production and unapproved origins are refused before network access', () => {
  for (const host of ['jzwyrzyk.github.io', 'factory-gateway-ola734esta-ul.a.run.app', 'prod.example.test']) {
    assert.throws(() => configuration(env({ JEMS_UAT_BASE_URL: `https://${host}/`, JEMS_UAT_ALLOWED_ORIGIN: `https://${host}` })));
  }
  assert.throws(() => configuration(env({ JEMS_UAT_ALLOWED_ORIGIN: 'https://other.example.test' })));
  assert.throws(() => configuration(env({ JEMS_UAT_BASE_URL: 'http://jems-dev.example.test/' })));
});

test('local checking requires an explicit flag and refuses cloud tokens', () => {
  const local = env({ JEMS_UAT_BASE_URL: 'http://127.0.0.1:8080/' });
  assert.throws(() => configuration(local));
  assert.equal(configuration({ ...local, JEMS_UAT_ALLOW_LOCALHOST: 'true' }).local, true);
  assert.throws(() => configuration({ ...local, JEMS_UAT_ALLOW_LOCALHOST: 'true', JEMS_UAT_IAP_TOKEN: 'a'.repeat(40) }));
});

test('redirect destinations and mutations cannot receive browser authentication', () => {
  const config = configuration(env());
  assert.equal(requestAllowed('https://jems-dev.example.test/asset.js', 'GET', config), true);
  assert.equal(requestAllowed('https://evil.example.test/asset.js', 'GET', config), false);
  assert.equal(requestAllowed('https://jems-dev.example.test:444/asset.js', 'GET', config), false);
  for (const method of ['POST', 'PUT', 'PATCH', 'DELETE']) assert.equal(requestAllowed(config.base.href, method, config), false);
});

test('release identity rejects stale source, production, changed manifest and connected backends', () => {
  const config = configuration(env());
  assert.equal(identity(manifest(), config).value.prNumber, 123);
  for (const change of [{ sourceSha: 'c'.repeat(40) }, { environment: 'prod' }, { frontendSha256: 'latest' },
    { prNumber: null }, { backendPolicy: 'live' }]) assert.throws(() => identity(manifest(change), config));
  assert.throws(() => identity(manifest(), { ...config, expectedDigest: '0'.repeat(64) }));
  assert.equal(identity(manifest(), { ...config, expectedDigest: createHash('sha256').update(manifest()).digest('hex') }).value.sourceSha, SOURCE);
  assert.equal(identity(manifest({ environment: 'test', prNumber: null }), config).value.environment, 'test');
});

test('smoke does not claim full provider, device or learning acceptance', () => {
  assert(INCOMPLETE.some(value => value.includes('real AI')));
  assert(INCOMPLETE.some(value => value.includes('remote persistence')));
  assert(INCOMPLETE.some(value => value.includes('owner visual')));
});

test('ordinary redirects do not prove a private authentication boundary', () => {
  const response = (status, location) => ({ status, headers: new Headers(location ? { location } : {}) });
  assert(anonymousDenied(response(401)));
  assert(anonymousDenied(response(302, 'https://accounts.google.com/o/oauth2/auth')));
  assert.equal(anonymousDenied(response(200)), false);
  assert.equal(anonymousDenied(response(301, 'https://jems-dev.example.test/')), false);
  assert.equal(anonymousDenied(response(302, 'https://evil.example.test/login')), false);
});

test('teardown keeps the browser offline and waits for active authenticated routes before closing', async () => {
  const calls = [];
  const pending = Promise.withResolvers();
  const draining = Promise.withResolvers();
  const closing = closeJourneyContext({
    async setOffline(value) { assert.equal(value, true); calls.push('offline'); },
    async unrouteAll({ behavior }) {
      assert.equal(behavior, 'wait');
      calls.push('draining');
      draining.resolve();
      await pending.promise;
    },
    async close() { calls.push('closed'); },
  });
  await draining.promise;
  assert.deepEqual(calls, ['offline', 'draining']);
  pending.resolve();
  await closing;
  assert.deepEqual(calls, ['offline', 'draining', 'closed']);
});

test('teardown propagates drain failures and closes the context', async () => {
  let closed = false;
  await assert.rejects(closeJourneyContext({
    async setOffline() {},
    async unrouteAll() { throw Error('fixture drain failure'); },
    async close() { closed = true; },
  }), /fixture drain failure/);
  assert.equal(closed, true);
});

test('TEST retains its normal route handler and teardown', async () => {
  const calls = [];
  let handler;
  const context = {
    async route(pattern, value) { assert.equal(pattern, '**/*'); handler = value; },
    async setOffline(value) { calls.push(['offline', value]); },
    async unrouteAll(options) { calls.push(['unroute', options.behavior]); },
    async close() { calls.push(['close']); },
  };
  const close = await installJourneyRoutes(context, 'test', async (route, closing) => {
    calls.push(['handler', route, closing]);
    throw Error('TEST fixture handler failure');
  });
  await assert.rejects(handler('route', 'request'), /TEST fixture handler failure/);
  await close();
  assert.deepEqual(calls, [['handler', 'route', false], ['offline', true], ['unroute', 'wait'], ['close']]);
});

test('closing rejects new same-origin reads and still records prohibited methods and origins', async () => {
  const config = configuration(env());
  const result = { blockedRequests: 0 };
  const reasons = [];
  for (const [url, method] of [[config.base.href, 'GET'], [config.base.href, 'POST'], ['https://other.example.test/', 'GET']]) {
    const route = { request: () => ({ url: () => url, method: () => method }), abort: async why => reasons.push(why) };
    await handleJourneyRequest(route, true, config, result);
  }
  assert.deepEqual(reasons, ['aborted', 'blockedbyclient', 'blockedbyclient']);
  assert.equal(result.blockedRequests, 2);
});

test('DEV preserves request failures and bounds a stalled drain', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  for (const stalled of [false, true]) {
    const pending = Promise.withResolvers();
    const offline = Promise.withResolvers();
    const calls = [];
    let handler;
    const close = await installJourneyRoutes({
      async route(pattern, value) { handler = value; },
      async setOffline() { offline.resolve(); },
      async unrouteAll() { calls.push('unroute'); },
      async close() { calls.push('close'); },
    }, 'dev', async () => {
      if (stalled) return pending.promise;
      throw Error('original route failed');
    });
    const handling = handler({});
    const closing = close();
    await offline.promise;
    if (stalled) t.mock.timers.tick(30000);
    await assert.rejects(closing, stalled ? /UAT_DEV_ROUTE_DRAIN_TIMED_OUT/ : /UAT_DEV_ROUTE_FAILED/);
    assert.deepEqual(calls, ['close']);
    pending.resolve();
    await handling;
  }
});


describe('DEV Chromium protected transport', () => {
  let browser;
  before(async () => {
    const { existsSync } = require('node:fs');
    const { chromium } = require('playwright');
    const executablePath = process.env.CHROMIUM_PATH || ['/usr/bin/google-chrome', '/usr/bin/chromium'].find(existsSync);
    browser = await chromium.launch({ headless: true, executablePath });
  });
  after(() => browser?.close());

  test('DEV drains two intercepted Chromium requests and denies a new request before it reaches the server', {timeout: 20000}, async t => {
    const { createServer } = require('node:http');
    const { once } = require('node:events');
    const token = 'synthetic-route-guard-test';
    const received = [];
    const held = new Map(['/one', '/two'].map(path => [path, {
      arrived: Promise.withResolvers(), finished: Promise.withResolvers(),
    }]));
    const server = createServer((req, res) => {
      received.push({ path: req.url, auth: req.headers.authorization });
      res.writeHead(200, { 'Content-Type': req.url === '/' ? 'text/html' : 'text/plain' });
      const gate = held.get(req.url);
      if (gate) gate.arrived.resolve(res);
      else res.end(req.url === '/' ? '<!doctype html><title>Local fixture</title>' : 'fixture');
    });
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    t.after(() => new Promise(resolve => { server.close(resolve); server.closeAllConnections(); }));

    const context = await browser.newContext();
    t.after(() => context.close());
    const page = await context.newPage();
    const base = new URL('http://127.0.0.1:' + server.address().port);
    const refused = [];
    const routeError = Promise.withResolvers();
    const close = await installJourneyRoutes(context, 'dev', async (route, closing) => {
      try {
        const req = route.request(), path = new URL(req.url()).pathname;
        assert.ok(requestAllowed(req.url(), req.method(), { base }));
        if (closing) refused.push(path);
        await handleJourneyRequest(route, closing, { base, token }, { blockedRequests: 0 });
        held.get(path)?.finished.resolve();
      } catch (error) {
        // DEV retains failures for close(). Also wake the waiting test immediately.
        routeError.reject(error);
        throw error;
      }
    });

    let closing;
    async function exercise() {
      await page.goto(base.href);
      await page.evaluate(() => { for (const path of ['/one', '/two']) void fetch(path).catch(() => {}); });
      const [one, two] = await Promise.all([...held.values()].map(gate => gate.arrived.promise));
      closing = close();
      closing.catch(routeError.reject);
      // Join the real browser's offline transition, rather than racing its CDP command.
      await page.waitForFunction(() => !navigator.onLine);
      const wasDenied = path => page.evaluate(url => fetch(url).then(() => false, () => true), path);
      assert.equal(await wasDenied('/during-close'), true);
      one.end('first');
      await held.get('/one').finished.promise;
      assert.equal(await wasDenied('/after-first-finished'), true);
      two.end('second');
      await closing;
      assert.deepEqual(refused, ['/during-close', '/after-first-finished']);
      for (const path of refused) assert.equal(received.some(req => req.path === path), false);
      assert.ok(received.every(req => req.auth === 'Bearer ' + token));
      assert.deepEqual(received.map(req => req.path).filter(path => held.has(path)).sort(), ['/one', '/two']);
    }
    try {
      await Promise.race([exercise(), routeError.promise]);
    } finally {
      server.closeAllConnections();
      if (closing) await closing.catch(() => {});
    }
  });
});
