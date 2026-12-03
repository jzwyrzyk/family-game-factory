/** Shared fixed-origin browser transport. This module has no command-line entry point. */
const assert = require('node:assert/strict');

const SHA = /^[a-f0-9]{40}$/;
const DIGEST = /^[a-f0-9]{64}$/;
const PRODUCTION_HOSTS = new Set([
  'jzwyrzyk.github.io',
  'factory-gateway-ola734esta-ul.a.run.app',
  'factory-preview-ola734esta-ul.a.run.app',
  'factory-coach-private-ola734esta-ul.a.run.app',
]);
function configuration(env = process.env) {
  let base;
  try { base = new URL(env.JEMS_UAT_BASE_URL); } catch { throw Error('UAT_BASE_URL_REQUIRED'); }
  assert(!base.username && !base.password && !base.search && !base.hash, 'UAT_BASE_URL_INVALID');
  assert(!PRODUCTION_HOSTS.has(base.hostname) && !/(^|[.-])(prod|production)([.-]|$)/i.test(base.hostname), 'UAT_PRODUCTION_ORIGIN_FORBIDDEN');
  const local = ['127.0.0.1', 'localhost', '[::1]'].includes(base.hostname);
  if (local) {
    assert.equal(env.JEMS_UAT_ALLOW_LOCALHOST, 'true', 'UAT_LOCALHOST_REQUIRES_EXPLICIT_FLAG');
    assert(['http:', 'https:'].includes(base.protocol), 'UAT_BASE_URL_INVALID');
    assert(!env.JEMS_UAT_IAP_TOKEN, 'UAT_LOCALHOST_TOKEN_FORBIDDEN');
  } else {
    assert.equal(base.protocol, 'https:', 'UAT_HTTPS_REQUIRED');
    assert.equal(env.JEMS_UAT_ALLOWED_ORIGIN, base.origin, 'UAT_EXACT_ALLOWED_ORIGIN_REQUIRED');
  }
  assert(SHA.test(env.JEMS_UAT_SOURCE_SHA || ''), 'UAT_SOURCE_SHA_REQUIRED');
  assert(!env.JEMS_UAT_MANIFEST_SHA256 || DIGEST.test(env.JEMS_UAT_MANIFEST_SHA256), 'UAT_MANIFEST_SHA256_INVALID');
  assert(!env.JEMS_UAT_IAP_TOKEN || /^[A-Za-z0-9_.-]{20,8192}$/.test(env.JEMS_UAT_IAP_TOKEN), 'UAT_TOKEN_INVALID');
  if (!base.pathname.endsWith('/')) base.pathname += '/';
  return { base, local, source: env.JEMS_UAT_SOURCE_SHA, expectedDigest: env.JEMS_UAT_MANIFEST_SHA256 || null,
    token: env.JEMS_UAT_IAP_TOKEN || null, output: env.JEMS_UAT_OUTPUT || 'test-results/environments',
    chromiumPath: env.CHROMIUM_PATH || undefined };
}

function requestAllowed(url, method, config) {
  const target = new URL(url);
  return target.origin === config.base.origin && ['GET', 'HEAD'].includes(method);
}

function anonymousDenied(response) {
  if ([401, 403].includes(response.status)) return true;
  if (![302, 303, 307].includes(response.status)) return false;
  try {
    const location = new URL(response.headers.get('location'));
    return location.protocol === 'https:' && location.hostname === 'accounts.google.com';
  } catch { return false; }
}

async function closeJourneyContext(context, beforeUnroute) {
  try {
    // Keep the browser offline while removing the authenticated route guard.
    // Its in-flight API requests can finish against their already-checked origin.
    await context.setOffline(true);
    if (beforeUnroute) await beforeUnroute();
    await context.unrouteAll({ behavior: 'wait' });
  } finally {
    await context.close();
  }
}

async function installJourneyRoutes(context, environment, handle) {
  if (environment !== 'dev') {
    await context.route('**/*', route => handle(route, false));
    return () => closeJourneyContext(context);
  }

  const pending = new Set();
  let closing = false;
  let routeFailed = false;
  await context.route('**/*', route => {
    const work = handle(route, closing || routeFailed).catch(() => { routeFailed = true; });
    pending.add(work);
    return work.finally(() => pending.delete(work));
  });
  return () => {
    closing = true;
    return closeJourneyContext(context, async () => {
      // Playwright 1.56 can uninstall interception as the first of several
      // callbacks completes in unrouteAll. Finish them all with the guard in place.
      let timer;
      const deadline = new Promise((_, reject) => {
        timer = setTimeout(() => reject(Error('UAT_DEV_ROUTE_DRAIN_TIMED_OUT')), 30000);
      });
      try {
        while (pending.size) await Promise.race([Promise.all([...pending]), deadline]);
        if (routeFailed) throw Error('UAT_DEV_ROUTE_FAILED');
      } finally {
        clearTimeout(timer);
      }
    });
  };
}

async function handleJourneyRequest(route, closing, config, result) {
  // A route header can otherwise propagate to redirects. fetch(maxRedirects:0)
  // terminates the authenticated request before a redirect is reconsidered here.
  const request = route.request();
  if (!requestAllowed(request.url(), request.method(), config)) {
    result.blockedRequests++;
    return route.abort('blockedbyclient');
  }
  if (closing) return route.abort('aborted');
  if (!config.token) return route.continue();
  const headers = { ...request.headers(), Authorization: `Bearer ${config.token}` };
  delete headers.authorization;
  const response = await route.fetch({ headers, maxRedirects: 0, timeout: 20000 });
  return route.fulfill({ response });
}

async function blockServiceWorkerRegistration(context) {
  // Playwright 1.56's serviceWorkers:'block' init script reads this getter
  // without a guard and throws in the app's sandboxed iframe. Deny registration
  // before page code runs while preserving the opaque-frame security boundary.
  await context.addInitScript(() => {
    let container;
    try { container = navigator.serviceWorker; } catch { return; }
    if (!container) return;
    Object.defineProperty(Object.getPrototypeOf(container), 'register', {
      configurable: false, writable: false,
      value: async () => { throw new DOMException('Offline registration is outside the frontend smoke lane.', 'NotAllowedError'); },
    });
  });
}

module.exports = { anonymousDenied, blockServiceWorkerRegistration, closeJourneyContext, configuration, handleJourneyRequest, installJourneyRoutes, requestAllowed };
