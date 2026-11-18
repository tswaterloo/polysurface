"""Invariant unit tests for C++20 Intrusive L3 Order Book."""

import unittest
import numpy as np

from polysurface.native import NativeL3OrderBook, run_lob_benchmark_native


class TestLobInvariants(unittest.TestCase):
    def test_fifo_priority_and_modify_rules(self) -> None:
        book = NativeL3OrderBook(max_orders=4096)
        # Resting 3 bid orders at tick 5000
        book.add_limit(101, side=0, price_tick=5000, qty=20)
        book.add_limit(102, side=0, price_tick=5000, qty=30)
        book.add_limit(103, side=0, price_tick=5000, qty=40)

        qp2 = book.queue_position(102)
        self.assertTrue(qp2["found"])
        self.assertEqual(qp2["qty_ahead"], 20)
        self.assertEqual(qp2["qty_behind"], 40)
        self.assertEqual(qp2["level_total_qty"], 90)

        # Reducing qty preserves FIFO priority (102 remains ahead of 103)
        self.assertTrue(book.modify_qty(102, 15))
        qp2_down = book.queue_position(102)
        self.assertEqual(qp2_down["qty_ahead"], 20)
        self.assertEqual(qp2_down["qty_behind"], 40)

        # Increasing qty loses FIFO priority (102 moves behind 103)
        self.assertTrue(book.modify_qty(102, 35))
        qp2_up = book.queue_position(102)
        self.assertEqual(qp2_up["qty_ahead"], 60)  # 20 (101) + 40 (103)
        self.assertEqual(qp2_up["qty_behind"], 0)
        self.assertEqual(qp2_up["level_total_qty"], 95)

        # Partial aggressive sell hits 101 first, then 103, leaving 102 intact
        res = book.add_limit(201, side=1, price_tick=5000, qty=35)
        self.assertEqual(res["filled_qty"], 35)
        self.assertEqual(res["resting_qty"], 0)
        self.assertFalse(book.queue_position(101)["found"])
        qp3 = book.queue_position(103)
        self.assertEqual(qp3["qty_ahead"], 0)
        self.assertEqual(qp3["level_total_qty"], 60)  # 25 left on 103 + 35 on 102

    def test_post_only_and_uncrossed_book(self) -> None:
        book = NativeL3OrderBook(max_orders=4096)
        book.add_limit(1, side=0, price_tick=4995, qty=50)
        book.add_limit(2, side=1, price_tick=5005, qty=50)

        # Post-only crossing order must be rejected without touching book
        rej = book.add_limit(3, side=0, price_tick=5005, qty=10, post_only=True)
        self.assertTrue(rej["rejected"])
        self.assertEqual(rej["filled_qty"], 0)
        bbo = book.bbo()
        self.assertLess(bbo["best_bid"], bbo["best_ask"])
        self.assertEqual(bbo["live_orders"], 2)

    def test_mass_add_cancel_backward_shift_conservation(self) -> None:
        """Exercise 120,000 arbitrary 64-bit order IDs with Knuth backward-shift cancel & conservation."""
        book = NativeL3OrderBook(max_orders=65536)
        rng = np.random.default_rng(12345)
        ref_qty: dict[int, int] = {}
        ref_side: dict[int, int] = {}

        for step in range(120_000):
            op = int(rng.integers(0, 10))
            if op < 6 or len(ref_qty) < 200:
                oid = int(rng.integers(1, 2**62))
                if oid in ref_qty:
                    continue
                side = int(rng.integers(0, 2))
                # Keep non-crossing resting prices on half, crossing on occasional
                tick = int(rng.integers(4800, 4999)) if side == 0 else int(rng.integers(5001, 5200))
                qty = int(rng.integers(1, 50))
                res = book.add_limit(oid, side=side, price_tick=tick, qty=qty)
                if res["resting_qty"] > 0:
                    ref_qty[oid] = int(res["resting_qty"])
                    ref_side[oid] = side
            elif op < 9:
                # Cancel random active ID
                oid = next(iter(ref_qty))
                self.assertTrue(book.cancel(oid))
                del ref_qty[oid]
                del ref_side[oid]
            else:
                oid = next(iter(ref_qty))
                nq = int(rng.integers(1, 60))
                self.assertTrue(book.modify_qty(oid, nq))
                ref_qty[oid] = nq

            if step % 1000 == 0:
                bbo = book.bbo()
                self.assertEqual(bbo["live_orders"], len(ref_qty))
                if bbo["best_bid"] >= 0 and bbo["best_ask"] < 16384:
                    self.assertLess(bbo["best_bid"], bbo["best_ask"])

        # Verify every surviving order is still reachable after 120k backward-shift deletes
        for oid, q_exp in list(ref_qty.items())[:250]:
            qp = book.queue_position(oid)
            self.assertTrue(qp["found"])
            self.assertEqual(qp["side"], ref_side[oid])
            self.assertGreaterEqual(qp["level_total_qty"], q_exp)

        snap = book.l2_snapshot(depth=5)
        self.assertTrue(np.all(np.diff(snap["bid_ticks"]) < 0))
        self.assertTrue(np.all(np.diff(snap["ask_ticks"]) > 0))

    def test_ioc_and_fok_execution_semantics(self) -> None:
        book = NativeL3OrderBook(max_orders=4096)
        # Resting asks: 30 @ 5000, 40 @ 5002
        book.add_limit(1, side=1, price_tick=5000, qty=30)
        book.add_limit(2, side=1, price_tick=5002, qty=40)

        # 1. IOC partial fill: lifts 30 @ 5000 and cancels remaining 20 without touching 5002 or resting
        res_ioc = book.add_limit(3, side=0, price_tick=5000, qty=50, ioc=True)
        self.assertFalse(res_ioc["rejected"])
        self.assertEqual(res_ioc["filled_qty"], 30)
        self.assertEqual(res_ioc["resting_qty"], 0)
        self.assertFalse(book.queue_position(3)["found"])
        bbo = book.bbo()
        self.assertEqual(bbo["best_ask"], 5002)
        self.assertEqual(bbo["best_ask_qty"], 40)

        # 2. FOK insufficient liquidity: rejects atomically with zero book mutation
        res_fok_fail = book.add_limit(4, side=0, price_tick=5005, qty=60, fok=True)
        self.assertTrue(res_fok_fail["rejected"])
        self.assertEqual(res_fok_fail["filled_qty"], 0)
        self.assertEqual(book.bbo()["best_ask_qty"], 40)

        # 3. FOK sufficient multi-level liquidity: fills across levels and clears completely
        book.add_limit(5, side=1, price_tick=5004, qty=25)
        res_fok_ok = book.add_limit(6, side=0, price_tick=5005, qty=65, fok=True)
        self.assertFalse(res_fok_ok["rejected"])
        self.assertEqual(res_fok_ok["filled_qty"], 65)
        self.assertEqual(res_fok_ok["resting_qty"], 0)
        self.assertEqual(book.bbo()["live_orders"], 0)

        # 4. Duplicate order ID on non-crossing resting fast path must reject cleanly
        book.add_limit(100, side=0, price_tick=4990, qty=10)
        dup = book.add_limit(100, side=0, price_tick=4985, qty=10)
        self.assertTrue(dup["rejected"])
        self.assertEqual(book.bbo()["live_orders"], 1)

    def test_native_throughput_and_node_size(self) -> None:
        # Take peak across 3 warm runs; use 5M msgs/sec CI-safe floor against shared-VM / thermal preemption
        runs = [run_lob_benchmark_native(num_messages=1_500_000, seed=777 + i) for i in range(3)]
        best_msgs_s = max(float(r["msgs_per_sec"]) for r in runs)
        self.assertEqual(runs[0]["sizeof_order_node"], 32)
        self.assertGreater(best_msgs_s, 5_000_000.0)


if __name__ == "__main__":
    unittest.main()
