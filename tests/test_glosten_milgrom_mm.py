"""Invariant unit tests for Glosten-Milgrom Bayesian Adverse Selection & Queue-Reactive MM."""

import unittest
import numpy as np

from polysurface.market_maker import GlostenMilgromState, run_mm_comparison_c_l3


class TestGlostenMilgromMM(unittest.TestCase):
    def test_bayesian_posterior_martingale_property(self) -> None:
        """Exact Bayes posterior must satisfy E[pi_{t+1} | F_t] == pi_t for any prior/alpha/psi."""
        for pi0 in [0.15, 0.50, 0.82]:
            for alpha in [0.10, 0.35, 0.65]:
                psi = 0.85
                p_buy = pi0 * (alpha * psi + 0.5 * (1.0 - alpha)) + (1.0 - pi0) * (
                    alpha * (1.0 - psi) + 0.5 * (1.0 - alpha)
                )
                s_buy = GlostenMilgromState(pi=pi0, alpha_hat=alpha, psi=psi, inventory=0, signed_flows=None)
                s_sell = GlostenMilgromState(pi=pi0, alpha_hat=alpha, psi=psi, inventory=0, signed_flows=None)
                pi_b = s_buy.step_bayes(True)
                pi_s = s_sell.step_bayes(False)
                expected_pi = p_buy * pi_b + (1.0 - p_buy) * pi_s
                self.assertAlmostEqual(expected_pi, pi0, places=9)

    def test_spread_monotonicity_and_inventory_skew(self) -> None:
        s_low = GlostenMilgromState(pi=0.50, alpha_hat=0.10, psi=0.85, inventory=0)
        s_high = GlostenMilgromState(pi=0.50, alpha_hat=0.55, psi=0.85, inventory=0)
        b_lo, a_lo, _ = s_low.regret_free_quotes()
        b_hi, a_hi, _ = s_high.regret_free_quotes()
        self.assertGreater(a_hi - b_hi, a_lo - b_lo)

        # Positive long inventory shifts both bid and ask downward
        s_flat = GlostenMilgromState(pi=0.50, alpha_hat=0.25, psi=0.85, inventory=0)
        s_long = GlostenMilgromState(pi=0.50, alpha_hat=0.25, psi=0.85, inventory=80)
        bf, af, _ = s_flat.regret_free_quotes()
        bl, al, _ = s_long.regret_free_quotes()
        self.assertLess(bl, bf)
        self.assertLess(al, af)

    def test_inventory_limit_under_toxic_flow(self) -> None:
        for outcome in (0, 1):
            for seed in (5000, 5017, 5034):
                modes = run_mm_comparison_c_l3(
                    num_events=900, seed=seed, true_outcome=outcome,
                    alpha_true=0.32, psi_precision=0.88, max_inventory=25,
                    hedge_threshold=18, svi_signal_edge=0.0,
                )
                for session in modes.values():
                    self.assertLessEqual(session["max_abs_inventory"], 25)
                    self.assertTrue(np.isfinite(session["pnl_path"]).all())


if __name__ == "__main__":
    unittest.main()
