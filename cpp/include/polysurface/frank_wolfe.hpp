#pragma once

#include <cstdint>

namespace polysurface {

struct FwKlResult {
    int32_t iterations;
    double kl_divergence;
    double dual_gap;
    double elapsed_us;
    int32_t converged;
};

struct FwBidAskResult {
    int32_t iterations;
    double l2_violation;
    double dual_gap;
    double min_state_payout;
    double expected_mid_payout;
    double gross_cost;
    double elapsed_us;
    int32_t arb_found;
};

FwKlResult solve_fw_kl_bregman(
    int32_t n_contracts,
    int32_t n_states,
    const double* A_row_major, // [n_contracts * n_states]
    const double* q_market,    // [n_contracts]
    const double* weights,     // [n_contracts] (nullptr => uniform 1.0)
    int32_t max_iters,
    double tol_gap,
    bool use_away_step,
    double* out_p,             // [n_states]
    double* out_mu,            // [n_contracts]
    double* out_gap_history    // optional [max_iters] (nullptr allowed)
) noexcept;

FwBidAskResult solve_fw_bidask_arb(
    int32_t n_contracts,
    int32_t n_states,
    const double* A_row_major, // [n_contracts * n_states]
    const double* q_bid,       // [n_contracts]
    const double* q_ask,       // [n_contracts]
    int32_t max_iters,
    double tol_gap,
    double* out_p,             // [n_states]
    double* out_mu,            // [n_contracts]
    double* out_delta,         // [n_contracts] (+ = buy YES @ ask, - = sell YES @ bid)
    double* out_state_payout   // [n_states]
) noexcept;

int32_t size_arb_bundle_l2(
    int32_t n_contracts,
    int32_t n_depth,
    const double* delta,           // [n_contracts]
    double unit_payoff_floor,      // min_omega (delta^T A_{., omega})
    const double* bid_prices,      // [n_contracts * n_depth]
    const double* bid_sizes,       // [n_contracts * n_depth]
    const double* ask_prices,      // [n_contracts * n_depth]
    const double* ask_sizes,       // [n_contracts * n_depth]
    double taker_fee_bps,
    double legging_lambda,
    double min_lot,
    double max_lot,
    int32_t n_grid,
    double* out_lots,              // [n_grid]
    double* out_net_ev,            // [n_grid]
    double* out_gross_edge,        // [n_grid]
    double* out_slippage_cost,     // [n_grid]
    double* out_legging_penalty    // [n_grid]
) noexcept;

} // namespace polysurface
