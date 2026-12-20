"""Vertical Bob studio anchor (`tt_shorts/anchor.py`): pack validation, phrase rules, apply/fallback/idempotence,
and for_props clip assembly from synthetic cached loops (no real pack is needed)."""
import copy
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tt_shorts import anchor, brand, engine, formats, news_check, speech, variety

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "anchor-news.json"
BRAND = brand.load("tbilisi-today")["anchor"]
SHOTS = (
    ("a_monitor_push", "a", "monitor_wall", "push_in"),
    ("a_desk_pan", "a", "desk_a", "pan"),
    ("b_monitor_pan", "b", "monitor_wall", "pan"),
    ("b_desk_static", "b", "desk_a", "static"),
)


def base_story(**more):
    s = json.loads(FIXTURE.read_text(encoding="utf-8"))
    s["narration"] = s["narration"].replace("მადლობა ყურადღებისთვის. ", "").replace("დეტალები ვებგვერდზეა. ", "")
    s["scenes"] = [x for x in s["scenes"] if x.get("type") != "anchor"]
    s.update(more)
    return s


def make_pack(root, shots=SHOTS, mutate=None):
    """A valid synthetic manifest tree: `<root>/studio-v1/manifest.json` + state files with matching hashes."""
    root = pathlib.Path(root)
    d = root / "studio-v1"
    files, entries = [], []
    for sid, aid, studio, camera in shots:
        states = {}
        for state in ("closed", "mid", "open"):
            rel = f"vertical/{sid}/{state}.mp4"
            data = f"loop-{sid}-{state}".encode()
            p = d / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            entries.append({"name": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
            states[state] = rel
        files.append({"id": sid, "anchor": aid, "studio": studio, "camera": camera, "aspect": "vertical",
                      "width": 1080, "height": 1920, "fps": 30, "frames": 30, "states": states, "screen_quad": None})
    manifest = {
        "id": "studio-v1",
        "bob": {"version": "0.1.10", "commit": "test", "licence": "own", "script_sha256": "0" * 64},
        "anchors": {"a": {"label": "A", "voice": "anchor"}, "b": {"label": "B", "voice": "clear"}},
        "shots": files, "files": entries, "licence": "own", "credit": None,
    }
    if mutate:
        manifest = mutate(manifest)
    (d / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return root


class PackAndPhrases(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.patch = mock.patch.object(anchor, "ANCHOR_DIR", self.root)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_shipped_brand_anchor_config_is_valid_and_phrases_pass(self):
        cfg = brand.load("tbilisi-today")["anchor"]
        self.assertEqual(cfg["outro"], ["გმადლობთ ყურადღებისთვის. დეტალები ვებგვერდზეა."])
        self.assertEqual(anchor.brand_config_problems(cfg), [])
        for room in ("intro", "outro"):
            for phrase in cfg[room]:
                self.assertEqual(anchor.phrase_problems(phrase), [], phrase)

    def test_bad_phrases_are_rejected(self):
        good = BRAND["outro"][0]
        self.assertEqual(anchor.phrase_problems(good), [])
        bads = [
            "", "   ", None, 12, "დღეს გადავიდეთ", "გუშინ გადავიდეთ", "ხვალ გადავიდეთ",
            "ამბავი 2 აგვისტოს", "სკანდალური ამბავი", "პროსამთავრობო მედია", "ფოტოზე ჩანს",
            "„ციტატა“", 'სიტყვა "ციტატა"', "მოგესალმებით!", "რჩებით თქვენთან", "x" * 161,
            " ".join(["სიტყვა"] * 25),
        ]
        for bad in bads:
            self.assertTrue(anchor.phrase_problems(bad), repr(bad))

    def test_validate_pack_accepts_fixture_and_names_malformed_manifests(self):
        make_pack(self.root)
        pack = anchor.load_pack()
        self.assertIsNotNone(pack)
        self.assertEqual(anchor.validate_pack(pack), [])
        self.assertEqual(anchor.pack_problems(), [])
        self.assertIsNotNone(anchor.pack_dir())
        self.assertEqual(anchor.pack_dir(self.root), self.root / "studio-v1")

    def test_validate_pack_rejects_bad_shapes(self):
        make_pack(self.root)
        good = anchor.load_pack()

        def problems(mut):
            return anchor.validate_pack(mut(copy.deepcopy(good)))

        cases = [
            lambda p: p.pop("files") and p,
            lambda p: {**p, "id": "BAD ID"},
            lambda p: {**p, "bob": "x"},
            lambda p: {**p, "anchors": {}},
            lambda p: {**p, "shots": []},
            lambda p: {**p, "shots": [*p["shots"], p["shots"][0]]},  # duplicate shot id
            lambda p: {**p, "shots": [{**p["shots"][0], "anchor": "z"}, *p["shots"][1:]]},
            lambda p: {**p, "shots": [{**p["shots"][0], "aspect": "square"}, *p["shots"][1:]]},
            lambda p: {**p, "shots": [{**p["shots"][0], "width": 0}, *p["shots"][1:]]},
            lambda p: {**p, "shots": [{**p["shots"][0], "states": {"closed": p["shots"][0]["states"]["closed"]}},
                                      *p["shots"][1:]]},
            lambda p: {**p, "shots": [{**p["shots"][0], "states": {**p["shots"][0]["states"], "open": "missing.mp4"}},
                                      *p["shots"][1:]]},
            lambda p: {**p, "files": [{**p["files"][0], "sha256": "abc"}, *p["files"][1:]]},
            lambda p: {**p, "files": [{**p["files"][0], "bytes": -1}, *p["files"][1:]]},
        ]
        for i, mut in enumerate(cases):
            self.assertTrue(problems(mut), f"case {i}")

    def test_missing_or_malformed_pack_loads_none_with_clear_problems(self):
        self.assertIsNone(anchor.load_pack())
        self.assertTrue(anchor.pack_problems())
        d = self.root / "studio-v1"
        d.mkdir(parents=True)
        (d / "manifest.json").write_text("{not json", encoding="utf-8")
        self.assertIsNone(anchor.load_pack())
        self.assertIn("unreadable", anchor.pack_problems()[0])

    def test_file_hash_size_and_existence_are_verified(self):
        make_pack(self.root)
        d = self.root / "studio-v1"
        p = d / "vertical" / "a_monitor_push" / "closed.mp4"
        p.write_bytes(b"tampered")
        self.assertIsNone(anchor.load_pack())
        self.assertTrue(any("bytes" in x or "sha256" in x for x in anchor.pack_problems()))
        p.unlink()
        self.assertIsNone(anchor.load_pack())

    def test_anchor_scene_ok(self):
        self.assertTrue(anchor.anchor_scene_ok({"type": "anchor", "at": "x", "code": "anchor"}))
        for bad in ({"type": "anchor", "at": "x"}, {"type": "anchor", "at": "x", "code": "writer"},
                    {"type": "anchor", "at": "", "code": "anchor"},
                    {"type": "anchor", "at": "x", "code": "anchor", "lines": ["y"]}, "nope"):
            self.assertFalse(anchor.anchor_scene_ok(bad), bad)


class Apply(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.base = base_story(id="anchor-test")
        self.patch = mock.patch.object(anchor, "ANCHOR_DIR", self.root)
        self.patch.start()
        self.env = mock.patch.dict(os.environ, {"VEASY_HOME": str(self.root / "home")})
        self.env.start()
        make_pack(self.root)

    def tearDown(self):
        self.env.stop()
        self.patch.stop()
        self.tmp.cleanup()

    def test_apply_inserts_phrases_scene_and_marker_without_mutating_input(self):
        before = copy.deepcopy(self.base)
        out = anchor.apply(self.base, "bob-studio")
        self.assertEqual(self.base, before)  # pure copy
        marker = out["anchor"]
        self.assertTrue(marker["applied"])
        self.assertEqual((marker["fmt"], marker["pack"], marker["aspect"]), ("bob-studio", "studio-v1", "vertical"))
        self.assertTrue(out["narration"].startswith(BRAND["intro"][0] + " "))
        self.assertIn(BRAND["outro"][0] + " დეტალები იხილე", out["narration"])
        self.assertEqual([s["type"] for s in out["scenes"]], ["hook", "points", "anchor", "end"])
        anchor_scene = out["scenes"][2]
        self.assertEqual(anchor_scene, {"type": "anchor", "at": marker["outro_phrase"], "code": "anchor"})
        self.assertTrue(anchor.anchor_scene_ok(anchor_scene))
        self.assertEqual(out["scenes"][3]["at"], "დეტალები იხილე")
        self.assertEqual(engine.shape_problems(anchor_scene), [])
        self.assertEqual(out["scenes"][3]["type"], "end")
        self.assertIn(marker["shot"], BRAND["shots"])
        self.assertIn(marker["anchor"], BRAND["anchors"])
        self.assertEqual(marker["voice"], BRAND["anchors"][marker["anchor"]]["voice"])
        self.assertEqual(marker["label"], BRAND["label"])
        self.assertEqual(marker["illustrative"], True)
        self.assertEqual(anchor.apply(out, "bob-studio"), out)  # idempotent

    def test_writer_supplied_anchor_and_code_are_stripped_first(self):
        dirty = base_story(**{"anchor": {"applied": True, "fmt": "bob-studio", "pack": "studio-v1"}})
        dirty["scenes"] = [{**dirty["scenes"][0], "code": "anchor"}, dirty["scenes"][1],
                           {"type": "anchor", "at": "მადლობა"}, dirty["scenes"][2]]
        off = anchor.apply(dirty, "off")
        self.assertFalse(off["anchor"]["applied"])
        self.assertEqual(off["anchor"]["fmt"], "off")
        self.assertTrue(all("code" not in s for s in off["scenes"]))
        self.assertNotIn("anchor", [s["type"] for s in off["scenes"]])
        applied = anchor.apply(dirty, "bob-studio")
        self.assertTrue(applied["anchor"]["applied"])
        self.assertEqual([s["type"] for s in applied["scenes"]].count("anchor"), 1)
        self.assertEqual(applied["narration"].count(BRAND["outro"][0]), 1)

    def test_fallbacks_are_safe_and_never_raise(self):
        cases = []
        # pack absent
        with mock.patch.object(anchor, "ANCHOR_DIR", self.root / "absent"):
            cases.append(("pack", anchor.apply(self.base, "bob-studio")))
        # non-news program
        cases.append(("program", anchor.apply(base_story(program="explainer"), "bob-studio")))
        # crime family / deaths (N13 refusal)
        cases.append(("crime", anchor.apply(base_story(category="crime"), "bob-studio")))
        cases.append(("deaths", anchor.apply(base_story(narration=self.base["narration"] + " დაიღუპა"),
                                             "bob-studio")))
        # missing/other brand config
        cases.append(("brand", anchor.apply(self.base, "bob-studio", brand_name="sitech")))
        # no end scene / bad end anchor
        no_end = base_story()
        no_end["scenes"] = [s for s in no_end["scenes"] if s["type"] != "end"]
        cases.append(("no-end", anchor.apply(no_end, "bob-studio")))
        bad_end = base_story()
        bad_end["scenes"][-1]["at"] = "ეს სიტყვები არ არის ტექსტში"
        cases.append(("bad-end", anchor.apply(bad_end, "bob-studio")))
        cases.append(("mode", anchor.apply(self.base, "spaceship")))
        for name, out in cases:
            self.assertFalse(out["anchor"]["applied"], name)
            self.assertTrue(out["anchor"]["warning"], name)
            self.assertEqual([s["type"] for s in out["scenes"]].count("anchor"), 0, name)
        self.assertIn("program", cases[1][1]["anchor"]["warning"])
        self.assertIn("crime", cases[2][1]["anchor"]["warning"])
        self.assertIn("deaths", cases[3][1]["anchor"]["warning"])

    def test_malformed_pack_falls_back_with_clear_warning(self):
        make_pack(self.root, mutate=lambda p: {**p, "shots": []})
        out = anchor.apply(self.base, "bob-studio")
        self.assertFalse(out["anchor"]["applied"])
        self.assertIn("pack unavailable", out["anchor"]["warning"])

    def test_horizontal_has_no_baked_shot_and_falls_back(self):
        out = anchor.apply(self.base, "bob-studio", aspect="horizontal")
        self.assertFalse(out["anchor"]["applied"])
        self.assertIn("horizontal", out["anchor"]["warning"])
        self.assertEqual([s["type"] for s in out["scenes"]].count("anchor"), 0)

    def test_applied_story_passes_checks_and_timing(self):
        fmt = formats.get("news-anchor")
        out = anchor.apply(self.base, fmt, brand_name="tbilisi-today")
        self.assertTrue(out["anchor"]["applied"])
        sources = [out["narration"]]
        self.assertEqual(engine.check_story(self.base, sources, fmt=fmt), [])
        self.assertEqual(news_check.problems({**out, "scenes": [s for s in out["scenes"] if s["type"] != "anchor"]},
                                             [self.base["narration"]]), [])
        words = speech.estimate_words(out["narration"])
        frames = speech.scene_frames(out, words)
        anchor_idx = next(i for i, s in enumerate(out["scenes"]) if s["type"] == "anchor")
        self.assertLess(frames[anchor_idx], frames[anchor_idx + 1])
        marker = out["anchor"]
        t, _ = speech.anchor(words, marker["outro_phrase"], 0)
        self.assertLessEqual(abs(frames[anchor_idx] - round(t * speech.FPS)), 2)

    def test_anchor_must_be_code_only_in_structure_and_shape(self):
        s = base_story()
        s["scenes"].insert(-1, {"type": "anchor", "at": "დეტალები"})
        p = engine.check_story(s)
        self.assertTrue(any("code-only anchor" in x for x in p), p)
        s2 = base_story()
        s2["scenes"][0]["code"] = "anchor"
        self.assertTrue(any("code-owned" in x for x in engine.check_story(s2)))

    def test_variety_picks_shot_and_phrases_deterministically(self):
        shots = anchor.load_pack()["shots"]
        first = variety.pick_anchor_shot("tbilisi-today", "s1", shots, allowed=BRAND["shots"])
        self.assertIn(first, BRAND["shots"])
        variety.record_anchor("tbilisi-today", "s1", {"enabled": True, "shot": first, "anchor": "a",
                                                     "studio": "monitor_wall", "camera": "push_in",
                                                     "pack": "studio-v1", "intro_phrase": BRAND["intro"][0],
                                                     "outro_phrase": BRAND["outro"][0]})
        self.assertEqual(variety.pick_anchor_shot("tbilisi-today", "s1", shots, allowed=BRAND["shots"]), first)
        self.assertIsNone(variety.pick_anchor_shot("tbilisi-today", "s1", shots, aspect="horizontal"))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe")
class PropsClips(unittest.TestCase):
    """for_props with tiny synthetic cached loops (180x320, 30 frames each) and the real ffmpeg assembly."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = pathlib.Path(cls.tmp.name)
        d = cls.root / "studio-v1"
        base = cls.root / "base"
        base.mkdir()
        colors = {"closed": "0x202020", "mid": "0x00a000", "open": "0xff0000"}
        for state, color in colors.items():
            p = base / f"{state}.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            f"color=c={color}:s=180x320:r=30:d=1", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-preset", "ultrafast", str(p)], check=True)
        files, shots = [], []
        for sid, aid, studio, camera in SHOTS:
            states = {}
            for state in colors:
                rel = f"vertical/{sid}/{state}.mp4"
                dest = d / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(base / f"{state}.mp4", dest)
                data = dest.read_bytes()
                files.append({"name": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
                states[state] = rel
            shots.append({"id": sid, "anchor": aid, "studio": studio, "camera": camera, "aspect": "vertical",
                          "width": 180, "height": 320, "fps": 30, "frames": 30, "states": states, "screen_quad": None})
        manifest = {"id": "studio-v1", "bob": {"version": "test"}, "anchors": {"a": {"voice": "anchor"},
                    "b": {"voice": "clear"}}, "shots": shots, "files": files, "licence": "own", "credit": None}
        (d / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.public = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(anchor, "ANCHOR_DIR", self.root)
        self.patch.start()
        self.env = mock.patch.dict(os.environ, {"VEASY_HOME": self.home.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.patch.stop()
        self.home.cleanup()
        self.public.cleanup()

    def test_for_props_assembles_intro_and_outro_with_cache(self):
        story = anchor.apply(base_story(id="clips"), "bob-studio")
        self.assertTrue(story["anchor"]["applied"])
        words = speech.estimate_words(story["narration"])
        ranges = {"intro": [0, 30], "outro": [60, 30]}
        payload = anchor.for_props(story, self.public.name, None, words, ranges)
        self.assertIsNotNone(payload)
        self.assertTrue(payload["enabled"])
        self.assertEqual((payload["pack"], payload["shot"]), ("studio-v1", story["anchor"]["shot"]))
        self.assertEqual(payload["voice"], story["anchor"]["voice"])
        for kind in ("intro", "outro"):
            clip = payload[kind]
            self.assertEqual((clip["kind"], clip["frames"], clip["shot"]), (kind, 30, story["anchor"]["shot"]))
            self.assertEqual((clip["label"], clip["illustrative"]), (story["anchor"]["label"], True))
            self.assertTrue(clip["src"].startswith("anchor/"))
            f = pathlib.Path(self.public.name) / clip["src"]
            self.assertTrue(f.is_file() and f.stat().st_size > 0)
            probe = json.loads(subprocess.run(
                ["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                 "stream=codec_type,codec_name,pix_fmt,width,height,nb_read_frames", "-of", "json", str(f)],
                capture_output=True, text=True, check=True).stdout)["streams"]
            v = [s for s in probe if s["codec_type"] == "video"][0]
            self.assertEqual((v["codec_name"], v["pix_fmt"], v["width"], v["height"]),
                             ("h264", "yuv420p", 180, 320))
            self.assertGreaterEqual(int(v["nb_read_frames"]), 30)
            self.assertEqual([s for s in probe if s["codec_type"] == "audio"], [])
        cache = pathlib.Path(self.home.name) / "cache" / "anchor"
        self.assertTrue(list(cache.glob("*/*.mp4")))
        # deterministic cache hit: a second call keeps the same clips and does not re-encode
        before = {p: p.stat().st_mtime_ns for p in cache.glob("*/*.mp4")}
        payload2 = anchor.for_props(story, self.public.name, None, words, ranges)
        self.assertEqual(payload, payload2)
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in cache.glob("*/*.mp4")})

    def test_for_props_returns_none_when_disabled_or_loops_missing(self):
        plain = base_story()
        self.assertIsNone(anchor.for_props(plain, self.public.name, None, [], {"intro": [0, 30], "outro": [60, 30]}))
        story = anchor.apply(base_story(id="missing"), "bob-studio")
        # a copied pack with one loop removed: pack verification reports it; marker gets a warning
        copy_root = pathlib.Path(self.home.name) / "pack-copy"
        shutil.copytree(self.root, copy_root)
        missing = copy_root / "studio-v1" / story["anchor"]["shot"] / "closed.mp4"
        if not missing.exists():
            missing = next((copy_root / "studio-v1" / "vertical" / story["anchor"]["shot"]).glob("closed.mp4"))
        missing.unlink()
        with mock.patch.object(anchor, "ANCHOR_DIR", copy_root):
            self.assertIsNone(anchor.for_props(story, self.public.name, None, [], {"intro": [0, 30], "outro": [60, 30]}))
        self.assertTrue(story["anchor"].get("warning"))
        self.assertFalse(list((pathlib.Path(self.public.name) / "anchor").glob("*")))

    def test_props_build_carries_anchor_payload_and_scene_clips(self):
        from tt_shorts import props
        story_path = pathlib.Path(self.home.name) / "story.json"
        story_path.write_text(json.dumps(base_story(id="props-anchor"), ensure_ascii=False), encoding="utf-8")
        work, p = props.build(str(story_path), "editorial", "silent", music="off", anchor="bob-studio")
        a = p["anchor"]
        self.assertTrue(a["enabled"])
        self.assertEqual((a["pack"], a["shot"]), ("studio-v1", a["shot"]))
        types = [s["type"] for s in p["scenes"]]
        self.assertEqual(types[-2:], ["anchor", "end"])
        hook, anchor_scene = p["scenes"][0], p["scenes"][-2]
        self.assertEqual((hook["anchor"]["kind"], hook["anchor"]["frames"]), ("intro", hook["duration"]))
        self.assertEqual((anchor_scene["anchor"]["kind"], anchor_scene["anchor"]["frames"]),
                         ("outro", anchor_scene["duration"]))
        self.assertEqual(hook["anchor"]["src"], a["intro"]["src"])
        self.assertEqual(anchor_scene["anchor"]["src"], a["outro"]["src"])
        self.assertNotIn("code", anchor_scene)
        for s in p["scenes"][1:-2]:
            self.assertNotIn("anchor", s)
        self.assertTrue((work / "public" / a["intro"]["src"]).is_file())
        self.assertTrue((work / "public" / a["outro"]["src"]).is_file())
        # default news stays plain: no anchor payload or anchor scene
        _, plain = props.build(str(story_path), "editorial", "silent", music="off")
        self.assertNotIn("anchor", plain)
        self.assertNotIn("anchor", [s["type"] for s in plain["scenes"]])

    def test_render_story_records_anchor_and_keeps_sidecar_and_result_info(self):
        from tt_shorts import props
        story_path = pathlib.Path(self.home.name) / "render-story.json"
        story_path.write_text(json.dumps(base_story(id="render-anchor"), ensure_ascii=False), encoding="utf-8")
        out = pathlib.Path(self.home.name) / "out.mp4"
        fake_render = lambda work, p, target: (pathlib.Path(target).write_bytes(b"mp4") and target) or target  # noqa: E731
        with mock.patch.object(props, "render_video", side_effect=fake_render), \
                mock.patch.dict(os.environ, {"VEASY_PROBE": "0"}):
            res = engine.render_story(str(story_path), formats.get("news-anchor"), "silent", out_path=str(out))
        self.assertTrue(res["file"])
        self.assertTrue(res["anchor"]["enabled"])
        self.assertTrue(res["anchor"]["shot"])
        side = json.loads(pathlib.Path(res["props"]).read_text(encoding="utf-8"))
        self.assertEqual(side["anchor"]["shot"], res["anchor"]["shot"])
        self.assertEqual(side["scenes"][0]["anchor"]["kind"], "intro")
        self.assertEqual(side["scenes"][-2]["anchor"]["kind"], "outro")
        rows = variety._anchor_rows("tbilisi-today")
        self.assertEqual(rows[0]["story"], "render-anchor")
        self.assertEqual(rows[0]["shot"], res["anchor"]["shot"])

    def test_mouth_states_are_closed_in_silence_and_mid_open_in_speech(self):
        silent = anchor.mouth_states(0, 30, [])
        self.assertEqual(set(silent), {0})
        words = [{"text": "ა", "start": 0.0, "end": 0.4}, {"text": "ბ", "start": 0.4, "end": 0.8},
                 {"text": "გ", "start": 0.8, "end": 1.2}]
        a = anchor.mouth_states(0, 60, words)
        self.assertEqual(a, anchor.mouth_states(0, 60, words))
        self.assertTrue({1, 2} <= set(a))  # mid and open during speech
        self.assertEqual(a[-6:], [0] * 6)  # released closed after speech


if __name__ == "__main__":
    unittest.main()
