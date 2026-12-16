import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, mkdir, writeFile, rm, symlink, truncate } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { auditDirectory } from '../tools/check-native.mjs';

async function fixture(t, files = {}) {
  const root = await mkdtemp(join(tmpdir(), 'native-audit-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  for (const [name, data] of Object.entries({ 'index.html': '<h1>Native</h1>', '404.html': '<h1>404</h1>', ...files })) {
    await mkdir(join(root, name, '..'), { recursive: true });
    await writeFile(join(root, name), data);
  }
  return root;
}

test('resolves HTML src/href/srcset and inline/external CSS URLs with entities and encoding', async t => {
  const root = await fixture(t, {
    'nested/index.html': `<a href="../?ok=1&amp;x=2">Home</a><a href='mailto:a@b'>Mail</a><a href='https://example.test/no'>External</a><img src='../a%20b.svg' srcset='../a%20b.svg 1x, ../a%26b.svg 2x'><a href='../a&#32;b.svg'>entity</a><link href='../css/site.css'><style>x{background:url('../a%20b.svg')}</style><div style="background:url('../a%26b.svg')"></div>`,
    'a b.svg': '<svg/>', 'a&b.svg': '<svg/>',
    'css/site.css': `x{background:url('../a%20b.svg')} y{background:url(data:image/png;base64,abc)}`,
  });
  assert.deepEqual((await auditDirectory(root, ['', 'nested'])).errors, []);
  await rm(join(root, 'a b.svg'));
  assert.match((await auditDirectory(root, ['', 'nested'])).errors.join('\n'), /Missing reference.*a b\.svg/);
  await writeFile(join(root, 'index.html'), '<img srcset="/missing.svg 1x, /a%26b.svg 2x"><a href="/%ZZ">bad</a>');
  const errors = (await auditDirectory(root, [''])).errors.join('\n');
  assert.match(errors, /Missing reference.*missing\.svg/);
  assert.match(errors, /Invalid URL/);
});

test('rejects forms, backend endpoints and WordPress/builder runtime without rejecting prose', async t => {
  const root = await fixture(t, { 'index.html': '<p>WordPress migration; forms are not used.</p>' });
  assert.deepEqual((await auditDirectory(root, [''])).errors, []);
  for (const html of ['<FORM action="https://example.test/submit"></FORM>', '<a href="/wp-json/">api</a>', '<script src="https://example.test/wp-includes/jquery.js"></script>', '<div class="elementor-widget">x</div>', '<script>fetch("/api/contact")</script>']) {
    await writeFile(join(root, 'index.html'), html);
    assert.match((await auditDirectory(root, [''])).errors.join('\n'), /Forbidden runtime/);
  }
});

test('checks media content against full ASCII SHA256 filename', async t => {
  const data = Buffer.from('real fixture media');
  const digest = createHash('sha256').update(data).digest('hex');
  const root = await fixture(t, { [`media/${digest}.webp`]: data });
  const good = await auditDirectory(root, ['']);
  assert.deepEqual(good.errors, []);
  assert.equal(good.counts.media, 1);
  await writeFile(join(root, `media/${digest}.webp`), 'tampered');
  assert.match((await auditDirectory(root, [''])).errors.join('\n'), /Media SHA256 mismatch/);
  await writeFile(join(root, 'media/photo.webp'), data);
  assert.match((await auditDirectory(root, [''])).errors.join('\n'), /Invalid media filename/);
});

test('rejects backup, secret, server artifacts and symlinks without following them', async t => {
  const root = await fixture(t);
  assert.deepEqual((await auditDirectory(root, [''])).errors, []);
  for (const name of ['page.html.bak', 'dump.sql', '.env.local', 'private.key', 'server.php', '_worker.js', '.git/config', 'node_modules/pkg/index.js']) {
    await mkdir(join(root, name, '..'), { recursive: true });
    await writeFile(join(root, name), 'inert fixture only');
    assert.match((await auditDirectory(root, [''])).errors.join('\n'), /Forbidden artifact/);
    await rm(join(root, name));
  }
  await symlink(root, join(root, 'loop'));
  await symlink(join(root, 'absent'), join(root, 'dangling'));
  const errors = (await auditDirectory(root, [''])).errors.join('\n');
  assert.match(errors, /Symlink forbidden: loop/);
  assert.match(errors, /Symlink forbidden: dangling/);
});

test('enforces inclusive Pages limits of 25 MiB per file and 20000 files', async t => {
  const root = await fixture(t, { 'large.bin': '' });
  await truncate(join(root, 'large.bin'), 25 * 1024 * 1024);
  assert.deepEqual((await auditDirectory(root, [''])).errors, []);
  await truncate(join(root, 'large.bin'), 25 * 1024 * 1024 + 1);
  assert.match((await auditDirectory(root, [''])).errors.join('\n'), /25 MiB/);
  await rm(join(root, 'large.bin'));
  for (let offset = 0; offset < 19998; offset += 200) {
    await Promise.all(Array.from({ length: Math.min(200, 19998 - offset) }, (_, i) => writeFile(join(root, `asset-${offset + i}.txt`), '')));
  }
  const boundary = await auditDirectory(root, ['']);
  assert.equal(boundary.counts.files, 20000);
  assert.deepEqual(boundary.errors, []);
  await writeFile(join(root, 'one-too-many.txt'), '');
  assert.match((await auditDirectory(root, [''])).errors.join('\n'), /20000 files/);
});

test('CLI derives routes from entries, checks preserved inventory and never rewrites it', async t => {
  const root = await fixture(t, {
    'dist/index.html': '<h1>Home</h1>', 'dist/404.html': '<h1>404</h1>',
    'dist/article/index.html': '<h1>Article</h1>',
    'src/content/entries/home.json': JSON.stringify({ route: '' }),
    'src/content/entries/article.json': JSON.stringify({ route: 'article' }),
    'src/data/routes.json': '["", "article"]\n',
  });
  const cli = fileURLToPath(new URL('../tools/check-native.mjs', import.meta.url));
  const run = () => spawnSync(process.execPath, [cli], { cwd: root, encoding: 'utf8' });
  const good = run();
  assert.equal(good.status, 0, good.stderr);
  assert.match(good.stdout, /"html":\s*3/);
  await rm(join(root, 'dist/article/index.html'));
  const missing = run();
  assert.equal(missing.status, 1);
  assert.match(missing.stdout + missing.stderr, /Missing route.*article/);
  await rm(join(root, 'src/content/entries/article.json'));
  const dropped = run();
  assert.equal(dropped.status, 1);
  assert.match(dropped.stdout + dropped.stderr, /Preserved route missing.*article/);
  const { readFile } = await import('node:fs/promises');
  assert.equal(await readFile(join(root, 'src/data/routes.json'), 'utf8'), '["", "article"]\n');
});

test('requires each expected HTML route and 404; counts actual files', async t => {
  const root = await fixture(t);
  const good = await auditDirectory(root, ['']);
  assert.deepEqual(good.errors, []);
  assert.equal(good.counts.html, 2);
  assert.equal(good.counts.files, 2);
  assert.match((await auditDirectory(root, ['', 'missing'])).errors.join('\n'), /missing.*index\.html/i);
  await rm(join(root, '404.html'));
  assert.match((await auditDirectory(root, [''])).errors.join('\n'), /404\.html/);
});
