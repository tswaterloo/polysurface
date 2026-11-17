"""Coupled 90-day cross-market BTC Options + Prediction-Market L2/L3 simulation engine."""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from polysurface.combinatorial_arb import build_btc_fomc_lattice
from polysurface.native import svi_evaluate_grid_native


@dataclass
class DailyMarketState:
    day: int
    regime: str  # "CALM", "BREAKOUT", "CRASH", "CATALYST"
    spot: float
    next_spot_21d: float
    forward_21d: float
    discount_21d: float
    T_opt: float
    opt_strikes: np.ndarray
    opt_ivs: np.ndarray
    pm_event_strikes: np.ndarray
    pm_event_bids: np.ndarray
    pm_event_asks: np.ndarray
    pm_event_outcomes_21d: np.ndarray  # realized binary payoff on PM settlement clock (12:00 UTC)
    pm_settlement_spot_21d: float      # PM oracle spot (4h TWAP offset from Deribit 08:00 UTC)
    # 24-contract combinatorial lattice L2 book
    lattice_bid_prices: np.ndarray     # [24, 4]
    lattice_bid_sizes: np.ndarray      # [24, 4]
    lattice_ask_prices: np.ndarray     # [24, 4]
    lattice_ask_sizes: np.ndarray      # [24, 4]
    lattice_realized_state: int        # 0..31
    # L3 intraday MM catalyst parameters
    mm_seed: int
    mm_prob_init: float
    mm_outcome: int
    mm_alpha_true: float
    mm_psi: float


def generate_90d_market_world(n_days: int = 90, seed: int = 20261117) -> list[DailyMarketState]:
    """
    Generate a deterministic, regime-switching 90-day cross-market world coupling:
      - BTC spot & arbitrage-free SVI volatility skew across 4 macro regimes
      - Binary event contracts with retail favorite-longshot bias & skew lag
      - 24-contract BTC x FOMC event lattice L2 books with Fréchet/joint mispricings
      - Intraday L3 informed/noise order flow catalyst sessions
    """
    rng = np.random.default_rng(seed)
    lattice = build_btc_fomc_lattice()

    spot = 90000.0
    r = 0.045
    T_opt = 21.0 / 365.0
    df = float(np.exp(-r * T_opt))
    regimes = ["CALM", "BREAKOUT", "CRASH", "CATALYST"]
    trans = np.array([
        [0.72, 0.14, 0.07, 0.07],
        [0.35, 0.48, 0.05, 0.12],
        [0.30, 0.08, 0.45, 0.17],
        [0.45, 0.22, 0.18, 0.15],
    ])
    reg_idx = 0

    states: list[DailyMarketState] = []
    # Pre-simulate underlying daily spot path independently first so 21d settlement
    # on day d depends only on causal forward realization stored cleanly in state d
    spots = [spot]
    reg_seq = []
    for d in range(n_days + 25):
        reg_seq.append(regimes[reg_idx])
        if reg_seq[-1] == "CALM":
            ret = rng.normal(0.0005, 0.036)
        elif reg_seq[-1] == "BREAKOUT":
            ret = rng.normal(0.0030, 0.044)
        elif reg_seq[-1] == "CRASH":
            ret = rng.normal(-0.0040, 0.054)
        else:
            ret = rng.normal(0.0008, 0.052)
        spot = float(np.clip(spot * np.exp(ret), 45000.0, 175000.0))
        spots.append(spot)
        reg_idx = int(rng.choice(4, p=trans[reg_idx]))

    moneyness_opt = np.array([0.78, 0.84, 0.88, 0.92, 0.96, 1.00, 1.04, 1.08, 1.12, 1.18, 1.24])
    moneyness_pm = np.array([0.90, 0.95, 1.00, 1.05, 1.12])

    for d in range(n_days):
        reg = reg_seq[d]
        s0 = spots[d]
        fwd = s0 * float(np.exp(r * T_opt))
        next_s = spots[d + 21]

        # Regime-specific arbitrage-free true SVI parameters
        if reg == "CALM":
            a_t, b_t, rho_t, m_t, sig_t = 0.0155, 0.085, -0.20, 0.01, 0.22
        elif reg == "BREAKOUT":
            a_t, b_t, rho_t, m_t, sig_t = 0.0210, 0.105, 0.18, -0.02, 0.24
        elif reg == "CRASH":
            a_t, b_t, rho_t, m_t, sig_t = 0.0275, 0.125, -0.45, 0.02, 0.25
        else:
            a_t, b_t, rho_t, m_t, sig_t = 0.0245, 0.115, -0.32, 0.01, 0.23

        opt_k = np.round(s0 * moneyness_opt / 250.0) * 250.0
        opt_eval = svi_evaluate_grid_native(a_t, b_t, rho_t, m_t, sig_t, T_opt, fwd, opt_k, df)
        opt_ivs = np.maximum(0.25, opt_eval["implied_vol"] + rng.normal(0.0, 0.0018, size=len(opt_k)))

        pm_k = np.round(s0 * moneyness_pm / 250.0) * 250.0
        pm_eval = svi_evaluate_grid_native(a_t, b_t, rho_t, m_t, sig_t, T_opt, fwd, pm_k, df)
        bl_true = pm_eval["bl_survival_prob"]
        bs_flat = pm_eval["bs_flat_digital"]

        # PM quotes exhibit realistic skew-lag (anchored partway toward naive flat BS + retail longshot bias)
        lag_w = 0.45 if reg in ("CRASH", "CATALYST") else 0.32
        pm_mids = (1.0 - lag_w) * bl_true + lag_w * bs_flat
        # Retail favorite-longshot bias inflates deep OTM binary lottery asks (+2.8%)
        pm_mids[4] = min(0.96, pm_mids[4] + 0.028)
        pm_mids[0] = np.clip(pm_mids[0] - (0.028 if reg == "CRASH" else 0.012), 0.02, 0.98)
        pm_mids += rng.normal(0.0, 0.004, size=len(pm_k))
        pm_mids = np.clip(pm_mids, 0.02, 0.98)
        pm_bids = np.clip(pm_mids - 0.005, 0.01, 0.985)
        pm_asks = np.clip(pm_mids + 0.005, 0.015, 0.99)
        # PM settles 4h after Deribit 08:00 UTC expiry -> realistic 4h cross-venue settlement basis risk
        pm_settle_spot = next_s * float(np.exp(rng.normal(0.0, 0.014)))
        pm_outcomes = (pm_settle_spot > pm_k).astype(np.float64)

        # Build coherent 32-state distribution for combinatorial lattice
        btc_probs = np.array([0.04, 0.08, 0.14, 0.21, 0.23, 0.16, 0.09, 0.05])
        if reg == "BREAKOUT":
            btc_probs = np.array([0.02, 0.05, 0.09, 0.16, 0.24, 0.21, 0.14, 0.09])
        elif reg == "CRASH":
            btc_probs = np.array([0.11, 0.16, 0.21, 0.20, 0.15, 0.09, 0.05, 0.03])

        fomc_probs = np.array([0.12, 0.44, 0.31, 0.13])
        p_true = np.zeros(32, dtype=np.float64)
        for b in range(8):
            for f in range(4):
                p_true[b * 4 + f] = max(1e-4, btc_probs[b] * fomc_probs[f] * (1.0 + 0.08 * (b - 3.5) * (1.3 - f)))
        p_true /= np.sum(p_true)
        mu_true = lattice.A @ p_true
        realized_state = int(rng.choice(32, p=p_true))

        # Inject realistic multi-leg structural dislocations (and occasional mild days with no arb)
        q_obs = mu_true.copy()
        if rng.random() < 0.78:
            shock = 0.040 if reg in ("CATALYST", "CRASH") else 0.028
            q_obs[19] += shock * rng.uniform(0.8, 1.4)
            q_obs[17] -= shock * rng.uniform(0.7, 1.2)
            q_obs[9] += shock * 0.60
            q_obs[21] -= shock * 0.65
            if rng.random() < 0.28:
                q_obs[:8] -= 0.0055
        q_obs = np.clip(q_obs + rng.normal(0.0, 0.0018, size=24), 0.015, 0.975)

        bp = np.zeros((24, 4), dtype=np.float64)
        ap = np.zeros((24, 4), dtype=np.float64)
        bsz = np.zeros((24, 4), dtype=np.float64)
        asz = np.zeros((24, 4), dtype=np.float64)
        half_sp = 0.0045 if reg != "CATALYST" else 0.0060
        for i in range(24):
            m_i = float(q_obs[i])
            b0 = max(0.01, m_i - half_sp)
            a0 = min(0.99, m_i + half_sp)
            bp[i] = [b0, max(0.01, b0 - 0.008), max(0.01, b0 - 0.022), max(0.01, b0 - 0.048)]
            ap[i] = [a0, min(0.99, a0 + 0.008), min(0.99, a0 + 0.022), min(0.99, a0 + 0.048)]
            base_sz = float(rng.integers(550, 1150))
            bsz[i] = [base_sz, base_sz * 1.6, base_sz * 2.4, base_sz * 3.5]
            asz[i] = [base_sz, base_sz * 1.6, base_sz * 2.4, base_sz * 3.5]

        # Intraday L3 catalyst market-maker parameters
        mm_prob = float(np.clip(bl_true[2] + rng.normal(0.0, 0.04), 0.20, 0.80))
        mm_out = int(rng.random() < mm_prob)
        if reg == "CALM":
            mm_alpha, mm_psi = 0.11, 0.78
        elif reg == "BREAKOUT":
            mm_alpha, mm_psi = 0.24, 0.82
        elif reg == "CRASH":
            mm_alpha, mm_psi = 0.42, 0.88
        else:
            mm_alpha, mm_psi = 0.50, 0.92

        states.append(
            DailyMarketState(
                day=d,
                regime=reg,
                spot=s0,
                next_spot_21d=next_s,
                forward_21d=fwd,
                discount_21d=df,
                T_opt=T_opt,
                opt_strikes=opt_k,
                opt_ivs=opt_ivs,
                pm_event_strikes=pm_k,
                pm_event_bids=pm_bids,
                pm_event_asks=pm_asks,
                pm_event_outcomes_21d=pm_outcomes,
                pm_settlement_spot_21d=pm_settle_spot,
                lattice_bid_prices=bp,
                lattice_bid_sizes=bsz,
                lattice_ask_prices=ap,
                lattice_ask_sizes=asz,
                lattice_realized_state=realized_state,
                mm_seed=int(seed + d * 7919 + 17),
                mm_prob_init=mm_prob,
                mm_outcome=mm_out,
                mm_alpha_true=mm_alpha,
                mm_psi=mm_psi,
            )
        )
    return states
