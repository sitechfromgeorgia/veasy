// Fetch the open-licensed source GLBs into .omp/shared3d and verify sha256.
// Usage: node anchor/studio3d/fetch-assets.mjs
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(DIR, '../..');
const DEST = path.join(REPO, '.omp', 'shared3d');
const manifest = JSON.parse(fs.readFileSync(path.join(DIR, 'fetch-assets.json'), 'utf8'));
const sha = (buf) => crypto.createHash('sha256').update(buf).digest('hex');
fs.mkdirSync(DEST, { recursive: true });
for (const a of manifest.assets) {
  const out = path.join(DEST, a.file);
  if (fs.existsSync(out) && sha(fs.readFileSync(out)) === a.sha256) {
    console.log(`ok (cached) ${a.file} ${sha(fs.readFileSync(out))}`);
    continue;
  }
  console.log(`fetching ${a.url}`);
  const r = await fetch(a.url, { headers: { 'user-agent': 'Veasy-anchor-studio3d/1.0' } });
  if (!r.ok) throw new Error(`${a.url}: HTTP ${r.status}`);
  const buf = Buffer.from(await r.arrayBuffer());
  if (sha(buf) !== a.sha256) throw new Error(`${a.file}: sha256 mismatch (${sha(buf)})`);
  fs.writeFileSync(out, buf);
  console.log(`saved ${a.file} ${buf.length} bytes ${a.sha256}`);
}
console.log('source assets ready in', path.relative(REPO, DEST));
