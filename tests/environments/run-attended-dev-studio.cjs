/** Private installed runner entry. Connect only to the already-open enrolled
 * browser. The only requests made by the observer are static same-origin GETs. */
const {readFile} = require('node:fs/promises');
const {chromium} = require('playwright');
const {APP, PREVIEW, observe, sha} = require('./attended-dev-studio.cjs');
const assert = require('node:assert/strict');

async function servingEntry(page, expected) {
  const got = await page.evaluate(async () => {
    if (navigator.serviceWorker?.controller) throw Error('CACHED_ENTRY');
    const hash = async bytes => [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))]
      .map(n=>n.toString(16).padStart(2,'0')).join('');
    const read = async path => {
      const response = await fetch(path,{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error'});
      if (!response.ok || response.url !== new URL(path,location.origin).href) throw Error('ENTRY_READ_FAILED');
      const bytes = await response.arrayBuffer();
      if (!bytes.byteLength || bytes.byteLength > 16*1024*1024) throw Error('ENTRY_SIZE');
      return bytes;
    };
    const [marker, build, config, shell] = await Promise.all(
      ['/jems-dev.json','/build-info.json','/factory-config.json','/'].map(read));
    const names = [...new TextDecoder().decode(shell).matchAll(/(?:src|href)="(?:\.\/|\/)?(assets\/index-[a-zA-Z0-9_-]+\.(?:js|css))"/g)].map(row=>row[1]).sort();
    const mounted = [...document.querySelectorAll('script[type=module][src],link[rel=stylesheet][href]')]
      .map(el=>new URL(el.src || el.href)).filter(url=>url.origin===location.origin && /^\/assets\/index-[\w-]+\.(?:js|css)$/.test(url.pathname))
      .map(url=>url.pathname.slice(1)).sort();
    if(names.length < 2 || names.length > 16 || JSON.stringify(names)!==JSON.stringify(mounted)) throw Error('STALE_ENTRY');
    const entries = await Promise.all(names.map(async name=>[name,await hash(await read('/'+name))]));
    const selection = [...await Promise.all([marker,build,config,shell].map(hash)),entries];
    return hash(new TextEncoder().encode(JSON.stringify(selection)));
  });
  assert.equal(got,expected,'STALE_OR_FOREIGN_SERVING_ENTRY');
}
async function assertSession(browser, page, expected) {
  assert.equal(browser.contexts().length,1);
  assert.equal(page.context().pages().length,1);
  assert.equal(new URL(page.url()).origin,APP);
  const cookies=(await page.context().cookies(APP)).filter(c=>c.name==='factory_session');
  assert.ok(cookies.length===1 && cookies[0].httpOnly && cookies[0].secure && sha(cookies[0].value)===expected);
}
async function main() {
  const pin = process.env;
  for (const field of ['JEMS_ENROLLED_SESSION_HASH','JEMS_ENROLLED_PROFILE_HASH','JEMS_VERIFIED_ENTRY_HASH'])
    assert.match(pin[field],/^[0-9a-f]{64}$/);
  const endpoint = (await readFile('/run/jems-dev-acceptance/studio-cdp-url','utf8')).trim();
  assert.match(endpoint,/^ws:\/\/127\.0\.0\.1:[1-9]\d{3,4}\/devtools\/browser\/[a-f0-9-]{36}$/);
  const browser=await chromium.connectOverCDP(endpoint,{timeout:10000});
  try {
    const page=browser.contexts()[0]?.pages()[0]; assert.ok(page);
    await assertSession(browser,page,pin.JEMS_ENROLLED_SESSION_HASH);
    await servingEntry(page,pin.JEMS_VERIFIED_ENTRY_HASH);
    const includeRepair = pin.JEMS_DEV_STUDIO_INCLUDE_REPAIR === 'true';
    const report=await observe(page,{app:APP,preview:PREVIEW,profileSha256:pin.JEMS_ENROLLED_PROFILE_HASH,
      includeRepair, timeoutMs:(includeRepair ? 36 : 18)*60_000, progress:step=>process.stderr.write('STUDIO '+step+'\n')});
    await assertSession(browser,page,pin.JEMS_ENROLLED_SESSION_HASH);
    await servingEntry(page,pin.JEMS_VERIFIED_ENTRY_HASH);
    process.stdout.write(JSON.stringify(report)+'\n');
  } finally { await browser.close(); }
}
if(require.main===module)main().catch(()=>{console.error('Attended Studio observation incomplete. Check the original job before further action.');process.exitCode=1;});
module.exports={servingEntry};
