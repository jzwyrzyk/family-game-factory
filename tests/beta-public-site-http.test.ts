import assert from 'node:assert/strict';
import test from 'node:test';
import {mkdtemp, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawn} from 'node:child_process';
import {request} from 'node:http';
import {buildPublicSite} from '../scripts/beta/build-public';

test('public HTTP server denies private paths and alternate hosts, redirects safely and sends no session', async () => {
  const out = await mkdtemp(join(tmpdir(), 'jems-public-http-'));
  const config = {version: 1 as const, publicOrigin: 'https://myjems.com', hubOrigin: 'https://app.myjems.com', operatorContact: 'team@example.test'};
  await buildPublicSite(config, out);
  const code = 'import importlib.util,sys\nfrom pathlib import Path\nfrom http.server import ThreadingHTTPServer\ns=importlib.util.spec_from_file_location("public_site","scripts/beta/public_site_server.py")\nm=importlib.util.module_from_spec(s);s.loader.exec_module(m)\nmanifest,data=m.load_bundle(Path(sys.argv[1]),allow_dirty=True)\nserver=ThreadingHTTPServer(("127.0.0.1",0),m.handler(manifest,data))\nprint(server.server_port,flush=True)\nserver.serve_forever()';
  const child = spawn('python3', ['-u', '-c', code, out], {stdio: ['ignore', 'pipe', 'pipe']});
  let errors = ''; child.stderr.on('data', data => {errors += data.toString();});
  try {
    const port = await new Promise<number>((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error('PUBLIC_FIXTURE_TIMEOUT')), 10000);
      child.once('error', error => {clearTimeout(timeout); reject(error);});
      child.once('exit', () => {clearTimeout(timeout); reject(Error('PUBLIC_FIXTURE_EXITED'));});
      child.stdout.once('data', data => {clearTimeout(timeout); const port = Number(data.toString().trim()); Number.isInteger(port) && port > 0 ? resolve(port) : reject(Error('PUBLIC_FIXTURE_PORT'));});
    });
    const get = (path: string, host = 'myjems.com', method = 'GET') => new Promise<{status: number; body: string; headers: any}>((resolve, reject) => {
      const req = request({hostname: '127.0.0.1', port, path, method, headers: {Host: host}}, res => {
        let body = ''; res.setEncoding('utf8'); res.on('data', value => {body += value;}); res.on('end', () => resolve({status: res.statusCode!, body, headers: res.headers}));
      }); req.on('error', reject); req.end();
    });
    const about = await get('/about'); assert.equal(about.status, 200); assert.match(about.body, /Children lead the ideas/);
    assert.equal(about.headers['set-cookie'], undefined);
    assert.match(about.headers['content-security-policy'], /default-src 'none'/);
    assert.equal(about.headers['referrer-policy'], 'no-referrer');
    assert.equal((await get('/about', 'myjems.com', 'HEAD')).body, '');
    for (const path of ['/manage', '/manage/client.js', '/play/', '/entry.js', '/entry/parent-center.js', '/v1/artwork/read', '/factory-config.json', '/public-site.json', '/../privacy.html', '/%2e%2e/index.html']) {
      const reply = await get(path); assert.equal(reply.status, 404, path); assert.equal(reply.body, '');
    }
    for (const host of ['app.myjems.com', 'f-anything.app.myjems.com', 'unknown.example', 'service.run.app']) assert.equal((await get('/', host)).status, 404);
    assert.equal((await get('/', 'myjems.com', 'POST')).status, 405);
    const canonical = await get('/about?invitation=DO_NOT_RETAIN', 'www.myjems.com');
    assert.equal(canonical.status, 308); assert.equal(canonical.headers.location, 'https://myjems.com/about');
    const dropped = await get('/?token=DO_NOT_RETAIN'); assert.equal(dropped.headers.location, 'https://myjems.com/');
    assert.equal((await get('/about', 'www.myjems.com')).headers.location, 'https://myjems.com/about');
    assert.equal(errors, '', 'no URL/request/header logging');
  } finally {child.kill(); await rm(out, {recursive: true, force: true});}
});
