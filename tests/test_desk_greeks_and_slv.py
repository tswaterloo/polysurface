"""Invariant unit tests for Desk Event-Vol Greeks, Pin Gamma sign flip, Skew-Vanna & Credible OOS Sharpes."""

import unittest

from polysurface.backtest import run_walkforward_backtest
from polysurface.data_connector import load_empirical_options_slices
from polysurface.live_market_study import (
    _one_touch_down_bgk,
    _one_touch_down_prob,
    analyze_real_live_bundle,
)
from polysurface.risk_greeks import compute_desk_greeks_and_stress
from polysurface.simulator import generate_90d_market_world
from polysurface.svi_surface import calibrate_svi_surface


class TestDeskGreeksAndCredibility(unittest.TestCase):
    def test_bgk_discrete_continuity_shift_vs_continuous_barrier(self) -> None:
        p_cont = _one_touch_down_prob(65000.0, 55000.0, 14.0 / 365.0, 0.50)
        p_bgk = _one_touch_down_bgk(65000.0, 55000.0, 14.0 / 365.0, 0.50)
        self.assertGreater(p_cont, p_bgk)
        self.assertGreater(p_bgk, 0.0)

    def test_live_deribit_call_spread_sub_super_ordering(self) -> None:
        res = analyze_real_live_bundle()
        checked = 0
        for row in res["cross_venue_btc_matches"]:
            if row.get("sub_rep_bid") is not None and row.get("sup_rep_ask") is not None:
                self.assertLessEqual(row["sub_rep_bid"], row["exec_cs_bid"] + 1e-9)
                self.assertLessEqual(row["exec_cs_bid"], row["exec_cs_ask"] + 1e-9)
                self.assertLessEqual(row["exec_cs_ask"], row["sup_rep_ask"] + 1e-9)
                checked += 1
        self.assertGreaterEqual(checked, 4)

    def test_pin_gamma_sign_flip_skew_vanna_and_tail_hedging(self) -> None:
        fits = calibrate_svi_surface(load_empirical_options_slices())
        dg = compute_desk_greeks_and_stress(fits[1], notional_per_leg=100_000.0, call_spread_width_pct=0.04)

        prof = dg["pin_gamma_profile"]
        self.assertGreater(prof[0]["pin_gamma_usd_per_1k2"], 0.0)
        self.assertLess(prof[-1]["pin_gamma_usd_per_1k2"], 0.0)

        greeks = dg["greeks"]
        self.assertLess(greeks["atm_dp_drho_per_01"], 0.0)
        self.assertGreater(greeks["delta_reduction_pct"], 80.0)

        sc = dg["stress_scenarios"]
        self.assertGreater(sc[0]["var_reduction_pct"], 70.0)
        self.assertLess(sc[3]["var_reduction_pct"], 25.0)  # Discrete pin risk remains even with call spread

    def test_credible_walkforward_ablation_sharpe_bounds(self) -> None:
        states = generate_90d_market_world(n_days=90, seed=20261117)
        bt = run_walkforward_backtest(states, warmup_days=30, mm_events_per_day=800)
        m = bt["metrics"]

        comb_sh = float(m["combined_desk"]["sharpe"])
        gm_sh = float(m["gm_qr_mm"]["sharpe"])
        self.assertGreaterEqual(comb_sh, 2.0)
        self.assertLessEqual(comb_sh, 5.5)
        self.assertGreaterEqual(gm_sh, 1.8)
        self.assertLessEqual(gm_sh, 5.0)

        self.assertLess(float(m["naive_flat_bs"]["sharpe"]), 0.0)
        self.assertLess(float(m["naive_uncapped_arb"]["sharpe"]), 0.0)
        self.assertLess(float(m["naive_sym_mid_mm"]["sharpe"]), 0.0)


if __name__ == "__main__":
    unittest.main()