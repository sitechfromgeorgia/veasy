"""agy under a systemd unit with no $HOME, and the proofread's bounded retry (VL lane, 2026-12-17).

veasy-tick.service has no User=, so systemd gives it no $HOME and agy dies in 0.5 s with "$HOME is not defined" before
it writes a log: every proofread in the tick answered nothing and held its story (20 held events, 10 stories, from
2026-12-15 20:11 UTC). The reader now hands agy a HOME, says why it answered nothing, and the proofread asks again a
few times before holding. Nothing here calls the real agy."""
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from tt_shorts import proofread, reader

STORY = {"narration": "ამ დილით თბილისში ახალი ხიდი გაიხსნა და მგზავრებმა ნახევარი საათი დაზოგეს, სამინისტროს თქმით.",
         "scenes": []}
CLEAN = json.dumps({"findings": []})


def completed(stdout="", stderr="", rc=0):
    return subprocess.CompletedProcess(["agy"], rc, stdout, stderr)


class AgyEnvironment(unittest.TestCase):
    def test_a_missing_home_is_filled_from_the_password_database(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            env = reader.agy_env()
        self.assertTrue(env["HOME"])
        self.assertTrue(os.path.isabs(env["HOME"]))

    def test_an_existing_home_is_kept(self):
        with mock.patch.dict(os.environ, {"HOME": "/somewhere"}, clear=True):
            self.assertEqual(reader.agy_env()["HOME"], "/somewhere")

    def test_the_subprocess_gets_the_home_and_a_closed_stdin(self):
        seen = {}

        def run(cmd, **kw):
            seen.update(kw)
            return completed(json.dumps({"structured_output": {"findings": []}}))
        fake = tempfile.NamedTemporaryFile(suffix="-agy")
        os.chmod(fake.name, 0o755)
        with mock.patch.object(reader, "AGY", fake.name), mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch("subprocess.run", run):
            out = reader._agy("p", model="m", schema=proofread.SCHEMA)
        self.assertEqual(json.loads(out), {"findings": []})
        self.assertTrue(seen["env"]["HOME"])
        self.assertEqual(seen["stdin"], subprocess.DEVNULL)

    def test_a_real_process_that_needs_a_home_answers_without_one_in_our_environment(self):
        """The systemd case end to end: a stand-in agy that, like the real one, refuses to start without $HOME."""
        d = tempfile.mkdtemp()
        fake = os.path.join(d, "agy")
        with open(fake, "w") as fh:
            fh.write('#!/bin/sh\nif [ -z "$HOME" ]; then echo "E1217 main.go:903] getting home directory: $HOME is not '
                     'defined" >&2; exit 1; fi\necho \'{"structured_output": {"findings": []}}\'\n')
        os.chmod(fake, 0o755)
        with mock.patch.object(reader, "AGY", fake), mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(json.loads(reader._agy("p", model="m", schema=proofread.SCHEMA)), {"findings": []})
            self.assertEqual(reader.last_error(), "")

    def test_a_structured_question_goes_to_an_agent_without_tools(self):
        """2026-12-26: the default agent sent 13,400 tokens of tool descriptions with every script and stood before a shell."""
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home}):
            run = mock.Mock(return_value=completed(json.dumps({"structured_output": {"findings": []}})))
            fake = tempfile.NamedTemporaryFile(suffix="-agy")
            os.chmod(fake.name, 0o755)
            with mock.patch.object(reader, "AGY", fake.name), mock.patch("subprocess.run", run):
                reader._agy("p", model="m", schema=proofread.SCHEMA)
                cmd = run.call_args[0][0]
                self.assertEqual(cmd[cmd.index("--agent") + 1], "reader")
                self.assertNotIn("--dangerously-skip-permissions", cmd)
                agent = os.path.join(home, ".gemini/config/agents/reader/agent.md")
                with open(agent, encoding="utf-8") as f:
                    self.assertEqual(f.read(), reader.AGENT_TEXT)
                self.assertIn("tools: [finish]\nexcludeDefaultComponents: true\n", reader.AGENT_TEXT)
                with open(agent, "w", encoding="utf-8") as f:  # somebody's edit does not stay: agy would read with tools again
                    f.write("---\nname: reader\n---\n")
                reader._agy("p", model="m", schema=proofread.SCHEMA)
                with open(agent, encoding="utf-8") as f:
                    self.assertEqual(f.read(), reader.AGENT_TEXT)
                self.assertEqual(os.listdir(os.path.dirname(agent)), ["agent.md"])
        blocked = tempfile.NamedTemporaryFile()  # a home that is a file: the agent cannot be written, the call still runs
        self.assertEqual(reader._agent({"HOME": blocked.name}), ["--dangerously-skip-permissions"])

    def _agy(self, proc=None, exc=None, **kw):
        fake = tempfile.NamedTemporaryFile(suffix="-agy")
        os.chmod(fake.name, 0o755)
        run = mock.Mock(return_value=proc, side_effect=exc)
        with mock.patch.object(reader, "AGY", fake.name), mock.patch("subprocess.run", run):
            return reader._agy("p", model="m", **kw)

    def test_why_agy_answered_nothing_is_kept(self):
        err = ("ERROR: logging before google.Init: E1217 main.go:903] Failed to redirect output for CLI: resolving log "
               "directory: getting home directory: $HOME is not defined\nI1217 resolver.go:87] Model ID not in local config")
        self.assertEqual(self._agy(completed("", err, 1), schema=proofread.SCHEMA), "")
        self.assertIn("exit 1", reader.last_error())
        self.assertIn("$HOME is not defined", reader.last_error())
        self.assertNotIn("resolver.go", reader.last_error())  # the I-level noise is dropped

    def test_a_timeout_and_an_empty_envelope_say_so(self):
        self.assertEqual(self._agy(exc=subprocess.TimeoutExpired("agy", 1), schema=proofread.SCHEMA), "")
        self.assertIn("timed out", reader.last_error())
        env = json.dumps({"status": "ERROR", "response": ""})
        self.assertEqual(self._agy(completed(env), schema=proofread.SCHEMA), "")
        self.assertIn("empty response", reader.last_error())
        self.assertIn("ERROR", reader.last_error())

    def test_a_good_answer_clears_the_error(self):
        self._agy(completed("", "boom", 1), schema=proofread.SCHEMA)
        self.assertNotEqual(reader.last_error(), "")
        env = json.dumps({"structured_output": {"findings": []}})
        self._agy(completed(env), schema=proofread.SCHEMA)
        self.assertEqual(reader.last_error(), "")

    def test_the_error_is_in_the_unavailable_message(self):
        with mock.patch.object(reader, "backend", return_value="agy"), \
                mock.patch.object(reader, "_agy", side_effect=lambda *a, **k: reader._set_error("exit 1: $HOME") or ""):
            with self.assertRaisesRegex(reader.AgyUnavailable, r"exit 1: \$HOME"):
                reader.ask("p", model="m", agy_only=True)


class ProofreadRetry(unittest.TestCase):
    """Two models, TRIES calls each, a pause that doubles, a budget; still held when agy truly cannot answer."""

    def setUp(self):
        self.sleeps = []
        for patch in (mock.patch.object(proofread, "_sleep", self.sleeps.append),
                      mock.patch.object(proofread, "TRIES", 3), mock.patch.object(proofread, "BACKOFF", 6.0),
                      mock.patch.object(proofread, "BUDGET", 420.0),
                      mock.patch.object(proofread, "_attested", return_value=False),
                      mock.patch.object(proofread, "_hold", wraps=lambda r: proofread.Unavailable(r))):
            patch.start()
            self.addCleanup(patch.stop)

    def run_with(self, answers):
        """answers: one per reader.ask call: a string (the answer), or an exception to raise."""
        calls = []

        def ask(prompt, *, model=None, **kw):
            calls.append(model)
            a = answers[min(len(calls), len(answers)) - 1]
            if isinstance(a, Exception):
                raise a
            return a
        with mock.patch.object(reader, "ask", ask), mock.patch.object(reader, "last_backend", return_value="agy"):
            try:
                return proofread.findings(STORY), calls, None
            except proofread.Unavailable as e:
                return None, calls, e

    def test_an_answer_on_the_first_call_costs_one_call_and_no_pause(self):
        found, calls, err = self.run_with([CLEAN])
        self.assertEqual((found, calls, self.sleeps), ([], [proofread.MODEL], []))

    def test_an_empty_answer_is_asked_again_after_a_pause(self):
        found, calls, err = self.run_with([reader.AgyUnavailable("nothing"), "", CLEAN])
        self.assertEqual(found, [])
        self.assertEqual(calls, [proofread.MODEL] * 3)  # the same model answered on its third try
        self.assertEqual(self.sleeps, [6.0, 12.0])  # 6 s, then 12 s

    def test_the_second_model_is_asked_when_the_first_stays_silent(self):
        found, calls, err = self.run_with([reader.AgyUnavailable("x")] * 3 + [CLEAN])
        self.assertEqual(found, [])
        self.assertEqual(calls, [proofread.MODEL] * 3 + [proofread.FALLBACK_MODEL])

    def test_when_agy_truly_cannot_answer_the_story_is_held(self):
        found, calls, err = self.run_with([reader.AgyUnavailable("exit 1: $HOME is not defined")])
        self.assertIsNone(found)
        self.assertIsInstance(err, proofread.Unavailable)
        self.assertTrue(err.transient)
        self.assertEqual(len(calls), 6)  # two models x three tries, no more
        self.assertIn("$HOME is not defined", str(err))
        self.assertIn(f"{proofread.MODEL}#3", str(err))

    def test_prose_is_not_a_verdict_and_is_retried(self):
        found, calls, err = self.run_with(["ტექსტი სუფთაა.", CLEAN])
        self.assertEqual(found, [])
        self.assertEqual(len(calls), 2)

    def test_the_budget_stops_the_retrying_but_never_lets_the_story_through(self):
        times = iter([0.0, 500.0, 500.0, 500.0, 500.0, 500.0, 500.0, 500.0])
        with mock.patch.object(proofread, "_clock", lambda: next(times)):
            found, calls, err = self.run_with([reader.AgyUnavailable("x")])
        self.assertIsNone(found)
        self.assertIn("retry budget", str(err))
        self.assertEqual(len(calls), 2)  # one try per model: no pause was affordable

    def test_a_real_finding_still_comes_back(self):
        said = json.dumps({"findings": [{"span": "ხიდი", "problem": "x", "fix": "y"}]})
        found, calls, err = self.run_with([said])
        self.assertEqual([f["span"] for f in found], ["ხიდი"])


if __name__ == "__main__":
    unittest.main()
