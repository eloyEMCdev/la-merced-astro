import { readdir, lstat, readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';

function decodeEntities(value) {
  const named = { amp: '&', quot: '"', apos: "'", lt: '<', gt: '>', nbsp: '\u00a0', sol: '/', colon: ':', period: '.', Tab: '\t', NewLine: '\n' };
  return value.replace(/&(#x[\da-f]+|#\d+|[a-z]+);/gi, (whole, entity) => {
    if (!entity.startsWith('#')) return named[entity] ?? whole;
    const code = entity[1].toLowerCase() === 'x' ? parseInt(entity.slice(2), 16) : Number(entity.slice(1));
    return code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : '\ufffd';
  });
}

/** Read-only static-output audit. Errors are human-readable, counts are actual files. */
export async function auditDirectory(root, expectedRoutes) {
  root = path.resolve(root);
  const errors = [];
  const counts = { files: 0, html: 0, css: 0, media: 0, bytes: 0 };
  const files = new Map();
  async function walk(dir, prefix = '') {
    for (const entry of await readdir(dir, { withFileTypes: true })) {
      const name = prefix + entry.name;
      const absolute = path.join(dir, entry.name);
      if (entry.isSymbolicLink()) { errors.push(`Symlink forbidden: ${name}`); continue; }
      if (/(?:^|\/)(?:\.git|\.svn|\.env(?:\.[^/]*)?|node_modules|_worker\.js|functions|server)(?:\/|$)|(?:\.(?:bak|backup|old|orig|save|swp|tmp|sql|sqlite|db|pem|key|p12|pfx|php\d*|phtml|cgi|py|rb|sh|zip|tar|gz)|~)$/i.test(name)) {
        errors.push(`Forbidden artifact: ${name}`);
        continue; // Do not open potentially sensitive files or descend into their directories.
      }
      if (entry.isDirectory()) await walk(absolute, name + '/');
      else if (entry.isFile()) {
        const stat = await lstat(absolute);
        files.set(name, stat);
        counts.files++;
        counts.bytes += stat.size;
        if (stat.size > 25 * 1024 * 1024) errors.push(`Pages file exceeds 25 MiB: ${name}`);
        if (name.endsWith('.html')) counts.html++;
        if (name.endsWith('.css')) counts.css++;
      }
    }
  }
  await walk(root);
  if (counts.files > 20000) errors.push(`Pages limit exceeded: ${counts.files} > 20000 files`);
  for (const route of expectedRoutes) {
    const name = path.posix.join(route.replace(/^\/|\/$/g, ''), 'index.html');
    if (!files.has(name)) errors.push(`Missing route: ${name}`);
  }
  if (!files.has('404.html')) errors.push('Missing route: 404.html');
  function reference(value, from) {
    value = decodeEntities(value).trim();
    if (!value || value.startsWith('#') || /^(?:[a-z][a-z\d+.-]*:|\/\/)/i.test(value)) return;
    try {
      const base = '/' + from.replace(/index\.html$/, '');
      const url = new URL(value, 'https://audit.invalid' + base);
      const name = decodeURIComponent(url.pathname).replace(/^\//, '');
      if (!files.has(name) && !files.has(path.posix.join(name, 'index.html'))) {
        errors.push(`Missing reference: ${from} -> ${name}`);
      }
    } catch { errors.push(`Invalid URL: ${from} -> ${value}`); }
  }
  function cssReferences(text, from) {
    for (const match of text.matchAll(/url\(\s*(?:"([^"]*)"|'([^']*)'|([^\s)]*))\s*\)/gi)) {
      reference(match[1] ?? match[2] ?? match[3], from);
    }
  }
  for (const name of files.keys()) {
    if (name.startsWith('media/')) {
      counts.media++;
      const match = /^media\/([a-f0-9]{64})\.[a-z0-9]+$/.exec(name);
      if (!match) errors.push(`Invalid media filename: ${name}`);
      else {
        const digest = createHash('sha256').update(await readFile(path.join(root, name))).digest('hex');
        if (digest !== match[1]) errors.push(`Media SHA256 mismatch: ${name}`);
      }
    }
    if (!/\.(?:html|css|m?js)$/.test(name)) continue;
    const text = await readFile(path.join(root, name), 'utf8');
    const runtime = decodeEntities(text);
    if (/<form\b|\b(?:fetch|XMLHttpRequest)\s*\(|(?:\/|\\\/)wp-(?:content|includes|admin|json)(?:\/|\\\/)|(?:admin-ajax|xmlrpc)\.php|\b(?:elementor[-_]|wpforms[-_]|n2-ss-|et_pb_|vc_row|data-elementor)/i.test(runtime)) {
      errors.push(`Forbidden runtime: ${name}`);
    }
    if (name.endsWith('.html')) {
      for (const tag of text.replace(/<!--[\s\S]*?-->/g, '').matchAll(/<[a-z][^>]*>/gi)) {
        for (const attr of tag[0].matchAll(/\s(src|href|srcset|style)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/gi)) {
          const value = attr[2] ?? attr[3] ?? attr[4];
          if (attr[1].toLowerCase() === 'style') cssReferences(decodeEntities(value), name);
          else if (attr[1].toLowerCase() === 'srcset') {
            // Consume URL tokens before descriptors; data URLs may contain commas.
            for (const candidate of value.matchAll(/(?:^|,\s*|\s+)([^\s,]+)(?:\s+\d+(?:\.\d+)?[wx])?(?=\s*,|$)/g)) reference(candidate[1], name);
          } else reference(value, name);
        }
      }
      for (const style of text.matchAll(/<style\b[^>]*>([\s\S]*?)<\/style>/gi)) cssReferences(style[1], name);
    } else cssReferences(text, name);
  }
  return { counts, errors };
}

// Run only when invoked as the build verification command, not on import.
if (import.meta.main) {
  const entries = 'src/content/entries';
  const routes = new Set(await Promise.all((await readdir(entries))
    .filter(name => name.endsWith('.json'))
    .map(async name => JSON.parse(await readFile(path.join(entries, name), 'utf8')).route)));
  const inventory = JSON.parse(await readFile('src/data/routes.json', 'utf8'));
  const { counts, errors } = await auditDirectory('dist', routes);
  for (const route of inventory) {
    if (!routes.has(route)) errors.push(`Preserved route missing: ${route}`);
  }
  console.log(JSON.stringify(counts));
  if (errors.length) {
    console.error(errors.join('\n'));
    process.exitCode = 1;
  }
}
