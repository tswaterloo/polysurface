from decimal import Decimal as D
import unittest

from polysurface.interval_book import LEFT, RIGHT, certify, implied_bracket


def ticket(name, lo, hi, bid, ask, depth=100):
    market = {"ticker": name, "yes_bid_dollars": str(bid), "yes_ask_dollars": str(ask),
              "yes_bid_size_fp": str(depth), "yes_ask_size_fp": str(depth)}
    return market, (lo, hi)


class TestIntervalBook(unittest.TestCase):
    def test_identifies_statewise_positive_portfolio_and_fee_boundary(self):
        book = [ticket("lower", D(10), RIGHT, ".62", ".63"),
                ticket("upper", D(20), RIGHT, ".43", ".44"),
                ticket("middle", D(10), D(20), ".15", ".16")]
        gross = certify(book, 1, False)
        self.assertFalse(gross["coherent"])
        # Independently walk the reported quote legs in every terminal state.
        for fixing in (9, 10, 19, 20, 50):
            pnl = D(0)
            for leg in gross["cycle"]:
                side, name = leg["leg"].split()
                _, (lo, hi) = next(entry for entry in book if entry[0]["ticker"] == name)
                pnl += (1 if side == "ask" else -1) * int(lo <= fixing < hi) - D(str(leg["cost_usd"]))
            self.assertEqual(pnl, D(".02"))
        self.assertEqual(gross["guaranteed_cash_usd"], .02)
        self.assertTrue(certify(book, 1)["coherent"])

    def test_missing_depth_cannot_create_a_cycle(self):
        book = [ticket("a", LEFT, D(5), ".80", ".81"),
                ticket("b", D(5), RIGHT, ".40", ".41", depth="0.99")]
        result = certify(book, 1, False)
        self.assertTrue(result["coherent"])
        self.assertEqual(result["quoted_sides"], 2)

    def test_held_out_bounds_use_only_other_tickets_and_pay_fees(self):
        book = [ticket("lo", D(10), RIGHT, ".61", ".62"),
                ticket("hi", D(20), RIGHT, ".54", ".55"),
                ticket("br", D(10), D(20), ".90", ".95")]
        bounds = implied_bracket(book, "br", 100)
        self.assertEqual(bounds["bid_equivalent"], .0259)
        self.assertEqual(bounds["ask_equivalent"], .1139)
        self.assertNotIn("br", [leg["leg"].split()[-1] for leg in bounds["upper_path"]])
