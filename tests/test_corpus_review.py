"""The daily corpus review must fail loudly (audit 2026-12-15, P1-1).

On 7 of 27 days the wrapper parsed a 4000-character cut of the review's stdout, hit a JSONDecodeError, printed
"=== done ===" and exited 0, so systemd called it a success with no report. On 8 more days the unit's 1200 s
timeout killed a run whose inner steps were allowed 5400 s. These tests pin the report builder, the one-line
`main()`, and the wrapper script itself (run against a stub interpreter, so no model and no network).
"""
import contextlib
import io
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ops import corpus_report, corpus_review  # noqa: E402

STAGED = pathlib.Path(os.environ.get("TT_STAGED_DIR", "/root/sitech/scratch/wave-h/staged"))
SCRIPT = pathlib.Path(os.environ.get("TT_CORPUS_SCRIPT", STAGED / "profile_scripts" / "corpus_review.sh"))
UNIT = pathlib.Path(os.environ.get("TT_CORPUS_UNIT", STAGED / "systemd" / "tt-corpus-review.service"))

GOOD = {"day": "2026-12-14", "records": 511, "chars": 90000, "chunks": 4, "chunk_failures": 0, "reader": "agy",
        "pairs": 10, "accepted": [{"wrong": "უცხოხელი", "right": "უცხოელი", "id": "L1", "state": "shadow"}],
        "rejected": [{"wrong": "კავალა", "right": "ქურდობა", "rejected": "not a typo"}]}


class ReportBuilder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, text, day="2026-12-14"):
        (self.dir / f"{day}.json").write_text(text, encoding="utf-8")

    def test_a_whole_report_gives_summary_and_md(self):
        self.put(json.dumps(GOOD, ensure_ascii=False))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            path = corpus_report.run("2026-12-14", reports=self.dir)
        self.assertIn("review: 511 records, 1 proposed, 1 refused, reader=agy, pairs=10, chunks=4/0 failed", out.getvalue())
        md = path.read_text(encoding="utf-8")
        self.assertIn("`უცხოხელი` -> `უცხოელი` (L1, shadow)", md)
        self.assertIn("refused at intake: 1", md)

    def test_the_old_cut_at_4001_characters_is_refused_and_writes_no_md(self):
        whole = json.dumps({**GOOD, "accepted": GOOD["accepted"] * 80}, ensure_ascii=False, indent=1)
        self.assertGreater(len(whole), 4001)
        self.put(whole[:4001])
        with self.assertRaisesRegex(corpus_report.ReportError, "unparseable"):
            corpus_report.run("2026-12-14", reports=self.dir)
        self.assertFalse((self.dir / "2026-12-14.md").exists())

    def test_missing_empty_and_unreadable_reports_are_errors(self):
        with self.assertRaisesRegex(corpus_report.ReportError, "does not exist"):
            corpus_report.load("2026-12-14", self.dir)
        for text in ("", "{}", "[]", "null", json.dumps({**GOOD, "records": 0}),
                     json.dumps({**GOOD, "chunks": 0})):
            self.put(text)
            with self.assertRaises(corpus_report.ReportError, msg=text):
                corpus_report.load("2026-12-14", self.dir)

    def test_a_reader_failure_is_an_error_not_a_clean_day(self):
        self.put(json.dumps({**GOOD, "error": "the reader failed on 4 of 4 chunks: the day was not reviewed"}))
        with self.assertRaisesRegex(corpus_report.ReportError, "reader failed"):
            corpus_report.load("2026-12-14", self.dir)
        self.put(json.dumps({**GOOD, "chunk_failures": 4}))
        with self.assertRaisesRegex(corpus_report.ReportError, "read no chunk"):
            corpus_report.load("2026-12-14", self.dir)

    def test_a_report_older_than_the_run_is_stale(self):
        self.put(json.dumps(GOOD))
        mtime = (self.dir / "2026-12-14.json").stat().st_mtime
        corpus_report.load("2026-12-14", self.dir, since=mtime - 5)
        with self.assertRaisesRegex(corpus_report.ReportError, "older than this run"):
            corpus_report.load("2026-12-14", self.dir, since=mtime + 5)

    def test_cli_exit_codes(self):
        self.put(json.dumps(GOOD))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(corpus_report.main(["--day", "2026-12-14", "--reports", str(self.dir)]), 0)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(corpus_report.main(["--day", "2026-01-01", "--reports", str(self.dir)]), 3)
        self.assertIn("NOT REVIEWED", err.getvalue())


class ReviewMain(unittest.TestCase):
    def test_main_prints_one_short_line_and_exit_code_follows_the_error(self):
        big = {**GOOD, "accepted": GOOD["accepted"] * 200}
        for report, code in ((big, 0), ({**GOOD, "error": "boom"}, 3), ({**GOOD, "records": 0}, 3)):
            out = io.StringIO()
            with mock.patch.object(corpus_review, "review", return_value=report), contextlib.redirect_stdout(out):
                self.assertEqual(corpus_review.main(["--day", "2026-12-14"]), code)
            self.assertEqual(len(out.getvalue().strip().splitlines()), 1)
            self.assertLess(len(out.getvalue()), 400)

    def test_full_prints_the_whole_report_uncut(self):
        big = {**GOOD, "accepted": GOOD["accepted"] * 200}
        out = io.StringIO()
        with mock.patch.object(corpus_review, "review", return_value=big), contextlib.redirect_stdout(out):
            corpus_review.main(["--day", "2026-12-14", "--full"])
        self.assertEqual(json.loads(out.getvalue()), big)

    def test_the_reader_failure_report_is_written_whole(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            recs = [{"day": "2026-12-14", "text": "ტექსტი " * 100}]
            with mock.patch.object(corpus_review, "REPORTS", tmp), \
                    mock.patch.object(corpus_review.corpus, "load", return_value=recs), \
                    mock.patch.object(corpus_review.corpus, "digest", return_value="ა" * 900), \
                    mock.patch.object(corpus_review.corpus, "coverage", return_value={}), \
                    mock.patch("tt_shorts.reader.ask", side_effect=RuntimeError("down")):
                r = corpus_review.review("2026-12-14")
            self.assertIn("not reviewed", r["error"])
            written = json.loads((tmp / "2026-12-14.json").read_text(encoding="utf-8"))
            self.assertEqual(written["error"], r["error"])
            self.assertEqual(list(tmp.glob("*.tmp")), [])


class Budget(unittest.TestCase):
    def test_inner_budget_ignores_comments_and_env_assignments(self):
        script = "# timeout 9999 in a comment\nTT_READER_TIMEOUT=300 timeout 3600 python x\ntimeout 300 y\n"
        self.assertEqual(corpus_report.inner_budget(script), 3900)

    def test_a_tighter_unit_is_a_problem(self):
        script = "timeout 900 a\ntimeout 3600 b\n"
        self.assertIn("below the inner budgets", corpus_report.budget_problem(script, "TimeoutStartSec=1200\n"))
        self.assertIsNone(corpus_report.budget_problem(script, "TimeoutStartSec=4500\n"))
        self.assertIsNone(corpus_report.budget_problem(script, "TimeoutStartSec=75min\n"))
        self.assertIn("no TimeoutStartSec", corpus_report.budget_problem(script, "[Service]\n"))

    @unittest.skipUnless(SCRIPT.is_file() and UNIT.is_file(), "staged wrapper/unit not present")
    def test_the_installed_pair_agrees(self):
        why = corpus_report.budget_problem(SCRIPT.read_text(encoding="utf-8"), UNIT.read_text(encoding="utf-8"))
        self.assertIsNone(why)

    @unittest.skipUnless(SCRIPT.is_file() and UNIT.is_file(), "staged wrapper/unit not present")
    def test_the_old_pair_would_have_failed(self):
        old = "[Service]\nTimeoutStartSec=1200\n"
        self.assertIsNotNone(corpus_report.budget_problem(SCRIPT.read_text(encoding="utf-8"), old))


STUB = r"""#!/bin/bash
# Stand-in for .venv/bin/python: the review is scripted by $SCENARIO, the report builder is the real one.
case "$*" in
  *ops.attest_index*|*ops.corpus_stories*) exit 0 ;;
  *ops.corpus_review*)
    case "$SCENARIO" in
      ok) printf '%s' "$GOOD_JSON" > "$TT_CORPUS_DIR/reports/$DAYFILE.json"; echo "review: 511 records"; exit 0 ;;
      reader_failed) printf '%s' "$BAD_JSON" > "$TT_CORPUS_DIR/reports/$DAYFILE.json"; exit 3 ;;
      wrote_nothing) echo "review: 0 records"; exit 0 ;;
      cut) printf '%s' "${GOOD_JSON:0:40}" > "$TT_CORPUS_DIR/reports/$DAYFILE.json"; exit 0 ;;
      timed_out) exit 124 ;;
    esac ;;
  *ops.corpus_report*) PYTHONPATH="$REAL_ROOT" exec "$REAL_PY" "$@" ;;
  *) exit 0 ;;
esac
"""


@unittest.skipUnless(SCRIPT.is_file(), "staged wrapper not present")
class Wrapper(unittest.TestCase):
    """The real corpus_review.sh against a stub interpreter, in a temp tree."""

    def run_script(self, scenario, corpus=True, tick_fails=False):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            plugin = tmp / "veasy"
            (plugin / ".venv" / "bin").mkdir(parents=True)
            (plugin / "data" / "corpus" / "reports").mkdir(parents=True)
            stub = plugin / ".venv" / "bin" / "python"
            stub.write_text(STUB, encoding="utf-8")
            stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
            kaeasy = tmp / "kaeasy"
            (kaeasy / ".venv" / "bin").mkdir(parents=True)
            kpy = kaeasy / ".venv" / "bin" / "python"
            kpy.write_text("#!/bin/bash\nexit %d\n" % (1 if tick_fails else 0), encoding="utf-8")
            kpy.chmod(kpy.stat().st_mode | stat.S_IXUSR)
            (tmp / "env").write_text("", encoding="utf-8")
            day = subprocess.run(["date", "-d", "yesterday", "+%Y-%m-%d"], capture_output=True, text=True,
                                 env={**os.environ, "TZ": "Asia/Tbilisi"}).stdout.strip()
            if corpus:
                (plugin / "data" / "corpus" / f"{day}.jsonl").write_text("{}\n", encoding="utf-8")
            text = (SCRIPT.read_text(encoding="utf-8")
                    .replace("/root/.hermes/shared-plugins/veasy", str(plugin))
                    .replace("/root/.hermes/shared-plugins/kaeasy", str(kaeasy))
                    .replace("/root/.hermes/profiles/tbilisi/.env", str(tmp / "env")))
            script = tmp / "corpus_review.sh"
            script.write_text(text, encoding="utf-8")
            good = dict(GOOD, day=day)
            env = {**os.environ, "SCENARIO": scenario, "DAYFILE": day, "REAL_ROOT": str(ROOT),
                   "REAL_PY": sys.executable, "GOOD_JSON": json.dumps(good, ensure_ascii=False),
                   "BAD_JSON": json.dumps({**good, "error": "the reader failed on 4 of 4 chunks"}),
                   "TT_CORPUS_DIR": str(plugin / "data" / "corpus")}
            p = subprocess.run(["/bin/bash", str(script)], capture_output=True, text=True, env=env, timeout=60)
            md = plugin / "data" / "corpus" / "reports" / f"{day}.md"
            return p, md.exists()

    def test_a_good_day_exits_0_with_a_md(self):
        p, md = self.run_script("ok")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(md)
        self.assertIn("review: 511 records", p.stdout)

    def test_the_readers_exit_3_propagates_and_no_md_is_written(self):
        p, md = self.run_script("reader_failed")
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertFalse(md)
        self.assertIn("NOT REVIEWED", p.stderr)

    def test_a_review_that_exits_0_but_wrote_nothing_still_fails(self):
        p, md = self.run_script("wrote_nothing")
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertFalse(md)

    def test_a_cut_report_fails(self):
        p, md = self.run_script("cut")
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertFalse(md)
        self.assertIn("unparseable", p.stderr)

    def test_a_timeout_code_propagates(self):
        p, _ = self.run_script("timed_out")
        self.assertEqual(p.returncode, 124, p.stdout + p.stderr)

    def test_no_corpus_is_not_an_error(self):
        p, md = self.run_script("ok", corpus=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(md)
        self.assertIn("no texts", p.stdout)

    def test_a_failed_tick_fails_the_run_after_the_report_is_built(self):
        p, md = self.run_script("ok", tick_fails=True)
        self.assertEqual(p.returncode, 4, p.stdout + p.stderr)
        self.assertTrue(md)

    def test_the_script_never_redirects_a_print_into_a_data_file(self):
        text = SCRIPT.read_text(encoding="utf-8")
        code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
        self.assertNotIn("propose.json", code)
        self.assertIn("set -euo pipefail", code)


if __name__ == "__main__":
    unittest.main()


class SkipsWhatTheHourlyReviewRead(unittest.TestCase):
    """The daily run is the backstop: texts the hourly review already read cost no second Antigravity call."""

    def setUp(self):
        from tt_shorts import corpus
        self.corpus = corpus
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.summary = {"key": "a", "day": "2026-12-16", "kind": "story", "ref": "47960", "surface": "summary",
                        "text": "ჩვენი შეჯამება, რომელიც საათობრივმა შემოწმებამ უკვე წაიკითხა. " * 20}
        self.headline = {"key": "b", "day": "2026-12-16", "kind": "story", "ref": "47961", "surface": "headline",
                         "text": "გამოცემის სათაური, რომელიც მხოლოდ დღიურ შემოწმებაში ხვდება. " * 20}
        self.put([self.summary, self.headline])
        self.patch = mock.patch.object(corpus, "CORPUS", self.dir)
        self.patch.start()
        self.reports = mock.patch.object(corpus_review, "REPORTS", self.dir / "reports")
        self.reports.start()

    def tearDown(self):
        self.reports.stop()
        self.patch.stop()
        self.tmp.cleanup()

    def put(self, rows):
        (self.dir / "2026-12-16.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                   encoding="utf-8")

    def seen(self, *rows):
        (self.dir / "hourly_state.json").write_text(json.dumps(
            {"seen": {self.corpus.hourly_key(r): "2026-12-16" for r in rows}}), encoding="utf-8")

    def run_review(self, **kw):
        prompts = []

        def ask(prompt, **_):
            prompts.append(prompt)
            return '{"pairs": []}'
        with mock.patch("tt_shorts.reader.ask", side_effect=ask), \
                mock.patch("tt_shorts.reader.last_backend", return_value="agy"):
            report = corpus_review.review("2026-12-16", dry=True, chunk_chars=24000, **kw)
        return report, "\n".join(prompts)

    def test_the_key_is_the_hourly_review_s_own(self):
        from ops import corpus_hourly
        r = self.summary
        self.assertEqual(self.corpus.hourly_key(r), corpus_hourly._key(r["kind"], r["ref"], r["surface"], r["text"]))

    def test_a_text_read_by_the_hourly_review_is_not_read_again(self):
        self.seen(self.summary)
        report, prompt = self.run_review()
        self.assertEqual(report["skipped_hourly"], 1)
        self.assertIn("გამოცემის სათაური", prompt)
        self.assertNotIn("ჩვენი შეჯამება", prompt)

    def test_include_hourly_reads_everything(self):
        self.seen(self.summary)
        report, prompt = self.run_review(include_hourly=True)
        self.assertEqual(report["skipped_hourly"], 0)
        self.assertIn("ჩვენი შეჯამება", prompt)

    def test_a_day_read_entirely_by_the_hourly_review_is_a_clean_report(self):
        self.seen(self.summary, self.headline)
        report, prompt = self.run_review()
        self.assertEqual(prompt, "")
        self.assertEqual((report["records"], report["skipped_hourly"], report["chunks"]), (2, 2, 0))
        out = self.dir / "reports"
        out.mkdir(exist_ok=True)
        (out / "2026-12-16.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            corpus_report.run("2026-12-16", reports=out)  # accepted, no ReportError
