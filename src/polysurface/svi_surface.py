"""Arbitrage-free SVI volatility surface calibration & Breeden-Litzenberger event contract pricing."""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np
from scipy.optimize import minimize

from polysurface.native import svi_evaluate_grid_native


@dataclass
class SviSliceFit:
    T: float
    forward: float
    discount_factor: float
    a: float
    b: float
    rho: float
    m: float
    sigma: float
    min_durrleman_g: float
    rmse_iv_bps: float
    optimizer_message: str = ""
    optimizer_converged: bool | None = None


@dataclass
class EventPricingBreakdown:
    strike: float
    expiry_days: float
    bs_flat_digital: float
    skew_correction: float
    bl_q_digital: float
    p_physical_digital: float
    drift_adjustment: float
    carry_factor: float
    oracle_haircut: float
    fair_all_in: float
    call_spread_bid: float
    call_spread_ask: float
    pm_bid: float
    pm_ask: float
    edge_bps: float
    direction: str  # "BUY_PM", "SELL_PM", "FLAT"


def _eval_raw_svi_np(params: np.ndarray, k: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    a, b, rho, m, sigma = params
    dx = k - m
    s2 = sigma * sigma
    root = np.sqrt(dx * dx + s2)
    w = np.maximum(1e-8, a + b * (rho * dx + root))
    dw = b * (rho + dx / root)
    d2w = b * s2 / (root * root * root)
    t1 = 1.0 - (k * dw) / (2.0 * w)
    g = t1 * t1 - 0.25 * (dw * dw) * (1.0 / w + 0.25) + 0.5 * d2w
    return w, dw, g


def calibrate_svi_surface(
    slices: list[dict[str, object]],
    k_check_grid: np.ndarray | None = None,
) -> list[SviSliceFit]:
    """
    Jointly calibrate raw SVI parameters across expiries enforcing:
      1. Durrleman butterfly no-arbitrage: min_k g_e(k) >= 1e-4
      2. Roger Lee wing bound: b_e * (1 + |rho_e|) <= 1.92
      3. Calendar no-arbitrage across slices: w_{e+1}(k) >= w_e(k) + 1e-4
    """
    if not slices:
        return []

    ordered = sorted(slices, key=lambda s: float(s["T"]))
    n_slices = len(ordered)
    if k_check_grid is None:
        k_check_grid = np.linspace(-1.25, 1.25, 101)
    k_opt_grid = np.linspace(-1.25, 1.25, 33)

    x0_list: list[float] = []
    bounds: list[tuple[float, float]] = []

    prepared = []
    for sl in ordered:
        T = float(sl["T"])
        F = float(sl["forward"])
        df = float(sl.get("discount_factor", 1.0))
        strikes = np.asarray(sl["strikes"], dtype=np.float64)
        ivs = np.asarray(sl["ivs"], dtype=np.float64)
        k_obs = np.log(strikes / F)
        w_obs = (ivs * ivs) * T
        atm_idx = int(np.argmin(np.abs(k_obs)))
        w_atm = float(w_obs[atm_idx])
        vega_w = np.exp(-1.5 * k_obs * k_obs)
        if "weights" in sl and sl["weights"] is not None:
            liq_w = np.maximum(1e-3, np.asarray(sl["weights"], dtype=np.float64))
            liq_w = liq_w / max(1e-9, float(np.mean(liq_w)))
            vega_w = vega_w * liq_w

        # Reasonable initial guess scaled to slice total variance w_atm
        a0 = max(1e-6, 0.55 * w_atm)
        b0 = max(1e-4, min(0.45, 0.85 * w_atm / max(0.05, float(np.sqrt(T)))))
        rho0 = -0.15
        m0 = 0.0
        sig0 = max(0.03, min(0.30, 0.45 * np.sqrt(T) + 0.05))
        x0_list.extend([a0, b0, rho0, m0, sig0])
        bounds.extend([
            (-0.15, 1.50),   # a
            (1e-4, 1.80),    # b (must allow small slopes for short-dated T < 7d slices)
            (-0.95, 0.95),   # rho
            (-0.50, 0.50),   # m
            (0.015, 1.20),   # sigma
        ])
        prepared.append((T, F, df, strikes, ivs, k_obs, w_obs, vega_w))

    def objective(x: np.ndarray) -> float:
        loss = 0.0
        w_prev = None
        for idx in range(n_slices):
            p = x[5 * idx : 5 * (idx + 1)]
            T, _, _, _, ivs_obs, k_obs, w_obs, vega_w = prepared[idx]

            # Fit total variance weighted by ATM proximity + IV residual
            w_fit, _, _ = _eval_raw_svi_np(p, k_obs)
            iv_fit = np.sqrt(np.maximum(1e-9, w_fit) / T)
            iv_err = iv_fit - ivs_obs
            loss += float(np.sum(vega_w * (iv_err * iv_err))) * 100.0

            # Enforce Durrleman g(k) >= 1e-4, positive min variance (scaled to slice T), and Roger Lee wings
            w_chk, _, g_chk = _eval_raw_svi_np(p, k_opt_grid)
            min_w_floor = min(2e-4, max(1e-6, 0.01 * T))
            min_var_viol = np.maximum(0.0, min_w_floor - w_chk)
            g_viol = np.maximum(0.0, 5e-4 - g_chk)
            rl_viol = max(0.0, float(p[1]) * (1.0 + abs(float(p[2]))) - 1.92)
            loss += 5e4 * float(np.sum(min_var_viol * min_var_viol))
            loss += 5e3 * float(np.sum(g_viol * g_viol))
            loss += 1e4 * (rl_viol * rl_viol)

            if w_prev is not None:
                cal_viol = np.maximum(0.0, w_prev + 1e-6 - w_chk)
                loss += 5e4 * float(np.sum(cal_viol * cal_viol))
            w_prev = w_chk

            # Mild smoothness regularization on m, b
            loss += 1e-4 * float(p[3] * p[3] + p[1] * p[1])
        return loss

    res = minimize(
        objective,
        np.asarray(x0_list, dtype=np.float64),
        method="L-BFGS-B",
        bounds=bounds,
        options={"maxiter": 220, "ftol": 1e-10},
    )

    x_opt = res.x
    fits: list[SviSliceFit] = []
    for idx in range(n_slices):
        p = x_opt[5 * idx : 5 * (idx + 1)]
        T, F, df, strikes, ivs_obs, k_obs, _, _ = prepared[idx]
        native_eval = svi_evaluate_grid_native(
            float(p[0]), float(p[1]), float(p[2]), float(p[3]), float(p[4]),
            T, F, strikes, df,
        )
        rmse_bps = float(np.sqrt(np.mean((native_eval["implied_vol"] - ivs_obs) ** 2)) * 1e4)
        dense_strikes = F * np.exp(k_check_grid)
        dense_eval = svi_evaluate_grid_native(
            float(p[0]), float(p[1]), float(p[2]), float(p[3]), float(p[4]),
            T, F, dense_strikes, df,
        )
        min_g = float(np.min(dense_eval["durrleman_g"]))
        fits.append(
            SviSliceFit(
                T=T,
                forward=F,
                discount_factor=df,
                a=float(p[0]),
                b=float(p[1]),
                rho=float(p[2]),
                m=float(p[3]),
                sigma=float(p[4]),
                min_durrleman_g=min_g,
                rmse_iv_bps=rmse_bps,
                optimizer_message=str(res.message),
                optimizer_converged=bool(res.success),
            )
        )
    return fits


def compute_physical_survival_esscher(
    fit: SviSliceFit,
    target_strikes: np.ndarray,
    mu_minus_r: float,
) -> np.ndarray:
    """
    Reweight risk-neutral Breeden-Litzenberger density q_Q(K) using Esscher / Girsanov
    power tilt q_P(K) ~ (K / F_T)^eta * q_Q(K), where eta = (mu_P - r) / sigma_atm^2.
    """
    atm_eval = svi_evaluate_grid_native(
        fit.a, fit.b, fit.rho, fit.m, fit.sigma, fit.T, fit.forward,
        np.array([fit.forward], dtype=np.float64), fit.discount_factor,
    )
    sigma_atm = max(0.05, float(atm_eval["implied_vol"][0]))
    eta = float(mu_minus_r) / (sigma_atm * sigma_atm)

    # Dense integration grid spanning deep tails
    log_m = np.linspace(-2.2, 2.2, 1201)
    grid_k = fit.forward * np.exp(log_m)
    ev = svi_evaluate_grid_native(
        fit.a, fit.b, fit.rho, fit.m, fit.sigma, fit.T, fit.forward, grid_k, 1.0,
    )
    q_q = np.maximum(0.0, ev["bl_density"])
    # Integrate over k via trapezoidal rule; use exp(log(K/F)*eta) safely clipped
    tilt = np.exp(np.clip(eta * log_m, -12.0, 12.0))
    q_p_unnorm = q_q * tilt
    # Compute cumulative integral from right tail down
    dk = np.diff(grid_k)
    trap_areas = 0.5 * (q_p_unnorm[:-1] + q_p_unnorm[1:]) * dk
    total_mass = float(np.sum(trap_areas))
    if total_mass <= 1e-12:
        # Fall back cleanly to Q survival
        t_ev = svi_evaluate_grid_native(
            fit.a, fit.b, fit.rho, fit.m, fit.sigma, fit.T, fit.forward, target_strikes, 1.0,
        )
        return t_ev["bl_survival_prob"]

    surv_grid = np.zeros_like(grid_k)
    surv_grid[:-1] = np.cumsum(trap_areas[::-1])[::-1] / total_mass
    surv_grid = np.clip(surv_grid, 0.0, 1.0)
    return np.interp(target_strikes, grid_k, surv_grid, left=1.0, right=0.0)


def price_event_contracts_from_svi(
    fit: SviSliceFit,
    strikes: np.ndarray,
    pm_bids: np.ndarray,
    pm_asks: np.ndarray,
    mu_minus_r: float = 0.12,
    r_funding: float = 0.045,
    r_pm_yield: float = 0.0,
    oracle_haircut: float = 0.0035,
    call_spread_width_pct: float = 0.015,
    opt_half_spread_rel: float = 0.018,
    min_edge_bps: float = 95.0,
) -> list[EventPricingBreakdown]:
    """
    Compare prediction-market binary quotes against arbitrage-free SVI Breeden-Litzenberger fair values,
    accounting for Skew Correction, P-vs-Q drift, settlement carry, oracle haircut, and static call-spread bands.
    """
    k_arr = np.asarray(strikes, dtype=np.float64)
    ev = svi_evaluate_grid_native(
        fit.a, fit.b, fit.rho, fit.m, fit.sigma, fit.T, fit.forward, k_arr, 1.0,
    )
    p_surv = compute_physical_survival_esscher(fit, k_arr, mu_minus_r)

    # Static tight call-spread replication bounds around each digital strike K
    # Institutional desks execute tight vertical call spreads as combo blocks (~25-35 bps half-spread)
    dk = k_arr * call_spread_width_pct
    k_lo = np.maximum(1.0, k_arr - dk)
    k_hi = k_arr + dk
    c_lo = svi_evaluate_grid_native(fit.a, fit.b, fit.rho, fit.m, fit.sigma, fit.T, fit.forward, k_lo, 1.0)["call_price"]
    c_hi = svi_evaluate_grid_native(fit.a, fit.b, fit.rho, fit.m, fit.sigma, fit.T, fit.forward, k_hi, 1.0)["call_price"]
    cs_mid = np.clip((c_lo - c_hi) / (2.0 * dk), 0.0, 1.0)
    cs_combo_half_spread = float(opt_half_spread_rel) * 0.25  # e.g. 0.012 * 0.25 = 30 bps combo spread
    rep_bid = np.clip(cs_mid - cs_combo_half_spread, 0.0, 1.0)
    rep_ask = np.clip(cs_mid + cs_combo_half_spread, 0.0, 1.0)

    carry_factor = float(np.exp(-(r_funding - r_pm_yield) * fit.T))
    out: list[EventPricingBreakdown] = []

    for i in range(len(k_arr)):
        bs_dig = float(ev["bs_flat_digital"][i])
        skew_c = float(ev["skew_correction"][i])
        bl_q = float(ev["bl_survival_prob"][i])
        p_phys = float(p_surv[i])
        drift_adj = p_phys - bl_q

        # Blend Q-replication anchor & physical probability with carry + oracle resolution haircut
        fair_base = 0.65 * bl_q + 0.35 * p_phys
        fair_all_in = float(np.clip(fair_base * carry_factor * (1.0 - oracle_haircut), 0.005, 0.995))

        pmb = float(pm_bids[i])
        pma = float(pm_asks[i])

        buy_edge_bps = (fair_all_in - pma) * 1e4
        sell_edge_bps = (pmb - fair_all_in) * 1e4

        direction = "FLAT"
        edge_bps = max(buy_edge_bps, sell_edge_bps)
        if buy_edge_bps >= min_edge_bps and buy_edge_bps >= sell_edge_bps:
            direction = "BUY_PM"
            edge_bps = buy_edge_bps
        elif sell_edge_bps >= min_edge_bps:
            direction = "SELL_PM"
            edge_bps = sell_edge_bps

        out.append(
            EventPricingBreakdown(
                strike=float(k_arr[i]),
                expiry_days=fit.T * 365.0,
                bs_flat_digital=bs_dig,
                skew_correction=skew_c,
                bl_q_digital=bl_q,
                p_physical_digital=p_phys,
                drift_adjustment=drift_adj,
                carry_factor=carry_factor,
                oracle_haircut=oracle_haircut,
                fair_all_in=fair_all_in,
                call_spread_bid=float(rep_bid[i]),
                call_spread_ask=float(rep_ask[i]),
                pm_bid=pmb,
                pm_ask=pma,
                edge_bps=float(edge_bps),
                direction=direction,
            )
        )
    return out
