"""The Telegram video post: caption and buttons in the shape of the channel's news cards (owner, 2026-12-19: the
description looked cheap and the buttons sat badly).

    <b>🎬 ვიდეო · კრიმინალი</b>          the badge line Facebook's caption starts with (social_copy.badge)
    <b>the KAeasy-guarded title</b>      no link in the text
    [📖 სრულად წაკითხვა] [🌐 tbilisi.today]   one row, both with utm_source=telegram&utm_medium=video

Senders and the corpus are mocked: no Telegram, no network, nothing written outside a temporary directory."""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
import urllib.parse
from types import SimpleNamespace
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ops import telegram_top  # noqa: E402
from tt_shorts import meta, social_copy  # noqa: E402


def no_gate(text, **_):
    """KAeasy's guard, out of the way: its own tests live in test_social_copy.py and test_kaeasy.py."""
    return text, []


class BuildPost(unittest.TestCase):
    """The pure part: title, ref and category in, caption and buttons out."""

    def test_the_caption_is_the_badge_line_then_the_title_both_bold(self):
        p = telegram_top.build_post("85 სული პირუტყვი მითვისდა გარდაბანში", "150627", "crime")
        self.assertEqual(p.caption, "<b>🎬 ვიდეო · კრიმინალი</b>\n\n<b>85 სული პირუტყვი მითვისდა გარდაბანში</b>")
        self.assertEqual(p.parse_mode, "HTML")

    def test_the_text_a_reader_sees_has_no_markup(self):
        p = telegram_top.build_post("85 სული პირუტყვი მითვისდა გარდაბანში", "150627", "crime")
        self.assertEqual(p.text, "🎬 ვიდეო · კრიმინალი\n\n85 სული პირუტყვი მითვისდა გარდაბანში")

    def test_no_link_in_the_caption(self):
        p = telegram_top.build_post("სათაური", "150627", "crime")
        for shown in (p.caption, p.text):
            self.assertNotIn("http", shown)
            self.assertNotIn("tbilisi.today", shown)

    def test_one_row_of_two_buttons_with_the_utm_pair(self):
        p = telegram_top.build_post("სათაური", "150627", "crime")
        self.assertEqual(p.buttons, [[
            {"text": "📖 სრულად წაკითხვა",
             "url": "https://tbilisi.today/stories/150627?utm_source=telegram&utm_medium=video"},
            {"text": "🌐 tbilisi.today", "url": "https://tbilisi.today/?utm_source=telegram&utm_medium=video"},
        ]])

    def test_the_buttons_agree_with_the_brand_packs_telegram_link(self):
        """The story button is what the pack (and package.py's telegram.md) gives Telegram; the front-page button
        carries the same query, so a change of the pack's utm fails here instead of splitting the statistics."""
        story_url, home_url = (b["url"] for b in telegram_top.build_post("სათაური", "150627", "crime").buttons[0])
        self.assertEqual(story_url, meta.story_url("150627", "telegram"))
        self.assertEqual(urllib.parse.urlsplit(home_url).query, urllib.parse.urlsplit(story_url).query)

    def test_the_badge_line_is_the_one_facebook_writes(self):
        for category in ("crime", "world", "general", "politics", "sports", "no-such-category", "", None):
            with self.subTest(category=category), mock.patch.object(social_copy, "guard", no_gate):
                fb = social_copy.caption("სათაური", "", "", kind="video", category=category or None).split("\n")[0]
                tg = telegram_top.build_post("სათაური", "1", category or None).text.split("\n")[0]
            self.assertEqual(tg, fb)

    def test_a_category_the_pack_has_no_word_for_adds_no_suffix_and_never_the_raw_key(self):
        for category in (None, "", "no-such-category"):
            with self.subTest(category=category):
                p = telegram_top.build_post("სათაური", "1", category)
                self.assertTrue(p.text.startswith("🎬 ვიდეო\n\n"), p.text)
                self.assertNotIn("no-such", p.caption)

    def test_markup_characters_in_a_title_are_escaped_in_the_caption_only(self):
        p = telegram_top.build_post("A&B <i>x</i> > y", "1", "crime")
        self.assertIn("<b>A&amp;B &lt;i&gt;x&lt;/i&gt; &gt; y</b>", p.caption)
        self.assertNotIn("<i>", p.caption)
        self.assertIn("A&B <i>x</i> > y", p.text)
        self.assertEqual(p.caption.count("<b>"), 2)
        self.assertEqual(p.caption.count("</b>"), 2)

    def test_quotes_stay_as_they_are(self):
        """Telegram's HTML needs only & < > escaped (the cards do the same: tg_channel._esc); html.escape's default
        would rewrite every quote as &quot; or &#x27; for nothing."""
        p = telegram_top.build_post("„ციტატა“ \"q\" 'a'", "1", "crime")
        self.assertIn("<b>„ციტატა“ \"q\" 'a'</b>", p.caption)
        self.assertNotIn("&quot;", p.caption)
        self.assertNotIn("&#", p.caption)

    def test_spacing_and_dashes_are_tidied_like_the_other_lanes(self):
        p = telegram_top.build_post("ა   ბ \u2013 გ\n დ", "1", "crime")
        self.assertEqual(p.text.split("\n\n")[1], "ა ბ - გ დ")

    def test_an_empty_title_leaves_just_the_badge_line(self):
        p = telegram_top.build_post("", "1", "crime")
        self.assertEqual(p.caption, "<b>🎬 ვიდეო · კრიმინალი</b>")
        self.assertEqual(p.text, "🎬 ვიდეო · კრიმინალი")
        self.assertNotIn("<b></b>", p.caption)

    def test_a_runaway_title_is_cut_at_a_word_and_every_tag_is_closed(self):
        p = telegram_top.build_post("სიტყვა " * 400, "1", "crime")
        title = p.text.split("\n\n")[1]
        self.assertLessEqual(len(title), telegram_top.TITLE_MAX)
        self.assertTrue(title.endswith("სიტყვა…"), title[-20:])
        self.assertLess(len(p.caption), 1000)  # telegram.send_video cuts at 1000 without looking at tags
        self.assertEqual((p.caption.count("<b>"), p.caption.count("</b>")), (2, 2))

    def test_a_title_at_the_cap_is_left_alone(self):
        title = "ა" * telegram_top.TITLE_MAX
        self.assertEqual(telegram_top.build_post(title, "1", "crime").text.split("\n\n")[1], title)


class MainSendsTheNewPost(unittest.TestCase):
    """main() with every sender mocked: what reaches send_video, the corpus and the marker."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def job(self, n, lines=("ამბავი", "ნომერი"), **story_fields):
        video = self.dir / f"{n}.mp4"
        video.write_bytes(b"x")
        story = {"id": n, "narration": "ქართული ტექსტი ამბის შესახებ.", "date": "2999-01-01T00:00:00Z",
                 "category": "crime", "scenes": [{"type": "hook", "lines": list(lines)}], **story_fields}
        path = self.dir / f"{n}.json"
        path.write_text(json.dumps(story, ensure_ascii=False), encoding="utf-8")
        return {"id": f"job{n}", "ref": str(n), "story": str(path), "brand": "tbilisi-today", "priority": 1,
                "result": {"file": str(video)}}

    def run_main(self, jobs, posted=None, guard=no_gate, limit=None):
        news = self.dir / "news.json"
        news.write_text(json.dumps({"posted": posted or {}}), encoding="utf-8")
        run = SimpleNamespace(sent=[], recorded=[], held=[], mark=self.dir / "tg.json")

        def send(file, caption, **kw):
            run.sent.append((pathlib.Path(file).name, caption, kw))
            return 900 + len(run.sent)

        def hold(blocked, lane, ref, surface):
            run.held.append((lane, ref, surface, blocked.reasons))
            return True
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(telegram_top, "MARK", run.mark), \
                mock.patch.object(telegram_top, "TG_NEWS_STATE", news), \
                mock.patch.object(telegram_top, "LIMIT", limit or telegram_top.LIMIT), \
                mock.patch.object(telegram_top.queue, "listing", return_value=jobs), \
                mock.patch.object(telegram_top.social_copy, "guard", guard), \
                mock.patch.object(telegram_top.quarantine, "hold", side_effect=hold), \
                mock.patch.object(telegram_top.telegram, "send_video", side_effect=send), \
                mock.patch("tt_shorts.corpus.record", side_effect=lambda *a, **k: run.recorded.append(a)), \
                mock.patch("tt_shorts.corpus.record_story", return_value=[]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            telegram_top.main()
        run.out, run.err = out.getvalue(), err.getvalue()
        return run

    def test_the_video_goes_out_with_the_new_caption_buttons_and_parse_mode(self):
        run = self.run_main([self.job(5, lines=("85 სული პირუტყვი", "მითვისდა გარდაბანში"))])
        self.assertEqual(len(run.sent), 1)
        name, caption, kw = run.sent[0]
        self.assertEqual(caption, "<b>🎬 ვიდეო · კრიმინალი</b>\n\n<b>85 სული პირუტყვი მითვისდა გარდაბანში</b>")
        self.assertEqual(kw["parse_mode"], "HTML")
        self.assertEqual(kw["buttons"], telegram_top.build_post("x", "5", "crime").buttons)
        self.assertEqual([len(row) for row in kw["buttons"]], [2])
        self.assertNotIn("reply_to", kw)

    def test_the_corpus_records_the_words_a_reader_sees(self):
        run = self.run_main([self.job(5, lines=("85 სული პირუტყვი", "მითვისდა გარდაბანში"))])
        self.assertEqual(run.recorded, [("caption", "5", "telegram",
                                         "🎬 ვიდეო · კრიმინალი\n\n85 სული პირუტყვი მითვისდა გარდაბანში")])

    def test_the_category_is_the_stories_own(self):
        run = self.run_main([self.job(1, category="world"), self.job(2, category="general"), self.job(3, category=None)])
        heads = sorted(c.split("\n")[0] for _, c, _ in run.sent)
        self.assertEqual(heads, ["<b>🎬 ვიდეო · ამბები</b>", "<b>🎬 ვიდეო · მსოფლიო</b>", "<b>🎬 ვიდეო</b>"])

    def test_without_a_hook_the_title_is_the_start_of_the_narration(self):
        job = self.job(5)
        story = json.loads(pathlib.Path(job["story"]).read_text(encoding="utf-8"))
        story["scenes"] = []
        pathlib.Path(job["story"]).write_text(json.dumps(story, ensure_ascii=False), encoding="utf-8")
        run = self.run_main([job])
        self.assertEqual(run.sent[0][1].split("\n\n")[1], "<b>ქართული ტექსტი ამბის შესახებ.</b>")

    def test_the_title_sent_is_the_one_the_gate_returned(self):
        run = self.run_main([self.job(5)], guard=lambda t, **k: (t.replace("ნომერი", "გასწორებული"), []))
        self.assertEqual(run.sent[0][1].split("\n\n")[1], "<b>ამბავი გასწორებული</b>")
        self.assertEqual(run.recorded[0][3].split("\n\n")[1], "ამბავი გასწორებული")

    def test_a_story_with_a_card_still_answers_it_and_keeps_the_new_buttons(self):
        run = self.run_main([self.job(5)], posted={"5": {"at": "x", "msg": 77, "title": "t"}})
        _, caption, kw = run.sent[0]
        self.assertEqual(kw["reply_to"], 77)
        self.assertEqual(kw["parse_mode"], "HTML")
        self.assertEqual(len(kw["buttons"][0]), 2)

    def test_a_blocked_title_is_quarantined_and_nothing_is_sent_or_marked(self):
        def refuse(text, **kw):
            raise social_copy.Blocked(text, [{"check": "cyrillic"}], ["cyrillic: ФСБ"], "0.7.2", kw.get("field"))
        run = self.run_main([self.job(5)], guard=refuse)
        self.assertEqual(run.sent, [])
        self.assertEqual(run.held, [("telegram_top", "5", "telegram", ["cyrillic: ФСБ"])])
        self.assertFalse(run.mark.exists(), "a held job is not a post: no marker, no count")
        self.assertIn("HELD job job5", run.err)
        self.assertIn("1 held by KAeasy", run.out)

    def test_a_private_story_never_leaves(self):
        for fields in ({"private": True}, {"visibility": "private"}):
            with self.subTest(fields=fields):
                run = self.run_main([self.job(5, **fields)])
                self.assertEqual(run.sent, [])
                self.assertEqual(run.held, [])

    def test_the_marker_keeps_the_job_and_its_message_id(self):
        run = self.run_main([self.job(5)])
        state = json.loads(run.mark.read_text(encoding="utf-8"))
        self.assertEqual(state["ids"], ["job5"])
        self.assertEqual(state["messages"], {"job5": 901})
        self.assertEqual(state["count"], 1)
        again = self.run_main([self.job(5)])  # the marker is a file: a second run must not post the video again
        self.assertEqual(again.sent, [])

    def test_the_daily_limit_still_stops_the_run(self):
        run = self.run_main([self.job(1), self.job(2), self.job(3)], limit=2)
        self.assertEqual(len(run.sent), 2)

    def test_a_failure_building_one_post_does_not_stop_the_others(self):
        calls = []
        real = telegram_top.build_post

        def flaky(title, ref, category=None, **kw):
            calls.append(ref)
            if ref == "1":
                raise RuntimeError("brand pack unreadable")
            return real(title, ref, category, **kw)
        with mock.patch.object(telegram_top, "build_post", flaky):
            run = self.run_main([self.job(1), self.job(2)])
        self.assertEqual(calls, ["1", "2"])
        self.assertEqual(len(run.sent), 1)
        self.assertIn("RuntimeError: brand pack unreadable", run.out)


if __name__ == "__main__":
    unittest.main()
