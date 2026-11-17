#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// --- Pillar 1: Intrusive L3 LOB C API ---
void* ps_lob_create(int32_t max_orders);
void ps_lob_destroy(void* handle);
void ps_lob_reset(void* handle);

int32_t ps_lob_add_limit(
    void* handle,
    uint64_t order_id,
    uint8_t side,
    int32_t price_tick,
    int32_t qty,
    uint32_t ts_ns,
    uint8_t post_only,
    int32_t* out_filled_qty,
    int32_t* out_resting_qty,
    int64_t* out_fill_notional,
    uint8_t* out_rejected
);

int32_t ps_lob_cancel(void* handle, uint64_t order_id);
int32_t ps_lob_modify_qty(void* handle, uint64_t order_id, int32_t new_qty, uint32_t ts_ns);
int32_t ps_lob_market_sweep(
    void* handle,
    uint8_t side,
    int32_t qty,
    int32_t* out_filled_qty,
    int64_t* out_fill_notional,
    int32_t* out_levels_swept
);

int32_t ps_lob_queue_position(
    const void* handle,
    uint64_t order_id,
    int64_t* out_qty_ahead,
    int64_t* out_qty_behind,
    int64_t* out_level_qty,
    int32_t* out_order_count,
    int32_t* out_price_tick,
    uint8_t* out_side
);

void ps_lob_bbo(
    const void* handle,
    int32_t* out_best_bid,
    int64_t* out_best_bid_qty,
    int32_t* out_best_ask,
    int64_t* out_best_ask_qty,
    double* out_microprice,
    int32_t* out_live_orders
);

void ps_lob_snapshot(
    const void* handle,
    int32_t depth,
    int32_t* bid_ticks,
    int64_t* bid_qtys,
    int32_t* ask_ticks,
    int64_t* ask_qtys,
    int32_t* out_bid_levels,
    int32_t* out_ask_levels
);

void ps_lob_benchmark(
    int64_t num_messages,
    uint64_t seed,
    double* out_elapsed_ms,
    double* out_msgs_per_sec,
    double* out_ns_per_msg,
    double* out_add_p50,
    double* out_add_p99,
    double* out_add_p999,
    double* out_cancel_p50,
    double* out_cancel_p99,
    double* out_cancel_p999,
    double* out_modify_p50,
    double* out_modify_p99,
    double* out_match_p50,
    double* out_match_p99,
    uint64_t* out_checksum,
    int32_t* out_sizeof_node
);

// --- Pillar 2: SVI & Breeden-Litzenberger C API ---
void ps_svi_evaluate_grid(
    double a,
    double b,
    double rho,
    double m,
    double sigma,
    double T,
    double forward,
    double discount_factor,
    int32_t n_strikes,
    const double* strikes,
    double* out_total_var,
    double* out_iv,
    double* out_g,
    double* out_call,
    double* out_bs_digital,
    double* out_skew_corr,
    double* out_bl_survival,
    double* out_bl_density
);

// --- Pillar 3: Frank-Wolfe Marginal Polytope Arbitrage C API ---
int32_t ps_fw_kl_bregman(
    int32_t n_contracts,
    int32_t n_states,
    const double* A_row_major,
    const double* q_market,
    const double* weights,
    int32_t max_iters,
    double tol_gap,
    uint8_t use_away_step,
    double* out_p,
    double* out_mu,
    double* out_gap_history,
    int32_t* out_iters,
    double* out_kl,
    double* out_final_gap,
    double* out_elapsed_us
);

int32_t ps_fw_bidask_arb(
    int32_t n_contracts,
    int32_t n_states,
    const double* A_row_major,
    const double* q_bid,
    const double* q_ask,
    int32_t max_iters,
    double tol_gap,
    double* out_p,
    double* out_mu,
    double* out_delta,
    double* out_state_payout,
    int32_t* out_iters,
    double* out_l2_violation,
    double* out_dual_gap,
    double* out_min_payout,
    double* out_expected_payout,
    double* out_elapsed_us
);

int32_t ps_size_arb_bundle_l2(
    int32_t n_contracts,
    int32_t n_depth,
    const double* delta,
    double unit_payoff_floor,
    const double* bid_prices,
    const double* bid_sizes,
    const double* ask_prices,
    const double* ask_sizes,
    double taker_fee_bps,
    double legging_lambda,
    double min_lot,
    double max_lot,
    int32_t n_grid,
    double* out_lots,
    double* out_net_ev,
    double* out_gross_edge,
    double* out_slippage_cost,
    double* out_legging_penalty
);

// --- Pillar 4: L3 Market-Maker Simulation C API ---
void ps_simulate_mm_session(
    int32_t strategy_mode,
    int32_t num_events,
    uint64_t seed,
    double true_prob_init,
    int32_t true_outcome,
    double alpha_true,
    double psi_precision,
    double svi_signal_edge,
    double half_spread_base,
    double gamma_inv,
    double vpin_thresh,
    int32_t max_inventory,
    int32_t hedge_threshold,
    double hedge_cost_bps,
    double* out_pnl_path,
    double* out_metrics_12 // [total_pnl, spread_capture, adv_sel, inv_carry, hedge_pnl, fills_bid, fills_ask, cancels, final_inv, max_abs_inv, final_pi, final_alpha]
);

#ifdef __cplusplus
}
#endif
