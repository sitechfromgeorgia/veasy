"""A Shorts video whose story the news lane already posted answers that card in the channel (2026-12-17).

The news lane (tg_news.py) now carries every story the site shows, so the old rule "skip a cluster the news lane
posted" stopped every Telegram video. Senders are mocked: no Telegram, no network."""
import contextlib
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ops import telegram_top  # noqa: E402
from tt_shorts import telegram  # noqa: E402


class VideoAnswersTheCard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def job(self, n):
        video = self.dir / f"{n}.mp4"
        video.write_bytes(b"x")
        story = self.dir / f"{n}.json"
        story.write_text(json.dumps({"id": n, "narration": "ქართული ტექსტი ამბის შესახებ.", "date": "2999-01-01T00:00:00Z",
                                     "scenes": [{"type": "hook", "lines": [f"ამბავი ნომერი {n}"]}]}, ensure_ascii=False),
                         encoding="utf-8")
        return {"id": f"job{n}", "ref": str(n), "story": str(story), "brand": "tbilisi-today", "priority": 1,
                "result": {"file": str(video)}}

    def run_main(self, jobs, posted, env=None):
        news = self.dir / "news.json"
        news.write_text(json.dumps({"posted": posted}), encoding="utf-8")
        calls = []

        def send(f, c, **kw):
            calls.append(kw)
            return 900 + len(calls)
        out = io.StringIO()
        with mock.patch.object(telegram_top, "MARK", self.dir / "tg.json"), \
                mock.patch.object(telegram_top, "TG_NEWS_STATE", news), \
                mock.patch.object(telegram_top.queue, "listing", return_value=jobs), \
                mock.patch.object(telegram_top.social_copy, "guard", lambda t, **k: (t, [])), \
                mock.patch.object(telegram_top.telegram, "send_video", side_effect=send), \
                mock.patch.dict(os.environ, env or {}), contextlib.redirect_stdout(out):
            telegram_top.main()
        return calls

    def test_a_story_with_a_card_is_sent_as_a_reply_to_it(self):
        calls = self.run_main([self.job(5)], {"5": {"at": "x", "msg": 77, "title": "t"}})
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].get("reply_to"), 77)

    def test_a_story_without_a_card_is_a_plain_post(self):
        calls = self.run_main([self.job(6)], {"5": {"msg": 77}})
        self.assertEqual(len(calls), 1)
        self.assertNotIn("reply_to", calls[0])

    def test_the_switch_restores_the_old_skip(self):
        calls = self.run_main([self.job(5)], {"5": {"msg": 77}}, env={"TG_VIDEO_REPLY": "0"})
        self.assertEqual(calls, [])

    def test_a_card_without_a_message_id_still_skips(self):
        calls = self.run_main([self.job(5)], {"5": {"at": "x"}})
        self.assertEqual(calls, [])


class SendVideoForm(unittest.TestCase):
    def form(self, **kw):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "v.mp4"
            p.write_bytes(b"x")
            seen = {}

            class Resp:
                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

                def read(self, *a):
                    return json.dumps({"ok": True, "result": {"message_id": 5}}).encode()

            def urlopen(req, timeout=None):
                seen["body"] = req.data
                return Resp()
            with mock.patch.object(telegram.urllib.request, "urlopen", urlopen):
                mid = telegram.send_video(p, "caption", chat="@chan", token="t", **kw)
        return mid, seen["body"]

    def test_reply_parameters_carry_the_card_and_tolerate_a_deleted_one(self):
        mid, body = self.form(reply_to=77)
        self.assertEqual(mid, 5)
        self.assertIn(b'name="reply_parameters"', body)
        self.assertIn(b'"message_id": 77', body)
        self.assertIn(b'"allow_sending_without_reply": true', body)

    def test_no_reply_field_without_a_card(self):
        _, body = self.form()
        self.assertNotIn(b"reply_parameters", body)

    def test_parse_mode_is_sent_only_when_asked_for(self):
        _, body = self.form(parse_mode="HTML")
        self.assertIn(b'name="parse_mode"\r\n\r\nHTML\r\n', body)
        _, plain = self.form()
        self.assertNotIn(b"parse_mode", plain)

    def test_the_buttons_travel_as_utf8_json_with_their_emoji(self):
        buttons = [[{"text": "📖 სრულად წაკითხვა", "url": "https://tbilisi.today/stories/1?utm_source=telegram&utm_medium=video"},
                    {"text": "🌐 tbilisi.today", "url": "https://tbilisi.today/?utm_source=telegram&utm_medium=video"}]]
        _, body = self.form(buttons=buttons)
        markup = body.split(b'name="reply_markup"\r\n\r\n')[1].split(b"\r\n")[0]
        self.assertEqual(json.loads(markup.decode("utf-8")), {"inline_keyboard": buttons})


if __name__ == "__main__":
    unittest.main()
