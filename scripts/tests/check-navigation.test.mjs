import test from 'node:test';
import assert from 'node:assert/strict';
import {validateInventory} from '../check-navigation.mjs';

const sourceSha = '1234567890abcdef1234567890abcdef12345678';
const record = (key, source, extra = {}) => ({
  key, label: key, kind: 'state', source,
  entry: 'Open from the parent task.', primaryAction: 'Choose an item.',
  exit: 'Return to the parent task.', leavePolicy: 'Retain the owner-scoped draft.',
  evidence: ['Source observation at the reviewed SHA.'], status: 'source-reviewed', issues: [],
  ...extra,
});

function fixture() {
  return {
    discovered: {
      pages: [{id: 'page-home', source: 'index.html'}, {id: 'studioNotifications', source: 'src/notifications.ts'}],
      reviewActions: ['home', 'notifications', 'creative:picker', 'creative-picker', 'learn:save-failure'],
      betaDocuments: ['server/beta/web/transfer.html'],
      betaRoutes: ['/', '/recovery'],
      sources: ['index.html', 'src/notifications.ts', 'src/art.ts', 'src/learning.ts', 'server/beta/web/transfer.html', 'server/beta/pages.ts'],
    },
    inventory: {version: 1, sourceSha, records: [
      record('page:page-home', 'index.html', {kind: 'page', reviewActions: ['home']}),
      record('page:studioNotifications', 'src/notifications.ts', {kind: 'page', reviewActions: ['notifications']}),
      record('state:scene-picker', 'src/art.ts', {reviewActions: ['creative:picker']}),
      record('state:library-picker', 'src/art.ts', {reviewActions: ['creative-picker']}),
      record('state:save-failure', 'src/learning.ts', {reviewActions: ['learn:save-failure']}),
      record('beta:transfer', 'server/beta/web/transfer.html', {kind: 'beta'}),
      record('beta:welcome', 'server/beta/pages.ts', {kind: 'beta', betaRoutes: ['/']}),
      record('beta:recovery', 'server/beta/pages.ts', {kind: 'beta', betaRoutes: ['/recovery']}),
    ]},
  };
}

const hasError = (result, code) => result.errors.some(error => error.code === code);

test('complete declarations are coverage, not a functionality or release pass', () => {
  const {inventory, discovered} = fixture();
  const result = validateInventory(inventory, discovered);
  assert.equal(result.ok, true);
  assert.equal(result.coverageComplete, true);
  assert.equal(result.summary.pages.covered, 2);
  assert.equal(result.summary.reviewActions.covered, 5);
  assert.equal(result.summary.betaDocuments.covered, 1);
  assert.equal(result.summary.betaRoutes.covered, 2);
  assert.equal(result.summary.statuses['live-checked'], 0);
  assert.match(result.limitation, /does not execute navigation/);
});

test('a newly discovered page cannot inherit coverage from an existing page or review action', () => {
  const {inventory, discovered} = fixture();
  discovered.pages.push({id: 'page-new-editor', source: 'src/art.ts'});
  const result = validateInventory(inventory, discovered);
  assert.equal(result.ok, false);
  assert.ok(hasError(result, 'MISSING_PAGE'));
});

for (const [field, value, code] of [
  ['kind', 'state', 'PAGE_KIND_MISMATCH'],
  ['source', 'src/art.ts', 'PAGE_SOURCE_MISMATCH'],
]) {
  test(`a matching page key with unrelated ${field} does not cover the discovered DOM page`, () => {
    const {inventory, discovered} = fixture();
    inventory.records[0][field] = value;
    const result = validateInventory(inventory, discovered);
    assert.equal(result.ok, false);
    assert.equal(result.summary.pages.covered, 1);
    assert.ok(hasError(result, code));
  });
}

test('a learning recovery action needs its own declared coverage', () => {
  const {inventory, discovered} = fixture();
  inventory.records.find(item => item.key === 'state:save-failure').reviewActions = [];
  assert.ok(hasError(validateInventory(inventory, discovered), 'MISSING_REVIEW_ACTION'));
});

test('similarly named picker states remain distinct review actions', () => {
  const {inventory, discovered} = fixture();
  inventory.records = inventory.records.filter(item => item.key !== 'state:library-picker');
  const result = validateInventory(inventory, discovered);
  assert.ok(result.errors.some(error => error.code === 'MISSING_REVIEW_ACTION'
    && error.message.includes('creative-picker')));
  assert.equal(result.summary.reviewActions.covered, 4);
});

test('a beta HTML file cannot silently fall outside the frontend audit', () => {
  const {inventory, discovered} = fixture();
  discovered.betaDocuments.push('server/beta/web/new-account.html');
  assert.ok(hasError(validateInventory(inventory, discovered), 'MISSING_BETA_DOCUMENT'));
});

test('a generated account page cannot inherit coverage merely because its source file was reviewed', () => {
  const {inventory, discovered} = fixture();
  discovered.betaRoutes.push('/new-account');
  assert.ok(hasError(validateInventory(inventory, discovered), 'MISSING_BETA_ROUTE'));
});

test('a typo or wrong kind cannot satisfy a generated beta route declaration', () => {
  const {inventory, discovered} = fixture();
  inventory.records.find(item => item.key === 'beta:welcome').betaRoutes = ['/welcom'];
  inventory.records.find(item => item.key === 'beta:recovery').kind = 'state';
  const result = validateInventory(inventory, discovered);
  assert.ok(hasError(result, 'UNKNOWN_BETA_ROUTE'));
  assert.ok(hasError(result, 'INVALID_BETA_ROUTE_KIND'));
  assert.ok(hasError(result, 'MISSING_BETA_ROUTE'));
});

test('duplicate record keys are rejected instead of silently overwriting findings', () => {
  const {inventory, discovered} = fixture();
  inventory.records.push({...inventory.records[0], status: 'gap', issues: ['No working exit.']});
  assert.ok(hasError(validateInventory(inventory, discovered), 'DUPLICATE_KEY'));
});

for (const field of ['exit', 'leavePolicy']) {
  test(`a declaration without ${field} cannot be counted as complete`, () => {
    const {inventory, discovered} = fixture();
    inventory.records[0][field] = '   ';
    const result = validateInventory(inventory, discovered);
    assert.equal(result.coverageComplete, false);
    assert.ok(result.errors.some(error => error.code === 'EMPTY_FIELD' && error.message.startsWith(field)));
  });
}

for (const source of ['src/deleted.ts', '../outside.ts', '/tmp/outside.ts']) {
  test(`rejects invalid source ${source}`, () => {
    const {inventory, discovered} = fixture();
    inventory.records[0].source = source;
    assert.ok(hasError(validateInventory(inventory, discovered), 'INVALID_SOURCE'));
  });
}

for (const status of ['source-reviewed', 'live-checked']) {
  test(`an open issue cannot disappear from strict review by relabeling it ${status}`, () => {
    const {inventory, discovered} = fixture();
    Object.assign(inventory.records[0], {status, issues: ['Reopen still loses the saved draft.']});
    const result = validateInventory(inventory, discovered, {strict: true});
    assert.equal(result.ok, false);
    assert.ok(hasError(result, 'UNRESOLVED_REVIEWED_RECORD'));
  });
}

test('even complete strict declarations have no functional or mutation authority', () => {
  const {inventory, discovered} = fixture();
  const result = validateInventory(inventory, discovered, {strict: true});
  assert.equal(result.ok, true);
  assert.equal(result.functionalAcceptanceVerified, false);
  assert.equal(result.authorizesMutation, false);
});

for (const status of ['gap', 'blocked']) {
  test(`${status} is visible in coverage mode and rejected in strict mode`, () => {
    const {inventory, discovered} = fixture();
    Object.assign(inventory.records[0], {status, issues: ['The actual exit still needs repair or verification.']});
    const coverage = validateInventory(inventory, discovered);
    assert.equal(coverage.ok, true);
    assert.equal(coverage.summary.statuses[status], 1);
    assert.equal(coverage.unresolved[0].key, 'page:page-home');
    const strict = validateInventory(inventory, discovered, {strict: true});
    assert.equal(strict.ok, false);
    assert.equal(strict.coverageComplete, true);
    assert.ok(hasError(strict, 'STRICT_UNRESOLVED'));
  });
}

test('reviewed claims need evidence and blocked claims need a reason', () => {
  const {inventory, discovered} = fixture();
  inventory.records[0].evidence = [];
  Object.assign(inventory.records[1], {status: 'blocked', issues: []});
  const result = validateInventory(inventory, discovered);
  assert.ok(hasError(result, 'MISSING_EVIDENCE'));
  assert.ok(hasError(result, 'MISSING_ISSUE'));
});

test('invalid schema and an invented passing status cannot imply acceptance', () => {
  const {inventory, discovered} = fixture();
  inventory.version = 2;
  inventory.sourceSha = 'latest';
  Object.assign(inventory.records[0], {status: 'passed', kind: 'widget', issues: 'none', reviewActions: ['hom']});
  const result = validateInventory(inventory, discovered);
  for (const code of ['INVALID_VERSION', 'INVALID_SOURCE_SHA', 'INVALID_STATUS', 'INVALID_KIND', 'INVALID_ARRAY', 'UNKNOWN_REVIEW_ACTION']) {
    assert.ok(hasError(result, code), code);
  }
});

test('validation does not mutate its source declarations or discovered inventory', () => {
  const data = fixture();
  const before = structuredClone(data);
  validateInventory(data.inventory, data.discovered, {strict: true});
  assert.deepEqual(data, before);
});
