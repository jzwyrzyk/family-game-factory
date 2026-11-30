import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {mkdir, readFile, readdir, realpath, writeFile} from 'node:fs/promises';
import {resolve, dirname} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {publicPage} from '../../server/beta/pages';
import {ABOUT_JEMS, escapeAboutText} from '../../src/brand/about-jems';

export interface PublicSiteConfig {version: 1; publicOrigin: string; hubOrigin: string; operatorContact: string;}
export const publicRoutes = ['/', '/about', '/privacy', '/terms', '/contact'] as const;
export const publicAssets = [
  'jems-logo.svg', 'fonts/jems/Nunito-Variable.woff', 'fonts/jems/Inter-Variable.woff',
  'art/mind-your-jems/scene-sky.webp', 'art/mind-your-jems/rock-expressions.webp',
  'art/mind-your-jems/miner-poses.webp', 'art/mind-your-jems/cart-empty.webp', ABOUT_JEMS.illustration,
] as const;
const hash = (value: string | Uint8Array) => createHash('sha256').update(value).digest('hex');
const exact = (value: object, fields: string[]) => Object.keys(value).sort().join() === fields.sort().join();
export function publicSiteConfig(value: unknown): PublicSiteConfig {
  const c = value as PublicSiteConfig;
  if (!c || !exact(c, ['version', 'publicOrigin', 'hubOrigin', 'operatorContact']) || c.version !== 1 ||
      !/^https:\/\/(?!www\.)[a-z][a-z0-9-]*(?:\.[a-z0-9-]+)+$/.test(c.publicOrigin) ||
      c.hubOrigin !== 'https://app.' + new URL(c.publicOrigin).hostname ||
      typeof c.operatorContact !== 'string' || c.operatorContact.length > 254 ||
      !/^[A-Za-z0-9.!#$%&'*+\-\/=?^_`{|}~]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}$/.test(c.operatorContact)) {
    throw Error('PUBLIC_SITE_CONFIGURATION_INVALID');
  }
  return {...c};
}

/** Public output has no executable app assets, credentials, forms or remote calls. */
export function publicDocument(route: typeof publicRoutes[number], config: PublicSiteConfig): string {
  const c = publicSiteConfig(config);
  if (!publicRoutes.includes(route)) throw Error('PUBLIC_ROUTE_INVALID');
  let html = publicPage(route, c, false, {interactive: false})!;
  html = html.replace(/href="\/(login|invitation|privacy-requests)"/g, (_match, path: string) =>
    `href="${c.hubOrigin}/${path === 'privacy-requests' ? 'login' : path}"`);
  html = html.replace('</head>', `<link rel="canonical" href="${c.publicOrigin}${route === '/' ? '/' : route}"><meta name="description" content="${escapeAboutText(ABOUT_JEMS.mission)}"></head>`);
  if (/<(?:script|form|iframe|object|embed)\b|\son\w+\s*=|(?:src|href)="(?:javascript|data):/i.test(html)) throw Error('PUBLIC_DOCUMENT_NOT_STATIC');
  return html;
}

export async function buildPublicSite(config: PublicSiteConfig, output: string, repository = process.cwd()) {
  const c = publicSiteConfig(config), root = resolve(repository), out = resolve(output);
  if (await realpath(root) !== await realpath(resolve(dirname(fileURLToPath(import.meta.url)), '../..'))) throw Error('PUBLIC_PRODUCER_CHECKOUT_MISMATCH');
  await mkdir(out, {recursive: true});
  if ((await readdir(out)).length) throw Error('PUBLIC_OUTPUT_MUST_BE_EMPTY');
  const source = execFileSync('git', ['rev-parse', 'HEAD'], {cwd: root, encoding: 'utf8'}).trim();
  if (!/^[a-f0-9]{40}$/.test(source)) throw Error('PUBLIC_SOURCE_REQUIRED');
  const dirty = execFileSync('git', ['status', '--porcelain', '--untracked-files=normal'], {cwd: root, encoding: 'utf8'}).trim().length > 0;
  const files: {path: string; sha256: string; bytes: number}[] = [];
  async function put(path: string, data: string | Uint8Array) {
    const bytes = typeof data === 'string' ? Buffer.from(data, 'utf8') : data;
    await mkdir(dirname(resolve(out, path)), {recursive: true});
    await writeFile(resolve(out, path), bytes, {flag: 'wx'});
    files.push({path, sha256: hash(bytes), bytes: bytes.byteLength});
  }
  for (const route of publicRoutes) await put(route === '/' ? 'index.html' : route.slice(1) + '.html', publicDocument(route, c));
  await put('entry.css', await readFile(resolve(root, 'server/beta/web/entry.css')));
  for (const asset of publicAssets) await put('welcome-assets/' + asset, await readFile(resolve(root, 'public', asset)));
  await put('robots.txt', `User-agent: *\nAllow: /\nDisallow: /manage\nDisallow: /play\nDisallow: /v1\nSitemap: ${c.publicOrigin}/sitemap.xml\n`);
  await put('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + publicRoutes.map(route => `<url><loc>${c.publicOrigin}${route}</loc></url>`).join('') + '</urlset>');
  files.sort((a, b) => a.path.localeCompare(b.path));
  const inputs = ['scripts/beta/build-public.ts', 'src/brand/about-jems.ts', 'server/beta/pages.ts', 'server/beta/model.ts', 'server/beta/web/entry.css', ...publicAssets.map(asset => 'public/' + asset)];
  const sourceInputs = await Promise.all(inputs.map(async path => ({path, sha256: hash(await readFile(resolve(root, path)))})));
  const manifest = {version: 1, kind: 'jems-public-front-door', source, dirty, publicOrigin: c.publicOrigin, hubOrigin: c.hubOrigin,
    wwwOrigin: 'https://www.' + new URL(c.publicOrigin).hostname, sourceInputsDigest: hash(JSON.stringify(sourceInputs)), files};
  const encoded = JSON.stringify(manifest, null, 2) + '\n';
  await writeFile(resolve(out, 'public-site.json'), encoded, {flag: 'wx'});
  return {output: out, source, dirty, manifestSha256: hash(encoded), files: files.length, totalBytes: files.reduce((sum, file) => sum + file.bytes, 0)};
}

async function main() {
  const [config, output, ...extra] = process.argv.slice(2);
  if (!config || !output || extra.length) throw Error('Supply a reviewed public configuration JSON and an empty output directory.');
  const result = await buildPublicSite(publicSiteConfig(JSON.parse(await readFile(config, 'utf8'))), output);
  console.log(JSON.stringify({...result, deployed: false, releaseEligibleSource: !result.dirty}));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main().catch(error => {console.error(error.message); process.exitCode = 1;});
