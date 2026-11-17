"""Mathematical invariant tests for SVI calibration & Breeden-Litzenberger digital pricing."""

import unittest
import numpy as np

from polysurface.data_connector import load_empirical_options_slices
from polysurface.native import svi_evaluate_grid_native
from polysurface.svi_surface import calibrate_svi_surface, price_event_contracts_from_svi


class TestSviDensityInvariants(unittest.TestCase):
    def test_durrleman_and_calendar_no_arbitrage(self) -> None:
        slices = load_empirical_options_slices()
        fits = calibrate_svi_surface(slices)
        self.assertEqual(len(fits), len(slices))

        k_grid = np.linspace(-1.0, 1.0, 201)
        w_prev = None
        for fit in fits:
            strikes = fit.forward * np.exp(k_grid)
            ev = svi_evaluate_grid_native(
                fit.a, fit.b, fit.rho, fit.m, fit.sigma, fit.T, fit.forward, strikes, 1.0
            )
            self.assertGreaterEqual(float(np.min(ev["durrleman_g"])), 0.0)
            self.assertGreater(float(np.min(ev["total_variance"])), 0.0)
            self.assertLess(fit.b * (1.0 + abs(fit.rho)), 2.0)
            self.assertLess(fit.rmse_iv_bps, 40.0)
            if w_prev is not None:
                self.assertTrue(np.all(ev["total_variance"] >= w_prev - 1e-6))
            w_prev = ev["total_variance"]

    def test_breeden_litzenberger_finite_diff_parity_and_moments(self) -> None:
        a, b, rho, m, sigma, T = 0.022, 0.11, -0.32, 0.01, 0.24, 30.0 / 365.0
        fwd = 92000.0
        strikes = np.linspace(25000.0, 220000.0, 4001)
        ev = svi_evaluate_grid_native(a, b, rho, m, sigma, T, fwd, strikes, discount_factor=1.0)

        # 1. Exact density parity against 2nd finite difference d2C / dK2
        dK = strikes[1] - strikes[0]
        c = ev["call_price"]
        d2c_dk2 = (c[2:] - 2.0 * c[1:-1] + c[:-2]) / (dK * dK)
        dens_mid = ev["bl_density"][1:-1]
        max_rel_err = float(np.max(np.abs(d2c_dk2 - dens_mid)) / np.max(dens_mid))
        self.assertLess(max_rel_err, 5e-5)

        # 2. Exact digital survival parity against -dC / dK
        dc_dk_neg = -(c[2:] - c[:-2]) / (2.0 * dK)
        surv_mid = ev["bl_survival_prob"][1:-1]
        self.assertLess(float(np.max(np.abs(dc_dk_neg - surv_mid))), 5e-5)

        # 3. Probability density integrates to 1.0 and recovers forward martingale mean E^Q[S_T] == F_T
        wide_strikes = np.geomspace(5000.0, 600000.0, 6001)
        ev_wide = svi_evaluate_grid_native(a, b, rho, m, sigma, T, fwd, wide_strikes, discount_factor=1.0)
        total_prob = float(np.trapezoid(ev_wide["bl_density"], wide_strikes))
        mean_q = float(np.trapezoid(wide_strikes * ev_wide["bl_density"], wide_strikes))
        self.assertAlmostEqual(total_prob, 1.0, delta=5e-4)
        self.assertLess(abs(mean_q - fwd) / fwd, 1e-3)

    def test_digital_skew_correction_sign_physics(self) -> None:
        """At ATM (d2 approx 0), negative skew slope dw/dk < 0 increases digital call survival above Phi(d2)."""
        fwd = 90000.0
        k_atm = np.array([fwd], dtype=np.float64)
        ev_neg = svi_evaluate_grid_native(0.02, 0.12, -0.45, 0.0, 0.22, 30 / 365.0, fwd, k_atm, 1.0)
        ev_pos = svi_evaluate_grid_native(0.02, 0.12, +0.45, 0.0, 0.22, 30 / 365.0, fwd, k_atm, 1.0)
        self.assertGreater(float(ev_neg["skew_correction"][0]), 0.0)
        self.assertLess(float(ev_pos["skew_correction"][0]), 0.0)

        # Also check empirical pricing breakdown output
        slices = load_empirical_options_slices()
        fit30 = calibrate_svi_surface(slices)[1]
        s30 = slices[1]
        rows = price_event_contracts_from_svi(fit30, s30["strikes"], s30["pm_bids"], s30["pm_asks"])
        self.assertEqual(len(rows), len(s30["strikes"]))


if __name__ == "__main__":
    unittest.main()
