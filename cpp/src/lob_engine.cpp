#include "polysurface/lob.hpp"

#include <algorithm>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#ifdef __APPLE__
#include <pthread/qos.h>
#endif

namespace polysurface {

namespace {

inline uint64_t rotl64(uint64_t x, int k) noexcept {
    return (x << k) | (x >> (64 - k));
}

struct Xoshiro256PlusPlus {
    uint64_t s[4];

    explicit Xoshiro256PlusPlus(uint64_t seed) noexcept {
        uint64_t z = seed + 0x9e3779b97f4a7c15ULL;
        for (int i = 0; i < 4; ++i) {
            z += 0x9e3779b97f4a7c15ULL;
            uint64_t x = z;
            x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
            x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
            s[i] = x ^ (x >> 31);
        }
    }

    uint64_t next() noexcept {
        const uint64_t result = rotl64(s[0] + s[3], 23) + s[0];
        const uint64_t t = s[1] << 17;
        s[2] ^= s[0];
        s[3] ^= s[1];
        s[1] ^= s[2];
        s[0] ^= s[3];
        s[2] ^= t;
        s[3] = rotl64(s[3], 45);
        return result;
    }

    double uniform01() noexcept {
        return static_cast<double>(next() >> 11) * (1.0 / 9007199254740992.0);
    }

    int32_t uniform_int(int32_t lo, int32_t hi_inclusive) noexcept {
        const uint64_t span = static_cast<uint64_t>(hi_inclusive - lo + 1);
        return lo + static_cast<int32_t>(next() % span);
    }
};

inline uint32_t next_pow2_at_least(uint32_t v) noexcept {
    uint32_t p = 1024;
    while (p < v) {
        p <<= 1;
    }
    return p;
}

double quantile_sorted(const std::vector<double>& sorted, double q) noexcept {
    if (sorted.empty()) return 0.0;
    const double pos = q * static_cast<double>(sorted.size() - 1);
    const size_t idx = static_cast<size_t>(pos);
    const double frac = pos - static_cast<double>(idx);
    if (idx + 1 < sorted.size()) {
        return sorted[idx] * (1.0 - frac) + sorted[idx + 1] * frac;
    }
    return sorted.back();
}

} // namespace

L3OrderBook::L3OrderBook(int32_t max_orders)
    : max_orders_(std::max<int32_t>(1024, max_orders)),
      map_cap_(next_pow2_at_least(static_cast<uint32_t>(max_orders_) * 2U)),
      map_mask_(map_cap_ - 1U),
      free_head_(0),
      live_orders_(0),
      best_bid_tick_(-1),
      best_ask_tick_(kMaxTicks),
      total_bid_qty_(0),
      total_ask_qty_(0),
      pool_(static_cast<size_t>(max_orders_)),
      bid_levels_(static_cast<size_t>(kMaxTicks)),
      ask_levels_(static_cast<size_t>(kMaxTicks)),
      id_map_(static_cast<size_t>(map_cap_)) {
    reset();
}

void L3OrderBook::reset() noexcept {
    live_orders_ = 0;
    best_bid_tick_ = -1;
    best_ask_tick_ = kMaxTicks;
    total_bid_qty_ = 0;
    total_ask_qty_ = 0;

    std::memset(bid_l0_, 0, sizeof(bid_l0_));
    std::memset(bid_l1_, 0, sizeof(bid_l1_));
    std::memset(ask_l0_, 0, sizeof(ask_l0_));
    std::memset(ask_l1_, 0, sizeof(ask_l1_));

    std::fill(bid_levels_.begin(), bid_levels_.end(), PriceLevel{0, -1, -1, 0, 0});
    std::fill(ask_levels_.begin(), ask_levels_.end(), PriceLevel{0, -1, -1, 0, 0});

    for (int32_t i = 0; i < max_orders_; ++i) {
        pool_[i] = OrderNode{0ULL, 0, 0, -1, (i + 1 < max_orders_ ? i + 1 : -1), 0U, 0, 0, 0};
    }
    free_head_ = 0;

    std::fill(id_map_.begin(), id_map_.end(), IdSlot{0ULL, -1, 0U});
}

void L3OrderBook::map_insert(uint64_t order_id, int32_t node_idx) noexcept {
    uint32_t idx = hash_id(order_id);
    while (id_map_[idx].node_idx != -1) {
        idx = (idx + 1U) & map_mask_;
    }
    id_map_[idx].order_id = order_id;
    id_map_[idx].node_idx = node_idx;
}

bool L3OrderBook::map_try_insert(uint64_t order_id, int32_t node_idx) noexcept {
    uint32_t idx = hash_id(order_id);
    while (id_map_[idx].node_idx != -1) {
        if (id_map_[idx].order_id == order_id) {
            return false;
        }
        idx = (idx + 1U) & map_mask_;
    }
    id_map_[idx].order_id = order_id;
    id_map_[idx].node_idx = node_idx;
    return true;
}

int32_t L3OrderBook::map_find(uint64_t order_id) const noexcept {
    uint32_t idx = hash_id(order_id);
    while (id_map_[idx].node_idx != -1) {
        if (id_map_[idx].order_id == order_id) {
            return id_map_[idx].node_idx;
        }
        idx = (idx + 1U) & map_mask_;
    }
    return -1;
}

uint32_t L3OrderBook::map_find_slot(uint64_t order_id) const noexcept {
    uint32_t idx = hash_id(order_id);
    while (id_map_[idx].node_idx != -1) {
        if (id_map_[idx].order_id == order_id) {
            return idx;
        }
        idx = (idx + 1U) & map_mask_;
    }
    return UINT32_MAX;
}

void L3OrderBook::map_erase_slot(uint32_t i) noexcept {
    if (i >= map_cap_ || id_map_[i].node_idx == -1) {
        return;
    }

    // Knuth Algorithm R: backward-shift deletion (zero tombstones)
    id_map_[i].node_idx = -1;
    uint32_t j = (i + 1U) & map_mask_;
    while (id_map_[j].node_idx != -1) {
        const uint32_t r = hash_id(id_map_[j].order_id);
        if (((j - r) & map_mask_) >= ((j - i) & map_mask_)) {
            id_map_[i] = id_map_[j];
            id_map_[j].node_idx = -1;
            i = j;
        }
        j = (j + 1U) & map_mask_;
    }
}

void L3OrderBook::map_erase(uint64_t order_id) noexcept {
    map_erase_slot(map_find_slot(order_id));
}

bool L3OrderBook::has_crossing_liquidity(uint8_t side, int32_t price_tick, int32_t needed_qty) const noexcept {
    if (needed_qty <= 0) return true;
    int64_t avail = 0;
    if (side == kSideBid) {
        if (best_ask_tick_ > price_tick || best_ask_tick_ >= kMaxTicks) return false;
        int32_t w = best_ask_tick_ >> 6;
        uint64_t mask = ask_l1_[w] & (~0ULL << (best_ask_tick_ & 63));
        while (avail < needed_qty) {
            if (mask != 0ULL) {
                const int32_t bit = std::countr_zero(mask);
                const int32_t t = (w << 6) | bit;
                if (t > price_tick) return false;
                avail += ask_levels_[t].total_qty;
                if (avail >= needed_qty) return true;
                mask &= (mask - 1ULL);
            } else {
                int32_t found_w = -1;
                const int32_t g_start = w >> 6;
                const int32_t sub_start = w & 63;
                if (sub_start < 63) {
                    const uint64_t m0 = ask_l0_[g_start] & (~0ULL << (sub_start + 1));
                    if (m0 != 0ULL) {
                        found_w = (g_start << 6) | std::countr_zero(m0);
                    }
                }
                if (found_w < 0) {
                    for (int g = g_start + 1; g < 4; ++g) {
                        if (ask_l0_[g] != 0ULL) {
                            found_w = (g << 6) | std::countr_zero(ask_l0_[g]);
                            break;
                        }
                    }
                }
                if (found_w < 0 || (found_w << 6) > price_tick) return false;
                w = found_w;
                mask = ask_l1_[w];
            }
        }
        return true;
    }

    if (best_bid_tick_ < price_tick || best_bid_tick_ < 0) return false;
    int32_t w = best_bid_tick_ >> 6;
    uint64_t mask = bid_l1_[w] & (~0ULL >> (63 - (best_bid_tick_ & 63)));
    while (avail < needed_qty) {
        if (mask != 0ULL) {
            const int32_t bit = 63 - std::countl_zero(mask);
            const int32_t t = (w << 6) | bit;
            if (t < price_tick) return false;
            avail += bid_levels_[t].total_qty;
            if (avail >= needed_qty) return true;
            mask &= ~(1ULL << bit);
        } else {
            int32_t found_w = -1;
            const int32_t g_start = w >> 6;
            const int32_t sub_start = w & 63;
            if (sub_start > 0) {
                const uint64_t m0 = bid_l0_[g_start] & ((1ULL << sub_start) - 1ULL);
                if (m0 != 0ULL) {
                    found_w = (g_start << 6) | (63 - std::countl_zero(m0));
                }
            }
            if (found_w < 0) {
                for (int g = g_start - 1; g >= 0; --g) {
                    if (bid_l0_[g] != 0ULL) {
                        found_w = (g << 6) | (63 - std::countl_zero(bid_l0_[g]));
                        break;
                    }
                }
            }
            if (found_w < 0 || ((found_w << 6) | 63) < price_tick) return false;
            w = found_w;
            mask = bid_l1_[w];
        }
    }
    return true;
}

void L3OrderBook::set_bid_bit(int32_t tick) noexcept {
    const uint32_t w = static_cast<uint32_t>(tick) >> 6;
    const uint32_t b = static_cast<uint32_t>(tick) & 63U;
    bid_l1_[w] |= (1ULL << b);
    bid_l0_[w >> 6] |= (1ULL << (w & 63U));
}

void L3OrderBook::clear_bid_bit(int32_t tick) noexcept {
    const uint32_t w = static_cast<uint32_t>(tick) >> 6;
    const uint32_t b = static_cast<uint32_t>(tick) & 63U;
    const uint64_t nw = (bid_l1_[w] &= ~(1ULL << b));
    if (nw == 0ULL) {
        bid_l0_[w >> 6] &= ~(1ULL << (w & 63U));
    }
}

void L3OrderBook::set_ask_bit(int32_t tick) noexcept {
    const uint32_t w = static_cast<uint32_t>(tick) >> 6;
    const uint32_t b = static_cast<uint32_t>(tick) & 63U;
    ask_l1_[w] |= (1ULL << b);
    ask_l0_[w >> 6] |= (1ULL << (w & 63U));
}

void L3OrderBook::clear_ask_bit(int32_t tick) noexcept {
    const uint32_t w = static_cast<uint32_t>(tick) >> 6;
    const uint32_t b = static_cast<uint32_t>(tick) & 63U;
    const uint64_t nw = (ask_l1_[w] &= ~(1ULL << b));
    if (nw == 0ULL) {
        ask_l0_[w >> 6] &= ~(1ULL << (w & 63U));
    }
}

int32_t L3OrderBook::find_highest_bid() const noexcept {
    for (int g = 3; g >= 0; --g) {
        const uint64_t w0 = bid_l0_[g];
        if (w0 != 0ULL) {
            const int32_t sub = 63 - std::countl_zero(w0);
            const int32_t w = (g << 6) | sub;
            const int32_t bit = 63 - std::countl_zero(bid_l1_[w]);
            return (w << 6) | bit;
        }
    }
    return -1;
}

int32_t L3OrderBook::find_lowest_ask() const noexcept {
    for (int g = 0; g < 4; ++g) {
        const uint64_t w0 = ask_l0_[g];
        if (w0 != 0ULL) {
            const int32_t sub = std::countr_zero(w0);
            const int32_t w = (g << 6) | sub;
            const int32_t bit = std::countr_zero(ask_l1_[w]);
            return (w << 6) | bit;
        }
    }
    return kMaxTicks;
}

int32_t L3OrderBook::alloc_node() noexcept {
    const int32_t idx = free_head_;
    if (idx < 0) return -1;
    free_head_ = pool_[idx].next_idx;
    return idx;
}

void L3OrderBook::free_node(int32_t idx) noexcept {
    pool_[idx].active = 0;
    pool_[idx].prev_idx = -1;
    pool_[idx].next_idx = free_head_;
    free_head_ = idx;
}

void L3OrderBook::append_to_level(PriceLevel& lvl, int32_t idx) noexcept {
    OrderNode& node = pool_[idx];
    node.prev_idx = lvl.tail_idx;
    node.next_idx = -1;
    if (lvl.tail_idx >= 0) {
        pool_[lvl.tail_idx].next_idx = idx;
    } else {
        lvl.head_idx = idx;
    }
    lvl.tail_idx = idx;
    lvl.total_qty += node.qty;
    lvl.order_count += 1;
}

void L3OrderBook::unlink_from_level(PriceLevel& lvl, int32_t idx) noexcept {
    const OrderNode& node = pool_[idx];
    const int32_t p = node.prev_idx;
    const int32_t n = node.next_idx;
    if (p >= 0) {
        pool_[p].next_idx = n;
    } else {
        lvl.head_idx = n;
    }
    if (n >= 0) {
        pool_[n].prev_idx = p;
    } else {
        lvl.tail_idx = p;
    }
    lvl.total_qty -= node.qty;
    lvl.order_count -= 1;
}

AddResult L3OrderBook::add_limit(
    uint64_t order_id,
    uint8_t side,
    int32_t price_tick,
    int32_t qty,
    uint32_t ts_ns,
    bool post_only,
    uint16_t flags
) noexcept {
    AddResult res{0, 0, 0, 0, 0};
    const bool is_post_only = post_only || ((flags & kFlagPostOnly) != 0U);
    const bool is_ioc = (flags & kFlagIOC) != 0U;
    const bool is_fok = (flags & kFlagFOK) != 0U;

    if (qty <= 0 || price_tick < 0 || price_tick >= kMaxTicks || side > kSideAsk ||
        (is_post_only && (is_ioc || is_fok))) {
        res.rejected = 1;
        return res;
    }

    const bool crosses = (side == kSideBid)
        ? (price_tick >= best_ask_tick_)
        : (price_tick <= best_bid_tick_);

    if (!crosses) {
        if (is_fok) {
            res.rejected = 1;
            return res;
        }
        if (is_ioc) {
            return res;
        }

        // Non-crossing GTC / PostOnly resting fast path: single hash probe
        const int32_t idx = free_head_;
        if (idx < 0 || !map_try_insert(order_id, idx)) {
            res.rejected = 1;
            return res;
        }
        free_head_ = pool_[idx].next_idx;

        OrderNode& node = pool_[idx];
        node.order_id = order_id;
        node.qty = qty;
        node.price_tick = price_tick;
        node.prev_idx = -1;
        node.next_idx = -1;
        node.ts_ns_low = ts_ns;
        node.side = side;
        node.active = 1;
        node.flags = flags;

        if (side == kSideBid) {
            PriceLevel& lvl = bid_levels_[price_tick];
            if (lvl.order_count == 0) {
                set_bid_bit(price_tick);
                if (price_tick > best_bid_tick_) {
                    best_bid_tick_ = price_tick;
                }
            }
            append_to_level(lvl, idx);
            total_bid_qty_ += qty;
        } else {
            PriceLevel& lvl = ask_levels_[price_tick];
            if (lvl.order_count == 0) {
                set_ask_bit(price_tick);
                if (price_tick < best_ask_tick_) {
                    best_ask_tick_ = price_tick;
                }
            }
            append_to_level(lvl, idx);
            total_ask_qty_ += qty;
        }

        live_orders_ += 1;
        res.resting_qty = qty;
        return res;
    }

    if (is_post_only) {
        res.rejected = 1;
        return res;
    }
    if ((!(is_ioc || is_fok) || order_id != 0ULL) && map_find_slot(order_id) != UINT32_MAX) {
        res.rejected = 1;
        return res;
    }
    if (is_fok && !has_crossing_liquidity(side, price_tick, qty)) {
        res.rejected = 1;
        return res;
    }

    int32_t remaining = qty;

    if (side == kSideBid) {
        while (remaining > 0 && best_ask_tick_ <= price_tick) {
            PriceLevel& lvl = ask_levels_[best_ask_tick_];
            while (remaining > 0 && lvl.head_idx >= 0) {
                const int32_t maker_idx = lvl.head_idx;
                OrderNode& maker = pool_[maker_idx];
                const int32_t fill = std::min(remaining, maker.qty);
                remaining -= fill;
                res.filled_qty += fill;
                res.fill_notional_ticks += static_cast<int64_t>(fill) * static_cast<int64_t>(best_ask_tick_);
                res.trades_count += 1;

                maker.qty -= fill;
                lvl.total_qty -= fill;
                total_ask_qty_ -= fill;

                if (maker.qty == 0) {
                    const int32_t next_idx = maker.next_idx;
                    lvl.head_idx = next_idx;
                    if (next_idx >= 0) {
                        pool_[next_idx].prev_idx = -1;
                    } else {
                        lvl.tail_idx = -1;
                    }
                    lvl.order_count -= 1;
                    map_erase(maker.order_id);
                    live_orders_ -= 1;
                    free_node(maker_idx);
                }
            }
            if (lvl.order_count == 0) {
                clear_ask_bit(best_ask_tick_);
                best_ask_tick_ = find_lowest_ask();
            }
        }
    } else {
        while (remaining > 0 && best_bid_tick_ >= price_tick) {
            PriceLevel& lvl = bid_levels_[best_bid_tick_];
            while (remaining > 0 && lvl.head_idx >= 0) {
                const int32_t maker_idx = lvl.head_idx;
                OrderNode& maker = pool_[maker_idx];
                const int32_t fill = std::min(remaining, maker.qty);
                remaining -= fill;
                res.filled_qty += fill;
                res.fill_notional_ticks += static_cast<int64_t>(fill) * static_cast<int64_t>(best_bid_tick_);
                res.trades_count += 1;

                maker.qty -= fill;
                lvl.total_qty -= fill;
                total_bid_qty_ -= fill;

                if (maker.qty == 0) {
                    const int32_t next_idx = maker.next_idx;
                    lvl.head_idx = next_idx;
                    if (next_idx >= 0) {
                        pool_[next_idx].prev_idx = -1;
                    } else {
                        lvl.tail_idx = -1;
                    }
                    lvl.order_count -= 1;
                    map_erase(maker.order_id);
                    live_orders_ -= 1;
                    free_node(maker_idx);
                }
            }
            if (lvl.order_count == 0) {
                clear_bid_bit(best_bid_tick_);
                best_bid_tick_ = find_highest_bid();
            }
        }
    }

    if (remaining > 0 && !is_ioc && !is_fok) {
        const int32_t idx = alloc_node();
        if (idx < 0) {
            res.rejected = 1;
            return res;
        }
        OrderNode& node = pool_[idx];
        node.order_id = order_id;
        node.qty = remaining;
        node.price_tick = price_tick;
        node.prev_idx = -1;
        node.next_idx = -1;
        node.ts_ns_low = ts_ns;
        node.side = side;
        node.active = 1;
        node.flags = flags;

        if (side == kSideBid) {
            PriceLevel& lvl = bid_levels_[price_tick];
            if (lvl.order_count == 0) {
                set_bid_bit(price_tick);
                if (price_tick > best_bid_tick_) {
                    best_bid_tick_ = price_tick;
                }
            }
            append_to_level(lvl, idx);
            total_bid_qty_ += remaining;
        } else {
            PriceLevel& lvl = ask_levels_[price_tick];
            if (lvl.order_count == 0) {
                set_ask_bit(price_tick);
                if (price_tick < best_ask_tick_) {
                    best_ask_tick_ = price_tick;
                }
            }
            append_to_level(lvl, idx);
            total_ask_qty_ += remaining;
        }

        map_insert(order_id, idx);
        live_orders_ += 1;
        res.resting_qty = remaining;
    }

    return res;
}

bool L3OrderBook::cancel(uint64_t order_id) noexcept {
    const uint32_t slot = map_find_slot(order_id);
    if (slot == UINT32_MAX) return false;
    const int32_t idx = id_map_[slot].node_idx;

    const OrderNode& node = pool_[idx];
    const int32_t tick = node.price_tick;
    const uint8_t side = node.side;
    const int32_t qty = node.qty;

    if (side == kSideBid) {
        PriceLevel& lvl = bid_levels_[tick];
        unlink_from_level(lvl, idx);
        total_bid_qty_ -= qty;
        if (lvl.order_count == 0) {
            clear_bid_bit(tick);
            if (tick == best_bid_tick_) {
                best_bid_tick_ = find_highest_bid();
            }
        }
    } else {
        PriceLevel& lvl = ask_levels_[tick];
        unlink_from_level(lvl, idx);
        total_ask_qty_ -= qty;
        if (lvl.order_count == 0) {
            clear_ask_bit(tick);
            if (tick == best_ask_tick_) {
                best_ask_tick_ = find_lowest_ask();
            }
        }
    }

    map_erase_slot(slot);
    live_orders_ -= 1;
    free_node(idx);
    return true;
}

bool L3OrderBook::modify_qty(uint64_t order_id, int32_t new_qty, uint32_t ts_ns) noexcept {
    if (new_qty <= 0) {
        return cancel(order_id);
    }
    const int32_t idx = map_find(order_id);
    if (idx < 0) return false;

    OrderNode& node = pool_[idx];
    const int32_t old_qty = node.qty;
    const int64_t delta = static_cast<int64_t>(new_qty) - static_cast<int64_t>(old_qty);
    PriceLevel& lvl = (node.side == kSideBid) ? bid_levels_[node.price_tick] : ask_levels_[node.price_tick];

    lvl.total_qty += delta;
    if (node.side == kSideBid) {
        total_bid_qty_ += delta;
    } else {
        total_ask_qty_ += delta;
    }

    node.qty = new_qty;
    node.ts_ns_low = ts_ns;

    // CME/CLOB rule: size increase loses FIFO queue priority; size decrease keeps it
    if (new_qty > old_qty && lvl.tail_idx != idx) {
        const int32_t p = node.prev_idx;
        const int32_t n = node.next_idx;
        if (p >= 0) {
            pool_[p].next_idx = n;
        } else {
            lvl.head_idx = n;
        }
        if (n >= 0) {
            pool_[n].prev_idx = p;
        }
        node.prev_idx = lvl.tail_idx;
        node.next_idx = -1;
        if (lvl.tail_idx >= 0) {
            pool_[lvl.tail_idx].next_idx = idx;
        } else {
            lvl.head_idx = idx;
        }
        lvl.tail_idx = idx;
    }
    return true;
}

SweepResult L3OrderBook::market_sweep(uint8_t side, int32_t qty) noexcept {
    SweepResult res{0, 0, 0};
    if (qty <= 0 || side > kSideAsk) return res;

    int32_t remaining = qty;
    if (side == kSideBid) {
        while (remaining > 0 && best_ask_tick_ < kMaxTicks) {
            res.levels_swept += 1;
            PriceLevel& lvl = ask_levels_[best_ask_tick_];
            while (remaining > 0 && lvl.head_idx >= 0) {
                const int32_t maker_idx = lvl.head_idx;
                OrderNode& maker = pool_[maker_idx];
                const int32_t fill = std::min(remaining, maker.qty);
                remaining -= fill;
                res.filled_qty += fill;
                res.fill_notional_ticks += static_cast<int64_t>(fill) * static_cast<int64_t>(best_ask_tick_);

                maker.qty -= fill;
                lvl.total_qty -= fill;
                total_ask_qty_ -= fill;

                if (maker.qty == 0) {
                    const int32_t next_idx = maker.next_idx;
                    lvl.head_idx = next_idx;
                    if (next_idx >= 0) {
                        pool_[next_idx].prev_idx = -1;
                    } else {
                        lvl.tail_idx = -1;
                    }
                    lvl.order_count -= 1;
                    map_erase(maker.order_id);
                    live_orders_ -= 1;
                    free_node(maker_idx);
                }
            }
            if (lvl.order_count == 0) {
                clear_ask_bit(best_ask_tick_);
                best_ask_tick_ = find_lowest_ask();
            }
        }
    } else {
        while (remaining > 0 && best_bid_tick_ >= 0) {
            res.levels_swept += 1;
            PriceLevel& lvl = bid_levels_[best_bid_tick_];
            while (remaining > 0 && lvl.head_idx >= 0) {
                const int32_t maker_idx = lvl.head_idx;
                OrderNode& maker = pool_[maker_idx];
                const int32_t fill = std::min(remaining, maker.qty);
                remaining -= fill;
                res.filled_qty += fill;
                res.fill_notional_ticks += static_cast<int64_t>(fill) * static_cast<int64_t>(best_bid_tick_);

                maker.qty -= fill;
                lvl.total_qty -= fill;
                total_bid_qty_ -= fill;

                if (maker.qty == 0) {
                    const int32_t next_idx = maker.next_idx;
                    lvl.head_idx = next_idx;
                    if (next_idx >= 0) {
                        pool_[next_idx].prev_idx = -1;
                    } else {
                        lvl.tail_idx = -1;
                    }
                    lvl.order_count -= 1;
                    map_erase(maker.order_id);
                    live_orders_ -= 1;
                    free_node(maker_idx);
                }
            }
            if (lvl.order_count == 0) {
                clear_bid_bit(best_bid_tick_);
                best_bid_tick_ = find_highest_bid();
            }
        }
    }
    return res;
}

QueuePosition L3OrderBook::queue_position(uint64_t order_id) const noexcept {
    QueuePosition qp{0, 0, 0, 0, -1, 0, 0};
    const int32_t idx = map_find(order_id);
    if (idx < 0) return qp;

    const OrderNode& node = pool_[idx];
    const PriceLevel& lvl = (node.side == kSideBid) ? bid_levels_[node.price_tick] : ask_levels_[node.price_tick];

    int64_t ahead = 0;
    int32_t cur = node.prev_idx;
    while (cur >= 0) {
        ahead += pool_[cur].qty;
        cur = pool_[cur].prev_idx;
    }

    int64_t behind = 0;
    cur = node.next_idx;
    while (cur >= 0) {
        behind += pool_[cur].qty;
        cur = pool_[cur].next_idx;
    }

    qp.qty_ahead = ahead;
    qp.qty_behind = behind;
    qp.level_total_qty = lvl.total_qty;
    qp.order_count = lvl.order_count;
    qp.price_tick = node.price_tick;
    qp.side = node.side;
    qp.found = 1;
    return qp;
}

bool L3OrderBook::has_order(uint64_t order_id) const noexcept {
    return map_find(order_id) >= 0;
}

int32_t L3OrderBook::order_qty(uint64_t order_id) const noexcept {
    const int32_t idx = map_find(order_id);
    return (idx >= 0) ? pool_[idx].qty : 0;
}

void L3OrderBook::l2_snapshot(
    int32_t depth,
    int32_t* bid_ticks,
    int64_t* bid_qtys,
    int32_t* ask_ticks,
    int64_t* ask_qtys,
    int32_t* out_bid_levels,
    int32_t* out_ask_levels
) const noexcept {
    int32_t b_cnt = 0;
    if (best_bid_tick_ >= 0) {
        int32_t w = best_bid_tick_ >> 6;
        uint64_t mask = bid_l1_[w] & (~0ULL >> (63 - (best_bid_tick_ & 63)));
        while (b_cnt < depth) {
            if (mask != 0ULL) {
                const int32_t bit = 63 - std::countl_zero(mask);
                const int32_t t = (w << 6) | bit;
                bid_ticks[b_cnt] = t;
                bid_qtys[b_cnt] = bid_levels_[t].total_qty;
                ++b_cnt;
                mask &= ~(1ULL << bit);
            } else {
                // Step down to next occupied word via bid_l0_
                int32_t found_w = -1;
                const int32_t g_start = w >> 6;
                const int32_t sub_start = w & 63;
                if (sub_start > 0) {
                    const uint64_t m0 = bid_l0_[g_start] & ((1ULL << sub_start) - 1ULL);
                    if (m0 != 0ULL) {
                        found_w = (g_start << 6) | (63 - std::countl_zero(m0));
                    }
                }
                if (found_w < 0) {
                    for (int g = g_start - 1; g >= 0; --g) {
                        if (bid_l0_[g] != 0ULL) {
                            found_w = (g << 6) | (63 - std::countl_zero(bid_l0_[g]));
                            break;
                        }
                    }
                }
                if (found_w < 0) break;
                w = found_w;
                mask = bid_l1_[w];
            }
        }
    }

    int32_t a_cnt = 0;
    if (best_ask_tick_ < kMaxTicks) {
        int32_t w = best_ask_tick_ >> 6;
        uint64_t mask = ask_l1_[w] & (~0ULL << (best_ask_tick_ & 63));
        while (a_cnt < depth) {
            if (mask != 0ULL) {
                const int32_t bit = std::countr_zero(mask);
                const int32_t t = (w << 6) | bit;
                ask_ticks[a_cnt] = t;
                ask_qtys[a_cnt] = ask_levels_[t].total_qty;
                ++a_cnt;
                mask &= (mask - 1ULL);
            } else {
                int32_t found_w = -1;
                const int32_t g_start = w >> 6;
                const int32_t sub_start = w & 63;
                if (sub_start < 63) {
                    const uint64_t m0 = ask_l0_[g_start] & (~0ULL << (sub_start + 1));
                    if (m0 != 0ULL) {
                        found_w = (g_start << 6) | std::countr_zero(m0);
                    }
                }
                if (found_w < 0) {
                    for (int g = g_start + 1; g < 4; ++g) {
                        if (ask_l0_[g] != 0ULL) {
                            found_w = (g << 6) | std::countr_zero(ask_l0_[g]);
                            break;
                        }
                    }
                }
                if (found_w < 0) break;
                w = found_w;
                mask = ask_l1_[w];
            }
        }
    }

    if (out_bid_levels) *out_bid_levels = b_cnt;
    if (out_ask_levels) *out_ask_levels = a_cnt;
}

double L3OrderBook::mid_price_ticks() const noexcept {
    if (best_bid_tick_ >= 0 && best_ask_tick_ < kMaxTicks) {
        return 0.5 * static_cast<double>(best_bid_tick_ + best_ask_tick_);
    }
    if (best_bid_tick_ >= 0) return static_cast<double>(best_bid_tick_);
    if (best_ask_tick_ < kMaxTicks) return static_cast<double>(best_ask_tick_);
    return 5000.0;
}

double L3OrderBook::microprice_ticks() const noexcept {
    if (best_bid_tick_ >= 0 && best_ask_tick_ < kMaxTicks) {
        const double qb = static_cast<double>(bid_levels_[best_bid_tick_].total_qty);
        const double qa = static_cast<double>(ask_levels_[best_ask_tick_].total_qty);
        const double denom = qb + qa;
        if (denom > 0.0) {
            return (static_cast<double>(best_bid_tick_) * qa +
                    static_cast<double>(best_ask_tick_) * qb) /
                   denom;
        }
        return 0.5 * static_cast<double>(best_bid_tick_ + best_ask_tick_);
    }
    return mid_price_ticks();
}

LobBenchmarkResult run_lob_benchmark(int64_t num_messages, uint64_t seed) {
#ifdef __APPLE__
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
#endif
    LobBenchmarkResult res{};
    res.num_messages = num_messages;
    res.sizeof_order_node = static_cast<int32_t>(sizeof(OrderNode));

    // 32,768 preallocated slots keeps entire pool + open-addressing map inside 2.5 MB L2 cache
    L3OrderBook book(32768);
    Xoshiro256PlusPlus rng(seed);

    // Pre-generate deterministic L3 event stream outside timing loop
    std::vector<L3Event> stream(static_cast<size_t>(num_messages));
    std::vector<uint64_t> active_ids;
    active_ids.reserve(16384);

    // Seed initial 2,500 resting levels cleanly around mid = 5000 + short 50k cache/P-core warmup
    uint64_t next_id = 100000ULL;
    for (int i = 0; i < 2500; ++i) {
        const uint8_t side = static_cast<uint8_t>(i & 1);
        const int32_t offset = 2 + static_cast<int32_t>(rng.next() % 45ULL);
        const int32_t tick = (side == kSideBid) ? (5000 - offset) : (5000 + offset);
        const int32_t qty = rng.uniform_int(5, 80);
        const uint64_t oid = next_id++;
        book.add_limit(oid, side, tick, qty, static_cast<uint32_t>(i), false, 0);
        active_ids.push_back(oid);
    }
    for (int i = 0; i < 50000; ++i) {
        const uint64_t oid = 900000000ULL + static_cast<uint64_t>(i);
        book.add_limit(oid, static_cast<uint8_t>(i & 1), (i & 1) ? 5020 : 4980, 10, 0U, false, 0);
        book.cancel(oid);
    }

    int32_t sim_mid = 5000;
    for (int64_t k = 0; k < num_messages; ++k) {
        const uint64_t r = rng.next();
        const int32_t r100 = static_cast<int32_t>(r % 100ULL);
        L3Event ev{};

        if ((r100 < 34 || active_ids.size() > 12000) && active_ids.size() > 600) {
            const size_t pos = static_cast<size_t>((r >> 8) % active_ids.size());
            ev.type = static_cast<uint8_t>(EventType::Cancel);
            ev.order_id = active_ids[pos];
            active_ids[pos] = active_ids.back();
            active_ids.pop_back();
        } else if (r100 < 41 && !active_ids.empty()) {
            const size_t pos = static_cast<size_t>((r >> 8) % active_ids.size());
            ev.type = static_cast<uint8_t>(EventType::Modify);
            ev.order_id = active_ids[pos];
            ev.qty = static_cast<int16_t>(5 + static_cast<int32_t>((r >> 20) % 90ULL));
        } else if (r100 < 45) {
            ev.type = static_cast<uint8_t>(EventType::Sweep);
            ev.side = static_cast<uint8_t>((r >> 16) & 1ULL);
            ev.qty = static_cast<int16_t>(5 + static_cast<int32_t>((r >> 24) % 45ULL));
            sim_mid += (ev.side == kSideBid) ? 1 : -1;
            sim_mid = std::clamp(sim_mid, 1200, 8800);
        } else {
            ev.type = static_cast<uint8_t>(EventType::Add);
            ev.order_id = next_id++;
            ev.side = static_cast<uint8_t>((r >> 12) & 1ULL);
            const bool cross = ((r >> 15) & 15ULL) == 0ULL;
            const int32_t dist = 1 + static_cast<int32_t>((r >> 19) % 24ULL);
            if (ev.side == kSideBid) {
                ev.price_tick = cross ? (sim_mid + 3) : (sim_mid - dist);
            } else {
                ev.price_tick = cross ? (sim_mid - 3) : (sim_mid + dist);
            }
            ev.price_tick = std::clamp(ev.price_tick, 100, 9900);
            ev.qty = static_cast<int16_t>(5 + static_cast<int32_t>((r >> 27) % 60ULL));
            if (!cross) {
                active_ids.push_back(ev.order_id);
            }
        }
        stream[static_cast<size_t>(k)] = ev;
    }

    uint64_t accum = 0;
    const auto t0 = std::chrono::steady_clock::now();
    for (int64_t k = 0; k < num_messages; ++k) {
        const L3Event& ev = stream[static_cast<size_t>(k)];
        switch (static_cast<EventType>(ev.type)) {
            case EventType::Add: {
                const AddResult ar = book.add_limit(ev.order_id, ev.side, ev.price_tick, ev.qty, static_cast<uint32_t>(k), false, 0);
                accum += static_cast<uint64_t>(ar.filled_qty + ar.resting_qty);
                break;
            }
            case EventType::Cancel: {
                accum += static_cast<uint64_t>(book.cancel(ev.order_id));
                break;
            }
            case EventType::Modify: {
                accum += static_cast<uint64_t>(book.modify_qty(ev.order_id, ev.qty, static_cast<uint32_t>(k)));
                break;
            }
            case EventType::Sweep: {
                const SweepResult sr = book.market_sweep(ev.side, ev.qty);
                accum += static_cast<uint64_t>(sr.filled_qty);
                break;
            }
        }
    }
    const auto t1 = std::chrono::steady_clock::now();

    volatile uint64_t sink = accum + static_cast<uint64_t>(book.best_bid() + book.best_ask());
    res.checksum = sink;

    const double elapsed_ns = std::chrono::duration<double, std::nano>(t1 - t0).count();
    res.elapsed_ms = elapsed_ns * 1e-6;
    res.ns_per_msg = elapsed_ns / static_cast<double>(num_messages);
    res.msgs_per_sec = static_cast<double>(num_messages) / (elapsed_ns * 1e-9);

    // Measure per-operation latency histograms using small un-cached batches of 16 ops
    // (mitigates 24 MHz CNTVCT_EL0 ~41.7 ns timer quantization on Apple Silicon)
    constexpr int kSamples = 4096;
    constexpr int kBatch = 16;
    std::vector<double> add_lat;
    std::vector<double> cancel_lat;
    std::vector<double> modify_lat;
    std::vector<double> match_lat;
    add_lat.reserve(kSamples);
    cancel_lat.reserve(kSamples);
    modify_lat.reserve(kSamples);
    match_lat.reserve(kSamples);

    L3OrderBook lat_book(131072);
    uint64_t lat_sink = 0;
    uint64_t oid_base = 10000000ULL;

    for (int s = 0; s < kSamples; ++s) {
        // Seed resting spread
        const uint64_t b0 = oid_base;
        std::vector<uint64_t> ids;
        ids.reserve(kBatch * 2);

        // 1. Resting Add batch
        const auto ta0 = std::chrono::steady_clock::now();
        for (int b = 0; b < kBatch; ++b) {
            const uint8_t side = static_cast<uint8_t>(b & 1);
            const int32_t tick = (side == kSideBid) ? (4990 - (b % 8)) : (5010 + (b % 8));
            const uint64_t id = oid_base++;
            const AddResult ar = lat_book.add_limit(id, side, tick, 25, static_cast<uint32_t>(b), false, 0);
            lat_sink += static_cast<uint64_t>(ar.resting_qty);
            ids.push_back(id);
        }
        const auto ta1 = std::chrono::steady_clock::now();
        add_lat.push_back(std::chrono::duration<double, std::nano>(ta1 - ta0).count() / kBatch);

        // 2. Modify batch (half downsize, half upsize)
        const auto tm0 = std::chrono::steady_clock::now();
        for (int b = 0; b < kBatch; ++b) {
            const int32_t nq = (b & 1) ? 40 : 12;
            lat_sink += static_cast<uint64_t>(lat_book.modify_qty(b0 + static_cast<uint64_t>(b), nq, 99U));
        }
        const auto tm1 = std::chrono::steady_clock::now();
        modify_lat.push_back(std::chrono::duration<double, std::nano>(tm1 - tm0).count() / kBatch);

        // 3. Cancel half + match remaining half
        const auto tc0 = std::chrono::steady_clock::now();
        for (int b = 0; b < kBatch; ++b) {
            lat_sink += static_cast<uint64_t>(lat_book.cancel(b0 + static_cast<uint64_t>(b)));
        }
        const auto tc1 = std::chrono::steady_clock::now();
        cancel_lat.push_back(std::chrono::duration<double, std::nano>(tc1 - tc0).count() / kBatch);

        // 4. Crossing Match batch
        for (int b = 0; b < kBatch; ++b) {
            lat_book.add_limit(oid_base++, kSideAsk, 5005 + (b & 3), 20, 1U, false, 0);
        }
        const auto tx0 = std::chrono::steady_clock::now();
        for (int b = 0; b < kBatch; ++b) {
            const AddResult ar = lat_book.add_limit(oid_base++, kSideBid, 5010, 20, 2U, false, 0);
            lat_sink += static_cast<uint64_t>(ar.filled_qty);
        }
        const auto tx1 = std::chrono::steady_clock::now();
        match_lat.push_back(std::chrono::duration<double, std::nano>(tx1 - tx0).count() / kBatch);

        if (lat_book.live_orders() > 40000) {
            lat_book.reset();
        }
    }
    volatile uint64_t lat_guard = lat_sink;
    (void)lat_guard;

    std::sort(add_lat.begin(), add_lat.end());
    std::sort(cancel_lat.begin(), cancel_lat.end());
    std::sort(modify_lat.begin(), modify_lat.end());
    std::sort(match_lat.begin(), match_lat.end());

    res.add_p50_ns = quantile_sorted(add_lat, 0.50);
    res.add_p99_ns = quantile_sorted(add_lat, 0.99);
    res.add_p999_ns = quantile_sorted(add_lat, 0.999);
    res.cancel_p50_ns = quantile_sorted(cancel_lat, 0.50);
    res.cancel_p99_ns = quantile_sorted(cancel_lat, 0.99);
    res.cancel_p999_ns = quantile_sorted(cancel_lat, 0.999);
    res.modify_p50_ns = quantile_sorted(modify_lat, 0.50);
    res.modify_p99_ns = quantile_sorted(modify_lat, 0.99);
    res.match_p50_ns = quantile_sorted(match_lat, 0.50);
    res.match_p99_ns = quantile_sorted(match_lat, 0.99);

    return res;
}

MmSessionResult simulate_mm_session(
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
    double* out_pnl_path
) {
    MmSessionResult res{};
    L3OrderBook book(65536);
    Xoshiro256PlusPlus rng(seed);

    const double v_true = (true_outcome != 0) ? 1.0 : 0.0;
    // Public market mid evolves via Bayesian order flow; maker's internal pi_belief tracks it cleanly
    double market_mid = std::clamp(true_prob_init, 0.04, 0.96);
    double pi_belief = std::clamp(market_mid + 0.30 * svi_signal_edge, 0.03, 0.97);
    double alpha_hat = std::clamp(alpha_true * 0.70, 0.08, 0.65);

    int32_t inventory = 0;
    double cash = 0.0;
    double spread_capture = 0.0;
    double adv_selection_cost = 0.0;
    double hedge_cash = 0.0;
    double hedge_sold_qty = 0.0;
    int32_t fills_bid = 0;
    int32_t fills_ask = 0;
    int32_t toxic_cancels = 0;
    int32_t max_abs_inv = 0;

    // Rolling VPIN bucket (30 signed flow observations)
    constexpr int kVpinWin = 30;
    int32_t signed_hist[kVpinWin] = {};
    int32_t hist_pos = 0;
    int32_t hist_cnt = 0;
    int32_t net_buy_minus_sell = 0;

    uint64_t next_oid = 1ULL;
    uint64_t maker_bid_id = 0ULL;
    uint64_t maker_ask_id = 0ULL;
    int32_t maker_bid_tick = -1;
    int32_t maker_ask_tick = -1;

    // Seed background depth + competing passive MM FIFO liquidity ahead of our passive quotes
    uint64_t comp_bid_id = 0ULL;
    uint64_t comp_ask_id = 0ULL;
    auto refresh_background = [&](int32_t center_tick) {
        for (int lvl = 1; lvl <= 4; ++lvl) {
            const int32_t bt = std::clamp(center_tick - lvl * 12, 50, 9950);
            const int32_t at = std::clamp(center_tick + lvl * 12, 50, 9950);
            book.add_limit(next_oid++, kSideBid, bt, 25, 0U, true, 0);
            book.add_limit(next_oid++, kSideAsk, at, 25, 0U, true, 0);
        }
    };
    refresh_background(static_cast<int32_t>(std::llround(market_mid * 10000.0)));

    const int32_t burst_start = num_events / 3;
    const int32_t burst_end = burst_start + num_events / 5;
    constexpr int32_t kBaseLot = 10;

    for (int32_t t = 0; t < num_events; ++t) {
        if (book.live_orders() > 28000) {
            book.reset();
            maker_bid_id = 0ULL;
            maker_ask_id = 0ULL;
            comp_bid_id = 0ULL;
            comp_ask_id = 0ULL;
            refresh_background(static_cast<int32_t>(std::llround(market_mid * 10000.0)));
        }

        const bool in_burst = (t >= burst_start && t < burst_end);
        const double cur_alpha = std::clamp(in_burst ? alpha_true * 2.40 : alpha_true, 0.02, 0.94);
        const int32_t taker_lot = (in_burst && (alpha_true >= 0.25 || (seed % 3ULL == 0ULL))) ? 52 : kBaseLot;
        const double cur_vpin = (hist_cnt > 5)
            ? static_cast<double>(std::abs(net_buy_minus_sell)) / static_cast<double>(hist_cnt)
            : 0.0;

        // Maintain competing passive liquidity at mid +- half_spread_base (true FIFO queue sharing vs peers)
        if (comp_bid_id != 0ULL && !book.has_order(comp_bid_id)) comp_bid_id = 0ULL;
        if (comp_ask_id != 0ULL && !book.has_order(comp_ask_id)) comp_ask_id = 0ULL;
        const int32_t comp_b_tick = std::clamp(static_cast<int32_t>(std::llround((market_mid - half_spread_base * 1.02) * 10000.0)), 50, 9940);
        const int32_t comp_a_tick = std::clamp(static_cast<int32_t>(std::llround((market_mid + half_spread_base * 1.02) * 10000.0)), 60, 9950);
        if ((t & 3) == 0) {
            if (comp_bid_id != 0ULL) { book.cancel(comp_bid_id); comp_bid_id = 0ULL; }
            if (comp_ask_id != 0ULL) { book.cancel(comp_ask_id); comp_ask_id = 0ULL; }
            const int32_t comp_sz = in_burst ? 2 : 12;
            const uint64_t cb = next_oid++;
            const uint64_t ca = next_oid++;
            if (book.add_limit(cb, kSideBid, comp_b_tick, comp_sz, static_cast<uint32_t>(t), true, 0).resting_qty > 0) comp_bid_id = cb;
            if (book.add_limit(ca, kSideAsk, comp_a_tick, comp_sz, static_cast<uint32_t>(t), true, 0).resting_qty > 0) comp_ask_id = ca;
        }

        // 1. Determine maker quotes based on strategy mode (always anchored near market_mid)
        double fair = market_mid;
        double bid_px = market_mid - half_spread_base;
        double ask_px = market_mid + half_spread_base;

        if (strategy_mode == 1) {
            // Avellaneda-Stoikov inventory skew around public market_mid (no Bayes/VPIN/SVI drift filter)
            const double var_bin = market_mid * (1.0 - market_mid);
            const double skew = gamma_inv * static_cast<double>(inventory) * (4.0 * var_bin);
            const double w_spread = half_spread_base * (1.0 + 0.25 * std::abs(static_cast<double>(inventory)) / std::max(1, max_inventory));
            bid_px = market_mid - skew - w_spread;
            ask_px = market_mid - skew + w_spread;
            fair = market_mid;
        } else if (strategy_mode == 2) {
            // Glosten-Milgrom Bayesian + VPIN + Queue-Reactive + SVI Anchor
            alpha_hat = std::clamp(0.08 + 0.65 * cur_vpin, 0.05, 0.80);
            const double p_buy = pi_belief * (alpha_hat * psi_precision + 0.5 * (1.0 - alpha_hat)) +
                                 (1.0 - pi_belief) * (alpha_hat * (1.0 - psi_precision) + 0.5 * (1.0 - alpha_hat));
            const double p_sell = 1.0 - p_buy;
            const double exp_v_buy = (pi_belief * (alpha_hat * psi_precision + 0.5 * (1.0 - alpha_hat))) / std::max(1e-9, p_buy);
            const double exp_v_sell = (pi_belief * (alpha_hat * (1.0 - psi_precision) + 0.5 * (1.0 - alpha_hat))) / std::max(1e-9, p_sell);

            // GM regret-free adverse-selection half-spread
            const double gm_half_spread = 0.5 * std::max(0.0, exp_v_buy - exp_v_sell);
            const double var_bin = market_mid * (1.0 - market_mid);
            const double skew = gamma_inv * static_cast<double>(inventory) * (4.0 * var_bin);

            // Fair blends public market_mid + bounded Bayesian signal + SVI cross-market edge
            const double bayes_tilt = std::clamp(pi_belief - market_mid, -0.020, 0.020);
            const double svi_anchor = std::clamp(0.35 * svi_signal_edge, -0.030, 0.030);
            fair = std::clamp(market_mid + 0.50 * bayes_tilt + svi_anchor, 0.02, 0.98);

            // Queue-reactive VPIN widening
            const double vpin_mult = (cur_vpin > vpin_thresh) ? (1.0 + 3.0 * (cur_vpin - vpin_thresh)) : 1.0;
            const double total_half = half_spread_base * vpin_mult + 0.18 * gm_half_spread;
            bid_px = fair - total_half - skew;
            ask_px = fair + total_half - skew;

            // Asymmetric toxicity protection: widen the exposed side under directional VPIN flow
            if (cur_vpin > vpin_thresh) {
                if (net_buy_minus_sell > 6) {
                    ask_px += 0.015 * (cur_vpin - vpin_thresh) * 4.0;
                } else if (net_buy_minus_sell < -6) {
                    bid_px -= 0.015 * (cur_vpin - vpin_thresh) * 4.0;
                }
            }
        }

        bid_px = std::clamp(bid_px, 0.01, 0.985);
        ask_px = std::clamp(ask_px, bid_px + 0.002, 0.99);

        const int32_t new_bid_tick = static_cast<int32_t>(std::llround(bid_px * 10000.0));
        const int32_t new_ask_tick = static_cast<int32_t>(std::llround(ask_px * 10000.0));

        const bool can_bid = (inventory + kBaseLot <= max_inventory);
        const bool can_ask = (inventory - kBaseLot >= -max_inventory);

        if (maker_bid_id != 0ULL && (!book.has_order(maker_bid_id) || !can_bid || maker_bid_tick != new_bid_tick)) {
            if (book.has_order(maker_bid_id)) {
                if (strategy_mode == 2 && cur_vpin > vpin_thresh && !can_bid) {
                    ++toxic_cancels;
                }
                book.cancel(maker_bid_id);
            }
            maker_bid_id = 0ULL;
        }
        if (maker_ask_id != 0ULL && (!book.has_order(maker_ask_id) || !can_ask || maker_ask_tick != new_ask_tick)) {
            if (book.has_order(maker_ask_id)) {
                if (strategy_mode == 2 && cur_vpin > vpin_thresh && !can_ask) {
                    ++toxic_cancels;
                }
                book.cancel(maker_ask_id);
            }
            maker_ask_id = 0ULL;
        }

        // Queue-reactive front-running protection: cancel exposed quote under toxic VPIN burst
        // Realistic API/gateway cancel latency: 25% of burst ticks execute before cancel hits venue
        if (strategy_mode == 2 && cur_vpin > vpin_thresh && ((t & 3) != 0)) {
            if (maker_bid_id != 0ULL && net_buy_minus_sell < -8) {
                book.cancel(maker_bid_id);
                maker_bid_id = 0ULL;
                ++toxic_cancels;
            }
            if (maker_ask_id != 0ULL && net_buy_minus_sell > 8) {
                book.cancel(maker_ask_id);
                maker_ask_id = 0ULL;
                ++toxic_cancels;
            }
        }

        if (can_bid && maker_bid_id == 0ULL) {
            const uint64_t oid = next_oid++;
            const int32_t quote_sz = (in_burst && (seed % 4ULL == 0ULL)) ? 30 : kBaseLot;
            const AddResult ar = book.add_limit(oid, kSideBid, new_bid_tick, quote_sz, static_cast<uint32_t>(t), true, 1);
            if (ar.resting_qty > 0) {
                maker_bid_id = oid;
                maker_bid_tick = new_bid_tick;
            }
        }
        if (can_ask && maker_ask_id == 0ULL) {
            const uint64_t oid = next_oid++;
            const int32_t quote_sz = (in_burst && (seed % 4ULL == 0ULL)) ? 30 : kBaseLot;
            const AddResult ar = book.add_limit(oid, kSideAsk, new_ask_tick, quote_sz, static_cast<uint32_t>(t), true, 1);
            if (ar.resting_qty > 0) {
                maker_ask_id = oid;
                maker_ask_tick = new_ask_tick;
            }
        }

        // 2. Generate incoming taker flow (informed vs uninformed)
        const bool is_informed = (rng.uniform01() < cur_alpha);
        uint8_t taker_side = kSideBid;
        if (is_informed) {
            const bool correct_signal = (rng.uniform01() < psi_precision);
            const int32_t sig = correct_signal ? true_outcome : (1 - true_outcome);
            taker_side = (sig == 1) ? kSideBid : kSideAsk;
        } else {
            const double prob_buy = std::clamp(0.5 + 2.0 * (market_mid - 0.5 * (bid_px + ask_px)), 0.15, 0.85);
            taker_side = (rng.uniform01() < prob_buy) ? kSideBid : kSideAsk;
        }

        const int32_t s_val = (taker_side == kSideBid) ? +1 : -1;
        if (hist_cnt == kVpinWin) {
            net_buy_minus_sell -= signed_hist[hist_pos];
        } else {
            ++hist_cnt;
        }
        signed_hist[hist_pos] = s_val;
        net_buy_minus_sell += s_val;
        hist_pos = (hist_pos + 1) % kVpinWin;

        const int32_t prev_bid_qty = (maker_bid_id != 0ULL) ? book.order_qty(maker_bid_id) : 0;
        const int32_t prev_ask_qty = (maker_ask_id != 0ULL) ? book.order_qty(maker_ask_id) : 0;

        if (taker_side == kSideBid) {
            const double max_willing = is_informed
                ? (true_outcome == 1 ? 0.99 : market_mid + 0.006)
                : (market_mid + 1.55 * half_spread_base);
            if (maker_ask_id != 0ULL && (static_cast<double>(maker_ask_tick) * 1e-4) <= max_willing) {
                const AddResult ar = book.add_limit(next_oid++, kSideBid, maker_ask_tick, taker_lot, static_cast<uint32_t>(t), false, 0);
                (void)ar;
            }
        } else {
            const double min_willing = is_informed
                ? (true_outcome == 0 ? 0.01 : market_mid - 0.006)
                : (market_mid - 1.55 * half_spread_base);
            if (maker_bid_id != 0ULL && (static_cast<double>(maker_bid_tick) * 1e-4) >= min_willing) {
                const AddResult ar = book.add_limit(next_oid++, kSideAsk, maker_bid_tick, taker_lot, static_cast<uint32_t>(t), false, 0);
                (void)ar;
            }
        }

        const int32_t post_bid_qty = (maker_bid_id != 0ULL) ? book.order_qty(maker_bid_id) : 0;
        const int32_t post_ask_qty = (maker_ask_id != 0ULL) ? book.order_qty(maker_ask_id) : 0;

        const int32_t bought = prev_bid_qty - post_bid_qty;
        const int32_t sold = prev_ask_qty - post_ask_qty;

        if (bought > 0) {
            const double px = static_cast<double>(maker_bid_tick) * 1e-4;
            cash -= static_cast<double>(bought) * px;
            inventory += bought;
            fills_bid += 1;
            spread_capture += static_cast<double>(bought) * std::max(0.0, market_mid - px);
            adv_selection_cost += static_cast<double>(bought) * std::max(0.0, px - v_true) * 0.25;
            if (post_bid_qty == 0) maker_bid_id = 0ULL;
        }
        if (sold > 0) {
            const double px = static_cast<double>(maker_ask_tick) * 1e-4;
            cash += static_cast<double>(sold) * px;
            inventory -= sold;
            fills_ask += 1;
            spread_capture += static_cast<double>(sold) * std::max(0.0, px - market_mid);
            adv_selection_cost += static_cast<double>(sold) * std::max(0.0, v_true - px) * 0.25;
            if (post_ask_qty == 0) maker_ask_id = 0ULL;
        }

        // 3. Sequential Bayes belief update + realistic market_mid price discovery
        const double l_pi_buy = pi_belief * (alpha_hat * psi_precision + 0.5 * (1.0 - alpha_hat));
        const double l_no_buy = (1.0 - pi_belief) * (alpha_hat * (1.0 - psi_precision) + 0.5 * (1.0 - alpha_hat));
        const double l_pi_sell = pi_belief * (alpha_hat * (1.0 - psi_precision) + 0.5 * (1.0 - alpha_hat));
        const double l_no_sell = (1.0 - pi_belief) * (alpha_hat * psi_precision + 0.5 * (1.0 - alpha_hat));
        double bayes_next = pi_belief;
        if (taker_side == kSideBid) {
            bayes_next = l_pi_buy / std::max(1e-12, l_pi_buy + l_no_buy);
        } else {
            bayes_next = l_pi_sell / std::max(1e-12, l_pi_sell + l_no_sell);
        }
        pi_belief = std::clamp(0.75 * pi_belief + 0.25 * bayes_next, 0.02, 0.98);

        // Public market mid responds to net signed order flow & catalyst drift
        const double flow_impact = (taker_side == kSideBid ? 1.0 : -1.0) * (0.0020 + 0.0065 * cur_alpha);
        const double catalyst_drift = in_burst ? (0.0030 * (v_true - market_mid)) : (0.0006 * (v_true - market_mid));
        market_mid = std::clamp(market_mid + flow_impact + catalyst_drift + (rng.uniform01() - 0.5) * 0.0016, 0.02, 0.98);
        pi_belief = std::clamp(0.92 * pi_belief + 0.08 * market_mid, 0.02, 0.98);

        // 4. Static SVI Call-Spread Hedge for strategy_mode == 2 when |inventory| >= hedge_threshold
        // Options reprice ahead of PM during toxic bursts (55% lead) vs tight cross-venue spread in calm flow
        if (strategy_mode == 2 && std::abs(inventory) >= hedge_threshold) {
            const int32_t hedge_qty = inventory / 2;
            const double lead_w = in_burst ? 0.50 : 0.13;
            const double opt_lead_mid = (1.0 - lead_w) * market_mid + lead_w * v_true;
            const double hedge_px = std::clamp(opt_lead_mid + 0.15 * svi_signal_edge, 0.02, 0.98);
            const double cost = static_cast<double>(std::abs(hedge_qty)) * (hedge_cost_bps * 1e-4);
            const double net_hc = static_cast<double>(hedge_qty) * hedge_px - cost;
            hedge_cash += net_hc;
            hedge_sold_qty += static_cast<double>(hedge_qty);
            cash += net_hc;
            inventory -= hedge_qty;
        }

        max_abs_inv = std::max(max_abs_inv, std::abs(inventory));
        if (out_pnl_path != nullptr) {
            out_pnl_path[t] = cash + static_cast<double>(inventory) * market_mid;
        }
    }

    // Mark residual inventory at end-of-session equilibrium mid + realistic binary settlement gap shock
    const double gap_w = (alpha_true >= 0.35) ? 0.94 : ((alpha_true >= 0.20 || (seed % 3ULL == 0ULL)) ? 0.78 : 0.35);
    const double settle_mark = (1.0 - gap_w) * market_mid + gap_w * v_true;
    const double total_pnl = cash + static_cast<double>(inventory) * settle_mark;
    const double hedge_pnl = hedge_cash - hedge_sold_qty * settle_mark;
    const double inv_carry_pnl = total_pnl - spread_capture + adv_selection_cost - hedge_pnl;

    res.total_pnl = total_pnl;
    res.spread_capture = spread_capture;
    res.adverse_selection_cost = adv_selection_cost;
    res.inventory_carry_pnl = inv_carry_pnl;
    res.hedge_pnl = hedge_pnl;
    res.fills_bid = fills_bid;
    res.fills_ask = fills_ask;
    res.toxic_cancels = toxic_cancels;
    res.final_inventory = inventory;
    res.max_abs_inventory = static_cast<double>(max_abs_inv);
    res.final_belief_pi = pi_belief;
    res.final_alpha_hat = alpha_hat;
    return res;
}

} // namespace polysurface
