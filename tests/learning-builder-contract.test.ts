import test from 'node:test';
import assert from 'node:assert/strict';
import { randomUUID,webcrypto } from 'node:crypto';
import { runInNewContext } from 'node:vm';
import type { IncomingMessage, ServerResponse } from 'node:http';
import { build } from 'esbuild';
import { BuilderClient } from '../src/builder/client';
import { apiHandler } from '../server/pipeline/http';
import { JobService } from '../server/pipeline/service';
import { MemoryRepository } from '../server/pipeline/repository';
import { MockAgent } from '../server/testing/mock-agent';
import { signSession } from '../server/pipeline/auth';

test('revision and preview contracts expose the stable game project across revisions', async () => {
  const repo = new MemoryRepository(), service = new JobService(repo, new MockAgent(), { test: async () => {} });
  await repo.transaction(s => {
    for (const id of ['revision-one', 'revision-two']) s.revisions.push({ id, projectId: 'same-game', familyId: 'family',
      parentId: id === 'revision-one' ? null : 'revision-one', game: { kind: 'star-catcher-v1', target: 3, seconds: 10 } });
    return true;
  });
  const config = { sessionKey: 'test-only-session-key-at-least-thirty-two-characters', previewKey: 'test-only-preview-key-at-least-thirty-two-characters',
    appOrigin: 'https://app.example', previewOrigin: 'https://preview.example' };
  const token = signSession({ subject: 'parent', familyId: 'family', role: 'parent', expiresAt: Date.now() + 60_000 }, config.sessionKey);
  const handler = apiHandler(service, config);
  for (const path of ['/v1/revisions/revision-one', '/v1/revisions/revision-two', '/v1/revisions/revision-one/preview', '/v1/revisions/revision-two/preview']) {
    let response: any, status = 0;
    await handler({ method: 'GET', url: path, headers: { cookie: 'factory_session=' + token } } as IncomingMessage,
      { setHeader() {}, writeHead(code: number) { status = code; }, end(body: string) { response = JSON.parse(body); } } as unknown as ServerResponse);
    assert.equal(status, 200); assert.equal(response.projectId, 'same-game');
  }
});

test('preview client validates project identity and supports older preview contracts', async () => {
  const client = new BuilderClient({ version: 1, mode: 'remote', apiBaseUrl: 'https://api.example', previewOrigin: 'https://preview.example' }, () => {});
  let payload: any = { artifactId: 'revision-one', url: 'https://preview.example/preview/revision-one', expiresAt: Date.now() + 60_000, projectId: 'project-one' };
  client.api = async () => payload;
  assert.equal((await client.preview('revision-one')).projectId, 'project-one');
  delete payload.projectId;
  assert.equal((await client.preview('revision-one')).projectId, 'revision-one');
  for (const projectId of [null, '', '__proto__', 'constructor', 'bad/key', 'x'.repeat(101)]) {
    payload = { ...payload, projectId };
    await assert.rejects(client.preview('revision-one'), /UNSAFE_PREVIEW/);
  }
});

let bundledUI: string | undefined;
async function uiHarness() {
  if (!bundledUI) {
    const result = await build({ entryPoints: ['src/builder/ui.ts'], bundle: true, write: false, platform: 'browser', format: 'iife', globalName: 'BuilderUI',
      plugins: [{ name: 'observe-preview-mount', setup(b) {
        b.onResolve({ filter: /learning\/remote$/ }, () => ({ path: 'preview-mount', namespace: 'test' }));
        b.onLoad({ filter: /.*/, namespace: 'test' }, () => ({ contents: 'export function attachPreviewLearning(frame,options){window.mounts.push(options);return {dispose(){window.disposals++}};}' }));
      } }] });
    bundledUI = result.outputFiles[0].text;
  }
  const nodes = new Map<string, any>(), listeners = new Map<string, Function[]>(), saved = new Map<string, string>();
  class TextNode {
    readonly nodeType = 3;
    constructor(public data: string) {}
    get textContent() { return this.data; }
    set textContent(value: string) { this.data = value; }
  }
  class Element {
    private name = ''; private attributes = new Map<string, string>();
    readonly nodeType = 1; childNodes: (Element | TextNode)[] = []; dataset: Record<string, string> = {};
    hidden = false; style: any = {}; value = ''; innerHTML = ''; src?: string;
    onclick?: Function; onsubmit?: Function;
    constructor(public localName = 'div', public namespaceURI = 'http://www.w3.org/1999/xhtml') {}
    set id(value: string) { this.name = value; nodes.set(value, this); } get id() { return this.name; }
    get children() { return this.childNodes.filter(child => child instanceof Element); }
    get firstChild() { return this.childNodes[0] || null; }
    get lastChild() { return this.childNodes.at(-1) || null; }
    get textContent(): string { return this.childNodes.map(child => child.textContent).join(''); }
    set textContent(value: string) { this.replaceChildren(...(value ? [new TextNode(value)] : [])); }
    querySelector() { return new Element(); } after() {} before() {}
    append(...children: (Element | TextNode | string)[]) { this.childNodes.push(...children.map(child => typeof child === 'string' ? new TextNode(child) : child)); }
    replaceChildren(...children: (Element | TextNode | string)[]) { this.childNodes = []; this.append(...children); }
    setAttribute(name: string, value: string) { this.attributes.set(name, value); }
    getAttribute(name: string) { return this.attributes.get(name) ?? null; }
    removeAttribute(name: string) { this.attributes.delete(name); if (name === 'src') delete this.src; }
    reportValidity() { return true; }
  }
  const node = (id: string) => { if (!nodes.has(id)) { const e = new Element(); e.id = id; } return nodes.get(id); };
  const profiles: any[] = [{ id: 'a', skills: {}, mathModes: { 'builder-generated': 'both' } }, { id: 'b', skills: {} }];
  let active = profiles[0], nextRevision = 'revision-one', jobs = 0, parentExpiresAt = 0;
  const pending = new Map<string, {resolve:(value:unknown)=>void;reject:(error:Error)=>void}>(), requests: string[] = [];
  const delayedManagement=new Map<string,number>(),managementPending=new Map<string,((value:unknown)=>void)[]>();
  class FixtureCustomEvent<T = unknown> extends Event {
    readonly detail: T;
    constructor(type: string, options: CustomEventInit<T> = {}) { super(type, options); this.detail = options.detail as T; }
  }
  const dispatchEvent = (event: Event) => { for (const listener of listeners.get(event.type) || []) listener(event); return !event.defaultPrevented; };
  const emit = (type: string, detail?: unknown) => { dispatchEvent(new FixtureCustomEvent(type, { detail })); };
  const FG: any = { store: { current: () => active }, learning: {
    active:false,focus(){},
    modeFor: (key: string) => active.mathModes?.[key] || 'checkpoint',
    setMode: (key: string, mode: string) => { active.mathModes = { ...active.mathModes, [key]: mode }; }, modeControl() {},
  }, app: { page: (page: string) => emit('factory-page', page) } };
  const window: any = { FG, mounts: [], disposals: 0, dispatchEvent, addEventListener: (type: string, listener: Function) => listeners.set(type, [...listeners.get(type) || [], listener]) };
  const document: any = { documentElement:{dataset:{}}, baseURI: 'https://app.example/', createElement: (name: string) => new Element(name),
    createElementNS: (namespace: string, name: string) => new Element(name, namespace), createTextNode: (text: string) => new TextNode(text),
    getElementById: node, querySelector: () => ({ id: 'page-create' }) };
  const fetch = async (input: any) => {
    const url = new URL(String(input)), path = url.pathname;
    requests.push(path);
    let body: any;
    if (path === '/factory-config.json') body = { version: 1, mode: 'remote', apiBaseUrl: 'https://api.example', previewOrigin: 'https://preview.example' };
    else if (path === '/v1/sessions/status') body = { connected: true, trusted: true, expiresAt: Date.now() + 60_000 };
    else if(delayedManagement.has(path) && delayedManagement.get(path) === 0)return {ok:true,status:200,json:()=>new Promise(resolve=>managementPending.set(path,[...managementPending.get(path) || [],resolve]))};
    else if(path==='/v1/devices/unlock')body={unlocked:true,expiresAt:parentExpiresAt=Date.now()+15*60_000};
    else if(path==='/v1/devices/lock'){parentExpiresAt=0;body={locked:true};}
    else if(path==='/v1/devices'){
      if(parentExpiresAt<=Date.now())return {ok:false,status:403,json:async()=>({errorCode:'PARENT_UNLOCK_REQUIRED'})};
      body={devices:[{id:'device-one',name:'Parent browser',current:true}],parentExpiresAt};
    }
    else if(path==='/v1/devices/privacy')body={status:'not-requested',scopes:{generation:false,conversation:false,remoteSpeech:false}};
    else if(path==='/v1/devices/invite')body={invitation:'current-parent-invitation',expiresAt:Date.now()+60_000};
    else if (path === '/v1/jobs') body = { jobId: 'job-' + ++jobs, status: 'ready', revisionId: nextRevision };
    else if (path.endsWith('/preview')) return { ok: true, json: () => new Promise((resolve,reject) => pending.set(path.split('/')[3], {resolve,reject})) };
    else if (path.endsWith('/fork')) body = { revisionId: 'fork-revision' };
    else if (path === '/v1/creations') body = [];
    else throw Error('Unexpected test request: ' + path);
    if(delayedManagement.has(path))delayedManagement.set(path,Math.max(0,delayedManagement.get(path)!-1));
    return { ok: true, status: 200, json: async () => body };
  };
  const context: any = { window, document, fetch, URL, Headers, Response, Event, CustomEvent:FixtureCustomEvent, AbortController, AbortSignal, crypto: { randomUUID,subtle:webcrypto.subtle }, TextEncoder, setTimeout, clearTimeout, queueMicrotask,
    localStorage: { getItem: (key: string) => saved.get(key) || null, setItem: (key: string, value: string) => saved.set(key, value), removeItem: (key: string) => saved.delete(key) } };
  runInNewContext(bundledUI, context);
  await context.BuilderUI.initBuilder();
  const flush = () => new Promise<void>(resolve => setImmediate(resolve));
  return { node, window, profiles, emit, pending, flush,
    delayManagement(path:string,after=0){delayedManagement.set(path,after);},
    async resolveManagement(path:string,value:unknown){assert.ok(managementPending.has(path),'management request is pending');const waiting=managementPending.get(path)!;managementPending.delete(path);delayedManagement.delete(path);for(const resolve of waiting)resolve(value);await flush();},
    async unlockParent(){node('builderParentUnlockPassphrase').value='fixture parent passphrase';node('builderParentUnlock').onsubmit({preventDefault(){}});await flush();},
    async start(id = 'revision-one') {
      nextRevision = id;const expectedJobs=jobs+1;node('inventIdea').value = 'Catch three stars';node('createTry').onclick();
      // WebCrypto and durable submission preparation precede network admission.
      for(let attempt=0;attempt<100&&jobs<expectedJobs;attempt++)await new Promise(resolve=>setTimeout(resolve,1));
      assert.equal(jobs,expectedJobs,'the explicit build reaches admission after identity is saved');await flush();
    },
    async resolve(id: string, projectId: string) { assert.ok(pending.has(id), `preview is pending: ${JSON.stringify({requests,status:node('builderStatus').textContent})}`); pending.get(id)!.resolve({ projectId, artifactId: id, url: 'https://preview.example/preview/' + id, expiresAt: Date.now() + 60_000, kind: 'star-catcher-v1' }); pending.delete(id); await flush(); },
    async openReady(){node('openReadyBuild').onclick();await flush();},
    async reject(id:string){assert.ok(pending.has(id));pending.get(id)!.reject(Error('PREVIEW_FETCH_FAILED'));pending.delete(id);await flush();},
    saved, requests,
    revokeParent() { parentExpiresAt = 0; },
    switchProfile() { emit('factory-profile-changing');active = profiles[1]; emit('factory-profile'); },
  };
}

test('late parent device listing cannot reappear after a profile switch',async()=>{
 const h=await uiHarness();h.emit('factory-page','parent');
 // Let the unlock and current-grant probes finish; hold the subsequent device
 // rendering requests so this still tests late sensitive content, not merely a
 // failed parent unlock. Both legacy and shared-center refreshes may be pending.
 h.delayManagement('/v1/devices',2);await h.unlockParent();
 assert.ok(h.requests.filter(path=>path==='/v1/devices').length>=3,'the actual device listing is pending after authorization');
 h.switchProfile();await h.resolveManagement('/v1/devices',{devices:[{id:'device-one',name:'Private parent browser',current:true}],parentExpiresAt:Date.now()+15*60_000});
 assert.equal(h.node('builderDeviceList').children.length,0);
 assert.equal(h.node('builderIssueInvite').hidden,true);
 assert.equal(h.node('builderDisconnect').hidden,true);
});

test('late invitation cannot reappear after leaving and returning to Parent Controls',async()=>{
 const h=await uiHarness();h.emit('factory-page','parent');await h.unlockParent();
 assert.equal(h.node('builderIssueInvite').hidden,false,'current verified view can manage devices');
 h.delayManagement('/v1/devices/invite');h.node('builderIssueInvite').onclick();await h.flush();
 h.emit('factory-page','home');h.emit('factory-page','parent');
 await h.resolveManagement('/v1/devices/invite',{invitation:'sensitive-one-use-secret',expiresAt:Date.now()+60_000});
 assert.equal(h.node('builderNewInvitation').children.length,0);
 assert.equal(h.node('builderIssueInvite').hidden,false,'the fresh verified view may manage devices without restoring the previous invitation');
});

test('reentering Parent Controls refreshes an existing grant and never adopts a revoked one',async()=>{
 const h=await uiHarness();h.emit('factory-page','parent');await h.flush();
 assert.equal(h.node('builderPrivacyPanel').hidden,true,'entry alone does not grant parent access');
 await h.unlockParent();assert.equal(h.node('builderPrivacyPanel').hidden,false);
 const unlocks=h.requests.filter(path=>path==='/v1/devices/unlock').length;
 h.emit('factory-page','parent');
 assert.equal(h.node('builderPrivacyPanel').hidden,true,'the old private view is cleared before refreshing');
 await h.flush();assert.equal(h.node('builderPrivacyPanel').hidden,false,'a live verified grant restores the current privacy view');
 assert.equal(h.requests.filter(path=>path==='/v1/devices/unlock').length,unlocks,'reentry does not resubmit a passphrase');
 h.revokeParent();h.emit('factory-page','parent');await h.flush();
 assert.equal(h.node('builderPrivacyPanel').hidden,true);
 assert.equal(h.node('builderDeviceList').children.length,0);
 assert.equal(h.node('builderIssueInvite').hidden,true);
});

test('leaving the builder while preview is pending cannot mount hidden math later', async () => {
  const h = await uiHarness(); await h.start(); assert.ok(h.pending.has('revision-one'));
  h.emit('factory-page', 'home'); await h.resolve('revision-one', 'project-one');
  assert.equal(h.window.mounts.length, 0); assert.equal(h.node('builderPanel').hidden, true);
  assert.equal(h.node('generatedPreview').src, undefined);
});

test('builder modes use project identity across versions and forks copy only that choice', async () => {
  const h = await uiHarness(); await h.start(); await h.resolve('revision-one', 'project-one');
  assert.equal(h.window.mounts[0].projectId, 'remote:project-one');
  assert.equal(h.profiles[0].mathModes['remote:project-one'], 'both');
  h.window.FG.learning.setMode('remote:project-one', 'interaction');
  await h.start('revision-two'); await h.openReady(); await h.resolve('revision-two', 'project-one');
  assert.equal(h.window.mounts[1].projectId, 'remote:project-one');
  assert.equal(h.profiles[0].mathModes['remote:project-one'], 'interaction');
  h.node('forkBuildForm').onsubmit({ preventDefault() {} }); await h.flush();
  await h.resolve('fork-revision', 'fork-project');
  assert.equal(h.profiles[0].mathModes['remote:fork-project'], 'interaction');
  assert.deepEqual(h.profiles[0].skills, {});
  h.window.mounts.at(-1).onRound({ won: true, score: 3 });
  assert.equal(h.node('previewOutcome').textContent, 'You caught 3 stars! Keep it or try your own next change.');
});

test('a profile switch during a fork preview cannot copy another child’s mode or mount their game', async () => {
  const h = await uiHarness(); await h.start(); await h.resolve('revision-one', 'project-one');
  h.node('forkBuildForm').onsubmit({ preventDefault() {} }); await h.flush();
  h.switchProfile(); await h.resolve('fork-revision', 'fork-project');
  assert.equal(h.window.mounts.length, 1); assert.equal(h.profiles[1].mathModes, undefined);
  assert.equal(h.node('builderPreview').hidden, true);
});


test('a ready background preview waits for a child choice and preserves the running learning bridge', async () => {
 const h=await uiHarness();await h.start();await h.resolve('revision-one','project-one');const prior=h.node('generatedPreview').src;
 await h.start('revision-two');assert.equal(h.pending.has('revision-two'),false);assert.equal(h.window.mounts.length,1);assert.equal(h.window.disposals,0);assert.equal(h.node('generatedPreview').src,prior);assert.equal(h.node('openReadyBuild').hidden,false);
 assert.equal(JSON.parse(h.saved.get('family-game-factory-pending-build-v1')!).jobId,'job-2','the ready acknowledgement remains durable until opened');
 await h.openReady();await h.resolve('revision-two','project-one');assert.equal(h.window.mounts.length,2);assert.equal(h.window.disposals,1);assert.equal(h.node('openReadyBuild').hidden,true);assert.equal(h.saved.has('family-game-factory-pending-build-v1'),false);
});

test('failed preview retrieval keeps the previous frame and learning bridge available', async () => {
 const h=await uiHarness();await h.start();await h.resolve('revision-one','project-one');const prior=h.node('generatedPreview').src;
 await h.start('revision-two');await h.openReady();assert.equal(h.window.disposals,0);await h.reject('revision-two');
 assert.equal(h.window.disposals,0);assert.equal(h.window.mounts.length,1);assert.equal(h.node('generatedPreview').src,prior);assert.match(h.node('builderStatus').textContent,/unavailable or could not finish/);assert.equal(h.node('openReadyBuild').hidden,false);
});

test('math starting during preview retrieval prevents replacement until the child tries again', async () => {
 const h=await uiHarness();await h.start();await h.resolve('revision-one','project-one');await h.start('revision-two');
 h.window.FG.learning.active=true;await h.openReady();assert.equal(h.pending.has('revision-two'),false);assert.equal(h.window.disposals,0);
 h.window.FG.learning.active=false;await h.openReady();h.window.FG.learning.active=true;await h.resolve('revision-two','project-one');assert.equal(h.window.disposals,0);assert.equal(h.window.mounts.length,1);assert.equal(h.node('openReadyBuild').hidden,false);
 h.window.FG.learning.active=false;await h.openReady();await h.resolve('revision-two','project-one');assert.equal(h.window.disposals,1);assert.equal(h.window.mounts.length,2);
});

test('a ready candidate remains recoverable after navigating away and back', async () => {
 const h=await uiHarness();await h.start();await h.resolve('revision-one','project-one');h.emit('factory-page','home');await h.start('revision-two');
 assert.equal(h.pending.has('revision-two'),false);h.emit('factory-page','home');h.emit('factory-page','create');assert.equal(h.node('builderPanel').hidden,false);assert.equal(h.node('openReadyBuild').hidden,false);
 await h.openReady();await h.resolve('revision-two','project-one');assert.equal(h.window.mounts.length,2);
});
