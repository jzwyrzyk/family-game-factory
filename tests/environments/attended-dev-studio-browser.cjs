const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const {start} = require('../browser-server.cjs');
const {hopper} = require('../../server/testing/generated-fixtures.ts');
const {renderGenerated} = require('../../server/sandbox/preview.cjs');
// Leave the controlled scoring round open even if keyboard repeat spans several simulation ticks.
const scoredSource = hopper.source.replace('s.hops>=3','s.hops>=30');
assert.notEqual(scoredSource, hopper.source);
const compile = source => require('esbuild').transformSync(source, {format:'iife',globalName:'GameModule'}).code;
const compiled = compile(scoredSource);
const repaired = compile(scoredSource.replace('score:s.hops','score:2*s.hops'));
const {navigate, exploreWelcome, sendChildMessage} = require('../studio-entry.cjs');
const {observe, STEPS, REPAIR_STEPS, sha} = require('./attended-dev-studio.cjs');

const evidence = {action:'Tap to jump.', consequence:'Falling returns my fox to the cloud.',
  experience:'I want it to feel playful and brave.', world:'A pink sky and soft cartoon clouds.',
  goal:'Bring five stars to the house.', visualStyle:'soft cartoon clouds', mood:'playful and brave'};
const messages = ['I want a fox to bring stars home.', Object.values(evidence).join(' ')];
async function fixture(page, app, preview, variant) {
  let turns = 0, kept = false, admissions = 0;
  await page.route('**/factory-config.json', r => r.fulfill({json:{version:1,mode:'remote',apiBaseUrl:app,previewOrigin:preview}}));
  await page.route(app + '/v1/**', async r => {
    const path = new URL(r.request().url()).pathname;
    let value;
    if (path === '/v1/sessions/status') value = {connected:true,trusted:true,expiresAt:Date.now()+60000};
    if (path === '/v1/coach') {
      const ready = ++turns === 2;
      value = {mode:'model',reply:{move:ready?'listen':'clarify',text:'I heard your idea.',
        question:ready?null:'What happens when the fox jumps?',suggestions:[],proposedChange:null,
        planSuggestions:[],childDecisions:[],evidenceIds:[],creationReadiness:{ready,
          evidence:ready?evidence:Object.fromEntries(Object.keys(evidence).map(k=>[k,''])),
          unresolved:ready?[]:['What happens when your fox jumps?']}}};
    }
    if (path === '/v1/jobs') {
      const base = r.request().postDataJSON().baseRevisionId;
      assert.equal(base, admissions === 0 ? null : 'synthetic-revision');
      value = {jobId:'synthetic-job' + (admissions++ ? '-repair' : ''),status:'queued',
        adapter:variant==='mock'?'mock':'metered-api'};
    }
    if (path.startsWith('/v1/jobs/')) value = {jobId:path.split('/').at(-1),status:'ready',
      attempts:path.endsWith('-repair')?3:1,revisionId:path.endsWith('-repair')?'synthetic-repair':'synthetic-revision',adapter:'metered-api'};
    if (path.endsWith('/preview')) {
      const revision = path.split('/')[3];
      value = {artifactId:revision,url:preview+'/'+revision, revisionId:revision,projectId:'synthetic-project',
        expiresAt:Date.now()+60000,kind:'generated-module-v1',adapter:'metered-api'};
    }
    if (path === '/v1/revisions/synthetic-repair') value = {id:'synthetic-repair',projectId:'synthetic-project',
      parentId:variant==='wrong-parent'?'foreign-revision':'synthetic-revision'};
    if (path.endsWith('/keep')) {kept=true;value={ok:true};}
    await r.fulfill({status:value?200:404,json:value||{errorCode:'NOT_FOUND'}});
  });
  await page.route(preview+'/**', async r=>{
    const channel = new URL(r.request().url()).searchParams.get('channel');
    const revision = new URL(r.request().url()).pathname.slice(1);
    const rendered = renderGenerated({...hopper, compiled:{code:revision === 'synthetic-repair' ? repaired : compiled}},
      revision,channel);
    await r.fulfill({contentType:'text/html',body:rendered.html});
  });
  return () => kept;
}
async function exercise(browser, server, variant) {
  const context = await browser.newContext({viewport:{width:1360,height:900},serviceWorkers:'block'});
  const page = await context.newPage();
  const app='http://127.0.0.1:'+server.address().port, preview='https://studio-preview.test';
  const kept = await fixture(page,app,preview,variant);
  let result;
  try {
    await page.goto(app+'/arcade/?studio=1');
    await page.waitForFunction(()=>window.FG?.studio);await exploreWelcome(page);
    await navigate(page,'#studioNavCreate');
    const profile = await page.evaluate(()=>FG.store.current().id);
    const observed = new Set();
    const notify = stage => { observed.add(stage); };
    const repair = ['repair','wrong-parent'].includes(variant);
    result = observe(page,{app,preview,profileSha256:sha(profile),includeRepair:repair,timeoutMs:repair ? 45000 : 35000,progress:notify})
      .then(report=>({report}),error=>({error}));
    async function stage(name) {
      for(let i=0;i<200;i++) {
        if(observed.has(name)) return;
        const done=await Promise.race([result,new Promise(r=>setTimeout(()=>r(null),50))]);
        if(done) throw done.error || new Error('UNEXPECTED_EARLY_RECEIPT');
      }
      throw new Error('CONTROLLED_OPERATOR_DID_NOT_REACH_'+name);
    }
    await stage('armed');
    await sendChildMessage(page,messages[0]);await stage('connected-reply');
    await sendChildMessage(page,messages[1]);await stage('ready-for-explicit-build');
    if (variant==='untrusted') {
      await page.locator('#studioSend').evaluate(b=>b.click());
      await page.waitForSelector('#studioBuildHandoffPlay');
      await page.click('#studioBuildHandoffPlay');
      assert.ok((await result).error);return;
    }
    await page.click('#studioSend');
    if (variant==='mock') { assert.ok((await result).error); return; }
    await stage('ready-to-play');
    await page.click('#studioBuildHandoffPlay');
    const play = async () => {
      await page.locator('#studioRemoteHost iframe:not([inert])').waitFor();
      const f=page.frameLocator('#studioRemoteHost iframe');
      await f.locator('#start').press('Enter');
      await f.locator('#game[data-frames]').waitFor({timeout:5000});
      if (variant === 'wrong-frame') {
        await f.locator('#game').evaluate(() => {
          parent.postMessage({type:'factory-preview',event:'ready',artifactId:'foreign-revision',
            channel:new URL(location.href).searchParams.get('channel')}, '*');
        });
      }
      // Exercise the scoring control or the non-scoring movement control.
      await f.locator(variant === 'no-score' ? '[data-control=right]' : '[data-control=action]').press('Enter');
      await f.locator('#game[data-changed]:not([data-changed="1"])').waitFor();
    };
    await play();
    if (['wrong-frame','no-score'].includes(variant)) {
      await page.click('#studioKeep');
      const done = await result;
      assert.match(done.error?.message || '', /KEEP_BEFORE_SCORED_PLAY/);
      return;
    }
    await stage('played');
    await page.click('#studioKeep');await stage('kept');assert.ok(kept());
    await page.click('#studioHome');await stage('reload-shelf');
    await page.reload();await stage('reopen-saved-card');
    await page.locator('.studio-saved-open').first().click();
    await page.frameLocator('#studioRemoteHost iframe').locator('#start').waitFor();
    if(variant==='changed') {
      await page.locator('#studioMessages').evaluate(el => {
        const saved=JSON.parse(el.dataset.signature);
        saved[0][1] = 'Different synthetic message with the same retained ID';
        el.dataset.signature=JSON.stringify(saved);
      });
    }
    if (variant === 'reordered') {
      await page.locator('#studioMessages').evaluate(box => {
        const [first, second] = box.querySelectorAll('.studio-message[data-message]');
        first.before(second);
      });
    }
    if (variant === 'display-changed') {
      await page.locator('#studioMessages .studio-message[data-message] > p').first()
        .evaluate(p => { p.textContent = 'A different idea appears in the reopened conversation.'; });
    }
    if (variant === 'author-changed') {
      await page.locator('#studioMessages .studio-message.child').first()
        .evaluate(message => message.setAttribute('aria-label', 'jems'));
    }
    await play();
    if (['changed', 'reordered', 'display-changed', 'author-changed'].includes(variant)) {
      const {error} = await result;
      assert.ok(error, 'Observer accepted a changed saved conversation: ' + variant);
      assert.match(error.message, /SAVED_TURNS_CHANGED/);
      return;
    }
    if (repair) {
      await stage('request-explicit-repair');
      await page.click('#studioChange');
      await page.fill('#studioPrompt','Change my fox game so each jump counts more.');
      await page.click('#studioSend');
      await stage('repair-ready-to-play');
      await page.click('#studioBuildHandoffPlay');
      await play();await stage('repair-played');
      await page.click('#studioKeep');await stage('repair-kept');
      await page.click('#studioHome');await stage('repair-reload-shelf');
      await page.reload();await stage('repair-reopen-saved-card');
      await page.locator('.studio-saved-open').first().click();
      await play();await stage('compare-original-version');
      await page.click('#studioMore summary');
      await page.click('#studioCompare');
      await page.getByRole('button',{name:'Compare previous'}).click();
      if (variant === 'wrong-parent') {
        const done = await result;
        assert.match(done.error?.message || '', /REPAIR_PARENT_CHANGED/);
        return;
      }
      await play();
      const done = await result;
      if (done.error) throw done.error;
      assert.deepEqual(done.report.steps, REPAIR_STEPS);
      assert.equal(done.report.workerJob,'synthetic-job');
      assert.equal(done.report.repairJob,'synthetic-job-repair');
      assert.equal(done.report.workerAttempt,0);assert.equal(done.report.repairWorkerAttempt,2);
      return;
    }
    const done=await result;if(done.error)throw done.error;
    assert.deepEqual(done.report.steps,STEPS);assert.equal(done.report.turns,2);
    assert.deepEqual(Object.keys(done.report).sort(),['finishedAt','startedAt','steps','turns','workerAttempt','workerJob']);
  } finally { await context.close(); if(result) await result; }
}
async function main() {
  const server = start();
  try {
    const browser = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_PATH || undefined});
    try {
      for (const variant of ['pass', 'mock', 'untrusted', 'changed', 'reordered', 'display-changed', 'author-changed','wrong-frame','no-score','repair','wrong-parent']) {
        await exercise(browser, server, variant);
        console.log('Controlled Studio observation:', variant);
      }
    } finally {
      await browser.close();
    }
  } finally {
    await new Promise(resolve => server.close(resolve));
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
