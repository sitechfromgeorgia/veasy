"""Tests for brand-pack portability in tt_shorts/social_copy.py."""
import importlib
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

from tests.isolated_kaeasy import IsolatedKaeasy
from tt_shorts import brand, quarantine, social_copy

KAEASY_PLUGINS = "/root/.hermes/shared-plugins"


ROOT = pathlib.Path(__file__).resolve().parent.parent


class SocialCopyBrandPortability(IsolatedKaeasy, unittest.TestCase):
    def setUp(self):
        self.isolate()  # an earlier test in a full run leaves the real (or a fake) `kaeasy` in sys.modules

    def tearDown(self):
        self.restore()

    def test_sitech_caption_uses_pack_hashtags_wordmark_and_has_no_tbilisi_leak(self):
        cap = social_copy.caption(
            "ახალი ხელსაწყო დეველოპერებისთვის",
            "კომპანია SiTech-მა ახალი ღია ბიბლიოთეკა გამოუშვა.",
            "https://sitech.ge/ka/blog/veasy/?utm_source=facebook",
            kind="video",
            category="ai",
            brand="sitech",
        )
        self.assertIn("🎬 ვიდეო · ხელოვნური ინტელექტი", cap)
        self.assertIn("sitech.ge", cap)
        for tag in brand.load("sitech")["social"]["hashtags"]:
            self.assertIn(tag, cap)
        self.assertIn("#ხელოვნურიინტელექტი", cap)
        self.assertNotIn("tbilisi", cap.lower())
        self.assertNotIn("თბილისი", cap)

    def test_tbilisi_today_caption_keeps_own_tags_and_wordmark(self):
        cap = social_copy.caption(
            "რუსთაველზე მოძრაობა შეიზღუდება",
            "მერიის ცნობით, ცვლილება დილის რვიდან იმოქმედებს.",
            "https://tbilisi.today/stories/33070",
            kind="photo",
            category="politics",
            brand="tbilisi-today",
        )
        self.assertIn("📰 სიახლე · პოლიტიკა", cap)
        self.assertIn("tbilisi.today", cap)
        self.assertIn("#tbilisitoday", cap)
        self.assertIn("#პოლიტიკა", cap)

    def test_pack_without_social_refuses(self):
        bare = json.loads((ROOT / "brands" / "sitech" / "brand.json").read_text(encoding="utf-8"))
        bare.pop("social", None)
        bare["name"] = "bare"
        with self.assertRaisesRegex(brand.BrandError, "this brand has no social config"):
            social_copy.caption("სათაური", "ტექსტი", brand=bare)
        with self.assertRaisesRegex(brand.BrandError, "this brand has no social config"):
            social_copy.hashtags(brand=bare)

    def test_guard_loads_plugins_dir_dynamically_from_pack_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            plug_root = pathlib.Path(tmp) / "plugins"
            (plug_root / "kaeasy").mkdir(parents=True)
            (plug_root / "kaeasy" / "__init__.py").write_text("", encoding="utf-8")
            (plug_root / "kaeasy" / "fix.py").write_text(
                "def fix_text(t):\n    return t.replace('FOO', 'BAR'), ['test']\n",
                encoding="utf-8",
            )
            (plug_root / "kaeasy" / "lint.py").write_text(
                "def check_text(t, mode='social', strict=False):\n    return []\n",
                encoding="utf-8",
            )
            social_copy._KAEASY_CACHE.clear()
            fixed, findings = social_copy.guard("ტესტი FOO https://sitech.ge/x", plugins_dir=str(plug_root))
            self.assertIn("BAR", fixed)
            self.assertIn("https://sitech.ge/x", fixed)
            self.assertEqual(findings, [])


def fake_plugins(tmp, fix="return t, []", check="return []", strict=("dash",)):
    """A temporary `kaeasy` package: fix_text and check_text bodies are given as source."""
    root = pathlib.Path(tmp) / "plugins"
    (root / "kaeasy").mkdir(parents=True)
    (root / "kaeasy" / "__init__.py").write_text("", encoding="utf-8")
    (root / "kaeasy" / "fix.py").write_text(f"def fix_text(t):\n    {fix}\n", encoding="utf-8")
    (root / "kaeasy" / "lint.py").write_text(
        "from dataclasses import dataclass, asdict\n"
        "@dataclass\nclass F:\n    check: str\n    severity: str\n    message: str\n    snippet: str\n"
        "    def as_dict(self):\n        return asdict(self)\n"
        f"STRICT = {set(strict)!r}\n"
        f"def check_text(t, mode='social', strict=False):\n    {check}\n", encoding="utf-8")
    return str(root)


class GuardFailsClosed(IsolatedKaeasy, unittest.TestCase):
    """Nothing public without KAeasy (audit 2026-12-15, P0-3): a missing KAeasy, a crashed one and a strict
    error that survives ka_fix all raise Blocked; only a clean text passes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.isolate()

    def tearDown(self):
        self.restore()
        self.tmp.cleanup()

    def test_a_failed_import_raises_instead_of_passing(self):
        empty = pathlib.Path(self.tmp.name) / "nothing"
        empty.mkdir()
        with self.assertRaises(social_copy.GateError) as cm:
            social_copy.guard("ტექსტი", plugins_dir=str(empty))
        self.assertIsInstance(cm.exception, social_copy.Blocked)
        self.assertEqual(cm.exception.text, "ტექსტი")
        self.assertTrue(cm.exception.reasons[0].startswith("gate_error: kaeasy import failed"))

    def test_a_failed_import_is_retried_not_cached(self):
        plug = pathlib.Path(self.tmp.name) / "late"
        plug.mkdir()
        with self.assertRaises(social_copy.GateError):
            social_copy.guard("ტექსტი", plugins_dir=str(plug))
        (plug / "kaeasy").mkdir()
        importlib.invalidate_caches()
        (plug / "kaeasy" / "__init__.py").write_text("", encoding="utf-8")
        (plug / "kaeasy" / "fix.py").write_text("def fix_text(t):\n    return t, []\n", encoding="utf-8")
        (plug / "kaeasy" / "lint.py").write_text("def check_text(t, mode='social', strict=False):\n    return []\n",
                                                  encoding="utf-8")
        self.assertEqual(social_copy.guard("ტექსტი", plugins_dir=str(plug)), ("ტექსტი", []))

    def test_a_crashing_linter_is_a_gate_error(self):
        plug = fake_plugins(self.tmp.name, check="raise RuntimeError('boom')")
        with self.assertRaises(social_copy.GateError) as cm:
            social_copy.guard("ტექსტი", plugins_dir=plug)
        self.assertIn("kaeasy failed: RuntimeError", cm.exception.reasons[0])

    def test_a_strict_error_that_survives_the_fix_blocks(self):
        plug = fake_plugins(
            self.tmp.name,
            check="return [F('dash','error','m','a - b')] if strict else [F('dash','error','m','a - b')]")
        with self.assertRaises(social_copy.Blocked) as cm:
            social_copy.guard("ა - ბ", plugins_dir=plug, field="title")
        b = cm.exception
        self.assertEqual(b.field, "title")
        self.assertEqual(b.findings[0]["check"], "dash")
        self.assertEqual(b.reasons, ["dash: a - b"])
        self.assertEqual(b.text, "ა - ბ")

    def test_the_fixer_runs_first_and_a_repaired_text_passes(self):
        plug = fake_plugins(self.tmp.name, fix="return t.replace('FOO', 'BAR'), ['x']",
                            check="return [F('dash','error','m','x')] if 'FOO' in t else []")
        self.assertEqual(social_copy.guard("ტესტი FOO", plugins_dir=plug), ("ტესტი BAR", []))

    def test_warnings_are_returned_and_do_not_block(self):
        plug = fake_plugins(self.tmp.name,
                            check="return [] if strict else [F('learned_hint','warn','m','x')]")
        fixed, findings = social_copy.guard("ტესტი", plugins_dir=plug)
        self.assertEqual(fixed, "ტესტი")
        self.assertEqual([f["check"] for f in findings], ["learned_hint"])

    def test_a_non_strict_error_does_not_block(self):
        plug = fake_plugins(self.tmp.name, check="return [] if strict else [F('no_space_after','error','m','x')]")
        self.assertEqual(social_copy.guard("ტესტი", plugins_dir=plug)[0], "ტესტი")

    def test_block_false_only_reports(self):
        plug = fake_plugins(self.tmp.name, check="return [F('dash','error','m','x')]")
        fixed, findings = social_copy.guard("ტესტი", plugins_dir=plug, block=False)
        self.assertEqual(len(findings), 1)

    def test_urls_are_masked_while_judged_and_restored(self):
        plug = fake_plugins(self.tmp.name, check="return [F('dash','error','m','x')] if 'http' in t else []")
        fixed, _ = social_copy.guard("ტესტი https://tbilisi.today/stories/1", plugins_dir=plug)
        self.assertIn("https://tbilisi.today/stories/1", fixed)

    def test_caption_raises_on_a_blocked_summary_and_names_the_field(self):
        plug = fake_plugins(self.tmp.name, check="return [F('cyrillic','error','m','ФСБ')] if 'ФСБ' in t else []")
        with mock.patch.object(social_copy.packs, "require_social",
                               return_value=(brand.load("tbilisi-today"), {"kaeasy_plugins": plug})):
            with self.assertRaises(social_copy.Blocked) as cm:
                social_copy.caption("სათაური", "ფსბ (ФСБ) განაცხადა", "https://tbilisi.today/stories/1",
                                    brand="tbilisi-today")
            self.assertEqual(cm.exception.field, "summary")

    def test_caption_judges_only_the_published_part_of_a_long_summary(self):
        plug = fake_plugins(self.tmp.name, check="return [F('cyrillic','error','m','ФСБ')] if 'ФСБ' in t else []")
        long_ok = "ეს არის სუფთა წინადადება. " * 10 + "ФСБ"
        with mock.patch.object(social_copy.packs, "require_social",
                               return_value=(brand.load("tbilisi-today"), {"kaeasy_plugins": plug})):
            cap = social_copy.caption("სათაური", long_ok, "", summary_limit=100, brand="tbilisi-today")
        self.assertNotIn("ФСБ", cap)

    def test_a_lede_equal_to_the_title_is_dropped(self):
        title = "სტრასბურგის სასამართლომ პასუხისმგებლობა რუსეთს დააკისრა"
        plug = fake_plugins(self.tmp.name)
        with mock.patch.object(social_copy.packs, "require_social",
                               return_value=(brand.load("tbilisi-today"), {"kaeasy_plugins": plug})):
            cap = social_copy.caption(title, title + ".", "https://tbilisi.today/stories/1", brand="tbilisi-today")
            other = social_copy.caption(title, "სხვა წინადადება.", "https://tbilisi.today/stories/1",
                                        brand="tbilisi-today")
        self.assertEqual(cap.count("სასამართლომ"), 0)  # the headline is in capitals; a repeated lede would be here
        self.assertIn("სხვა წინადადება.", other)

    def test_a_leading_sentence_that_repeats_the_title_is_dropped_the_rest_kept(self):
        t = "სტრასბურგის სასამართლომ პასუხისმგებლობა რუსეთს დააკისრა"
        self.assertEqual(social_copy.without_title(t + ". მეორე წინადადება.", t), "მეორე წინადადება.")
        self.assertEqual(social_copy.without_title(t + ".", t), "")
        self.assertEqual(social_copy.without_title("სხვა. " + t + ".", t), "სხვა. " + t + ".")

    def test_same_text(self):
        self.assertTrue(social_copy.same_text("ა ბ გ.", "ა  ბ გ"))
        self.assertTrue(social_copy.same_text("„ა ბ“", "ა ბ"))
        self.assertFalse(social_copy.same_text("ა ბ გ", "ა ბ გ დ"))
        self.assertFalse(social_copy.same_text("", ""))


@unittest.skipUnless(pathlib.Path(KAEASY_PLUGINS, "kaeasy", "lint.py").is_file(), "kaeasy not installed")
class GuardWithRealKaeasy(IsolatedKaeasy, unittest.TestCase):
    """The same guard over the real KAeasy, on the verbatim errors of the audit's Appendix B."""

    def setUp(self):
        self.isolate()

    def tearDown(self):
        self.restore()

    def test_a_clean_text_passes_and_cyrillic_blocks(self):
        self.assertEqual(social_copy.guard("ახალი ამბავი.", plugins_dir=KAEASY_PLUGINS)[0], "ახალი ამბავი.")
        with self.assertRaises(social_copy.Blocked) as cm:
            social_copy.guard("(ФСБ) განაცხადა", plugins_dir=KAEASY_PLUGINS)
        self.assertEqual({f["check"] for f in cm.exception.findings}, {"cyrillic"})
        self.assertTrue(cm.exception.version and cm.exception.version[0].isdigit())

    def test_the_dash_is_fixed_not_blocked(self):
        fixed, _ = social_copy.guard("დაადგინა \u2013 საქართველომ გადაიხადოს", plugins_dir=KAEASY_PLUGINS)
        self.assertNotIn("\u2013", fixed)


class QuarantineLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.tmp.name) / "q.jsonl"
        self._env = mock.patch.dict(os.environ, {"KAEASY_QUARANTINE_PATH": str(self.path)})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self.tmp.cleanup()

    def test_default_path_is_overridable(self):
        self.assertEqual(quarantine.path(), self.path)
        with mock.patch.dict(os.environ):
            os.environ.pop("KAEASY_QUARANTINE_PATH")
            self.assertEqual(str(quarantine.path()), "/root/.hermes/shared-knowledge/kaeasy/quarantine.jsonl")

    def test_one_json_line_with_the_agreed_fields(self):
        b = social_copy.Blocked("ტექსტი ФСБ", [{"check": "cyrillic"}], ["cyrillic: ФСБ"], "0.7.2+db1bf6d", "summary")
        self.assertTrue(quarantine.hold(b, "fb_news", 48078, "facebook"))
        rec = json.loads(self.path.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(sorted(rec), ["kaeasy_version", "path", "reasons", "ref", "surface", "text", "ts"])
        self.assertEqual((rec["path"], rec["ref"], rec["surface"]), ("fb_news", "48078", "facebook"))
        self.assertEqual(rec["reasons"], ["cyrillic: ФСБ"])
        self.assertEqual(rec["kaeasy_version"], "0.7.2+db1bf6d")

    def test_the_same_item_is_not_written_twice(self):
        self.assertTrue(quarantine.record("tg_news", 1, "telegram", "ტექსტი", ["x"]))
        self.assertFalse(quarantine.record("tg_news", 1, "telegram", "ტექსტი", ["x"]))
        self.assertTrue(quarantine.record("tg_news", 1, "telegram", "სხვა ტექსტი", ["x"]))
        self.assertTrue(quarantine.record("tg_news", 2, "telegram", "ტექსტი", ["x"]))
        self.assertEqual(len(self.path.read_text(encoding="utf-8").splitlines()), 3)

    def test_the_version_is_read_from_a_kaeasy_folder(self):
        d = pathlib.Path(self.tmp.name) / "kaeasy"
        (d / ".git" / "refs" / "heads").mkdir(parents=True)
        (d / "plugin.yaml").write_text("name: kaeasy\nversion: 0.7.2\n", encoding="utf-8")
        (d / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (d / ".git" / "refs" / "heads" / "main").write_text("db1bf6d" + "0" * 33 + "\n", encoding="utf-8")
        self.assertEqual(quarantine.kaeasy_version(str(d / "lint.py")), "0.7.2+db1bf6d")
        self.assertIsNone(quarantine.kaeasy_version(None))


class BadgeLine(unittest.TestCase):
    """One builder for the first line of a caption: Facebook's caption and Telegram's video post both start with it."""

    def test_a_video_names_its_kind_and_the_category(self):
        self.assertEqual(social_copy.badge("video", category="crime"), "🎬 ვიდეო · კრიმინალი")
        self.assertEqual(social_copy.badge("video", category="world"), "🎬 ვიდეო · მსოფლიო")

    def test_a_photo_uses_the_packs_kicker(self):
        self.assertEqual(social_copy.badge("photo", category="politics", brand="tbilisi-today"), "📰 სიახლე · პოლიტიკა")
        self.assertEqual(social_copy.badge(), "📰 სიახლე")

    def test_a_category_already_in_georgian_wins_over_the_key(self):
        self.assertEqual(social_copy.badge("video", category="crime", category_ka="მორგებული"), "🎬 ვიდეო · მორგებული")

    def test_a_category_the_pack_has_no_word_for_adds_nothing_and_never_the_raw_key(self):
        for category in (None, "", "no-such-category"):
            self.assertEqual(social_copy.badge("video", category=category), "🎬 ვიდეო")

    def test_the_pack_decides_the_words(self):
        self.assertEqual(social_copy.badge("video", category="ai", brand="sitech"), "🎬 ვიდეო · ხელოვნური ინტელექტი")

    def test_a_pack_without_social_refuses(self):
        bare = json.loads((ROOT / "brands" / "sitech" / "brand.json").read_text(encoding="utf-8"))
        bare.pop("social", None)
        bare["name"] = "bare"
        with self.assertRaisesRegex(brand.BrandError, "this brand has no social config"):
            social_copy.badge("video", brand=bare)

    def test_caption_starts_with_the_same_line(self):
        for kind, category in (("video", "crime"), ("photo", "politics"), ("video", None), ("video", "no-such-category")):
            with self.subTest(kind=kind, category=category), \
                    mock.patch.object(social_copy, "guard", lambda t, **k: (t, [])):
                cap = social_copy.caption("სათაური", "", "", kind=kind, category=category)
            self.assertEqual(cap.split("\n")[0], social_copy.badge(kind, category=category))


if __name__ == "__main__":
    unittest.main()


class GuardCountsItsDecisions(IsolatedKaeasy, unittest.TestCase):
    """Every guard decision reaches KAeasy's statistics (when that KAeasy has them), and a counter that fails
    can never change a decision."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.isolate()

    def tearDown(self):
        self.restore()
        self.tmp.cleanup()

    def plugins(self, fix="return t, []", check="return []", stats="calls = []\ndef record_gate(o, c=None, r=None):\n    calls.append((o, c, r))\n    return True\n"):
        root = fake_plugins(self.tmp.name, fix=fix, check=check)
        if stats is not None:
            (pathlib.Path(root) / "kaeasy" / "stats.py").write_text(stats, encoding="utf-8")
        return root

    def calls(self):
        import kaeasy.stats
        return kaeasy.stats.calls

    def test_pass_fixed_and_held_are_counted_with_the_channel(self):
        plug = self.plugins(fix="return t.replace('x', 'y'), [1]",
                            check="return [F('dash','error','m','a')] if '-' in t else []")
        social_copy.guard("ტექსტი", plugins_dir=plug, channel="telegram")
        social_copy.guard("xტექსტი", plugins_dir=plug, channel="telegram")
        with self.assertRaises(social_copy.Blocked):
            social_copy.guard("ტექ-სტი", plugins_dir=plug, channel="facebook")
        self.assertEqual([c[:2] for c in self.calls()],
                         [("pass", "telegram"), ("fixed", "telegram"), ("held", "facebook")])
        self.assertEqual(self.calls()[2][2], ["dash"])

    def test_a_gate_error_is_counted_as_error(self):
        plug = self.plugins(check="raise RuntimeError('boom')")
        with self.assertRaises(social_copy.GateError):
            social_copy.guard("ტექსტი", plugins_dir=plug, channel="site_thread")
        self.assertEqual(self.calls()[0][:2], ("error", "site_thread"))

    def test_a_kaeasy_without_statistics_still_gates(self):
        plug = self.plugins(stats=None)
        self.assertEqual(social_copy.guard("ტექსტი", plugins_dir=plug), ("ტექსტი", []))

    def test_a_counter_that_raises_never_changes_the_decision(self):
        plug = self.plugins(stats="def record_gate(o, c=None, r=None):\n    raise OSError('disk full')\n")
        self.assertEqual(social_copy.guard("ტექსტი", plugins_dir=plug), ("ტექსტი", []))
