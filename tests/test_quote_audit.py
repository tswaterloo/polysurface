import copy
import json
import unittest

from polysurface.quote_audit import ARCHIVE, audit_brackets, summary


class TestQuoteAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bundle = json.loads(ARCHIVE.read_text())
        tickers = {"KXBTC-26NOV1817-B64625", "KXBTCD-26NOV1817-T64499.99", "KXBTCD-26NOV1817-T64749.99"}
        cls.markets = {m["ticker"]: m for e in bundle["kalshi"]["events"]
                       for m in e.get("markets", []) if m["ticker"] in tickers}

    def rows(self, markets):
        return audit_brackets({"kalshi": {"events": [{"markets": list(markets.values())}]}})

    def test_displayed_size_and_per_leg_rounding(self):
        rows = self.rows(self.markets)
        self.assertEqual(len(rows), 4)
        for row in rows:
            if row["direction"] == "buy lower":
                self.assertIsNone(row["quote"])  # Only 0.10 contracts bid on the bracket.
            else:
                expected = -0.06 if row["size"] == 1 else -4.87
                self.assertEqual(row["quote"]["net_usd"], expected)

    def test_detects_profitable_quote_and_rejects_different_settlement(self):
        markets = copy.deepcopy(self.markets)
        lower = markets["KXBTCD-26NOV1817-T64499.99"]
        lower.update(yes_bid_dollars="0.80", yes_ask_dollars="0.81")
        self.assertEqual([s["positive_after_fees"] for s in summary(self.rows(markets))], [1, 1])
        lower["close_time"] = "2026-11-19T22:00:00Z"
        self.assertEqual(self.rows(markets), [])

    def test_rejects_different_oracle_and_rounding(self):
        for key, value in (("rules_secondary", "Different averaging period."),
                           ("custom_strike", {"round_digits": "1"})):
            markets = copy.deepcopy(self.markets)
            markets["KXBTC-26NOV1817-B64625"][key] = value
            self.assertEqual(self.rows(markets), [])


if __name__ == "__main__":
    unittest.main()
