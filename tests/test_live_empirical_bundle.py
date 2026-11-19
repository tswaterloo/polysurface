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
        self.assertGreaterEqual(len(slices), 5)
        for sl in slices:
            self.assertGreaterEqual(sl["min_durrleman_g"], 0.0)
            self.assertGreater(sl["atm_iv"], 0.10)
            self.assertLess(sl["b"] * (1.0 + abs(sl["rho"])), 2.0)

        # Diurnal UTC hourly variance weights average to 1.0 and capture NYSE open surge > 2.0x
        dc = res["diurnal_variance_clock"]
        self.assertTrue(dc["available"])
        self.assertEqual(len(dc["hourly_weights"]), 24)
        self.assertAlmostEqual(sum(dc["hourly_weights"]) / 24.0, 1.0, places=3)
        self.assertGreater(dc["peak_weight"], 2.0)

        # Phantom Arb Autopsy & Executable Deribit Call Spread Bounds
        matches = res["cross_venue_btc_matches"]
        self.assertGreaterEqual(len(matches), 10)
        if not all(sl["optimizer_converged"] for sl in slices):
            self.assertTrue(all(r["signal"] == "FIT_UNCONFIRMED" for r in matches))
        for row in matches:
            if row["exec_cs_bid"] is not None:
                self.assertLessEqual(row["exec_cs_bid"], row["exec_cs_ask"])
        self.assertEqual(res["phantom_arb_autopsy"]["headline_contract"]["clock_gap_hours"], 10)

        # Exotics SLV 7-barrier fit & LOOCV beats Flat ATM, plus 7x17 Stopping-Time Polytope
        slv = res["polymarket_barrier_surface"]
        self.assertTrue(slv["available"])
        self.assertGreaterEqual(slv["lambda_slv"], 0.35)
        self.assertLessEqual(slv["lambda_slv"], 0.85)
        self.assertLess(slv["loocv_rmse_bps"], slv["flat_rmse_bps"])
        stp = slv["stopping_time_polytope"]
        self.assertTrue(stp["available"])
        self.assertEqual(stp["num_contracts"], 7)
        self.assertEqual(stp["num_valid_states"], 17)
        self.assertLess(stp["l2_violation"], 1e-6)

        # Kalshi 50-bracket minimum-tick overround decomposition
        ko = res["kalshi_bracket_overround"]
        self.assertTrue(ko["available"])
        self.assertEqual(ko["total_brackets"], 50)
        self.assertGreater(ko["sum_asks"], 1.30)
        self.assertLess(ko["tail_retail_taker_ev_pct"], -50.0)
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
