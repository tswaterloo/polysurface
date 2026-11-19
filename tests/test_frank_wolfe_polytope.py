"""Mathematical invariant tests for Frank-Wolfe KL Bregman & Separating-Hyperplane Arbitrage."""

import unittest
import numpy as np

from polysurface.combinatorial_arb import (
    build_btc_fomc_lattice,
    detect_and_size_combinatorial_arb,
    solve_kl_bregman_slsqp_reference,
)
from polysurface.data_connector import load_empirical_lattice_book
from polysurface.native import fw_bidask_arb_native, fw_kl_bregman_native, size_arb_bundle_l2_native


class TestFrankWolfePolytope(unittest.TestCase):
    def test_kl_bregman_matches_slsqp_and_satisfies_frechet_bounds(self) -> None:
        lattice = build_btc_fomc_lattice()
        book = load_empirical_lattice_book()
        q_mid = 0.5 * (book["bid_prices"][:, 0] + book["ask_prices"][:, 0])

        fw = fw_kl_bregman_native(
            lattice.A, q_mid, max_iters=500, tol_gap=1e-9, use_away_step=True, record_history=True
        )
        slsqp = solve_kl_bregman_slsqp_reference(lattice.A, q_mid)

        self.assertLess(abs(float(fw["kl_divergence"]) - float(slsqp["kl_divergence"])), 1e-6)
        self.assertLess(float(fw["dual_gap"]), 1e-6)

        mu = np.asarray(fw["mu"])
        p = np.asarray(fw["p"])
        self.assertAlmostEqual(float(np.sum(p)), 1.0, places=9)
        self.assertTrue(np.all(p >= -1e-12))

        # Partition coherence: BTC brackets sum == 1.0, FOMC outcomes sum == 1.0
        self.assertAlmostEqual(float(np.sum(mu[:8])), 1.0, places=9)
        self.assertAlmostEqual(float(np.sum(mu[13:17])), 1.0, places=9)

        # Monotone cumulative BTC thresholds (rows 8..12)
        self.assertTrue(np.all(np.diff(mu[8:13]) <= 1e-10))

        # Fréchet-Hoeffding bounds on contract 19: P(BTC >= 100k AND Cut)
        p_btc100 = float(mu[10])
        p_cut = float(mu[17])
        p_joint = float(mu[19])
        self.assertGreaterEqual(p_joint, max(0.0, p_btc100 + p_cut - 1.0) - 1e-10)
        self.assertLessEqual(p_joint, min(p_btc100, p_cut) + 1e-10)

    def test_separating_hyperplane_strictly_positive_all_states_arb(self) -> None:
        lattice = build_btc_fomc_lattice()
        book = load_empirical_lattice_book()

        # Empirical book contains cross-market dislocations -> bid-ask FW finds guaranteed arb
        ba = fw_bidask_arb_native(lattice.A, book["bid_prices"][:, 0], book["ask_prices"][:, 0])
        self.assertTrue(ba["arb_found"])
        payouts = np.asarray(ba["state_payout"])
        self.assertEqual(len(payouts), 32)
        self.assertGreater(float(np.min(payouts)), 0.0)

        # Coherent no-arb mid + spread book must return arb_found == False
        p_coh = np.full(32, 1.0 / 32.0)
        mu_coh = lattice.A @ p_coh
        ba_clean = fw_bidask_arb_native(lattice.A, np.clip(mu_coh - 0.01, 0.005, 0.995), np.clip(mu_coh + 0.01, 0.005, 0.995))
        self.assertFalse(ba_clean["arb_found"])

    def test_complete_bundle_limited_by_shallowest_leg(self) -> None:
        sides = np.array([[0.35], [0.50]])
        depth = np.array([[20.0], [4.0]])
        args = (np.ones(2), 1.0, sides, depth, sides, depth)
        fit = size_arb_bundle_l2_native(*args, min_lot=1, max_lot=100, legging_lambda=0)
        self.assertEqual(fit["optimal_lot"], 4)
        too_large = size_arb_bundle_l2_native(*args, min_lot=5, max_lot=100)
        self.assertEqual(too_large["optimal_lot"], 0)
        self.assertEqual(too_large["optimal_net_ev"], 0)

    def test_l2_depth_and_legging_sizer_concavity(self) -> None:
        lattice = build_btc_fomc_lattice()
        book = load_empirical_lattice_book()
        res = detect_and_size_combinatorial_arb(
            lattice,
            book["bid_prices"],
            book["bid_sizes"],
            book["ask_prices"],
            book["ask_sizes"],
        )
        net_ev = np.asarray(res["sizer"]["net_ev"])
        opt_lot = float(res["sizer"]["optimal_lot"])
        self.assertGreater(opt_lot, 20.0)
        self.assertLess(opt_lot, 2500.0)
        # Net EV at saturation (2500 lots) must be strictly worse than optimal peak EV
        self.assertGreater(float(res["sizer"]["optimal_net_ev"]), float(net_ev[-1]))


if __name__ == "__main__":
    unittest.main()
