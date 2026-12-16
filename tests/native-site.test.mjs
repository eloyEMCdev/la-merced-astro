import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { existsSync } from 'node:fs';
import { join } from 'node:path';

test('homepage retains detailed source content in a native disclosure', async () => {
  const html = await readFile('dist/index.html', 'utf8');
  assert.match(html, /<details\b[^>]*class="clinic-details"/);
  assert.match(html, /<summary\b[^>]*>Conoce la clínica y nuestros tratamientos<\/summary>/);
});

test('homepage is a native Astro page without WordPress runtime or markup', async () => {
  const html = await readFile('dist/index.html', 'utf8');
  assert(!/\/(?:wp-content|wp-includes)\//i.test(html), 'Homepage still depends on WordPress assets');
  assert(!/class=["'][^"']*(?:elementor-|ast-)/i.test(html), 'Homepage still carries WordPress page-builder markup');
  assert.match(html, /<main\b[^>]*id="main"/);
  assert.match(html, /<html\b[^>]*lang="es"/);
  assert.equal((html.match(/<h1\b/g) ?? []).length, 1);
});

test('native pages preserve every inventoried content URL', async () => {
  const routes = JSON.parse(await readFile('src/data/routes.json', 'utf8'));
  const missing = routes.filter((route) => !existsSync(join('dist', route, 'index.html')));
  assert.equal(missing.length, 0, `Missing native routes: ${missing.slice(0, 6).join(', ')}`);
});

test('missing-page document uses the native layout and is not indexable', async () => {
  const html = await readFile('dist/404.html', 'utf8');
  assert.match(html, /class="site-header"/);
  assert.match(html, /<main\b[^>]*id="main"/);
  assert.match(html, /name="robots" content="noindex,follow"/);
  assert.match(html, /Página no encontrada/);
});

test("homepage renders four local carousel slides", async () => {
  const html = await readFile("dist/index.html", "utf8");
  assert.equal((html.match(/data-clinic-slide(?=[ >])/g) ?? []).length, 4);
});
