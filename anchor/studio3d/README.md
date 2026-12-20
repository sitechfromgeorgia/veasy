# anchor/studio3d — studio-v1 anchor bake (Bob set + Three.js)

Offline authoring/bake lane for the vertical `studio-v1` anchor pack. **Never run on the production server.**
The studio set is modeled and exported with **Bob 0.1.10** (`bob-studio.pipe` -> `bob-studio.glb`);
Three.js r187 + headless Chrome (SwiftShader) + ffmpeg compose it with the Grab3D anchors, lighting,
calibrated mouth overlays and periodic camera motion.

## Files

| File | Role |
|---|---|
| `bob-studio.pipe` | Bob source for the studio set: 3x3 monitor wall/frame, walnut/charcoal anchor desk with brushed trim and cool LED inlay, floor/riser/back wall and side glow strips. Every Bob part is watertight. |
| `bob-studio.glb` | Bob-exported set scene consumed by `scene.html` (`/studio3d/bob-studio.glb`). |
| `scene.html` | Three.js scene: Bob set, Grab3D anchors, studio lights, blank abstract emissive video wall, calibrated face/mouth projection, 2D screen-space mouth overlay, 1080x1920 still renderer (`window.renderStill`). |
| `render.mjs` | Headless render of 4 shots x closed/mid/open stills, ffmpeg 2 s 30 fps H.264 loop encode + posters, manifest/README hashes, previews/contact sheet, ffprobe verification, `tt_shorts.anchor.pack_problems()` / `load_pack()` check. |
| `fetch-assets.json` + `fetch-assets.mjs` | Grab3D anchor URLs, sha256, sizes, licences and AI disclosures; fetches the two anchor GLBs into `.omp/shared3d`. |
| `licenses/grab3d_bw_LICENSE.txt` | Grab3D CC0 1.0 + AI-assisted disclosure from the Grab3D package. |
| `previews/` | Contact sheet (4 shots x 3 mouth states) and closed previews at 540x960 (outside the pack). |

## Run

```bash
# 1. rebuild the Bob studio set (Bob 0.1.10; MCP or CLI)
mcp__bob_eval @anchor/studio3d/bob-studio.pipe --out anchor/studio3d/bob-studio.glb --scene
# or: bob eval --scene --out anchor/studio3d/bob-studio.glb anchor/studio3d/bob-studio.pipe

# 2. fetch the two Grab3D anchors and bake with Three.js + ffmpeg
node anchor/studio3d/fetch-assets.mjs
npm install --prefix .omp/studio3d three@0.187.0 puppeteer-core@24   # or: npm install --prefix anchor/studio3d
node anchor/studio3d/render.mjs
```

`render.mjs` resolves `node_modules` from `anchor/studio3d/` first, then `.omp/studio3d/`. It expects Chrome at
`C:/Program Files/Google/Chrome/Application/chrome.exe` (edit `CHROME` if different) and `ffmpeg`/`ffprobe` on
`PATH` (baked with ffmpeg `9.0.1-full_build`, Node v26.13.1, Chrome headless SwiftShader WebGL2).

Outputs:
- `assets/anchor/studio-v1/**` (final pack: 4 shots x 3 loops + poster, `manifest.json`, `README.md` licence ledger)
- `anchor/studio3d/previews/**` (contact sheet + closed previews; not included in the pack)

## Result summary

- Shots: `a_monitor_push` (woman, monitor wall push), `a_desk_pan` (woman, desk/off-center pan),
  `b_monitor_pan` (man, monitor wall opposite pan), `b_desk_static` (man, desk centered closer).
- Format: vertical 1080x1920, 30 fps, 60 frames / 2.0 s per loop, H.264 yuv420p bt709 `-an`, CRF 20.
- Mouth states: closed/mid/open are a 2D screen-space overlay on the clean still at the raycast-calibrated lip
  point; identical camera/pose/lighting/ffmpeg motion across states of a shot.
- Set: **Bob** 3x3 monitor wall with blank UV-mapped abstract slate/blue-grey emissive video wall (no
  text/logo/map/facts), anchor desk with LED inlay, floor/riser/back wall; Grab3D anchors (CC0 1.0, AI-assisted
  disclosure) posed behind the desk; the man's orange tie/pocket square/buttons are neutralized to charcoal/slate
  by a UV mask on the suit accessories only.
- Licensing ledger and output hashes: see `assets/anchor/studio-v1/README.md` and `manifest.json`.
- Vertical only; horizontal 16:9 anchor shots are a later follow-up (`news-anchor --aspect horizontal` falls back
  to plain news with a warning).
- The rejected earlier Bob presenter studies remain under `anchor/bob/kit/` only; they are not part of the pack.
