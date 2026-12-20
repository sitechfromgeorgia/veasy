"""Formats and the news-anchor format: anchor mode validation and render keys."""
import pathlib
import unittest

from tt_shorts import anchor, engine, formats

ROOT = pathlib.Path(__file__).resolve().parent.parent


class NewsAnchorFormat(unittest.TestCase):
    def test_news_anchor_uses_the_studio_anchor(self):
        f = formats.get("news-anchor")
        self.assertEqual((f["anchor"], f["outro"], f["engine"], f["voice"]), ("bob-studio", "card", "remotion", "family"))
        self.assertEqual((f["min_seconds"], f["max_seconds"]), (18, 330))
        self.assertIn("news-anchor", formats.load_all())
        self.assertIn("news-anchor", engine.options()["formats"])

    def test_default_news_stays_off(self):
        self.assertEqual(formats.get("news")["anchor"], "off")
        self.assertEqual(formats.get("news-roll")["anchor"], "off")

    def test_news_and_anchor_cover_60_to_180_plus_seconds(self):
        for name in ("news", "news-roll", "news-anchor"):
            f = formats.get(name)
            self.assertGreaterEqual(f["max_seconds"], 180, name)
            self.assertGreaterEqual(f["min_seconds"], 18, name)
        self.assertEqual(formats.get("news-anchor", aspect="horizontal")["max_seconds"], 330)

    def test_anchor_is_validated_and_forwarded_to_props(self):
        self.assertEqual(formats.get("news", anchor="bob-studio")["anchor"], "bob-studio")
        with self.assertRaises(formats.FormatError):
            formats.get("news", anchor="magic")
        self.assertIn("anchor", formats.RENDER_KEYS)
        self.assertEqual(formats.render_keys(formats.get("news-anchor"))["anchor"], "bob-studio")
        self.assertEqual(formats.render_keys(formats.get("news"))["anchor"], "off")
        self.assertEqual(list(formats.ANCHOR_MODES), list(anchor.MODES))

    def test_options_list_anchor_modes_and_brand_config(self):
        o = engine.options("tbilisi-today")["anchor"]
        self.assertEqual(o["modes"], ["off", "bob-studio"])
        self.assertEqual(o["format"], "news-anchor")
        self.assertEqual(o["brand"]["anchors"], {"a": {"voice": "anchor"}, "b": {"voice": "clear"}})
        self.assertIn("pack", o)
        self.assertIn("tbilisi-today", engine.options("sitech")["brands"])


if __name__ == "__main__":
    unittest.main()
