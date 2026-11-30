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
import {ArtworkCopies,artworkRoot} from '../server/beta/artwork-copies';
import {ARTWORK_COPY_LIMITS,type ArtworkCopyReceipt} from '../src/family-beta/artwork-contract';
import {manifest,png,sha} from './artwork-copy-fixture';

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
    /** Release capability only. The browser must still make its own current,
     * explicit profile/domain consent through the real Parent Center. */
    async enableArtworkCopies() {
      d.config.continuity={enabled:true,nativeArtworkCopies:true,notice:'parent-artwork-fixture-v1',domains:['artwork']};
      await d.withFamily(family.id,async(tx,record)=>{record.capabilities.artwork=true;tx.set(d.path(family.id),record);});
      await mutate('storage-domains',family.id,{domains:['artwork']});
    },
    /** Exact reviewed external PNG admission exercises the actual service and
     * byte checks. No renderer stub or direct snapshot/receipt fabrication. */
    async seedArtwork(position:0|1,variant=false) {
      const profile=profiles[position],service=new ArtworkCopies(d,fixtureKey);
      const status=await service.status(family.id,profile,family.cookies);
      if(!status.epoch||!status.consented)throw Error('FIXTURE_ARTWORK_CONSENT_REQUIRED');
      const bytes=png(false,variant),data=manifest(bytes),image=data.drawings[0],operation=randomUUID(),epoch=status.epoch;
      image.name='Synthetic explorer '+(position+1)+' original';
      await mutate('approve-art',family.id,{digest:sha(bytes)});
      const request=(name:string,input:Record<string,unknown>)=>service.request(family.id,family.cookies,'/v1/artwork/'+name,{profile,...input});
      const started=await request('begin',{operation,epoch,base:status.latest?.operation??null,manifest:data}) as {upload:string[]};
      if(started.upload.includes(image.sha256))for(let offset=0,index=0;offset<bytes.length;offset+=ARTWORK_COPY_LIMITS.chunkBytes,index++)await request('chunk',{operation,epoch,sha256:image.sha256,index,data:bytes.subarray(offset,offset+ARTWORK_COPY_LIMITS.chunkBytes).toString('base64')});
      await request('verify',{operation,epoch,sha256:image.sha256});
      const receipt=await request('commit',{operation,epoch}) as ArtworkCopyReceipt;
      return {receipt,profile,id:image.id,sha256:image.sha256,bytes:[...bytes]};
    },
    async artworkUsage() {return d.db.run(tx=>tx.get<{snapshots:number;originals:number;pending:number}>(artworkRoot(family.id)+'/metadata/ledger'),true);},
    async close() {
      server.closeAllConnections();
      await new Promise<void>(resolve => server.close(() => resolve()));
      rmSync(directory, {recursive: true, force: true});
    },
  };
}
