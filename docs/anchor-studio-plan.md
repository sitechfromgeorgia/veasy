# Plan: Bob 3D news anchor studio + vertical/horizontal output

Status: **vertical anchor pilot implemented** (2026-12-20): `tt_shorts/anchor.py`, `formats/news-anchor.json`,
`assets/anchor/studio-v1`, hooks, checks and tests are in place. The studio set is now modeled and exported with
**Bob 0.1.10** (`anchor/studio3d/bob-studio.pipe` -> `bob-studio.glb`); the 1080p bake composes it with the Grab3D
anchors and mouth overlays in Three.js + ffmpeg. A separate Bob lane (`anchor/bob/kit`) is polishing the presenter
models after the first cartoon look was rejected. Horizontal profile exists for regular renders and
`news-anchor --aspect horizontal` falls back to plain news until a 16:9 anchor pack is baked.
Owner request: add a Tbilisi.Today TV-bulletin layer made with Bob (3D modeler + CPU path tracer):
studio greeting, hand-off to Veasy's news scenes, sign-off/outro, Georgian speech, simple to trigger for every
new story through Veasy. Bob is also the **authoring tool for the 3D kit**: studio set pieces, two anchors with
different looks, camera moves, desk/monitors/TV and props, so new looks are built by editing short Bob scripts and
re-baking selected shots, not by modifying the engine. Videos must not all look the same: a news "direction"
(anchor shot, studio, camera, phrases) joins Veasy's existing variety system and news brushes, so an agent can
create stories on different topics simply. Production constraint: the tbilisi.today agent server has a weak CPU and
RAM that must be left to video rendering. Both **vertical (9:16)** and **horizontal (16:9)** output must be planned.

Related repo docs: `CLAUDE.md`, `ROADMAP.md`, `docs/plan-v2.md`, `docs/next.md`.

---

## 1. Decisions at a glance

1. **Use pre-baked Bob studio/anchor loops (option A), never Bob at render time.**
   - Bob bakes a small neutral look-dev set once, outside the production server.
   - A story uses the cached loops plus normal Veasy TTS/alignment; no Bob binary, WSL, GPU, or path tracer on
     the tbilisi.today server.
   - Per-story work is limited to: a 3-8 s ffmpeg assembly of an anchor clip from cached loops, normal TTS, and
     the normal Remotion/HyperFrames render. The anchor assembly is cached by voice/timing hash.
2. **Keep one narration and voice track.** The anchor lines are code-owned text inserted into `story["narration"]`
   and `story["scenes"]`, so captions, scene timing, beats, checks, QA and both engines work unchanged.
   Voice: existing approved Gemini preset `anchor` (`tt_shorts/voices.py`); `edge` stays preview-only and queue
   keeps preview renders `held`.
3. **No pre-roll scene.** `swipe.py`/`opening_problems` require the hook readable at frame 0 and
   `engine.structure_problems` requires scene 0 = `hook`. The anchor greeting is drawn **over the existing hook
   scene**; the hook text is still on screen at frame 0. A code-only `anchor` scene (sign-off) is inserted
   **immediately before the existing `end` card**.
4. **Writer never writes anchor lines.** Brand pack owns the greeting/hand-off/sign-off phrases; code owns their
   placement and validates them under the same news/Georgian rules as the writer's narration.
5. **Opt-in format, not a change to default `news`.** `programs/news.json` and the default `news` format stay as
   they are. A new format key `anchor: "off" | "bob-studio"` and a format `news-anchor` are chosen per job.
6. **No per-story Bob renders.** Bob has no rigging, lip-sync, TTS, LLM, or text layout. Mouth movement is a
   simple closed/mid/open frame sequence driven by word timings + audio RMS in Python/ffmpeg.
7. **Vertical and horizontal are explicit profiles, not width/height tweaks.** Vertical `1080x1920` stays
   byte-for-byte the existing layout. Horizontal `1920x1080` gets its own profile, safe zones, scene layouts,
   caption geometry, probe rules, golden stills, and Bob anchor framing.
8. **Unreviewed-news safety default.** First anchor jobs end `held` for a person (extend the existing queue review
   tier beyond HyperFrames) until the owner approves a calibration set; see § 5 for N13.
9. **Bob builds reusable 3D models/sets, but production plays baked shots.** The Bob kit keeps anchors, studio
   sets, desks, monitors/TV, props and camera paths as separate `.pipe` models and composites only the selected
   **approved shots** into the asset pack (see § 3.1 and § 8). Adding a set, anchor look or camera move is an
   authoring change; the server only receives the updated pack.
10. **Two anchors with different looks.** Generic `anchor_a` and `anchor_b`: distinct silhouettes/hair/wardrobe
    (neutral pack-safe materials, no real-person likeness, no client colors). Each has its own approved Georgian
    voice preset (planned: A -> `anchor`, B -> `clear`, both in `voices.py` APPROVED; no new TTS track). One anchor
    presents one story; a co-anchor shot is a later pack option, not MVP.
11. **Variety is extended, not bypassed.** One story gets a curated anchor shot (anchor + studio set + camera)
    chosen least-used per brand through `variety.py`, with history in `$VEASY_HOME/veasy.db`; existing hook,
    motif, enter, transition, music, theme and director choices remain. Anchor fields are conditional, so the
    default `news` fingerprint/novelty guard is not changed (see § 8.2).
12. **Monitors only show safe content.** Bob clips carry no text, no facts, no publisher photos and no real maps.
    Monitors/TV in MVP show only neutral abstract motion/emissive surfaces (no story claim). A story-specific
    monitor inset is a later static-camera feature using existing checked story media under N13/label rules;
    moving-camera shots never get dynamic overlays.
13. **Easy agent trigger and news direction.** A single format `news-anchor` (plus `--aspect horizontal` later)
    activates all anchor/stage/variety machinery; `news-anchor` examples/demos across topics (politics, city,
    economy, culture, transport, etc.) and updated `options`/skills document it. `programs/news.json` stays
    unchanged and the writer never manages Bob, shots, voices or anchor text.

---

## 2. Current flow and hard constraints (evidence)

Current pipeline (`tt_shorts/engine.py`, `props.py`, `speech.py`, `queue.py`):

```
source -> story JSON (writer; text fields only)
       -> props.build(): brand pack, voice + word timings (speech.py), media/assets, timing, captions,
                         scene props, probe, motion rules
       -> Remotion NewsShort (or HyperFrames compose lane)
       -> mp4 + ffmpeg mix (voice, music, sfx)
       -> QA (engine.qa_file), package
```

Constraints found in the repo that the plan must preserve:

- **Opening/swipe rule** (`tt_shorts/swipe.py`, `opening_problems`): frame 0's hook band must have readable ink;
  the hook is scene 0. A separate anchor scene before the hook would break this. See § 3.3.
- **Single voice/caption timeline** (`tt_shorts/props.py:build`, `speech.py:voice`, `speech.scene_frames`,
  `captions.py:layout`): `story["narration"]` is one voice track; scenes start at exact `at` words; captions are
  laid out once from all words. Adding a second anchor voice track would fork timing/captions/mix for little
  benefit. Insert code-owned words into the one narration instead.
- **Baked clips / queue** (`tt_shorts/plates.py`): queue never bakes; a missing clip is a warning, never a lost
  video; cached masters live under `$VEASY_HOME/cache/...`; clips are drawn only from local files.
- **Local media only / no render-time AI** (`tt_shorts/assets.py`, `remotion/src/media.tsx`): engines draw local
  files, never URLs; AI media is off (`media/ai.py` disabled); every illustrative image has the pack's
  `strings.illustrative` label and obey N13. Do not reuse the story `assets` ledger for engine-owned studio
  chrome; keep the anchor pack in its own ledger/manifest.
- **News rules are hard rules** (`tt_shorts/news_check.py`): N1 scene allowlist/no opinion; N2 numbers in sources;
  N3 quotes verbatim; N4 no relative days; N5 sensitive stories skipped; N6 date/sources code-owned; N10/N11
  pictograms/marks; N12 agree/outlet sides; N13 imagery/illustration/crime/deaths/AI off. Anchor phrases and the
  anchor scene must pass the same checks.
- **Brand pack law** (`brands/tbilisi-today/brand.json`, `tt_shorts/brand.py`, `remotion/src/brand.ts`):
  FiraGO only; packed colors via live bindings; accent only for dot/active state/button, never text; source and
  time always on screen; `light` theme is `allowed:false` for tbilisi.today and must stay refused on renders;
  safe zone: scene text ends y=1380, captions end y=1552, below y=1100 nothing right of x=940.
- **Two engines** (`tt_shorts/compose.py`, `formats.py`): `engine` is director -> program -> format -> pack ->
  remotion; composed films have a review tier (`queue.review_hold`) and locked chrome (`CHROME_VERSION`).
- **Weak production server** (`ops/install.sh`): the server installs Python/Node/Remotion/ffmpeg; anything new on
  the server needs the owner's OK. Do not add Bob, WSL, extra browsers, or a background baking service there.
  Rendering is already the CPU/RAM bottleneck (`speech.workers()`, one queue worker per machine).

---

## 3. Anchor architecture (vertical first)

### 3.1 What Bob bakes (offline, on a dev/bake machine)

Bob is Linux-only; on Windows use WSL for baking only. Production server never runs Bob. Bob is the **3D authoring
tool**: it models the anchors, studio sets, desks, monitors/TV, props and camera paths, checks each part, and
path-traces the approved **shots**. The engine consumes a small, deterministic, wordless, eventless pack.

**Studio kit (models and composites):**
- **Anchors:** `anchor_a` and `anchor_b` (different silhouettes/hair/wardrobe/accessories; neutral grey/ink
  materials so no client color or real-person likeness is baked in). Shared geometry parts: head, torso, eyes,
  mouth/jaw states; later a greeting/nod/gesture pose variant. Each anchor can be revisited independently.
- **Studio sets:** e.g. `desk_a` (news desk + backdrop), `monitor_wall` (2-3 framed monitors/TV behind the
  anchor), `window_side` (city-light/abstract window), plus optional floor/lighting variants. Sources live under
  `anchor/bob/kit/{anchors,sets,props}/`; a shot script composes set + anchor + camera. No text, logo, map,
  photo or story claim is ever modelled into the set; monitors are framed emissive surfaces with neutral
  abstract motion (lights, bars, soft moving motif) only.
- **Cameras:** loop-safe slow moves in the shot script, e.g. `push_in` (out-and-back loop), `pan_left/right`
  (periodic drift), `crane_float`; keep motion subtle so DOM chrome/captions stay fixed and readable. Do not use
  the program-only `one-take` camera for `news` (`variety.one_take_ok` returns false); studio camera motion lives
  inside the backdrop clip only.
- **Shots (the unit Veasy picks):** a shot = one approved `(anchor, studio, camera, aspect)` composite, e.g.
  `a_monitor_push`, `a_desk_pan`, `b_monitor_pan`, `b_desk_static`. Do **not** bake the full cartesian product;
  `tools/bake_anchor.py --shots ...` bakes only the curated list in the manifest. Start MVP with ~4 shots per
  aspect (both anchors, two sets/cameras), expand later by adding shots to the pack.

**Per-shot master set** (grey/neutral, no brand colors, no text, no publisher imagery):

| Asset (inside one shot) | Purpose | Frame | Duration / rate |
|---|---|---|---|
| `closed.mp4` | mouth closed / idle loop | 1080x1920 (9:16) and 1920x1080 (16:9) | 2.0 s seamless/periodic loop, 30 fps |
| `mid.mp4` | mouth half open | same | 2.0 s, 30 fps |
| `open.mp4` | mouth open | same | 2.0 s, 30 fps |
| `poster.png` | plan/fallback/still | same | 1 frame each aspect |

All three mouth loops in one shot/aspect must share **identical camera path, body/head/blink motion, studio and
lighting**; only the mouth/jaw geometry differs. That lets a synced clip switch loops at the same loop phase with
no jump in the body or camera. Use a periodic/seamless camera path (first and last poses match) and deterministic
seed; run Bob `eval`/`inspect` on each part (watertight, single component, expected genus, bbox), keep `.pipe`
scripts and hashes. A 4-shot pack x 3 states x 2 aspects is ~1440 frames at 2 s/30 fps; this is a one-time offline
bake, not a server cost.

Bake process:
- Scripts: `anchor/bob/kit/...` plus `tools/bake_anchor.py` (Bob CLI/MCP eval + render wrapper). Export frames as
  Y4M or PNG sequence, not GIF; convert with ffmpeg to H.264 yuv420p, bt709, `-an`, deterministic preset/crf, no
  audio. GIF only for quick previews; GLB may be exported for authoring/preview but is not used by the video lane.
- After bake, run the same grey→canvas/ink tone mapping as `plates.tone_filter` / `plates.tone_clip`
  (`tt_shorts/plates.py`) for the pack's allowed theme(s). One grey master serves every pack/theme; Bob never
  contains a client palette. Do not put the accent color in the clip; the DOM dot/active state/button carries it.
- If a 1080p path-traced frame is too expensive, preview at a lower internal resolution/fps and get owner sign-off;
  do not silently ship a blurry master. Bake only final approved shots; bake one shot first as a visual pilot.

**Monitors/TV:** in MVP they are part of the set (neutral abstract motion, no words, no factual graphics). Later, a
**static-camera** monitor shot may include a tracked `screen_quad` in the manifest so Remotion can composite an
already-approved story media file/motif into that rectangle; that inset is then story imagery, so it must obey N13
(label, crime/deaths refusal), `assets` ledger and source credits. Never put story text/facts into a Bob render,
and never attempt the overlay on a moving camera shot without per-frame tracking (not planned).

Later (not MVP): gesture loops (`greet`, `nod`, `emphasis`), blink-only idle, a co-anchor two-shot variant, and
greeting/sign-off phrase packs. All are chosen least-used per brand through `variety.py` so videos do not open the
same way (owner rule: "1000 videos in one style is no good").

### 3.2 Asset pack, server distribution and ledger

A pack has `<pack-id>/manifest.json` with a curated `shots` list (no invalid cross-product at runtime):
```json
{
  "id": "studio-v1",
  "bob": {"version": "...", "commit": "...", "licence": "verify and record", "script_sha256": "..."},
  "created": "2026-12-20",
  "anchors": {
    "a": {"label": "წამყვანი A", "voice": "anchor"},
    "b": {"label": "წამყვანი B", "voice": "clear"}
  },
  "shots": [
    {"id": "a_monitor_push", "anchor": "a", "studio": "monitor_wall", "camera": "push_in",
     "aspect": "vertical", "width": 1080, "height": 1920, "fps": 30, "frames": 60,
     "states": {"closed": "vertical/a_monitor_push/closed.mp4",
                "mid": "vertical/a_monitor_push/mid.mp4",
                "open": "vertical/a_monitor_push/open.mp4"}},
    {"id": "a_desk_pan", "anchor": "a", "studio": "desk_a", "camera": "pan", "aspect": "horizontal",
     "width": 1920, "height": 1080,
     "states": {"closed": "horizontal/a_desk_pan/closed.mp4",
                "mid": "horizontal/a_desk_pan/mid.mp4",
                "open": "horizontal/a_desk_pan/open.mp4"}, "screen_quad": null}
  ],
  "files": [{"name": "vertical/a_monitor_push/closed.mp4", "sha256": "...", "bytes": 0}],
  "licence": "own", "credit": null
}
```
The exact shape is finalized in code (`tt_shorts/anchor.py` validates it like a pack); every file referenced
must have a `sha256` and a measured byte size, and each shot must list all three mouth states for its aspect.
- **Distribution:** keep the pack under `assets/anchor/<pack-id>/` and commit it if the total is small (target
  ≤10 MB; use efficient x264). With 2 anchors x sets/cameras x 3 state loops x 2 aspects the pack may exceed that;
  in that case publish one pinned release artifact and install it once with an owner-approved
  `ops/install.sh --anchor` / checksum verification, never bake it on the server. Git pull or one-time install is
  the only server change; `engine doctor` reports `anchor pack: present/absent`.
- **Runtime cache:** toned clips and per-story synced clips go under `$VEASY_HOME/cache/anchor/<hash16>/` using
  `store.py` (`anchor_dir`); old pure cache is garbage-collected like plates. The immutable pack itself is not
  deleted by `gc`. Record pack source, Bob version/licence, script hash and output sha256 in the pack manifest
  (`assets/anchor/README.md` is the licensing ledger). Do not add these to each story's `assets` list or present
  them as a story picture; they are code-owned studio chrome (open N13 question in § 6).
- **No server dependencies:** no Bob/WSL/3D runtime, no network download at render, no new daemon. First use of a
  pack/theme may run a tiny ffmpeg tone pass once; cache it.

### 3.3 Per-story pipeline

New module `tt_shorts/anchor.py`; keep `programs/news.json` unchanged.

**`anchor.apply(story, fmt, brand)`** (pure, idempotent copy; applied before checks, before voice, and before props build):
1. Return unchanged when `fmt["anchor"] == "off"`, the brand pack has no valid `anchor` config, `program` is not
   `news` in MVP, the story is refused for imagery (`news_check.no_imagery(story)`: crime family or deaths), or
   the pack/cache is unavailable. Return a warning, never fail the video.
2. Pick an **anchor shot for this story and aspect** from the manifest's allowed shots via
   `variety.pick_anchor_shot(brand, story, shots, aspect, allowed)` (least used per brand, deterministic tie by
   story id, same story re-render keeps its pick). The picked shot supplies anchor id/studio/camera and the anchor
   voice mapping. Store them in the code-owned marker; do not expose them to the writer.
3. Validate pack phrases: no digits (`N2`), no `N4` relative days, no `N1` evaluative stems, no quotes/claims
   words, no outlet names/sides (`N12`), and no text that would fail the pack's `say`/kaeasy rules.
4. Prepend intro (greeting + hand-off) to `story["narration"]`: hook stays scene 0 and its visual hook text is
   still frame 0. Insert sign-off words immediately before `end["at"]`; insert the code-owned scene
   `{"type":"anchor","at":"<sign-off first words>","code":"anchor"}` immediately before `end`.
5. Mark code-owned anchor placement (`story["anchor"] = {"pack": "...", "fmt": "bob-studio", "shot": "...",
   "anchor": "...", "voice": "...", ...}`); if applied again, detect the marker/scene and do nothing. Writer
   cannot set `anchor`/`code`; strip/overwrite if found.
6. `speech.scene_frames` still anchors all scenes; `retain.swipe`/outro can drop `end` for overlay/loop if asked,
   but MVP format uses `outro: "card"`.

**Voice:** one continuous narration. The picked anchor selects its approved pack voice preset (planned:
`anchor_a` -> `anchor`/Rasalgethi, `anchor_b` -> `clear`/Iapetus; both are in `tt_shorts/voices.py` `APPROVED` and
use the `NEWS` style; validate the preset exists for the brand via `voices.known()`/brand `voices`). Same
`speech.voice` cache key `${engine}|${voice}|${style}|${spoken}`; `edge` preview only (queue already holds
preview). No second TTS track and no extra mix. The spoken line URL/sign-off uses code/pack data and must be
validated to avoid digits/relative days; date/sources still come from data (`N6`). The story's family voice does
not override an anchor voice; when anchor is off, existing family selection is unchanged.

**Mouth-synced clip assembly** (`anchor.for_props`):
- Compute a state track for the anchor time ranges from the built `words` + audio RMS (10-15 Hz window, attack
  and release smoothing; silence → closed, speech energy → mid/open with deterministic alternation floor).
- For each anchor segment (hook intro range, sign-off scene range), select frames from the cached `closed/mid/open`
  loops at the same modulo loop phase, encode a short `anchor-intro-<hash>.mp4` / `anchor-outro-<hash>.mp4`
  with ffmpeg `-an`, H.264 yuv420p, bt709, low CPU settings (`-preset veryfast`, single thread, short duration).
  Cache hash = master pack hashes + aspect + state track + duration. Re-renders with the same voice are free.
- Copy the local clip to the render's `public/anchor/...` only for that render. No per-story Bob, no external
  network.

**Remotion:**
- New `remotion/src/Anchor.tsx`: full-bleed local `OffthreadVideo muted` **of the picked shot** under the existing
  canvas scrim/fade pattern from `media.tsx`; keep the pack's header/date/time/category, footer/sources/link,
  captions and ticker unchanged. Hook component draws the anchor backdrop behind its existing text; the hook
  box/text stays readable at frame 0 and probe passes contrast. New `scenes/anchor.tsx` draws the sign-off studio
  backdrop with no story text (captions remain at the caption safe position). Keep the anchor's face/subject
  inside safe zones and never behind captions/footer. Monitor/TV pixels come only from the baked neutral shot in
  MVP; no story overlay.
- No text inside the Bob clip; all visible words are DOM text, measured by the probe. Use the pack's
  `strings.illustrative` policy per § 6/open decision.
- HyperFrames later: add a compose block/template drawing the same local muted `<video>` under locked chrome;
  facts remain DOM variables; horizontal profile handled separately. MVP format pins `engine: "remotion"`.

**Formats / trigger:**
```json
{
  "label": "ამბავი: სტუდიოს წამყვანი",
  "about": "News with cached Bob studio anchor: greeting over the hook, sign-off before the end card.",
  "anchor": "bob-studio",
  "outro": "card",
  "engine": "remotion",
  "min_seconds": 18,
  "max_seconds": 55
}
```
Add `anchor` to `formats.py` `OPTIONAL`/validation (`"off" | "bob-studio"`), built-in or `formats/news-anchor.json`.
The format supplies no fixed voice: the picked anchor does. Trigger per story:
`queue add --source tbilisi-today --ref <ref> --format news-anchor` (or `ops/daily.py` selects the format).
`programs/news.json` remains `format: "news"`, `publish: auto`.

**Brand pack config** (validated in `brand.py`; test in `tests/test_brand.py`):
```json
"anchor": {
  "label": "სტუდიოს წამყვანი",
  "anchors": {
    "a": {"voice": "anchor"},
    "b": {"voice": "clear"}
  },
  "shots": ["a_monitor_push", "a_desk_pan", "b_monitor_pan", "b_desk_static"],
  "intro": ["მოგესალმებით. გადავიდეთ მთავარ ამბავზე."],
  "outro": ["გმადლობთ ყურადღებისთვის. დეტალები ვებგვერდზეა."]
}
```
The exact Georgian copy, allowed anchors/shot subset and voice mapping are the pack owner's, not engine code; a
brand pack without `anchor` never gets the presenter. Validate every preset with `voices.known()` and the pack's
own `voices`; reject unknown/empty shot ids and invalid moods at load time. Templates have no client name/color
in `tt_shorts/`. No date/number interpolation in MVP. Validate all phrases and test a story with anchor through
`check_story`. A pack may carry more than one intro/outro phrase variant; choose the least-used one with the same
variety history (recorded with the shot) so 1000 videos do not all say the same greeting.

**Queue/check/render:**
- `queue.process`: load `fmt` before check; call `anchor.apply` on the written story before `engine.check_story`
  (pass format/profile); persist only the writer's story or a deterministic working copy as today; include
  `anchor`/aspect in the job id/format override. Cache-miss/refused anchor → plain news render + warning.
- `engine.check/plan/still/probe/render` accept/forward the format/profile consistently; `check_story` validates
  injected narration and anchor scene under `news_check`, `ka_check`, kaeasy, timing/captions.
- Extend `queue.review_hold` so anchor jobs can be held for review using the existing formats/programs `review`
  policy (`always` default until owner sets `until:<n>` approved in a row); do not silently auto-publish a new
  synthetic presenter on day one.

### 3.4 Tests / checks to add
- `tests/test_anchor.py`: idempotent apply; prepends/moves narration without shifting scene 2's `at`; skips on
  crime/deaths/missing pack; fused phrases have no N2/N4/N1/N12 violations; cache fallback leaves story valid.
- `tests/test_formats.py`/`test_brand.py`: anchor/format/brand validation; every anchor voice maps to an allowed
  preset; every pack shot exists in the manifest and has all three mouth states for the requested aspect.
- `test_catalog.py`, `test_scenes.py`, `test_engine.py`, `test_news_check.py`: new code-only brush/scene allowlist
  only with `code: "anchor"`; writer cannot emit it; `engine options` lists format/scenes/anchors.
- `test_variety.py`: least-used anchor shot selection over a run uses each shot/anchor/studio/camera evenly,
  same story re-render keeps picks, and non-anchor news history/fingerprints are unchanged; pack phrase choices
  balance too if multiple phrases exist.
- Remotion `tsc`; `engine selftest` golden fixture for anchor (update only deliberate goldens); `engine probe`
  with anchor stills; QA opening-ink on frame 0; a seeded-defect fixture in `tests/fixtures/review/` if any new
  visual check is added. Ensure no new check rule without a fixture.

---

## 4. Vertical and horizontal output

### 4.1 Current state
Everything assumes `1080x1920`:
- Remotion: `Root.tsx` Composition width/height, `brand.ts` constants `W/H/SIDE/SCENE_TOP/SCENE_BOTTOM/CAPTION_BOTTOM/RAIL_X`, derived constants in scene modules (`scenes/index.tsx`, `plate.tsx`, `media.tsx`, `Slide.tsx`).
- Python: `captions.py` `W/RAIL_X/BAND/MAX_W/CAPTION_BOTTOM`, `probe.py` constants from `brand.ts` + `MIN_PX`/`RAIL_Y`, `flash.py` grid `(27,48)`, `eyes.py` size check `(1080,1920)`, `motion_rules.py` bounds `1080x1920`, `engine.py` QA size check, `compose.py` `W,H,SIDE` and HTML viewport, `media/screenshot.py` `WIDTH,HEIGHT`, `package.py`/`Slide.tsx` carousel/cover, `frame_md.py` type ramp, `gallery.py`.
- Brand law currently encodes vertical safe zones (scene text ends y=1380, captions y=1552, rail x=940).

Do not simply change constants or render vertical and crop. Horizontal needs its own layout geometry and per-scene responsive behaviour.

### 4.2 Profile model

Add `tt_shorts/profile.py` and `remotion/src/profile.ts`:
```python
PROFILES = {
  "vertical": {"aspect": "9:16", "W": 1080, "H": 1920, "SIDE": 64,
               "SCENE_TOP": 248, "SCENE_BOTTOM": 1380, "CAPTION_BOTTOM": 1552, "RAIL_X": 940, "RAIL_Y": 1100},
  "horizontal": {"aspect": "16:9", "W": 1920, "H": 1080, "SIDE": 96,
                 "SCENE_TOP": 160, "SCENE_BOTTOM": 800, "CAPTION_BOTTOM": 920,
                 "CAPTION_LEFT": 96, "CAPTION_RIGHT": 1824, "RAIL_X": None, "RAIL_Y": None},
}
```
Horizontal numeric bands above are a **proposed starting point**, to be calibrated with the probe and approved
stills; horizontal has no Shorts like/share rail. Keep vertical values exact. Profile is carried in props
(`props.profile`), format result JSON, job id/overrides and output metadata. Format key:
`aspect: "vertical" | "horizontal"` (default `vertical`); `formats.validate` rejects anything else. Built-in
formats stay vertical; `news-anchor` defaults vertical; `news-horizontal`/`news-anchor` + `--aspect horizontal` is
an override (record it in the job id; output filename adds `-16x9` only when non-default so existing vertical
names do not change). No extra vertical-only branch in stories.

**Live bindings, not import-time constants.** In Remotion, `brand.ts` already makes colors live because components
must read per-render values; profile constants need the same treatment (`applyProfile(profile)` before render,
read `W/H/...` inside components). Any top-level derived value (`const INNER = W - 2*SIDE`, `MID`, `ORIGIN`, fixed
arrays sized in px) must move inside the component or be recomputed from the active profile. This is a real refactor,
not a search/replace. Use a theme/profile hook or getters; keep vertical output identical.

### 4.3 Horizontal layout rules (proposed)

- Header: logo/date/category at top, rule across width; footer: source line/URL/brand line at bottom. Chrome
  stays pack law.
- Scene band: ~640 px tall (vs 1132 px vertical); most vertical cards become **two-column** or horizontal cards
  (headline left, visual/items right; items/points in columns; charts wider than tall; maps 16:9). Each brush
  component gets a profile-aware layout or a horizontal variant; use the probe and golden stills to verify.
- Captions: bottom-center/left within `CAPTION_BOTTOM`, max line width wider than vertical; same page/roll/keyword
  designs and same Python layout (`captions.layout(..., profile=...)`); no diagonal/rail assumptions.
- Anchor: separate Bob master framing per aspect (not a crop of 9:16). Horizontal anchor sits left/center-left,
  hook headline panel right; vertical anchor sits upper-center above the hook text; both keep face and text in
  safe zones. Per-story synced clips are keyed by aspect.
- Scene components must not draw text outside the horizontal scene band, over captions, or over the footer.
  `probe.py` rules take the profile constants (`band`, `captions`, `frame`, `overflow`, `glyph`, `font`, `size`,
  contrast, optional rail); `motion_rules` bounds take profile; `flash.GRID` derives from W/H; `eyes.py` expected
  frame size/safe box per profile; `engine.qa_file` accepts the profile's W/H.
- `Root.tsx`: `NewsShort` composition gets `calculateMetadata` returning width/height/fps/duration from props
  profile; `defaultProps` stays vertical. `Slide.tsx` remains 4:5 (`1080x1350`) and uses its own profile/vertical
  layout; cover/package respects the video orientation.
- HyperFrames: `compose.py` HTML viewport/CSS and locked chrome generated from profile; bump `CHROME_VERSION`
  when horizontal chrome changes; compose probe/lint/check accepts the profile. Horizontal HyperFrames can be a
  later phase after Remotion.
- Golden/still/contact-sheet/probe/QA: add horizontal fixture stories and goldens; `engine selftest` checks both
  profiles; never update vertical goldens for a horizontal-only change.

### 4.4 Phased rollout (keeps risk/CPU low)

1. **Phase 0 — Studio kit + approved anchor shots (dev/WSL only)**
   - Verify Bob licence, pin version; model `anchor_a`/`anchor_b`, 2-3 studio sets (desk, monitor wall, optional
     window), monitor props and camera paths under `anchor/bob/kit/`; write `tools/bake_anchor.py`, pack
     manifest/ledger.
   - Bake a visual pilot shot first; owner approves stills. Then bake ~4 curated shots per aspect (both anchors,
     two sets/cameras) x 3 mouth loops; pack/release; no production server changes.
2. **Phase 1 — Vertical anchor format + variety (MVP, ~7-10 dev days)**
   - `anchor.py`, brand `anchor` config (2 anchors/voices/phrases/shot subset), format `news-anchor`, code-only
     brush/scene, shot picker + history migration in `variety.py`, Remotion hook/anchor scenes with picked shot,
     ffmpeg sync clip, queue check/apply, review hold, fallback, tests + stills/golden. Ship vertical only if
     horizontal master is not ready; CPU impact on server = one short ffmpeg clip per story, cached.
3. **Phase 2 — Profile abstraction + horizontal core news (~5-10 dev days)**
   - `profile.py`/`profile.ts`; probe/captions/flash/eyes/motion/engine/QA/profile parameters; hook, points, stat,
     quote, sources, sign, end + anchor horizontal layouts; 2-3 horizontal fixture stories; golden/probe; format
     `aspect` override; package cover/srt/vtt/teaser. Anchor horizontal framing uses the same pack.
4. **Phase 3 — Remaining brushes + HyperFrames + polish (1-2 weeks)**
   - All 45 brushes responsive/horizontal layouts; HyperFrames chrome/block/profile; package carousel for
     horizontal; gesture packs, extra studio cameras and optional static-shot monitor overlay; calibration and
     optional removal of review hold.

**Budget estimate:** studio kit + vertical anchor with two anchors/variety ~7-10 days after bake; horizontal core
~5-10 days; full horizontal/HyperFrames/brushes ~1-2 weeks. Total ~4-5 weeks for a complete, checked
implementation, much less for a vertical-only pilot.

---

## 5. News / brand / safety checklist

- **N1**: anchor scene is presenter chrome, never an opinion/take scene; add to `news_check.SCENE_TYPES` only with
  code-owned `code: "anchor"`; hook remains writer hook; no evaluative words in pack lines.
- **N2/N3/N4**: code-owned lines contain no digits, quotes or relative days; validate both at pack load and
  runtime; date/sources stay data (N6). If a future pack line mentions a fact/number, it must be bound to
  source-checked data, never free text.
- **N5**: sensitive stories remain skipped before writing.
- **N10/N11/N12**: no signs/pictograms/marks from anchor; no outlet names/sides in anchor lines; no icons in
  anchor clip (3D render has no text/icons).
- **N13**: anchor is code-owned studio chrome, not an event illustration and not in story `assets`/`show` ledger;
  no publisher photos, no story content rendered into 3D. **Open owner decision:** whether a synthetic presenter
  counts as illustrative imagery under N13. Safe default until decided: draw the pack's `strings.illustrative`
  label on anchor segments, disable anchor for `news_check.no_imagery` (crime/deaths), and hold initial jobs for
  review. Never present the clip as event footage; template avoids `CLAIMS` words.
- **Brand law**: pack colors live; lighter/toned clip restricted to canvas→ink line; no accent in clip; FiraGO for
  all text; source and time always visible; theme `allowed:false` refused on render; anchor face/text stay in
  safe zones and clear of captions/footer/platform UI; no shadows/outlines added by DOM; respect brand
  `design` rules.
- **Unreviewed publishing**: anchor off/fallback on pack/cache/Bob unavailability; queue never bakes; only local
  verified files; probe/opening-ink/flash/motion/QA remain; `review` hold until calibration; cache hashes and
  manifest sha256 checked before use; no network at render.
- **Weak server**: Bob never installed/run on tbilisi.today server; no WSL/GPU; anchor pack is a one-time git or
  checksum-verified install; per-story clip assembly is short, single-thread, cached; queue's one worker remains;
  no extra browser/render daemon. `engine doctor` checks pack presence but never downloads.

---

## 6. Risks and open questions

1. **N13 classification** of a synthetic 3D presenter in auto-published news — owner decision needed (label?
   crime/deaths allowed? review threshold).
2. **Brand vs path-traced shading**: brand law is flat, no shadows; heavy 3D lighting may look off-brand. Mitigate
   with neutral/flat materials, tone-line grading, and owner-approved stills before final bake.
3. **Uncanny mouth state sequence**: Bob has no rigging/lip-sync; simple audio-envelope states can look robotic.
   Mitigate with 3 states, smoothing, short clips, stylized presentation, and calibration; do not promise true
   lip-sync.
4. **Bake cost** at 1080p/1920p CPU path tracing: one-time offline; fall back to approved lower internal
   resolution/fps or simplified geometry rather than slowing the server.
5. **Frame-0 hook** must stay readable with anchor backdrop: verify `opening_problems` and probe stills; keep hook
   text in DOM and in front.
6. **Horizontal scope**: every scene component and probe/golden/package/compose constant assumes vertical; this
   is the biggest code refactor. Do it as profiles + per-brush layouts, not naive constant substitution; calibrate
   horizontal bands and safe zones with actual stills.
7. **Anchor voice** should it always use the mapped anchor voice (`anchor`/`clear`) or follow the family voice?
   MVP maps anchor A/B to approved presets; owner can later choose other approved voices while keeping one track.
8. **Pack distribution**: commit small pack in git vs pinned release artifact — measure final size/checksum.
9. **Review threshold** (`always` vs `until:<n>`) and whether anchor is allowed for crime/deaths after calibration.
10. **Studio shot count/bake cost**: 4 shots x 3 states x 2 aspects is ~1440 path-traced frames; approve a pilot
    shot and pack size before baking all. Do not let the production server ever bake.
11. **Two-anchor identity/likeness**: labels/wardrobe must not resemble a real presenter or use a client color;
    owner approves the two looks and voice pairing.
12. **Monitors**: MVP neutral abstract motion only; decide later whether static-camera story-media inset is worth
    the N13/label/tracking work; never add free text/facts or publisher photos.

---

## 7. Concrete files/functions to touch or add (implementation map)

| Area | Files / functions |
|---|---|
| Anchor module | new `tt_shorts/anchor.py` (`apply`, `for_props`, `problems`, `refusal`, `pick_shot`/`assemble_clip`, manifest/validation) |
| Studio kit / bake | new `anchor/bob/kit/{anchors,sets,props}/*.pipe`, `anchor/bob/kit/shots/*.pipe`, `tools/bake_anchor.py`, `assets/anchor/<pack>/manifest.json` + `README.md` |
| Variety | `tt_shorts/variety.py` (`pick_anchor_shot`, `record` new columns, `report`, conditional/optional fingerprint fields), tests/test_variety.py |
| Formats/brand | `tt_shorts/formats.py` (`anchor`, `aspect` keys/validation; `FORMATS/news-anchor.json`), `tt_shorts/brand.py` (`anchor` block incl. anchors/shots), `brands/tbilisi-today/brand.json` |
| Brush/scene | new `brushes/anchor.json`; `tt_shorts/catalog.py` code-only writer exclusion; `tt_shorts/news_check.py` `SCENE_TYPES`; `tt_shorts/programs.py` allowed only with `code` |
| Pipeline | `tt_shorts/engine.py` (`structure_problems`, `check_story`, `render_story`, `render_any`, `qa_file`, `probe`, `plan`), `tt_shorts/props.py` (`build`, `_scene`, `mix_audio` unchanged), `tt_shorts/queue.py` (`process`, `review_hold`, job id) |
| Remotion | new `remotion/src/Anchor.tsx`; `scenes/anchor.tsx`; edit `scenes/index.tsx`, `NewsShort.tsx` (hook backdrop), `types.ts`, `Root.tsx`, `brand.ts`/`profile.ts`, `Captions.tsx`, scene components |
| Python layout/checks | new `tt_shorts/profile.py`; edit `probe.py`, `captions.py`, `flash.py`, `eyes.py`, `motion_rules.py`, `engine.py` QA, `compose.py`, `media/screenshot.py`, `package.py`, `frame_md.py`, `gallery.py` (as needed) |
| Docs/skills | `skills/veasy:formats`, `veasy:make-video`, `veasy:write-script` (code-only anchor scene + topic demos), `engine options` list, `ops/install.sh --anchor` optional, `docs/next.md` brief when ready |
| Tests | new `tests/test_anchor.py`, `tests/test_profile.py`; extend `test_catalog.py`, `test_scenes.py`, `test_engine.py`, `test_news_check.py`, `test_formats.py`, `test_brand.py`, `test_variety.py`, `test_geo.py` (horizontal map), golden/review fixtures |

Verification checklist for implementation (from `CLAUDE.md`):
`python -m unittest discover -s tests`; `(cd remotion && npx tsc --noEmit)`; `python -m tt_shorts.engine selftest`
(and `--update` only for intended goldens); `engine probe <story> --look all`; visual stills in both aspects; a
real voice anchor render, not only `edge` row; inspect the first frame and captions/safe zones on the video.

---

## 8. Expanded studio brief: Bob models, two anchors, monitors, variety and the news direction

This section records the owner's expanded brief (2026-12-20): Bob is wanted to **build the studio** — camera
movement, two presenters with different looks, desk/monitors/TV and set dressing — so the news direction in Veasy
is rich and varied, and an agent can create stories on many topics easily without all videos looking the same.

### 8.1 Bob is the 3D kit workshop; the engine only consumes shots

Authoring tree (nothing here is needed on the production server):

```
anchor/bob/kit/
  anchors/anchor_a/        head, torso, hair/wardrobe, eyes, mouth states, blinks
  anchors/anchor_b/        a different silhouette/look
  sets/desk_a/             news desk, backdrop, floor
  sets/monitor_wall/       wall + 2-3 framed monitors/TV (blank/abstract screens)
  sets/window_side/        optional city/abstract window set
  props/                   desk props, monitor frames, lamps (wordless, no logos/maps/photos)
  shots/v1/                composites: one (anchor, studio, camera, aspect) per .pipe script
tools/bake_anchor.py       calls Bob eval/inspect + render, checks hashes, writes pack manifest
assets/anchor/studio-v1/   approved baked pack + manifest.json + README.md licensing ledger
```

- Bob models/checks each reusable part (`eval`/`inspect`: watertight, pieces, bbox) and path-traces **composites**.
  Each composite is one approved shot (e.g. `a_monitor_push`, `a_desk_pan`, `b_monitor_pan`, `b_desk_static`)
  with its three mouth-state loops. Shots, not the cartesian product, are the runtime units.
- Changing a set, adding a monitor, a new camera move or a new wardrobe/look = edit Bob `.pipe` script(s) on a
  dev/WSL machine, bake pilot stills for owner approval, run `tools/bake_anchor.py --shots ...`, replace the pack.
  **No engine/Remotion code change is needed** for an already-supported dimension (anchor/studio/camera/voice);
  the manifest drives `variety` and the renderer. `engine doctor` verifies hashes and reports pack version.
- Do not bake Bob output on the tbilisi.today server. The server only gets the approved pack (small git payload or
  one pinned release artifact) and runs a short ffmpeg state assembly per story.
- Two anchors: `anchor_a` and `anchor_b` must read as two different presenters (e.g. different hair silhouette,
  jacket/wardrobe shape, glasses/accessory, posture), not the same model recoloured. Keep materials within the
  pack's neutral canvas/ink line; no client color, no real-person likeness, no brand logo. Accessories/wardrobe
  may vary per shot in later packs. Each has its approved voice mapping (`a -> anchor`, `b -> clear` planned).
  A co-anchor two-shot (both on set) is a future pack/shot variant requiring separate idle/active loops or a
  second character layer; not in the MVP.

### 8.2 Variety: anchor shots, plus existing choices, without touching default news

Veasy already rotates seven style dimensions (`variety.py`: hook/motif/enter/transition/music/theme/director;
`weasy.db` history; `choose()` re-rolls too-close plans before paid voice; `pick_plate`/`pick_plate_layout` show
the least-used pattern). Add an anchor dimension the same way:

- **Pick:** `variety.pick_anchor_shot(brand, story, shots, aspect, allowed=None)` reads `veasy.db` history, picks
  the least-used (ties by `crc32(story|...)`) among the pack's/brand's allowed shots for the aspect; same story
  keeps its earlier pick. Optional two-stage balance: choose least-used anchor first, then least-used shot among
  that anchor's allowed shots, so both presenters and studio/camera pairings appear evenly. Shot metadata
  (`anchor`, `studio`, `camera`) is recorded for reporting.
- **History:** add a `MIGRATIONS` entry for columns on the `variety` row (e.g. `anchor_shot`, `anchor_id`,
  `studio`, `camera`, phrase variant), write them in `record()` (after a successful render, same as other picks)
  and show the shares/distinct counts in `report()`. Existing rows remain readable; no change to old defaults.
- **Timing:** pick the shot in `anchor.apply` **before** `speech.voice` is called, just as `variety.choose` runs
  before paid TTS. The shot determines the anchor voice and loop files; a re-render returns the stored pick.
- **Novelty guard:** do not simply add anchor fields with `None` to global `FIELDS`: `similarity()` counts equal
  values, so every non-anchor news video would appear to share more fields and could trigger re-rolls. Keep the
  default `FIELDS`/`WEIGHTS`/`TOO_CLOSE` for non-anchor news unchanged. Add an anchor-scoped fingerprint/assess
  (e.g. `ANCHOR_FIELDS`: anchor shot, anchor, studio, camera + the existing active style fields) used only
  against anchor-format history rows, with its own calibrated warning/re-roll threshold; warnings never fail a
  video. This mirrors the existing separate `COMPOSED_FIELDS` precedent.
- **Phrases/gestures:** pack intro/outro variants (and later `greet`/`nod` loops) are picked least-used in the
  same record so every video does not open identically. If the pack has only one phrase, it simply uses it.
- **Tests:** extend `tests/test_variety.py` (CLAUDE rule: checks a run uses every option evenly): over enough
  anchor stories every shot/anchor/studio/camera option is used evenly; same story re-render is stable; adding
  an anchor shot to the pack is picked without code changes; default news history/fingerprint/novelty results are
  unchanged. Keep `news` (no anchor) out of the new picker.

This gives many visible combinations: two anchor looks x studio sets x camera moves x shots x hook layout x
background motif x entrance x transition x music loop x theme (allowed by the pack) x phrase variants — while
each individual story still follows the hard brand and news rules.

### 8.3 Monitors/TV and set dressing rules

- MVP monitors/TV are modelled set pieces with **neutral abstract emissive content** (soft grid/waves/bars,
  no readable text, no logo, no map outline, no news picture). They communicate "studio" without making any
  factual/visual claim about the story.
- Later static-camera shot: manifest may carry `screen_quad` (four corners) for a blank screen; Remotion can
  composite an existing story media file or brand motif into that quad. If it depicts story content it is story
  imagery: `assets` ledger + N13 illustrative label, no crime/deaths (`news_check.no_imagery`), no publisher
  photos, source/credit fields. Never render text/facts in Bob; never overlay on moving-camera shots without
  per-frame tracking. This is optional polish, not required for MVP.
- Camera moves in the background clip stay subtle and periodic; header, footer, captions, ticker and brand logo
  are fixed DOM over it. No `one-take` (program-only, forbidden for `news` per `variety.one_take_ok`). Keep the
  anchor face and monitor highlights inside the profile safe zone and clear of text/captions/footer.

### 8.4 The information direction in Veasy: easy for an agent on any topic

The news direction is **one documented, code-driven path**, not a new writer workflow:

1. Agent brings a source/ref; normal source discovery, `news_check`/facts checks, writer and scene rules run as
   today (`programs/news.json` is unchanged). The writer only fills text fields and never sees/controls anchor
   shots, Bob, voices or phrases.
2. Agent chooses `--format news-anchor` (vertical; later `--aspect horizontal`) on the story/queue/daily config.
   `anchor.apply` picks shot + anchor voice + phrase variant, inserts greeting/sign-off, and the normal pipeline
   renders. One trigger = bulletin intro/hook -> existing Veasy news scenes (hook, map, stat, timeline, quote,
   etc. chosen by the writer/director as usual) -> anchor sign-off -> end card.
3. Topic-neutral pack phrases ("მოგესალმებით...", "დეტალები ვებგვერდზეა") avoid topic/fact errors; topic-specific
   visuals remain the existing brushes (map, stats, lists, etc.) and the anchor layer never replaces them. Crime
   family/deaths and other `no_imagery` stories skip anchor in MVP and render ordinary news with a warning.
4. Publishability: format description, `engine options` (CLAUDE requirement: new choices appear in
   `engine.options()`), `formats.py` validation and `skills/formats/SKILL.md` describe `news-anchor`; update
   `skills/make-video/SKILL.md` (one trigger line), `skills/write-script/SKILL.md` (code-only anchor scene and
   topic examples), `skills/queue/SKILL.md` if job fields change. No new plugin tool is needed unless we add a
   bake/install command; if a tool is added, follow `CLAUDE.md`'s three-place rule (`plugin.yaml`,
   `__init__.TOOLS`, skill) and `tests/test_plugin.py`.
5. Add 4-6 small demo stories/examples across topics (politics, city/transport, economy, culture/weather) that
   pass `check`, `plan` and produce anchor stills in both/mock aspects; `engine gallery` automatically shows
   real approved renders. `tests/test_engine.py`/`test_catalog.py` check format/scene agreement. A new demo story
   format/template is just a JSON story; the agent copies the documented trigger.
6. Agent preview path: `engine plan`/`engine still --format news-anchor` (or probe) shows the chosen shot/anchor
   name in JSON metadata; `engine doctor` reports anchor pack present. No agent action touches Bob.

This is how the information direction becomes part of Veasy's normal machinery: the agent asks for a news story
with one format, Veasy handles selectors/voices/checks/render, and the visual kit (anchors, studio, cameras,
monitors) has enough range that the output does not become one repeated style.

---

## 9. Implementation addendum (2026-12-20, post-build decisions)

- **Look upgrade after owner review.** The first Bob primitive anchor renders were rejected as too crude. Per the
  owner's permission to research and use existing open assets, the final vertical studio pack is rendered
  offline with Three.js (headless Chrome) from:
  - Grab3D **Business Woman** and **Businessman** (rigged, CC0 1.0; AI-assisted base mesh disclosed in their
    `LICENSE.txt`): two distinct friendly presenters (one woman, one man), natural color, restrained
    charcoal/navy wardrobe; no real-person likeness.
  - **Bob 0.1.10 studio set** (`anchor/studio3d/bob-studio.pipe` -> `bob-studio.glb`, 15 watertight parts, no
    warnings): 3x3 monitor wall and frame with a blank slate/blue-grey emissive screen, tall walnut/charcoal
    news desk with dark trim and cool LED inlay, floor/riser/back wall, side glow strips. This replaced the
    earlier Vinish.dev "TV Studio News Desk" plan (CC BY 4.0) after Bob was verified working post-reboot; the
    pack ledger now credits only Grab3D CC0 anchors plus the project-authored Bob set. No text/logos/maps/facts
    in the clips; screens are abstract and neutral.
  - Offline renderer scripts/assets live under `anchor/studio3d/` (sources/credits/checksums in the README and
    `assets/anchor/studio-v1/` manifest/ledger). The production server still only plays local baked MP4s; no
    Three.js, Chrome, Node, Bob, or WSL is needed there.
- **Mouth:** Grab3D has no morph targets/jaw bone. Mouth states are a controlled small screen-space overlay
  positioned on each presenter's lips from calibrated face points; closed/mid/open stills share identical
  camera/pose/lighting and become seamless 2s 30fps loops with identical subtle camera push per shot. At
  full-shot scale the overlay reads as natural speaking; no grotesque lip-sync claims.
- **Pack ids unchanged**: `studio-v1` with the four curated shots `a_monitor_push`, `a_desk_pan`,
  `b_monitor_pan`, `b_desk_static`; anchors `a` (woman) → voice `anchor`, `b` (man) → voice `clear`.
- **Code shipped with this addendum:** opt-in `news-anchor` format, brand `anchor` config, code-owned anchor
  lines (outro uses `გმადლობთ ყურადღებისთვის...` to pass K1), code-only anchor scene, hook backdrop, Remotion
  `Anchor.tsx`, variety shot history, queue review hold/fallback, licensing ledger, and layout profiles
  (`vertical` byte-compatible 1080x1920; `horizontal` 1920x1080) wired through Python checks/captions/probe/QA
  and Remotion core scenes. Existing numeric/graphic news brushes (stat, chart, bars, trend, timeline, map,
  figures, budget, etc.) remain the way numbers/data stories are visualized; anchor lines stay fact-free and
  never replace those scenes. Horizontal HyperFrames/art-thread geometry and a horizontal anchor pack remain
  later phases.
- **Credits/AI:** Grab3D CC0 with AI-assisted disclosure recorded; the Bob studio set is project-authored and
  has no third-party licence obligation; the clip remains labelled/safely held under the N13/open-owner policy
  until owner approval. The Bob presenter R&D lane (`anchor/bob/kit`) keeps primitive faces as an experimental
  study only; the refined Grab3D presenters remain the production anchors.
