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
        b_hi, a_hi, _ = s_high.step_spreads if hasattr(s_high, "step_spreads") else s_high.regret_free_quotes()
        self.assertGreater(a_hi - b_hi, a_lo - b_lo)

        # Positive long inventory shifts both bid and ask downward
        s_flat = GlostenMilgromState(pi=0.50, alpha_hat=0.25, psi=0.85, inventory=0)
        s_long = GlostenMilgromState(pi=0.50, alpha_hat=0.25, psi=0.85, inventory=80)
        bf, af, _ = s_flat.regret_free_quotes()
        bl, al, _ = s_long.regret_free_quotes()
        self.assertLess(bl, bf)
        self.assertLess(al, af)

    def test_c_l3_mm_outperforms_naive_mid_under_toxic_flow(self) -> None:
        # Average over 12 catalyst seeds to verify structural adverse-selection edge
        pnl_gm, pnl_naive = [], []
        inv_gm, inv_naive = [], []
        cancels_gm = []
        for s in range(12):
            res = run_mm_comparison_c_l3(
                num_events=900,
                seed=5000 + s * 17,
                true_prob_init=0.55,
                true_outcome=1 if (s % 2 == 0) else 0,
                alpha_true=0.32,
                psi_precision=0.88,
                svi_signal_edge=0.03 if (s % 2 == 0) else -0.03,
            )
            pnl_gm.append(float(res["gm_vpin_qr_svi"]["total_pnl"]))
            pnl_naive.append(float(res["naive_mid"]["total_pnl"]))
            inv_gm.append(float(res["gm_vpin_qr_svi"]["max_abs_inventory"]))
            inv_naive.append(float(res["naive_mid"]["max_abs_inventory"]))
            cancels_gm.append(int(res["gm_vpin_qr_svi"]["toxic_cancels"]))

        self.assertGreater(float(np.mean(pnl_gm)), float(np.mean(pnl_naive)))
        self.assertLess(float(np.mean(inv_gm)), float(np.mean(inv_naive)))
        self.assertGreater(sum(cancels_gm), 0)


if __name__ == "__main__":
    unittest.main()
