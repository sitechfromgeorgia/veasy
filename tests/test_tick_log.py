"""ops/tick_log.py: the tick's one summary line (VL lane, 2026-12-17)."""
import datetime as dt
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

from ops import tick_log

NOW = dt.datetime(2026, 12, 17, 18, 30, 12, tzinfo=dt.timezone.utc)
RUN = {"summary": {"busy": False, "queued": 118, "attempted": 4, "done": 2, "held": 0, "failed": 1, "retry": 1,
                   "stale": 3, "seconds": 1830}}


class Line(unittest.TestCase):
    def test_every_number_the_owner_asked_for_is_on_one_line(self):
        text = tick_log.line(RUN, {"picks": [{}] * 12}, tg=2, fb=1, now=NOW)
        self.assertEqual(text, "2026-12-17T18:30:12Z tick new=12 queued=118 stale=3 attempted=4 done=2 held=0 failed=1 "
                               "retry=1 posted_tg=2 posted_fb=1 secs=1830")
        self.assertNotIn("\n", text)

    def test_a_missing_step_is_visible_not_silent(self):
        text = tick_log.line(None, None, now=NOW)
        self.assertIn("run=none", text)
        self.assertIn("new=?", text)
        self.assertIn("queued=?", text)

    def test_a_busy_queue_is_marked(self):
        run = {"summary": {**RUN["summary"], "busy": True, "attempted": 0}}
        self.assertIn("busy=1", tick_log.line(run, {"picks": []}, now=NOW))


class Counts(unittest.TestCase):
    def test_telegram_count(self):
        self.assertEqual(tick_log.telegram_posted("telegram: 2 posted, 1 held by KAeasy"), 2)
        self.assertEqual(tick_log.telegram_posted("telegram: 0 posted (daily limit 20 reached)"), 0)
        self.assertEqual(tick_log.telegram_posted(""), 0)
        self.assertEqual(tick_log.telegram_posted("Traceback ..."), 0)

    def test_facebook_count_is_what_the_ledger_recorded_since_the_tick_began(self):
        d = tempfile.mkdtemp()
        ledger = pathlib.Path(d) / "fb.json"
        ledger.write_text(json.dumps({"posted": {"a": {"at": "2026-12-17T16:00:00Z"}, "b": {"at": "2026-12-17T18:20:00Z"},
                                                 "c": {"at": "2026-12-17T18:25:00Z"}}}))
        self.assertEqual(tick_log.facebook_posted(ledger, "2026-12-17T18:11:00Z"), 2)
        self.assertEqual(tick_log.facebook_posted(ledger, "2026-12-18T00:00:00Z"), 0)
        self.assertEqual(tick_log.facebook_posted(pathlib.Path(d) / "none.json", "2026-12-17T18:11:00Z"), 0)

    def test_a_step_output_with_lines_before_the_json_is_read(self):
        d = tempfile.mkdtemp()
        f = pathlib.Path(d) / "daily.json"
        f.write_text('warning: something\n{"picks": [{"id": 1}, {"id": 2}]}\n')
        self.assertEqual(len(tick_log._json(f)["picks"]), 2)
        self.assertEqual(tick_log._json(pathlib.Path(d) / "missing.json"), {})
        f.write_text("not json at all")
        self.assertEqual(tick_log._json(f), {})


class Main(unittest.TestCase):
    def test_one_line_is_appended_per_call(self):
        d = tempfile.mkdtemp()
        run = pathlib.Path(d) / "run.json"
        run.write_text(json.dumps(RUN))
        log = pathlib.Path(d) / "logs" / "tick.log"
        with mock.patch.dict(os.environ, {"VEASY_HOME": d}):
            tick_log.main(["--run", str(run), "--telegram", "telegram: 1 posted", "--fb-ledger", str(pathlib.Path(d) / "x")])
            tick_log.main(["--run", str(run), "--log", str(log)])
        lines = log.read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("posted_tg=0", lines[1])
        default = pathlib.Path(d) / "logs" / "tick.log"
        self.assertTrue(default.exists())


if __name__ == "__main__":
    unittest.main()
