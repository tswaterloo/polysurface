#pragma once

#include <cstdint>
#include <vector>

namespace polysurface {

inline constexpr int32_t kMaxTicks = 16384; // 0 .. 16383 ticks (e.g. 0..10000 = $0.0000..$1.0000 in 1 bps)
inline constexpr uint8_t kSideBid = 0;
inline constexpr uint8_t kSideAsk = 1;
inline constexpr uint16_t kFlagPostOnly = 1U << 0;
inline constexpr uint16_t kFlagIOC      = 1U << 1;
inline constexpr uint16_t kFlagFOK      = 1U << 2;

struct alignas(32) OrderNode {
    uint64_t order_id;
    int32_t qty;
    int32_t price_tick;
    int32_t prev_idx;
    int32_t next_idx;
    uint32_t ts_ns_low;
    uint8_t side;
    uint8_t active;
    uint16_t flags;
};
static_assert(sizeof(OrderNode) == 32, "OrderNode must be exactly 32 bytes (2 per cache line)");

struct alignas(32) PriceLevel {
    int64_t total_qty;
    int32_t head_idx;
    int32_t tail_idx;
    int32_t order_count;
    int32_t pad;
};
static_assert(sizeof(PriceLevel) == 32, "PriceLevel must be 32 bytes");

struct IdSlot {
    uint64_t order_id;
    int32_t node_idx;
    uint32_t pad;
};
static_assert(sizeof(IdSlot) == 16, "IdSlot must be 16 bytes");

struct AddResult {
    int32_t filled_qty;
    int32_t resting_qty;
    int64_t fill_notional_ticks;
    int32_t trades_count;
    uint8_t rejected;
};

struct SweepResult {
    int32_t filled_qty;
    int64_t fill_notional_ticks;
    int32_t levels_swept;
};

struct QueuePosition {
    int64_t qty_ahead;
    int64_t qty_behind;
    int64_t level_total_qty;
    int32_t order_count;
    int32_t price_tick;
    uint8_t side;
    uint8_t found;
};

enum class EventType : uint8_t {
    Add = 0,
    Cancel = 1,
    Modify = 2,
    Sweep = 3,
};

struct alignas(16) L3Event {
    uint64_t order_id;
    int32_t price_tick;
    int16_t qty;
    uint8_t type;
    uint8_t side;
};
static_assert(sizeof(L3Event) == 16, "L3Event must be 16 bytes");

struct LobBenchmarkResult {
    int64_t num_messages;
    double elapsed_ms;
    double msgs_per_sec;
    double ns_per_msg;
    double add_p50_ns;
    double add_p99_ns;
    double add_p999_ns;
    double cancel_p50_ns;
    double cancel_p99_ns;
    double cancel_p999_ns;
    double modify_p50_ns;
    double modify_p99_ns;
    double match_p50_ns;
    double match_p99_ns;
    uint64_t checksum;
    int32_t sizeof_order_node;
};

struct MmSessionResult {
    double total_pnl;
    double spread_capture;
    double adverse_selection_cost;
    double inventory_carry_pnl;
    double hedge_pnl;
    int32_t fills_bid;
    int32_t fills_ask;
    int32_t toxic_cancels;
    int32_t final_inventory;
    double max_abs_inventory;
    double final_belief_pi;
    double final_alpha_hat;
};

class L3OrderBook {
public:
    explicit L3OrderBook(int32_t max_orders = 262144);

    void reset() noexcept;

    AddResult add_limit(
        uint64_t order_id,
        uint8_t side,
        int32_t price_tick,
        int32_t qty,
        uint32_t ts_ns = 0,
        bool post_only = false,
        uint16_t flags = 0
    ) noexcept;

    bool cancel(uint64_t order_id) noexcept;
    bool modify_qty(uint64_t order_id, int32_t new_qty, uint32_t ts_ns = 0) noexcept;
    SweepResult market_sweep(uint8_t side, int32_t qty) noexcept;

    QueuePosition queue_position(uint64_t order_id) const noexcept;
    bool has_order(uint64_t order_id) const noexcept;
    int32_t order_qty(uint64_t order_id) const noexcept;

    void l2_snapshot(
        int32_t depth,
        int32_t* bid_ticks,
        int64_t* bid_qtys,
        int32_t* ask_ticks,
        int64_t* ask_qtys,
        int32_t* out_bid_levels,
        int32_t* out_ask_levels
    ) const noexcept;

    int32_t best_bid() const noexcept { return best_bid_tick_; }
    int32_t best_ask() const noexcept { return best_ask_tick_; }
    int64_t best_bid_qty() const noexcept {
        return best_bid_tick_ >= 0 ? bid_levels_[best_bid_tick_].total_qty : 0;
    }
    int64_t best_ask_qty() const noexcept {
        return best_ask_tick_ < kMaxTicks ? ask_levels_[best_ask_tick_].total_qty : 0;
    }
    double mid_price_ticks() const noexcept;
    double microprice_ticks() const noexcept;
    int32_t live_orders() const noexcept { return live_orders_; }
    int64_t total_bid_volume() const noexcept { return total_bid_qty_; }
    int64_t total_ask_volume() const noexcept { return total_ask_qty_; }

private:
    int32_t max_orders_;
    uint32_t map_cap_;
    uint32_t map_mask_;
    int32_t free_head_;
    int32_t live_orders_;
    int32_t best_bid_tick_;
    int32_t best_ask_tick_;
    int64_t total_bid_qty_;
    int64_t total_ask_qty_;

    uint64_t bid_l0_[4];
    uint64_t bid_l1_[256];
    uint64_t ask_l0_[4];
    uint64_t ask_l1_[256];

    std::vector<OrderNode> pool_;
    std::vector<PriceLevel> bid_levels_;
    std::vector<PriceLevel> ask_levels_;
    std::vector<IdSlot> id_map_;

    uint32_t hash_id(uint64_t id) const noexcept {
        const uint64_t h = id * 11400714819323198485ULL;
        return static_cast<uint32_t>((h ^ (h >> 29)) & map_mask_);
    }

    void map_insert(uint64_t order_id, int32_t node_idx) noexcept;
    bool map_try_insert(uint64_t order_id, int32_t node_idx) noexcept;
    int32_t map_find(uint64_t order_id) const noexcept;
    uint32_t map_find_slot(uint64_t order_id) const noexcept;
    void map_erase(uint64_t order_id) noexcept;
    void map_erase_slot(uint32_t slot) noexcept;
    bool has_crossing_liquidity(uint8_t side, int32_t price_tick, int32_t needed_qty) const noexcept;

    void set_bid_bit(int32_t tick) noexcept;
    void clear_bid_bit(int32_t tick) noexcept;
    void set_ask_bit(int32_t tick) noexcept;
    void clear_ask_bit(int32_t tick) noexcept;

    int32_t find_highest_bid() const noexcept;
    int32_t find_lowest_ask() const noexcept;

    int32_t alloc_node() noexcept;
    void free_node(int32_t idx) noexcept;

    void append_to_level(PriceLevel& lvl, int32_t idx) noexcept;
    void unlink_from_level(PriceLevel& lvl, int32_t idx) noexcept;
};

LobBenchmarkResult run_lob_benchmark(int64_t num_messages, uint64_t seed);

MmSessionResult simulate_mm_session(
    int32_t strategy_mode, // 0=Naive Mid, 1=Avellaneda-Stoikov, 2=Glosten-Milgrom + VPIN + QR + SVI
    int32_t num_events,
    uint64_t seed,
    double true_prob_init,
    int32_t true_outcome,     // 0 or 1
    double alpha_true,        // fraction of informed sweeps
    double psi_precision,     // signal accuracy of informed traders (0.5..0.99)
    double svi_signal_edge,   // external SVI fair offset signal in probability units
    double half_spread_base,  // base half spread in probability units (e.g. 0.008)
    double gamma_inv,         // inventory skew coefficient
    double vpin_thresh,       // cancel/widen VPIN threshold
    int32_t max_inventory,
    int32_t hedge_threshold,
    double hedge_cost_bps,
    double* out_pnl_path      // optional length num_events (can be nullptr)
);

} // namespace polysurface
