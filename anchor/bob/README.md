# Bob anchor study — v2 (presenter polish)

Authoring lane: **`anchor/bob/**` only**. This is a **presenter/studio study**, not the shipped
pack. Production `assets/anchor/studio-v1` and `anchor/studio3d/**` were **not** modified by this
lane; the production studio set (`anchor/studio3d/bob-studio.pipe` → `bob-studio.glb`) is owned and
baked outside this folder.

## What is here

| path | what it is |
|---|---|
| `kit/anchors/anchor_a.pipe` | Woman presenter A: sleek boolean-cut bob, refined almond eyes with lids/lash/brows, sculpted nose loft, curved lip tubes, dark tailored blazer over light silk shell, silver drop earrings. `mouth = 0/1/2`, `t` blink parameter. |
| `kit/anchors/anchor_b.pipe` | Man presenter B: short side-parted boolean-cut crop, square-jawed loft head, sculpted nose/lips, light-grey tailored suit, white shirt V, slim dark tie, two buttons. `mouth = 0/1/2`, `t` blink parameter. |
| `kit/sets/desk_a.pipe` | News desk + panel backdrop wall + 2 wall-mounted monitors + blank paper stack + low mic. **Monitor screens are blank** neutral emissive slabs (no bars, text, facts, maps, photos). |
| `kit/sets/monitor_wall.pipe` | 3-monitor video wall (blank emissive screens) + wall reveal/battens/trim + same neutral desk/props. |
| `kit/lib/assemble_shots.py` | Composes anchors + sets + 4 periodic camera ideas into 12 `shots/vertical/<shot>/{closed,mid,open}.pipe` scripts. |
| `kit/shots/vertical/<shot>/` | 4 shot ideas kept: `a_monitor_push` (A, push_in), `a_desk_pan` (A, pan), `b_monitor_pan` (B, pan), `b_desk_static` (B, static); each 3 mouth states, byte-identical apart from `mouth = 0/1/2`/header. Master render block is 720×1280, spp 8, bounces 2, denoise, frames 1, seed 7, tonemap aces. |
| `export/anchor_a.glb`, `export/anchor_b.glb` | Clean rest-pose (`mouth = 0`) presenter scene GLBs exported via `mcp__bob_eval` with `scene: true` from `export/anchor_a.pipe` / `export/anchor_b.pipe` (geometry only; no set, camera or lights). glTF 2.0 binary magic verified; ~1.79 MB / ~1.62 MB. |
| `export/anchor_a.pipe`, `export/anchor_b.pipe` | Anchor scripts stripped at the look-dev marker (geometry only, no camera/lights/render); exact inputs for the GLB exports. |
| `kit/renders/v2/contact_sheet.png` | Presenter closed/mid/open contact sheet, 1080×1280: top row A, bottom row B; columns closed, mid, open. |
| `kit/renders/v2/shots_contact_sheet.png` | Shot closed/mid/open contact sheet, 1440×1920: rows closed/mid/open; columns `a_monitor_push`, `a_desk_pan`, `b_monitor_pan`, `b_desk_static`. |
| `kit/renders/v2/presenters/anchor_{a,b}_{closed,mid,open}.png` | Individual presenter-state previews (400×711 preview renders). |
| `kit/renders/v2/shots/<shot>_{closed,mid,open}.png` | Individual shot-state previews (400×711 preview renders, 720×1280 scripts). |
| `kit/renders/v2/eval_summary.txt` | Bob `eval` result line for every kit/export script. |

Anchors are neutral greyscale only (no client colours, text, logos, maps, photos, third-party
imagery or real-person likeness). Bob: version `0.1.10` (commit/licence not declared by the binary;
verify with Bob author before distributing the binary); generated output is own work.

## Head / mouth world bounds (Bob Z-up, metres, metres, degrees)

From `mcp__bob_eval` on the exported presenter scripts (`mouth = 0` rest pose). glTF is Y-up,
so importers convert Z-up → Y-up; use these Bob world coordinates as the source of truth.

| anchor | part | bbox_min (x,y,z) | bbox_max (x,y,z) |
|---|---|---|---|
| `a` | `head` | `[-0.140, -0.157, 1.550]` | `[0.140, 0.157, 1.884]` |
| `a` | `mouth_cav` | `[-0.02028, -0.1274, 1.587]` | `[0.02028, -0.1086, 1.591]` |
| `a` | `lip_upper` | `[-0.02989, -0.1347, 1.591]` | `[0.02989, -0.1210, 1.603]` |
| `a` | `lip_lower` | `[-0.02819, -0.1360, 1.571]` | `[0.02820, -0.1194, 1.585]` |
| `b` | `head` | `[-0.145, -0.156, 1.575]` | `[0.145, 0.156, 1.945]` |
| `b` | `mouth_cav` | `[-0.02408, -0.1221, 1.631]` | `[0.02408, -0.1019, 1.635]` |
| `b` | `lip_upper` | `[-0.03104, -0.1301, 1.635]` | `[0.03103, -0.1160, 1.647]` |
| `b` | `lip_lower` | `[-0.02908, -0.1304, 1.617]` | `[0.02908, -0.1146, 1.629]` |

Anchors face −Y; head/mouth centre x = 0. Full anchored bodies stand z = 0; torsos are hidden below
desk line (z ≈ 0.81) in shots.

## Checks run — 2026-12-20

- **Bob `eval` on every part, 18 scripts** (2 anchors, 2 sets, 12 shot state scripts, 2 export
  scripts): **0 failures**, `ok: true`, `warnings: null`, every part `watertight: true`,
  `components: 1`, `genus: 0`. Part counts: anchor A 32, anchor B 33, desk_a 20, monitor_wall 22,
  shots 52–55 parts, exports 32/33. Full lines: `kit/renders/v2/eval_summary.txt`.
- **GLB exports:** `anchor_a.glb` 1,789,116 bytes and `anchor_b.glb` 1,618,652 bytes; binary `glTF`
  header verified; exported from clean eval (`ok: true`). No rig/blend shapes/animation; rest pose
  only.
- **Previews:** all 20 PNGs in `renders/v2` written from Bob (`mcp__bob_render` preview + final
  preview states); both contact sheets built from those PNGs.
- **Monitor screens:** blank in both sets; no bars/text/facts/logo geometry remains.
- **Scope:** `git status` shows `anchor/bob/` untracked (our lane); `assets/anchor/studio-v1`
  manifest mtime is external (22:16) and was not written by this lane; `anchor/studio3d` was not
  written by this lane.

## Honest limitations (why this stays a study)

1. **Not broadcast-ready.** The owner rejected the primitive Bob faces as still cartoon/uncanny
   after several passes; this v2 is a modest improvement over v1 (no huge glasses, smaller
   recessed eyes, boolean-cut hair with curved hairlines, sculpted nose/lip curves, sloped
   shoulders, blank monitors), but the face remains a stylised loft/primitive sculpture. Lids read
   heavy/half-lidded, arms meet the torso at hard seams, lapels and collars are simple extruded
   panels, and B's short hair is still a smooth cap. Production uses refined Grab3D presenters
   instead.
2. **No delivered video loops.** The four shot ideas and periodic camera formulas exist in
   `kit/shots/vertical/`; each rendered PNG is a preview still (400×711 from 720×1280 scripts).
   Nothing here was encoded to MP4 for v2 and no manifest was regenerated (do **not** run
   `kit/lib/make_manifest.py` for this study; it writes the frozen v1 pack path).
3. **Rest-pose stills only.** Mouth states are 3-state static geometry (`closed/mid/open`); no
   lip-sync, no blink animation in renders (`blink`/`eye_open` remain t-driven parameters in the
   scripts for a future frame bake). GLBs are rest pose (`mouth = 0`) with no rig, bones, animation,
   textures or UVs.
4. **Monitors blank.** Screens are plain emissive neutral panels; no graphics, text or facts.
5. **Licence:** Bob 0.1.10 binary licence/commit are undeclared; generated output in this folder
   is own work, procedural only, neutral greyscale. No third-party models, images, fonts or maps
   were introduced here.
6. **Previous v1 folder untouched.** `assets/anchor/studio-v1/` remains whatever the orchestrator
   production pipeline wrote/baked; this lane did not overwrite it. The old `kit/lib/make_manifest.py`
   still targets v1 and is kept only for history.
