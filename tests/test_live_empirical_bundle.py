"""Offline verification tests for captured live Deribit x Kalshi x Polymarket mainnet bundle."""

import unittest

from polysurface.live_market_study import (
    REAL_LIVE_BUNDLE_PATH,
    analyze_real_live_bundle,
    kalshi_taker_fee_usd,
)


class TestLiveEmpiricalBundle(unittest.TestCase):
    def test_kalshi_quadratic_taker_fee_formula(self) -> None:
        # At P=0.50, 1 contract: ceil(0.07 * 1 * 0.25 * 100) / 100 = ceil(1.75)/100 = $0.02
        self.assertAlmostEqual(kalshi_taker_fee_usd(1, 0.50), 0.02, places=6)
        # At P=0.50, 100 contracts: ceil(175.0)/100 = $1.75
        self.assertAlmostEqual(kalshi_taker_fee_usd(100, 0.50), 1.75, places=6)
        # At P=0.10, 100 contracts: ceil(0.07 * 100 * 0.09 * 100)/100 = ceil(63.0)/100 = $0.63
        self.assertAlmostEqual(kalshi_taker_fee_usd(100, 0.10), 0.63, places=6)

    def test_live_mainnet_bundle_calibration_and_polytope(self) -> None:
        self.assertTrue(REAL_LIVE_BUNDLE_PATH.exists(), "Captured real_live_bundle.json must exist")
        res = analyze_real_live_bundle(REAL_LIVE_BUNDLE_PATH)
        self.assertTrue(res["available"])

        # Live Deribit SVI slices must be strictly arbitrage-free (Durrleman g >= 0)
        slices = res["deribit"]["calibrated_slices"]
        self.assertGreaterEqual(len(slices), 4)
        for sl in slices:
            self.assertGreaterEqual(sl["min_durrleman_g"], 0.0)
            self.assertGreater(sl["atm_iv"], 0.10)
            self.assertLess(sl["b"] * (1.0 + abs(sl["rho"])), 2.0)

        # Live Kalshi BTC matches & joint polytope
        self.assertGreaterEqual(len(res["cross_venue_btc_matches"]), 10)
        k_poly = res["kalshi_btc_polytope"]
        self.assertTrue(k_poly["available"])
        self.assertGreaterEqual(k_poly["num_contracts"], 15)

        # Live Polymarket Fed partition & 721h hourly tape correlation
        p_poly = res["polymarket_fed_polytope"]
        self.assertTrue(p_poly["available"])
        self.assertGreater(p_poly["sum_bids"], 0.99)
        tape = res["hourly_tape_study"]
        self.assertTrue(tape["available"])
        self.assertGreaterEqual(tape["btc_perp_hours"], 700)


if __name__ == "__main__":
    unittest.main()
