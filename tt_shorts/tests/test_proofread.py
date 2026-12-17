"""The deepseek proofread gate: it must catch a coined word and stay silent on clean Georgian.

The owner caught "80 წლის მოქცევარი" in a published reel on 2026-11-18. "მოქცევარი" is not a Georgian
word (მოქცევა is behaviour; a man is მამაკაცი or მოხუცი), and no rule had an opinion about it, because
every rule checks a pattern and nobody read the sentence.

The tests below are about the gate's shape, not about the model: the parse, the span check and the
switch. The model's own answers are checked live in the run that follows, because a unit test that
calls a remote model is a flaky test.
"""

import contextlib
import io
import json
import unittest
from unittest import mock

from tt_shorts import proofread


class ParseTest(unittest.TestCase):
    def test_reads_a_json_array(self):
        answer = '{"findings": [{"span": "მოქცევარი", "problem": "არ არსებობს", "fix": "მოხუცი"}]}'
        found = proofread._parse(answer)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["span"], "მოქცევარი")
        self.assertEqual(found[0]["fix"], "მოხუცი")

    def test_reads_an_empty_answer(self):
        self.assertEqual(proofread._parse('{"findings": []}'), [])

    def test_a_prose_answer_is_not_a_finding(self):
        self.assertEqual(proofread._parse("ტექსტი სუფთაა, შეცდომა არ არის."), [])

    def test_a_one_character_span_is_ignored(self):
        answer = '{"findings": [{"span": "ა", "problem": "x", "fix": "y"}]}'
        self.assertEqual(proofread._parse(answer), [])

    def test_broken_json_is_ignored(self):
        self.assertEqual(proofread._parse('{"findings": [{"span": '), [])


class SpanTest(unittest.TestCase):
    def test_text_of_takes_the_narration_and_the_shown_fields(self):
        story = {"narration": "ერთი წინადადება აქ არის.",
                 "scenes": [{"type": "stat", "label": "იარლიყი", "at": "ერთი"},
                            {"type": "points", "items": ["პირველი", "მეორე"]}]}
        text = proofread._text_of(story)
        self.assertIn("იარლიყი", text)
        self.assertIn("პირველი", text)

    def test_a_text_too_short_to_read_yields_nothing(self):
        """A three-word story is not worth a model call, and the gate must not spend one."""
        self.assertEqual(proofread.findings({"narration": "ორი სიტყვა.", "scenes": []}), [])


class SwitchTest(unittest.TestCase):
    def test_on_by_default(self):
        self.assertTrue(proofread.on())

    def test_off_when_asked(self):
        import os
        os.environ["TT_PROOFREAD"] = "0"
        try:
            self.assertFalse(proofread.on())
        finally:
            os.environ.pop("TT_PROOFREAD", None)


if __name__ == "__main__":
    unittest.main()


class CorpusTest(unittest.TestCase):
    """The corpus is the material a daily review reads, so its shape matters more than its size."""

    def setUp(self):
        import tempfile, pathlib, os
        self.tmp = tempfile.mkdtemp()
        os.environ["TT_CORPUS_DIR"] = self.tmp
        import importlib
        from tt_shorts import corpus as c
        importlib.reload(c)
        self.c = c

    def tearDown(self):
        import os, shutil
        os.environ.pop("TT_CORPUS_DIR", None)
        shutil.rmtree(self.tmp, ignore_errors=True)
        import importlib
        from tt_shorts import corpus as c
        importlib.reload(c)

    def test_a_record_is_written_once(self):
        first = self.c.record("reel", "1", "test", "ეს არის საკმარისად გრძელი ქართული ტექსტი.")
        second = self.c.record("reel", "1", "test", "ეს არის საკმარისად გრძელი ქართული ტექსტი.")
        self.assertIsNotNone(first)
        self.assertIsNone(second)
        self.assertEqual(len(self.c.load()), 1)

    def test_a_short_text_is_not_recorded(self):
        self.assertIsNone(self.c.record("reel", "2", "test", "ორი სიტყვა."))

    def test_a_story_records_narration_and_cards(self):
        story = {"id": 7, "narration": "ეს არის საკმარისად გრძელი ქართული წინადადება აქ.",
                 "scenes": [{"type": "stat", "label": "საკმარისად გრძელი იარლიყი ეკრანზე", "at": "ეს"}]}
        got = self.c.record_story(story, surface="test")
        kinds = {r["kind"] for r in got}
        self.assertEqual(kinds, {"reel", "card"})

    def test_digest_is_plain_text(self):
        self.c.record("reel", "3", "test", "პირველი საკმარისად გრძელი ქართული ტექსტი აქ.")
        d = self.c.digest()
        self.assertIn("პირველი", d)
        self.assertNotIn("{", d)


class SingleWordTest(unittest.TestCase):
    """A phrase is never a coined word. The reader named "შუა დერეფანი" (Middle Corridor) as wrong and
    blocked a legitimate story, so a multi-word span is refused in code, not only in the prompt."""

    def test_a_multi_word_span_is_not_a_finding(self):
        answer = '{"findings": [{"span": "შუა დერეფანი", "problem": "არ არსებობს", "fix": "შუა დირექტორი"}]}'
        self.assertEqual(proofread._parse(answer), [])

    def test_a_single_word_still_passes(self):
        answer = '{"findings": [{"span": "მოქცევარი", "problem": "არ არსებობს", "fix": "მამაკაცი"}]}'
        self.assertEqual(len(proofread._parse(answer)), 1)


class ReaderTest(unittest.TestCase):
    """One reader contract, two backends. The review must not care which model answered."""

    def test_status_names_the_backend(self):
        from tt_shorts import reader
        s = reader.status()
        self.assertIn(s["backend"], ("agy", "writer"))
        self.assertIn("model", s)
        self.assertIsInstance(s["agy_present"], bool)

    def test_explicit_override_wins(self):
        import os
        from tt_shorts import reader
        os.environ["TT_READER"] = "writer"
        try:
            self.assertEqual(reader.backend(), "writer")
        finally:
            os.environ.pop("TT_READER", None)

    def test_an_unavailable_binary_falls_back(self):
        import os
        from tt_shorts import reader
        old = reader.AGY
        reader.AGY = "/nonexistent/agy"
        try:
            self.assertFalse(reader.available())
            self.assertEqual(reader.backend(), "writer")
        finally:
            reader.AGY = old


class AgyFailClosedTest(unittest.TestCase):
    """The proofread must be read by agy, with an agy model id, or the story is held (audit 2026-12-15, P0-1).

    agy is mocked everywhere here: `reader.ask` is replaced, so no model is called."""

    STORY = {"narration": "თბილისის სასამართლომ გიორგი უძილაურს ათი წლით თავისუფლების აღკვეთა მიუსაჯა."
                          " ეს ტექსტი საკმარისად გრძელია შესამოწმებლად.", "scenes": []}
    CLEAN = '{"findings": []}'

    def setUp(self):
        from tt_shorts import reader
        self.reader = reader
        self._backend = reader._LAST_BACKEND
        # These tests are about which models are asked and in what order: one call each. The retry has its own tests
        # (tests/test_agy_reader.py) and must not sleep here.
        for p in (mock.patch.object(proofread, "TRIES", 1), mock.patch.object(proofread, "_sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.reader._LAST_BACKEND = self._backend

    def fake(self, answers):
        """A reader.ask that returns/raises the scripted answers in order and records the models asked."""
        calls = []

        def ask(prompt, *, model=None, max_tokens=0, json_out=False, schema=None, agy_only=False):
            calls.append({"model": model, "schema": schema, "agy_only": agy_only})
            a = answers[len(calls) - 1]
            if isinstance(a, Exception):
                self.reader._set_backend("none")
                raise a
            self.reader._set_backend(a[0])
            return a[1]
        return ask, calls

    def test_the_default_models_are_agy_ids_that_agy_lists(self):
        self.assertEqual(proofread.MODEL, "gemini-4-neon-high")
        self.assertEqual(proofread.FALLBACK_MODEL, "claude-sonnet-5-5-high")
        self.assertEqual(proofread.agy_models(), ["gemini-4-neon-high", "claude-sonnet-5-5-high"])

    def test_the_writers_model_id_is_never_forwarded(self):
        for writer_id in ("nvidia/nemotron-3-ultra-550b-a55b:free", "deepseek/deepseek-v4.1-flash",
                          "openai/gpt-oss-120b"):
            self.assertEqual(proofread.agy_models(writer_id)[0], "gemini-4-neon-high")
        self.assertEqual(proofread.agy_models("claude-opus-5-5-high")[0], "claude-opus-5-5-high")

    def test_a_clean_agy_answer_passes_with_the_agy_model_and_a_schema(self):
        ask, calls = self.fake([("agy", self.CLEAN)])
        with mock.patch.object(self.reader, "ask", ask):
            self.assertEqual(proofread.blocking(self.STORY), [])
        self.assertEqual([c["model"] for c in calls], ["gemini-4-neon-high"])
        self.assertTrue(calls[0]["agy_only"])
        self.assertEqual(calls[0]["schema"], proofread.SCHEMA)

    def test_a_finding_from_agy_blocks(self):
        said = '{"findings": [{"span": "უძილაურს", "problem": "x", "fix": "y"}]}'
        ask, _ = self.fake([("agy", said)])
        with mock.patch.object(self.reader, "ask", ask), mock.patch.object(proofread, "_attested", return_value=False):
            self.assertEqual([f["span"] for f in proofread.blocking(self.STORY)], ["უძილაურს"])

    def test_gemini_out_of_quota_falls_to_claude_inside_agy(self):
        ask, calls = self.fake([self.reader.AgyUnavailable("quota"), ("agy", self.CLEAN)])
        with mock.patch.object(self.reader, "ask", ask):
            self.assertEqual(proofread.blocking(self.STORY), [])
        self.assertEqual([c["model"] for c in calls], ["gemini-4-neon-high", "claude-sonnet-5-5-high"])

    def test_no_agy_answer_holds_the_story_and_logs_why(self):
        ask, calls = self.fake([self.reader.AgyUnavailable("a"), self.reader.AgyUnavailable("b")])
        err = io.StringIO()
        with mock.patch.object(self.reader, "ask", ask), contextlib.redirect_stderr(err):
            with self.assertRaises(proofread.Unavailable) as cm:
                proofread.blocking(self.STORY)
        self.assertEqual(len(calls), 2)
        self.assertTrue(cm.exception.transient)
        self.assertIn("proofread: HELD", err.getvalue())
        self.assertIn("gemini-4-neon-high", err.getvalue())

    def test_a_writer_answer_is_not_a_proofread(self):
        """Whatever came back, if the last backend was not agy, the answer does not count."""
        ask, _ = self.fake([("writer", self.CLEAN), ("writer", self.CLEAN)])
        with mock.patch.object(self.reader, "ask", ask), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(proofread.Unavailable):
                proofread.blocking(self.STORY)

    def test_prose_or_a_cut_answer_is_not_a_verdict(self):
        for bad in ("", "ტექსტი სუფთაა.", '{"findings": [{"span": ', '{"other": []}'):
            ask, _ = self.fake([("agy", bad), ("agy", bad)])
            with mock.patch.object(self.reader, "ask", ask), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(proofread.Unavailable, msg=repr(bad)):
                    proofread.blocking(self.STORY)

    def test_a_story_too_short_to_read_is_not_held(self):
        with mock.patch.object(self.reader, "ask", side_effect=AssertionError("no call expected")):
            self.assertEqual(proofread.blocking({"narration": "მოკლე.", "scenes": []}), [])

    def test_reader_ask_agy_only_never_uses_the_writer(self):
        with mock.patch.object(self.reader, "backend", return_value="agy"), \
                mock.patch.object(self.reader, "_agy", return_value=""), \
                mock.patch("tt_shorts.writer._call", side_effect=AssertionError("writer must not be called")):
            with self.assertRaises(self.reader.AgyUnavailable):
                self.reader.ask("x", model="gemini-4-neon-high", agy_only=True)
            self.assertEqual(self.reader.last_backend(), "none")

    def test_reader_ask_agy_only_with_no_agy_binary_raises(self):
        with mock.patch.object(self.reader, "backend", return_value="writer"), \
                mock.patch("tt_shorts.writer._call", side_effect=AssertionError("writer must not be called")):
            with self.assertRaises(self.reader.AgyUnavailable):
                self.reader.ask("x", agy_only=True)

    def test_the_default_reader_model_exists_in_agy(self):
        self.assertEqual(self.reader.DEFAULT_MODEL, "gemini-4-neon-high")

    def test_the_agy_command_carries_the_model_and_the_schema(self):
        seen = {}

        def run(cmd, **kw):
            seen["cmd"] = cmd
            return mock.Mock(stdout='{"structured_output": {"findings": []}}\n')
        with mock.patch.object(self.reader, "available", return_value=True), \
                mock.patch.object(self.reader.subprocess, "run", run):
            got = self.reader._agy("p", model="gemini-4-neon-high", json_out=True, schema=proofread.SCHEMA)
        self.assertEqual(json.loads(got), {"findings": []})
        self.assertEqual(seen["cmd"][seen["cmd"].index("--model") + 1], "gemini-4-neon-high")
        self.assertIn("--json-schema", seen["cmd"])

    def test_the_queue_treats_a_held_proofread_as_transient(self):
        from tt_shorts import queue
        self.assertEqual(queue.classify(proofread.Unavailable("no agy")), "transient")
        self.assertEqual(queue.classify(ValueError("checks failed: K1")), "content")

    def test_the_writer_no_longer_passes_its_own_model_to_the_proofread(self):
        import pathlib
        src = (pathlib.Path(__file__).resolve().parent.parent / "writer.py").read_text(encoding="utf-8")
        self.assertIn("proofread.blocking(story)", src)
        self.assertNotIn("proofread.blocking(story, model)", src)
