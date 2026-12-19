"""The writer holds a story when no agy proofread it (audit 2026-12-15, P0-1), end to end through engine.write_story.

Every sender and model is mocked (`writer._call`), and `proofread.blocking` is the only thing switched on."""
import os
import unittest
from unittest import mock

from tests import test_concept
from tt_shorts import proofread, queue, writer


class ProofreadHoldsTheWriter(unittest.TestCase):
    _h = test_concept.WriteStory  # borrowed, not subclassed: a subclass would re-run all of its tests
    setUp, tearDown, write, ideas = _h.setUp, _h.tearDown, _h.write, _h.ideas

    def test_an_unavailable_proofread_raises_and_nothing_is_written(self):
        with mock.patch.dict(os.environ, {"TT_PROOFREAD": "1"}), \
                mock.patch.object(proofread, "blocking", side_effect=proofread.Unavailable("no agy answered")):
            with self.assertRaises(proofread.Unavailable):
                self.write([self.ideas(), self.draft, self.draft])

    def test_the_held_story_is_a_transient_queue_failure_not_a_content_failure(self):
        self.assertEqual(queue.classify(proofread.Unavailable("no agy answered")), "transient")

    def test_the_writer_calls_the_proofread_without_its_own_model_id(self):
        seen = {}

        def blocking(story, model=None):
            seen["model"] = model
            return []
        with mock.patch.dict(os.environ, {"TT_PROOFREAD": "1"}), mock.patch.object(proofread, "blocking", blocking):
            result, _ = self.write([self.ideas(), self.draft, self.draft])
        self.assertEqual(result["problems"], [])
        self.assertIsNone(seen["model"])

    def test_an_agy_finding_still_fails_the_checks(self):
        found = [{"span": "მოქცევარი", "problem": "არ არსებობს", "fix": "მამაკაცი"}]
        # The free-model edit runs BEFORE the word check since 2026-12-19 (story 150622: it used to run after it, so
        # the published text was one agy never read), so it takes one answer before the repair takes the next.
        with mock.patch.dict(os.environ, {"TT_PROOFREAD": "1"}), mock.patch.object(proofread, "blocking", return_value=found):
            with self.assertRaisesRegex(writer.ChecksFailed, "proofread: „მოქცევარი“"):
                self.write([self.ideas(), self.draft, self.draft, self.draft])


if __name__ == "__main__":
    unittest.main()
