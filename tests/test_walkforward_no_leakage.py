"""Strict zero-leakage walk-forward and empirical data validation tests."""

import copy
import unittest
import numpy as np

from polysurface.backtest import run_walkforward_backtest
from polysurface.data_connector import load_empirical_lattice_book, load_empirical_options_slices
from polysurface.simulator import generate_90d_market_world


class TestWalkforwardNoLeakage(unittest.TestCase):
    def test_future_corruption_produces_zero_diff_on_prior_oos(self) -> None:
        """
        Corrupting Days 60..89 violently (5x spot jumps, inverted PM books, extreme alphas)
        must yield exact 0.0 bit-for-bit difference on Days 30..59 across every strategy.
        """
        base_states = generate_90d_market_world(n_days=90, seed=20261117)
        corrupted = copy.deepcopy(base_states)

        for st in corrupted[60:]:
            st.spot *= 5.0
            st.forward_21d *= 5.0
            st.opt_strikes *= 5.0
            st.opt_ivs = np.clip(st.opt_ivs * 2.5, 0.4, 2.5)
            st.pm_event_bids = 1.0 - st.pm_event_asks
            st.pm_event_asks = np.clip(st.pm_event_bids + 0.02, 0.02, 0.99)
            st.lattice_bid_prices = np.full_like(st.lattice_bid_prices, 0.05)
            st.lattice_ask_prices = np.full_like(st.lattice_ask_prices, 0.95)
            st.mm_alpha_true = 0.85

        bt_base = run_walkforward_backtest(base_states, warmup_days=30, mm_events_per_day=300)
        bt_corr = run_walkforward_backtest(corrupted, warmup_days=30, mm_events_per_day=300)

        for key in bt_base["daily_series"]:
            arr_a = np.asarray(bt_base["daily_series"][key][:30], dtype=np.float64)
            arr_b = np.asarray(bt_corr["daily_series"][key][:30], dtype=np.float64)
            max_diff = float(np.max(np.abs(arr_a - arr_b)))
            self.assertEqual(max_diff, 0.0, msg=f"Leakage detected in sleeve {key}: max_diff={max_diff}")

    def test_empirical_snapshots_integrity(self) -> None:
        slices = load_empirical_options_slices()
        self.assertEqual(len(slices), 3)
        for sl in slices:
            self.assertEqual(len(sl["strikes"]), 13)
            self.assertTrue(np.all(sl["pm_bids"] < sl["pm_asks"]))

        book = load_empirical_lattice_book()
        self.assertEqual(book["bid_prices"].shape, (24, 4))
        self.assertTrue(np.all(book["bid_prices"][:, 0] < book["ask_prices"][:, 0]))


if __name__ == "__main__":
    unittest.main()
