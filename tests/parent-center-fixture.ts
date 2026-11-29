/** Synthetic browser setup. Uses the real family router, authority and request
 * persistence; localhost host/Origin rewriting is test transport only. No child
 * data, live providers, real identity verification or message delivery is used. */
import {randomUUID} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {mkdtempSync, readFileSync, rmSync} from 'node:fs';
import {createServer} from 'node:https';
import type {AddressInfo} from 'node:net';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import type {BrowserContext} from 'playwright';
import {betaFixture, fixtureKey} from './beta-fixture';
import {betaRouter} from '../server/beta/router';
import {betaHosting} from '../server/beta/hosting';
import {familyOrigin} from '../server/beta/model';
import {trustedDeviceHandler} from '../server/trusted-devices';
import {parentDashboardFixture} from './parent-dashboard-fixture';
import {CREATION_KEY} from '../src/creation/storage';
import {PROBLEM_SOLVING_KEY} from '../src/problem-solving/model';

export const parentStateKey = 'family-game-factory-state-v1';

/** Seed supported persisted data before loading the real app. */
export async function seedParentRecords(context: BrowserContext, ids?: readonly [string, string]) {
  let fixture = parentDashboardFixture();
  if (ids) fixture = JSON.parse(JSON.stringify(fixture).replaceAll('player1', ids[0]).replaceAll('player2', ids[1]));
  await context.addInitScript(({state, creation, problemSolving, creationKey, stateKey, problemSolvingKey}) => {
    if (window !== window.top) return;
    for (const [key, value] of [[stateKey, state], [creationKey, creation], [problemSolvingKey, problemSolving]] as const) {
      if (!localStorage.getItem(key)) localStorage.setItem(key, JSON.stringify(value));
    }
  }, {...fixture, creationKey: CREATION_KEY, stateKey: parentStateKey, problemSolvingKey: PROBLEM_SOLVING_KEY});
}

export async function parentFamilyFixture() {
  const {d, mutate, enroll} = await betaFixture();
  const family = await enroll('parent-center-browser');
  const profiles = [randomUUID(), randomUUID()] as const;
  await d.withFamily(family.id, async (tx, record) => {
    record.profiles = [...profiles];
    record.profileSettings = {[profiles[0]]: {grade: 4, version: 1}, [profiles[1]]: {grade: 2, version: 1}};
    tx.set(d.path(family.id), record);
  });
  const origin = familyOrigin(d.config, family.id);
  const handler = betaRouter(d, fixtureKey, {
    runtime: async id => trustedDeviceHandler(d.repository(id), {familyId: id, sessionKey: fixtureKey, appOrigin: origin, firstParty: true}),
    surface: betaHosting('dist-family-beta', d.config, 'https://preview.example'),
  });
  const directory = mkdtempSync(join(tmpdir(), 'jems-parent-center-'));
  execFileSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', directory + '/key', '-out', directory + '/cert', '-days', '1', '-subj', '/CN=localhost'], {stdio: 'ignore'});
  let local = '';
  const server = createServer({key: readFileSync(directory + '/key'), cert: readFileSync(directory + '/cert')}, (request, response) => {
    if (request.headers.origin === local) request.headers.origin = origin;
    request.headers.host = new URL(origin).host;
    void handler(request, response);
  });
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve));
  local = 'https://127.0.0.1:' + (server.address() as AddressInfo).port;
  return {
    local, familyId: family.id, profiles, mutate,
    async connect(context: BrowserContext) {
      await context.addCookies(family.cookies.split('; ').map(cookie => {
        const equals = cookie.indexOf('=');
        return {name: cookie.slice(0, equals), value: cookie.slice(equals + 1), url: local, secure: true, httpOnly: true, sameSite: 'Strict' as const};
      }));
      await seedParentRecords(context, profiles);
    },
    async close() {
      server.closeAllConnections();
      await new Promise<void>(resolve => server.close(() => resolve()));
      rmSync(directory, {recursive: true, force: true});
    },
  };
}
