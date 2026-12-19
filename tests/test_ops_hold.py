"""The video lanes hold a job whose caption KAeasy refuses, and send everything else (audit P0-3).

Senders are mocked: no Facebook, no Telegram, no network. The quarantine path is a temp file."""
import contextlib
import io
import json
import os
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ops import facebook_top, telegram_top  # noqa: E402
from tests.isolated_kaeasy import IsolatedKaeasy  # noqa: E402
from tt_shorts import social_copy  # noqa: E402

KAEASY = pathlib.Path("/root/.hermes/shared-plugins/kaeasy/lint.py")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.q = self.dir / "quarantine.jsonl"
        self._env = mock.patch.dict(os.environ, {"KAEASY_QUARANTINE_PATH": str(self.q)})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self.tmp.cleanup()

    def quarantined(self):
        return [json.loads(x) for x in self.q.read_text(encoding="utf-8").splitlines()] if self.q.exists() else []

    def job(self, n, lines, narration="ეს არის საკმარისად გრძელი ქართული ტექსტი ამბის შესახებ."):
        video = self.dir / f"{n}.mp4"
        video.write_bytes(b"x")
        story = self.dir / f"{n}.json"
        story.write_text(json.dumps({"id": n, "narration": narration, "date": "2999-01-01T00:00:00Z",
                                     "scenes": [{"type": "hook", "lines": lines}]}, ensure_ascii=False),
                         encoding="utf-8")
        return {"id": f"job{n}", "ref": str(n), "story": str(story), "brand": "tbilisi-today", "priority": 1,
                "result": {"file": str(video)}}


class FacebookTop(Base):
    def run_main(self, jobs, caption_for):
        sent = []
        todo = [(float(i), j, j["result"]["file"]) for i, j in enumerate(jobs)]
        out = io.StringIO()
        with mock.patch.object(facebook_top, "RECEIPTS", self.dir / "r.jsonl"), \
                mock.patch.object(facebook_top, "_mark_path", return_value=self.dir / "mark.json"), \
                mock.patch.object(facebook_top, "candidates", return_value=todo), \
                mock.patch.object(facebook_top, "caption_for", caption_for), \
                mock.patch.object(facebook_top.facebook, "send_video",
                                  side_effect=lambda f, c, dry=False, brand=None: sent.append((f, c)) or {"ok": True}), \
                mock.patch.object(sys, "argv", ["facebook_top", "--ignore-gap", "--pause", "0", "--max", "5",
                                                "--batch", "1"]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = facebook_top.main()
        return rc, sent, json.loads(out.getvalue())

    def test_a_blocked_caption_is_quarantined_and_the_next_job_takes_its_slot(self):
        bad, good = self.job(1, ["ა"]), self.job(2, ["ბ"])

        def caption_for(job, pack):
            if job["ref"] == "1":
                raise social_copy.Blocked("ტექსტი ФСБ", [{"check": "cyrillic"}], ["cyrillic: ФСБ"], "0.7.2+x", "summary")
            return "CAPTION " + job["ref"]
        rc, sent, out = self.run_main([bad, good], caption_for)
        self.assertEqual(rc, 0)
        self.assertEqual([c for _, c in sent], ["CAPTION 2"])  # batch is 1: the held job did not use it
        held = [r for r in out["results"] if r["action"] == "held"]
        self.assertEqual(held[0]["cid"], "1")
        q = self.quarantined()
        self.assertEqual((q[0]["path"], q[0]["ref"], q[0]["surface"]), ("facebook_top", "1", "facebook"))
        self.assertEqual(q[0]["reasons"], ["cyrillic: ФСБ"])

    def test_a_gate_error_holds_too_and_is_not_written_twice(self):
        job = self.job(3, ["ა"])

        def caption_for(job, pack):
            raise social_copy.GateError("ტექსტი", "kaeasy import failed", "title")
        for _ in range(2):
            rc, sent, out = self.run_main([job], caption_for)
            self.assertEqual(sent, [])
        self.assertEqual(len(self.quarantined()), 1)
        self.assertTrue(self.quarantined()[0]["reasons"][0].startswith("gate_error"))


class TelegramTop(IsolatedKaeasy, Base):
    def setUp(self):
        super().setUp()
        self.isolate()

    def tearDown(self):
        self.restore()
        super().tearDown()


    def run_main(self, jobs):
        sent = []
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(telegram_top, "MARK", self.dir / "tg.json"), \
                mock.patch.object(telegram_top, "TG_NEWS_STATE", self.dir / "none.json"), \
                mock.patch.object(telegram_top.queue, "listing", return_value=jobs), \
                mock.patch.object(telegram_top.telegram, "send_video",
                                  side_effect=lambda f, c, buttons=None, **kw: sent.append(c) or len(sent)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = telegram_top.main()
        return rc, sent, out.getvalue(), err.getvalue()

    @unittest.skipUnless(KAEASY.is_file(), "kaeasy not installed")
    def test_a_title_with_cyrillic_is_held_and_a_clean_one_is_sent(self):
        bad = self.job(1, ["ფსბ (ФСБ) განაცხადა"])
        good = self.job(2, ["ახალი ამბავი თბილისიდან"])
        rc, sent, out, err = self.run_main([bad, good])
        self.assertEqual(rc, 0)
        self.assertEqual(len(sent), 1)
        self.assertIn("ახალი ამბავი", sent[0])
        self.assertIn("1 held by KAeasy", out)
        q = self.quarantined()
        self.assertEqual([(r["path"], r["ref"], r["surface"]) for r in q], [("telegram_top", "1", "telegram")])
        self.assertIn("cyrillic", q[0]["reasons"][0])

    def test_when_kaeasy_cannot_be_imported_nothing_is_sent(self):
        good = self.job(2, ["ახალი ამბავი თბილისიდან"])

        def boom(text, *a, **k):
            raise social_copy.GateError(text, "kaeasy import failed", k.get("field"))
        with mock.patch.object(social_copy, "guard", boom):
            rc, sent, out, err = self.run_main([good])
        self.assertEqual(sent, [])
        self.assertIn("gate_error", self.quarantined()[0]["reasons"][0])
        self.assertIn("HELD", err)


if __name__ == "__main__":
    unittest.main()
