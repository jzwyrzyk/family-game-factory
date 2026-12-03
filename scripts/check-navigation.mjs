import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {parseArgs} from 'node:util';

const kinds = new Set(['page', 'state', 'dialog', 'beta', 'legacy']);
const statuses = ['source-reviewed', 'live-checked', 'gap', 'blocked'];
const textFields = ['key', 'label', 'source', 'entry', 'primaryAction', 'exit', 'leavePolicy'];
const nonempty = value => typeof value === 'string' && value.trim().length > 0;
const stringArray = value => Array.isArray(value) && value.every(nonempty);
const repoPath = value => nonempty(value) && !value.includes('\\') && !value.includes('\0')
  && !path.posix.isAbsolute(value) && path.posix.normalize(value) === value
  && value !== '.' && value !== '..' && !value.startsWith('../');

/**
 * Validate declared coverage, not application behavior. No I/O or mutation.
 * discovered: {pages:[{id,source}], reviewActions:string[], betaDocuments:string[], betaRoutes:string[], sources:string[]}
 * A source file is valid only when discovery has confirmed that it exists inside the repository.
 */
export function validateInventory(inventory, discovered, {strict = false} = {}) {
  const errors = [];
  const add = (code, message, key) => errors.push({code, message, ...(key ? {key} : {})});
  const statusCounts = Object.fromEntries(statuses.map(status => [status, 0]));
  const records = Array.isArray(inventory?.records) ? inventory.records : [];
  const pages = Array.isArray(discovered?.pages) ? discovered.pages : [];
  const reviewActions = new Set(Array.isArray(discovered?.reviewActions) ? discovered.reviewActions : []);
  const betaDocuments = new Set(Array.isArray(discovered?.betaDocuments) ? discovered.betaDocuments : []);
  const betaRoutes = new Set(Array.isArray(discovered?.betaRoutes) ? discovered.betaRoutes : []);
  const sources = new Set(Array.isArray(discovered?.sources) ? discovered.sources : []);
  const keys = new Set();
  const keyedRecords = new Map();
  const coveredPages = new Set();
  const coveredActions = new Set();
  const coveredBetaDocuments = new Set();
  const coveredBetaRoutes = new Set();
  const unresolved = [];

  if (!Array.isArray(discovered?.pages) || !pages.every(page => nonempty(page?.id) && nonempty(page?.source))
      || !stringArray(discovered?.reviewActions) || !stringArray(discovered?.betaDocuments)
      || !stringArray(discovered?.betaRoutes) || !stringArray(discovered?.sources)) {
    add('INVALID_DISCOVERY', 'Discovery must provide pages, reviewActions, betaDocuments, betaRoutes and existing sources.');
  }
  if (!inventory || typeof inventory !== 'object' || Array.isArray(inventory)) {
    add('INVALID_INVENTORY', 'Inventory must be an object.');
  }
  if (inventory?.version !== 1) add('INVALID_VERSION', 'Inventory version must be 1.');
  if (typeof inventory?.sourceSha !== 'string' || !/^[a-f0-9]{40}$/i.test(inventory.sourceSha)) {
    add('INVALID_SOURCE_SHA', 'sourceSha must identify the reviewed source with a full 40-character Git SHA.');
  }
  if (!Array.isArray(inventory?.records) || records.length === 0) {
    add('MISSING_RECORDS', 'Inventory must contain at least one navigation record.');
  }

  for (const [index, record] of records.entries()) {
    if (!record || typeof record !== 'object' || Array.isArray(record)) {
      add('INVALID_RECORD', `Record ${index + 1} must be an object.`);
      continue;
    }
    const key = nonempty(record.key) ? record.key : `record ${index + 1}`;
    for (const field of textFields) {
      if (!nonempty(record[field])) add('EMPTY_FIELD', `${field} must be a nonempty string.`, key);
    }
    if (nonempty(record.key)) {
      if (keys.has(record.key)) add('DUPLICATE_KEY', `Duplicate navigation key: ${record.key}.`, key);
      keys.add(record.key);
      if (!keyedRecords.has(record.key)) keyedRecords.set(record.key, record);
    }
    if (!kinds.has(record.kind)) add('INVALID_KIND', `Unsupported kind: ${String(record.kind)}.`, key);
    if (!repoPath(record.source) || !sources.has(record.source)) {
      add('INVALID_SOURCE', 'source must name an existing repository-relative file inside this repository.', key);
    }
    if (!statuses.includes(record.status)) {
      add('INVALID_STATUS', `Unsupported status: ${String(record.status)}.`, key);
    } else {
      statusCounts[record.status]++;
    }
    for (const field of ['evidence', 'issues']) {
      if (!stringArray(record[field])) add('INVALID_ARRAY', `${field} must be an array of nonempty strings.`, key);
    }
    if (['source-reviewed', 'live-checked'].includes(record.status)
        && (!stringArray(record.evidence) || record.evidence.length === 0)) {
      add('MISSING_EVIDENCE', 'A reviewed status requires at least one evidence reference or observation.', key);
    }
    if (['source-reviewed', 'live-checked'].includes(record.status) && record.issues?.length > 0) {
      add('UNRESOLVED_REVIEWED_RECORD', 'A record with open issues must declare its gap or blocker.', key);
    }
    if (record.status === 'gap' || record.status === 'blocked') {
      unresolved.push({key, status: record.status, issues: stringArray(record.issues) ? [...record.issues] : []});
      if (!stringArray(record.issues) || record.issues.length === 0) {
        add('MISSING_ISSUE', 'A gap or blocked status requires a stated issue or blocker.', key);
      }
    }
    if (record.reviewActions !== undefined && !stringArray(record.reviewActions)) {
      add('INVALID_ARRAY', 'reviewActions must be an array of nonempty strings when supplied.', key);
    } else {
      for (const action of record.reviewActions ?? []) {
        if (!reviewActions.has(action)) add('UNKNOWN_REVIEW_ACTION', `Unknown review action: ${action}.`, key);
        else coveredActions.add(action);
      }
    }
    if (record.kind === 'beta' && betaDocuments.has(record.source)) coveredBetaDocuments.add(record.source);
    if (record.betaRoutes !== undefined && !stringArray(record.betaRoutes)) {
      add('INVALID_ARRAY', 'betaRoutes must be an array of nonempty strings when supplied.', key);
    } else {
      for (const route of record.betaRoutes ?? []) {
        if (!betaRoutes.has(route)) add('UNKNOWN_BETA_ROUTE', `Unknown generated beta route: ${route}.`, key);
        else if (record.kind !== 'beta') add('INVALID_BETA_ROUTE_KIND', 'Generated beta routes need a beta record.', key);
        else coveredBetaRoutes.add(route);
      }
    }
  }

  for (const page of pages) {
    const key = `page:${page.id}`;
    const record = keyedRecords.get(key);
    if (!record) {
      add('MISSING_PAGE', `Discovered page ${page.id} (${page.source}) needs record page:${page.id}.`);
      continue;
    }
    if (record.kind !== 'page') add('PAGE_KIND_MISMATCH', 'A discovered DOM page must use kind page.', key);
    if (record.source !== page.source) add('PAGE_SOURCE_MISMATCH', `DOM page source must match discovery: ${page.source}.`, key);
    if (record.kind === 'page' && record.source === page.source) coveredPages.add(page.id);
  }
  for (const action of reviewActions) {
    if (!coveredActions.has(action)) add('MISSING_REVIEW_ACTION', `Review action ${action} has no navigation record.`);
  }
  for (const source of betaDocuments) {
    if (!coveredBetaDocuments.has(source)) add('MISSING_BETA_DOCUMENT', `Beta document ${source} needs a beta record.`);
  }
  for (const route of betaRoutes) {
    if (!coveredBetaRoutes.has(route)) add('MISSING_BETA_ROUTE', `Generated beta route ${route} has no navigation record.`);
  }

  const coverageComplete = errors.length === 0;
  if (strict) {
    for (const record of unresolved) {
      add('STRICT_UNRESOLVED', `Strict inventory check rejects ${record.status}: ${record.issues.join('; ')}`, record.key);
    }
  }
  return {
    ok: errors.length === 0,
    coverageComplete,
    functionalAcceptanceVerified: false,
    authorizesMutation: false,
    strict,
    errors,
    unresolved,
    summary: {
      records: records.length,
      pages: {discovered: pages.length, covered: coveredPages.size},
      reviewActions: {discovered: reviewActions.size, covered: coveredActions.size},
      betaDocuments: {discovered: betaDocuments.size, covered: coveredBetaDocuments.size},
      betaRoutes: {discovered: betaRoutes.size, covered: coveredBetaRoutes.size},
      statuses: statusCounts,
    },
    limitation: 'Coverage and declarations only. This check does not execute navigation or prove functionality, acceptance or release readiness.',
  };
}

/** Discover the same DOM page IDs as tools/ui-review/check-coverage.mjs. */
export async function discoverNavigation(root, inventory) {
  const found = new Map();
  const files = ['index.html', ...(await fs.readdir(path.join(root, 'src'), {recursive: true}))
    .filter(file => /\.(ts|js)$/.test(file)).sort().map(file => `src/${file}`)];
  for (const file of files) {
    const source = await fs.readFile(path.join(root, file), 'utf8');
    for (const match of source.matchAll(/(?:\bid\s*=\s*|\.id\s*=\s*)["'](page-[\w-]+|studioNotifications)["']/g)) {
      if (!found.has(match[1])) found.set(match[1], file);
    }
  }
  const coverage = JSON.parse(await fs.readFile(path.join(root, 'tools/ui-review/coverage.json'), 'utf8'));
  const reviewActions = new Set();
  for (const section of ['pages', 'states', 'learningSamples']) {
    if (!Array.isArray(coverage[section])) throw new Error(`Review coverage has no ${section} array.`);
    for (const record of coverage[section]) {
      if (!nonempty(record.action)) throw new Error(`Review coverage ${section} contains a missing action.`);
      reviewActions.add(record.action);
    }
  }
  const betaDirectory = 'server/beta/web';
  const betaDocuments = (await fs.readdir(path.join(root, betaDirectory), {withFileTypes: true}))
    .filter(entry => entry.isFile() && entry.name.endsWith('.html'))
    .map(entry => `${betaDirectory}/${entry.name}`).sort();
  const publicPages = await fs.readFile(path.join(root, 'server/beta/pages.ts'), 'utf8');
  const betaRoutes = [...new Set([...publicPages.matchAll(/\bpath\s*===\s*(["'])(\/[^"']*)\1/g)]
    .map(match => match[2]))].sort();
  const actualRoot = await fs.realpath(root);
  const sources = [];
  const requestedSources = new Set((Array.isArray(inventory?.records) ? inventory.records : [])
    .map(record => record?.source).filter(repoPath));
  for (const source of requestedSources) {
    try {
      const fullPath = await fs.realpath(path.join(actualRoot, source));
      if (fullPath.startsWith(`${actualRoot}${path.sep}`) && (await fs.stat(fullPath)).isFile()) sources.push(source);
    } catch (error) {
      if (!['ENOENT', 'ENOTDIR', 'ELOOP'].includes(error.code)) throw error;
    }
  }
  return {
    pages: [...found].map(([id, source]) => ({id, source})),
    reviewActions: [...reviewActions].sort(), betaDocuments, betaRoutes, sources,
  };
}

async function main() {
  const {values} = parseArgs({options: {
    inventory: {type: 'string', default: 'docs/design-system/navigation-inventory.json'},
    strict: {type: 'boolean', default: false},
    json: {type: 'boolean', default: false},
  }});
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
  const inventory = JSON.parse(await fs.readFile(path.resolve(root, values.inventory), 'utf8'));
  const result = validateInventory(inventory, await discoverNavigation(root, inventory), {strict: values.strict});
  if (values.json) console.log(JSON.stringify(result, null, 2));
  else {
    const {summary} = result;
    console.log(`Navigation inventory: ${result.coverageComplete ? 'COVERAGE COMPLETE' : 'COVERAGE INCOMPLETE'}${values.strict ? ' (strict)' : ''}`);
    console.log(`${summary.records} records; pages ${summary.pages.covered}/${summary.pages.discovered}; review actions ${summary.reviewActions.covered}/${summary.reviewActions.discovered}; beta documents ${summary.betaDocuments.covered}/${summary.betaDocuments.discovered}; generated beta routes ${summary.betaRoutes.covered}/${summary.betaRoutes.discovered}.`);
    if (values.strict) console.log(`STRICT INVENTORY CHECK: ${result.ok ? 'CLEAR' : 'BLOCKED'}.`);
    console.log(`KNOWN GAPS: ${summary.statuses.gap}; BLOCKED: ${summary.statuses.blocked}; source-reviewed: ${summary.statuses['source-reviewed']}; live-checked: ${summary.statuses['live-checked']}.`);
    for (const record of result.unresolved) console.log(`  ${record.status.toUpperCase()} ${record.key}: ${record.issues.join('; ')}`);
    for (const error of result.errors) console.error(`  ${error.code}${error.key ? ` [${error.key}]` : ''}: ${error.message}`);
    console.log(result.limitation);
  }
  if (!result.ok) process.exitCode = 1;
}

if (process.argv[1] && pathToFileURL(path.resolve(process.argv[1])).href === import.meta.url) {
  main().catch(error => {
    console.error(`Navigation inventory check failed: ${error.message}`);
    process.exitCode = 1;
  });
}
