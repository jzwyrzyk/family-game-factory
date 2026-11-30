import {createHash} from 'node:crypto';
import {isIP} from 'node:net';
import {mkdir, readFile, readdir, writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';

interface RecordSet {name: string; type: string; ttl: number; values: string[];}
export interface DomainPreparation {
  version: 1;
  project: 'family-game-factory-jzw';
  publicHost: 'myjems.com';
  apexAddress: string;
  observedAt: string;
  currentRecords: RecordSet[];
  backends: Record<'public' | 'gateway' | 'management' | 'preview' | 'household' | 'machine' | 'deny', string>;
  publicBundle: {source: string; manifestSha256: string; dirty: false};
  certificate: {resource: string; state: 'ACTIVE' | 'PROVISIONING'; domains: string[]};
}
const exact = (value: unknown, keys: string[]) => value && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).sort().join() === keys.sort().join();
const assert: (ok: unknown, message: string) => asserts ok = (ok, message) => {if (!ok) throw Error(message);};
const sha = (value: unknown) => createHash('sha256').update(JSON.stringify(value)).digest('hex');
const name = /^[a-z][a-z0-9-]{1,61}[a-z0-9]$/;
function record(value: RecordSet): RecordSet {
  const hostname = typeof value?.name === 'string' ? value.name.toLowerCase().replace(/\.$/, '') : '';
  assert(exact(value, ['name', 'type', 'ttl', 'values']) && typeof value.name === 'string' &&
    /^(?:[a-z0-9_*.-]+\.)?myjems\.com$/.test(hostname) && !hostname.includes('..') && hostname.length <= 253 &&
    typeof value.type === 'string' && /^(?:[A-Z][A-Z0-9-]{0,15}|TYPE[0-9]{1,5})$/.test(value.type) &&
    Number.isInteger(value.ttl) && value.ttl >= 60 && value.ttl <= 604800 && Array.isArray(value.values) &&
    value.values.length > 0 && value.values.length <= 32 && value.values.every(v => typeof v === 'string' && v.length > 0 && v.length <= 4096 && !/[\r\n\0]/.test(v)), 'DOMAIN_RECORD_INVALID');
  return {name: hostname, type: value.type, ttl: value.ttl, values: [...value.values]};
}
function covers(domain: string, wanted: string): boolean {
  if (domain === wanted) return true;
  if (wanted.startsWith('*.') || !domain.startsWith('*.')) return false;
  return wanted.split('.').length === domain.split('.').length && wanted.endsWith(domain.slice(1));
}

/** Data-only preparation. Supplied observations are never relabeled as live proof. */
export function productionDomainPlan(input: DomainPreparation, now = Date.now()) {
  assert(exact(input, ['version', 'project', 'publicHost', 'apexAddress', 'observedAt', 'currentRecords', 'backends', 'publicBundle', 'certificate']) &&
    input.version === 1 && input.project === 'family-game-factory-jzw' && input.publicHost === 'myjems.com', 'EXACT_JEMS_PRODUCTION_SCOPE_REQUIRED');
  assert(isIP(input.apexAddress) === 4 && !/^(?:0|10|127|169\.254|192\.168)\./.test(input.apexAddress) &&
    !/^172\.(?:1[6-9]|2\d|3[01])\./.test(input.apexAddress), 'ALLOCATED_EXTERNAL_IPV4_REQUIRED');
  const at = Date.parse(input.observedAt);
  assert(typeof input.observedAt === 'string' && input.observedAt.endsWith('Z') && Number.isFinite(at) && at <= now && at >= now - 86400000, 'FRESH_DNS_SNAPSHOT_REQUIRED');
  assert(Array.isArray(input.currentRecords) && input.currentRecords.length > 0 && input.currentRecords.length <= 256, 'COMPLETE_DNS_RECORD_SNAPSHOT_REQUIRED');
  const prior = input.currentRecords.map(record), keys = prior.map(value => value.name + ':' + value.type);
  assert(new Set(keys).size === keys.length && prior.some(value => value.name === 'myjems.com' && ['A', 'AAAA', 'CNAME'].includes(value.type)), 'UNIQUE_CURRENT_APEX_RECORDS_REQUIRED');
  assert(exact(input.backends, ['public', 'gateway', 'management', 'preview', 'household', 'machine', 'deny']) &&
    Object.values(input.backends).every(value => typeof value === 'string' && name.test(value)) && new Set(Object.values(input.backends)).size === 7, 'DISTINCT_REVIEWED_BACKENDS_REQUIRED');
  assert(exact(input.publicBundle, ['source', 'manifestSha256', 'dirty']) && /^[a-f0-9]{40}$/.test(input.publicBundle.source) &&
    /^[a-f0-9]{64}$/.test(input.publicBundle.manifestSha256) && input.publicBundle.dirty === false, 'COMMITTED_PUBLIC_BUNDLE_REQUIRED');
  assert(exact(input.certificate, ['resource', 'state', 'domains']) &&
    /^projects\/family-game-factory-jzw\/locations\/(?:global|[a-z]+-[a-z]+\d)\/certificates\/[a-z0-9-]+$/.test(input.certificate.resource) &&
    ['ACTIVE', 'PROVISIONING'].includes(input.certificate.state) && Array.isArray(input.certificate.domains) && input.certificate.domains.length <= 20 &&
    input.certificate.domains.every(domain => typeof domain === 'string' && /^(?:\*\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+$/.test(domain)), 'OBSERVED_CERTIFICATE_REQUIRED');
  const privateHosts = {hub: 'app.myjems.com', preview: 'preview.myjems.com', household: 'home.myjems.com'};
  const requiredPrivateHosts = [privateHosts.hub, '*.' + privateHosts.hub, privateHosts.preview, privateHosts.household];
  assert(!prior.some(value => ['www.myjems.com', ...requiredPrivateHosts].includes(value.name) && value.type === 'NS'), 'DELEGATED_CUTOVER_HOST_REVIEW_REQUIRED');
  const privateDns = requiredPrivateHosts.map(host => {
    const observed = prior.filter(value => value.name === host && ['A', 'AAAA', 'CNAME'].includes(value.type));
    const matches = observed.length === 1 && (observed[0].type === 'A' && observed[0].values.length === 1 && observed[0].values[0] === input.apexAddress || observed[0].type === 'CNAME' && observed[0].values.length === 1 && observed[0].values[0].replace(/\.$/, '') === input.publicHost);
    return {host, observed, status: matches ? 'matches-supplied-address' : observed.length ? 'cutover-required' : 'missing',
      remove: matches ? [] : observed, proposed: matches ? [] : [{name: host, type: 'A', ttl: 300, values: [input.apexAddress]}],
      rollback: {remove: matches ? [] : [{name: host, type: 'A', ttl: 300, values: [input.apexAddress]}], restore: matches ? [] : observed}};
  });
  const expectedCertificates = ['myjems.com', 'www.myjems.com', privateHosts.hub, '*.' + privateHosts.hub, privateHosts.preview, privateHosts.household];
  const missingCertificateNames = expectedCertificates.filter(wanted => !input.certificate.domains.some(domain => covers(domain, wanted)));
  const removed = prior.filter(value => ['myjems.com', 'www.myjems.com'].includes(value.name) && ['A', 'AAAA', 'CNAME'].includes(value.type));
  const preserved = prior.filter(value => !removed.includes(value));
  const added: RecordSet[] = [{name: 'myjems.com', type: 'A', ttl: 300, values: [input.apexAddress]}, {name: 'www.myjems.com', type: 'A', ttl: 300, values: [input.apexAddress]}];
  const backend = (role: keyof DomainPreparation['backends']) => `https://www.googleapis.com/compute/v1/projects/${input.project}/global/backendServices/${input.backends[role]}`;
  const urlMap = {kind: 'compute#urlMap', name: 'jems-production-origins', defaultService: backend('deny'),
    hostRules: [
      {hosts: ['myjems.com'], pathMatcher: 'public-front-door'}, {hosts: ['www.myjems.com'], pathMatcher: 'canonical-www'},
      {hosts: [privateHosts.hub], pathMatcher: 'family-hub'}, {hosts: ['*.' + privateHosts.hub], pathMatcher: 'family-workshops'},
      {hosts: [privateHosts.preview], pathMatcher: 'preview'}, {hosts: [privateHosts.household], pathMatcher: 'household'},
    ], pathMatchers: [
      {name: 'public-front-door', defaultService: backend('public')},
      {name: 'canonical-www', defaultUrlRedirect: {hostRedirect: 'myjems.com', stripQuery: true, redirectResponseCode: 'PERMANENT_REDIRECT'}},
      {name: 'family-hub', defaultService: backend('gateway'), pathRules: [{paths: ['/manage', '/manage/*'], service: backend('management')}]},
      {name: 'family-workshops', defaultService: backend('gateway')}, {name: 'preview', defaultService: backend('preview')},
      {name: 'household', defaultService: backend('household'), pathRules: [{paths: ['/v1/worker/jobs/*', '/v1/internal/dispatch'], service: backend('machine')}]},
    ]};
  // HTTPS URL maps may not request httpsRedirect. The port-80 map is separate.
  const httpUrlMap = {kind: 'compute#urlMap', name: 'jems-production-public-https', defaultService: backend('deny'),
    hostRules: [{hosts: ['myjems.com', 'www.myjems.com'], pathMatcher: 'public-https'}],
    pathMatchers: [{name: 'public-https', defaultUrlRedirect: {hostRedirect: 'myjems.com', httpsRedirect: true, stripQuery: true, redirectResponseCode: 'PERMANENT_REDIRECT'}}]};
  return {version: 1, status: 'PREPARED_NOT_APPLIED', project: input.project, inputDigest: sha(input), publicBundle: input.publicBundle,
    dns: {observedAt: input.observedAt, previous: prior, remove: removed, add: added, preserve: preserved, desired: [...preserved, ...added],
      preCutoverTtl: removed.map(value => ({...value, ttl: 300})), rollback: {remove: added, restore: removed}},
    privateHosts, privateDns, dnsScope: 'Public-root delta; private-host changes are separate explicit proposals and must be reviewed before release', urlMap, httpUrlMap, certificate: {...input.certificate, requiredNames: expectedCertificates, missingNames: missingCertificateNames},
    applied: false, readyToRelease: false,
    requiredEvidence: [
      ...(input.certificate.state !== 'ACTIVE' || missingCertificateNames.length ? ['Active certificate covering every required host and wildcard'] : []),
      ...(privateDns.some(value => value.status !== 'matches-supplied-address') ? ['Review and apply the explicit missing/mismatched private-host DNS proposals; a public-root-only DNS change leaves private links incomplete'] : []),
      'Independent live readback of the supplied DNS, assigned address, certificate and every backend identity/IAP policy',
      'Separate public service with role-free identity, reviewed load-balancer-only ingress and exact image/bundle',
      'Source-device inventory, verified original-byte recovery and household origin-transfer receipts',
      'One writable destination, interrupted migration and rollback after destination edits',
      'Root/www and private-host routing, invitations, privacy requests and real-device acceptance',
      'Preserved TEST delegation, mail records and tested sender authentication/delivery',
      'Exact release approval before DNS, traffic or data cutover',
    ]};
}

async function main() {
  const [config, output, ...extra] = process.argv.slice(2);
  if (!config || !output || extra.length) throw Error('Supply the reviewed observation JSON and an empty output directory.');
  const plan = productionDomainPlan(JSON.parse(await readFile(config, 'utf8')));
  await mkdir(output, {recursive: true}); if ((await readdir(output)).length) throw Error('DOMAIN_OUTPUT_MUST_BE_EMPTY');
  await writeFile(output + '/domain-preparation.json', JSON.stringify(plan, null, 2) + '\n', {flag: 'wx'});
  await writeFile(output + '/url-map.json', JSON.stringify(plan.urlMap, null, 2) + '\n', {flag: 'wx'});
  await writeFile(output + '/http-url-map.json', JSON.stringify(plan.httpUrlMap, null, 2) + '\n', {flag: 'wx'});
  console.log(JSON.stringify({status: plan.status, inputDigest: plan.inputDigest, applied: false, readyToRelease: false}));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main().catch(error => {console.error(error.message); process.exitCode = 1;});
