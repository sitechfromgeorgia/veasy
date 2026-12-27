"""The price of the voice: by model, by day, and a new model is never cheaper than it is."""
import os
import unittest
from unittest import mock

from tt_shorts import costs


class Prices(unittest.TestCase):
    def setUp(self):
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GEMINI_TTS_USD")}
        p = mock.patch.dict(os.environ, clean, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def usd(self, *a, **k):
        return round(costs.tts_usd(*a, **k), 6)

    def test_the_price_doubles_on_new_years_day(self):
        self.assertEqual(self.usd(1e6, 1e6, day="2026-12-31"), 9.5)
        self.assertEqual(self.usd(1e6, 1e6, day="2027-01-01"), 19.0)

    def test_the_lite_voice_has_its_own_price_and_an_unknown_one_the_dearest(self):
        self.assertEqual(self.usd(0, 1e6, "gemini-3.8-flash-lite-tts", "2026-12-31"), 6.0)
        self.assertEqual(self.usd(0, 1e6, "gemini-3.8-flash-lite-tts", "2027-02-01"), 12.0)
        self.assertEqual(self.usd(0, 1e6, "gemini-9-tts", "2027-02-01"), 18.0)

    def test_the_ledger_takes_the_price_of_the_model_it_writes_down(self):
        with mock.patch.object(costs, "record") as wrote, mock.patch.object(costs, "tts_usd", return_value=1.0) as price:
            costs.record_tts("gemini-3.8-flash-lite-tts", {"promptTokenCount": 10, "candidatesTokenCount": 250}, 10, "text", "s")
        price.assert_called_once_with(10, 250, "gemini-3.8-flash-lite-tts")
        self.assertEqual(wrote.call_args[0][:5], ("tts", "gemini-3.8-flash-lite-tts", 10, 250, 1.0))


if __name__ == "__main__":
    unittest.main()
