import { cp, mkdir, readFile, readdir, writeFile } from 'node:fs/promises';
import { createWriteStream } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { pipeline } from 'node:stream/promises';
import { Readable } from 'node:stream';

const source = resolve(process.argv[2]);
const root = resolve(process.argv[3] ?? '.');
const publicDir = join(root, 'public');
const htmlDir = join(source, 'html');
const urls = (await readFile(join(source, 'urls.txt'), 'utf8'))
  .split(/\r?\n/).map((value) => value.trim()).filter(Boolean);
const files = (await readdir(htmlDir)).filter((name) => name.endsWith('.html')).sort();
const base = 'https://lamercedclinica.com';
const assets = new Set();

function routeFor(url) {
  const parsed = new URL(url);
  let path = decodeURIComponent(parsed.pathname);
  if (!path || path === '/') return join(publicDir, 'index.html');
  path = path.replace(/^\/+|\/+$/g, '');
  return join(publicDir, path, 'index.html');
}

function localize(value) {
  return value
    .replaceAll('https://lamercedclinica.com', '')
    .replaceAll('http://lamercedclinica.com', '');
}

for (let index = 0; index < Math.min(urls.length, files.length); index += 1) {
  const html = await readFile(join(htmlDir, files[index]), 'utf8');
  for (const match of html.matchAll(/https?:\/\/lamercedclinica\.com\/wp-content\/[^"' )<>]+/g)) {
    assets.add(match[0].replaceAll('&amp;', '&'));
  }
  const output = routeFor(urls[index]);
  await mkdir(dirname(output), { recursive: true });
  await writeFile(output, localize(html));
}

const manifest = [...assets].sort();
await writeFile(join(root, 'asset-manifest.txt'), `${manifest.join('\n')}\n`);
console.log(`Generated ${Math.min(urls.length, files.length)} static routes`);
console.log(`Collected ${manifest.length} WordPress assets`);
console.log(`Asset manifest: ${relative(process.cwd(), join(root, 'asset-manifest.txt'))}`);
