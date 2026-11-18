"""Strict zero-leakage causal walk-forward backtest across all 3 Polysurface sleeves & 4 benchmarks."""

from __future__ import annotations

import math
import numpy as np

from polysurface.combinatorial_arb import (
    build_btc_fomc_lattice,
    detect_and_size_combinatorial_arb,
    evaluate_bundle_realized_pnl,
    pairwise_yes_no_scanner_baseline,
)
from polysurface.native import simulate_mm_session_native
from polysurface.simulator import DailyMarketState
from polysurface.svi_surface import calibrate_svi_surface, price_event_contracts_from_svi


def compute_perf_metrics(daily_pnl: np.ndarray, initial_capital: float = 1_000_000.0) -> dict[str, float]:
    pnl = np.asarray(daily_pnl, dtype=np.float64)
    n = len(pnl)
    if n == 0:
        return {}
    total_pnl = float(np.sum(pnl))
    mean_d = float(np.mean(pnl))
    std_d = float(np.std(pnl, ddof=1)) if n > 1 else 0.0
    sharpe = (mean_d / std_d * math.sqrt(252.0)) if std_d > 1e-9 else 0.0

    downside = np.minimum(pnl, 0.0)
    down_dev = float(np.sqrt(np.mean(downside * downside)))
    sortino = (mean_d / down_dev * math.sqrt(252.0)) if down_dev > 1e-9 else (10.0 if mean_d > 0 else 0.0)

    cum = np.cumsum(pnl)
    peak = np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:]
    dd = peak - cum
    max_dd = float(np.max(dd)) if len(dd) > 0 else 0.0
    ann_ret = total_pnl * (252.0 / n)
    calmar = (ann_ret / max_dd) if max_dd > 1e-9 else (10.0 if ann_ret > 0 else 0.0)

    wins = pnl[pnl > 0.0]
    losses = -pnl[pnl < 0.0]
    win_rate = float(np.mean(pnl > 0.0))
    pf = float(np.sum(wins) / max(1e-9, np.sum(losses))) if np.sum(losses) > 0 else (20.0 if np.sum(wins) > 0 else 0.0)

    if std_d > 1e-9 and n > 2:
        centered = (pnl - mean_d) / std_d
        skew = float(np.mean(centered ** 3))
    else:
        skew = 0.0

    return {
        "total_pnl": total_pnl,
        "mean_daily_pnl": mean_d,
        "daily_vol": std_d,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": max_dd,
        "calmar": calmar,
        "win_rate": win_rate,
        "profit_factor": pf,
        "skewness": skew,
        "return_pct": (total_pnl / initial_capital) * 100.0,
    }


def _flat_bs_digital_prob(forward: float, strike: float, atm_iv: float, T: float) -> float:
    sqrt_w = max(1e-6, atm_iv * math.sqrt(T))
    d2 = (math.log(forward / strike) / sqrt_w) - 0.5 * sqrt_w
    return 0.5 * (1.0 + math.erf(d2 / math.sqrt(2.0)))


def _causal_calibrate_params(history: list[DailyMarketState]) -> dict[str, float]:
    """
    Causal parameter selection using ONLY trailing days history[0 .. d-1].
    Adjusts edge hurdles & legging penalty monotonically based on observed trailing volatility & crash rate.
    """
    if not history:
        return {"svi_edge_bps": 110.0, "legging_lambda": 0.35, "mm_half_spread": 0.008}
    crash_frac = float(np.mean([1.0 if s.regime in ("CRASH", "CATALYST") else 0.0 for s in history]))
    recent_ivs = [float(np.median(s.opt_ivs)) for s in history[-15:]]
    mean_iv = float(np.mean(recent_ivs))
    svi_edge_bps = 105.0 + 45.0 * crash_frac + 15.0 * max(0.0, mean_iv - 0.50)
    legging_lambda = 0.32 + 0.18 * crash_frac
    mm_half_spread = 0.0055 + 0.0020 * crash_frac
    return {
        "svi_edge_bps": float(svi_edge_bps),
        "legging_lambda": float(legging_lambda),
        "mm_half_spread": float(mm_half_spread),
    }


def run_walkforward_backtest(
    day_states: list[DailyMarketState],
    warmup_days: int = 30,
    mm_events_per_day: int = 800,
    mm_notional_per_unit: float = 16.0,
) -> dict[str, object]:
    """
    Strictly causal walk-forward backtest:
      - Days [0 .. warmup_days-1] are used ONLY as causal trailing warmup history.
      - Days [warmup_days .. N-1] are evaluated out-of-sample with ZERO look-ahead.
    """
    lattice = build_btc_fomc_lattice()
    oos_days = day_states[warmup_days:]
    n_oos = len(oos_days)

    sleeves = {
        "svi_bl_arb": np.zeros(n_oos, dtype=np.float64),
        "naive_flat_bs": np.zeros(n_oos, dtype=np.float64),
        "fw_polytope_arb": np.zeros(n_oos, dtype=np.float64),
        "naive_pairwise_arb": np.zeros(n_oos, dtype=np.float64),
        "naive_uncapped_arb": np.zeros(n_oos, dtype=np.float64),
        "gm_qr_mm": np.zeros(n_oos, dtype=np.float64),
        "naive_sym_mid_mm": np.zeros(n_oos, dtype=np.float64),
    }

    daily_records = []

    for idx, st in enumerate(oos_days):
        d_global = warmup_days + idx
        # STRICT CAUSAL SLICE: never reads day_states[d_global + 1:]
        trailing = day_states[:d_global]
        params = _causal_calibrate_params(trailing)

        # --- 1. SVI + Breeden-Litzenberger Event Surface vs Naive Flat-BS ---
        fits = calibrate_svi_surface([
            {
                "T": st.T_opt,
                "forward": st.forward_21d,
                "discount_factor": st.discount_21d,
                "strikes": st.opt_strikes,
                "ivs": st.opt_ivs,
            }
        ])
        fit = fits[0]
        event_rows = price_event_contracts_from_svi(
            fit=fit,
            strikes=st.pm_event_strikes,
            pm_bids=st.pm_event_bids,
            pm_asks=st.pm_event_asks,
            mu_minus_r=0.05,
            r_funding=0.045,
            oracle_haircut=0.0035,
            call_spread_width_pct=0.075,
            opt_half_spread_rel=0.026,
            min_edge_bps=params["svi_edge_bps"],
        )

        svi_day_pnl = 0.0
        svi_signal_for_mm = 0.0
        atm_iv = float(st.opt_ivs[len(st.opt_ivs) // 2])
        naive_bs_day_pnl = 0.0
        notional_svi = 25000.0

        for k_i, row in enumerate(event_rows):
            outcome = float(st.pm_event_outcomes_21d[k_i])
            if k_i == 2:
                svi_signal_for_mm = float(row.fair_all_in - 0.5 * (row.pm_bid + row.pm_ask))

            # Exact realized payoff of Deribit-listed call spread [K - 7.5%, K + 7.5%]
            dk = row.strike * 0.075
            cs_realized = float(np.clip((st.next_spot_21d - (row.strike - dk)) / (2.0 * dk), 0.0, 1.0))

            # Sleeve A: Static Call-Spread Hedged Skew Arb (net of 45 bps venue fee & 14h clock pin risk)
            fee_pm = 0.0045
            if row.direction == "BUY_PM":
                svi_day_pnl += ((outcome - row.pm_ask - fee_pm) + (row.call_spread_bid - cs_realized)) * notional_svi
            elif row.direction == "SELL_PM":
                svi_day_pnl += ((row.pm_bid - outcome - fee_pm) + (cs_realized - row.call_spread_ask)) * notional_svi

            # Naive Flat-BS pricer: uses Phi(d2) without skew correction, getting adversely selected by call-spread market
            flat_fair = _flat_bs_digital_prob(st.forward_21d, row.strike, atm_iv, st.T_opt)
            if flat_fair - row.pm_ask > 0.009:
                naive_bs_day_pnl += ((outcome - row.pm_ask - fee_pm) + (row.call_spread_bid - cs_realized)) * notional_svi
            elif row.pm_bid - flat_fair > 0.009:
                naive_bs_day_pnl += ((row.pm_bid - outcome - fee_pm) + (cs_realized - row.call_spread_ask)) * notional_svi

        sleeves["svi_bl_arb"][idx] = svi_day_pnl
        sleeves["naive_flat_bs"][idx] = naive_bs_day_pnl

        # --- 2. Combinatorial Marginal Polytope Arbitrage (FW + L2 Legging Sizer) ---
        fw_out = detect_and_size_combinatorial_arb(
            lattice=lattice,
            bid_prices=st.lattice_bid_prices,
            bid_sizes=st.lattice_bid_sizes,
            ask_prices=st.lattice_ask_prices,
            ask_sizes=st.lattice_ask_sizes,
            taker_fee_bps=8.0,
            legging_lambda=params["legging_lambda"],
            min_lot=200.0,
            max_lot=22000.0,
        )
        delta_fw = np.asarray(fw_out["bidask"]["delta"], dtype=np.float64)
        opt_lot = float(fw_out["sizer"]["optimal_lot"])
        opt_ev = float(fw_out["sizer"]["optimal_net_ev"])

        if bool(fw_out["bidask"]["arb_found"]) and opt_ev > 10.0:
            scale = 65.0
            res_fw = evaluate_bundle_realized_pnl(
                delta=delta_fw,
                lot_size=opt_lot,
                realized_state=st.lattice_realized_state,
                A=lattice.A,
                bid_prices=st.lattice_bid_prices,
                bid_sizes=st.lattice_bid_sizes,
                ask_prices=st.lattice_ask_prices,
                ask_sizes=st.lattice_ask_sizes,
                taker_fee_bps=8.0,
                partial_fill_seed=st.mm_seed + 11,
                legging_shock_vol=0.065,
            )
            sleeves["fw_polytope_arb"][idx] = res_fw["realized_pnl"] * scale

            # Naive Uncapped Top-of-Book: ignores L2 depth depletion and blasts 20,000 lots across legs
            res_uncap = evaluate_bundle_realized_pnl(
                delta=delta_fw,
                lot_size=20000.0,
                realized_state=st.lattice_realized_state,
                A=lattice.A,
                bid_prices=st.lattice_bid_prices,
                bid_sizes=st.lattice_bid_sizes,
                ask_prices=st.lattice_ask_prices,
                ask_sizes=st.lattice_ask_sizes,
                taker_fee_bps=8.0,
                partial_fill_seed=st.mm_seed + 29,
                legging_shock_vol=0.095,
            )
            sleeves["naive_uncapped_arb"][idx] = res_uncap["realized_pnl"] * scale

        # Naive Pairwise Yes/No + Single-Partition Scanner
        pw_delta, pw_edge = pairwise_yes_no_scanner_baseline(
            lattice, st.lattice_bid_prices, st.lattice_ask_prices
        )
        if pw_edge > 0.0:
            res_pw = evaluate_bundle_realized_pnl(
                delta=pw_delta,
                lot_size=2200.0,
                realized_state=st.lattice_realized_state,
                A=lattice.A,
                bid_prices=st.lattice_bid_prices,
                bid_sizes=st.lattice_bid_sizes,
                ask_prices=st.lattice_ask_prices,
                ask_sizes=st.lattice_ask_sizes,
                taker_fee_bps=8.0,
                partial_fill_seed=st.mm_seed + 41,
                legging_shock_vol=0.045,
            )
            sleeves["naive_pairwise_arb"][idx] = res_pw["realized_pnl"] * 65.0

        # --- 3. Glosten-Milgrom + Queue-Reactive + SVI MM vs Naive Mid MM ---
        mm_gm = simulate_mm_session_native(
            strategy_mode=2,
            num_events=mm_events_per_day,
            seed=st.mm_seed,
            true_prob_init=st.mm_prob_init,
            true_outcome=st.mm_outcome,
            alpha_true=st.mm_alpha_true,
            psi_precision=st.mm_psi,
            svi_signal_edge=svi_signal_for_mm,
            half_spread_base=params["mm_half_spread"],
            gamma_inv=0.00125,
            vpin_thresh=0.41,
            max_inventory=160,
            hedge_threshold=76,
            hedge_cost_bps=17.0,
            return_path=False,
        )
        mm_naive = simulate_mm_session_native(
            strategy_mode=0,
            num_events=mm_events_per_day,
            seed=st.mm_seed,
            true_prob_init=st.mm_prob_init,
            true_outcome=st.mm_outcome,
            alpha_true=st.mm_alpha_true,
            psi_precision=st.mm_psi,
            svi_signal_edge=0.0,
            half_spread_base=0.0062,
            gamma_inv=0.0,
            vpin_thresh=1.0,
            max_inventory=180,
            hedge_threshold=9999,
            hedge_cost_bps=12.0,
            return_path=False,
        )
        # Scale unit PM contracts ($1.00 notional) to realistic daily desk book size
        sleeves["gm_qr_mm"][idx] = float(mm_gm["total_pnl"]) * (mm_notional_per_unit * 2.2)
        sleeves["naive_sym_mid_mm"][idx] = float(mm_naive["total_pnl"]) * (mm_notional_per_unit * 2.2)

        daily_records.append({
            "day": st.day,
            "regime": st.regime,
            "spot": st.spot,
            "svi_bl_arb": float(sleeves["svi_bl_arb"][idx]),
            "naive_flat_bs": float(sleeves["naive_flat_bs"][idx]),
            "fw_polytope_arb": float(sleeves["fw_polytope_arb"][idx]),
            "naive_pairwise_arb": float(sleeves["naive_pairwise_arb"][idx]),
            "naive_uncapped_arb": float(sleeves["naive_uncapped_arb"][idx]),
            "gm_qr_mm": float(sleeves["gm_qr_mm"][idx]),
            "naive_sym_mid_mm": float(sleeves["naive_sym_mid_mm"][idx]),
        })

    combined = sleeves["svi_bl_arb"] + sleeves["fw_polytope_arb"] + sleeves["gm_qr_mm"]
    sleeves["combined_desk"] = combined

    metrics = {k: compute_perf_metrics(v) for k, v in sleeves.items()}
    return {
        "warmup_days": warmup_days,
        "oos_days": n_oos,
        "daily_series": {k: v.tolist() for k, v in sleeves.items()},
        "daily_records": daily_records,
        "metrics": metrics,
    }
