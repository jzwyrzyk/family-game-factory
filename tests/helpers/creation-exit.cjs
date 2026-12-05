/* Actual scene exits with synthetic local work. Held reads preserve their real
 * IndexedDB transaction; only delivery to the application is delayed. */
const assert = require('node:assert/strict');
const {navigate, exploreWelcome} = require('../studio-entry.cjs');

async function holdNextSceneRead(page, name) {
  await page.evaluate(name => {
    const get = IDBObjectStore.prototype.get;
    IDBObjectStore.prototype.get = function(key, ...rest) {
      if (this.name === 'records' && typeof key === 'string' && key.endsWith('"creation-control","migration"]')) {
        IDBObjectStore.prototype.get = get;
        const transaction = this.transaction;
        transaction.addEventListener('complete', event => {
          event.stopImmediatePropagation();
          window[name] = () => { delete window[name]; transaction.oncomplete(event); };
        }, {once: true});
      }
      return get.call(this, key, ...rest);
    };
  }, name);
}

async function waitForHeldRead(page, name) {
  await page.waitForFunction(name => typeof window[name] === 'function', name);
}

async function holdNextVersionAcknowledgment(page) {
  await page.evaluate(() => {
    const put = IDBObjectStore.prototype.put;
    IDBObjectStore.prototype.put = function(value, ...rest) {
      if (this.name === 'records' && value?.collection === 'creation-revisions') {
        IDBObjectStore.prototype.put = put;
        const transaction = this.transaction, complete = transaction.oncomplete;
        transaction.oncomplete = event => {
          window.releaseVersionAcknowledgment = () => {
            delete window.releaseVersionAcknowledgment;
            complete.call(transaction, event);
          };
        };
      }
      return put.call(this, value, ...rest);
    };
  });
}

async function editTitle(page, text) {
  await page.locator('#creationTitle').fill(text);
  await page.locator('#creationTitle').press('Tab');
  await page.waitForFunction(text => FG.creation.scene()?.title === text && !document.getElementById('page-creation').hasAttribute('aria-busy'), text);
  return page.evaluate(() => FG.creation.scene());
}

async function reopenScene(page, id) {
  await navigate(page, '#studioNavScenes');
  await page.waitForFunction(() => document.activeElement?.matches('#creationHeading, #creationIntroduction h2'));
  if (await page.locator('#creationIntroSkip').isVisible()) await page.locator('#creationIntroSkip').click();
  await page.locator(`[data-scene="${id}"]`).click();
  await page.locator('#creationWorkspace').waitFor({state: 'visible'});
}

async function timedLeave(page, selector, releaseName, accept) {
  const decision = page.waitForEvent('dialog', {timeout: 12000});
  void decision.catch(() => {});
  await page.locator(selector).click();
  await waitForHeldRead(page, releaseName);
  await page.clock.fastForward(8100);
  const dialog = await decision;
  assert.match(dialog.message(), /still saving|could not be saved/);
  assert.match(dialog.message(), /saved draft/);
  await (accept ? dialog.accept() : dialog.dismiss());
  await page.waitForFunction(() => !document.getElementById('page-creation').hasAttribute('aria-busy'));
}

async function runCreationExitChecks(browser, base, fixture) {
  for (const [layout, viewport] of [['desktop', {width: 1360, height: 1000}], ['phone', {width: 390, height: 844}]]) {
    const context = await browser.newContext({viewport, reducedMotion: 'reduce', hasTouch: layout === 'phone'});
    const page = await context.newPage(), errors = [], posts = [];
    page.setDefaultTimeout(20000);
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => { if (request.method() === 'POST') posts.push(request.url()); });
    try {
      await page.goto(base);
      await page.waitForFunction(() => window.FG?.creation && window.FG?.studio);
      await exploreWelcome(page);
      await page.addScriptTag({content: fixture});
      const source = await page.evaluate(() => {
        const store = new sceneFixture.CreationStore(localStorage), owner = FG.store.current().id;
        const project = store.create(owner, sceneFixture.createStarterProject('dragon', 'Scene exit fixture'));
        FG.store.changeProfile({rate: 1}); FG.store.current().mathWindow = [Date.now()]; FG.store.save();
        return {id: project.id, owner, keptId: project.keptId};
      });
      await page.evaluate(() => FG.creation.prepareIndexedCreation());
      await reopenScene(page, source.id);
      await page.clock.install();

      // Cancel keeps the editor usable. A late save of the previous snapshot
      // must not clear the newer autosave made after the canceled departure.
      await editTitle(page, 'Draft before canceled exit');
      assert.equal(await page.locator('#creationMore').evaluate(menu => menu.open), false);
      assert.equal(await page.getByRole('button', {name: 'My scenes', exact: true}).isVisible(), true);
      await holdNextSceneRead(page, 'releaseCanceledSave');
      await timedLeave(page, '#creationBack', 'releaseCanceledSave', false);
      assert.equal(await page.locator('#creationWorkspace').isVisible(), true);
      const newer = await editTitle(page, 'Newer draft after canceled exit');
      await page.evaluate(() => window.releaseCanceledSave());
      const afterCancel = await page.evaluate(() => FG.creation.captureWorkspace());
      assert.deepEqual(afterCancel.drafts.find(draft => draft.projectId === source.id)?.scene, newer);
      assert.equal(afterCancel.projects.find(project => project.id === source.id).keptId, source.keptId);
      await page.locator('#creationHome').click();
      await page.locator('#page-studio-library').waitFor({state: 'visible'});
      await reopenScene(page, source.id);
      assert.deepEqual(await page.evaluate(() => FG.creation.scene()), newer);

      const shelfDraft = await editTitle(page, 'Draft carried through My scenes');
      await holdNextSceneRead(page, 'releaseShelfSave');
      await timedLeave(page, '#creationBack', 'releaseShelfSave', true);
      await page.waitForFunction(id => document.activeElement?.dataset.scene === id, source.id);
      await page.locator(`[data-scene="${source.id}"]`).click();
      await page.locator('#creationResumeDraft').click();
      await page.waitForFunction(title => FG.creation.scene()?.title === title, shelfDraft.title);
      assert.deepEqual(await page.evaluate(() => FG.creation.scene()), shelfDraft);
      await page.evaluate(() => window.releaseShelfSave());

      // Every save-dependent action shares the bounded wait. After declining
      // an exit, Keep/Copy must not occupy the serial queue forever and strand
      // the My Games action clicked immediately afterward.
      for (const action of ['Keep', 'Copy']) {
        const queued = await editTitle(page, `Draft before timed-out ${action}`);
        await holdNextSceneRead(page, 'releaseQueuedSave');
        await timedLeave(page, '#creationHome', 'releaseQueuedSave', false);
        const beforeAction = await page.evaluate(() => FG.creation.captureWorkspace());
        if (action === 'Copy') await page.locator('#creationMore > summary').click();
        await page.locator(action === 'Keep' ? '#creationKeep' : '#creationCopy').click();
        if (action === 'Copy') await page.locator('#creationMore > summary').click();
        await page.locator('#creationHome').click();
        await page.clock.fastForward(8100);
        await page.waitForFunction(() => document.getElementById('creationStatus').textContent.includes('Saving is taking longer than usual.'));
        if (action === 'Keep') {
          // The original save succeeds while this scene still owns the view.
          // Its timed-out Keep continuation must already have been abandoned.
          await page.evaluate(() => window.releaseQueuedSave());
          await page.locator('#page-studio-library').waitFor({state: 'visible'});
          await reopenScene(page, source.id);
          assert.equal(await page.locator('#creationRecovery').isVisible(), false);
        } else {
          const decision = page.waitForEvent('dialog', {timeout: 12000});
          void decision.catch(() => {});
          await page.clock.fastForward(8100);
          const dialog = await decision;
          assert.match(dialog.message(), /saved draft/);
          await dialog.accept();
          await page.locator('#page-studio-library').waitFor({state: 'visible'});
          await reopenScene(page, source.id);
          await page.locator('#creationRecovery').waitFor({state: 'visible'});
          await page.locator('#creationResumeDraft').click();
          await page.waitForFunction(text => FG.creation.scene()?.title === text, queued.title);
          await page.evaluate(() => window.releaseQueuedSave());
        }
        const afterAction = await page.evaluate(() => FG.creation.captureWorkspace());
        assert.equal(afterAction.projects.length, beforeAction.projects.length, `${action} cannot create a copy after its wait expired`);
        assert.equal(afterAction.projects.find(project => project.id === source.id).keptId, beforeAction.projects.find(project => project.id === source.id).keptId,
          `${action} cannot choose Keep after its wait expired`);
        assert.deepEqual(await page.evaluate(() => FG.creation.scene()), queued);
      }

      // Accepting a timed-out exit leaves the proven draft recoverable. Reentry
      // must not await the abandoned view's pending version a second time.
      const pending = await editTitle(page, 'Draft carried through My Games');
      await holdNextSceneRead(page, 'releaseDepartedSave');
      await timedLeave(page, '#creationHome', 'releaseDepartedSave', true);
      await page.locator('#page-studio-library').waitFor({state: 'visible'});
      await reopenScene(page, source.id);
      await page.locator('#creationRecovery').waitFor({state: 'visible'});
      await page.locator('#creationResumeDraft').click();
      await page.waitForFunction(text => FG.creation.scene()?.title === text, pending.title);
      const resumed = await editTitle(page, 'Newer draft after returning');
      await page.evaluate(() => window.releaseDepartedSave());
      const afterReturn = await page.evaluate(() => FG.creation.captureWorkspace());
      assert.deepEqual(afterReturn.drafts.find(draft => draft.projectId === source.id)?.scene, resumed);
      assert.equal(afterReturn.projects.find(project => project.id === source.id).owner, source.owner);
      assert.equal(afterReturn.projects.find(project => project.id === source.id).keptId, source.keptId);
      assert.equal(await page.locator('#creationWorkspace').isVisible(), true);

      // A second stalled read cannot turn reconciliation into another trap.
      // The timeout ends its pending state and permits an explicit retry; a
      // late result cannot open a confirmation or navigate the newer view.
      await holdNextSceneRead(page, 'releaseUncheckedSave');
      await page.locator('#creationHome').click();
      await waitForHeldRead(page, 'releaseUncheckedSave');
      await holdNextSceneRead(page, 'releaseReconciliation');
      await page.clock.fastForward(8100);
      await waitForHeldRead(page, 'releaseReconciliation');
      await page.clock.fastForward(4100);
      await page.waitForFunction(() => !document.getElementById('page-creation').hasAttribute('aria-busy'));
      assert.match(await page.locator('#creationStatus').innerText(), /could not check your saved draft/i);
      assert.deepEqual(await page.evaluate(() => FG.creation.scene()), resumed);
      await page.screenshot({path: `test-results/creation-exit-retry-${layout}.png`, fullPage: false});
      await timedLeave(page, '#creationHome', 'releaseUncheckedSave', true);
      await page.locator('#page-studio-library').waitFor({state: 'visible'});
      const focus = await page.evaluate(() => document.activeElement.id), location = page.url();
      await page.evaluate(() => { window.releaseReconciliation(); window.releaseUncheckedSave(); });
      await page.evaluate(() => FG.creation.captureWorkspace());
      assert.equal(await page.locator('#page-studio-library').isVisible(), true);
      assert.equal(await page.evaluate(() => document.activeElement.id), focus);
      assert.equal(page.url(), location);
      await reopenScene(page, source.id);
      await page.locator('#creationRecovery').waitFor({state: 'visible'});
      await page.locator('#creationResumeDraft').click();
      await page.waitForFunction(text => FG.creation.scene()?.title === text && !document.getElementById('page-creation').hasAttribute('aria-busy'), resumed.title);
      assert.deepEqual(await page.evaluate(() => FG.creation.scene()), resumed);

      // A later navigation guard can still refuse a departure after the child
      // accepted the draft choice. The saved-copy marker must not dispose the
      // editor unless the actual page transition occurs.
      const refused = await editTitle(page, 'Draft before a refused destination');
      await holdNextSceneRead(page, 'releaseRefusedSave');
      await page.evaluate(() => addEventListener('factory-before-navigation', event => event.preventDefault(), {once: true}));
      const refusedUrl = page.url(), leaveDecision = page.waitForEvent('dialog', {timeout: 12000});
      void leaveDecision.catch(() => {});
      await page.goBack();
      await waitForHeldRead(page, 'releaseRefusedSave');
      await page.clock.fastForward(8100);
      await (await leaveDecision).accept();
      await page.waitForFunction(url => location.href === url && history.state?.jemsPage?.page === 'page-creation', refusedUrl);
      assert.equal(await page.locator('#creationWorkspace').isVisible(), true);
      assert.deepEqual(await page.evaluate(() => FG.creation.scene()), refused);
      const afterRefusal = await editTitle(page, 'Editable after the destination refused');
      await page.evaluate(() => window.releaseRefusedSave());
      const refusedCopy = await page.evaluate(() => FG.creation.captureWorkspace());
      assert.deepEqual(refusedCopy.drafts.find(draft => draft.projectId === source.id)?.scene, afterRefusal);

      // A committed version with a withheld acknowledgment is an unknown
      // outcome, not a failure to replay. Browser Back verifies that exact
      // version, then leaves without another save or an implicit Keep.
      const committed = await editTitle(page, 'Saved version with delayed acknowledgment');
      const beforeCommit = await page.evaluate(() => FG.creation.captureWorkspace());
      await holdNextVersionAcknowledgment(page);
      await page.waitForFunction(() => history.state?.jemsPage?.page === 'page-creation');
      await page.goBack();
      await waitForHeldRead(page, 'releaseVersionAcknowledgment');
      await page.clock.fastForward(8100);
      await page.locator('#page-studio-library').waitFor({state: 'visible'});
      const homeFocus = await page.evaluate(() => document.activeElement.id), homeUrl = page.url();
      await page.evaluate(() => window.releaseVersionAcknowledgment());
      await page.clock.runFor(1);
      const afterCommit = await page.evaluate(() => FG.creation.captureWorkspace());
      assert.equal(afterCommit.revisions.length, beforeCommit.revisions.length + 1, 'reconciliation never duplicates the version');
      assert.equal(afterCommit.projects.find(project => project.id === source.id).keptId, source.keptId);
      assert.equal(await page.locator('#page-studio-library').isVisible(), true);
      assert.equal(await page.evaluate(() => document.activeElement.id), homeFocus);
      assert.equal(page.url(), homeUrl);
      await page.goForward();
      await page.locator(`[data-scene="${source.id}"]`).click();
      await page.locator('#creationWorkspace').waitFor({state: 'visible'});
      assert.equal(await page.locator('#creationRecovery').isVisible(), false);
      assert.deepEqual(await page.evaluate(() => FG.creation.scene()), committed);
      assert.deepEqual(errors, []); assert.deepEqual(posts, []);
      console.log(`PASS ${layout}: bounded scene exit, canceled exit with newer draft, exact reentry, bounded failed reconciliation, Back/Forward with delayed acknowledgment, late settlement without navigation or implicit Keep`);
    } catch (error) {
      await page.screenshot({path: `test-results/creation-exit-${layout}-failure.png`, fullPage: false}).catch(() => {});
      throw error;
    } finally { await context.close(); }
  }
}

module.exports = {runCreationExitChecks};
