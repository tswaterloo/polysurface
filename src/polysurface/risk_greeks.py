"""Event-Volatility Desk Greeks (Pin Gamma, Skew-Vanna, Parallel Vega) & Cross-Venue Stress Matrix."""

from __future__ import annotations

import math
import numpy as np

from polysurface.native import svi_evaluate_grid_native
from polysurface.svi_surface import SviSliceFit


def _eval_bl_prob(fit: SviSliceFit, forward: float, strike: float, rho_shift: float = 0.0, vol_shift: float = 0.0) -> float:
    """Evaluate SVI Breeden-Litzenberger survival probability under stressed forward, rho, and vol."""
    k = math.log(max(1.0, strike) / max(1.0, forward))
    rho_s = float(np.clip(fit.rho + rho_shift, -0.95, 0.95))
    dx = k - fit.m
    root = math.sqrt(dx * dx + fit.sigma * fit.sigma)
    w_base = max(1e-7, fit.a + fit.b * (rho_s * dx + root))
    iv_base = math.sqrt(w_base / fit.T)
    if abs(vol_shift) > 1e-12:
        iv_new = max(0.05, iv_base + vol_shift)
        # Preserve local slope dw/dk while shifting level a equivalently
        w_atm_shift = (iv_new * iv_new - iv_base * iv_base) * fit.T
        a_eff = fit.a + w_atm_shift
    else:
        a_eff = fit.a

    ev = svi_evaluate_grid_native(
        float(a_eff),
        float(fit.b),
        rho_s,
        float(fit.m),
        float(fit.sigma),
        float(fit.T),
        float(forward),
        np.array([strike], dtype=np.float64),
        1.0,
    )
    return float(ev["bl_survival_prob"][0])


def _eval_call_spread_val(
    fit: SviSliceFit,
    forward: float,
    strike: float,
    width_pct: float = 0.04,
    rho_shift: float = 0.0,
    vol_shift: float = 0.0,
) -> float:
    """Value static Deribit tight vertical call spread [K - dK, K + dK] / (2 * dK)."""
    dk = strike * width_pct
    k_lo = max(1.0, strike - dk)
    k_hi = strike + dk
    rho_s = float(np.clip(fit.rho + rho_shift, -0.95, 0.95))

    w_atm_shift = 0.0
    if abs(vol_shift) > 1e-12:
        ev0 = svi_evaluate_grid_native(
            fit.a, fit.b, rho_s, fit.m, fit.sigma, fit.T, forward, np.array([strike], dtype=np.float64), 1.0
        )
        iv0 = float(ev0["implied_vol"][0])
        iv1 = max(0.05, iv0 + vol_shift)
        w_atm_shift = (iv1 * iv1 - iv0 * iv0) * fit.T

    c_vals = svi_evaluate_grid_native(
        float(fit.a + w_atm_shift),
        float(fit.b),
        rho_s,
        float(fit.m),
        float(fit.sigma),
        float(fit.T),
        float(forward),
        np.array([k_lo, k_hi], dtype=np.float64),
        1.0,
    )["call_price"]
    return float(np.clip((c_vals[0] - c_vals[1]) / (2.0 * dk), 0.0, 1.0))


def compute_desk_greeks_and_stress(
    fit: SviSliceFit,
    notional_per_leg: float = 100_000.0,
    call_spread_width_pct: float = 0.04,
) -> dict[str, object]:
    """
    Compute finite-difference & analytical Event-Vol Desk Greeks and a 5-scenario
    Cross-Venue Tail Stress Matrix for an active 3-strike binary book:
      Book: +$100k Long 0.96*F Binary, +$100k Long 1.00*F ATM Binary, -$100k Short 1.04*F Binary
      Comparing: (1) Unhedged PM Digital Book vs (2) Deribit Call-Spread Hedged Book (90% hedge ratio).
    """
    f0 = float(fit.forward)
    k_legs = [
        round(f0 * 0.96 / 250.0) * 250.0,
        round(f0 * 1.00 / 250.0) * 250.0,
        round(f0 * 1.04 / 250.0) * 250.0,
    ]
    signs = [1.0, 1.0, -1.0]
    hedge_ratio = 0.90  # residual 10% represents discrete strike spacing / BRTI clock mismatch

    def book_val(fwd: float, rho_shift: float = 0.0, vol_shift: float = 0.0) -> tuple[float, float]:
        unhedged = 0.0
        hedged = 0.0
        for sgn, k_i in zip(signs, k_legs):
            p_bin = _eval_bl_prob(fit, fwd, k_i, rho_shift=rho_shift, vol_shift=vol_shift)
            p_cs = _eval_call_spread_val(
                fit, fwd, k_i, width_pct=call_spread_width_pct, rho_shift=rho_shift, vol_shift=vol_shift
            )
            unhedged += sgn * notional_per_leg * p_bin
            hedged += sgn * notional_per_leg * (p_bin - hedge_ratio * p_cs)
        return unhedged, hedged

    base_u, base_h = book_val(f0)
    ds = 1000.0
    up_u, up_h = book_val(f0 + ds)
    dn_u, dn_h = book_val(f0 - ds)

    # Central finite differences: Delta ($ / +$1k spot) & Gamma ($ / ($1k)^2)
    delta_1k_u = (up_u - dn_u) / 2.0
    delta_1k_h = (up_h - dn_h) / 2.0
    gamma_1k2_u = up_u - 2.0 * base_u + dn_u
    gamma_1k2_h = up_h - 2.0 * base_h + dn_h

    # Parallel Vega ($ / +1 vol pt) & SVI Skew-Vanna ($ / -0.05 rho shock)
    v_up_u, v_up_h = book_val(f0, vol_shift=+0.01)
    v_dn_u, v_dn_h = book_val(f0, vol_shift=-0.01)
    vega_1v_u = 0.5 * (v_up_u - v_dn_u)
    vega_1v_h = 0.5 * (v_up_h - v_dn_h)

    r_neg_u, r_neg_h = book_val(f0, rho_shift=-0.05)
    skew_vanna_neg005_u = r_neg_u - base_u
    skew_vanna_neg005_h = r_neg_h - base_h

    # Exact ATM single-strike analytical Pin Gamma & dP/d_rho sign check around k_atm = k_legs[1]
    k_atm = k_legs[1]
    atm_rho_plus = _eval_bl_prob(fit, k_atm, k_atm, rho_shift=+0.05)
    atm_rho_minus = _eval_bl_prob(fit, k_atm, k_atm, rho_shift=-0.05)
    atm_dp_drho_per_01 = (atm_rho_plus - atm_rho_minus) / 1.0  # per +0.10 rho -> must be negative!

    # Digital gamma sign flip around single strike k_atm (below strike +gamma, above strike -gamma)
    pin_profile = []
    for rel in np.linspace(0.92, 1.08, 17):
        s_g = k_atm * float(rel)
        p_0 = _eval_bl_prob(fit, s_g, k_atm)
        p_up = _eval_bl_prob(fit, s_g + 500.0, k_atm)
        p_dn = _eval_bl_prob(fit, s_g - 500.0, k_atm)
        g_pin = (p_up - 2.0 * p_0 + p_dn) * notional_per_leg * 4.0  # per ($1k)^2
        pin_profile.append({
            "spot": float(s_g),
            "moneyness_pct": float((s_g / k_atm - 1.0) * 100.0),
            "survival_prob": float(p_0),
            "pin_gamma_usd_per_1k2": float(g_pin),
        })

    # 5-Scenario Cross-Venue Tail Stress Matrix
    scenarios = []
    # Scenario 1: -12% Liquidation Cascade + Put Skew Spike
    s1_u, s1_h = book_val(f0 * 0.88, rho_shift=-0.20, vol_shift=+0.18)
    scenarios.append({
        "name": "1. BTC -12% Cascade + Put Skew Spike",
        "shock_spec": "dS=-12%, d(rho)=-0.20, dIV=+18v",
        "unhedged_pnl": float(s1_u - base_u),
        "hedged_pnl": float(s1_h - base_h),
        "dominant_greek": "Spot Binary Delta + Skew-Vanna",
    })
    # Scenario 2: +10% ETF Squeeze + Call Wing Bid
    s2_u, s2_h = book_val(f0 * 1.10, rho_shift=+0.15, vol_shift=+0.10)
    scenarios.append({
        "name": "2. BTC +10% Spot ETF Squeeze",
        "shock_spec": "dS=+10%, d(rho)=+0.15, dIV=+10v",
        "unhedged_pnl": float(s2_u - base_u),
        "hedged_pnl": float(s2_h - base_h),
        "dominant_greek": "Short Wing Call Delta Compression",
    })
    # Scenario 3: 14h Clock-Basis Whipsaw (Deribit 08Z settles at K_atm, then Kalshi 22Z reverses -3.5%)
    cs_mid_pin = _eval_call_spread_val(fit, k_atm, k_atm, width_pct=call_spread_width_pct)
    dk_atm = k_atm * call_spread_width_pct
    pm_entry_atm = _eval_bl_prob(fit, f0, k_atm)
    whipsaw_unhedged = (0.0 - pm_entry_atm) * notional_per_leg
    # Deribit 08Z call spread expired at S = k_atm (pays 0.50 -> net 0 vs entry), leaving the
    # 14h naked perp-delta proxy (~0.50 * notional) exposed across the -3.5% cash-hour reversal:
    cs_pay_der = float(np.clip((k_atm - (k_atm - dk_atm)) / (2.0 * dk_atm), 0.0, 1.0))
    whipsaw_hedged = whipsaw_unhedged + hedge_ratio * (cs_mid_pin - cs_pay_der) * notional_per_leg
    scenarios.append({
        "name": "3. 14h Clock-Gap Whipsaw (08Z Pin -> 22Z -3.5%)",
        "shock_spec": "Deribit settles @ K, Kalshi settles -3.5% lower",
        "unhedged_pnl": float(whipsaw_unhedged),
        "hedged_pnl": float(whipsaw_hedged),
        "dominant_greek": "Non-Coincident Expiry Basis Risk",
    })
    # Scenario 4: ATM Terminal Pin Corridor [K - $250, K + $250]
    # Long 100k digital settles 1.0 above vs 0.0 below while short Deribit CS [K-4%, K+4%] settles ~0.50!
    pin_worst_u = -pm_entry_atm * notional_per_leg
    pin_hedged = (0.0 - pm_entry_atm + hedge_ratio * (cs_mid_pin - np.clip(0.5 - 150.0 / (2 * dk_atm), 0, 1))) * notional_per_leg
    scenarios.append({
        "name": "4. Terminal Pin Corridor (Spot = K_atm - $150)",
        "shock_spec": "Digital settles $0 while [K-4%, K+4%] spread settles on its linear ramp",
        "unhedged_pnl": float(pin_worst_u),
        "hedged_pnl": float(pin_hedged),
        "dominant_greek": "Discrete Call-Spread Pin Risk",
    })
    # Scenario 5: Kalshi BRTI vs Deribit Index 45 bps Settlement Basis Dislocation
    s5_base_p = _eval_bl_prob(fit, k_atm, k_atm)
    s5_brti_p = _eval_bl_prob(fit, k_atm * 0.9955, k_atm)
    basis_pnl_u = (s5_brti_p - s5_base_p) * notional_per_leg
    basis_pnl_h = basis_pnl_u  # Deribit index held fixed under a pure BRTI basis shock.
    scenarios.append({
        "name": "5. BRTI vs Deribit Index 45 bps Basis Shock",
        "shock_spec": "60s BRTI TWAP lags perp by -45 bps at close",
        "unhedged_pnl": float(basis_pnl_u),
        "hedged_pnl": float(basis_pnl_h),
        "dominant_greek": "Oracle TWAP Basis Sensitivity",
    })

    for sc in scenarios:
        sc["var_reduction_pct"] = float(
            (1.0 - abs(sc["hedged_pnl"]) / max(1.0, abs(sc["unhedged_pnl"]))) * 100.0
        )

    return {
        "book_description": f"3-Strike Binary Ladder (+100k @ {k_legs[0]:,.0f}, +100k @ {k_legs[1]:,.0f}, -100k @ {k_legs[2]:,.0f}) vs {hedge_ratio*100:.0f}% Deribit Call-Spread Hedge",
        "forward_ref": float(f0),
        "expiry_days": float(fit.T * 365.0),
        "greeks": {
            "unhedged_delta_1k": float(delta_1k_u),
            "hedged_delta_1k": float(delta_1k_h),
            "delta_reduction_pct": float((1.0 - abs(delta_1k_h) / max(1e-6, abs(delta_1k_u))) * 100.0),
            "unhedged_gamma_1k2": float(gamma_1k2_u),
            "hedged_gamma_1k2": float(gamma_1k2_h),
            "unhedged_vega_1v": float(vega_1v_u),
            "hedged_vega_1v": float(vega_1v_h),
            "unhedged_skew_vanna_neg005": float(skew_vanna_neg005_u),
            "hedged_skew_vanna_neg005": float(skew_vanna_neg005_h),
            "atm_dp_drho_per_01": float(atm_dp_drho_per_01),
        },
        "pin_gamma_profile": pin_profile,
        "stress_scenarios": scenarios,
    }
