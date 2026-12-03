import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const fixture = `# Ubuntu runner sources
Types: deb
URIs: http://us-west-2.ec2.archive.ubuntu.com/ubuntu/
Suites: noble noble-updates noble-backports
Components: main restricted universe multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg

Types: deb
URIs: http://security.ubuntu.com/ubuntu/
Suites: noble-security
Components: main restricted universe multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
`;

function route(source) {
  return spawnSync('python3', ['-c', `import json, runpy, sys
m = runpy.run_path('scripts/ci/ubuntu-browser-mirror.py')
print(json.dumps(m['route_sources'](json.load(sys.stdin))))`], {
    input: JSON.stringify(source), encoding: 'utf8',
  });
}

test('mirror routing preserves every suite, component, keyring and unrelated source byte', () => {
  const result = route(fixture);
  assert.equal(result.status, 0, result.stderr);
  const [output, count] = JSON.parse(result.stdout);
  assert.equal(count, 1);
  assert.equal(output, fixture.replace('http://us-west-2.ec2.archive.ubuntu.com/ubuntu/', 'https://archive.ubuntu.com/ubuntu'));
  assert.deepEqual(JSON.parse(route(output).stdout), [output, 0]);
});

test('comments, unrelated hosts and lookalike archive paths are never rewritten', () => {
  for (const source of [
    `# ${fixture.split('\n')[2]}\n`,
    fixture.replace('us-west-2.ec2.archive.ubuntu.com', 'us-east-1.ec2.archive.ubuntu.com'),
    fixture.replace('/ubuntu/', '/ubuntu/extra'),
    fixture.replace('http://us-west-2.ec2.archive.ubuntu.com/ubuntu/', 'https://example.com/ubuntu'),
  ]) {
    const result = route(source);
    assert.equal(result.status, 0, result.stderr);
    assert.deepEqual(JSON.parse(result.stdout), [source, 0]);
  }
});

test('a substituted, missing or weakened source trust setting stops before routing', () => {
  for (const source of [
    fixture.replace('/usr/share/keyrings/ubuntu-archive-keyring.gpg', '/tmp/unknown.gpg'),
    fixture.replace('Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n', ''),
    fixture.replace('Types: deb', 'Types: deb\nTrusted: yes'),
    fixture.replace('Types: deb', 'Types: deb\nAllow-Insecure: yes'),
  ]) {
    const result = route(source);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /UBUNTU_BROWSER_ARCHIVE_TRUST_CHANGED/);
  }
});

test('temporary runner-source update preserves its mode and refuses other OS versions', () => {
  const result = spawnSync('python3', ['-c', `import json, pathlib, runpy, stat, sys, tempfile
m = runpy.run_path('scripts/ci/ubuntu-browser-mirror.py')
with tempfile.TemporaryDirectory() as directory:
    root = pathlib.Path(directory)
    source, release = root / 'ubuntu.sources', root / 'os-release'
    source.write_text(json.load(sys.stdin)); source.chmod(0o644)
    release.write_text('ID=ubuntu\\nVERSION_ID="24.04"\\n')
    first = m['prepare'](source, release)
    second = m['prepare'](source, release)
    assert first['changedUriCount'] == 1 and second['changedUriCount'] == 0
    assert stat.S_IMODE(source.stat().st_mode) == 0o644
    saved = source.read_bytes()
    release.write_text('ID=ubuntu\\nVERSION_ID="22.04"\\n')
    try: m['prepare'](source, release)
    except ValueError as error: assert str(error) == 'UBUNTU_BROWSER_RUNNER_VERSION_CHANGED'
    else: raise AssertionError('wrong OS accepted')
    assert source.read_bytes() == saved
print('runner-source checks passed')`], { input: JSON.stringify(fixture), encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
});

test('family workflow retains its deadline and complete locked browser installation', () => {
  const workflow = readFileSync('.github/workflows/trusted-device-security.yml', 'utf8');
  assert.match(workflow, /timeout-minutes: 25/);
  assert.match(workflow, /sudo python3 scripts\/ci\/ubuntu-browser-mirror\.py\n\s+npx playwright install --with-deps chromium webkit/);
  assert.match(workflow, /name: WebKit transactional storage and complete recovery/);
  const joinedTest = 'tests/beta-generated-recovery.test.ts';
  const pattern = 'newly enrolled device';
  assert.ok(workflow.includes(`run_storage node --import tsx --test --test-name-pattern='${pattern}' ${joinedTest}`));
  assert.match(readFileSync(joinedTest, 'utf8'), new RegExp(`test\\('[^']*${pattern}[^']*'`));
  assert.doesNotMatch(workflow, /--allow-unauthenticated|AllowUnauthenticated|AllowInsecureRepositories|continue-on-error/);
});
