#include "polysurface/c_api.h"
#include "polysurface/frank_wolfe.hpp"
#include "polysurface/lob.hpp"
#include "polysurface/svi.hpp"

extern "C" {

void* ps_lob_create(int32_t max_orders) {
    return new polysurface::L3OrderBook(max_orders);
}

void ps_lob_destroy(void* handle) {
    delete static_cast<polysurface::L3OrderBook*>(handle);
}

void ps_lob_reset(void* handle) {
    if (handle) {
        static_cast<polysurface::L3OrderBook*>(handle)->reset();
    }
}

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
) {
    if (!handle) return -1;
    auto* book = static_cast<polysurface::L3OrderBook*>(handle);
    const bool po = (post_only & 1U) != 0U;
    const uint16_t fl = static_cast<uint16_t>(post_only);
    const auto res = book->add_limit(order_id, side, price_tick, qty, ts_ns, po, fl);
    if (out_filled_qty) *out_filled_qty = res.filled_qty;
    if (out_resting_qty) *out_resting_qty = res.resting_qty;
    if (out_fill_notional) *out_fill_notional = res.fill_notional_ticks;
    if (out_rejected) *out_rejected = res.rejected;
    return res.trades_count;
}

int32_t ps_lob_cancel(void* handle, uint64_t order_id) {
    if (!handle) return 0;
    return static_cast<polysurface::L3OrderBook*>(handle)->cancel(order_id) ? 1 : 0;
}

int32_t ps_lob_modify_qty(void* handle, uint64_t order_id, int32_t new_qty, uint32_t ts_ns) {
    if (!handle) return 0;
    return static_cast<polysurface::L3OrderBook*>(handle)->modify_qty(order_id, new_qty, ts_ns) ? 1 : 0;
}

int32_t ps_lob_market_sweep(
    void* handle,
    uint8_t side,
    int32_t qty,
    int32_t* out_filled_qty,
    int64_t* out_fill_notional,
    int32_t* out_levels_swept
) {
    if (!handle) return -1;
    const auto res = static_cast<polysurface::L3OrderBook*>(handle)->market_sweep(side, qty);
    if (out_filled_qty) *out_filled_qty = res.filled_qty;
    if (out_fill_notional) *out_fill_notional = res.fill_notional_ticks;
    if (out_levels_swept) *out_levels_swept = res.levels_swept;
    return 0;
}

int32_t ps_lob_queue_position(
    const void* handle,
    uint64_t order_id,
    int64_t* out_qty_ahead,
    int64_t* out_qty_behind,
    int64_t* out_level_qty,
    int32_t* out_order_count,
    int32_t* out_price_tick,
    uint8_t* out_side
) {
    if (!handle) return 0;
    const auto qp = static_cast<const polysurface::L3OrderBook*>(handle)->queue_position(order_id);
    if (out_qty_ahead) *out_qty_ahead = qp.qty_ahead;
    if (out_qty_behind) *out_qty_behind = qp.qty_behind;
    if (out_level_qty) *out_level_qty = qp.level_total_qty;
    if (out_order_count) *out_order_count = qp.order_count;
    if (out_price_tick) *out_price_tick = qp.price_tick;
    if (out_side) *out_side = qp.side;
    return qp.found ? 1 : 0;
}

void ps_lob_bbo(
    const void* handle,
    int32_t* out_best_bid,
    int64_t* out_best_bid_qty,
    int32_t* out_best_ask,
    int64_t* out_best_ask_qty,
    double* out_microprice,
    int32_t* out_live_orders
) {
    if (!handle) return;
    const auto* book = static_cast<const polysurface::L3OrderBook*>(handle);
    if (out_best_bid) *out_best_bid = book->best_bid();
    if (out_best_bid_qty) *out_best_bid_qty = book->best_bid_qty();
    if (out_best_ask) *out_best_ask = book->best_ask();
    if (out_best_ask_qty) *out_best_ask_qty = book->best_ask_qty();
    if (out_microprice) *out_microprice = book->microprice_ticks();
    if (out_live_orders) *out_live_orders = book->live_orders();
}

void ps_lob_snapshot(
    const void* handle,
    int32_t depth,
    int32_t* bid_ticks,
    int64_t* bid_qtys,
    int32_t* ask_ticks,
    int64_t* ask_qtys,
    int32_t* out_bid_levels,
    int32_t* out_ask_levels
) {
    if (!handle) return;
    static_cast<const polysurface::L3OrderBook*>(handle)->l2_snapshot(
        depth, bid_ticks, bid_qtys, ask_ticks, ask_qtys, out_bid_levels, out_ask_levels
    );
}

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
) {
    const auto res = polysurface::run_lob_benchmark(num_messages, seed);
    if (out_elapsed_ms) *out_elapsed_ms = res.elapsed_ms;
    if (out_msgs_per_sec) *out_msgs_per_sec = res.msgs_per_sec;
    if (out_ns_per_msg) *out_ns_per_msg = res.ns_per_msg;
    if (out_add_p50) *out_add_p50 = res.add_p50_ns;
    if (out_add_p99) *out_add_p99 = res.add_p99_ns;
    if (out_add_p999) *out_add_p999 = res.add_p999_ns;
    if (out_cancel_p50) *out_cancel_p50 = res.cancel_p50_ns;
    if (out_cancel_p99) *out_cancel_p99 = res.cancel_p99_ns;
    if (out_cancel_p999) *out_cancel_p999 = res.cancel_p999_ns;
    if (out_modify_p50) *out_modify_p50 = res.modify_p50_ns;
    if (out_modify_p99) *out_modify_p99 = res.modify_p99_ns;
    if (out_match_p50) *out_match_p50 = res.match_p50_ns;
    if (out_match_p99) *out_match_p99 = res.match_p99_ns;
    if (out_checksum) *out_checksum = res.checksum;
    if (out_sizeof_node) *out_sizeof_node = res.sizeof_order_node;
}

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
) {
    const polysurface::SviParams p{a, b, rho, m, sigma, T};
    polysurface::evaluate_svi_grid(
        p, forward, discount_factor, n_strikes, strikes,
        out_total_var, out_iv, out_g, out_call,
        out_bs_digital, out_skew_corr, out_bl_survival, out_bl_density
    );
}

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
) {
    const auto res = polysurface::solve_fw_kl_bregman(
        n_contracts, n_states, A_row_major, q_market, weights,
        max_iters, tol_gap, use_away_step != 0,
        out_p, out_mu, out_gap_history
    );
    if (out_iters) *out_iters = res.iterations;
    if (out_kl) *out_kl = res.kl_divergence;
    if (out_final_gap) *out_final_gap = res.dual_gap;
    if (out_elapsed_us) *out_elapsed_us = res.elapsed_us;
    return res.converged;
}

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
) {
    const auto res = polysurface::solve_fw_bidask_arb(
        n_contracts, n_states, A_row_major, q_bid, q_ask,
        max_iters, tol_gap, out_p, out_mu, out_delta, out_state_payout
    );
    if (out_iters) *out_iters = res.iterations;
    if (out_l2_violation) *out_l2_violation = res.l2_violation;
    if (out_dual_gap) *out_dual_gap = res.dual_gap;
    if (out_min_payout) *out_min_payout = res.min_state_payout;
    if (out_expected_payout) *out_expected_payout = res.expected_mid_payout;
    if (out_elapsed_us) *out_elapsed_us = res.elapsed_us;
    return res.arb_found;
}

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
) {
    return polysurface::size_arb_bundle_l2(
        n_contracts, n_depth, delta, unit_payoff_floor,
        bid_prices, bid_sizes, ask_prices, ask_sizes,
        taker_fee_bps, legging_lambda, min_lot, max_lot, n_grid,
        out_lots, out_net_ev, out_gross_edge, out_slippage_cost, out_legging_penalty
    );
}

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
    double* out_metrics_12
) {
    const auto res = polysurface::simulate_mm_session(
        strategy_mode, num_events, seed, true_prob_init, true_outcome,
        alpha_true, psi_precision, svi_signal_edge, half_spread_base,
        gamma_inv, vpin_thresh, max_inventory, hedge_threshold, hedge_cost_bps,
        out_pnl_path
    );
    if (out_metrics_12) {
        out_metrics_12[0] = res.total_pnl;
        out_metrics_12[1] = res.spread_capture;
        out_metrics_12[2] = res.adverse_selection_cost;
        out_metrics_12[3] = res.inventory_carry_pnl;
        out_metrics_12[4] = res.hedge_pnl;
        out_metrics_12[5] = static_cast<double>(res.fills_bid);
        out_metrics_12[6] = static_cast<double>(res.fills_ask);
        out_metrics_12[7] = static_cast<double>(res.toxic_cancels);
        out_metrics_12[8] = static_cast<double>(res.final_inventory);
        out_metrics_12[9] = res.max_abs_inventory;
        out_metrics_12[10] = res.final_belief_pi;
        out_metrics_12[11] = res.final_alpha_hat;
    }
}

} // extern "C"
