import json
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

from tt_shorts import (captions, engine, eyes, flash, formats, motion_rules, probe, profile, props, queue, speech, store,
                       swipe)

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "anchor-news.json"


def words(text="ერთი ორი სამი ოთხი ხუთი ექვსი შვიდი"):
    return [{"text": t, "start": round(i * 0.4, 3), "end": round(i * 0.4 + 0.3, 3)}
            for i, t in enumerate(text.split())]


class ProfileTests(unittest.TestCase):
    def test_vertical_matches_existing_layout(self):
        p = profile.get("vertical")
        self.assertEqual((p["W"], p["H"], p["SIDE"]), (1080, 1920, 64))
        self.assertEqual((p["SCENE_TOP"], p["SCENE_BOTTOM"], p["CAPTION_BOTTOM"]), (248, 1380, 1552))
        self.assertEqual((p["RAIL_X"], p["RAIL_Y"]), (940, 1100))
        self.assertTrue(p["HAS_RAIL"])
        self.assertEqual(profile.problems(p), [])

    def test_horizontal_is_a_separate_valid_profile(self):
        p = profile.get("horizontal")
        self.assertEqual((p["W"], p["H"]), (1920, 1080))
        self.assertEqual(p["aspect"], "16:9")
        self.assertEqual((p["CAPTION_LEFT"], p["CAPTION_RIGHT"], p["CAPTION_BOTTOM"]), (96, 1824, 920))
        self.assertFalse(p["HAS_RAIL"])
        self.assertIsNone(p["RAIL_X"])
        self.assertEqual(profile.problems(p), [])

    def test_aliases_formats_and_unknown(self):
        self.assertEqual(profile.get("16:9")["aspect"], "16:9")
        self.assertEqual(profile.from_format({})["aspect"], "9:16")
        self.assertEqual(profile.from_format({"aspect": "horizontal"})["aspect"], "16:9")
        self.assertEqual(profile.from_format("landscape")["W"], 1920)
        with self.assertRaises(ValueError):
            profile.get("square")

    def test_get_is_a_copy(self):
        p = profile.get("vertical")
        p["W"] = 1
        self.assertEqual(profile.get("vertical")["W"], 1080)


class FormatAspect(unittest.TestCase):
    def test_aspect_defaults_validates_and_forwards(self):
        self.assertEqual(formats.DEFAULTS["aspect"], "vertical")
        self.assertIn("aspect", formats.RENDER_KEYS)
        self.assertEqual(formats.get("news")["aspect"], "vertical")
        self.assertEqual(formats.load_all()["news-anchor"]["aspect"], "vertical")
        self.assertEqual(formats.get("news", aspect="horizontal")["aspect"], "horizontal")
        self.assertEqual(formats.render_keys(formats.get("news", aspect="horizontal"))["aspect"], "horizontal")
        with self.assertRaises(formats.FormatError):
            formats.get("news", aspect="square")
        self.assertEqual(engine.options()["aspects"], ["vertical", "horizontal"])
        self.assertEqual(engine.options(section="profiles")["profiles"]["horizontal"]["W"], 1920)

    def test_cli_offers_aspect_on_still(self):
        with mock.patch.object(engine, "still", side_effect=lambda a: (a.aspect, a.format)) as still:
            self.assertEqual(engine.main(["still", "x.json", "--aspect", "horizontal"]), ("horizontal", None))
            still.assert_called_once()
        with mock.patch.object(engine, "qa", side_effect=lambda a: (a.aspect, a.format)) as qa:
            self.assertEqual(engine.main(["qa", "x.mp4", "--format", "news", "--aspect", "horizontal"]),
                             ("horizontal", "news"))
            qa.assert_called_once()

    def test_queue_override_names_and_ids(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"VEASY_HOME": home}):
            j, created = queue.add(story=str(FIXTURE), overrides={"aspect": "horizontal"})
            self.assertTrue(created)
            self.assertTrue(j["name"].endswith("-16x9"), j["name"])
            self.assertEqual(formats.get(j["format"], **j["overrides"])["aspect"], "horizontal")
            v, _ = queue.add(story=str(FIXTURE))
            self.assertFalse(v["name"].endswith("-16x9"))
            self.assertNotEqual(j["id"], v["id"])


class CaptionsProfile(unittest.TestCase):
    def test_horizontal_layout_uses_its_band(self):
        w = words("ერთი ორი სამი ოთხი ხუთი ექვსი შვიდი რვა ცხრა ათი")
        h = profile.get("horizontal")
        cap = captions.layout(w, "page", profile=h)
        self.assertEqual((cap["left"], cap["right"], cap["width"], cap["bottom"]), (96, 1824, 1728, 920))
        self.assertEqual(cap["band"], 1728)
        self.assertEqual(captions.problems(cap, w, profile=h), [])
        for line in cap["lines"]:
            self.assertLessEqual(captions.width(" ".join(x["text"] for x in line["words"]), cap["size"]),
                                 1728 - 2 * captions.PAD + 0.5)
        self.assertLess(captions.reach(cap, h), 920)
        self.assertEqual(captions.reach(cap, h), round(920 - (2 * cap["size"] * cap["lineHeight"] + 28)))

    def test_vertical_captions_are_identical_with_profile(self):
        w = words()
        default = captions.layout(w, "page")
        vertical = captions.layout(w, "page", profile=profile.get("vertical"))
        self.assertEqual(default, vertical)
        self.assertEqual((default["left"], default["right"], default["width"], default["bottom"], default["band"]),
                         (140, 908, 768, 1552, 768))
        self.assertEqual(captions.problems(default, w), [])


class PropsProfile(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"VEASY_HOME": self.home.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.home.cleanup()

    def test_horizontal_silent_props_and_captions(self):
        work, p = props.build(str(FIXTURE), "editorial", "silent", music="off", aspect="horizontal")
        self.assertEqual(p["aspect"], "horizontal")
        self.assertEqual((p["profile"]["W"], p["profile"]["H"]), (1920, 1080))
        self.assertEqual((p["width"], p["height"]), (1920, 1080))
        cap = p["captions"]
        self.assertEqual((cap["left"], cap["right"], cap["width"], cap["bottom"]), (96, 1824, 1728, 920))
        self.assertEqual(captions.problems(cap, p["words"], profile=p["profile"]), [])
        self.assertTrue(work.name.endswith("-horizontal"), work.name)
        # default vertical is unchanged: 1080x1920, original caption box, original work dir name
        vwork, vp = props.build(str(FIXTURE), "editorial", "silent", music="off")
        self.assertEqual((vp["aspect"], vp["width"], vp["height"]), ("vertical", 1080, 1920))
        vc = vp["captions"]
        self.assertEqual((vc["left"], vc["right"], vc["width"], vc["bottom"]), (140, 908, 768, 1552))
        self.assertFalse(vwork.name.endswith("-horizontal"))
        self.assertNotEqual(work.name, vwork.name)
        self.assertEqual(vp["profile"], profile.get("vertical"))


class CheckProfile(unittest.TestCase):
    def test_probe_skips_rail_when_profile_has_none(self):
        h = profile.get("horizontal")
        rep = {"texts": [{"text": "მარჯვნივ", "region": "scene", "box": [1700, 700, 200, 80],
                          "family": "Brand", "weight": "400", "size": 40, "opacity": 1}]}
        self.assertEqual([x for x in probe.rules(rep, c=h) if x["rule"] == "rail"], [])
        self.assertEqual(probe.rules(rep, c=h), [])  # 1900 <= 1920, within scene band 160..800
        v = probe.constants()
        vrep = {"texts": [{"text": "მარჯვნივ", "region": "scene", "box": [900, 1150, 120, 60],
                           "family": "Brand", "weight": "400", "size": 40, "opacity": 1}]}
        self.assertTrue(any(x["rule"] == "rail" for x in probe.rules(vrep, c=v)))
        # horizontal caption bottom is 920
        crep = {"texts": [{"text": "ტიტრი", "region": "captions", "box": [100, 860, 600, 70],
                           "family": "Brand", "weight": "400", "size": 40, "opacity": 1}]}
        self.assertTrue(any(x["rule"] == "captions" for x in probe.rules(crep, c=h)))

    def test_motion_text_track_honours_profile(self):
        h = profile.get("horizontal")
        # right of the vertical rail is fine horizontally: no rail; within 1920x1080 and scene band 160..800
        item = {"id": "t", "text": "სათაური ერთი", "x0": 1500, "y0": 400, "x1": 1800, "y1": 700}
        ok = [(0.0, [item]), (2.0, [item])]
        self.assertEqual(motion_rules.check_texts_track(ok, profile=h)["holds"], [])
        # y > 800 enters the horizontal captions band
        bad_item = {"id": "t", "text": "სათაური ერთი", "x0": 100, "y0": 700, "x1": 500, "y1": 850}
        bad = [(0.0, [bad_item]), (2.0, [bad_item])]
        self.assertTrue(any("captions zone" in x for x in motion_rules.check_texts_track(bad, profile=h)["holds"]))

    def test_flash_grid_eyes_rail_and_swipe_band_from_profile(self):
        self.assertEqual(flash.grid_for(), (27, 48))
        self.assertEqual(flash.grid_for(profile.get("horizontal")), (48, 27))
        self.assertEqual(flash.grid_for("vertical"), (27, 48))
        h = profile.get("horizontal")
        self.assertEqual(eyes.safe_zone_ink([], [], profile=h), [])  # no rail horizontally
        self.assertEqual(swipe.ink_band(), (250, 1100))
        self.assertEqual(swipe.ink_band(profile.get("vertical")), (250, 1100))
        self.assertEqual(swipe.ink_band(h), (160, 800))

    def test_store_paths_only_suffix_horizontal(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"VEASY_HOME": home}):
            v = store.render_path("tbilisi-today", "24725", "news", "editorial", "page")
            h = store.render_path("tbilisi-today", "24725", "news", "editorial", "page", aspect="horizontal")
            self.assertFalse(v.name.endswith("-16x9.mp4"))
            self.assertTrue(h.name.endswith("-16x9.mp4"))
            self.assertEqual(store.job_name("b", "r", "news", aspect="vertical"), "b-r-news")
            self.assertEqual(store.job_name("b", "r", "news", aspect="horizontal"), "b-r-news-16x9")

    def test_qa_file_expected_size_and_sheet_from_profile(self):
        with tempfile.TemporaryDirectory() as d:
            fake = pathlib.Path(d) / "v.mp4"
            fake.write_bytes(b"x")
            hfmt = formats.get("news", aspect="horizontal")
            info = {"streams": [{"codec_type": "video", "width": 1920, "height": 1080},
                                {"codec_type": "audio"}], "format": {"duration": "25.0"}}
            with mock.patch.object(engine, "_probe", return_value=info), \
                    mock.patch.object(engine, "_loudness", return_value={"I": -16.0}), \
                    mock.patch.object(engine, "_sidecar", return_value={}), \
                    mock.patch.object(engine.swipe, "opening_ink", return_value=0.1), \
                    mock.patch.object(engine.flash, "measure", return_value={"checked": True, "area": 0.0,
                                                                             "signal": "luminance", "at": 0}) as fm, \
                    mock.patch.object(engine.subprocess, "run") as run:
                q = engine.qa_file(fake, hfmt)
            self.assertFalse([x for x in q["problems"] if "size " in x], q["problems"])
            self.assertEqual((q["aspect"], q["size"]), ("horizontal", [1920, 1080]))
            graph = run.call_args.args[0][run.call_args.args[0].index("-vf") + 1]
            self.assertIn("scale=480:270", graph)
            self.assertEqual(fm.call_args.kwargs.get("profile", {}).get("W"), 1920)
            with mock.patch.object(engine, "_probe", return_value=info), \
                    mock.patch.object(engine, "_loudness", return_value={"I": -16.0}), \
                    mock.patch.object(engine, "_sidecar", return_value={}), \
                    mock.patch.object(engine.swipe, "opening_ink", return_value=0.1), \
                    mock.patch.object(engine.flash, "measure", return_value={"checked": True, "area": 0.0,
                                                                             "signal": "luminance", "at": 0}), \
                    mock.patch.object(engine.subprocess, "run"):
                qv = engine.qa_file(fake, formats.get("news"))
            self.assertTrue(any("expected 1080x1920" in x for x in qv["problems"]), qv["problems"])


if __name__ == "__main__":
    unittest.main()
