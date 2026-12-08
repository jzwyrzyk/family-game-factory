/** Passive browser observation. This module never types, clicks, reloads, calls
 * the application API, plays audio, or exports chat text or preview grants. */
const {createHash, randomBytes} = require('node:crypto');
const {setTimeout: delay} = require('node:timers/promises');
const APP = 'https://jems-dev-app-300049441641.us-east5.run.app';
const PREVIEW = APP.replace('-app-', '-preview-');
const STEPS = [
  'fresh-synthetic-idea', 'multiple-connected-coach-turns', 'ready-before-explicit-build',
  'metered-job-progress-to-ready', 'generated-revision-play-input-and-score', 'explicit-confirmed-keep',
  'home-and-fresh-document', 'same-saved-conversation-and-generated-revision-reopened',
];
const REPAIR_STEPS = [...STEPS, 'explicit-change-from-reopened-kept-revision', 'distinct-metered-repair-job',
  'repaired-revision-play-input-and-score', 'repair-kept-and-reopened-with-score',
  'same-project-previous-version-reopened-and-scored'];
const sha = value => createHash('sha256').update(value).digest('hex');
const identifier = value => typeof value === 'string' && /^[\w-]{1,100}$/.test(value);
function requireThat(ok, code) { if (!ok) throw new Error(code); }

// This function executes inside the authenticated top document. Only stable
// element attributes, enumerated status and opaque message identities leave it.
function projectedStudio() {
  const box = document.querySelector('#studioMessages');
  const button = document.querySelector('#studioSend');
  const messages = [...(box?.querySelectorAll('.studio-message[data-message]') || [])];
  return {
    document: performance.timeOrigin, owner: window.FG?.store?.current()?.id,
    session: box?.dataset.session, fresh: !!box?.querySelector('.studio-coach-welcome'),
    child: messages.filter(m => m.classList.contains('child')).map(m => m.dataset.message),
    helper: messages.filter(m => m.classList.contains('helper')).map(m => m.dataset.message),
    connected: document.querySelector('#coachModeStatus')?.textContent === 'Connected AI coach · no game changed',
    ready: !!button?.getClientRects().length && !button.disabled,
  };
}

function installListener({binding, origin}) {
  if (window !== window.top || location.origin !== origin || window[binding + 'stop']) return;
  const abort = new AbortController();
  window[binding + 'stop'] = () => { abort.abort(); delete window[binding + 'stop']; };
  let rendered;
  window.addEventListener('message', event => {
    const frame = document.querySelector('#studioRemoteHost iframe');
    const m = event.data;
    if (!event.isTrusted || event.source !== frame?.contentWindow || event.origin !== 'null' ||
        m?.type !== 'factory-preview' || m.event !== 'ready') return;
    const channel = frame.name.startsWith('jems-') ? frame.name.slice(5) :
      new URL(frame.src, location.href).searchParams.get('channel');
    if (channel && m.channel === channel) rendered = {frame, artifactId:m.artifactId};
  }, {signal:abort.signal});
  window[binding + 'revision'] = id => rendered?.frame === document.querySelector('#studioRemoteHost iframe') &&
    rendered?.artifactId === id;
  document.addEventListener('click', e => {
    if (!e.isTrusted || !(e.target instanceof Element)) return;
    const button = e.target.closest('button');
    if (!button || button.disabled) return;
    const action = {studioTalk:'talk', studioSend:'build', studioBuildHandoffPlay:'play',
      studioKeep:'keep', studioHome:'home', homeBtn:'home', studioNavHome:'home'}[button.id]
      || (button.matches('.studio-saved-open') ? 'reopen' : undefined);
    if (!action) return;
    const draftPresent = ['talk','build'].includes(action) && !!document.querySelector('#studioPrompt')?.value.trim();
    void window[binding]({action, draftPresent, document:performance.timeOrigin, at:Math.floor(performance.timeOrigin + e.timeStamp),
      session: action === 'reopen' ? button.closest('[data-session]')?.dataset.session
        : document.querySelector('#studioMessages')?.dataset.session,
      ready: action === 'build' && !button.disabled});
  }, {capture:true, passive:true, signal:abort.signal});
}

// The host renderer owns the score and counters. Only a bounded boolean leaves the frame.
function installScoreWitness({binding, preview}) {
  if (window === window.top || location.origin !== preview) return;
  let before;
  const read = () => {
    const canvas = document.querySelector('#game');
    const score = /^Score: (0|[1-9][0-9]{0,6})$/.exec(document.querySelector('#score')?.textContent || '');
    return canvas && score && Number(score[1]) <= 1_000_000
      ? {score:Number(score[1]), inputs:Number(canvas.dataset.inputs), frames:Number(canvas.dataset.frames)}
      : null;
  };
  const capture = e => {
    if (!e.isTrusted || !(e.target instanceof Element)) return;
    if (e.target.closest('#start,#replay')) { before = null; return; }
    const control = e.type === 'keydown' ? ['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Space'].includes(e.code) :
      !!e.target.closest('#game,[data-control]');
    if (control && !before && document.querySelector('#status')?.dataset.state === 'playing') before = read();
  };
  for (const type of ['pointerdown','click','keydown']) document.addEventListener(type, capture, {capture:true,passive:true});
  window[binding + 'scored'] = () => {
    const after = read();
    return !!(before && after && after.score > before.score && after.inputs > before.inputs &&
      after.frames > before.frames && ['playing','won','lost'].includes(document.querySelector('#status')?.dataset.state));
  };
}

async function observe(page, {app, preview, profileSha256, timeoutMs, includeRepair = false, progress = () => {}}) {
  const deadline = Date.now() + timeoutMs;
  const start = Date.now();
  const witnessKey = [...randomBytes(32)];
  const actions = [], coach = [], builds = [], previews = [], keeps = [];
  const responseWaits = new Set();
  const readyJobs = new Map(), ancestry = [];
  let failure, active = true, admitted = 1;
  const fail = code => { failure ||= code; };
  const binding = '__jemsAttended' + randomBytes(12).toString('hex');
  const checkOrigin = () => requireThat(new URL(page.url()).origin === app &&
    page.context().pages().length === 1, 'STUDIO_TAB_CHANGED');
  const state = async () => {
    checkOrigin();
    const value = await page.evaluate(projectedStudio);
    requireThat(typeof value.owner === 'string' && sha(value.owner) === profileSha256, 'SYNTHETIC_PROFILE_CHANGED');
    return value;
  };
  // Compare the exact saved synthetic turns with a throwaway in-memory key.
  // No text, key or message digest is included in the private observation.
  const contentWitness = ids => page.evaluate(async ({ids, key}) => {
    const box = document.querySelector('#studioMessages');
    const indexed = new Map(JSON.parse(box?.dataset.signature || '[]'));
    if (!ids.length || !ids.every(id => typeof indexed.get(id) === 'string')) return null;
    // Build and Keep can append status messages. Compare the original exchange
    // in the order the child can read it, including paragraphs under More.
    const expected = new Set(ids);
    const rendered = [...box.querySelectorAll('.studio-message[data-message]')]
      .filter(message => expected.has(message.dataset.message));
    if (rendered.length !== expected.size || expected.size !== ids.length) return null;
    const turns = [];
    for (const message of rendered) {
      const id = message.dataset.message;
      const author = message.getAttribute('aria-label');
      const role = ['child', 'helper'].find(value => message.classList.contains(value));
      const paragraphs = [...message.querySelectorAll(':scope > p, :scope > .studio-message-more > p')]
        .map(paragraph => paragraph.textContent);
      if (!role || !author?.trim() || !paragraphs.some(words => words.trim())) return null;
      turns.push([id, role, author, indexed.get(id), paragraphs]);
    }
    const signer = await crypto.subtle.importKey('raw', new Uint8Array(key), {name:'HMAC',hash:'SHA-256'}, false, ['sign']);
    const content = new TextEncoder().encode(JSON.stringify(turns));
    return [...new Uint8Array(await crypto.subtle.sign('HMAC', signer, content))].join(',');
  }, {ids, key:witnessKey});
  const wait = async (test, code) => {
    while (Date.now() < deadline) {
      requireThat(!failure, failure);
      checkOrigin();
      const result = await test();
      if (result) return result;
      await delay(100);
    }
    throw new Error(code);
  };
  const next = async (kind, code) => {
    await wait(() => actions.length, code);
    const event = actions.shift();
    requireThat(kind.includes(event.action), 'UNEXPECTED_OPERATOR_ACTION');
    return event;
  };
  function classify(req) {
    const url = new URL(req.url());
    if (url.origin !== app || !url.pathname.startsWith('/v1/')) return null;
    if (req.method() === 'POST' && url.pathname === '/v1/coach') return {type:'coach', group:coach};
    if (req.method() === 'POST' && url.pathname === '/v1/jobs') return {type:'build', group:builds};
    let match = /^\/v1\/jobs\/([\w-]{1,100})$/.exec(url.pathname);
    if (req.method() === 'GET' && match) return {type:'job', id:match[1]};
    if (includeRepair && req.method() === 'GET') {
      const revision = /^\/v1\/revisions\/([\w-]{1,100})$/.exec(url.pathname);
      if (revision) return {type:'revision', id:revision[1], group:ancestry};
    }
    match = /^\/v1\/revisions\/([\w-]{1,100})\/(keep|preview)$/.exec(url.pathname);
    if (match && ((match[2] === 'keep' && req.method() === 'POST') ||
        (match[2] === 'preview' && req.method() === 'GET'))) {
      return {type:match[2], id:match[1], group:match[2] === 'keep' ? keeps : previews};
    }
    if (req.method() !== 'GET' && req.method() !== 'OPTIONS') fail('UNEXPECTED_API_MUTATION');
    return null;
  }
  const observed = new WeakMap();
  const request = req => {
    const record = classify(req);
    if (!record) return;
    try {
      requireThat(req.frame() === page.mainFrame(), 'FOREIGN_REQUEST_FRAME');
      if (includeRepair && record.type === 'build') {
        const body = req.postDataJSON();
        requireThat(!body.artRoles?.length && identifier(body.clientRequestId), 'UNVERIFIED_LINEAGE_REQUEST');
        record.baseRevision = body.baseRevisionId;
        record.requestId = body.clientRequestId;
      }
      record.at = Date.now();
      observed.set(req, record);
      if (record.group) record.group.push(record);
      if (builds.length > admitted || keeps.length > admitted) fail('DUPLICATE_MUTATION');
    } catch { fail('UNVERIFIED_STUDIO_REQUEST'); }
  };
  const response = res => {
    const record = observed.get(res.request());
    if (!record) return;
    const task = (async () => {
      requireThat(res.ok() && !res.fromServiceWorker(), 'UNCERTAIN_STUDIO_RESPONSE');
      if (record.type === 'build' || record.type === 'job') {
        const value = await res.json();
        requireThat(identifier(value.jobId) && value.adapter === 'metered-api' &&
          ['queued','building','testing','ready'].includes(value.status), 'UNVERIFIED_METERED_JOB');
        if (record.type === 'build') {
          requireThat(value.status !== 'ready', 'INITIAL_JOB_PROGRESS_MISSING');
          record.id = value.jobId;
        }
        requireThat(record.id === value.jobId, 'SUBSTITUTED_JOB');
        if (value.status === 'ready') {
          const prior = readyJobs.get(value.jobId);
          requireThat(identifier(value.revisionId) && Number.isInteger(value.attempts) && value.attempts >= 1 &&
            value.attempts <= 3 && (!prior || (prior.revision === value.revisionId && prior.attempt === value.attempts - 1)),
            'UNVERIFIED_FINAL_WORKER_ATTEMPT');
          readyJobs.set(value.jobId, {revision:value.revisionId, attempt:value.attempts - 1});
        }
      }
      if (includeRepair && (record.type === 'preview' || record.type === 'revision')) {
        const value = await res.json();
        requireThat(identifier(value.projectId), 'PROJECT_IDENTITY_MISSING');
        record.project = value.projectId;
        if (record.type === 'preview') requireThat(value.artifactId === record.id &&
          value.adapter === 'metered-api', 'UNVERIFIED_PREVIEW');
        else { requireThat(value.id === record.id, 'SUBSTITUTED_REVISION'); record.parent = value.parentId; }
      }
      record.ok = true;
    })().catch(() => fail('UNCERTAIN_STUDIO_RESPONSE'));
    responseWaits.add(task); void task.finally(() => responseWaits.delete(task));
  };
  const failed = req => { if (observed.has(req)) fail('UNCERTAIN_STUDIO_REQUEST'); };
  async function gameplay(revision) {
    const host = page.locator('#studioRemoteHost iframe');
    if (await host.count() !== 1 || !(await host.isVisible()) ||
        (await host.getAttribute('sandbox')) !== 'allow-scripts') return false;
    const frame = await (await host.elementHandle())?.contentFrame();
    if (!frame || new URL(frame.url()).origin !== preview) return false;
    if (!await page.evaluate(({binding, revision}) => window[binding + 'revision']?.(revision),
                             {binding, revision})) return false;
    return frame.evaluate(binding => {
      const canvas = document.querySelector('canvas#game');
      return !!canvas && Number(canvas.dataset.frames) > 1 && Number(canvas.dataset.inputs) > 0 &&
        window[binding + 'scored']?.() === true;
    }, binding);
  }
  try {
    const fresh = await state();
    requireThat(fresh.fresh && identifier(fresh.session) && fresh.child.length === 0 && !fresh.ready,
      'OPEN_A_FRESH_SYNTHETIC_IDEA');
    await page.exposeBinding(binding, (source, event) => {
      if (active && source.frame === page.mainFrame() && new URL(source.frame.url()).origin === app) {
        if (actions.length > 30) fail('OBSERVATION_LIMIT');
        else actions.push(event);
      }
    });
    await page.addInitScript(installScoreWitness, {binding, preview});
    await page.addInitScript(installListener, {binding, origin:app});
    await page.evaluate(installListener, {binding, origin:app});
    page.on('request', request); page.on('response', response); page.on('requestfailed', failed);
    progress('armed');
    let turns = 0, previous = fresh;
    let buildClick, savedTurns;
    while (!buildClick) {
      const action = await next(['talk','build'], 'WAITING_FOR_EXPLICIT_TURN_OR_BUILD');
      requireThat(action.session === fresh.session && action.document === fresh.document, 'STUDIO_SESSION_CHANGED');
      if (action.action === 'build') {
        requireThat(turns >= 2 && previous.ready && action.ready, 'BUILD_BEFORE_GROUNDED_READINESS');
        buildClick = action;
        savedTurns = await contentWitness([...previous.child,...previous.helper]);
        requireThat(!!savedTurns, 'SAVED_TURNS_MISSING');
        break;
      }
      requireThat(action.draftPresent && turns < 24, 'AUTHORED_TURN_REQUIRED');
      ++turns;
      previous = await wait(async () => {
        const s = await state();
        requireThat(s.session === fresh.session && !builds.length, 'PREMATURE_BUILD_OR_OWNER_CHANGE');
        return coach.length === turns && coach.every(row => row.ok) && coach[turns - 1].at >= action.at && s.connected &&
          s.child.length > previous.child.length && s.helper.length > previous.helper.length && s;
      }, 'CONNECTED_COACH_REPLY_MISSING');
      progress(previous.ready && turns >= 2 ? 'ready-for-explicit-build' : 'connected-reply');
    }
    let first, lastReopen, project;
    const revisions = [];
    for (let index = 0; index < (includeRepair ? 2 : 1); index++) {
      const repair = index === 1, prefix = repair ? 'repair-' : '';
      const expectedDocument = repair ? lastReopen.document : fresh.document;
      if (repair) {
        progress('request-explicit-repair');
        buildClick = await next(['build'], 'EXPLICIT_REPAIR_BUILD_REQUIRED');
        requireThat(buildClick.session === fresh.session && buildClick.document === expectedDocument &&
          buildClick.draftPresent && buildClick.ready, 'AUTHORED_REPAIR_REQUEST_REQUIRED');
      }
      const currentJob = await wait(() => {
        const build = builds[index];
        return build?.ok && build.at >= buildClick.at && readyJobs.has(build.id) && build;
      }, 'METERED_BUILD_NOT_READY');
      const {revision} = readyJobs.get(currentJob.id);
      if (includeRepair) {
        requireThat(currentJob.baseRevision === (repair ? revisions[0] : null), 'REPAIR_BASE_CHANGED');
        if (repair) requireThat(currentJob.id !== first.id && currentJob.requestId !== first.requestId &&
          revision !== revisions[0], 'REPAIR_REUSED_ORIGINAL_WORK');
      }
      if (!repair) first = currentJob;
      revisions.push(revision);
      requireThat(coach.length === turns, 'UNATTRIBUTED_COACH_TURN');
      progress(prefix + 'ready-to-play');
      const play = await next(['play'], 'PLAY_ACTION_MISSING');
      requireThat(play.session === fresh.session && play.document === expectedDocument, 'PLAY_SESSION_CHANGED');
      await wait(async () => {
        const preview = previews.find(x => x.ok && x.id === revision);
        if (preview && await gameplay(revision)) {
          if (includeRepair) {
            if (repair) requireThat(preview.project === project, 'REPAIR_PROJECT_CHANGED');
            else project = preview.project;
          }
          return true;
        }
        requireThat(!actions.some(a => a.action === 'keep'), 'KEEP_BEFORE_SCORED_PLAY');
        return false;
      }, 'SCORED_GAMEPLAY_MISSING');
      progress(prefix + 'played');
      const keep = await next(['keep'], 'KEEP_ACTION_MISSING');
      requireThat(keep.session === fresh.session && keep.document === expectedDocument, 'KEEP_SESSION_CHANGED');
      await wait(() => keeps.length === index + 1 && keeps[index].ok && keeps[index].id === revision &&
        keeps[index].at >= keep.at, 'KEEP_NOT_CONFIRMED');
      progress(prefix + 'kept');
      const home = await next(['home'], 'HOME_ACTION_MISSING');
      requireThat(home.document === expectedDocument, 'HOME_DOCUMENT_CHANGED');
      await wait(async () => await page.locator('#page-studio-library').isVisible(), 'SHELF_MISSING');
      progress(prefix + 'reload-shelf');
      await wait(async () => {
        try {
          return await page.evaluate(first => performance.timeOrigin !== first &&
            performance.getEntriesByType('navigation')[0]?.type === 'reload' &&
            !!window.document.querySelector('#page-studio-library')?.getClientRects().length, expectedDocument);
        } catch (error) {
          if (String(error.message).includes('Execution context was destroyed')) return false;
          throw error;
        }
      }, 'FRESH_SHELF_RELOAD_MISSING');
      const count = previews.length;
      progress(prefix + 'reopen-saved-card');
      lastReopen = await next(['reopen'], 'REOPEN_MISSING');
      requireThat(lastReopen.document !== expectedDocument && lastReopen.session === fresh.session, 'WRONG_SAVED_CARD');
      await wait(async () => {
        const s = await state();
        const flags = [s.session === fresh.session, previous.child.every(id => s.child.includes(id)),
          previous.helper.every(id => s.helper.includes(id)), previews.slice(count).some(p => p.ok &&
            p.id === revision && p.at >= lastReopen.at), await gameplay(revision)];
        if (!flags.every(Boolean)) return false;
        requireThat(await contentWitness([...previous.child,...previous.helper]) === savedTurns, 'SAVED_TURNS_CHANGED');
        return true;
      }, 'KEPT_GAME_OR_CONVERSATION_DID_NOT_REOPEN');
      if (includeRepair && !repair) admitted = 2;
    }
    if (includeRepair) {
      const count = previews.length, since = Date.now();
      progress('compare-original-version');
      await wait(async () => {
        const successor = ancestry.find(row => row.ok && row.at >= since && row.id === revisions[1]);
        if (!successor) return false;
        requireThat(successor.parent === revisions[0] && successor.project === project, 'REPAIR_PARENT_CHANGED');
        return previews.slice(count).some(p => p.ok && p.id === revisions[0] && p.project === project) &&
          (await state()).session === fresh.session && await gameplay(revisions[0]);
      }, 'ORIGINAL_VERSION_NOT_PRESERVED');
    }
    await Promise.all([...responseWaits]);
    requireThat(!failure && readyJobs.size === admitted && builds.length === admitted && keeps.length === admitted &&
      coach.length === turns && previews.every(p => revisions.includes(p.id) && p.ok &&
      (!includeRepair || p.project === project)), 'JOURNEY_CHANGED');
    return {steps:includeRepair ? [...REPAIR_STEPS] : [...STEPS], turns, workerJob:first.id, workerAttempt:readyJobs.get(first.id).attempt,
      ...(includeRepair ? {repairJob:builds[1].id, repairWorkerAttempt:readyJobs.get(builds[1].id).attempt, repairStartedAt:buildClick.at} : {}), startedAt:start, finishedAt:Date.now()};
  } finally {
    active = false;
    page.off('request', request); page.off('response', response); page.off('requestfailed', failed);
    await page.evaluate(name => window[name + 'stop']?.(), binding).catch(() => {});
  }
}
module.exports = {APP, PREVIEW, STEPS, REPAIR_STEPS, sha, observe};
