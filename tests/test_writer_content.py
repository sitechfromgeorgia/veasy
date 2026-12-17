"""The writer's recurring content failures, settled in code (VL lane, 2026-12-17).

Measured 2026-12-14..17 over 25 stories that failed their checks: every one spent all five passes (the first and four
repairs) and none was saved by the 2nd..4th repair; the three that were saved needed exactly one. The causes that came
back on every pass were not the model's judgement but things code can settle:
  - a story whose JSON was malformed came back as the first object inside it (its "say" lexicon): no narration, no
    scenes, "story: the first scene must be a hook" with no repair (5 stories);
  - a stat's style 'flap' in the crime family (4 passes in a row; the brush's own rule says never);
  - a story N5 would refuse after reading the articles: 5 model calls before the same refusal."""
import json
import os
import tempfile
import unittest
from unittest import mock

from tt_shorts import engine, normalise, writer

SAY = {"VASP": "ვასპი", "Shelbit": "შელბიტი", "IRGC": "აი არ ჯი სი"}
STORY = {"narration": "ხიდი გაიხსნა.", "scenes": [{"type": "hook", "at": "ხიდი", "lines": ["ხიდი"]}], "say": SAY}


class ObjectOfTheAnswer(unittest.TestCase):
    def test_malformed_story_json_is_not_mistaken_for_the_say_map_inside_it(self):
        # an unescaped quote breaks the outer object; the inner "say" object still parses on its own
        broken = '{"narration": "ის თქვა "გამარჯობა" და წავიდა", "scenes": [], "say": {"VASP": "ვასპი"}}'
        with self.assertRaises(ValueError):
            writer._story(broken)
        self.assertEqual(writer._object(broken), {"VASP": "ვასპი"})  # the old behaviour, still there without `keys`

    def test_a_good_story_after_prose_and_fences_is_found(self):
        answer = "აი შედეგი:\n```json\n" + json.dumps(STORY, ensure_ascii=False) + "\n```"
        self.assertEqual(writer._story(answer)["narration"], "ხიდი გაიხსნა.")

    def test_a_story_without_a_scenes_list_is_refused(self):
        with self.assertRaises(ValueError):
            writer._story('{"narration": "x", "scenes": "none"}')
        with self.assertRaises(ValueError):
            writer._story("no json here")

    def test_an_empty_story_is_a_problem_the_repair_loop_sees(self):
        self.assertEqual(len(writer._empty_problems({"narration": "", "scenes": []})), 1)
        self.assertEqual(len(writer._empty_problems({"narration": "ტექსტი", "scenes": []})), 1)
        self.assertEqual(writer._empty_problems(STORY), [])

    def test_a_broken_repair_answer_is_asked_once_more_before_the_job_fails(self):
        """The first pass already had a strict retry; the repair passes now have it too."""
        broken, good = '{"narration": "ის თქვა "x" და", "scenes": []}', json.dumps(STORY, ensure_ascii=False)
        calls = []

        def call(prompt, model, *a, **k):
            calls.append(prompt)
            return answers[min(len(calls), len(answers)) - 1]
        # first pass: one broken answer, one strict retry that works; then the checks (stubbed) fail once, the
        # repair answer is broken, its strict retry works
        answers = [broken, good, broken, good]
        checks = iter([["K1: something"], []])
        with mock.patch.object(writer, "_call", call), mock.patch.object(writer, "_edit", return_value=None), \
                mock.patch.dict(os.environ, {"TT_PROOFREAD": "0"}):
            story = writer.write({"id": 1, "category": "general"}, ["ხიდი გაიხსნა."], run_checks=lambda s, a, c: next(checks))
        strict = "დააბრუნე მხოლოდ JSON ობიექტი, ყოველგვარი ტექსტის გარეშე."
        self.assertTrue(calls[1].endswith(strict))  # the first pass's strict ask
        self.assertIn("წინა პასუხი უარყოფილია", calls[2])  # the repair
        self.assertTrue(calls[3].endswith(strict))  # and the repair's strict ask
        self.assertEqual(story["id"], 1)


class StillHint(unittest.TestCase):
    def test_a_repair_for_motion_still_says_to_add_scenes_with_the_numbers(self):
        hint = writer._still_hint(["N2: number 4 is not in any source article",
                                   "motion still: scene 1 (draw): nothing changes for 7.2 s after it settles (at most 5 s)",
                                   "motion still: scene 2 (pair): nothing changes for 12.1 s after it settles"])
        self.assertIn("12 სიტყვა", hint)
        self.assertIn("დაზიანებული სცენებია: 2", hint)
        self.assertTrue(hint.endswith("\n"))

    def test_other_problems_get_no_hint(self):
        self.assertEqual(writer._still_hint(["K14: scene 3", "N2: number 4"]), "")
        self.assertEqual(writer._still_hint([]), "")

    def test_the_repair_prompt_carries_it(self):
        good = json.dumps(STORY, ensure_ascii=False)
        calls = []

        def call(prompt, model, *a, **k):
            calls.append(prompt)
            return good
        checks = iter([["motion still: scene 1 (draw): nothing changes for 7.2 s after it settles (at most 5 s)"], []])
        with mock.patch.object(writer, "_call", call), mock.patch.object(writer, "_edit", return_value=None), \
                mock.patch.dict(os.environ, {"TT_PROOFREAD": "0"}):
            writer.write({"id": 1, "category": "general"}, ["ხიდი გაიხსნა."], run_checks=lambda s, a, c: next(checks))
        self.assertIn("მოძრაობის წესი", calls[1])
        self.assertNotIn("მოძრაობის წესი", calls[0])


class ProofreadRepair(unittest.TestCase):
    """A word the reader refused goes back to the writer once (proofread.py's design), then the reader reads again."""
    FOUND = [{"span": "ეროში", "problem": "ასეთი სიტყვა არ არსებობს", "fix": ""}]

    def run_write(self, blocking, checks=None):
        calls = []
        good = json.dumps(STORY, ensure_ascii=False)

        def call(prompt, model, *a, **k):
            calls.append(prompt)
            return good
        with mock.patch.object(writer, "_call", call), mock.patch.object(writer, "_edit", return_value=None), \
                mock.patch.object(writer.proofread, "blocking", side_effect=blocking), \
                mock.patch.dict(os.environ, {"TT_PROOFREAD": "1"}):
            try:
                story = writer.write({"id": 1, "category": "general"}, ["ხიდი გაიხსნა."],
                                     run_checks=checks or (lambda s, a, c: []))
            except writer.ChecksFailed as e:
                return None, calls, e
        return story, calls, None

    def test_a_refused_word_is_repaired_once_and_the_story_passes_when_the_reader_is_satisfied(self):
        story, calls, err = self.run_write([self.FOUND, []])
        self.assertIsNone(err)
        repairs = [c for c in calls if "წინა პასუხი უარყოფილია" in c]  # (the illustrator's drawing call is also a call)
        self.assertEqual(len(repairs), 1)  # one repair, and it names the word
        self.assertIn("„ეროში“", repairs[0])

    def test_a_word_the_reader_still_refuses_fails_the_story_after_one_repair(self):
        story, calls, err = self.run_write([self.FOUND, self.FOUND, self.FOUND])
        self.assertIsNone(story)
        self.assertIn("proofread: „ეროში“", err.problems[0])
        self.assertEqual(len([c for c in calls if "წინა პასუხი უარყოფილია" in c]), 1)  # PROOFREAD_REPAIRS is 1

    def test_a_repair_that_breaks_a_rule_is_not_trusted(self):
        checks = iter([[], ["K14: quote"]])
        story, calls, err = self.run_write([self.FOUND], checks=lambda s, a, c: next(checks))
        self.assertIsNone(story)
        self.assertIn("proofread", err.problems[0])

    def test_an_unavailable_reader_still_holds_the_story(self):
        with self.assertRaises(writer.proofread.Unavailable):
            self.run_write(writer.proofread.Unavailable("no agy answered"))

    def test_the_repair_can_be_switched_off(self):
        with mock.patch.object(writer, "PROOFREAD_REPAIRS", 0):
            story, calls, err = self.run_write([self.FOUND])
        self.assertIsNone(story)
        self.assertEqual(len([c for c in calls if "წინა პასუხი უარყოფილია" in c]), 0)


class FamilyStyles(unittest.TestCase):
    def story(self, category, style):
        return {"category": category, "narration": "დანაშაულის სტატისტიკა გაიზარდა 12 პროცენტით ბოლო წელს.",
                "scenes": [{"type": "hook", "at": "დანაშაულის", "lines": ["დანაშაული"]},
                           {"type": "stat", "at": "გაიზარდა", "value": 12, "label": "პროცენტით", "style": style}]}

    def styles(self, category, style):
        d = normalise.Draft.of(self.story(category, style))
        normalise._fix_family_enums(d, [], {})
        return d.scenes[1].get("style")

    def test_flap_is_swapped_for_the_first_allowed_style_in_the_crime_family(self):
        self.assertEqual(self.styles("crime", "flap"), "count")

    def test_flap_is_swapped_in_politics_too(self):
        self.assertEqual(self.styles("politics", "flap"), "count")

    def test_a_style_the_family_allows_is_left_alone(self):
        self.assertEqual(self.styles("crime", "wheel"), "wheel")
        self.assertEqual(self.styles("economy", "flap"), "flap")

    def test_a_scene_with_no_style_is_left_without_one(self):
        d = normalise.Draft.of(self.story("crime", None))
        del d.scenes[1]["style"]
        normalise._fix_family_enums(d, [], {})
        self.assertNotIn("style", d.scenes[1])

    def test_the_whole_normalise_leaves_no_family_problem_behind(self):
        from tt_shorts import catalog, meta
        story = self.story("crime", "flap")
        out = normalise.normalise(story, ["დანაშაულის სტატისტიკა გაიზარდა 12 პროცენტით ბოლო წელს."], {}).story
        problems = catalog.story_problems(out, meta.family("crime"))
        self.assertFalse([p for p in problems if "family" in p], problems)


class SlotLimits(unittest.TestCase):
    """The texts inside list and object slots are clamped by code (measured: items of 41-48 characters, a pair title of
    27, a change label of 17 kept failing the repair passes by a character or two)."""

    def clamped(self, scene):
        d = normalise.Draft.of({"narration": "ტექსტი ტექსტი ტექსტი.", "scenes": [scene]})
        normalise._clamp_slots(d, [], {})
        return d.scenes[0]

    def test_steps_items_are_held_to_forty_characters_at_a_word_boundary(self):
        long = "პირველი ნაბიჯი არის რომ ყველა დოკუმენტი უნდა შემოწმდეს სრულად"
        out = self.clamped({"type": "steps", "items": [long, "მოკლე", "მეორე ნაბიჯი"]})
        self.assertLessEqual(len(out["items"][0]), 40)
        self.assertTrue(long.startswith(out["items"][0]))
        self.assertEqual(out["items"][1:], ["მოკლე", "მეორე ნაბიჯი"])

    def test_a_pair_title_and_sub_and_a_change_label_have_their_own_limits(self):
        pair = self.clamped({"type": "pair", "items": [{"title": "ა" * 12 + " " + "ბ" * 14, "sub": "x " * 30},
                                                      {"title": "მოკლე", "sub": "მოკლე"}]})
        self.assertLessEqual(len(pair["items"][0]["title"]), 24)
        self.assertLessEqual(len(pair["items"][0]["sub"]), 48)
        self.assertEqual(pair["items"][1], {"title": "მოკლე", "sub": "მოკლე"})
        change = self.clamped({"type": "change", "before": {"label": "ძველი", "value": 1},
                               "after": {"label": "ა" * 8 + " " + "ბ" * 9, "value": 2}})
        self.assertLessEqual(len(change["after"]["label"]), 16)
        self.assertEqual(change["before"], {"label": "ძველი", "value": 1})

    def test_numbers_and_texts_within_the_limit_are_untouched(self):
        scene = {"type": "compare", "unit": "ლარი", "items": [{"label": "ა" * 20, "value": 5}, {"label": "ბ", "value": 6}]}
        self.assertEqual(self.clamped(scene)["items"], scene["items"])

    def test_the_whole_normalise_leaves_no_slot_length_problem(self):
        from tt_shorts import catalog
        story = {"category": "general", "narration": "ერთი ორი სამი ოთხი ხუთი ექვსი შვიდი რვა ცხრა ათი. ერთი ორი სამი ოთხი ხუთი ექვსი.",
                 "scenes": [{"type": "hook", "at": "ერთი", "lines": ["ერთი"]},
                            {"type": "steps", "at": "ერთი ორი სამი ოთხი ხუთი ექვსი",
                             "items": ["ა" * 20 + " " + "ბ" * 22, "მეორე"]}]}
        out = normalise.normalise(story, [story["narration"]], {}).story
        self.assertFalse([p for p in catalog.story_problems(out, "general") if "characters" in p])


class SensitiveBeforeTheModel(unittest.TestCase):
    def test_a_story_n5_would_refuse_never_reaches_the_model(self):
        data = {"cluster": {"id": 1, "headline": "ამბავი", "category": "crime", "sources": ["ა"]},
                "articles": ["არასრულწლოვანი დააკავეს ქურდობის ბრალდებით."]}
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"VEASY_HOME": home}), \
                mock.patch("tt_shorts.sources.fetch", return_value=data), \
                mock.patch.object(writer, "_call", side_effect=AssertionError("the model was asked")):
            with self.assertRaises(writer.ChecksFailed) as cm:
                engine.write_story("tbilisi-today", 1, "tbilisi-today")
        self.assertIn("N5: sensitive story", cm.exception.problems[0])
        from tt_shorts import queue
        self.assertEqual(queue.classify(cm.exception), "content")


if __name__ == "__main__":
    unittest.main()
