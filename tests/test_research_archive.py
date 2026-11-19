import gzip
import json
import unittest
from decimal import Decimal as D

from polysurface.interval_book import settlement_books
from polysurface.quote_audit import ARCHIVE, _fee, audit_brackets
from polysurface.research import FOLLOWUP, check_resolutions, replay


class TestResearchArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = json.loads(ARCHIVE.read_text())
        with gzip.open(FOLLOWUP, "rt") as stream:
            cls.later = json.load(stream)
        cls.study = replay()

    def test_reconstruct_all_state_prices_and_match_quoted_bounds(self):
        second = {"kalshi": {"events": [e for page in self.later["quote_pages"] for e in page["body"]["events"]]}}
        for obs, bundle in zip(self.study["observations"], [self.first, second]):
            books = sorted(settlement_books(bundle).items())
            self.assertEqual(len(books), len(obs["books"]))
            for (_, markets), report in zip(books, obs["books"]):
                for cert in report["certificates"]:
                    self.assertTrue(cert["coherent"])
                    n = cert["contracts_per_leg"]
                    masses = [(D(m["from_inclusive"]), D(m["to_exclusive"]), D(str(m["mass_usd"])))
                              for m in cert["state_prices"]]
                    self.assertEqual(sum(m for _, _, m in masses), n)
                    self.assertTrue(all(m >= 0 for _, _, m in masses))
                    for market, (lo, hi) in markets:
                        for side in ("bid", "ask"):
                            p = D(market["yes_"+side+"_dollars"])
                            if not 0 < p < 1 or D(market["yes_"+side+"_size_fp"]) < n:
                                continue
                            fair = sum(m for left, right, m in masses if lo <= left and right <= hi)
                            f = _fee(n, p) if cert["fees_included"] else D(0)
                            if side == "ask":
                                self.assertLessEqual(fair, n*p+f)
                            else:
                                self.assertGreaterEqual(fair, n*p-f)

    def test_official_outcomes_and_counterexample(self):
        results = self.study["resolutions"]
        self.assertEqual(sorted(results["checked"].values()), [78, 186])
        self.assertEqual(results["mismatches"], [])
        self.assertEqual(results["case_fix"], "62240.20")
        # Corrupt only a later result. The checker must detect the failed identity.
        pages = json.loads(json.dumps(self.later["resolution_pages"]))
        for p in pages:
            for m in p["body"]["event"]["markets"]:
                if m["ticker"] == "KXBTC-26NOV1817-B64625":
                    m["result"] = "yes"
        corrupted = check_resolutions(settlement_books(self.first), audit_brackets(self.first), pages)
        self.assertEqual(len(corrupted["mismatches"]), 1)

    def test_counterfactual_offer_crosses_at_two_cents_for_100(self):
        def offer(price, size):
            return next(c for c in self.study["offer_scenarios"]
                        if c["ask_cents"] == price and c["contracts_per_leg"] == size)
        self.assertEqual(offer(2, 100)["guaranteed_cash_usd"], .45)
        self.assertEqual(offer(2, 100)["best_case_usd"], .45)
        self.assertTrue(offer(3, 100)["coherent"])
        self.assertTrue(offer(1, 1)["coherent"])

    def test_archive_window_and_quote_coverage(self):
        for p in self.later["resolution_pages"]:
            for m in p["body"]["event"]["markets"]:
                self.assertLess(self.first["fetched_at_utc"], m["close_time"])
                self.assertLess(m["close_time"], p["requested"])
        first, later = self.study["observations"]
        self.assertEqual([o["summary"][1]["within_displayed_size"] for o in (first,later)], [91,81])
        self.assertEqual(later["summary"][1]["matched_directions"], 252)
        comparable = [o["midpoints"][1] for o in (first, later)]
        self.assertEqual([c["at_mid"] for c in comparable], [9, 26])
        self.assertEqual([c["comparable"] for c in comparable], [65, 69])
        self.assertTrue(all(c["at_touch"] == c["after_fees"] == 0 for c in comparable))
