import {createHash} from 'node:crypto';
import {environmentRelease} from './environment-release.mjs';
import {familyDevEnvironment} from './prepare-hosting.mjs';

const deviceId = /^[a-f\d]{8}-[a-f\d]{4}-4[a-f\d]{3}-[89ab][a-f\d]{3}-[a-f\d]{12}$/;
const fingerprint = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');

function requireObservation(condition) {
  if (!condition) throw Error('Invalid private observation.');
}

async function currentDevice(page, origin) {
  const request = await page.waitForEvent('requestfinished', {
    predicate: request => request.url() === origin + '/v1/devices' && request.method() === 'GET' &&
      !request.serviceWorker() && request.frame() === page.mainFrame(),
    timeout: 60_000,
  });
  const response = await request.response();
  requireObservation(response?.status() === 200 && !response.fromServiceWorker() && !request.redirectedFrom());
  const [address, tls] = await Promise.all([response.serverAddr(), response.securityDetails()]);
  requireObservation(address?.ipAddress && /^TLS 1\.[23]$/.test(tls?.protocol) && tls.issuer);

  const headers = response.headers();
  const noStore = (headers['cache-control'] ?? '').split(',').some(value => value.trim().toLowerCase() === 'no-store');
  requireObservation(noStore && /^application\/json(?:\s*;|$)/i.test(headers['content-type']));

  const body = await response.body();
  requireObservation(body.length > 0 && body.length <= 16384);
  const {devices, parentExpiresAt} = JSON.parse(body.toString('utf8'));
  const now = Date.now();
  requireObservation(Number.isSafeInteger(parentExpiresAt) && parentExpiresAt > now &&
    Array.isArray(devices) && devices.length >= 2 && devices.length <= 12);

  const ids = new Set();
  let current;
  for (const device of devices) {
    requireObservation(typeof device.id === 'string' && deviceId.test(device.id) && !ids.has(device.id) &&
      typeof device.current === 'boolean' && Number.isSafeInteger(device.createdAt) && device.createdAt <= now &&
      Number.isSafeInteger(device.expiresAt) && device.expiresAt > now);
    ids.add(device.id);
    if (device.current) {
      requireObservation(!current);
      current = device.id;
    }
  }
  requireObservation(current);
  return {current, ids, parentExpiresAt};
}

/** The private attended observer supplies two already-open pages. The guardians
 * display their ordinary device lists. No request or account action originates here.
 */
export async function observeFamilyRecoveryDevices(release, controller, source, pages, cloud) {
  try {
    const options = {environment: 'dev', source, mode: 'verify-serving'};
    const before = await environmentRelease(release, controller, options, cloud);
    const origin = 'https://' + familyDevEnvironment(release.descriptor, 'gateway').JEMS_DEV_FAMILY_HOST;
    const onFamilyPage = page => new URL(page.url()).origin === origin;
    requireObservation(pages.length === 2 && pages[0].context() !== pages[1].context() && pages.every(onFamilyPage));

    const startedAt = new Date().toISOString();
    const observations = await Promise.allSettled(pages.map(page => currentDevice(page, origin)));
    requireObservation(observations.every(item => item.status === 'fulfilled'));
    const [first, second] = observations.map(item => item.value);
    requireObservation(first.current !== second.current && first.ids.has(second.current) && second.ids.has(first.current));

    const after = await environmentRelease(release, controller, options, cloud);
    const familyServingSha256 = fingerprint(before);
    requireObservation(fingerprint(after) === familyServingSha256 && pages.every(onFamilyPage) &&
      Math.min(first.parentExpiresAt, second.parentExpiresAt) > Date.now());

    return {
      version: 1,
      scope: 'private-family-dev-guardian-devices',
      sourceSha: source,
      startedAt,
      finishedAt: new Date().toISOString(),
      familyServingSha256,
      guardianBoundDevices: 2,
      restoreVerified: false,
    };
  } catch {
    // Browser errors can contain private URLs, names, and device identities.
    throw Error('Private family release and distinct guardian device observations could not be verified.');
  }
}
