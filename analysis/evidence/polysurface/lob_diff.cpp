// Randomized differential test: polysurface::L3OrderBook vs a naive std::map reference book.
// Review harness only (not part of the repo).
#include "polysurface/lob.hpp"

#include <cstdio>
#include <cstdlib>
#include <deque>
#include <map>
#include <random>
#include <unordered_map>
#include <vector>
#include <algorithm>

using namespace polysurface;

struct ROrder { uint64_t id; int32_t qty; };
struct RefBook {
    std::map<int32_t, std::deque<ROrder>> bids, asks; // price -> FIFO
    struct Loc { uint8_t side; int32_t px; };
    std::unordered_map<uint64_t, Loc> where;
    int32_t cap;
    explicit RefBook(int32_t c) : cap(std::max<int32_t>(1024, c)) {}

    int32_t best_bid() const { return bids.empty() ? -1 : bids.rbegin()->first; }
    int32_t best_ask() const { return asks.empty() ? kMaxTicks : asks.begin()->first; }
    int64_t level_qty(const std::deque<ROrder>& q) const { int64_t s = 0; for (auto& o : q) s += o.qty; return s; }
    int64_t avail(uint8_t side, int32_t px) const { // liquidity crossable by an aggressor on `side`
        int64_t s = 0;
        if (side == kSideBid) { for (auto& [p, q] : asks) { if (p > px) break; s += level_qty(q); } }
        else { for (auto it = bids.rbegin(); it != bids.rend(); ++it) { if (it->first < px) break; s += level_qty(it->second); } }
        return s;
    }
    std::deque<ROrder>* find(uint64_t id, std::deque<ROrder>::iterator& oit) {
        auto w = where.find(id); if (w == where.end()) return nullptr;
        auto& m = (w->second.side == kSideBid) ? bids : asks;
        auto& q = m.at(w->second.px);
        for (auto it = q.begin(); it != q.end(); ++it) if (it->id == id) { oit = it; return &q; }
        std::abort();
    }
    void erase_level_if_empty(uint8_t side, int32_t px) {
        auto& m = (side == kSideBid) ? bids : asks;
        auto it = m.find(px); if (it != m.end() && it->second.empty()) m.erase(it);
    }
    int32_t match(uint8_t side, int32_t px, int32_t qty, int64_t& notional, bool limit) {
        int32_t rem = qty, filled = 0;
        if (side == kSideBid) {
            while (rem > 0 && !asks.empty() && (!limit || asks.begin()->first <= px)) {
                auto lit = asks.begin(); auto& q = lit->second;
                while (rem > 0 && !q.empty()) {
                    auto& mk = q.front(); int32_t f = std::min(rem, mk.qty);
                    rem -= f; filled += f; notional += int64_t(f) * lit->first; mk.qty -= f;
                    if (mk.qty == 0) { where.erase(mk.id); q.pop_front(); }
                }
                if (q.empty()) asks.erase(lit);
            }
        } else {
            while (rem > 0 && !bids.empty() && (!limit || bids.rbegin()->first >= px)) {
                auto lit = std::prev(bids.end()); auto& q = lit->second;
                while (rem > 0 && !q.empty()) {
                    auto& mk = q.front(); int32_t f = std::min(rem, mk.qty);
                    rem -= f; filled += f; notional += int64_t(f) * lit->first; mk.qty -= f;
                    if (mk.qty == 0) { where.erase(mk.id); q.pop_front(); }
                }
                if (q.empty()) bids.erase(lit);
            }
        }
        return filled;
    }
    AddResult add(uint64_t id, uint8_t side, int32_t px, int32_t qty, uint16_t flags) {
        AddResult r{0, 0, 0, 0, 0};
        bool po = flags & kFlagPostOnly, ioc = flags & kFlagIOC, fok = flags & kFlagFOK;
        if (qty <= 0 || px < 0 || px >= kMaxTicks || side > 1 || (po && (ioc || fok))) { r.rejected = 1; return r; }
        bool crosses = side == kSideBid ? px >= best_ask() : px <= best_bid();
        if (!crosses) {
            if (fok) { r.rejected = 1; return r; }
            if (ioc) return r;
            if (where.count(id) || (int32_t)where.size() >= cap) { r.rejected = 1; return r; }
            ((side == kSideBid) ? bids : asks)[px].push_back({id, qty}); where[id] = {side, px};
            r.resting_qty = qty; return r;
        }
        if (po) { r.rejected = 1; return r; }
        if (((!(ioc || fok)) || id != 0) && where.count(id)) { r.rejected = 1; return r; }
        if (fok && avail(side, px) < qty) { r.rejected = 1; return r; }
        int64_t notional = 0;
        int32_t filled = match(side, px, qty, notional, true);
        r.filled_qty = filled; r.fill_notional_ticks = notional;
        int32_t rem = qty - filled;
        if (rem > 0 && !ioc && !fok) {
            if ((int32_t)where.size() >= cap) { r.rejected = 1; return r; }
            ((side == kSideBid) ? bids : asks)[px].push_back({id, rem}); where[id] = {side, px};
            r.resting_qty = rem;
        }
        return r;
    }
    bool cancel(uint64_t id) {
        std::deque<ROrder>::iterator it; auto* q = find(id, it); if (!q) return false;
        auto loc = where[id]; q->erase(it); where.erase(id); erase_level_if_empty(loc.side, loc.px); return true;
    }
    bool modify(uint64_t id, int32_t nq) {
        if (nq <= 0) return cancel(id);
        std::deque<ROrder>::iterator it; auto* q = find(id, it); if (!q) return false;
        int32_t old = it->qty; it->qty = nq;
        if (nq > old) { ROrder o = *it; q->erase(it); q->push_back(o); }
        return true;
    }
    SweepResult sweep(uint8_t side, int32_t qty) {
        SweepResult s{0, 0, 0}; if (qty <= 0 || side > 1) return s;
        // count levels touched like the engine (each loop iteration over a level)
        int32_t rem = qty; int64_t notional = 0; int32_t levels = 0;
        while (rem > 0 && ((side == kSideBid) ? !asks.empty() : !bids.empty())) {
            ++levels;
            int32_t px = (side == kSideBid) ? asks.begin()->first : bids.rbegin()->first;
            int64_t lq = level_qty((side == kSideBid) ? asks.begin()->second : bids.rbegin()->second);
            int32_t take = (int32_t)std::min<int64_t>(rem, lq);
            int64_t n2 = 0; match(side, px, take, n2, true); notional += n2; rem -= take;
        }
        s.filled_qty = qty - rem; s.fill_notional_ticks = notional; s.levels_swept = levels; return s;
    }
};

static uint32_t engine_hash(uint64_t id, uint32_t mask) {
    const uint64_t h = id * 11400714819323198485ULL; return (uint32_t)((h ^ (h >> 29)) & mask);
}

static long g_fail = 0;
#define CHECK(cond, ...) do { if (!(cond)) { if (g_fail < 20) { std::printf("FAIL step %ld: ", step); std::printf(__VA_ARGS__); std::printf("\n"); } ++g_fail; } } while (0)

static void full_compare(L3OrderBook& E, RefBook& R, long step, std::mt19937_64& rng, const std::vector<uint64_t>& id_pool) {
    CHECK(E.best_bid() == R.best_bid(), "best_bid %d vs %d", E.best_bid(), R.best_bid());
    CHECK(E.best_ask() == R.best_ask(), "best_ask %d vs %d", E.best_ask(), R.best_ask());
    CHECK(E.live_orders() == (int32_t)R.where.size(), "live %d vs %zu", E.live_orders(), R.where.size());
    int64_t tb = 0, ta = 0; for (auto& [p, q] : R.bids) tb += R.level_qty(q); for (auto& [p, q] : R.asks) ta += R.level_qty(q);
    CHECK(E.total_bid_volume() == tb, "bidvol %lld vs %lld", (long long)E.total_bid_volume(), (long long)tb);
    CHECK(E.total_ask_volume() == ta, "askvol %lld vs %lld", (long long)E.total_ask_volume(), (long long)ta);
    const int D = 64; int32_t bt[D], at[D]; int64_t bq[D], aq[D]; int32_t nb = 0, na = 0;
    E.l2_snapshot(D, bt, bq, at, aq, &nb, &na);
    int i = 0; for (auto it = R.bids.rbegin(); it != R.bids.rend() && i < D; ++it, ++i) {
        CHECK(i < nb && bt[i] == it->first && bq[i] == R.level_qty(it->second), "bid L2 lvl %d", i); }
    CHECK(nb == std::min<int>(D, (int)R.bids.size()), "nb %d vs %zu", nb, R.bids.size());
    i = 0; for (auto it = R.asks.begin(); it != R.asks.end() && i < D; ++it, ++i) {
        CHECK(i < na && at[i] == it->first && aq[i] == R.level_qty(it->second), "ask L2 lvl %d", i); }
    CHECK(na == std::min<int>(D, (int)R.asks.size()), "na %d vs %zu", na, R.asks.size());
    // queue positions for a sample of ids
    for (int k = 0; k < 8 && !id_pool.empty(); ++k) {
        uint64_t id = id_pool[rng() % id_pool.size()];
        QueuePosition qp = E.queue_position(id);
        auto w = R.where.find(id);
        if (w == R.where.end()) { CHECK(!qp.found && !E.has_order(id), "ghost id %llu", (unsigned long long)id); continue; }
        auto& q = ((w->second.side == kSideBid) ? R.bids : R.asks).at(w->second.px);
        int64_t ahead = 0, behind = 0; bool seen = false; int32_t myq = 0;
        for (auto& o : q) { if (o.id == id) { seen = true; myq = o.qty; continue; } (seen ? behind : ahead) += o.qty; }
        CHECK(qp.found && qp.qty_ahead == ahead && qp.qty_behind == behind && qp.price_tick == w->second.px && E.order_qty(id) == myq,
              "queue pos id %llu ahead %lld/%lld behind %lld/%lld", (unsigned long long)id, (long long)qp.qty_ahead, (long long)ahead, (long long)qp.qty_behind, (long long)behind);
    }
}

static void run(const char* name, uint64_t seed, long steps, int32_t cap, int32_t lo_px, int32_t hi_px, bool collide) {
    std::mt19937_64 rng(seed);
    L3OrderBook E(cap); RefBook R(cap);
    // Build an id pool. If `collide`, choose ids that all hash into a handful of home slots.
    const uint32_t map_cap = [] (int32_t c) { uint32_t p = 1024; uint32_t v = (uint32_t)std::max<int32_t>(1024, c) * 2U; while (p < v) p <<= 1; return p; }(cap);
    std::vector<uint64_t> pool;
    if (collide) {
        uint64_t cand = 1;
        while (pool.size() < 6000) { uint32_t h = engine_hash(cand, map_cap - 1); if (h < 6 || h > map_cap - 4) pool.push_back(cand); ++cand; }
    } else {
        for (int k = 0; k < 20000; ++k) pool.push_back(rng() >> 1);
    }
    long adds = 0, rej = 0, fills = 0, cancels_ok = 0, mods = 0, sweeps = 0;
    for (long step = 0; step < steps; ++step) {
        int op = (int)(rng() % 100);
        uint64_t id = pool[rng() % pool.size()];
        if (op >= 45 && !R.where.empty() && rng() % 100 < 85) { auto it = R.where.begin(); std::advance(it, (long)(rng() % std::min<size_t>(R.where.size(), 64))); id = it->first; }
        uint8_t side = (uint8_t)(rng() & 1);
        const int32_t mid = (lo_px + hi_px) / 2, half = (hi_px - lo_px) / 2;
        int32_t px = (rng() % 8 == 0) ? (side == kSideBid ? mid + (int32_t)(rng() % (uint64_t)(half / 4 + 1)) : mid - (int32_t)(rng() % (uint64_t)(half / 4 + 1)))  // aggressive
                                     : (side == kSideBid ? mid - 1 - (int32_t)(rng() % (uint64_t)half) : mid + 1 + (int32_t)(rng() % (uint64_t)half));     // passive
        if (rng() % 50 == 0) px = (rng() & 1) ? -1 - (int32_t)(rng() % 3) : kMaxTicks + (int32_t)(rng() % 3); // out of range
        int32_t qty = 1 + (int32_t)(rng() % 60); if (rng() % 100 == 0) qty = -(int32_t)(rng() % 3);
        if (op < 62) {
            uint16_t fl = 0; int f = (int)(rng() % 10);
            if (f == 0) fl = kFlagPostOnly; else if (f == 1) fl = kFlagIOC; else if (f == 2) fl = kFlagFOK; else if (f == 3) fl = kFlagPostOnly | kFlagIOC;
            if (fl & (kFlagIOC | kFlagFOK)) { if (rng() % 3 == 0) id = 0; }
            AddResult a = E.add_limit(id, side, px, qty, 0, false, fl);
            AddResult b = R.add(id, side, px, qty, fl);
            CHECK(a.filled_qty == b.filled_qty && a.resting_qty == b.resting_qty && a.rejected == b.rejected && a.fill_notional_ticks == b.fill_notional_ticks,
                  "add id=%llu side=%d px=%d qty=%d fl=%d: E(f%d r%d rej%d n%lld) R(f%d r%d rej%d n%lld)", (unsigned long long)id, side, px, qty, fl,
                  a.filled_qty, a.resting_qty, a.rejected, (long long)a.fill_notional_ticks, b.filled_qty, b.resting_qty, b.rejected, (long long)b.fill_notional_ticks);
            ++adds; rej += a.rejected; fills += a.filled_qty > 0;
        } else if (op < 80) {
            bool a = E.cancel(id), b = R.cancel(id); CHECK(a == b, "cancel %llu %d vs %d", (unsigned long long)id, a, b); cancels_ok += a;
        } else if (op < 97) {
            int32_t nq = (int32_t)(rng() % 80) - 5;
            bool a = E.modify_qty(id, nq, 0), b = R.modify(id, nq); CHECK(a == b, "modify %llu", (unsigned long long)id); mods += a;
        } else {
            int32_t q = (int32_t)(rng() % 120) - 2;
            SweepResult a = E.market_sweep(side, q), b = R.sweep(side, q);
            CHECK(a.filled_qty == b.filled_qty && a.fill_notional_ticks == b.fill_notional_ticks && a.levels_swept == b.levels_swept,
                  "sweep side=%d q=%d E(%d,%lld,%d) R(%d,%lld,%d)", side, q, a.filled_qty, (long long)a.fill_notional_ticks, a.levels_swept, b.filled_qty, (long long)b.fill_notional_ticks, b.levels_swept);
            ++sweeps;
        }
        if (step % 97 == 0 || steps < 5000) full_compare(E, R, step, rng, pool);
        if (rng() % 20000 == 0) { E.reset(); R = RefBook(cap); }
    }
    long step = steps; full_compare(E, R, step, rng, pool);
    std::printf("[%s] steps=%ld adds=%ld rejected=%ld fills=%ld cancels_ok=%ld mods_ok=%ld sweeps=%ld live_end=%d  failures_so_far=%ld\n",
                name, steps, adds, rej, fills, cancels_ok, mods, sweeps, E.live_orders(), g_fail);
}

int main() {
    run("narrow-band dense crossing", 1, 400000, 2048, 4990, 5010, false);
    run("wide range 0..16383 (bitset word/group boundaries)", 2, 400000, 4096, 0, kMaxTicks - 1, false);
    run("hash-collision ids, tiny arena (exhaustion)", 3, 400000, 1024, 4000, 6000, true);
    run("hash-collision ids, mid band", 4, 400000, 1024, 4950, 5050, true);
    std::printf("TOTAL FAILURES: %ld\n", g_fail);
    return g_fail ? 1 : 0;
}
