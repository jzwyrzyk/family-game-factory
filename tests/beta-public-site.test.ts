import assert from 'node:assert/strict';
import test from 'node:test';
import {mkdtemp, readFile, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {execFileSync} from 'node:child_process';
import {ABOUT_JEMS} from '../src/brand/about-jems';
import {publicPage} from '../server/beta/pages';
import {buildPublicSite, publicDocument, publicRoutes, publicSiteConfig} from '../scripts/beta/build-public';
import {productionDomainPlan, type DomainPreparation} from '../scripts/beta/prepare-production-domain';

const config = {version: 1 as const, publicOrigin: 'https://myjems.com', hubOrigin: 'https://app.myjems.com', operatorContact: 'team@example.test'};
test('public entry shares the canonical About story and has only static public actions', () => {
  for (const route of publicRoutes) {
    const html = publicDocument(route, config);
    assert.doesNotMatch(html, /<(?:script|form|iframe)\b|\/play\/assets|\/entry\/parent-center|factory-config|\.js["']/i);
    assert.match(html, /rel="canonical"/);
  }
  const about = publicDocument('/about', config), hub = publicPage('/about', config, false)!;
  assert.ok(about.includes(ABOUT_JEMS.mission) && hub.includes(ABOUT_JEMS.mission));
  assert.ok(about.includes('https://app.myjems.com/login'));
  assert.ok(about.includes('During the family beta, a grown-up supervises play.'));
  assert.doesNotMatch(publicDocument('/contact', config), /copyOperatorContact/);
  assert.doesNotMatch(about, /never lose|guaranteed learning|automatically safe/i);
});
test('public configuration cannot choose a private hub, script URL or injected contact', () => {
  for (const change of [{publicOrigin: 'https://www.myjems.com'}, {publicOrigin: 'https://myjems.com/evil'}, {hubOrigin: 'https://myjems.com'}, {hubOrigin: 'https://other.example'}, {operatorContact: 'team@example.test\r\nBcc: elsewhere@example.test'}, {extra: true}]) {
    assert.throws(() => publicSiteConfig({...config, ...change}), /PUBLIC_SITE_CONFIGURATION_INVALID/);
  }
  assert.match(publicDocument('/contact', {...config, operatorContact: 'ops?cc=outside@example.test'}), /mailto:ops%3Fcc%3Doutside@example\.test/);
  assert.doesNotMatch(publicDocument('/contact', {...config, operatorContact: 'ops?cc=outside@example.test'}), /href="mailto:[^"]*\?/);
});
test('public package enumerates only permitted assets and server refuses tampered or extra bytes', async () => {
  const out = await mkdtemp(join(tmpdir(), 'jems-public-'));
  try {
    const built = await buildPublicSite(config, out);
    assert.equal(built.files, 16);
    const manifest = JSON.parse(await readFile(join(out, 'public-site.json'), 'utf8'));
    assert.equal(manifest.kind, 'jems-public-front-door');
    assert.equal(manifest.files.some((file: any) => /\.js$|private|family-config|parent-center/.test(file.path)), false);
    const check = (ok: boolean) => {
      const code = 'import importlib.util,sys\ns=importlib.util.spec_from_file_location("public_site","scripts/beta/public_site_server.py")\nm=importlib.util.module_from_spec(s);s.loader.exec_module(m)\nfrom pathlib import Path\nm.load_bundle(Path(sys.argv[1]),allow_dirty=True)';
      if (ok) execFileSync('python3', ['-c', code, out], {stdio: 'pipe'});
      else assert.throws(() => execFileSync('python3', ['-c', code, out], {stdio: 'pipe'}));
    };
    check(true);
    const index = await readFile(join(out, 'index.html'));
    await writeFile(join(out, 'index.html'), Buffer.concat([index, Buffer.from('tampered')])); check(false);
    await writeFile(join(out, 'index.html'), index);
    await writeFile(join(out, 'app-secret.js'), 'not served'); check(false);
  } finally {await rm(out, {recursive: true, force: true});}
});
test('public build cannot attribute producing code to a different checkout', async () => {
  const other = await mkdtemp(join(tmpdir(), 'jems-other-producer-'));
  try {await assert.rejects(buildPublicSite(config, other + '/output', other), /PUBLIC_PRODUCER_CHECKOUT_MISMATCH/);}
  finally {await rm(other, {recursive: true, force: true});}
});

const now = Date.UTC(2026, 10, 29, 4);
function domain(): DomainPreparation {return {version: 1, project: 'family-game-factory-jzw', publicHost: 'myjems.com', apexAddress: '34.120.10.20', observedAt: new Date(now).toISOString(),
  currentRecords: [
    {name: 'myjems.com', type: 'A', ttl: 3600, values: ['185.230.63.171']},
    {name: 'www.myjems.com', type: 'CNAME', ttl: 3600, values: ['cdn3.wixdns.net.']},
    {name: 'myjems.com', type: 'MX', ttl: 3600, values: ['10 mail.example.test.']},
    {name: 'myjems.com', type: 'TXT', ttl: 3600, values: ['v=spf1 -all']},
    {name: 'test.myjems.com', type: 'NS', ttl: 3600, values: ['ns1.example.test.']},
  ], backends: {public: 'public-door', gateway: 'family-gateway', management: 'family-management', preview: 'family-preview', household: 'owner-household', machine: 'owner-machine', deny: 'unknown-deny'},
  publicBundle: {source: 'a'.repeat(40), manifestSha256: 'b'.repeat(64), dirty: false},
  certificate: {resource: 'projects/family-game-factory-jzw/locations/global/certificates/synthetic-fixture', state: 'ACTIVE', domains: ['myjems.com', '*.myjems.com', '*.app.myjems.com']}};}
test('domain preparation preserves TEST/mail and separate protected backends with reversible DNS data', () => {
  const input = domain(), plan = productionDomainPlan(input, now);
  assert.equal(plan.applied, false); assert.equal(plan.readyToRelease, false);
  assert.deepEqual(plan.dns.preserve, input.currentRecords.slice(2));
  assert.deepEqual(plan.dns.rollback.restore, input.currentRecords.slice(0, 2));
  assert.equal(plan.urlMap.defaultService.endsWith('/unknown-deny'), true);
  assert.equal(plan.urlMap.pathMatchers.find(matcher => matcher.name === 'family-hub')!.pathRules![0].service.endsWith('/family-management'), true);
  assert.equal(plan.urlMap.pathMatchers.find(matcher => matcher.name === 'canonical-www')!.defaultUrlRedirect!.stripQuery, true);
  assert.equal('httpsRedirect' in plan.urlMap.pathMatchers.find(matcher => matcher.name === 'canonical-www')!.defaultUrlRedirect!, false);
  assert.equal(plan.httpUrlMap.pathMatchers[0].defaultUrlRedirect.httpsRedirect, true);
  assert.deepEqual(plan.certificate.missingNames, []);
  assert.equal(plan.privateHosts.hub, 'app.myjems.com');
  assert.equal(plan.privateDns.length, 4);
  assert.ok(plan.privateDns.every(value => value.status === 'missing' && value.proposed[0].values[0] === input.apexAddress));
  assert.match(plan.requiredEvidence.join(' '), /private-host DNS proposals/);
});
test('complete DNS snapshots preserve DNSSEC and modern records and expose private cutover gaps', () => {
  const input = domain();
  input.currentRecords.push({name: 'MYJEMS.COM.', type: 'SOA', ttl: 3600, values: ['ns.example. hostmaster.example. 1 3600 600 604800 300']},
    {name: 'test.myjems.com', type: 'DS', ttl: 3600, values: ['1 13 2 ABCDEF']},
    {name: '_svc.myjems.com', type: 'HTTPS', ttl: 300, values: ['1 . alpn=h2']},
    {name: 'app.myjems.com', type: 'A', ttl: 300, values: [input.apexAddress]},
    {name: 'preview.myjems.com', type: 'AAAA', ttl: 300, values: ['2001:db8::1']});
  const plan = productionDomainPlan(input, now);
  for (const type of ['SOA', 'DS', 'HTTPS']) assert.ok(plan.dns.preserve.some(value => value.type === type));
  assert.equal(plan.privateDns.find(value => value.host === 'app.myjems.com')!.status, 'matches-supplied-address');
  const preview = plan.privateDns.find(value => value.host === 'preview.myjems.com')!;
  assert.equal(preview.status, 'cutover-required'); assert.equal(preview.remove[0].type, 'AAAA'); assert.deepEqual(preview.rollback.restore, preview.observed);
  input.currentRecords.push({name: 'home.myjems.com', type: 'NS', ttl: 300, values: ['ns.other.example.']});
  assert.throws(() => productionDomainPlan(input, now), /DELEGATED_CUTOVER_HOST_REVIEW_REQUIRED/);
});
test('domain preparation rejects shared backends, stale snapshots and uncommitted public source', () => {
  const shared = domain(); shared.backends.management = shared.backends.gateway;
  assert.throws(() => productionDomainPlan(shared, now), /DISTINCT_REVIEWED_BACKENDS_REQUIRED/);
  const old = domain(); old.observedAt = new Date(now - 2 * 86400000).toISOString();
  assert.throws(() => productionDomainPlan(old, now), /FRESH_DNS_SNAPSHOT_REQUIRED/);
  const dirty = domain(); (dirty.publicBundle as any).dirty = true;
  assert.throws(() => productionDomainPlan(dirty, now), /COMMITTED_PUBLIC_BUNDLE_REQUIRED/);
  const other = domain(); (other as any).publicHost = 'other.example';
  assert.throws(() => productionDomainPlan(other, now), /EXACT_JEMS_PRODUCTION_SCOPE_REQUIRED/);
});
test('certificate readiness distinguishes apex, sibling wildcard and family subdomain wildcard', () => {
  const input = domain(); input.certificate.domains = ['*.myjems.com']; input.certificate.state = 'PROVISIONING';
  const plan = productionDomainPlan(input, now);
  assert.deepEqual(plan.certificate.missingNames, ['myjems.com', '*.app.myjems.com']);
  assert.match(plan.requiredEvidence[0], /Active certificate/);
});
