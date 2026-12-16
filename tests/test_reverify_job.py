"""ops.reverify: the wiktionary reader is weak evidence and never raises."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ops import reverify  # noqa: E402


class Wiktionary(unittest.TestCase):
    def test_a_page_that_exists_is_listed(self):
        got = reverify.wiktionary("წიგნი", fetch=lambda q: {"query": {"pages": [{"title": "წიგნი", "revisions": []}]}})
        self.assertEqual(got, {"listed": True, "source": "ka.wiktionary"})

    def test_a_missing_page_or_a_page_that_calls_it_wrong_is_no_evidence(self):
        self.assertIsNone(reverify.wiktionary("x", fetch=lambda q: {"query": {"pages": [{"missing": True}]}}))
        wrong = {"query": {"pages": [{"revisions": [{"slots": {"main": {"content": "არასწორი ფორმა"}}}]}]}}
        self.assertIsNone(reverify.wiktionary("x", fetch=lambda q: wrong))

    def test_an_unreachable_dictionary_is_no_evidence(self):
        def boom(q):
            raise OSError("down")
        self.assertIsNone(reverify.wiktionary("x", fetch=boom))


if __name__ == "__main__":
    unittest.main()
