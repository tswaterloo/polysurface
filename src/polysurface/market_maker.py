"""Glosten-Milgrom Bayesian Adverse-Selection & Queue-Reactive Prediction-Market Maker."""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from polysurface.native import simulate_mm_session_native


@dataclass
class GlostenMilgromState:
    pi: float
    alpha_hat: float
    psi: float
    inventory: int
    vpin_window: int = 30
    signed_flows: list[int] | None = None

    def __post_init__(self) -> None:
        if self.signed_flows is None:
            self.signed_flows = []

    @property
    def vpin(self) -> float:
        if not self.signed_flows or len(self.signed_flows) < 5:
            return 0.0
        return float(abs(sum(self.signed_flows)) / len(self.signed_flows))

    def step_bayes(self, is_buy: bool) -> float:
        """
        Exact sequential Glosten-Milgrom Bayesian posterior update:
          P(V=1 | trade) = P(trade | V=1)*pi / P(trade)
        Preserves exact martingale property: E[pi_{t+1} | F_t] == pi_t.
        """
        a = self.alpha_hat
        p = self.psi
        pi = float(np.clip(self.pi, 1e-6, 1.0 - 1e-6))

        if is_buy:
            l1 = a * p + 0.5 * (1.0 - a)
            l0 = a * (1.0 - p) + 0.5 * (1.0 - a)
        else:
            l1 = a * (1.0 - p) + 0.5 * (1.0 - a)
            l0 = a * p + 0.5 * (1.0 - a)

        denom = pi * l1 + (1.0 - pi) * l0
        self.pi = float(np.clip((pi * l1) / max(1e-12, denom), 1e-4, 1.0 - 1e-4))

        if self.signed_flows is not None:
            self.signed_flows.append(1 if is_buy else -1)
            if len(self.signed_flows) > self.vpin_window:
                self.signed_flows.pop(0)
            self.alpha_hat = float(np.clip(0.08 + 0.65 * self.vpin, 0.05, 0.80))
        return self.pi

    def regret_free_quotes(
        self,
        half_spread_op: float = 0.008,
        gamma_inv: float = 0.0012,
        svi_signal_edge: float = 0.0,
        vpin_thresh: float = 0.42,
    ) -> tuple[float, float, float]:
        """
        Compute Glosten-Milgrom adverse-selection quotes + binary variance inventory skew:
          Ask_GM = E[V | Buy] + op_edge - gamma * q * 4*pi*(1-pi)
          Bid_GM = E[V | Sell] - op_edge - gamma * q * 4*pi*(1-pi)
        """
        a = self.alpha_hat
        p = self.psi
        pi = self.pi

        l1_buy = a * p + 0.5 * (1.0 - a)
        l0_buy = a * (1.0 - p) + 0.5 * (1.0 - a)
        exp_v_buy = (pi * l1_buy) / max(1e-12, pi * l1_buy + (1.0 - pi) * l0_buy)

        l1_sell = a * (1.0 - p) + 0.5 * (1.0 - a)
        l0_sell = a * p + 0.5 * (1.0 - a)
        exp_v_sell = (pi * l1_sell) / max(1e-12, pi * l1_sell + (1.0 - pi) * l0_sell)

        binary_var = 4.0 * pi * (1.0 - pi)
        skew = gamma_inv * float(self.inventory) * binary_var
        vpin_mult = 1.0 + 2.5 * max(0.0, self.vpin - vpin_thresh)
        op_edge = half_spread_op * vpin_mult

        fair = float(np.clip(pi + 0.25 * svi_signal_edge * (1.0 - 0.5 * self.vpin), 0.02, 0.98))
        ask = max(exp_v_buy, fair) + op_edge - skew
        bid = min(exp_v_sell, fair) - op_edge - skew

        bid = float(np.clip(bid, 0.01, 0.985))
        ask = float(np.clip(ask, bid + 0.002, 0.99))
        return bid, ask, fair


def run_mm_comparison_c_l3(
    num_events: int = 1200,
    seed: int = 2026,
    true_prob_init: float = 0.55,
    true_outcome: int = 1,
    alpha_true: float = 0.28,
    psi_precision: float = 0.86,
    svi_signal_edge: float = 0.04,
    half_spread_base: float = 0.008,
    gamma_inv: float = 0.0014,
    vpin_thresh: float = 0.40,
    max_inventory: int = 160,
    hedge_threshold: int = 70,
    hedge_cost_bps: float = 15.0,
) -> dict[str, dict[str, object]]:
    """Compare simulated flow with shared seeds three quoting policies on the C++20 book."""
    modes = {
        "naive_mid": 0,
        "avellaneda_stoikov": 1,
        "gm_vpin_qr_svi": 2,
    }
    return {
        name: simulate_mm_session_native(
            strategy_mode=mode,
            num_events=num_events,
            seed=seed,
            true_prob_init=true_prob_init,
            true_outcome=true_outcome,
            alpha_true=alpha_true,
            psi_precision=psi_precision,
            svi_signal_edge=svi_signal_edge,
            half_spread_base=half_spread_base,
            gamma_inv=gamma_inv,
            vpin_thresh=vpin_thresh,
            max_inventory=max_inventory,
            hedge_threshold=hedge_threshold,
            hedge_cost_bps=hedge_cost_bps,
            return_path=True,
        )
        for name, mode in modes.items()
    }
