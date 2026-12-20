"""Long-story audit (60-180 s and longer): format windows, writer length/token budget, speech timeouts/chunked
alignment, captions pages and segment slices, queue stale windows, still/plan/probe/qa expectations."""
import base64
import io
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import wave
from unittest import mock

from tt_shorts import align, anchor, captions, engine, formats, plan, probe, props, queue, speech, writer

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "anchor-news.json"


def long_story(seconds=120):
    """A valid news story whose estimated silent timing is at least `seconds`."""
    base = json.loads(FIXTURE.read_text(encoding="utf-8"))
    base["id"] = f"long-{seconds}"
    base["scenes"] = [s for s in base["scenes"] if s.get("type") != "anchor"]
    head = "ქალაქში ხალხი ახალ გზას იყენებს და საზოგადოება ამ ცვლილებას ხედავს. "
    mid = "მუშაობა რამდენიმე დღე გაგრძელდა და ქუჩა უფრო კომფორტული გახდა. "
    tail = "დეტალები იხილე ჩვენს საიტზე."
    narration = head + mid
    while speech.estimate_words(narration + tail)[-1]["end"] < seconds:
        narration += mid
    base["narration"] = narration + tail
    return base


class LongFormats(unittest.TestCase):
    def test_120_and_180_second_stories_pass_the_news_anchor_and_default_news_checks(self):
        for seconds in (120, 175):
            s = long_story(seconds)
            self.assertGreaterEqual(speech.estimate_words(s["narration"])[-1]["end"], seconds)
            self.assertEqual(engine.check_story(s), [], seconds)
            self.assertEqual(engine.check_story(s, fmt=formats.get("news")), [], seconds)
            self.assertEqual(engine.check_story(s, fmt=formats.get("news-anchor")), [], seconds)
        s = long_story(120)
        self.assertEqual(engine.check_story(s, fmt=formats.get("news-anchor", aspect="horizontal")), [])

    def test_a_story_past_the_window_is_refused_with_the_format_window(self):
        s = long_story(120)
        fmt = formats.get("news", min_seconds=18, max_seconds=60)
        p = engine.check_story(s, fmt=fmt)
        self.assertTrue(any(x.startswith("timing:") and "18-60s" in x for x in p), p)

    def test_program_length_check_accepts_long_news(self):
        from tt_shorts import programs
        s = long_story(120)
        s["program"] = "news"
        self.assertEqual(programs.length_problems(s), [])


class LongSpeechAndWriter(unittest.TestCase):
    def test_alignment_chunks_cover_a_long_audio_in_bounded_windows(self):
        rate = 16000
        samples = 180 * rate
        chunks = align.chunk_bounds(samples, rate, 25)
        self.assertEqual(chunks[0][0], 0)
        self.assertEqual(chunks[-1][1], samples)
        self.assertEqual(sum(b - a for a, b in chunks), samples)
        self.assertTrue(all((b - a) <= 25 * rate for a, b in chunks))
        self.assertEqual(chunks, align.chunk_bounds(samples, rate, 25))
        self.assertEqual(align.chunk_bounds(rate * 10, rate, 25), [(0, rate * 10)])

    def test_tts_timeout_has_room_for_a_long_script(self):
        self.assertGreaterEqual(speech.TTS_TIMEOUT, 600)
        seen = []

        def boom(req, timeout=None):
            seen.append(timeout)
            raise urllib.error.URLError("offline test")
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}), \
                mock.patch.object(speech.urllib.request, "urlopen", side_effect=boom):
            with self.assertRaises(urllib.error.URLError):
                speech.gemini_speak("ტექსტი", pathlib.Path("x.wav"), None, {"voice": "v", "style": ""})
        self.assertEqual(seen, [speech.TTS_TIMEOUT])

    def test_writer_length_windows_and_token_budget_grow_with_the_story(self):
        news = formats.get("news")
        anchor_fmt = formats.get("news-anchor")
        longform = formats.get("longform")
        self.assertEqual(writer.length_window(news), (30, 60))
        self.assertEqual(writer.length_window(anchor_fmt, format_name="news-anchor"), (60, 180))
        self.assertEqual(writer.length_window(longform), (90, 120))
        self.assertEqual(writer.length_window(anchor_fmt, target_seconds=120, format_name="news-anchor"), (102, 138))
        line = writer.length_line(anchor_fmt, format_name="news-anchor")
        self.assertIn("60-180", line)
        self.assertIn("წამიანი", line)
        self.assertIn("120", writer.length_line(anchor_fmt, 120, "news-anchor"))
        self.assertEqual(writer.token_budget(30), 1800)
        self.assertGreater(writer.token_budget(180), 2500)
        self.assertGreater(writer.token_budget(330), writer.token_budget(180))

    def test_writer_uses_the_long_budget_and_prompt(self):
        answer = json.dumps(json.loads(FIXTURE.read_text(encoding="utf-8")), ensure_ascii=False)
        calls = []

        def fake_call(prompt, model=None, max_tokens=1800):
            calls.append({"prompt": prompt, "max_tokens": max_tokens})
            return answer
        with mock.patch.object(writer, "_call", side_effect=fake_call), \
                mock.patch.object(writer.kaeasy, "prompt_block", return_value=""), \
                mock.patch.object(writer.illustrator, "on", return_value=False):
            writer.write({"headline": "h"}, ["text"], format_name="news-anchor", target_seconds=120,
                         repairs=0, run_checks=lambda s, a, c: [])
        self.assertGreater(calls[0]["max_tokens"], 1800)
        self.assertIn("120", calls[0]["prompt"])
        self.assertTrue(all(c["max_tokens"] == calls[0]["max_tokens"] for c in calls))  # edit uses the same budget

    def test_anchor_prompt_asks_two_minutes_and_engine_threads_the_format(self):
        from tt_shorts import programs, sources
        data = {"cluster": {"id": 9, "headline": "h"}, "articles": ["text"]}
        seen = {}

        def fake_write(cluster, articles, **kw):
            seen.update(kw)
            return {"id": 9, "narration": "ერთი", "scenes": []}
        with mock.patch.object(writer, "write", side_effect=fake_write), \
                mock.patch.object(sources, "fetch", return_value=data), \
                mock.patch.object(engine, "_resolve_media", return_value=None), \
                mock.patch.object(engine, "check_story", return_value=[]):
            with tempfile.TemporaryDirectory() as h, mock.patch.dict(os.environ, {"VEASY_HOME": h}):
                engine.write_story("text", "doc-1", format_name="news-anchor", length=120)
        self.assertEqual((seen["format_name"], seen["target_seconds"]), ("news-anchor", 120.0))
        self.assertEqual(programs.get("news")["format"], "news")


class LongCaptionsAndPipeline(unittest.TestCase):
    def test_captions_pages_for_a_long_story_are_sound_for_every_design(self):
        s = long_story(150)
        words = speech.estimate_words(s["narration"])
        self.assertGreater(words[-1]["end"], 120)
        for design in captions.DESIGNS:
            cap = captions.layout(words, design, end=words[-1]["end"] + 1.6)
            self.assertGreater(len(cap["pages"]), 20, design)
            self.assertEqual(captions.problems(cap, words), [], design)

    def test_segment_caption_slice_keeps_the_box_and_pages_for_long_stories(self):
        from tt_shorts import profile, segments
        words = speech.estimate_words(long_story(150)["narration"])
        h = profile.get("horizontal")
        cap = captions.layout(words, "keyword", keys=[{"kind": "number", "text": "x", "at": None}], profile=h)
        self.assertEqual(captions.problems(cap, words, profile=h), [])
        first = cap["pages"][0]
        mid = cap["pages"][len(cap["pages"]) // 2]
        start = max(0, round(mid["start"] * 30) - 10)
        end = start + 120
        sl = segments.caption_slice(cap, start, end)
        self.assertEqual((sl["left"], sl["right"], sl["width"], sl["bottom"]), (96, 1824, 1728, 920))
        self.assertEqual(sl["lines"], cap["lines"])
        self.assertIn(mid["start"], [p["start"] for p in sl["pages"]])
        self.assertTrue(all(p.get("resolved_lines") for p in sl["pages"]))
        self.assertNotIn(0, [p["start"] for p in sl["pages"]])
        self.assertEqual(segments.caption_slice(cap, 0, 90)["left"], 96)

    def test_horizontal_long_props_build(self):
        with tempfile.TemporaryDirectory() as h, mock.patch.dict(os.environ, {"VEASY_HOME": h}):
            p = pathlib.Path(h) / "long.json"
            s = long_story(90)
            p.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
            work, got = props.build(str(p), "editorial", "silent", music="off", aspect="horizontal")
            self.assertGreater(got["durationInFrames"] / 30, 60)
            self.assertEqual((got["width"], got["height"]), (1920, 1080))
            self.assertEqual(captions.problems(got["captions"], got["words"], profile=got["profile"]), [])
            self.assertTrue(work.name.endswith("-horizontal"))

    def test_plan_storyboard_handles_a_120_second_story(self):
        def fake_jobs(jobs, timeout=1800):
            from PIL import Image
            rows = []
            for job in jobs:
                out = pathlib.Path(job["out"])
                out.mkdir(parents=True, exist_ok=True)
                mine = []
                for f in job["frames"]:
                    file = out / f"{job['name']}-{f}.png"
                    Image.new("RGB", (1080, 1920), (5, 8, 15)).save(file)
                    mine.append({"job": 0, "frame": f, "file": str(file), "probe": {"frame": f, "texts": []}})
                rows.append(mine)
            return rows, {"done": True, "built": False}
        with tempfile.TemporaryDirectory() as h, mock.patch.dict(os.environ, {"VEASY_HOME": h}):
            s = long_story(120)
            p = pathlib.Path(h) / "long.json"
            p.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
            with mock.patch.object(probe, "run_jobs", side_effect=fake_jobs), \
                    mock.patch.object(probe, "cmaps_for", return_value={}):
                r = plan.run(p, formats.get("news"))
            self.assertGreater(r["seconds"], 100)
            self.assertFalse([x for x in r["problems"] if "timing" in x], r["problems"])
            self.assertGreater(r["captions"]["pages"], 10)

    def test_qa_length_window_accepts_a_long_news_anchor_video(self):
        with tempfile.TemporaryDirectory() as d:
            fake = pathlib.Path(d) / "v.mp4"
            fake.write_bytes(b"x")
            info = {"streams": [{"codec_type": "video", "width": 1080, "height": 1920},
                                {"codec_type": "audio"}], "format": {"duration": "150.0"}}
            for fmt in (formats.get("news"), formats.get("news-anchor")):
                with mock.patch.object(engine, "_probe", return_value=info), \
                        mock.patch.object(engine, "_loudness", return_value={"I": -16.0}), \
                        mock.patch.object(engine, "_sidecar", return_value={}), \
                        mock.patch.object(engine.swipe, "opening_ink", return_value=0.1), \
                        mock.patch.object(engine.flash, "measure", return_value={"checked": True, "area": 0.0,
                                                                                 "signal": "luminance", "at": 0}), \
                        mock.patch.object(engine.subprocess, "run"):
                    q = engine.qa_file(fake, fmt)
                self.assertFalse([x for x in q["problems"] if "length " in x], q["problems"])

    def test_queue_stale_windows_cover_long_writes_and_renders(self):
        self.assertGreaterEqual(queue.STALE_SECONDS["writing"], 60 * 60)
        self.assertGreaterEqual(queue.STALE_SECONDS["rendering"], 3 * 60 * 60)
        with tempfile.TemporaryDirectory() as h, mock.patch.dict(os.environ, {"VEASY_HOME": h}):
            job, _ = queue.add(story=str(FIXTURE), fmt="news-anchor")
            two_hours_ago = queue.dt.datetime.now(queue.dt.timezone.utc).timestamp() - 2 * 60 * 60
            con = queue.db()
            con.execute("update jobs set state='rendering', attempts=1, updated=? where id=?",
                        (queue.dt.datetime.fromtimestamp(two_hours_ago, queue.dt.timezone.utc).isoformat(
                            timespec="seconds"), job["id"]))
            con.commit(); con.close()
            self.assertEqual(queue.reap()["requeued"], [])  # a long real render is still alive
            con = queue.db()
            con.execute("update jobs set updated=? where id=?",
                        ("2026-11-01T00:00:00+00:00", job["id"]))
            con.commit(); con.close()
            self.assertIn(job["id"], queue.reap()["requeued"])


class LongAnchorCycling(unittest.TestCase):
    """An anchor clip longer than the 2 s cached loop cycles the loop and keeps every state transition."""

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe")
    def test_a_six_second_intro_clip_cycles_the_one_second_loops(self):
        from tests import test_anchor as ta
        ta.PropsClips.setUpClass()
        self.addCleanup(ta.PropsClips.tearDownClass)
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as pub, \
                mock.patch.dict(os.environ, {"VEASY_HOME": home}), \
                mock.patch.object(anchor, "ANCHOR_DIR", ta.PropsClips.root):
            story = anchor.apply(ta.base_story(id="long-clip"), "bob-studio")
            self.assertTrue(story["anchor"]["applied"])
            words = speech.estimate_words(story["narration"])
            ranges = {"intro": [0, 180], "outro": [0, 120]}  # 6 s and 4 s over 1 s loops
            payload = anchor.for_props(story, pub, None, words, ranges)
            self.assertIsNotNone(payload)
            for kind, frames in (("intro", 180), ("outro", 120)):
                self.assertEqual(payload[kind]["frames"], frames)
                clip = pathlib.Path(pub) / payload[kind]["src"]
                data = json.loads(subprocess.run(
                    ["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                     "stream=codec_type,nb_read_frames", "-of", "json", str(clip)],
                    capture_output=True, text=True, check=True).stdout)["streams"]
                self.assertEqual(int(data[0]["nb_read_frames"]), frames)
            self.assertTrue(list((pathlib.Path(home) / "cache" / "anchor").glob("*/*.mp4")))


if __name__ == "__main__":
    unittest.main()
