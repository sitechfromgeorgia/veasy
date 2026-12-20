"""Vertical Bob studio anchor: cached studio loops plus code-owned greeting and sign-off.

A brand pack names its anchor phrases and curated shots; the anchor pack (`assets/anchor/studio-v1/manifest.json`)
holds the baked neutral loops (closed/mid/open per shot, 30 fps, 2 s) and their hashes. No Bob binary, WSL, GPU or
network is needed at render time: `apply()` inserts the code-owned narration and the code-only `anchor` scene, and
`for_props()` assembles the short mouth-synced intro/outro clips with ffmpeg from the cached loops.

`apply()` returns a deep copy of the story (never raising): it always strips writer-supplied `anchor` markers and
scene `code` fields; when the mode is `bob-studio` and the program is news, the brand has a valid anchor block, the
story is not refused for imagery, the pack is valid and a shot exists, it prepends the greeting, inserts the
sign-off before the `end` scene's `at` words and inserts the code-only anchor scene immediately before `end`.
Otherwise it returns the cleaned story with `anchor: {"applied": False, "fmt": mode, "warning": reason}`.
Applying again to an applied copy is idempotent.
"""
import array
import copy
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

from tt_shorts import store

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANCHOR_DIR = ROOT / "assets" / "anchor"
PACK_ID = "studio-v1"
FPS = 30
MODES = ("off", "bob-studio")
ASPECT = "vertical"
STATES = ("closed", "mid", "open")
SHOT_KEYS = ("id", "anchor", "studio", "camera", "aspect", "width", "height", "fps", "frames", "states")
PACK_KEYS = ("id", "bob", "anchors", "shots", "files", "licence", "credit")
BRAND_KEYS = ("label", "illustrative", "anchors", "shots", "intro", "outro")
SLUG = re.compile(r"^[a-z][a-z0-9_-]*$")
SHA = re.compile(r"^[0-9a-f]{64}$")
# K1/K12 stems a code-owned phrase may never carry (the brand's copy is published without a reviewer)
K1_WORDS = ("თქვენ", "გამოიწერეთ")
QUOTES = re.compile(r"[«»\"„“”‟‘’]")
K12 = re.compile(r"[—–!]|\.\.\.|…")
MAX_CHARS = 160
MAX_WORDS = 24
ENCODE_TIMEOUT = int(os.environ.get("SHORTS_ANCHOR_ENCODE_TIMEOUT", "900"))  # long hook clips repeat the 2 s loops
AUDIO_RATE = 15000
AUDIO_HZ = 15
ATTACK = 0.7
RELEASE = 0.25


def ffmpeg():
    return os.environ.get("VEASY_FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"


# ---------------------------------------------------------------- locations and pack validation


def pack_dir(root=None):
    """The pack folder: `<root>/<PACK_ID>` (root defaults to the repo's assets/anchor; tests may override)."""
    return (pathlib.Path(root) if root is not None else ANCHOR_DIR) / PACK_ID


def _resolve_dir(pack_id=PACK_ID, root=None):
    if root is not None:
        p = pathlib.Path(root)
        if p.name == pack_id and (p / "manifest.json").is_file():
            return p
        return p / pack_id
    return pack_dir()


def validate_pack(pack):
    """All structural problems of a pack manifest (empty list when valid)."""
    out = []

    def bad(msg):
        out.append(msg)

    if not isinstance(pack, dict):
        return ["manifest is not a JSON object"]
    missing = [k for k in PACK_KEYS if k not in pack]
    if missing:
        bad(f"missing {', '.join(missing)}")
    if not isinstance(pack.get("id"), str) or not SLUG.match(pack.get("id") or ""):
        bad("id is a lowercase slug (studio-v1)")
    if not isinstance(pack.get("bob"), dict):
        bad("bob is an object (version, commit, licence, script_sha256)")
    if not isinstance(pack.get("licence"), str) or not pack.get("licence").strip():
        bad("licence is a non-empty string")
    if pack.get("credit") is not None and not isinstance(pack.get("credit"), str):
        bad("credit is a string or null")
    anchors = pack.get("anchors")
    if not isinstance(anchors, dict) or not anchors:
        bad("anchors is a non-empty object {id: {voice}}")
        anchors = {}
    for aid, spec in anchors.items():
        if not isinstance(aid, str) or not SLUG.match(aid):
            bad(f"anchor id {aid!r} is a lowercase id")
        if not isinstance(spec, dict) or not isinstance(spec.get("voice"), str) or not spec["voice"].strip():
            bad(f"anchor {aid!r} needs a voice preset name")
    files = pack.get("files")
    file_map = {}
    if not isinstance(files, list) or not files:
        bad("files is a non-empty list {name, sha256, bytes}")
    else:
        for k, f in enumerate(files):
            where = f"files[{k}]"
            if not isinstance(f, dict):
                bad(f"{where}: is an object {{name, sha256, bytes}}")
                continue
            name = f.get("name")
            if not isinstance(name, str) or not name.strip() or pathlib.PurePosixPath(name).is_absolute() or ".." in pathlib.PurePosixPath(name).parts:
                bad(f"{where}: name is a relative path inside the pack")
                continue
            if name in file_map:
                bad(f"{where}: {name} is listed twice")
            if not isinstance(f.get("sha256"), str) or not SHA.match(f["sha256"]):
                bad(f"{where} ({name}): sha256 is 64 lowercase hex characters")
            if not isinstance(f.get("bytes"), int) or isinstance(f.get("bytes"), bool) or f.get("bytes", -1) < 0:
                bad(f"{where} ({name}): bytes is a measured non-negative size")
            file_map[name] = f
    shots = pack.get("shots")
    if not isinstance(shots, list) or not shots:
        bad("shots is a non-empty list")
        shots = []
    seen = set()
    for k, s in enumerate(shots):
        where = f"shots[{k}]"
        if not isinstance(s, dict):
            bad(f"{where}: is an object")
            continue
        sid = s.get("id")
        if not isinstance(sid, str) or not SLUG.match(sid):
            bad(f"{where}: id is a lowercase slug")
        elif sid in seen:
            bad(f"{where}: duplicate shot id {sid!r}")
        else:
            seen.add(sid)
        if s.get("anchor") not in anchors:
            bad(f"{where} ({sid}): anchor {s.get('anchor')!r} is not in anchors")
        for key in ("studio", "camera"):
            if not isinstance(s.get(key), str) or not s[key].strip():
                bad(f"{where} ({sid}): {key} is a non-empty string")
        if s.get("aspect") not in ("vertical", "horizontal"):
            bad(f"{where} ({sid}): aspect is vertical or horizontal")
        for key in ("width", "height", "fps", "frames"):
            v = s.get(key)
            if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
                bad(f"{where} ({sid}): {key} is a positive integer")
        st = s.get("states")
        if not isinstance(st, dict) or set(st) - set(STATES) or any(x not in st for x in STATES):
            bad(f"{where} ({sid}): states must list closed, mid and open")
        else:
            for state, rel in st.items():
                if not isinstance(rel, str) or not rel.strip():
                    bad(f"{where} ({sid}): states.{state} is a file path")
                elif rel not in file_map:
                    bad(f"{where} ({sid}): states.{state} ({rel}) is not in files")
        sq = s.get("screen_quad")
        if sq is not None and (not isinstance(sq, list) or len(sq) != 4):
            bad(f"{where} ({sid}): screen_quad is null or four corner points")
    return out


def verify_pack(pack, root=None):
    """Problems with the referenced files on disk (existence, measured size and sha256)."""
    out = validate_pack(pack)
    if out or not isinstance(pack, dict):
        return out
    d = _resolve_dir(pack.get("id") or PACK_ID, root)
    for f in pack.get("files") or []:
        name = f["name"]
        p = d / name
        if not p.is_file():
            out.append(f"file missing: {name}")
            continue
        data = p.read_bytes()
        if len(data) != f["bytes"]:
            out.append(f"file {name}: {len(data)} bytes, manifest says {f['bytes']}")
        if hashlib.sha256(data).hexdigest() != f["sha256"]:
            out.append(f"file {name}: sha256 differs from the manifest")
    return out


def pack_problems(pack_id=PACK_ID, root=None):
    """Clear reasons a pack is absent or malformed, or [] when it loads and its files verify."""
    d = _resolve_dir(pack_id, root)
    m = d / "manifest.json"
    if not m.is_file():
        return [f"anchor pack {pack_id}: manifest missing ({m})"]
    try:
        pack = json.loads(m.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"anchor pack {pack_id}: manifest unreadable ({e})"]
    return verify_pack(pack, root)


def load_pack(pack_id=PACK_ID, root=None):
    """The validated manifest dict, or None when absent/malformed (see pack_problems for why)."""
    d = _resolve_dir(pack_id, root)
    m = d / "manifest.json"
    if not m.is_file():
        return None
    try:
        pack = json.loads(m.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if verify_pack(pack, root):
        return None
    return pack


def _shot_by_id(pack, shot_id):
    return next((s for s in pack.get("shots") or [] if isinstance(s, dict) and s.get("id") == shot_id), None)


# ---------------------------------------------------------------- phrases and brand config


def phrase_problems(text):
    """What makes a code-owned anchor phrase unacceptable (empty, digits, relative days, evaluative stems, outlet
    sides, claims, quotes, K1/K12 punctuation, or too long to be one concise line)."""
    if not isinstance(text, str) or not text.strip():
        return ["phrase is empty or not a string"]
    out = []
    t = text.strip()
    if "\n" in t or "\r" in t:
        out.append("phrase is one line (no newlines)")
    if len(t) > MAX_CHARS:
        out.append(f"phrase is {len(t)} characters, at most {MAX_CHARS}")
    if len(t.split()) > MAX_WORDS:
        out.append(f"phrase is {len(t.split())} words, at most {MAX_WORDS}")
    low = t.lower()
    if re.search(r"\d", t):
        out.append("digits (N2): a phrase is topic-neutral, never a number")
    from tt_shorts import news_check

    for w in news_check.RELATIVE_DAYS:
        if re.search(rf"(?<![ა-ჰ]){re.escape(w)}(?![ა-ჰ])", low):
            out.append(f"relative day „{w}“ (N4)")
    for label, words in (("evaluative stem", news_check.EVALUATIVE), ("outlet side", news_check.SIDES),
                         ("claim", news_check.CLAIMS), ("K1 address", K1_WORDS)):
        hits = [w for w in words if w.lower() in low]
        if hits:
            out.append(f"{label} „{hits[0]}…“")
    if QUOTES.search(t):
        out.append("quotes are not allowed in a code-owned phrase")
    if K12.search(t):
        out.append("no „!“, „…“ or long dashes (K12)")
    return out


def brand_config_problems(cfg, known=None):
    """Problems of a brand pack's optional `anchor` block (empty when valid)."""
    out = []
    if not isinstance(cfg, dict):
        return ["anchor is an object {label, illustrative, anchors, shots, intro, outro}"]
    unknown = sorted(set(cfg) - set(BRAND_KEYS))
    if unknown:
        out.append(f"anchor: unknown keys {unknown}")
    missing = [k for k in BRAND_KEYS if k not in cfg]
    if missing:
        out.append(f"anchor: missing {', '.join(missing)}")
    label = cfg.get("label")
    if not isinstance(label, str) or not label.strip():
        out.append("anchor.label is a non-empty string")
    if not isinstance(cfg.get("illustrative"), bool):
        out.append("anchor.illustrative is true or false")
    if known is None:
        from tt_shorts import voices
        known = voices.known()
    anchors = cfg.get("anchors")
    if not isinstance(anchors, dict) or not anchors:
        out.append("anchor.anchors is a non-empty object {id: {voice}}")
    else:
        for aid, spec in anchors.items():
            if not isinstance(aid, str) or not SLUG.match(aid):
                out.append(f"anchor.anchors id {aid!r} is a lowercase id")
            if not isinstance(spec, dict) or not isinstance(spec.get("voice"), str) or not spec["voice"].strip():
                out.append(f"anchor.anchors.{aid}: needs a voice preset name")
            elif spec["voice"] not in known:
                out.append(f"anchor.anchors.{aid}: voice {spec['voice']!r} is not a known preset")
            extra = sorted(set(spec or {}) - {"voice", "label"})
            if isinstance(spec, dict) and extra:
                out.append(f"anchor.anchors.{aid}: unknown keys {extra}")
    shots = cfg.get("shots")
    if not isinstance(shots, list) or not shots or not all(isinstance(s, str) and SLUG.match(s) for s in shots):
        out.append("anchor.shots is a non-empty list of shot ids")
    elif len(set(shots)) != len(shots):
        out.append("anchor.shots has duplicate ids")
    for key in ("intro", "outro"):
        vals = cfg.get(key)
        if not isinstance(vals, list) or not vals:
            out.append(f"anchor.{key} is a non-empty list of phrases")
            continue
        for i, phrase in enumerate(vals):
            for p in phrase_problems(phrase):
                out.append(f"anchor.{key}[{i}]: {p}")
    return out


def anchor_scene_ok(scene):
    """True when scene is a valid code-only anchor scene: type anchor, code anchor, non-empty at and no other fields."""
    if not isinstance(scene, dict):
        return False
    if scene.get("type") != "anchor" or scene.get("code") != "anchor":
        return False
    at = scene.get("at")
    if not isinstance(at, str) or not at.strip():
        return False
    return set(scene) <= {"type", "at", "code"}


# ---------------------------------------------------------------- apply


def _mode(fmt_or_anchor):
    if isinstance(fmt_or_anchor, dict):
        return fmt_or_anchor.get("anchor", "off")
    if isinstance(fmt_or_anchor, str):
        return fmt_or_anchor or "off"
    return "off"


def _brand_name(story, brand_name=None):
    if brand_name:
        return brand_name
    return (story or {}).get("brand") or "tbilisi-today"


def _brand_anchor(brand_name):
    from tt_shorts import brand as packs
    try:
        b = packs.load(brand_name)
    except Exception as e:  # noqa: BLE001 - never raise for a missing/malformed pack
        return None, f"brand {brand_name!r} is unavailable ({e})"
    cfg = b.get("anchor")
    if not isinstance(cfg, dict):
        return None, f"brand {b['name']}'s pack has no anchor config (brand.json \"anchor\")"
    problems = brand_config_problems(cfg)
    if problems:
        return None, f"brand {b['name']}'s anchor config is invalid: {'; '.join(problems[:3])}"
    return {"brand": b["name"], "config": cfg}, None


def _marker_problems(story, marker, brand_name, want=ASPECT):
    """Whether an existing applied marker + scene + phrases are a valid idempotent anchor copy -> problems list."""
    if not isinstance(marker, dict) or marker.get("applied") is not True:
        return ["not an applied marker"]
    if marker.get("fmt") != "bob-studio" or marker.get("pack") != PACK_ID:
        return ["marker mode/pack differs"]
    if marker.get("aspect") != want:
        return ["marker aspect differs from the requested render aspect"]
    required = ("shot", "anchor", "studio", "camera", "voice", "label", "illustrative", "intro_phrase", "outro_phrase")
    missing = [k for k in required if k not in marker]
    if missing:
        return [f"marker missing {', '.join(missing)}"]
    resolved, why = _brand_anchor(_brand_name(story, brand_name))
    if why:
        return [why]
    cfg = resolved["config"]
    if marker["anchor"] not in cfg["anchors"]:
        return ["marker anchor is not in the brand's anchor config"]
    if marker["voice"] != cfg["anchors"][marker["anchor"]]["voice"]:
        return ["marker voice is not the anchor's brand voice"]
    if marker["shot"] not in cfg["shots"]:
        return ["marker shot is not allowed by the brand's anchor config"]
    if marker["intro_phrase"] not in cfg["intro"] or phrase_problems(marker["intro_phrase"]):
        return ["marker intro phrase is not one of the brand's phrases"]
    if marker["outro_phrase"] not in cfg["outro"] or phrase_problems(marker["outro_phrase"]):
        return ["marker outro phrase is not one of the brand's phrases"]
    pack = load_pack(marker.get("pack") or PACK_ID)
    if pack is None:
        return ["anchor pack cannot be loaded"]
    shot = _shot_by_id(pack, marker["shot"])
    if shot is None or shot.get("aspect") != marker.get("aspect", ASPECT):
        return ["marker shot is not in the pack for the aspect"]
    if shot.get("anchor") != marker["anchor"] or shot.get("studio") != marker["studio"] or shot.get("camera") != marker["camera"]:
        return ["marker shot metadata differs from the pack"]
    scenes = story.get("scenes") or []
    hits = [i for i, s in enumerate(scenes) if isinstance(s, dict) and s.get("code") == "anchor" and s.get("type") == "anchor"]
    if len(hits) != 1:
        return ["an applied story has exactly one code anchor scene"]
    i = hits[0]
    sc = scenes[i]
    if not anchor_scene_ok(sc) or sc.get("at") != marker["outro_phrase"]:
        return ["code anchor scene at differs from the marker's sign-off"]
    if i + 1 >= len(scenes) or scenes[i + 1].get("type") != "end":
        return ["code anchor scene is not immediately before end"]
    narration = story.get("narration")
    if not isinstance(narration, str):
        return ["narration is missing"]
    if not narration.startswith(marker["intro_phrase"] + " "):
        return ["narration does not start with the marker greeting"]
    if marker["outro_phrase"] not in narration:
        return ["narration lacks the marker sign-off"]
    return []


def apply(story, fmt_or_anchor, brand_name=None, aspect=None):
    """Return a deep-copied story with the code-owned anchor applied (or a disabled marker + warning). Idempotent.
    `aspect` is the render profile (vertical/horizontal); horizontal has no baked shot until a 16:9 pack exists, so it
    falls back to plain news with a warning rather than cropping a vertical clip."""
    mode = _mode(fmt_or_anchor)
    if not isinstance(story, dict):
        return {"anchor": {"applied": False, "fmt": mode, "warning": "story is not an object"}}
    if aspect is None and isinstance(fmt_or_anchor, dict):
        aspect = fmt_or_anchor.get("aspect")
    want = aspect or ASPECT
    # idempotence: an applied bob-studio copy comes back untouched (never duplicate phrases/scenes)
    if mode == "bob-studio" and want == (story.get("anchor") or {}).get("aspect") \
            and not _marker_problems(story, story.get("anchor"), brand_name, want=want):
        return copy.deepcopy(story)

    clean = copy.deepcopy(story)
    clean.pop("anchor", None)
    # writer-supplied code fields and any writer anchor scene are always stripped first
    if isinstance(clean.get("scenes"), list):
        kept = []
        for s in clean["scenes"]:
            if isinstance(s, dict):
                s = dict(s)
                s.pop("code", None)
                if s.get("type") == "anchor":
                    continue
            kept.append(s)
        clean["scenes"] = kept

    def fallback(reason):
        clean["anchor"] = {"applied": False, "fmt": mode, "warning": reason}
        return clean

    if mode not in MODES:
        return fallback(f"unknown anchor mode {mode!r}: use {' or '.join(MODES)}")
    if mode == "off":
        return fallback("anchor is off")
    if want not in ("vertical", "horizontal"):
        return fallback(f"unknown aspect {want!r}: use vertical or horizontal")

    from tt_shorts import news_check, programs
    if programs.name_of(clean) != programs.DEFAULT:
        return fallback(f"anchor is only for the {programs.DEFAULT} program (story program {programs.name_of(clean)!r})")
    resolved, why = _brand_anchor(_brand_name(clean, brand_name))
    if why:
        return fallback(why)
    brand_name_r, cfg = resolved["brand"], resolved["config"]
    refused = news_check.no_imagery(clean)
    if refused:
        return fallback(f"anchor refused for {refused} (N10/N13)")
    pack_probs = pack_problems(PACK_ID)
    if pack_probs:
        return fallback("anchor pack unavailable: " + "; ".join(pack_probs[:3]))
    pack = load_pack(PACK_ID)
    if pack is None:
        return fallback("anchor pack unavailable: manifest invalid")
    from tt_shorts import variety
    story_id = clean.get("id")
    shot_id = variety.pick_anchor_shot(brand_name_r, story_id, pack.get("shots") or [], aspect=want,
                                       allowed=cfg["shots"])
    shot = _shot_by_id(pack, shot_id) if shot_id else None
    if shot is None or shot.get("aspect") != want or shot.get("id") not in cfg["shots"]:
        return fallback(f"no {want} anchor shot allowed by brand {brand_name_r} in pack {pack.get('id')}")
    anchor_id = shot.get("anchor")
    if anchor_id not in cfg["anchors"]:
        return fallback(f"shot {shot_id} uses anchor {anchor_id!r}, which brand {brand_name_r} does not map to a voice")
    voice = cfg["anchors"][anchor_id].get("voice")
    from tt_shorts import voices
    if voice not in voices.known():
        return fallback(f"anchor voice {voice!r} is not a known voice preset")
    intro = variety.pick_anchor_phrase(brand_name_r, story_id, cfg["intro"], "intro")
    outro = variety.pick_anchor_phrase(brand_name_r, story_id, cfg["outro"], "outro")
    if not intro or not outro:
        return fallback("anchor phrases are empty")
    bad_intro = phrase_problems(intro)
    bad_outro = phrase_problems(outro)
    if bad_intro or bad_outro:
        return fallback("anchor phrase invalid: " + "; ".join((bad_intro + bad_outro)[:3]))
    scenes = clean.get("scenes") or []
    end_idx = next((i for i in range(len(scenes) - 1, -1, -1)
                    if isinstance(scenes[i], dict) and scenes[i].get("type") == "end"), None)
    narration = clean.get("narration")
    if end_idx is None:
        return fallback("the story has no end scene for the anchor sign-off")
    if not isinstance(narration, str) or not narration.strip():
        return fallback("the story has no narration for the anchor phrases")
    end_at = scenes[end_idx].get("at")
    if not isinstance(end_at, str) or not end_at.strip():
        return fallback("the end scene has no at anchor for the sign-off")
    pos = narration.rfind(end_at)
    if pos < 0:
        return fallback(f"the end scene's at {end_at!r} is not in the narration")
    prefix, suffix = narration[:pos], narration[pos:]
    if prefix and not prefix[-1].isspace():
        prefix += " "
    inserted = prefix + outro + " " + suffix
    clean["narration"] = intro + " " + inserted
    new_scene = {"type": "anchor", "at": outro, "code": "anchor"}
    clean["scenes"] = scenes[:end_idx] + [new_scene] + scenes[end_idx:]
    clean["anchor"] = {
        "applied": True, "fmt": "bob-studio", "pack": pack.get("id") or PACK_ID, "aspect": want,
        "shot": shot["id"], "anchor": anchor_id, "studio": shot.get("studio"), "camera": shot.get("camera"),
        "voice": voice, "label": cfg["label"], "illustrative": bool(cfg.get("illustrative")),
        "intro_phrase": intro, "outro_phrase": outro,
    }
    return clean


# ---------------------------------------------------------------- mouth states and clips


def _words_seconds(words, w):
    start = w.get("start", w.get("from"))
    end = w.get("end", w.get("to"))
    if start is None or end is None:
        return None
    try:
        return max(0.0, float(start)), max(0.0, float(end))
    except (TypeError, ValueError):
        return None


def active_word(words, t):
    """Index of the word whose interval holds t, or None."""
    for i, w in enumerate(words or []):
        span = _words_seconds(words, w)
        if span and span[0] <= t < span[1]:
            return i
    return None


def audio_profile(audio_path):
    """(rms list at 15 Hz normalised, onset seconds) of an audio file, or None when unreadable."""
    if not audio_path:
        return None
    p = pathlib.Path(audio_path)
    if not p.is_file():
        return None
    try:
        r = subprocess.run([ffmpeg(), "-v", "error", "-i", str(p), "-vn", "-ac", "1", "-ar", str(AUDIO_RATE),
                            "-f", "s16le", "-"], capture_output=True, timeout=900)
    except (OSError, subprocess.SubprocessError):
        return None
    raw = r.stdout
    if r.returncode or not raw:
        return None
    samples = array.array("h")
    samples.frombytes(raw[:len(raw) // 2 * 2])
    if sys.byteorder != "little":
        samples.byteswap()
    win = AUDIO_RATE // AUDIO_HZ
    if win <= 0:
        return None
    rms = []
    for i in range(0, len(samples), win):
        chunk = samples[i:i + win]
        if not chunk:
            continue
        total = sum(float(x) * x for x in chunk) / len(chunk)
        rms.append(total ** 0.5)
    peak = max(rms) if rms else 0.0
    if peak <= 1e-4:
        return None
    norm = [v / peak for v in rms]
    onset_idx = next((i for i, v in enumerate(norm) if v >= 0.1), 0)
    return {"rms": norm, "onset": onset_idx / AUDIO_HZ}


def _energy_at(profile, t, offset=0.0):
    if not profile:
        return None
    rms = profile["rms"]
    idx = int((t + offset) * AUDIO_HZ)
    if idx < 0 or idx >= len(rms):
        return 0.0
    # use the louder of this window and its neighbour, so a frame straddling a boundary stays open
    return max(rms[idx], rms[idx - 1] if idx > 0 else 0.0)


def mouth_states(from_frame, duration, words, profile=None, fps=FPS):
    """Per-video-frame mouth state (0 closed, 1 mid, 2 open) for frames [from_frame, from_frame+duration).
    Deterministic: word intervals drive speech with an alternating mid/open floor; audio RMS (15 Hz) boosts open
    on louder frames; attack/release smoothing closes the mouth in silence."""
    words = [w for w in (words or []) if isinstance(w, dict)]
    spans = []
    for i, w in enumerate(words):
        span = _words_seconds(words, w)
        if span:
            spans.append((i, span[0], span[1]))
    offset = 0.0
    if profile and spans:
        offset = profile["onset"] - spans[0][1]
    states, cur = [], 0.0
    for k in range(int(duration)):
        frame = int(from_frame) + k
        t = (frame + 0.5) / fps
        widx = next((i for i, s, e in spans if s <= t < e), None)
        energy = _energy_at(profile, t, offset) if profile else None
        if widx is not None:
            if energy is not None:
                target = 2 if (energy >= 0.55 or widx % 2 == 0) else 1
            else:
                target = 2 if widx % 2 == 0 else 1
        elif energy is not None and energy >= 0.12:
            target = 2 if energy >= 0.55 else 1
        else:
            target = 0
        cur = min(float(target), cur + ATTACK) if target > cur else max(float(target), cur - RELEASE)
        states.append(0 if cur < 0.35 else 1 if cur < 1.35 else 2)
    return states


def _runs(states):
    runs = []
    for i, s in enumerate(states):
        if runs and runs[-1][0] == s:
            runs[-1][2] += 1
        else:
            runs.append([s, i, 1])
    return runs


def _encode_clip(loop_paths, loop_frames, states, from_frame, out_path, fps=FPS):
    """Assemble one clip from the three loops at identical loop phase with ffmpeg; returns (ok, error)."""
    if not states:
        return False, "empty state track"
    runs = _runs(states)
    names = {0: "closed", 1: "mid", 2: "open"}
    used = [s for s in (0, 1, 2) if any(r[0] == s for r in runs)]
    inputs, graph = [], []
    state_index = {}
    input_no = 0
    for s in used:
        state_index[s] = input_no
        # an infinite loop lets a state run longer than the 2 s loop; -t caps the read per input
        need = max((from_frame + r[1] + r[2]) % loop_frames + r[2] for r in runs if r[0] == s) + loop_frames
        inputs += ["-stream_loop", "-1", "-t", f"{need / fps:.3f}", "-i", str(loop_paths[names[s]])]
        input_no += 1
    global_runs = list(enumerate(runs))
    by_state = {s: [gi for gi, r in global_runs if r[0] == s] for s in used}
    trim_out = {}
    for s in used:
        idx = state_index[s]
        gis = by_state[s]
        if len(gis) == 1:
            sources = {gis[0]: f"[{idx}:v]"}
        else:
            labels = [f"[sp{idx}_{k}]" for k in range(len(gis))]
            graph.append(f"[{idx}:v]split={len(gis)}" + "".join(labels))
            sources = dict(zip(gis, labels))
        for gi in gis:
            r = runs[gi]
            phase = (int(from_frame) + r[1]) % loop_frames
            graph.append(f"{sources[gi]}trim=start_frame={phase}:end_frame={phase + r[2]},"
                         f"setpts=PTS-STARTPTS[t{gi}]")
            trim_out[gi] = f"[t{gi}]"
    order = "".join(trim_out[gi] for gi in range(len(runs)))
    graph.append(f"{order}concat=n={len(runs)}:v=1:a=0,setpts=N/({fps}*TB),format=yuv420p[vout]")
    out_path = pathlib.Path(out_path)
    tmp = out_path.with_name(out_path.stem + f".tmp-{os.getpid()}.mp4")
    tmp.unlink(missing_ok=True)
    cmd = [ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex", ";".join(graph),
           "-map", "[vout]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-threads", "1",
           "-pix_fmt", "yuv420p", "-r", str(fps), "-frames:v", str(len(states)),
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
           "-movflags", "+faststart", str(tmp)]
    if os.environ.get("VEASY_DEBUG_ANCHOR"):
        print(" ".join(cmd), file=sys.stderr)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=ENCODE_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as e:
        tmp.unlink(missing_ok=True)
        return False, f"ffmpeg failed: {e}"
    if r.returncode or not tmp.is_file() or tmp.stat().st_size == 0:
        tmp.unlink(missing_ok=True)
        err = (r.stderr or r.stdout or "unknown ffmpeg error").strip().splitlines()
        return False, err[-1][:300] if err else "ffmpeg failed"
    os.replace(tmp, out_path)
    return True, None


def for_props(story, public_dir, audio_path, words, ranges):
    """Assemble the anchor's intro/outro clips -> payload dict, or None + a warning on the story marker."""
    marker = story.get("anchor") if isinstance(story, dict) else None
    if not isinstance(marker, dict) or marker.get("applied") is not True:
        return None

    def fail(msg):
        if isinstance(story.get("anchor"), dict):
            story["anchor"]["warning"] = msg
        return None

    if marker.get("fmt") != "bob-studio":
        return fail(f"anchor marker fmt {marker.get('fmt')!r} is not bob-studio")
    pack = load_pack(marker.get("pack") or PACK_ID)
    if pack is None:
        return fail("anchor pack unavailable: " + "; ".join(pack_problems(marker.get("pack") or PACK_ID)[:3]))
    shot = _shot_by_id(pack, marker.get("shot"))
    if shot is None:
        return fail(f"anchor shot {marker.get('shot')!r} is not in pack {pack.get('id')}")
    if shot.get("aspect") != marker.get("aspect", ASPECT):
        return fail(f"anchor shot {shot['id']} is {shot.get('aspect')}, marker wants {marker.get('aspect')}")
    if int(shot.get("fps") or 0) != FPS:
        return fail(f"anchor shot {shot['id']} is {shot.get('fps')} fps; film assembly is {FPS} fps")
    loop_frames = int(shot.get("frames") or 0)
    if loop_frames <= 0:
        return fail(f"anchor shot {shot['id']} has no frame count")
    d = _resolve_dir(pack.get("id") or PACK_ID, None)
    loops = {}
    for state in STATES:
        rel = (shot.get("states") or {}).get(state)
        if not isinstance(rel, str) or not (d / rel).is_file():
            return fail(f"anchor shot {shot['id']}: loop file {rel!r} is missing")
        loops[state] = d / rel
    if not isinstance(ranges, dict) or not all(k in ranges for k in ("intro", "outro")):
        return fail("anchor ranges must name intro and outro")
    specs = {}
    for kind in ("intro", "outro"):
        pair = ranges.get(kind)
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            return fail(f"anchor range {kind} is [from_frame, duration_frames]")
        frm, dur = pair
        if not isinstance(frm, (int, float)) or not isinstance(dur, (int, float)) or dur <= 0 or frm < 0:
            return fail(f"anchor range {kind} is invalid: {pair!r}")
        specs[kind] = (int(frm), int(dur))
    if not ffmpeg() or not shutil.which(ffmpeg()):
        return fail("ffmpeg is not installed: the anchor clips cannot be assembled")
    profile = audio_profile(audio_path)
    audio_hash = None
    if audio_path and pathlib.Path(audio_path).is_file():
        h = hashlib.sha256()
        with pathlib.Path(audio_path).open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        audio_hash = h.hexdigest()
    pack_files = {f["name"]: {"sha256": f["sha256"], "bytes": f["bytes"]} for f in pack.get("files") or []}
    shot_files = {state: pack_files.get(shot["states"][state]) for state in STATES}
    pub = pathlib.Path(public_dir)
    (pub / "anchor").mkdir(parents=True, exist_ok=True)
    payload = {
        "enabled": True, "pack": pack.get("id") or PACK_ID, "shot": shot["id"], "anchor": marker.get("anchor"),
        "studio": marker.get("studio") or shot.get("studio"), "camera": marker.get("camera") or shot.get("camera"),
        "voice": marker.get("voice"), "label": marker.get("label"), "illustrative": bool(marker.get("illustrative")),
    }
    for kind in ("intro", "outro"):
        frm, dur = specs[kind]
        states = mouth_states(frm, dur, words, profile)
        key_data = {
            "pack": pack.get("id"), "shot": shot["id"], "aspect": marker.get("aspect", ASPECT),
            "width": shot.get("width"), "height": shot.get("height"), "fps": FPS, "loop_frames": loop_frames,
            "files": shot_files, "from": frm, "duration": dur, "states": states, "audio": audio_hash,
        }
        h16 = hashlib.sha256(json.dumps(key_data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
        cache_dir = store.home() / "cache" / "anchor" / h16
        cache_dir.mkdir(parents=True, exist_ok=True)
        clip = cache_dir / f"{kind}-{h16}.mp4"
        if not (clip.is_file() and clip.stat().st_size > 0):
            ok, err = _encode_clip(loops, loop_frames, states, frm, clip, FPS)
            if not ok:
                return fail(f"anchor {kind} clip assembly failed: {err}")
        name = store.safe(f"{shot['id']}-{kind}-{h16}") + ".mp4"
        dest = pub / "anchor" / name
        shutil.copyfile(clip, dest)
        payload[kind] = {
            "src": f"anchor/{name}", "frames": dur, "kind": kind, "label": marker.get("label"),
            "illustrative": bool(marker.get("illustrative")), "shot": shot["id"],
        }
    return payload
