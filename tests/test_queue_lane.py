"""The tick's queue (VL lane, 2026-12-17): stale news retires, the freshest job goes first, a tick has a budget and
reports what it did.

Measured 2026-12-15..17: 139 jobs queued, 109 never attempted, 2 attempted per tick and the oldest first, so the
lane spent its attempts on news from the 14th while the 17th waited."""
import datetime as dt
import os
import pathlib
import tempfile
import time
import unittest
from unittest import mock

from tests.test_queue_store import Home

ROOT = pathlib.Path(__file__).resolve().parent.parent


def ago(hours):
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).isoformat(timespec="seconds")


def set_created(jid, hours):
    from tt_shorts import queue
    con = queue.db()
    con.execute("update jobs set created=? where id=?", (ago(hours), jid))
    con.commit()
    con.close()


def news(ref, hours=0.0, priority=0, **over):
    from tt_shorts import queue
    job, _ = queue.add(source="tbilisi-today", ref=ref, priority=priority, overrides=over or None)
    set_created(job["id"], hours)
    return job["id"]


class StaleNews(Home):
    def test_a_job_queued_past_the_window_is_retired_not_rendered(self):
        from tt_shorts import queue
        old, fresh = news(1, hours=19), news(2, hours=17.5)
        self.assertEqual(queue.retire_stale(), [old])
        j = queue.get(old)
        self.assertEqual((j["state"], j["error_class"]), ("cancelled", "stale"))
        self.assertIn("19 h", j["error"])
        self.assertEqual(queue.get(fresh)["state"], "queued")

    def test_only_news_clusters_go_stale(self):
        """A story file, a digest and a running job keep their place: they are not today's clusters."""
        from tt_shorts import queue
        story, _ = queue.add(story=str(ROOT / "stories" / "24725.json"))
        set_created(story["id"], 100)
        digest, _ = queue.add(source="stories", ref="done:tbilisi-today:2026-12-16", overrides={"rubric": "digest"})
        set_created(digest["id"], 100)
        busy = news(3, hours=40)
        queue._set(busy, state="rendering")
        self.assertEqual(queue.retire_stale(), [])
        self.assertEqual(queue.get(story["id"])["state"], "queued")
        self.assertEqual(queue.get(digest["id"])["state"], "queued")
        self.assertEqual(queue.get(busy)["state"], "rendering")

    def test_the_window_is_configurable_and_can_be_switched_off(self):
        from tt_shorts import queue
        jid = news(4, hours=10)
        self.assertEqual(queue.retire_stale(hours=8), [jid])
        jid2 = news(5, hours=500)
        self.assertEqual(queue.retire_stale(hours=0), [])
        self.assertEqual(queue.get(jid2)["state"], "queued")

    def test_the_same_story_asked_for_again_gets_a_new_clock(self):
        """ops.daily re-picks a cluster that is fresh again (new articles joined it): the retired job comes back."""
        from tt_shorts import queue
        jid = news(6, hours=30, priority=3)
        queue.retire_stale()
        again, created = queue.add(source="tbilisi-today", ref=6, priority=9)
        self.assertTrue(created)
        self.assertEqual(again["id"], jid)
        self.assertEqual((again["state"], again["priority"], again["attempts"]), ("queued", 9, 0))
        self.assertIsNone(again["error_class"])
        self.assertGreater(again["created"], ago(1))

    def test_a_job_cancelled_by_hand_stays_cancelled(self):
        from tt_shorts import queue
        job, _ = queue.add(source="tbilisi-today", ref=7)
        queue.cancel(job["id"])
        again, created = queue.add(source="tbilisi-today", ref=7)
        self.assertFalse(created)
        self.assertEqual(again["state"], "cancelled")


class Order(Home):
    def test_the_freshest_job_of_a_priority_goes_first(self):
        from tt_shorts import queue
        stale_top = news(10, hours=14, priority=12)
        fresh_top = news(11, hours=1, priority=12)
        low = news(12, hours=0, priority=3)
        self.assertEqual(queue._claim()["id"], fresh_top)
        self.assertEqual(queue._claim()["id"], stale_top)
        self.assertEqual(queue._claim()["id"], low)
        self.assertIsNone(queue._claim())

    def test_priority_still_beats_age(self):
        """A rubric's slot priority (76-100) runs before any plain pick, however fresh."""
        from tt_shorts import queue
        plain = news(13, hours=0, priority=12)
        rubric = news(14, hours=10, priority=90)
        self.assertEqual(queue._claim()["id"], rubric)
        self.assertEqual(queue._claim()["id"], plain)


class Tick(Home):
    """queue.run with `process` stood in for: what a tick does with its budget and what it reports."""

    def setUp(self):
        super().setUp()
        self.outcomes = []

        def process(job, engine="gemini"):
            from tt_shorts import queue
            state = self.outcomes.pop(0) if self.outcomes else "done"
            if isinstance(state, tuple):
                time.sleep(0)  # (state, seconds the job took on the fake clock)
                self.clock[0] += state[1]
                state = state[0]
            queue._set(job["id"], state=state)
            return queue.get(job["id"])
        self.clock = [1000.0]
        for p in (mock.patch("tt_shorts.queue.process", process), mock.patch("tt_shorts.queue.time.time", lambda: self.clock[0]),
                  mock.patch.dict(os.environ, {"TT_QUEUE_PARALLEL": "1"})):
            p.start()
            self.addCleanup(p.stop)

    def queue_n(self, n):
        return [news(100 + i, hours=0.1 * i, priority=n - i) for i in range(n)]

    def test_without_a_budget_a_run_is_as_before(self):
        from tt_shorts import queue
        self.queue_n(5)
        out = queue.run(2)
        self.assertEqual(len(out["processed"]), 2)
        self.assertEqual(out["summary"]["attempted"], 2)

    def test_the_budget_stops_new_jobs_but_never_a_running_one(self):
        from tt_shorts import queue
        self.queue_n(8)
        self.outcomes = [("done", 25 * 60)] * 8  # each takes 25 min of the fake clock
        out = queue.run(8, budget_s=60 * 60)
        # started at 0, 25, 50 min; the 4th would start at 75 min, past the hour
        self.assertEqual(out["summary"]["attempted"], 3)
        self.assertEqual(out["counts"]["queued"], 5)

    def test_the_target_stops_the_run_after_enough_videos_passed(self):
        from tt_shorts import queue
        self.queue_n(8)
        self.outcomes = ["failed", "done", "failed", "done", "done", "done"]
        out = queue.run(8, target_done=2)
        self.assertEqual([j["state"] for j in out["processed"]], ["failed", "done", "failed", "done"])
        self.assertEqual(out["summary"]["done"], 2)
        self.assertEqual(out["summary"]["failed"], 2)

    def test_the_summary_counts_how_every_attempt_ended(self):
        from tt_shorts import queue
        self.queue_n(6)
        self.outcomes = ["done", "held", "failed", "queued", "done", "failed"]
        out = queue.run(6)
        s = out["summary"]
        self.assertEqual((s["attempted"], s["done"], s["held"], s["failed"], s["retry"]), (6, 2, 1, 2, 1))
        self.assertEqual(s["queued"], 1)  # the one that went back to the queue
        self.assertFalse(s["busy"])

    def test_stale_jobs_are_retired_first_and_counted_not_attempted(self):
        from tt_shorts import queue
        old = news(200, hours=30, priority=12)
        fresh = news(201, hours=1, priority=1)
        out = queue.run(5)
        self.assertEqual([j["id"] for j in out["processed"]], [fresh])
        self.assertEqual(out["stale"], [old])
        self.assertEqual(out["summary"]["stale"], 1)
        self.assertEqual(queue.get(old)["state"], "cancelled")

    def test_a_busy_worker_is_reported_in_the_summary(self):
        from tt_shorts import queue
        with mock.patch.dict(os.environ, {"TT_QUEUE_PARALLEL": "0"}), queue._lock():
            out = queue.run(1)
        self.assertTrue(out["busy"])
        self.assertTrue(out["summary"]["busy"])
        self.assertEqual(out["summary"]["attempted"], 0)


class PluginTool(unittest.TestCase):
    def test_the_veasy_queue_tool_passes_the_budget_and_the_target_to_the_cli(self):
        from tests.test_plugin import load_plugin
        plugin = load_plugin()
        seen = []
        with mock.patch.object(plugin, "_engine", lambda sub, args: seen.append((sub, args)) or "{}"):
            handler = plugin.TOOLS["veasy_queue"][-1]
            handler({"action": "run", "max": 10, "budget_min": 60, "target_done": 3})
            handler({"action": "run"})
        self.assertEqual(seen[0], ("queue", ["run", "--max", "10", "--budget-min", "60", "--target-done", "3"]))
        self.assertEqual(seen[1], ("queue", ["run"]))
        props = plugin.TOOLS["veasy_queue"][0]["properties"]
        self.assertIn("budget_min", props)
        self.assertIn("target_done", props)

    def test_the_cli_knows_the_flags(self):
        from tt_shorts import engine
        with mock.patch("tt_shorts.queue.run", return_value={"processed": []}) as run, \
                mock.patch.object(engine, "out", side_effect=lambda r, code=0: code):
            engine.main(["queue", "run", "--max", "7", "--budget-min", "30", "--target-done", "2"])
        run.assert_called_once_with(7, "gemini", budget_s=1800.0, target_done=2)


class GivenUp(unittest.TestCase):
    def test_a_cluster_whose_videos_failed_twice_is_not_picked_again(self):
        from ops import daily
        jobs = [{"source": "tbilisi-today", "ref": "47900", "state": "failed"},
                {"source": "tbilisi-today", "ref": 47900, "state": "failed"},       # same story, another look
                {"source": "tbilisi-today", "ref": "47926", "state": "failed"},     # once is not enough
                {"source": "tbilisi-today", "ref": "47927", "state": "done"},
                {"source": "tbilisi-today", "ref": "47927", "state": "failed"},     # a done video is not a failure streak
                {"source": "story", "ref": "/x/24725.json", "state": "failed"}]
        self.assertEqual(daily.given_up(jobs), {"47900"})
        self.assertEqual(daily.given_up(jobs, limit=1), {"47900", "47926", "47927"})


if __name__ == "__main__":
    unittest.main()
