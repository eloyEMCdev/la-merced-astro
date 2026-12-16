import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const origin = 'https://lamercedclinica.com';
test('sitemap lists each public page canonical exactly once', async () => {
  const xml = await readFile('dist/sitemap.xml', 'utf8');
  const routes = JSON.parse(await readFile('src/data/routes.json', 'utf8'));
  const expected = await Promise.all(routes.map(async route => {
    const html = await readFile(`dist/${route}/index.html`, 'utf8');
    return html.match(/<link rel="canonical" href="([^"]+)"/)[1];
  }));
  assert.deepEqual([...xml.matchAll(/<loc>(.*?)<\/loc>/g)].map(m => m[1]).sort(), [...new Set(expected)].sort());
});
test('robots advertises the production sitemap', async () => {
  assert.equal(await readFile('dist/robots.txt', 'utf8'), `User-agent: *\nAllow: /\nSitemap: ${origin}/sitemap.xml\n`);
});
