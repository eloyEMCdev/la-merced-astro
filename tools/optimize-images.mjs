import { readdir, readFile, rm, writeFile } from 'node:fs/promises';
import { join, relative, extname, basename } from 'node:path';
import sharp from 'sharp';

const root = 'public';
const rasterExtensions = new Set(['.jpg', '.jpeg', '.png']);
const textExtensions = new Set(['.html', '.css', '.js', '.json', '.xml', '.txt', '.svg']);
const files = [];
const walk = async (dir) => {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) await walk(path);
    else files.push(path);
  }
};
await walk(root);

const conversions = [];
for (const file of files) {
  const ext = extname(file).toLowerCase();
  if (!rasterExtensions.has(ext)) continue;
  const output = `${file.slice(0, -ext.length)}.webp`;
  try {
    await sharp(file).webp({ quality: 78, effort: 4 }).toFile(output);
    conversions.push({ file, output, oldRel: relative(root, file), newRel: relative(root, output) });
  } catch (error) {
    console.error(`SKIP ${file}: ${error.message}`);
  }
}

for (const file of files) {
  if (!textExtensions.has(extname(file).toLowerCase())) continue;
  let content = await readFile(file, 'utf8');
  for (const { oldRel, newRel } of conversions) {
    content = content.replaceAll(`/${oldRel}`, `/${newRel}`);
    content = content.replaceAll(oldRel, newRel);
  }
  await writeFile(file, content);
}

for (const { file } of conversions) await rm(file);
console.log(`Converted ${conversions.length} raster images to WebP and removed originals.`);
