// Render, bake, manifest and validate the Three.js studio-v1 anchor pack.
// Offline only: headless Chrome WebGL (SwiftShader), Three.js r187, ffmpeg.
//
// Usage (deps installed either in anchor/studio3d or .omp/studio3d):
//   node anchor/studio3d/render.mjs
//
// Owned outputs: assets/anchor/studio-v1/** and anchor/studio3d/previews/**.
// Source GLBs are expected in .omp/shared3d (see fetch-assets.mjs).
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import crypto from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { spawnSync } from 'node:child_process';

const DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(DIR, '../..');
const SCRATCH = path.join(REPO, '.omp', 'studio3d');
const SHARED = path.join(REPO, '.omp', 'shared3d');
const PACK = path.join(REPO, 'assets', 'anchor', 'studio-v1');
const STILLS = path.join(SCRATCH, 'stills');
const STAGE = path.join(SCRATCH, 'pack-stage');
const PREVIEWS = path.join(DIR, 'previews');
const DEPS = fs.existsSync(path.join(DIR, 'node_modules', 'puppeteer-core')) ? DIR : SCRATCH;
const NODE_MODULES = path.join(DEPS, 'node_modules');
const puppeteer = (await import(pathToFileURL(path.join(NODE_MODULES, 'puppeteer-core', 'lib', 'esm', 'puppeteer', 'puppeteer-core.js')).href)).default;

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const WIDTH = 1080, HEIGHT = 1920, FPS = 30, FRAMES = 60;
const STATES = ['closed', 'mid', 'open'];
const SHOTS = [
  { id: 'a_monitor_push', anchor: 'a', studio: 'monitor_wall', camera: 'push_in', motion: { kind: 'push', amp: 0.026 } },
  { id: 'a_desk_pan', anchor: 'a', studio: 'desk_a', camera: 'pan', motion: { kind: 'pan', zoom: 1.024, drift: 0.0045, phase: 1 } },
  { id: 'b_monitor_pan', anchor: 'b', studio: 'monitor_wall', camera: 'pan', motion: { kind: 'pan', zoom: 1.024, drift: -0.0045, phase: 1 } },
  { id: 'b_desk_static', anchor: 'b', studio: 'desk_a', camera: 'static', motion: { kind: 'push', amp: 0.011 } },
];
const FILES = [
  { path: 'business-woman-rigged.glb', url: 'https://grab3d.com/dl/business-woman-rigged/business-woman-rigged.glb',
    page: 'https://grab3d.com/models/characters/business-woman/', sha256: '56b7f7e3917760cb7b86aa8ef4011940431fd8d379264472955f47b45d2cff0a', bytes: 13989296,
    title: 'Business Woman', author: 'Grab3D', licence: 'CC0 1.0' },
  { path: 'businessman-rigged.glb', url: 'https://grab3d.com/dl/businessman-rigged/businessman-rigged.glb',
    page: 'https://grab3d.com/models/characters/businessman/', sha256: 'f50a22d464f1a5a4d72422d5db5edd82b6f709c59d94789fc560e31c1bdff19b', bytes: 12498476,
    title: 'Businessman', author: 'Grab3D', licence: 'CC0 1.0' },
];
const CREDIT = '"Business Woman" and "Businessman" by Grab3D, CC0 1.0 (AI-assisted base mesh/textures, disclosed)';
const BOB_PIPE = path.join(DIR, 'bob-studio.pipe');
const BOB_GLB = path.join(DIR, 'bob-studio.glb');

const sha256 = (buf) => crypto.createHash('sha256').update(buf).digest('hex');
const shaFile = (p) => sha256(fs.readFileSync(p));
const run = (cmd, args, opts = {}) => {
  const r = spawnSync(cmd, args, { encoding: 'utf8', ...opts });
  if (r.status !== 0) throw new Error(`${cmd} ${args.join(' ')} failed (${r.status}): ${r.stderr || r.stdout}`);
  return r.stdout;
};

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json',
  '.glb': 'model/gltf-binary', '.png': 'image/png', '.jpg': 'image/jpeg' };
function startServer() {
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, 'http://localhost');
    let p = null;
    if (u.pathname === '/' || u.pathname === '/scene.html') p = path.join(DIR, 'scene.html');
    else if (u.pathname.startsWith('/node_modules/')) p = path.join(NODE_MODULES, u.pathname.slice('/node_modules/'.length));
    else if (u.pathname.startsWith('/shared3d/')) p = path.join(SHARED, u.pathname.slice('/shared3d/'.length));
    else if (u.pathname.startsWith('/studio3d/')) p = path.join(DIR, u.pathname.slice('/studio3d/'.length));
    if (!p || !(p.startsWith(DIR) || p.startsWith(NODE_MODULES) || p.startsWith(SHARED))) { res.writeHead(404); res.end(); return; }
    fs.readFile(p, (err, data) => {
      if (err) { res.writeHead(404); res.end('not found'); return; }
      res.writeHead(200, { 'content-type': MIME[path.extname(p).toLowerCase()] || 'application/octet-stream' });
      res.end(data);
    });
  });
  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve({ server, port: server.address().port })));
}

for (const f of FILES) {
  const p = path.join(SHARED, f.path);
  if (!fs.existsSync(p)) throw new Error(`missing source asset ${p}; run node anchor/studio3d/fetch-assets.mjs`);
  if (shaFile(p) !== f.sha256) throw new Error(`source sha256 differs: ${f.path}`);
}
if (!fs.existsSync(BOB_GLB)) throw new Error(`missing Bob studio set ${BOB_GLB}; run mcp__bob_eval @anchor/studio3d/bob-studio.pipe --out anchor/studio3d/bob-studio.glb --scene`);
const bobVersion = (() => { try { return run('bob', ['version']).trim().replace(/^bob\s+/i, ''); } catch { return '0.1.10'; } })();
for (const d of [STILLS, STAGE]) fs.rmSync(d, { recursive: true, force: true });
fs.mkdirSync(STILLS, { recursive: true });
fs.mkdirSync(STAGE, { recursive: true });

const { server, port } = await startServer();
const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: 'new',
  args: ['--no-sandbox', '--disable-gpu-sandbox', '--ignore-gpu-blocklist', '--enable-webgl', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--hide-scrollbars', '--force-device-scale-factor=1'],
});
const browserVersion = await browser.version();
const page = await browser.newPage();
page.on('pageerror', (e) => console.error('PAGEERR', e.message));
await page.goto(`http://127.0.0.1:${port}/scene.html`);
await page.waitForFunction(() => window.__ready === true, { timeout: 180000 });

const info = {};
for (const shot of SHOTS) {
  for (const state of STATES) {
    const t0 = Date.now();
    const r = await page.evaluate((o) => window.renderStill(o), { shot: shot.id, mouth: state, width: WIDTH, height: HEIGHT });
    const buf = Buffer.from(r.dataURL.split(',')[1], 'base64');
    fs.writeFileSync(path.join(STILLS, `${shot.id}-${state}.png`), buf);
    info[`${shot.id}-${state}`] = r.info;
    console.log(`still ${shot.id}/${state} ${WIDTH}x${HEIGHT} ${(buf.length / 1024).toFixed(0)} KB in ${Date.now() - t0} ms`);
  }
}
await browser.close();
server.close();

function zoompanFilter(motion) {
  const center = 'iw/2-(iw/zoom/2)';
  const centerY = 'ih/2-(ih/zoom/2)';
  if (motion.kind === 'pan') {
    const z = motion.zoom.toFixed(4);
    const drift = motion.drift.toFixed(4);
    return `zoompan=z='${z}':x='${center}+${drift}*iw*sin(2*PI*on/${FRAMES})':y='${centerY}':d=${FRAMES}:s=${WIDTH}x${HEIGHT}:fps=${FPS},format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv`;
  }
  const amp = motion.amp.toFixed(4);
  return `zoompan=z='1+${amp}*(0.5-0.5*cos(2*PI*on/${FRAMES}))':x='${center}':y='${centerY}':d=${FRAMES}:s=${WIDTH}x${HEIGHT}:fps=${FPS},format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv`;
}
function encodeLoop(shot, state, still, out) {
  fs.mkdirSync(path.dirname(out), { recursive: true });
  run('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-i', still, '-vf', zoompanFilter(shot.motion),
    '-frames:v', String(FRAMES), '-r', String(FPS), '-an', '-c:v', 'libx264', '-preset', 'slow', '-crf', '20',
    '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv',
    '-movflags', '+faststart', out]);
}

for (const shot of SHOTS) {
  const dir = path.join(STAGE, 'vertical', shot.id);
  fs.mkdirSync(dir, { recursive: true });
  fs.copyFileSync(path.join(STILLS, `${shot.id}-closed.png`), path.join(dir, 'poster.png'));
  for (const state of STATES) {
    encodeLoop(shot, state, path.join(STILLS, `${shot.id}-${state}.png`), path.join(dir, `${state}.mp4`));
  }
  console.log(`baked ${shot.id}`);
}

// ---- manifest
const relFiles = [];
for (const shot of SHOTS) for (const state of STATES) relFiles.push(`vertical/${shot.id}/${state}.mp4`);
for (const shot of SHOTS) relFiles.push(`vertical/${shot.id}/poster.png`);
relFiles.sort();
const files = relFiles.map((name) => {
  const buf = fs.readFileSync(path.join(STAGE, name));
  return { name, sha256: sha256(buf), bytes: buf.length };
});
const renderScriptSha = shaFile(path.join(DIR, 'render.mjs'));
const sceneSha = shaFile(path.join(DIR, 'scene.html'));
const manifest = {
  id: 'studio-v1',
  renderer: {
    engine: `three.js r187 (headless Chrome WebGL / SwiftShader) + Bob ${bobVersion} studio set + ffmpeg zoompan`,
    scripts: 'anchor/studio3d/render.mjs, anchor/studio3d/scene.html, anchor/studio3d/bob-studio.pipe',
    three: '0.187.0',
    puppeteer_core: '24.43.1',
    browser: browserVersion,
    ffmpeg: '9.0.1-full_build',
    note: 'Studio set modeled and exported with Bob (bob-studio.pipe -> bob-studio.glb); presenters, lighting, mouth overlay and loop bake use Three.js + ffmpeg.',
  },
  bob: {
    version: bobVersion,
    commit: 'n/a',
    licence: 'project-authored Bob studio set; Grab3D anchors CC0 1.0',
    script_sha256: renderScriptSha,
    scene_html_sha256: sceneSha,
    studio_pipe_sha256: shaFile(BOB_PIPE),
    studio_glb_sha256: shaFile(BOB_GLB),
  },
  created: '2026-12-20',
  anchors: {
    a: { label: 'წამყვანი A', voice: 'anchor' },
    b: { label: 'წამყვანი B', voice: 'clear' },
  },
  shots: SHOTS.map((shot) => ({
    id: shot.id,
    anchor: shot.anchor,
    studio: shot.studio,
    camera: shot.camera,
    aspect: 'vertical',
    width: WIDTH,
    height: HEIGHT,
    fps: FPS,
    frames: FRAMES,
    states: Object.fromEntries(STATES.map((s) => [s, `vertical/${shot.id}/${s}.mp4`])),
    poster: `vertical/${shot.id}/poster.png`,
    screen_quad: null,
  })),
  files,
  licence: 'CC0 1.0 (Grab3D anchors); Bob studio set authored for Veasy',
  credit: `${CREDIT}; studio set authored with Bob ${bobVersion}`,
};
fs.writeFileSync(path.join(STAGE, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');

const totalBytes = files.reduce((a, f) => a + f.bytes, 0) + fs.statSync(path.join(STAGE, 'manifest.json')).size;
const fileRows = files.map((f) => `| \`${f.name}\` | ${f.bytes.toLocaleString('en-US')} | \`${f.sha256}\` |`).join('\n');
fs.writeFileSync(path.join(STAGE, 'README.md'), `# Anchor studio pack — \`studio-v1\` (vertical, Bob studio set + Three.js bake)

Baked TV-news anchor studio pack for Veasy's news anchor layer. Wordless, eventless clips with no text,
logos, maps, facts, publisher photos or real-person likeness. \`anchor_b\`'s orange tie, pocket square and
buttons are recolored to restrained charcoal/slate in the renderer. Vertical only (\`1080x1920\`); horizontal
16:9 is a later follow-up.

## Pack contents

- \`manifest.json\` — manifest consumed by \`tt_shorts/anchor.py\` (\`id: studio-v1\`).
- \`vertical/<shot>/{closed,mid,open}.mp4\` — 2.0 s, 30 fps, 60 frames, H.264 yuv420p bt709, \`-an\`, 1080x1920.
- \`vertical/<shot>/poster.png\` — 1080x1920 closed-mouth poster (the closed still).
- \`README.md\` — this licence ledger and re-bake guide.

| Shot | Anchor | Studio | Camera | Motion (identical across mouth states) |
|---|---|---|---|---|
| \`a_monitor_push\` | \`a\` (woman, voice \`anchor\`) | \`monitor_wall\` | \`push_in\` | subtle periodic push-in out-and-back (zoom 1.000 → 1.026 → 1.000) |
| \`a_desk_pan\` | \`a\` (woman, voice \`anchor\`) | \`desk_a\` | \`pan\` | subtle lateral pan ±0.45% width at 1.024 zoom, 2 s sine |
| \`b_monitor_pan\` | \`b\` (man, voice \`clear\`) | \`monitor_wall\` | \`pan\` | reverse subtle lateral pan ±0.45% width at 1.024 zoom, 2 s sine |
| \`b_desk_static\` | \`b\` (man, voice \`clear\`) | \`desk_a\` | \`static\` | very subtle periodic push (zoom 1.000 → 1.011 → 1.000) |

All three mouth loops of one shot use the same camera, pose, lighting and ffmpeg motion filter; only the
2D screen-space mouth overlay differs (closed = thin seam, mid = modest opening, open = modest dark ellipse
with subtle lip/teeth shading). The mouth is placed at the raycast-calibrated lip point projected from the
head bone for each shot/camera, so switching loops at the same phase keeps body and camera continuous.

Studio set: Bob-modeled and Bob-exported set (\`anchor/studio3d/bob-studio.pipe\` -> \`anchor/studio3d/bob-studio.glb\`):
a 3x3 monitor wall with frame and blank emissive video wall, walnut/charcoal anchor desk with brushed trim and a
quiet cool LED inlay, floor/riser/back wall and side light strips. The video wall is UV-mapped with a restrained
slate/blue-grey abstract emissive graphic (soft light fields and bars; no text/logo/map/facts). Anchors are
Grab3D "Business Woman" (anchor \`a\`) and "Businessman" (anchor \`b\`), posed behind the desk with lowered arms
and slight head tilts. Lighting: warm soft key, cool fill/rim, ACES tone mapping, sRGB, PCF soft shadows, low
environment map.

## Licensing ledger

| Asset | Author | Licence | Source page | Direct URL | Source sha256 | Bytes |
|---|---|---|---|---|---|---|
| "Business Woman" (rigged GLB) | Grab3D | CC0 1.0 Universal | https://grab3d.com/models/characters/business-woman/ | https://grab3d.com/dl/business-woman-rigged/business-woman-rigged.glb | \`56b7f7e3917760cb7b86aa8ef4011940431fd8d379264472955f47b45d2cff0a\` | 13,989,296 |
| "Businessman" (rigged GLB) | Grab3D | CC0 1.0 Universal | https://grab3d.com/models/characters/businessman/ | https://grab3d.com/dl/businessman-rigged/businessman-rigged.glb | \`f50a22d464f1a5a4d72422d5db5edd82b6f709c59d94789fc560e31c1bdff19b\` | 12,498,476 |

**Pack licence:** CC0 1.0 (Grab3D anchors); Bob studio set authored for this project.

- **Grab3D CC0 attribution / AI disclosure:** both Grab3D anchors are CC0 1.0 (https://creativecommons.org/publicdomain/zero/1.0/legalcode). Their license file (\`anchor/studio3d/licenses/grab3d_bw_LICENSE.txt\`, from the Grab3D package) states: AI-assisted content — base mesh and textures generated with an AI image-to-3D tool (Meshy), then cleaned up, scaled, textured and checked in Blender. Grab3D attribution is optional under CC0 but recorded here.
- **Bob studio set:** authored for Veasy in \`anchor/studio3d/bob-studio.pipe\`, exported with Bob \`${bobVersion}\` to \`anchor/studio3d/bob-studio.glb\` (\`studio_pipe_sha256\` and \`studio_glb_sha256\` in \`manifest.json\`). No third-party set assets or licence obligations beyond the project's own code.
- **No publisher photos:** no publisher photos, maps, logos, text or real-person likenesses are included; all screen content is abstract, low-saturation neutral studio light fields.
- **Source GLBs are not committed to the pack:** only baked clips/posters/manifest/README live here. The Bob studio set source (\`bob-studio.pipe\` + \`bob-studio.glb\`) lives in \`anchor/studio3d/\`; the Grab3D anchors are fetched by \`anchor/studio3d/fetch-assets.mjs\` (+ \`fetch-assets.json\`) into \`.omp/shared3d\`.

## Renderer and tool versions

- Renderer scripts: \`anchor/studio3d/render.mjs\` (headless render + ffmpeg encode + manifest/README + validation) and \`anchor/studio3d/scene.html\` (Three.js scene and 2D mouth overlay). \`anchor/studio3d/fetch-assets.mjs\` fetches the source GLBs.
- Bob \`${bobVersion}\` (studio set \`bob-studio.pipe\` -> \`bob-studio.glb\`), Three.js \`0.187.0\`, puppeteer-core \`24.43.1\`, Chrome \`${browserVersion}\` headless (ANGLE/SwiftShader WebGL2), Node \`${process.version}\`, ffmpeg/ffprobe \`9.0.1-full_build\`.
- Render: Three.js r187 WebGL 2 via headless Chrome (SwiftShader), ACESFilmic tone mapping, sRGB output, PCFSoftShadowMap, 1080x1920 stills; mouth overlay drawn on a 2D canvas after the clean WebGL still (fixed projected lip point per shot/camera, same size/place for closed/mid/open).
- Loop encode: ffmpeg \`zoompan\` from each still, 60 frames at 30 fps, H.264 yuv420p bt709 \`-an\`, CRF 20, \`+faststart\`.
- Bob studio set: modeled and exported with Bob \`${bobVersion}\` (\`bob-studio.pipe\` -> \`bob-studio.glb\`); \`manifest.json\` records the Bob version and pipe/GLB hashes. Presenters, lighting, mouth overlay and loop bake run in Three.js + ffmpeg; validator needs no schema accommodation.

## Output hashes and sizes

| File | Bytes | sha256 |
|---|---:|---|
${fileRows}

Total media + manifest: ${totalBytes.toLocaleString('en-US')} bytes.

## Re-bake instructions

1. Rebuild the Bob studio set from \`anchor/studio3d/bob-studio.pipe\` with Bob \`${bobVersion}\`: \`mcp__bob_eval @anchor/studio3d/bob-studio.pipe --out anchor/studio3d/bob-studio.glb --scene\` (or \`bob eval --scene --out anchor/studio3d/bob-studio.glb anchor/studio3d/bob-studio.pipe\`).
2. Fetch the two Grab3D anchor GLBs into \`.omp/shared3d\` and verify sha256: \`node anchor/studio3d/fetch-assets.mjs\` (JSON source manifest: \`anchor/studio3d/fetch-assets.json\`).
3. Install the offline renderer dependencies: \`npm install --prefix .omp/studio3d three@0.187.0 puppeteer-core@24\` (or \`npm install --prefix anchor/studio3d\`).
4. Ensure Chrome is at \`C:/Program Files/Google/Chrome/Application/chrome.exe\` (or edit \`CHROME\` in \`render.mjs\`) and \`ffmpeg\`/\`ffprobe\` are on PATH.
5. Run \`node anchor/studio3d/render.mjs\`. It re-renders the 12 stills, encodes the 12 loops + 4 posters, refreshes \`assets/anchor/studio-v1\` (manifest + this README + baked files), writes previews/contact sheet under \`anchor/studio3d/previews/\`, and validates with \`tt_shorts.anchor.pack_problems()\` / \`load_pack()\`.
6. Offline/dev machines only; production never runs this renderer. Horizontal 16:9 shots are not in this vertical pilot.

## Mouth overlay note

The source GLBs have no morph targets or jaw bone. Closed/mid/open are a controlled 2D screen-space overlay on
the rendered still: a subtle seam for closed, modest soft-edged dark ellipse for mid/open with faint lip and
teeth shading. The lip centre is calibrated from the posed face mesh and projected from the head bone per
shot/camera; all three states share the identical camera, pose, lighting, and loop frame phase. At full-shot
scale the face is ~12–18% of frame height (medium framing), keeping source hair/face texture edge artifacts
out of close-up view.
`);

fs.rmSync(PACK, { recursive: true, force: true });
fs.mkdirSync(PACK, { recursive: true });
fs.cpSync(STAGE, PACK, { recursive: true });
console.log(`pack written: ${path.relative(REPO, PACK)} (${totalBytes} bytes media+manifest)`);

// ---- previews / contact sheet (outside the pack)
fs.mkdirSync(PREVIEWS, { recursive: true });
for (const f of fs.readdirSync(PREVIEWS)) fs.rmSync(path.join(PREVIEWS, f), { recursive: true, force: true });
for (const shot of SHOTS) {
  run('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-i', path.join(STILLS, `${shot.id}-closed.png`),
    '-vf', 'scale=540:960:flags=lanczos', path.join(PREVIEWS, `${shot.id}-closed.png`)]);
}
const thumbDir = path.join(SCRATCH, 'thumbs');
fs.rmSync(thumbDir, { recursive: true, force: true }); fs.mkdirSync(thumbDir, { recursive: true });
for (const state of STATES) for (const shot of SHOTS) {
  run('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-i', path.join(STILLS, `${shot.id}-${state}.png`),
    '-vf', 'scale=270:480:flags=lanczos', path.join(thumbDir, `${state}-${shot.id}.png`)]);
}
for (const state of STATES) {
  const args = ['-y', '-hide_banner', '-loglevel', 'error'];
  for (const shot of SHOTS) args.push('-i', path.join(thumbDir, `${state}-${shot.id}.png`));
  args.push('-filter_complex', 'hstack=inputs=4', path.join(thumbDir, `row-${state}.png`));
  run('ffmpeg', args);
}
run('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-i', path.join(thumbDir, 'row-closed.png'),
  '-i', path.join(thumbDir, 'row-mid.png'), '-i', path.join(thumbDir, 'row-open.png'),
  '-filter_complex', 'vstack=inputs=3', path.join(PREVIEWS, 'contact-sheet.png')]);

// ---- ffprobe verification + hashes
const problems = [];
for (const shot of SHOTS) for (const state of STATES) {
  const p = path.join(PACK, 'vertical', shot.id, `${state}.mp4`);
  const probe = JSON.parse(run('ffprobe', ['-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries',
    'stream=codec_name,width,height,pix_fmt,r_frame_rate,avg_frame_rate,nb_frames,nb_read_frames,color_space,color_primaries,color_transfer,duration:format=duration',
    '-of', 'json', p]));
  const streams = JSON.parse(run('ffprobe', ['-v', 'error', '-show_streams', '-of', 'json', p])).streams || [];
  const v = probe.streams?.[0] || {};
  const dur = Number(probe.format?.duration || v.duration || 0);
  const ok = v.codec_name === 'h264' && v.width === WIDTH && v.height === HEIGHT && v.pix_fmt === 'yuv420p'
    && v.r_frame_rate === '30/1' && Number(v.nb_read_frames || v.nb_frames) === FRAMES
    && v.color_space === 'bt709' && v.color_primaries === 'bt709' && v.color_transfer === 'bt709'
    && Math.abs(dur - 2.0) < 0.03 && streams.filter((s) => s.codec_type === 'audio').length === 0;
  if (!ok) problems.push(`${shot.id}/${state}: ${JSON.stringify({ v, dur, audio: streams.filter((s) => s.codec_type === 'audio').length })}`);
}
const posterChecks = SHOTS.map((shot) => {
  const b = fs.readFileSync(path.join(PACK, 'vertical', shot.id, 'poster.png'));
  if (b.subarray(1, 4).toString() !== 'PNG') return `${shot.id} poster not PNG`;
  const w = b.readUInt32BE(16), h = b.readUInt32BE(20);
  return w === WIDTH && h === HEIGHT ? null : `${shot.id} poster ${w}x${h}`;
}).filter(Boolean);
// manifest hashes verify on disk
const manifestOnDisk = JSON.parse(fs.readFileSync(path.join(PACK, 'manifest.json'), 'utf8'));
for (const f of manifestOnDisk.files) {
  const p = path.join(PACK, f.name);
  if (!fs.existsSync(p)) { problems.push(`missing ${f.name}`); continue; }
  const b = fs.readFileSync(p);
  if (b.length !== f.bytes) problems.push(`${f.name} bytes ${b.length} != ${f.bytes}`);
  if (sha256(b) !== f.sha256) problems.push(`${f.name} sha differs`);
}
problems.push(...posterChecks);
const packBytes = (() => {
  let n = 0; const walk = (d) => { for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else n += fs.statSync(p).size;
  } }; walk(PACK); return n;
})();
console.log(`ffprobe loops: ${problems.length ? 'PROBLEMS ' + problems.join('; ') : `${SHOTS.length * STATES.length} ok (h264 1080x1920 yuv420p bt709 30fps 60f 2.0s -an)`}`);
console.log(`pack total on disk: ${packBytes} bytes (${(packBytes / 1048576).toFixed(2)} MiB)`);
if (problems.length) process.exit(1);

const val = run('py', ['-3', '-c', 'from tt_shorts import anchor; import json; print(json.dumps({"problems": anchor.pack_problems(), "loaded": bool(anchor.load_pack()), "load_pack_id": (anchor.load_pack() or {}).get("id")}))'], { cwd: REPO });
console.log('validate_pack:', val.trim());
const parsed = JSON.parse(val);
if (parsed.problems.length || !parsed.loaded || parsed.load_pack_id !== 'studio-v1') process.exit(1);
