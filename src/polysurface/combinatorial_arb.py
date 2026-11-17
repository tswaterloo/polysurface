"""Combinatorial Prediction-Market Marginal Polytope Arbitrage via C++20 Frank-Wolfe Bregman Projection."""

from __future__ import annotations

from dataclasses import dataclass
import time
import numpy as np
from scipy.optimize import minimize

from polysurface.native import (
    fw_bidask_arb_native,
    fw_kl_bregman_native,
    size_arb_bundle_l2_native,
)


@dataclass
class EventLattice:
    names: list[str]
    btc_brackets: list[str]
    fomc_outcomes: list[str]
    A: np.ndarray  # [24, 32] binary payoff matrix
    btc_bracket_idx: np.ndarray  # [32] 0..7
    fomc_idx: np.ndarray         # [32] 0..3


def build_btc_fomc_lattice() -> EventLattice:
    """
    Construct the 32-state (8 BTC price brackets x 4 FOMC outcomes), 24-contract
    combinatorial event lattice encoding partition, monotonicity, and Fréchet-Hoeffding bounds.
    """
    btc_brackets = [
        "BTC < 80k",
        "BTC 80-85k",
        "BTC 85-90k",
        "BTC 90-95k",
        "BTC 95-100k",
        "BTC 100-105k",
        "BTC 105-110k",
        "BTC >= 110k",
    ]
    fomc_outcomes = [
        "FOMC -50bps",
        "FOMC -25bps",
        "FOMC Hold",
        "FOMC +25bps",
    ]
    names = [
        # 0..7: Exclusive BTC terminal brackets (sum == 1)
        *btc_brackets,
        # 8..12: Cumulative BTC upside thresholds (monotone decreasing)
        "BTC >= 90k",
        "BTC >= 95k",
        "BTC >= 100k",
        "BTC >= 105k",
        "BTC >= 110k (Binary)",
        # 13..16: Exclusive FOMC policy outcomes (sum == 1)
        *fomc_outcomes,
        # 17..18: Cumulative FOMC dovish thresholds
        "FOMC Any Cut (<= -25bps)",
        "FOMC No Hike (<= 0bps)",
        # 19..23: Joint macro-crypto Fréchet-Hoeffding intersection contracts
        "BTC >= 100k AND Cut",
        "BTC >= 105k AND Cut",
        "BTC < 90k AND Hike",
        "BTC >= 100k AND -50bps",
        "BTC >= 95k AND No Hike",
    ]

    M = len(names)  # 24
    S = 32          # 8 * 4
    A = np.zeros((M, S), dtype=np.float64)
    btc_idx = np.zeros(S, dtype=np.int32)
    fomc_idx = np.zeros(S, dtype=np.int32)

    for b in range(8):
        for f in range(4):
            s = b * 4 + f
            btc_idx[s] = b
            fomc_idx[s] = f
            # Exclusive BTC bracket
            A[b, s] = 1.0
            # Cumulative BTC thresholds
            if b >= 3:
                A[8, s] = 1.0
            if b >= 4:
                A[9, s] = 1.0
            if b >= 5:
                A[10, s] = 1.0
            if b >= 6:
                A[11, s] = 1.0
            if b >= 7:
                A[12, s] = 1.0
            # Exclusive FOMC outcome
            A[13 + f, s] = 1.0
            # Cumulative FOMC
            if f <= 1:
                A[17, s] = 1.0
            if f <= 2:
                A[18, s] = 1.0
            # Joint macro-crypto intersections
            if b >= 5 and f <= 1:
                A[19, s] = 1.0
            if b >= 6 and f <= 1:
                A[20, s] = 1.0
            if b <= 2 and f == 3:
                A[21, s] = 1.0
            if b >= 5 and f == 0:
                A[22, s] = 1.0
            if b >= 4 and f <= 2:
                A[23, s] = 1.0

    return EventLattice(
        names=names,
        btc_brackets=btc_brackets,
        fomc_outcomes=fomc_outcomes,
        A=A,
        btc_bracket_idx=btc_idx,
        fomc_idx=fomc_idx,
    )


def solve_kl_bregman_slsqp_reference(
    A: np.ndarray,
    q_market: np.ndarray,
    weights: np.ndarray | None = None,
) -> dict[str, object]:
    """Reference SciPy SLSQP solver for KL Bregman projection accuracy & speedup benchmarking."""
    t0 = time.perf_counter()
    M, S = A.shape
    q_c = np.clip(q_market, 1e-6, 1.0 - 1e-6)
    w_c = np.ones(M, dtype=np.float64) if weights is None else np.asarray(weights, dtype=np.float64)

    def obj(p: np.ndarray) -> float:
        mu = np.clip(A @ p, 1e-12, 1.0 - 1e-12)
        return float(np.sum(w_c * (mu * np.log(mu / q_c) + (1.0 - mu) * np.log((1.0 - mu) / (1.0 - q_c)))))

    def jac(p: np.ndarray) -> np.ndarray:
        mu = np.clip(A @ p, 1e-12, 1.0 - 1e-12)
        g = w_c * (np.log(mu / (1.0 - mu)) - np.log(q_c / (1.0 - q_c)))
        return A.T @ g

    res = minimize(
        obj,
        np.full(S, 1.0 / S),
        jac=jac,
        method="SLSQP",
        bounds=[(0.0, 1.0)] * S,
        constraints=[{"type": "eq", "fun": lambda p: float(np.sum(p) - 1.0)}],
        options={"ftol": 1e-12, "maxiter": 600},
    )
    elapsed_us = (time.perf_counter() - t0) * 1e6
    p_opt = np.maximum(0.0, res.x)
    p_opt /= np.sum(p_opt)
    mu_opt = A @ p_opt
    return {
        "p": p_opt,
        "mu": mu_opt,
        "kl_divergence": obj(p_opt),
        "elapsed_us": elapsed_us,
        "success": bool(res.success),
    }


def detect_and_size_combinatorial_arb(
    lattice: EventLattice,
    bid_prices: np.ndarray,   # [24, D]
    bid_sizes: np.ndarray,    # [24, D]
    ask_prices: np.ndarray,   # [24, D]
    ask_sizes: np.ndarray,    # [24, D]
    taker_fee_bps: float = 10.0,
    legging_lambda: float = 0.35,
    min_lot: float = 10.0,
    max_lot: float = 2500.0,
) -> dict[str, object]:
    """
    Run C++20 Away-Step Frank-Wolfe KL + Bid-Ask Separating Hyperplane Arb detection,
    then compute exact L2 depth-walk & legging-risk optimal bundle sizing.
    """
    q_bid = bid_prices[:, 0].copy()
    q_ask = ask_prices[:, 0].copy()
    q_mid = 0.5 * (q_bid + q_ask)

    kl_res = fw_kl_bregman_native(
        lattice.A, q_mid, max_iters=500, tol_gap=1e-9, use_away_step=True, record_history=True
    )
    ba_res = fw_bidask_arb_native(
        lattice.A, q_bid, q_ask, max_iters=500, tol_gap=1e-10
    )

    delta = np.asarray(ba_res["delta"], dtype=np.float64)
    state_payoff_raw = lattice.A.T @ delta
    unit_payoff_floor = float(np.min(state_payoff_raw))

    if bool(ba_res["arb_found"]):
        sizer = size_arb_bundle_l2_native(
            delta=delta,
            unit_payoff_floor=unit_payoff_floor,
            bid_prices=bid_prices,
            bid_sizes=bid_sizes,
            ask_prices=ask_prices,
            ask_sizes=ask_sizes,
            taker_fee_bps=taker_fee_bps,
            legging_lambda=legging_lambda,
            min_lot=min_lot,
            max_lot=max_lot,
            n_grid=50,
        )
    else:
        lots = np.linspace(min_lot, max_lot, 50)
        zeros = np.zeros_like(lots)
        sizer = {
            "best_idx": 0,
            "optimal_lot": 0.0,
            "optimal_net_ev": 0.0,
            "lots": lots,
            "net_ev": zeros,
            "gross_edge": zeros,
            "slippage_cost": zeros,
            "legging_penalty": zeros,
        }

    return {
        "kl": kl_res,
        "bidask": ba_res,
        "unit_payoff_floor": unit_payoff_floor,
        "sizer": sizer,
    }


def evaluate_bundle_realized_pnl(
    delta: np.ndarray,
    lot_size: float,
    realized_state: int,
    A: np.ndarray,
    bid_prices: np.ndarray,
    bid_sizes: np.ndarray,
    ask_prices: np.ndarray,
    ask_sizes: np.ndarray,
    taker_fee_bps: float = 10.0,
    partial_fill_seed: int | None = None,
    legging_shock_vol: float = 0.04,
) -> dict[str, float]:
    """
    Execute a multi-leg bundle on L2 depth ladders and settle against realized atomic state.
    Accounts for partial-fill legging slippage when lot_size exceeds top-of-book capacity.
    """
    if lot_size <= 0.0 or np.sum(np.abs(delta)) < 1e-8:
        return {"realized_pnl": 0.0, "gross_pnl": 0.0, "fees": 0.0, "legging_loss": 0.0}

    rng = np.random.default_rng(partial_fill_seed)
    n_contracts, n_depth = bid_prices.shape
    cashflow = 0.0
    payoff = 0.0
    fees = 0.0
    legging_loss = 0.0

    for i in range(n_contracts):
        di = float(delta[i])
        if abs(di) < 1e-8:
            continue
        req = lot_size * abs(di)
        total_avail = float(np.sum(ask_sizes[i] if di > 0 else bid_sizes[i]))
        depth_ratio = req / max(1.0, total_avail * 0.45)
        p_miss = 1.0 - float(np.exp(-0.35 * depth_ratio * depth_ratio))

        # Partial fill / queue race miss: baseline 6% random queue race + non-linear depth saturation miss
        p_miss_eff = 1.0 - (1.0 - 0.06) * (1.0 - p_miss)
        fill_frac = 1.0
        if rng.random() < p_miss_eff:
            fill_frac = max(0.35, 1.0 - 0.55 * rng.random())
            # Unhedged remainder incurs adverse move to cross/unwind
            unhedged = req * (1.0 - fill_frac)
            legging_loss += unhedged * (0.025 + legging_shock_vol * abs(rng.normal()))

        exec_qty = req * fill_frac
        rem = exec_qty
        notional = 0.0
        px_lvl = ask_prices[i] if di > 0 else bid_prices[i]
        sz_lvl = ask_sizes[i] if di > 0 else bid_sizes[i]

        for lvl in range(n_depth):
            if rem <= 0.0:
                break
            take = min(rem, float(sz_lvl[lvl]))
            notional += take * float(px_lvl[lvl])
            rem -= take
        if rem > 0.0:
            worst = min(0.995, float(px_lvl[-1]) + 0.06) if di > 0 else max(0.005, float(px_lvl[-1]) - 0.06)
            notional += rem * worst

        state_bit = float(A[i, realized_state])
        if di > 0:
            cashflow -= notional
            payoff += exec_qty * state_bit
        else:
            cashflow += notional
            payoff -= exec_qty * state_bit
        fees += exec_qty * (taker_fee_bps * 1e-4)

    gross = cashflow + payoff
    net = gross - fees - legging_loss
    return {
        "realized_pnl": float(net),
        "gross_pnl": float(gross),
        "fees": float(fees),
        "legging_loss": float(legging_loss),
    }


def pairwise_yes_no_scanner_baseline(
    lattice: EventLattice,
    bid_prices: np.ndarray,
    ask_prices: np.ndarray,
) -> tuple[np.ndarray, float]:
    """
    Naive baseline: only scans BTC bracket sum (rows 0..7) and FOMC bracket sum (rows 13..16),
    missing ALL cumulative and Fréchet-Hoeffding joint arbitrage opportunities!
    """
    delta = np.zeros(len(lattice.names), dtype=np.float64)
    # Check BTC partition sum < 1 on asks (buy full basket) or > 1 on bids (sell full basket)
    btc_ask_sum = float(np.sum(ask_prices[:8, 0]))
    btc_bid_sum = float(np.sum(bid_prices[:8, 0]))
    edge = 0.0
    if btc_ask_sum < 0.992:
        delta[:8] = 1.0 / 8.0
        edge = (1.0 - btc_ask_sum) / 8.0
    elif btc_bid_sum > 1.008:
        delta[:8] = -1.0 / 8.0
        edge = (btc_bid_sum - 1.0) / 8.0
    else:
        fomc_ask_sum = float(np.sum(ask_prices[13:17, 0]))
        fomc_bid_sum = float(np.sum(bid_prices[13:17, 0]))
        if fomc_ask_sum < 0.992:
            delta[13:17] = 0.25
            edge = (1.0 - fomc_ask_sum) * 0.25
        elif fomc_bid_sum > 1.008:
            delta[13:17] = -0.25
            edge = (fomc_bid_sum - 1.0) * 0.25
    return delta, edge
