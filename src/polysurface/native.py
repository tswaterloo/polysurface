"""Zero-copy ctypes bridge to the compiled C++20 polysurface_core native library."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
from pathlib import Path
import sys
import numpy as np


def _find_library() -> Path:
    root = Path(__file__).resolve().parents[2]
    ext = ".dylib" if sys.platform == "darwin" else ".so"
    candidates = [
        root / "build" / f"libpolysurface_core{ext}",
        root / "build" / "Release" / f"libpolysurface_core{ext}",
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    raise FileNotFoundError(
        f"Could not find libpolysurface_core{ext} in {candidates}. Run 'make build' first."
    )


_LIB = ctypes.CDLL(str(_find_library()))

_U8 = ctypes.c_uint8
_I32 = ctypes.c_int32
_I64 = ctypes.c_int64
_U32 = ctypes.c_uint32
_U64 = ctypes.c_uint64
_F64 = ctypes.c_double
_VOID_P = ctypes.c_void_p

_I32_PTR = ctypes.POINTER(_I32)
_I64_PTR = ctypes.POINTER(_I64)
_U8_PTR = ctypes.POINTER(_U8)
_U64_PTR = ctypes.POINTER(_U64)
_F64_PTR = ctypes.POINTER(_F64)

# --- LOB C API ---
_LIB.ps_lob_create.argtypes = [_I32]
_LIB.ps_lob_create.restype = _VOID_P

_LIB.ps_lob_destroy.argtypes = [_VOID_P]
_LIB.ps_lob_destroy.restype = None

_LIB.ps_lob_reset.argtypes = [_VOID_P]
_LIB.ps_lob_reset.restype = None

_LIB.ps_lob_add_limit.argtypes = [
    _VOID_P, _U64, _U8, _I32, _I32, _U32, _U8,
    _I32_PTR, _I32_PTR, _I64_PTR, _U8_PTR,
]
_LIB.ps_lob_add_limit.restype = _I32

_LIB.ps_lob_cancel.argtypes = [_VOID_P, _U64]
_LIB.ps_lob_cancel.restype = _I32

_LIB.ps_lob_modify_qty.argtypes = [_VOID_P, _U64, _I32, _U32]
_LIB.ps_lob_modify_qty.restype = _I32

_LIB.ps_lob_market_sweep.argtypes = [_VOID_P, _U8, _I32, _I32_PTR, _I64_PTR, _I32_PTR]
_LIB.ps_lob_market_sweep.restype = _I32

_LIB.ps_lob_queue_position.argtypes = [
    _VOID_P, _U64, _I64_PTR, _I64_PTR, _I64_PTR, _I32_PTR, _I32_PTR, _U8_PTR,
]
_LIB.ps_lob_queue_position.restype = _I32

_LIB.ps_lob_bbo.argtypes = [_VOID_P, _I32_PTR, _I64_PTR, _I32_PTR, _I64_PTR, _F64_PTR, _I32_PTR]
_LIB.ps_lob_bbo.restype = None

_LIB.ps_lob_snapshot.argtypes = [_VOID_P, _I32, _I32_PTR, _I64_PTR, _I32_PTR, _I64_PTR, _I32_PTR, _I32_PTR]
_LIB.ps_lob_snapshot.restype = None

_LIB.ps_lob_benchmark.argtypes = [
    _I64, _U64,
    _F64_PTR, _F64_PTR, _F64_PTR,
    _F64_PTR, _F64_PTR, _F64_PTR,
    _F64_PTR, _F64_PTR, _F64_PTR,
    _F64_PTR, _F64_PTR,
    _F64_PTR, _F64_PTR,
    _U64_PTR, _I32_PTR,
]
_LIB.ps_lob_benchmark.restype = None

# --- SVI C API ---
_LIB.ps_svi_evaluate_grid.argtypes = [
    _F64, _F64, _F64, _F64, _F64, _F64, _F64, _F64,
    _I32, _F64_PTR,
    _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR,
]
_LIB.ps_svi_evaluate_grid.restype = None

# --- Frank-Wolfe C API ---
_LIB.ps_fw_kl_bregman.argtypes = [
    _I32, _I32, _F64_PTR, _F64_PTR, _F64_PTR, _I32, _F64, _U8,
    _F64_PTR, _F64_PTR, _F64_PTR, _I32_PTR, _F64_PTR, _F64_PTR, _F64_PTR,
]
_LIB.ps_fw_kl_bregman.restype = _I32

_LIB.ps_fw_bidask_arb.argtypes = [
    _I32, _I32, _F64_PTR, _F64_PTR, _F64_PTR, _I32, _F64,
    _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR,
    _I32_PTR, _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR,
]
_LIB.ps_fw_bidask_arb.restype = _I32

_LIB.ps_size_arb_bundle_l2.argtypes = [
    _I32, _I32, _F64_PTR, _F64,
    _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR,
    _F64, _F64, _F64, _F64, _I32,
    _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR, _F64_PTR,
]
_LIB.ps_size_arb_bundle_l2.restype = _I32

# --- MM Simulation C API ---
_LIB.ps_simulate_mm_session.argtypes = [
    _I32, _I32, _U64,
    _F64, _I32, _F64, _F64, _F64, _F64, _F64, _F64,
    _I32, _I32, _F64,
    _F64_PTR, _F64_PTR,
]
_LIB.ps_simulate_mm_session.restype = None


class NativeL3OrderBook:
    """Python RAII wrapper around the zero-allocation C++20 intrusive L3 order book."""

    def __init__(self, max_orders: int = 262144) -> None:
        self._handle = _LIB.ps_lob_create(int(max_orders))
        if not self._handle:
            raise MemoryError("Failed to create NativeL3OrderBook")

    def __del__(self) -> None:
        handle = getattr(self, "_handle", None)
        if handle:
            _LIB.ps_lob_destroy(handle)
            self._handle = None

    def reset(self) -> None:
        _LIB.ps_lob_reset(self._handle)

    def add_limit(
        self,
        order_id: int,
        side: int,
        price_tick: int,
        qty: int,
        ts_ns: int = 0,
        post_only: bool = False,
        ioc: bool = False,
        fok: bool = False,
    ) -> dict[str, int | bool]:
        filled = _I32()
        resting = _I32()
        notional = _I64()
        rejected = _U8()
        tif_flags = (1 if post_only else 0) | (2 if ioc else 0) | (4 if fok else 0)
        trades = _LIB.ps_lob_add_limit(
            self._handle,
            int(order_id),
            int(side),
            int(price_tick),
            int(qty),
            int(ts_ns),
            int(tif_flags),
            ctypes.byref(filled),
            ctypes.byref(resting),
            ctypes.byref(notional),
            ctypes.byref(rejected),
        )
        return {
            "trades_count": int(trades),
            "filled_qty": int(filled.value),
            "resting_qty": int(resting.value),
            "fill_notional_ticks": int(notional.value),
            "rejected": bool(rejected.value),
        }

    def cancel(self, order_id: int) -> bool:
        return bool(_LIB.ps_lob_cancel(self._handle, int(order_id)))

    def modify_qty(self, order_id: int, new_qty: int, ts_ns: int = 0) -> bool:
        return bool(_LIB.ps_lob_modify_qty(self._handle, int(order_id), int(new_qty), int(ts_ns)))

    def market_sweep(self, side: int, qty: int) -> dict[str, int]:
        filled = _I32()
        notional = _I64()
        levels = _I32()
        _LIB.ps_lob_market_sweep(
            self._handle, int(side), int(qty),
            ctypes.byref(filled), ctypes.byref(notional), ctypes.byref(levels),
        )
        return {
            "filled_qty": int(filled.value),
            "fill_notional_ticks": int(notional.value),
            "levels_swept": int(levels.value),
        }

    def queue_position(self, order_id: int) -> dict[str, int | bool]:
        ahead = _I64()
        behind = _I64()
        lvl_qty = _I64()
        cnt = _I32()
        tick = _I32()
        side = _U8()
        found = _LIB.ps_lob_queue_position(
            self._handle, int(order_id),
            ctypes.byref(ahead), ctypes.byref(behind), ctypes.byref(lvl_qty),
            ctypes.byref(cnt), ctypes.byref(tick), ctypes.byref(side),
        )
        return {
            "found": bool(found),
            "qty_ahead": int(ahead.value),
            "qty_behind": int(behind.value),
            "level_total_qty": int(lvl_qty.value),
            "order_count": int(cnt.value),
            "price_tick": int(tick.value),
            "side": int(side.value),
        }

    def bbo(self) -> dict[str, int | float]:
        bb, bq = _I32(), _I64()
        ba, aq = _I32(), _I64()
        mp = _F64()
        live = _I32()
        _LIB.ps_lob_bbo(
            self._handle,
            ctypes.byref(bb), ctypes.byref(bq),
            ctypes.byref(ba), ctypes.byref(aq),
            ctypes.byref(mp), ctypes.byref(live),
        )
        return {
            "best_bid": int(bb.value),
            "best_bid_qty": int(bq.value),
            "best_ask": int(ba.value),
            "best_ask_qty": int(aq.value),
            "microprice": float(mp.value),
            "live_orders": int(live.value),
        }

    def l2_snapshot(self, depth: int = 10) -> dict[str, np.ndarray]:
        bt = np.zeros(depth, dtype=np.int32)
        bq = np.zeros(depth, dtype=np.int64)
        at = np.zeros(depth, dtype=np.int32)
        aq = np.zeros(depth, dtype=np.int64)
        nb, na = _I32(), _I32()
        _LIB.ps_lob_snapshot(
            self._handle, int(depth),
            bt.ctypes.data_as(_I32_PTR),
            bq.ctypes.data_as(_I64_PTR),
            at.ctypes.data_as(_I32_PTR),
            aq.ctypes.data_as(_I64_PTR),
            ctypes.byref(nb), ctypes.byref(na),
        )
        return {
            "bid_ticks": bt[: nb.value],
            "bid_qtys": bq[: nb.value],
            "ask_ticks": at[: na.value],
            "ask_qtys": aq[: na.value],
        }


def run_lob_benchmark_native(num_messages: int = 5_000_000, seed: int = 20261117) -> dict[str, float | int]:
    elapsed_ms = _F64()
    msgs_s = _F64()
    ns_msg = _F64()
    add_p50, add_p99, add_p999 = _F64(), _F64(), _F64()
    can_p50, can_p99, can_p999 = _F64(), _F64(), _F64()
    mod_p50, mod_p99 = _F64(), _F64()
    mat_p50, mat_p99 = _F64(), _F64()
    checksum = _U64()
    node_sz = _I32()

    _LIB.ps_lob_benchmark(
        int(num_messages), int(seed),
        ctypes.byref(elapsed_ms), ctypes.byref(msgs_s), ctypes.byref(ns_msg),
        ctypes.byref(add_p50), ctypes.byref(add_p99), ctypes.byref(add_p999),
        ctypes.byref(can_p50), ctypes.byref(can_p99), ctypes.byref(can_p999),
        ctypes.byref(mod_p50), ctypes.byref(mod_p99),
        ctypes.byref(mat_p50), ctypes.byref(mat_p99),
        ctypes.byref(checksum), ctypes.byref(node_sz),
    )
    return {
        "num_messages": int(num_messages),
        "elapsed_ms": float(elapsed_ms.value),
        "msgs_per_sec": float(msgs_s.value),
        "ns_per_msg": float(ns_msg.value),
        "add_p50_ns": float(add_p50.value),
        "add_p99_ns": float(add_p99.value),
        "add_p999_ns": float(add_p999.value),
        "cancel_p50_ns": float(can_p50.value),
        "cancel_p99_ns": float(can_p99.value),
        "cancel_p999_ns": float(can_p999.value),
        "modify_p50_ns": float(mod_p50.value),
        "modify_p99_ns": float(mod_p99.value),
        "match_p50_ns": float(mat_p50.value),
        "match_p99_ns": float(mat_p99.value),
        "checksum": int(checksum.value),
        "sizeof_order_node": int(node_sz.value),
    }


def svi_evaluate_grid_native(
    a: float,
    b: float,
    rho: float,
    m: float,
    sigma: float,
    T: float,
    forward: float,
    strikes: np.ndarray,
    discount_factor: float = 1.0,
) -> dict[str, np.ndarray]:
    k_arr = np.ascontiguousarray(strikes, dtype=np.float64)
    n = k_arr.shape[0]
    tv = np.empty(n, dtype=np.float64)
    iv = np.empty(n, dtype=np.float64)
    g = np.empty(n, dtype=np.float64)
    call = np.empty(n, dtype=np.float64)
    bsd = np.empty(n, dtype=np.float64)
    skew = np.empty(n, dtype=np.float64)
    bls = np.empty(n, dtype=np.float64)
    dens = np.empty(n, dtype=np.float64)

    _LIB.ps_svi_evaluate_grid(
        float(a), float(b), float(rho), float(m), float(sigma), float(T),
        float(forward), float(discount_factor), int(n),
        k_arr.ctypes.data_as(_F64_PTR),
        tv.ctypes.data_as(_F64_PTR),
        iv.ctypes.data_as(_F64_PTR),
        g.ctypes.data_as(_F64_PTR),
        call.ctypes.data_as(_F64_PTR),
        bsd.ctypes.data_as(_F64_PTR),
        skew.ctypes.data_as(_F64_PTR),
        bls.ctypes.data_as(_F64_PTR),
        dens.ctypes.data_as(_F64_PTR),
    )
    return {
        "total_variance": tv,
        "implied_vol": iv,
        "durrleman_g": g,
        "call_price": call,
        "bs_flat_digital": bsd,
        "skew_correction": skew,
        "bl_survival_prob": bls,
        "bl_density": dens,
    }


def fw_kl_bregman_native(
    A: np.ndarray,
    q_market: np.ndarray,
    weights: np.ndarray | None = None,
    max_iters: int = 500,
    tol_gap: float = 1e-10,
    use_away_step: bool = True,
    record_history: bool = False,
) -> dict[str, object]:
    A_c = np.ascontiguousarray(A, dtype=np.float64)
    q_c = np.ascontiguousarray(q_market, dtype=np.float64)
    m_rows, s_cols = A_c.shape
    w_c = np.ascontiguousarray(weights, dtype=np.float64) if weights is not None else None

    p_out = np.empty(s_cols, dtype=np.float64)
    mu_out = np.empty(m_rows, dtype=np.float64)
    hist_out = np.full(max_iters, np.nan, dtype=np.float64) if record_history else None

    iters = _I32()
    kl = _F64()
    gap = _F64()
    elapsed_us = _F64()

    conv = _LIB.ps_fw_kl_bregman(
        int(m_rows), int(s_cols),
        A_c.ctypes.data_as(_F64_PTR),
        q_c.ctypes.data_as(_F64_PTR),
        w_c.ctypes.data_as(_F64_PTR) if w_c is not None else ctypes.cast(None, _F64_PTR),
        int(max_iters), float(tol_gap), 1 if use_away_step else 0,
        p_out.ctypes.data_as(_F64_PTR),
        mu_out.ctypes.data_as(_F64_PTR),
        hist_out.ctypes.data_as(_F64_PTR) if hist_out is not None else ctypes.cast(None, _F64_PTR),
        ctypes.byref(iters), ctypes.byref(kl), ctypes.byref(gap), ctypes.byref(elapsed_us),
    )

    out: dict[str, object] = {
        "p": p_out,
        "mu": mu_out,
        "iterations": int(iters.value),
        "kl_divergence": float(kl.value),
        "dual_gap": float(gap.value),
        "elapsed_us": float(elapsed_us.value),
        "converged": bool(conv),
    }
    if hist_out is not None:
        valid = ~np.isnan(hist_out)
        out["gap_history"] = hist_out[valid]
    return out


def fw_bidask_arb_native(
    A: np.ndarray,
    q_bid: np.ndarray,
    q_ask: np.ndarray,
    max_iters: int = 500,
    tol_gap: float = 1e-10,
) -> dict[str, object]:
    A_c = np.ascontiguousarray(A, dtype=np.float64)
    qb_c = np.ascontiguousarray(q_bid, dtype=np.float64)
    qa_c = np.ascontiguousarray(q_ask, dtype=np.float64)
    m_rows, s_cols = A_c.shape

    p_out = np.empty(s_cols, dtype=np.float64)
    mu_out = np.empty(m_rows, dtype=np.float64)
    delta_out = np.empty(m_rows, dtype=np.float64)
    pay_out = np.empty(s_cols, dtype=np.float64)

    iters = _I32()
    l2_v = _F64()
    gap = _F64()
    min_pay = _F64()
    exp_pay = _F64()
    elapsed_us = _F64()

    arb = _LIB.ps_fw_bidask_arb(
        int(m_rows), int(s_cols),
        A_c.ctypes.data_as(_F64_PTR),
        qb_c.ctypes.data_as(_F64_PTR),
        qa_c.ctypes.data_as(_F64_PTR),
        int(max_iters), float(tol_gap),
        p_out.ctypes.data_as(_F64_PTR),
        mu_out.ctypes.data_as(_F64_PTR),
        delta_out.ctypes.data_as(_F64_PTR),
        pay_out.ctypes.data_as(_F64_PTR),
        ctypes.byref(iters), ctypes.byref(l2_v), ctypes.byref(gap),
        ctypes.byref(min_pay), ctypes.byref(exp_pay), ctypes.byref(elapsed_us),
    )
    return {
        "arb_found": bool(arb),
        "p": p_out,
        "mu": mu_out,
        "delta": delta_out,
        "state_payout": pay_out,
        "iterations": int(iters.value),
        "l2_violation": float(l2_v.value),
        "dual_gap": float(gap.value),
        "min_state_payout": float(min_pay.value),
        "expected_payout": float(exp_pay.value),
        "elapsed_us": float(elapsed_us.value),
    }


def size_arb_bundle_l2_native(
    delta: np.ndarray,
    unit_payoff_floor: float,
    bid_prices: np.ndarray,
    bid_sizes: np.ndarray,
    ask_prices: np.ndarray,
    ask_sizes: np.ndarray,
    taker_fee_bps: float = 10.0,
    legging_lambda: float = 0.35,
    min_lot: float = 10.0,
    max_lot: float = 2500.0,
    n_grid: int = 50,
) -> dict[str, object]:
    d_c = np.ascontiguousarray(delta, dtype=np.float64)
    bp_c = np.ascontiguousarray(bid_prices, dtype=np.float64)
    bs_c = np.ascontiguousarray(bid_sizes, dtype=np.float64)
    ap_c = np.ascontiguousarray(ask_prices, dtype=np.float64)
    as_c = np.ascontiguousarray(ask_sizes, dtype=np.float64)
    n_contracts, n_depth = bp_c.shape

    lots = np.empty(n_grid, dtype=np.float64)
    net_ev = np.empty(n_grid, dtype=np.float64)
    gross = np.empty(n_grid, dtype=np.float64)
    slip = np.empty(n_grid, dtype=np.float64)
    leg = np.empty(n_grid, dtype=np.float64)

    best_idx = _LIB.ps_size_arb_bundle_l2(
        int(n_contracts), int(n_depth),
        d_c.ctypes.data_as(_F64_PTR), float(unit_payoff_floor),
        bp_c.ctypes.data_as(_F64_PTR), bs_c.ctypes.data_as(_F64_PTR),
        ap_c.ctypes.data_as(_F64_PTR), as_c.ctypes.data_as(_F64_PTR),
        float(taker_fee_bps), float(legging_lambda),
        float(min_lot), float(max_lot), int(n_grid),
        lots.ctypes.data_as(_F64_PTR), net_ev.ctypes.data_as(_F64_PTR),
        gross.ctypes.data_as(_F64_PTR), slip.ctypes.data_as(_F64_PTR),
        leg.ctypes.data_as(_F64_PTR),
    )
    return {
        "best_idx": int(best_idx),
        "optimal_lot": float(lots[best_idx]) if net_ev[best_idx] > 0 else 0.0,
        "optimal_net_ev": max(0.0, float(net_ev[best_idx])),
        "lots": lots,
        "net_ev": net_ev,
        "gross_edge": gross,
        "slippage_cost": slip,
        "legging_penalty": leg,
    }


def simulate_mm_session_native(
    strategy_mode: int,
    num_events: int = 800,
    seed: int = 42,
    true_prob_init: float = 0.55,
    true_outcome: int = 1,
    alpha_true: float = 0.25,
    psi_precision: float = 0.85,
    svi_signal_edge: float = 0.0,
    half_spread_base: float = 0.008,
    gamma_inv: float = 0.0012,
    vpin_thresh: float = 0.42,
    max_inventory: int = 160,
    hedge_threshold: int = 70,
    hedge_cost_bps: float = 15.0,
    return_path: bool = False,
) -> dict[str, object]:
    metrics = np.empty(12, dtype=np.float64)
    path = np.empty(num_events, dtype=np.float64) if return_path else None
    _LIB.ps_simulate_mm_session(
        int(strategy_mode), int(num_events), int(seed),
        float(true_prob_init), int(true_outcome),
        float(alpha_true), float(psi_precision), float(svi_signal_edge),
        float(half_spread_base), float(gamma_inv), float(vpin_thresh),
        int(max_inventory), int(hedge_threshold), float(hedge_cost_bps),
        path.ctypes.data_as(_F64_PTR) if path is not None else ctypes.cast(None, _F64_PTR),
        metrics.ctypes.data_as(_F64_PTR),
    )
    out: dict[str, object] = {
        "total_pnl": float(metrics[0]),
        "spread_capture": float(metrics[1]),
        "adverse_selection_cost": float(metrics[2]),
        "inventory_carry_pnl": float(metrics[3]),
        "hedge_pnl": float(metrics[4]),
        "fills_bid": int(metrics[5]),
        "fills_ask": int(metrics[6]),
        "toxic_cancels": int(metrics[7]),
        "final_inventory": int(metrics[8]),
        "max_abs_inventory": float(metrics[9]),
        "final_belief_pi": float(metrics[10]),
        "final_alpha_hat": float(metrics[11]),
    }
    if path is not None:
        out["pnl_path"] = path
    return out
