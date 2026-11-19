"""End-to-end Polysurface execution pipeline: native benchmarks, empirical validation, 60d OOS backtest & HTML5 cockpit."""

from __future__ import annotations

import json
from pathlib import Path
import time
import platform
import scipy
import numpy as np

from polysurface.backtest import run_walkforward_backtest
from polysurface.combinatorial_arb import (
    build_btc_fomc_lattice,
    detect_and_size_combinatorial_arb,
    solve_kl_bregman_slsqp_reference,
)
from polysurface.data_connector import (
    ARTIFACTS_DIR,
    ensure_empirical_datasets,
    load_empirical_lattice_book,
    load_empirical_options_slices,
)
from polysurface.export_dashboard import export_html_cockpit
from polysurface.live_market_study import analyze_real_live_bundle
from polysurface.market_maker import run_mm_comparison_c_l3
from polysurface.native import (
    fw_kl_bregman_native,
    run_lob_benchmark_native,
    svi_evaluate_grid_native,
)
from polysurface.risk_greeks import compute_desk_greeks_and_stress
from polysurface.simulator import generate_90d_market_world
from polysurface.svi_surface import (
    SviSliceFit,
    calibrate_svi_surface,
    compute_physical_survival_esscher,
    price_event_contracts_from_svi,
)


def run_all() -> dict[str, object]:
    ROOT = Path(__file__).resolve().parents[2]
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    ensure_empirical_datasets()

    # 1. C++20 Native Benchmarks
    print("[1/5] Running C++20 Intrusive L3 LOB 5,000,000-message hardware benchmark...")
    lob_runs = [run_lob_benchmark_native(5_000_000, 20261117) for _ in range(5)]
    lob_bench = sorted(lob_runs, key=lambda r: r["msgs_per_sec"])[len(lob_runs) // 2]
    lob_bench["throughput_runs"] = [r["msgs_per_sec"] for r in lob_runs]
    lob_bench["platform"] = f"{platform.system()} {platform.machine()}"

    print("[2/5] Benchmarking C++20 SVI+BL 200-strike grid & Frank-Wolfe vs SciPy SLSQP...")
    k200 = np.linspace(60000.0, 140000.0, 200, dtype=np.float64)
    t_svi0 = time.perf_counter()
    for _ in range(1000):
        svi_evaluate_grid_native(0.0235, 0.118, -0.28, 0.014, 0.23, 30.0 / 365.0, 92450.0, k200, 0.996)
    svi_200_us = ((time.perf_counter() - t_svi0) * 1e6) / 1000.0

    lattice = build_btc_fomc_lattice()
    lat_book = load_empirical_lattice_book()
    q_mid_emp = 0.5 * (lat_book["bid_prices"][:, 0] + lat_book["ask_prices"][:, 0])

    # Run FW Away-Step/Pairwise multiple times for stable microsecond reading + gap history
    fw_away = fw_kl_bregman_native(
        lattice.A, q_mid_emp, max_iters=500, tol_gap=1e-9, use_away_step=True, record_history=True
    )
    fw_std = fw_kl_bregman_native(
        lattice.A, q_mid_emp, max_iters=500, tol_gap=1e-9, use_away_step=False, record_history=True
    )
    fw_times = [
        float(fw_kl_bregman_native(lattice.A, q_mid_emp, max_iters=500, tol_gap=1e-9, use_away_step=True)["elapsed_us"])
        for _ in range(25)
    ]
    fw_us_median = float(np.median(fw_times))

    slsqp_times = []
    slsqp_ref = {}
    for _ in range(5):
        slsqp_ref = solve_kl_bregman_slsqp_reference(lattice.A, q_mid_emp)
        slsqp_times.append(float(slsqp_ref["elapsed_us"]))
    slsqp_us_median = float(np.median(slsqp_times))

    # 2. Empirical Deribit SVI Surface Calibration & Breeden-Litzenberger Pricing
    print("[3/5] Calibrating arbitrage-free 3-expiry SVI surface on generated option fixtures...")
    emp_slices = load_empirical_options_slices()
    fits = calibrate_svi_surface(emp_slices)

    emp_slice_outputs = []
    events_30d_rows = []
    for idx, (sl, fit) in enumerate(zip(emp_slices, fits)):
        dense_k = np.linspace(fit.forward * 0.62, fit.forward * 1.45, 95, dtype=np.float64)
        ev = svi_evaluate_grid_native(
            fit.a, fit.b, fit.rho, fit.m, fit.sigma, fit.T, fit.forward, dense_k, fit.discount_factor
        )
        p_phys = compute_physical_survival_esscher(fit, dense_k, mu_minus_r=0.10)
        emp_slice_outputs.append({
            "expiry_days": int(sl["expiry_days"]),
            "T": float(fit.T),
            "forward": float(fit.forward),
            "a": float(fit.a),
            "b": float(fit.b),
            "rho": float(fit.rho),
            "m": float(fit.m),
            "sigma": float(fit.sigma),
            "min_durrleman_g": float(fit.min_durrleman_g),
            "rmse_iv_bps": float(fit.rmse_iv_bps),
            "obs_strikes": sl["strikes"].tolist(),
            "obs_ivs": sl["ivs"].tolist(),
            "pm_bids": sl["pm_bids"].tolist(),
            "pm_asks": sl["pm_asks"].tolist(),
            "dense_strikes": dense_k.tolist(),
            "dense_iv": ev["implied_vol"].tolist(),
            "dense_g": ev["durrleman_g"].tolist(),
            "dense_bl_density": ev["bl_density"].tolist(),
            "dense_bl_survival": ev["bl_survival_prob"].tolist(),
            "dense_bs_digital": ev["bs_flat_digital"].tolist(),
            "dense_skew_corr": ev["skew_correction"].tolist(),
            "dense_p_physical": p_phys.tolist(),
        })
        if int(sl["expiry_days"]) == 30 or idx == 1:
            breakdowns = price_event_contracts_from_svi(
                fit,
                sl["strikes"],
                sl["pm_bids"],
                sl["pm_asks"],
                mu_minus_r=0.06,
                r_funding=0.045,
                oracle_haircut=0.0035,
                call_spread_width_pct=0.04,
                opt_half_spread_rel=0.015,
                min_edge_bps=80.0,
            )
            events_30d_rows = [
                {
                    "strike": r.strike,
                    "bs_flat_digital": r.bs_flat_digital,
                    "skew_correction": r.skew_correction,
                    "bl_q_digital": r.bl_q_digital,
                    "p_physical_digital": r.p_physical_digital,
                    "drift_adjustment": r.drift_adjustment,
                    "fair_all_in": r.fair_all_in,
                    "call_spread_bid": r.call_spread_bid,
                    "call_spread_ask": r.call_spread_ask,
                    "pm_bid": r.pm_bid,
                    "pm_ask": r.pm_ask,
                    "edge_bps": r.edge_bps,
                    "direction": r.direction,
                }
                for r in breakdowns
            ]

    # 3. Empirical 24-Contract Combinatorial Polytope Arbitrage + L2 Legging Sizer
    emp_arb = detect_and_size_combinatorial_arb(
        lattice=lattice,
        bid_prices=lat_book["bid_prices"],
        bid_sizes=lat_book["bid_sizes"],
        ask_prices=lat_book["ask_prices"],
        ask_sizes=lat_book["ask_sizes"],
        taker_fee_bps=8.0,
        legging_lambda=0.35,
        min_lot=25.0,
        max_lot=3500.0,
    )

    # 4. C++20 L3 Microstructure Glosten-Milgrom Session Comparison
    print("[4/5] Running C++20 Intrusive L3 Glosten-Milgrom catalyst microstructure comparison...")
    mm_comp = run_mm_comparison_c_l3(
        num_events=900,
        seed=202699,
        true_prob_init=0.52,
        true_outcome=1,
        alpha_true=0.38,
        psi_precision=0.90,
        svi_signal_edge=0.032,
        half_spread_base=0.0062,
        gamma_inv=0.0014,
        vpin_thresh=0.40,
        max_inventory=160,
        hedge_threshold=70,
        hedge_cost_bps=12.0,
    )
    mm_serial = {}
    for k, v in mm_comp.items():
        mm_serial[k] = {
            kk: (vv.tolist() if isinstance(vv, np.ndarray) else vv)
            for kk, vv in v.items()
        }

    # 5. Strict Zero-Leakage 90-Day (60d OOS) Walk-Forward Backtest + Live Validation + Desk Greeks
    print("[5/5] Executing 90-day (60d OOS) synthetic strategy comparison + live mainnet & Greeks analysis...")
    day_states = generate_90d_market_world(n_days=90, seed=20261117)
    bt = run_walkforward_backtest(day_states, warmup_days=30, mm_events_per_day=800)
    live_validation = analyze_real_live_bundle()

    # Anchor Event-Vol Desk Greeks & Stress Matrix on live Deribit 25DEC26 slice when available
    desk_fit = fits[1]
    if live_validation.get("available") and live_validation.get("deribit", {}).get("calibrated_slices"):
        sl_list = live_validation["deribit"]["calibrated_slices"]
        ref_sl = next((s for s in sl_list if s.get("expiry_code") == "25DEC26"), sl_list[-2 if len(sl_list) >= 2 else 0])
        desk_fit = SviSliceFit(
            T=float(ref_sl["T"]),
            forward=float(ref_sl["forward"]),
            discount_factor=1.0,
            a=float(ref_sl["a"]),
            b=float(ref_sl["b"]),
            rho=float(ref_sl["rho"]),
            m=float(ref_sl["m"]),
            sigma=float(ref_sl["sigma"]),
            min_durrleman_g=float(ref_sl["min_durrleman_g"]),
            rmse_iv_bps=float(ref_sl["rmse_iv_bps"]),
        )
    desk_risk_greeks = compute_desk_greeks_and_stress(desk_fit, notional_per_leg=100_000.0, call_spread_width_pct=0.04)

    cum_series = {}
    dd_series = {}
    for name, arr in bt["daily_series"].items():
        a = np.asarray(arr, dtype=np.float64)
        c = np.cumsum(a)
        pk = np.maximum.accumulate(np.insert(c, 0, 0.0))[1:]
        cum_series[name] = c.tolist()
        dd_series[name] = (c - pk).tolist()

    results: dict[str, object] = {
        "meta": {
            "project": "Polysurface",
            "version": "1.0.0",
            "scipy_version": scipy.__version__,
            "numpy_version": np.__version__,
            "python_version": platform.python_version(),
            "simulation_seed": 20261117,
            "provenance": {"live_market_validation": "Archived sequential REST capture",
                           "walkforward_backtest": "Synthetic entry-day settlement cohorts",
                           "empirical_svi": "Generated CSV fixture",
                           "empirical_lattice": "Generated CSV fixture"},
            "warmup_days": 30,
            "oos_days": 60,
            "initial_capital": 1_000_000.0,
        },
        "benchmarks": {
            "lob": lob_bench,
            "svi_200_us": float(svi_200_us),
            "svi_ns_per_strike": float(svi_200_us * 1000.0 / 200.0),
            "frank_wolfe": {
                "fw_away_us": fw_us_median,
                "fw_away_iters": int(fw_away["iterations"]),
                "fw_away_kl": float(fw_away["kl_divergence"]),
                "fw_away_gap": float(fw_away["dual_gap"]),
                "fw_away_gap_history": np.asarray(fw_away["gap_history"], dtype=np.float64).tolist(),
                "fw_std_iters": int(fw_std["iterations"]),
                "fw_std_kl": float(fw_std["kl_divergence"]),
                "fw_std_gap": float(fw_std["dual_gap"]),
                "fw_std_gap_history": np.asarray(fw_std["gap_history"], dtype=np.float64).tolist(),
                "slsqp_us": slsqp_us_median,
                "slsqp_kl": float(slsqp_ref["kl_divergence"]),
                "kl_parity_abs_diff": float(abs(float(fw_away["kl_divergence"]) - float(slsqp_ref["kl_divergence"]))),
                "speedup_vs_slsqp": float(slsqp_us_median / max(1e-6, fw_us_median)),
            },
        },
        "empirical_svi": {
            "spot": 92450.0,
            "slices": emp_slice_outputs,
            "events_30d": events_30d_rows,
        },
        "empirical_lattice": {
            "names": lattice.names,
            "btc_brackets": lattice.btc_brackets,
            "fomc_outcomes": lattice.fomc_outcomes,
            "A": lattice.A.tolist(),
            "bid_0": lat_book["bid_prices"][:, 0].tolist(),
            "ask_0": lat_book["ask_prices"][:, 0].tolist(),
            "q_mid": q_mid_emp.tolist(),
            "mu_kl": np.asarray(emp_arb["kl"]["mu"], dtype=np.float64).tolist(),
            "mu_bidask": np.asarray(emp_arb["bidask"]["mu"], dtype=np.float64).tolist(),
            "delta_arb": np.asarray(emp_arb["bidask"]["delta"], dtype=np.float64).tolist(),
            "state_payouts": np.asarray(emp_arb["bidask"]["state_payout"], dtype=np.float64).tolist(),
            "min_state_payout": float(emp_arb["bidask"]["min_state_payout"]),
            "l2_violation": float(emp_arb["bidask"]["l2_violation"]),
            "unit_payoff_floor": float(emp_arb["unit_payoff_floor"]),
            "sizer_curve": {
                "optimal_lot": float(emp_arb["sizer"]["optimal_lot"]),
                "optimal_net_ev": float(emp_arb["sizer"]["optimal_net_ev"]),
                "lots": np.asarray(emp_arb["sizer"]["lots"], dtype=np.float64).tolist(),
                "net_ev": np.asarray(emp_arb["sizer"]["net_ev"], dtype=np.float64).tolist(),
                "gross_edge": np.asarray(emp_arb["sizer"]["gross_edge"], dtype=np.float64).tolist(),
                "slippage_cost": np.asarray(emp_arb["sizer"]["slippage_cost"], dtype=np.float64).tolist(),
                "legging_penalty": np.asarray(emp_arb["sizer"]["legging_penalty"], dtype=np.float64).tolist(),
            },
        },
        "mm_microstructure": mm_serial,
        "desk_risk_greeks": desk_risk_greeks,
        "live_market_validation": live_validation,
        "walkforward_backtest": {
            "metrics": bt["metrics"],
            "daily_records": bt["daily_records"],
            "daily_series": bt["daily_series"],
            "cumulative_series": cum_series,
            "drawdown_series": dd_series,
        },
    }

    out_json = ARTIFACTS_DIR / "latest_results.json"
    out_json.write_text(json.dumps(results, indent=2))
    print(f"Saved full results -> {out_json}")

    docs_path, dash_path = export_html_cockpit(results, ROOT)
    print(f"Generated zero-CDN 5-tab cockpit -> {docs_path} & {dash_path}")
    return results


if __name__ == "__main__":
    run_all()
