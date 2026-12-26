"""The hourly review: what it reads, what it will not read twice, what it does when agy is down, its budget."""
import datetime as dt
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ops import corpus_hourly as h  # noqa: E402

NOW = dt.datetime(2026, 12, 17, 8, 0, tzinfo=dt.timezone.utc)
TEXT_A = "ეს არის საკმარისად გრძელი ქართული ტექსტი პირველი"
TEXT_B = "ეს არის საკმარისად გრძელი ქართული ტექსტი მეორე"


def rec(text, stamp=None, kind="story", ref="1", surface="summary"):
    return h._rec(kind, ref, surface, text, stamp)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = pathlib.Path(self.tmp.name) / "state.json"
        self.addCleanup(self.tmp.cleanup)

    def run_cycle(self, records, ask, now=NOW, **kw):
        # corpus_review._propose writes lessons; the review itself is what is under test here
        with mock.patch.object(h, "collect", return_value=(records, {"summaries": len(records)}, [])), \
             mock.patch("ops.corpus_review._propose", return_value=([{"wrong": "w", "right": "r", "id": "L1"}], [])) as prop:
            self.propose = prop
            return h.run(state_path=self.state, ask=ask, now=now, tick=False, **kw)


class Reading(Base):
    def test_records_are_keyed_and_too_short_text_is_dropped(self):
        self.assertIsNone(rec("მოკლე"))
        self.assertEqual(rec(TEXT_A)["key"], rec(TEXT_A)["key"])
        self.assertNotEqual(rec(TEXT_A)["key"], rec(TEXT_B)["key"])

    def test_chunks_keep_records_whole_and_respect_the_size(self):
        rs = [rec("ა" * 1000, ref=str(i)) for i in range(60)]
        parts = h.chunks_of(rs, 24000)
        self.assertEqual(sum(len(p) for p in parts), 60)
        self.assertGreater(len(parts), 1)

    def test_one_dead_source_does_not_stop_the_others(self):
        with mock.patch.object(h, "read_summaries", side_effect=RuntimeError("D1 down")), \
             mock.patch.object(h, "read_threads", return_value=[rec(TEXT_A)]), \
             mock.patch.object(h, "read_analysis", return_value=[]), \
             mock.patch.object(h, "read_posts", return_value=[]), \
             mock.patch.object(h, "read_corpus", return_value=[]):
            records, counts, errors = h.collect("2026-12-17T07:00:00Z", NOW)
        self.assertEqual(len(records), 1)
        self.assertIsNone(counts["summaries"])
        self.assertTrue(errors[0].startswith("summaries: RuntimeError"))

    def test_posts_come_from_the_state_files_by_time(self):
        f = pathlib.Path(self.tmp.name) / "tg.json"
        f.write_text(json.dumps({"posted": {"1": {"at": "2026-12-17T07:30:00Z", "title": TEXT_A},
                                            "2": {"at": "2026-12-17T05:00:00Z", "title": TEXT_B}}}), encoding="utf-8")
        got = h.read_posts("2026-12-17T07:00:00Z", {"telegram": str(f)})
        self.assertEqual([r["text"] for r in got], [TEXT_A])


class Cycle(Base):
    def test_a_good_cycle_proposes_marks_read_and_moves_the_watermark(self):
        ask = mock.Mock(return_value=json.dumps({"pairs": [{"wrong": "ბლაბლუკა", "right": "მამაკაცი", "why": "x"}]}))
        rep = self.run_cycle([rec(TEXT_A + " ბლაბლუკა")], ask)
        self.assertEqual((rep["calls"], rep["pairs"], rep["read_now"], rep["agy"]), (1, 1, 1, "answered"))
        st = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(st["watermark"], "2026-12-17T08:00:00Z")
        self.assertEqual(len(st["seen"]), 1)
        self.assertIn("ბლაბლუკა", self.propose.call_args[0][1])  # the evidence text carries the wrong form

    def test_the_same_text_is_not_read_twice(self):
        ask = mock.Mock(return_value='{"pairs": []}')
        self.run_cycle([rec(TEXT_A)], ask)
        rep = self.run_cycle([rec(TEXT_A), rec(TEXT_B)], ask, now=NOW + dt.timedelta(hours=5))
        self.assertEqual(rep["records"], 1)
        self.assertEqual(ask.call_count, 2)

    def test_a_short_page_waits_and_a_full_one_is_read(self):
        # The owner, 2026-12-26: „სამი დღე გყოფნის". Seventeen readings of a day hold no more than six pages.
        ask = mock.Mock(return_value='{"pairs": []}')
        self.run_cycle([rec(TEXT_A)], ask)  # the first run reads what is there
        after = lambda hours: NOW + dt.timedelta(hours=hours)  # noqa: E731
        rep = self.run_cycle([rec(TEXT_B)], ask, now=after(1))
        self.assertEqual((rep["calls"], rep["read_now"], ask.call_count), (0, 0, 1))
        self.assertIn("waiting for a full page: 45 of 18000 characters, 1 of 4 h", rep["agy"].replace(str(len(TEXT_B)), "45"))
        st = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual((st["watermark"], len(st["seen"])), ("2026-12-17T08:00:00Z", 1))  # nothing is marked read, the clock runs on
        full = [rec("ბ" * 1100, ref=str(i)) for i in range(30)]  # a full page and a tail of the next
        rep = self.run_cycle(full, ask, now=after(2))
        self.assertEqual((rep["chunks"], rep["calls"], rep["agy"]), (2, 1, "answered"))
        self.assertTrue(18 <= rep["read_now"] < 30, rep["read_now"])
        rep = self.run_cycle(full, ask, now=after(4))  # four hours after the last time everything was read: the tail too
        self.assertEqual((rep["calls"], rep["records"], rep["read_now"]), (1, rep["records"], rep["records"]))
        self.assertEqual(json.loads(self.state.read_text(encoding="utf-8"))["watermark"], "2026-12-17T12:00:00Z")

    def test_a_window_named_by_hand_is_read_at_once(self):
        ask = mock.Mock(return_value='{"pairs": []}')
        self.run_cycle([rec(TEXT_A)], ask)
        self.assertEqual(self.run_cycle([rec(TEXT_B)], ask, since="2026-12-17T07:00:00Z")["calls"], 1)

    def test_agy_down_is_a_state_not_a_failure_and_nothing_is_marked_read(self):
        ask = mock.Mock(side_effect=RuntimeError("agy answered nothing"))
        rep = self.run_cycle([rec(TEXT_A)], ask)
        self.assertTrue(rep["failed"])
        self.assertTrue(rep["agy"].startswith("unavailable"))
        st = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertIsNone(st["watermark"])
        self.assertEqual(st["seen"], {})
        self.assertEqual(ask.call_count, 1)  # no point hammering a dead agy with the remaining chunks

    def test_the_run_budget_leaves_the_rest_for_next_hour(self):
        big = [rec("ა" * 1100, ref=str(i)) for i in range(70)]  # 4 chunks
        ask = mock.Mock(return_value='{"pairs": []}')
        rep = self.run_cycle(big, ask, max_calls=2)
        self.assertEqual(rep["calls"], 2)
        self.assertIn("budget", rep["agy"])
        st = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertIsNone(st["watermark"])  # not everything was read, so the window stays open
        self.assertLess(len(st["seen"]), 70)

    def test_the_daily_cap_stops_calls(self):
        self.state.write_text(json.dumps({"calls": {"2026-12-17": 30}}), encoding="utf-8")
        ask = mock.Mock(return_value='{"pairs": []}')
        rep = self.run_cycle([rec(TEXT_A)], ask)
        self.assertEqual(rep["calls"], 0)
        ask.assert_not_called()

    def test_dry_run_asks_nothing_and_writes_nothing(self):
        ask = mock.Mock()
        rep = self.run_cycle([rec(TEXT_A)], ask, dry=True)
        ask.assert_not_called()
        self.assertFalse(self.state.exists())
        self.assertEqual(rep["would_call"], 1)

    def test_first_run_treats_older_summaries_as_read(self):
        old = rec(TEXT_A, stamp="2026-12-15T10:00:00Z")
        new = rec(TEXT_B, stamp="2026-12-17T07:50:00Z", ref="2")
        ask = mock.Mock(return_value='{"pairs": []}')
        rep = self.run_cycle([old, new], ask)
        self.assertEqual(rep["records"], 1)
        rep2 = self.run_cycle([old, new], ask)  # now seeded: the old one is already marked read
        self.assertEqual(rep2["records"], 0)

    def test_every_source_dead_is_an_error(self):
        with mock.patch.object(h, "collect", return_value=([], {"summaries": None}, ["summaries: x"])):
            rep = h.run(state_path=self.state, ask=mock.Mock(), now=NOW, tick=False)
        self.assertEqual(rep["error"], "no source could be read")


if __name__ == "__main__":
    unittest.main()
