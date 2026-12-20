"""tbilisi.today's daily lane can pin the writer's target length per job (ops/daily.py --length).

The engine's default `news` window grew to 18-330 s for long stories and the anchor; the writer aims 30-60 s
for it. The tbilisi.today tick keeps its Shorts near the old 18-45 s by passing `--length standard` (38 s):
the target travels in the job's overrides to the writer and is not a format key.
"""
import os
import tempfile
import unittest
from unittest import mock

from tt_shorts import queue, scenarios


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"VEASY_HOME": self.tmp.name, "SHORTS_KAEASY_LEARN": "0"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


class QueueLength(Home):
    def test_length_is_not_a_format_key(self):
        self.assertEqual(queue._format_overrides({"length": "standard", "look": "editorial"}), {"look": "editorial"})

    def test_add_accepts_a_length_and_refuses_a_bad_one(self):
        job, _ = queue.add(source="tbilisi-today", ref=24835, overrides={"length": "standard"})
        self.assertEqual(job["overrides"]["length"], "standard")
        with self.assertRaises(scenarios.ScenarioError):
            queue.add(source="tbilisi-today", ref=24836, overrides={"length": "forever"})

    def test_the_writer_gets_the_jobs_length(self):
        job, _ = queue.add(source="tbilisi-today", ref=24837, overrides={"length": "standard"})
        seen = {}

        def fake_write(*args, **kwargs):
            seen.update(kwargs)
            raise RuntimeError("stop after the writer call")

        with mock.patch("tt_shorts.engine.write_story", side_effect=fake_write):
            queue.process(queue.get(job["id"]))
        self.assertEqual(seen.get("length"), "standard")
        self.assertEqual(seen.get("format_name"), "news")

    def test_a_job_without_a_length_keeps_the_formats_window(self):
        job, _ = queue.add(source="tbilisi-today", ref=24838)
        seen = {}

        def fake_write(*args, **kwargs):
            seen.update(kwargs)
            raise RuntimeError("stop after the writer call")

        with mock.patch("tt_shorts.engine.write_story", side_effect=fake_write):
            queue.process(queue.get(job["id"]))
        self.assertIn("length", seen)
        self.assertIsNone(seen["length"])


class DailyLength(Home):
    def _run(self, argv):
        from ops import daily
        added = []

        def fake_add(brand, source, ref, fmt, overrides=None, priority=0, **kw):
            added.append({"ref": ref, "fmt": fmt, "overrides": dict(overrides or {})})
            return {"id": f"j{len(added)}"}, True

        picks = [{"id": 1, "category": "politics", "source_count": 3, "headline": "h1"},
                 {"id": 2, "category": "economy", "source_count": 4, "headline": "h2"}]
        with mock.patch.object(daily.queue, "listing", return_value=[]), \
                mock.patch.object(daily.queue, "add", side_effect=fake_add), \
                mock.patch.object(daily.tbilisi_today, "candidates", return_value=picks), \
                mock.patch.object(daily, "scores", return_value={}), \
                mock.patch("builtins.print"):
            daily.main(argv)
        return added

    def test_length_flag_reaches_every_picked_job(self):
        added = self._run(["--run", "0", "--length", "standard"])
        self.assertEqual([a["overrides"].get("length") for a in added], ["standard", "standard"])

    def test_without_the_flag_jobs_carry_no_length(self):
        added = self._run(["--run", "0"])
        self.assertEqual([a["overrides"].get("length") for a in added], [None, None])


if __name__ == "__main__":
    unittest.main()
