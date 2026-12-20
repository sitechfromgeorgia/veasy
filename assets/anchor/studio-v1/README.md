# Anchor studio pack — `studio-v1` (vertical, Bob studio set + Three.js bake)

Baked TV-news anchor studio pack for Veasy's news anchor layer. Wordless, eventless clips with no text,
logos, maps, facts, publisher photos or real-person likeness. `anchor_b`'s orange tie, pocket square and
buttons are recolored to restrained charcoal/slate in the renderer. Vertical only (`1080x1920`); horizontal
16:9 is a later follow-up.

## Pack contents

- `manifest.json` — manifest consumed by `tt_shorts/anchor.py` (`id: studio-v1`).
- `vertical/<shot>/{closed,mid,open}.mp4` — 2.0 s, 30 fps, 60 frames, H.264 yuv420p bt709, `-an`, 1080x1920.
- `vertical/<shot>/poster.png` — 1080x1920 closed-mouth poster (the closed still).
- `README.md` — this licence ledger and re-bake guide.

| Shot | Anchor | Studio | Camera | Motion (identical across mouth states) |
|---|---|---|---|---|
| `a_monitor_push` | `a` (woman, voice `anchor`) | `monitor_wall` | `push_in` | subtle periodic push-in out-and-back (zoom 1.000 → 1.026 → 1.000) |
| `a_desk_pan` | `a` (woman, voice `anchor`) | `desk_a` | `pan` | subtle lateral pan ±0.45% width at 1.024 zoom, 2 s sine |
| `b_monitor_pan` | `b` (man, voice `clear`) | `monitor_wall` | `pan` | reverse subtle lateral pan ±0.45% width at 1.024 zoom, 2 s sine |
| `b_desk_static` | `b` (man, voice `clear`) | `desk_a` | `static` | very subtle periodic push (zoom 1.000 → 1.011 → 1.000) |

All three mouth loops of one shot use the same camera, pose, lighting and ffmpeg motion filter; only the
2D screen-space mouth overlay differs (closed = thin seam, mid = modest opening, open = modest dark ellipse
with subtle lip/teeth shading). The mouth is placed at the raycast-calibrated lip point projected from the
head bone for each shot/camera, so switching loops at the same phase keeps body and camera continuous.

Studio set: Bob-modeled and Bob-exported set (`anchor/studio3d/bob-studio.pipe` -> `anchor/studio3d/bob-studio.glb`):
a 3x3 monitor wall with frame and blank emissive video wall, walnut/charcoal anchor desk with brushed trim and a
quiet cool LED inlay, floor/riser/back wall and side light strips. The video wall is UV-mapped with a restrained
slate/blue-grey abstract emissive graphic (soft light fields and bars; no text/logo/map/facts). Anchors are
Grab3D "Business Woman" (anchor `a`) and "Businessman" (anchor `b`), posed behind the desk with lowered arms
and slight head tilts. Lighting: warm soft key, cool fill/rim, ACES tone mapping, sRGB, PCF soft shadows, low
environment map.

## Licensing ledger

| Asset | Author | Licence | Source page | Direct URL | Source sha256 | Bytes |
|---|---|---|---|---|---|---|
| "Business Woman" (rigged GLB) | Grab3D | CC0 1.0 Universal | https://grab3d.com/models/characters/business-woman/ | https://grab3d.com/dl/business-woman-rigged/business-woman-rigged.glb | `56b7f7e3917760cb7b86aa8ef4011940431fd8d379264472955f47b45d2cff0a` | 13,989,296 |
| "Businessman" (rigged GLB) | Grab3D | CC0 1.0 Universal | https://grab3d.com/models/characters/businessman/ | https://grab3d.com/dl/businessman-rigged/businessman-rigged.glb | `f50a22d464f1a5a4d72422d5db5edd82b6f709c59d94789fc560e31c1bdff19b` | 12,498,476 |

**Pack licence:** CC0 1.0 (Grab3D anchors); Bob studio set authored for this project.

- **Grab3D CC0 attribution / AI disclosure:** both Grab3D anchors are CC0 1.0 (https://creativecommons.org/publicdomain/zero/1.0/legalcode). Their license file (`anchor/studio3d/licenses/grab3d_bw_LICENSE.txt`, from the Grab3D package) states: AI-assisted content — base mesh and textures generated with an AI image-to-3D tool (Meshy), then cleaned up, scaled, textured and checked in Blender. Grab3D attribution is optional under CC0 but recorded here.
- **Bob studio set:** authored for Veasy in `anchor/studio3d/bob-studio.pipe`, exported with Bob `0.1.10` to `anchor/studio3d/bob-studio.glb` (`studio_pipe_sha256` and `studio_glb_sha256` in `manifest.json`). No third-party set assets or licence obligations beyond the project's own code.
- **No publisher photos:** no publisher photos, maps, logos, text or real-person likenesses are included; all screen content is abstract, low-saturation neutral studio light fields.
- **Source GLBs are not committed to the pack:** only baked clips/posters/manifest/README live here. The Bob studio set source (`bob-studio.pipe` + `bob-studio.glb`) lives in `anchor/studio3d/`; the Grab3D anchors are fetched by `anchor/studio3d/fetch-assets.mjs` (+ `fetch-assets.json`) into `.omp/shared3d`.

## Renderer and tool versions

- Renderer scripts: `anchor/studio3d/render.mjs` (headless render + ffmpeg encode + manifest/README + validation) and `anchor/studio3d/scene.html` (Three.js scene and 2D mouth overlay). `anchor/studio3d/fetch-assets.mjs` fetches the source GLBs.
- Bob `0.1.10` (studio set `bob-studio.pipe` -> `bob-studio.glb`), Three.js `0.187.0`, puppeteer-core `24.43.1`, Chrome `Chrome/159.0.8154.110` headless (ANGLE/SwiftShader WebGL2), Node `v26.13.1`, ffmpeg/ffprobe `9.0.1-full_build`.
- Render: Three.js r187 WebGL 2 via headless Chrome (SwiftShader), ACESFilmic tone mapping, sRGB output, PCFSoftShadowMap, 1080x1920 stills; mouth overlay drawn on a 2D canvas after the clean WebGL still (fixed projected lip point per shot/camera, same size/place for closed/mid/open).
- Loop encode: ffmpeg `zoompan` from each still, 60 frames at 30 fps, H.264 yuv420p bt709 `-an`, CRF 20, `+faststart`.
- Bob studio set: modeled and exported with Bob `0.1.10` (`bob-studio.pipe` -> `bob-studio.glb`); `manifest.json` records the Bob version and pipe/GLB hashes. Presenters, lighting, mouth overlay and loop bake run in Three.js + ffmpeg; validator needs no schema accommodation.

## Output hashes and sizes

| File | Bytes | sha256 |
|---|---:|---|
| `vertical/a_desk_pan/closed.mp4` | 178,454 | `7b0e4799ab3a026317d2209bc712339b2fe8311e5e24917f407e52d1e7dfbdbd` |
| `vertical/a_desk_pan/mid.mp4` | 178,180 | `dd6794edbf2c1cec5d0d6b098d2cf56fccef1b30f11d6091ebcb9da8f2d555eb` |
| `vertical/a_desk_pan/open.mp4` | 178,647 | `2becf4d1860b5df41d688735b5b00a1cb4ec770235c51d0bdbe2435155c9e99a` |
| `vertical/a_desk_pan/poster.png` | 1,521,377 | `21ccae4276b35d62c9590d420af6bf6f64ee877069666ec48bbb3374ef3b7f52` |
| `vertical/a_monitor_push/closed.mp4` | 418,211 | `431b39c84e336a9bc8c51ec904865c9673be23b1e63b591ac7c91b25d9140a3f` |
| `vertical/a_monitor_push/mid.mp4` | 417,108 | `b705ae80e66f623537f5d632bc64278ec08bdbbf267007bf60b134eb4718cdcd` |
| `vertical/a_monitor_push/open.mp4` | 417,899 | `e5604a1b6629e397c5b48d1c4aeae33c6a8533b499ca883928c21fda7dddc80f` |
| `vertical/a_monitor_push/poster.png` | 1,783,300 | `e48c7f13b71b59a21b1edf1735d365578401a794e25f9630c62f2140d1db560b` |
| `vertical/b_desk_static/closed.mp4` | 409,693 | `2ab05f7f94d1f2bba31d1b936fd788da8413b5e5c1ae6ca48c5540815464615c` |
| `vertical/b_desk_static/mid.mp4` | 409,217 | `d89bb88765f7479d39f0c3d556da0dee0d1f60db958202624184105f3c3b0969` |
| `vertical/b_desk_static/open.mp4` | 408,929 | `557cbbb03bafb60e51daba0b308c0e56356e8ac9a85ca233f32218fbf7769d6d` |
| `vertical/b_desk_static/poster.png` | 2,036,107 | `94dc2465c4b4686673b433de882137ed63d2a2994a8b8acc24f01adfe8d2c4d9` |
| `vertical/b_monitor_pan/closed.mp4` | 213,160 | `35e1766ebd09d02e8d9c6abdc72bd4e586ca6a7063809acbdc6bd657ff3891e4` |
| `vertical/b_monitor_pan/mid.mp4` | 212,884 | `376cd5ab1fea62ad4afa36eb8c193c0978951abe9e14533d51a1634e651be82a` |
| `vertical/b_monitor_pan/open.mp4` | 212,451 | `834612c6a12f589538ada2f1a337421cbaee96779ce764d5c1120e8cf17ae924` |
| `vertical/b_monitor_pan/poster.png` | 1,832,117 | `69cf1a2718b88aae31d8e3729feaaea170b388f8475be3205b369fdea1d5db6d` |

Total media + manifest: 10,833,903 bytes.

## Re-bake instructions

1. Rebuild the Bob studio set from `anchor/studio3d/bob-studio.pipe` with Bob `0.1.10`: `mcp__bob_eval @anchor/studio3d/bob-studio.pipe --out anchor/studio3d/bob-studio.glb --scene` (or `bob eval --scene --out anchor/studio3d/bob-studio.glb anchor/studio3d/bob-studio.pipe`).
2. Fetch the two Grab3D anchor GLBs into `.omp/shared3d` and verify sha256: `node anchor/studio3d/fetch-assets.mjs` (JSON source manifest: `anchor/studio3d/fetch-assets.json`).
3. Install the offline renderer dependencies: `npm install --prefix .omp/studio3d three@0.187.0 puppeteer-core@24` (or `npm install --prefix anchor/studio3d`).
4. Ensure Chrome is at `C:/Program Files/Google/Chrome/Application/chrome.exe` (or edit `CHROME` in `render.mjs`) and `ffmpeg`/`ffprobe` are on PATH.
5. Run `node anchor/studio3d/render.mjs`. It re-renders the 12 stills, encodes the 12 loops + 4 posters, refreshes `assets/anchor/studio-v1` (manifest + this README + baked files), writes previews/contact sheet under `anchor/studio3d/previews/`, and validates with `tt_shorts.anchor.pack_problems()` / `load_pack()`.
6. Offline/dev machines only; production never runs this renderer. Horizontal 16:9 shots are not in this vertical pilot.

## Mouth overlay note

The source GLBs have no morph targets or jaw bone. Closed/mid/open are a controlled 2D screen-space overlay on
the rendered still: a subtle seam for closed, modest soft-edged dark ellipse for mid/open with faint lip and
teeth shading. The lip centre is calibrated from the posed face mesh and projected from the head bone per
shot/camera; all three states share the identical camera, pose, lighting, and loop frame phase. At full-shot
scale the face is ~12–18% of frame height (medium framing), keeping source hair/face texture edge artifacts
out of close-up view.
