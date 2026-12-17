"""The writer's free lanes: a refusal on one is a reason to ask the next, never the end of the job (VL lane, 2026-12-17).

2026-12-15..16: six jobs failed with "HTTP 429 and nvidia fallback failed: ..." (timeout, 429, 503) while the router's
other free lanes were idle. Nothing here reaches a real model: urlopen is a fake keyed by URL."""
import io
import json
import os
import unittest
import urllib.error
from unittest import mock

from tt_shorts import queue, writer


class Answer:
    def __init__(self, text):
        self.text = text

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps({"choices": [{"message": {"content": self.text}}]}).encode()


def refuse(url, code):
    return urllib.error.HTTPError(url, code, "x", {}, io.BytesIO(b"nope"))


class Lanes(unittest.TestCase):
    def setUp(self):
        self.asked = []
        self.script = {}  # url fragment -> an exception, or the answer's text
        for p in (mock.patch("time.sleep"), mock.patch("urllib.request.urlopen", self.urlopen),
                  mock.patch.object(writer, "_groq_key", return_value="g"),
                  mock.patch.object(writer, "_opencode_key", return_value="o"),
                  mock.patch.object(writer, "_nvidia_key", return_value="n"),
                  mock.patch.dict(os.environ, {"NVIDIA_API_KEY": "n", "SHORTS_WRITER_ROUTE": "0"})):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("SHORTS_WRITER_URL", None)

    def urlopen(self, req, timeout=None):
        url = req.full_url
        lane = next(k for k in ("groq", "nvidia", "opencode", "openrouter") if k in url)
        self.asked.append(lane)
        what = self.script.get(lane, "ok from " + lane)
        if isinstance(what, int):
            raise refuse(url, what)
        if isinstance(what, Exception):
            raise what
        return Answer(what)

    def test_a_429_on_groq_goes_on_to_the_next_free_lane_not_the_end(self):
        self.script = {"groq": 429, "nvidia": 503}
        self.assertEqual(writer._call("p", writer.MODEL), "ok from opencode")
        self.assertEqual(self.asked[0], "groq")
        self.assertEqual(self.asked[1:3], ["nvidia", "opencode"])

    def test_the_lane_that_refused_is_not_asked_again_in_the_fall_through(self):
        self.script = {"groq": 429, "nvidia": 429, "opencode": 429}
        with self.assertRaises(RuntimeError) as cm:
            writer._call("p", writer.MODEL)
        # three tries on groq, each followed by one go at nvidia and opencode (groq itself is not a fall-through lane),
        # and no fourth round once the tries are spent
        self.assertEqual(self.asked.count("groq"), 3)
        self.assertEqual(self.asked.count("nvidia"), 3)
        self.assertEqual(self.asked.count("opencode"), 3)
        msg = str(cm.exception)
        self.assertIn("HTTP 429", msg)
        self.assertIn("nvidia: HTTP 429", msg)
        self.assertIn("opencode: HTTP 429", msg)

    def test_when_every_lane_refuses_the_queue_still_calls_it_transient(self):
        self.script = {"groq": 429, "nvidia": 503, "opencode": 429}
        with self.assertRaises(RuntimeError) as cm:
            writer._call("p", writer.MODEL)
        self.assertEqual(queue.classify(cm.exception), "transient")

    def test_a_timeout_on_the_provider_also_gets_the_other_lanes(self):
        self.script = {"groq": TimeoutError("The read operation timed out")}
        self.assertEqual(writer._call("p", writer.MODEL), "ok from nvidia")
        self.assertEqual(self.asked.count("groq"), 3)  # its own tries first

    def test_an_empty_answer_from_the_provider_gets_the_other_lanes_too(self):
        self.script = {"groq": ""}
        self.assertEqual(writer._call("p", writer.MODEL), "ok from nvidia")

    def test_a_working_provider_is_the_only_one_asked(self):
        self.assertEqual(writer._call("p", writer.MODEL), "ok from groq")
        self.assertEqual(self.asked, ["groq"])

    def test_lanes_without_a_key_are_skipped(self):
        self.script = {"groq": 429}
        with mock.patch.object(writer, "_nvidia_key", return_value=""), mock.patch.object(writer, "_opencode_key", return_value=""):
            os.environ.pop("NVIDIA_API_KEY")
            with self.assertRaisesRegex(RuntimeError, "no other free lane is configured"):
                writer._call("p", writer.MODEL)
        self.assertEqual(set(self.asked), {"groq"})


class RouterIsAskedOnce(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch("time.sleep"), mock.patch.dict(os.environ, {"SHORTS_WRITER_ROUTE": "1"}),
                  mock.patch.object(writer, "_groq_key", return_value="g"),
                  mock.patch.object(writer, "_opencode_key", return_value=""),
                  mock.patch.object(writer, "_nvidia_key", return_value="")):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("SHORTS_WRITER_URL", None)

    def test_the_router_that_found_no_lane_is_not_asked_again_by_the_fall_through(self):
        def refused(req, timeout=None):
            raise refuse(req.full_url, 429)
        with mock.patch.object(writer, "_route_text", return_value=None) as route, \
                mock.patch("urllib.request.urlopen", refused):
            with self.assertRaises(RuntimeError):
                writer._call("p", writer.MODEL)
        self.assertEqual(route.call_count, 1)

    def test_a_caller_with_its_own_model_gets_no_router_and_no_second_ask(self):
        self.assertFalse(writer._route_applies("some/other-model"))
        self.assertTrue(writer._route_applies(writer.MODEL))
        with mock.patch.dict(os.environ, {"SHORTS_WRITER_URL": "https://a.test/v1"}):
            self.assertFalse(writer._route_applies(writer.MODEL))
        with mock.patch.dict(os.environ, {"SHORTS_WRITER_ROUTE": "0"}):
            self.assertFalse(writer._route_applies(writer.MODEL))


if __name__ == "__main__":
    unittest.main()
