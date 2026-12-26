"""The final editor (tt_shorts/editor.py): Antigravity edits the Georgian LAST, the text it returns is the text that is
published, and Claude Haiku edits when no agy model answered (the owner, 2026-12-19, story 150622: „690 000 ლარი
თაღლითურად დაეფარა დააკავეს რა ქართულია?“). Also the two checks that story would have failed (N14: a stat's label
names a unit its number does not have; N15: a hook repeats its kicker), the ordinals the voice misread („180-ე“ read
as „ას ოთხმოცი“) and the KAeasy lessons the editor's corrections become.

No test reaches a model or the Claude CLI: editor.ask, reader.ask, editor._haiku and subprocess.run are mocked."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tt_shorts import editor, kaeasy, news_check, normalize_ka, proofread, reader, writer

NARRATION = ("შსს-ს ცნობით, ბრალდებულმა 690 000 ლარი თაღლითურად დაიფარა. მან ყალბი საგადასახადო დოკუმენტები "
             "დაამზადა. გამოძიება 180-ე მუხლით მიმდინარეობს. დეტალები tbilisi.today-ზე. გამოიწერე.")
ARTICLES = ["შსს: ბრალდებული 690 000 ლარს თაღლითურად დაეუფლა. მან ყალბი საგადასახადო დოკუმენტები დაამზადა. "
            "გამოძიება 180-ე მუხლით მიმდინარეობს."]
GOOD = ["შსს-ს ცნობით, ბრალდებული 690 000 ლარს თაღლითურად დაეუფლა.",
        "ბრალდებულმა ყალბი საგადასახადო დოკუმენტები დაამზადა.",
        "გამოძიება 180-ე მუხლით მიმდინარეობს.", "დეტალები tbilisi.today-ზე.", "გამოიწერე."]
CTX = {"cluster": {"id": 150622, "category": "crime"}, "director": None, "facts": None}


def story():
    return {"category": "crime", "narration": NARRATION, "say": {}, "scenes": [
        {"type": "hook", "at": "შსს-ს ცნობით, ბრალდებულმა 690 000", "kicker": "დააკავეს",
         "lines": ["690 000", "ლარი თაღლითურად", "დაეფარა დააკავეს"]},
        {"type": "points", "at": "მან ყალბი საგადასახადო", "kicker": "სქემა",
         "items": ["ყალბი დოკუმენტები", "ცრუ წარმოდგენა"]},
        {"type": "end", "at": "გამოძიება 180-ე მუხლით"}]}


def answer(sentences=None, screen=None, notes=None):
    return {"narration": list(sentences if sentences is not None else GOOD),
            "screen": screen if screen is not None else [{"id": "0.hook", "text": "690 000 ლარს თაღლითურად დაეუფლა"}],
            "notes": notes if notes is not None else [{"wrong": "დაიფარა", "right": "დაეუფლა", "why": "მნიშვნელობა"}]}


class Shapes(unittest.TestCase):
    def test_sentences_split_at_end_marks_but_not_inside_the_brand(self):
        got = editor.sentences(NARRATION)
        self.assertEqual(len(got), 5)
        self.assertEqual(got[3], "დეტალები tbilisi.today-ზე.")

    def test_screen_items_name_every_text_the_reader_may_correct(self):
        ids = dict(editor.screen_items(story()))
        self.assertEqual(set(ids), {"0.hook", "0.kicker", "1.kicker", "1.items.0", "1.items.1"})
        self.assertEqual(ids["0.hook"], "690 000 ლარი თაღლითურად დაეფარა დააკავეს")

    def test_a_quote_keeps_its_words(self):
        s = story()
        s["scenes"].insert(2, {"type": "quote", "at": "გამოძიება", "kicker": "შსს", "text": "„სიტყვა“", "by": "შსს"})
        ids = dict(editor.screen_items(s))
        self.assertIn("2.kicker", ids)
        self.assertNotIn("2.text", ids)
        self.assertNotIn("2.by", ids)


class Apply(unittest.TestCase):
    def test_sentences_and_screen_texts_land_in_place_and_the_anchors_follow(self):
        s = story()
        new, problems = editor.apply(s, answer(), editor.sentences(s["narration"]), editor.screen_items(s))
        self.assertEqual(problems, [])
        self.assertEqual(new["narration"], " ".join(GOOD))
        self.assertEqual(new["scenes"][0]["lines"], ["690 000 ლარს თაღლითურად დაეუფლა"])
        self.assertTrue(new["scenes"][1]["at"].startswith("ბრალდებულმა ყალბი"))
        self.assertTrue(new["scenes"][2]["at"].startswith("გამოძიება 180-ე"))
        self.assertIsNotNone(normalize_ka.segments(new["narration"], [sc["at"] for sc in new["scenes"]]))
        self.assertEqual(s["narration"], NARRATION)  # the draft itself is not touched

    def test_a_wrong_sentence_count_is_refused(self):
        s = story()
        new, problems = editor.apply(s, answer(GOOD[:3]), editor.sentences(s["narration"]), editor.screen_items(s))
        self.assertIsNone(new)
        self.assertTrue(problems[0].startswith("E1"))

    def test_an_id_the_reader_invented_is_ignored(self):
        s = story()
        screen = [{"id": "7.kicker", "text": "x"}, {"id": "1.items.5", "text": "y"}, {"id": "1.type", "text": "z"}]
        new, problems = editor.apply(s, answer(screen=screen), editor.sentences(s["narration"]), editor.screen_items(s))
        self.assertEqual(problems, [])
        self.assertEqual(new["scenes"][1]["type"], "points")
        self.assertEqual(len(new["scenes"][1]["items"]), 2)


class Numbers(unittest.TestCase):
    def edited(self, narration=None, hook=None):
        s = story()
        if narration is not None:
            s["narration"] = narration
        if hook is not None:
            s["scenes"][0]["lines"] = [hook]
        return s

    def test_a_number_dropped_from_the_voice_is_refused(self):
        found = editor.number_problems(story(), self.edited(NARRATION.replace("180-ე ", "")))
        self.assertEqual(len(found), 1)
        self.assertIn("dropped numbers from the narration: 180", found[0])

    def test_a_number_the_script_did_not_have_cannot_appear_on_screen(self):
        found = editor.number_problems(story(), self.edited(hook="700 000 ლარი"))
        self.assertEqual(found, ["E2: the edit put numbers on screen that the script did not have: 700"])

    def test_a_hook_may_say_its_number_in_words(self):
        self.assertEqual(editor.number_problems(story(), self.edited(hook="თაღლითობა")), [])


class Final(unittest.TestCase):
    def run_final(self, answers, judge=lambda s: []):
        prompts, self.readers = [], []

        def ask(prompt, model=None):
            prompts.append(prompt)
            self.readers.append(model)
            return answers[min(len(prompts), len(answers)) - 1], "gemini-4-neon-high"
        with mock.patch.object(editor, "ask", side_effect=ask), mock.patch.object(editor, "_log"):
            got = editor.final(story(), ARTICLES, judge=judge, tidy=lambda s: None, ctx=CTX)
        return got, prompts

    def test_a_refused_answer_goes_back_once_with_its_problems_and_the_second_is_published(self):
        bad = answer([GOOD[0].replace("690 000", "690"), *GOOD[1:]])
        (edited, notes, left, model), prompts = self.run_final([bad, answer()])
        self.assertEqual(left, [])
        self.assertEqual(model, "gemini-4-neon-high")
        self.assertEqual(len(prompts), 2)
        self.assertNotIn("REFUSED", prompts[0])
        self.assertIn("E2: the edit dropped numbers from the narration: 000", prompts[1])
        self.assertIn("დაეუფლა", edited["narration"])
        self.assertEqual(notes[0]["right"], "დაეუფლა")
        # the everyday reader first, the harder one only for what the checks refused (2026-12-26: high took half of the week)
        self.assertEqual(self.readers, [None, proofread.HARD_MODEL])
        self.assertEqual((proofread.agy_models(None)[0], proofread.HARD_MODEL), ("gemini-4-neon-medium", "gemini-4-neon-high"))

    def test_the_writer_checks_judge_the_edit_too(self):
        verdicts = iter([["N15: scene 0 (hook) repeats its kicker"], []])
        (edited, _, left, _), prompts = self.run_final([answer(), answer()], judge=lambda s: next(verdicts))
        self.assertEqual(left, [])
        self.assertIn("N15", prompts[1])

    def test_problems_left_after_the_retry_are_returned_for_the_writer_to_fail(self):
        bad = answer([GOOD[0].replace("690 000", "690"), *GOOD[1:]])
        (edited, _, left, _), prompts = self.run_final([bad])
        self.assertEqual(len(prompts), editor.RETRY_ROUNDS + 1)
        self.assertTrue(left and left[0].startswith("E2"))

    def test_no_reader_holds_the_story(self):
        with mock.patch.object(editor, "ask", side_effect=proofread.Unavailable("no agy answered")):
            with self.assertRaises(proofread.Unavailable):
                editor.final(story(), ARTICLES, judge=lambda s: [], tidy=lambda s: None, ctx=CTX)


class Ask(unittest.TestCase):
    """Neon, then Claude in agy, then Claude Haiku through the Claude CLI; nobody = held."""

    def setUp(self):
        patches = [mock.patch.object(proofread, "_sleep", lambda s: None),
                   mock.patch.object(proofread, "_hold", side_effect=lambda reason: proofread.Unavailable(reason)),
                   mock.patch.object(reader, "last_backend", return_value="agy")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_the_first_agy_answer_is_used(self):
        with mock.patch.object(reader, "ask", return_value=json.dumps(answer(), ensure_ascii=False)):
            data, model = editor.ask("p")
        self.assertEqual(model, proofread.MODEL)
        self.assertEqual(data["narration"], GOOD)

    def test_a_spent_quota_moves_to_the_next_model_at_once(self):
        asked = []

        def ask(prompt, model=None, **kw):
            asked.append(model)
            return "" if model == proofread.MODEL else json.dumps(answer(), ensure_ascii=False)
        with mock.patch.object(reader, "ask", side_effect=ask), \
                mock.patch.object(reader, "last_error", return_value="429 RESOURCE_EXHAUSTED"):
            data, model = editor.ask("p")
        self.assertEqual(asked, [proofread.MODEL, proofread.FALLBACK_MODEL])
        self.assertEqual(model, proofread.FALLBACK_MODEL)

    def test_haiku_edits_when_no_agy_model_answered(self):
        with mock.patch.dict(os.environ, {"TT_EDITOR_FALLBACK": "haiku"}), \
                mock.patch.object(reader, "ask", side_effect=RuntimeError("agy: quota")), \
                mock.patch.object(editor, "_haiku", return_value=(answer(), "")) as haiku:
            data, model = editor.ask("p")
        self.assertEqual(model, "claude-haiku (fallback)")
        self.assertEqual(data["narration"], GOOD)
        haiku.assert_called_once_with("p")

    def test_without_any_reader_the_story_is_held(self):
        with mock.patch.dict(os.environ, {"TT_EDITOR_FALLBACK": "0"}), \
                mock.patch.object(reader, "ask", side_effect=RuntimeError("agy: quota")):
            with self.assertRaises(proofread.Unavailable):
                editor.ask("p")


class Haiku(unittest.TestCase):
    """One structured Claude turn: no tools, no MCP servers, no saved session, the login token, a neutral directory."""

    def envelope(self, **fields):
        body = {"type": "result", "is_error": False, "result": "", "structured_output": answer()}
        body.update(fields)
        return subprocess.CompletedProcess([], 0, stdout=json.dumps(body, ensure_ascii=False), stderr="")

    def call(self, completed, env=None):
        with mock.patch.dict(os.environ, env or {"TT_EDITOR_FALLBACK": "haiku", "ANTHROPIC_TOKEN": "tok",
                                                 "ANTHROPIC_API_KEY": ""}), \
                mock.patch.object(editor, "_claude_bin", return_value=sys.executable), \
                mock.patch("subprocess.run", return_value=completed) as run:
            got = editor._haiku("prompt")
        return got, run

    def test_one_structured_turn_with_no_tools_and_the_login(self):
        (data, why), run = self.call(self.envelope())
        self.assertEqual((data["narration"], why), (GOOD, ""))
        cmd, kw = run.call_args.args[0], run.call_args.kwargs
        self.assertEqual(cmd[cmd.index("--model") + 1], "haiku")
        for flag in ("--json-schema", "--disallowedTools", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, cmd)
        self.assertEqual(kw["env"]["CLAUDE_CODE_OAUTH_TOKEN"], "tok")
        self.assertNotIn("ANTHROPIC_API_KEY", kw["env"])
        self.assertEqual(kw["cwd"], tempfile.gettempdir())

    def test_an_error_envelope_is_not_an_answer(self):
        (data, why), _ = self.call(self.envelope(is_error=True, result="rate limited", structured_output=None))
        self.assertIsNone(data)
        self.assertIn("rate limited", why)

    def test_no_login_no_call(self):
        with mock.patch.dict(os.environ, {"TT_EDITOR_FALLBACK": "haiku"}):
            os.environ.pop("ANTHROPIC_TOKEN", None)
            os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
            with mock.patch.object(editor, "_claude_bin", return_value=sys.executable), \
                    mock.patch("subprocess.run") as run:
                data, why = editor._haiku("prompt")
        self.assertEqual((data, why), (None, "no login token"))
        run.assert_not_called()


class WriterWiring(unittest.TestCase):
    STORY = {"narration": "ხიდი გაიხსნა.", "scenes": [{"type": "hook", "at": "ხიდი", "lines": ["ხიდი"]}], "say": {}}
    EDITED = {"narration": "ახალი ხიდი გაიხსნა.", "scenes": [{"type": "hook", "at": "ახალი ხიდი", "lines": ["ახალი ხიდი"]}],
              "say": {}, "category": "general"}

    def write(self, env, final=None, edit=None, blocking=None):
        good = json.dumps(self.STORY, ensure_ascii=False)
        with mock.patch.dict(os.environ, env), mock.patch.object(writer, "_call", return_value=good), \
                mock.patch.object(writer, "_edit", side_effect=edit or (lambda *a, **k: None)) as free_edit, \
                mock.patch.object(writer.proofread, "blocking", side_effect=blocking or (lambda *a, **k: [])) as word_check, \
                mock.patch.object(writer.editor, "final", side_effect=final) as final_edit, \
                mock.patch.object(writer.kaeasy, "learn_notes") as learn:
            story = writer.write({"id": 1, "category": "general"}, ["ხიდი გაიხსნა."], run_checks=lambda s, a, c: [])
        return story, free_edit, word_check, final_edit, learn

    def test_the_editor_is_the_last_hand_and_the_free_edit_never_runs(self):
        notes = [{"wrong": "ა", "right": "ბ", "why": ""}]
        story, free_edit, word_check, final_edit, learn = self.write(
            {"TT_PROOFREAD": "1", "TT_FINAL_EDITOR": "1"},
            final=lambda *a, **k: (json.loads(json.dumps(self.EDITED)), notes, [], "gemini-4-neon-high"))
        self.assertEqual(story["narration"], "ახალი ხიდი გაიხსნა.")
        self.assertEqual(story["id"], 1)  # identity is still written after the edit
        free_edit.assert_not_called()
        word_check.assert_not_called()
        final_edit.assert_called_once()
        learn.assert_called_once_with(notes, "gemini-4-neon-high")

    def test_problems_the_editor_left_fail_the_job(self):
        with self.assertRaises(writer.ChecksFailed):
            self.write({"TT_PROOFREAD": "1", "TT_FINAL_EDITOR": "1"},
                       final=lambda *a, **k: (json.loads(json.dumps(self.EDITED)), [], ["E2: dropped"], "m"))

    def test_an_unavailable_editor_holds_the_story(self):
        def final(*a, **k):
            raise proofread.Unavailable("no agy answered")
        with self.assertRaises(proofread.Unavailable):
            self.write({"TT_PROOFREAD": "1", "TT_FINAL_EDITOR": "1"}, final=final)

    def test_without_the_editor_the_free_edit_runs_before_the_word_check(self):
        order = []

        def edit(*a, **k):
            order.append("free edit")

        def blocking(*a, **k):
            order.append("agy word check")
            return []
        self.write({"TT_PROOFREAD": "1", "TT_FINAL_EDITOR": "0"}, edit=edit, blocking=blocking)
        self.assertEqual(order, ["free edit", "agy word check"])


class StatUnits(unittest.TestCase):
    """N14 and N15, the two rules story 150622 broke on screen."""

    def stat(self, narration, value, label):
        return {"narration": narration, "scenes": [{"type": "stat", "at": "x", "value": value, "label": label}]}

    def test_nine_years_is_not_nine_lari(self):
        s = self.stat("ბრალდება 9 წლამდე თავისუფლების აღკვეთას ითვალისწინებს.", 9, "ლარი თაღლითურად დაუფლება")
        found = news_check.units(s)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("N14"))

    def test_a_label_naming_the_spoken_unit_passes(self):
        s = self.stat("თანხა საბაზრო ღირებულებას 690 000 ლარით აღემატებოდა.", 690000, "ლარი ზედმეტი")
        self.assertEqual(news_check.units(s), [])
        s = self.stat("ბრალდება 9 წლამდე თავისუფლების აღკვეთას ითვალისწინებს.", 9, "წლამდე თავისუფლების აღკვეთა")
        self.assertEqual(news_check.units(s), [])

    def test_a_label_without_a_unit_is_not_judged(self):
        self.assertEqual(news_check.units(self.stat("9 წლამდე.", 9, "ბრალდებული")), [])

    def test_months_are_not_years(self):
        self.assertEqual(len(news_check.units(self.stat("პატიმრობა 9 თვით.", 9, "წელი პატიმრობა"))), 1)

    def test_a_hook_may_not_repeat_its_kicker(self):
        s = {"scenes": [{"type": "hook", "kicker": "დააკავეს", "lines": ["690 000 ლარი", "დაეფარა დააკავეს"]}]}
        self.assertEqual(len(news_check.hook_repeats(s)), 1)
        s = {"scenes": [{"type": "hook", "kicker": "თაღლითობა", "lines": ["690 000 ლარს", "თაღლითურად დაეუფლა"]}]}
        self.assertEqual(news_check.hook_repeats(s), [])

    def test_both_are_news_rules(self):
        s = self.stat("ბრალდება 9 წლამდე თავისუფლების აღკვეთას ითვალისწინებს.", 9, "ლარი თაღლითურად დაუფლება")
        with mock.patch.object(news_check, "units", return_value=["N14: x"]) as units, \
                mock.patch.object(news_check, "hook_repeats", return_value=["N15: y"]) as repeats:
            found = news_check.problems(s, ["ბრალდება 9 წლამდე თავისუფლების აღკვეთას ითვალისწინებს."])
        units.assert_called_once()
        repeats.assert_called_once()
        self.assertIn("N14: x", found)
        self.assertIn("N15: y", found)


class Ordinals(unittest.TestCase):
    """From 100 up only the last element is ordinal; the old fallback read „180-ე“ as the cardinal „ას ოთხმოცი“."""

    def test_compound_ordinals(self):
        for n, words in ((180, "ას მეოთხმოცე"), (210, "ორას მეათე"), (101, "ას მეერთე"), (200, "მეორასე"),
                         (236, "ორას ოცდამეთექვსმეტე"), (1000, "მეათასე"), (2026, "ორი ათას ოცდამეექვსე")):
            self.assertEqual(normalize_ka.ordinal(n), words)

    def test_the_voice_reads_article_numbers_as_ordinals(self):
        said = normalize_ka.speech("გამოძიება 180-ე და 210-ე მუხლებით მიმდინარეობს.")
        self.assertIn("ას მეოთხმოცე და ორას მეათე მუხლებით", said)

    def test_the_port_agrees_with_kaeasy(self):
        ka = kaeasy._load("speech")
        if not ka or not hasattr(ka, "ordinal"):
            self.skipTest("kaeasy is not installed here")
        bad = [n for n in range(1, 3000) if normalize_ka.ordinal(n) != ka.ordinal(n)]
        self.assertEqual(bad, [])


class LearnNotes(unittest.TestCase):
    def test_the_editors_corrections_become_grammar_lessons_with_the_reader_named(self):
        rows = []

        class Memory:
            @staticmethod
            def learn(wrong, right, reason="", category="", agent=""):
                rows.append({"wrong": wrong, "right": right, "reason": reason, "category": category})
                return rows[-1]
        notes = [{"wrong": "დაიფარა", "right": "დაეუფლა", "why": "მნიშვნელობა", "kind": "lexical"},
                 {"wrong": "690 000 ლარი", "right": "690 000 ლარს", "why": "ბრუნვა"},  # a number is a fact
                 {"wrong": "ერთი ორი სამი ოთხი ხუთი ექვსი", "right": "x", "why": ""},  # longer than a phrase
                 {"wrong": "ბრალდებულმა", "right": "ბრალდებული", "why": "ბრუნვა"},  # an ending, out of its sentence
                 "junk", {"wrong": "ა", "right": "ა"}]
        with mock.patch.dict(os.environ, {"SHORTS_KAEASY_LEARN": "1"}), \
                mock.patch.object(kaeasy, "_load", return_value=Memory):
            kaeasy.learn_notes(notes, "gemini-4-neon-high")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["wrong"], rows[0]["right"], rows[0]["category"]), ("დაიფარა", "დაეუფლა", "lexical"))
        self.assertTrue(rows[0]["reason"].endswith("(gemini-4-neon-high)"))

    def test_learning_can_be_switched_off(self):
        with mock.patch.dict(os.environ, {"SHORTS_KAEASY_LEARN": "0"}), \
                mock.patch.object(kaeasy, "_load") as load:
            self.assertEqual(kaeasy.learn_notes([{"wrong": "ა", "right": "ბ"}]), [])


class EditorLessons(unittest.TestCase):
    """KAeasy's lessons reach the final editor (2026-12-20). Before, the editor read none and the writers' card held
    only source typos, so a correction made today could come back tomorrow."""
    ROWS = [
        {"wrong": "თანხა თაღლითურად დაეფარა", "right": "თანხას თაღლითურად დაეუფლა", "reason": "მითვისება არის „დაეუფლა“",
         "category": "lexical", "agent": "human", "ts": 10},
        {"wrong": "სლოვაკეთმაც დათანხმდა", "right": "სლოვაკეთიც დათანხმდა", "reason": "გარდაუვალი ზმნა",
         "category": "case", "agent": "teacher", "ts": 30},
        {"wrong": "მან გაეცნო", "right": "ის გაეცნო", "reason": "„გაეცნო“ სახელობითს ითხოვს (claude-sonnet-5-5-high)",
         "category": "case", "agent": "tt-shorts", "ts": 40},
        {"wrong": "შემდეგ", "right": "შედეგად", "reason": "ვიდეოს სცენარის რედაქტორის ჩასწორება", "category": "style",
         "agent": "tt-shorts", "ts": 50},                                             # learn_edit's word diff
        {"wrong": "პოლციიის", "right": "პოლიციის", "reason": "ბეჭდვითი", "category": "lexical",
         "agent": "corpus-review", "ts": 60},                                         # a typo in a source text
        {"wrong": "დანა დაარტყა", "right": "ბრალდებულმა ... დანა დაარტყა", "reason": "x", "category": "case",
         "agent": "tt-shorts", "ts": 70},                                             # an abbreviated context edit
        {"wrong": "690 000 ლარი", "right": "690 000 ლარს", "reason": "x", "category": "case", "agent": "teacher",
         "ts": 80},                                                                   # a number is a fact
        {"wrong": "უკრაინამ გეგმავს", "right": "უკრაინა გეგმავს", "reason": "აწმყო", "category": "case",
         "agent": "corpus-review", "ts": 20},                                         # a grammar finding
        {"wrong": "ჰაიკუმ გაეცნო", "right": "ჰაიკუ გაეცნო", "reason": "ბრუნვა (claude-haiku (fallback))",
         "category": "verb", "agent": "tt-shorts", "ts": 35},
    ]

    @staticmethod
    def memory(rows):
        class Memory:
            @staticmethod
            def top(limit=20, category=None, agents=None, exclude_agents=None):
                out = [dict(r) for r in rows if (category is None or r["category"] == category)
                       and (agents is None or r["agent"] in agents)]
                return sorted(out, key=lambda r: -r["ts"])[:limit]
        return Memory

    def lessons(self, rows=None, **kw):
        with mock.patch.dict(os.environ, {"TT_EDITOR_LESSONS": "1"}), \
                mock.patch.object(kaeasy, "_load", return_value=self.memory(self.ROWS if rows is None else rows)):
            return kaeasy.editor_lessons(**kw)

    def test_the_owners_corrections_first_then_teacher_grammar_and_the_editors_own_notes(self):
        self.assertEqual(self.lessons(), [
            "- ❌ თანხა თაღლითურად დაეფარა → ✅ თანხას თაღლითურად დაეუფლა: მითვისება არის „დაეუფლა“",
            "- ❌ სლოვაკეთმაც დათანხმდა → ✅ სლოვაკეთიც დათანხმდა: გარდაუვალი ზმნა",
            "- ❌ უკრაინამ გეგმავს → ✅ უკრაინა გეგმავს: აწმყო",
            "- ❌ მან გაეცნო → ✅ ის გაეცნო: „გაეცნო“ სახელობითს ითხოვს",
            "- ❌ ჰაიკუმ გაეცნო → ✅ ჰაიკუ გაეცნო: ბრუნვა"])

    def test_the_prompt_carries_them_before_the_sources_and_tests_keep_them_off(self):
        with mock.patch.object(kaeasy, "_load", return_value=self.memory(self.ROWS)):
            off, _, _ = editor.build_prompt(story(), ARTICLES)  # tests/__init__: TT_EDITOR_LESSONS=0
            with mock.patch.dict(os.environ, {"TT_EDITOR_LESSONS": "1"}):
                on, _, _ = editor.build_prompt(story(), ARTICLES, problems=["N14: x"])
        self.assertNotIn("KNOWN MISTAKES", off)
        self.assertIn("- ❌ თანხა თაღლითურად დაეფარა → ✅ თანხას თაღლითურად დაეუფლა", on)
        self.assertLess(on.index("SCREEN:"), on.index("KNOWN MISTAKES"))
        self.assertLess(on.index("KNOWN MISTAKES"), on.index("YOUR PREVIOUS ANSWER"))
        self.assertLess(on.index("YOUR PREVIOUS ANSWER"), on.index("SOURCES:"))

    def test_bounded_the_notes_capped_and_one_line_per_form(self):
        notes = [{"wrong": f"ფორმა{chr(0x10D0 + i)} გაეცნო", "right": f"ფორმა{chr(0x10D0 + i)} გაეცნოს", "reason": "r",
                  "category": "case", "agent": "tt-shorts", "ts": 100 + i} for i in range(20)]
        dup = [{"wrong": "მან გაეცნო", "right": "ის გაეცნო", "reason": "teacher", "category": "case",
                "agent": "teacher", "ts": 1}]
        got = self.lessons(notes + dup + self.ROWS[2:3], notes_max=8)
        self.assertEqual(sum(1 for line in got if line.startswith("- ❌ ფორმა")), 8)
        self.assertEqual([line for line in got if line.startswith("- ❌ მან გაეცნო ")],
                         ["- ❌ მან გაეცნო → ✅ ის გაეცნო: teacher"])  # the teacher's line; the editor's same note is not repeated
        self.assertLessEqual(sum(len(line) + 1 for line in self.lessons(notes, max_chars=200)), 200)
        self.assertEqual(len(self.lessons(notes, limit=3)), 3)

    def test_off_and_a_broken_memory_give_no_lessons_not_a_held_story(self):
        with mock.patch.dict(os.environ, {"TT_EDITOR_LESSONS": "0"}), \
                mock.patch.object(kaeasy, "_load") as load:
            self.assertEqual(kaeasy.editor_lessons(), [])
            load.assert_not_called()

        class Broken:
            @staticmethod
            def top(*a, **k):
                raise OSError("disk")
        self.assertEqual(self.lessons([], ), [])
        with mock.patch.dict(os.environ, {"TT_EDITOR_LESSONS": "1"}), \
                mock.patch.object(kaeasy, "_load", return_value=Broken):
            self.assertEqual(kaeasy.editor_lessons(), [])
            prompt, _, _ = editor.build_prompt(story(), ARTICLES)
        self.assertNotIn("KNOWN MISTAKES", prompt)


if __name__ == "__main__":
    unittest.main()
