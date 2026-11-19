// Audit of what run_lob_benchmark() actually replays (stream generation copied verbatim from
// cpp/src/lob_engine.cpp lines 905-971), with outcome counters. Review harness only.
#include "polysurface/lob.hpp"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <vector>
using namespace polysurface;

static inline uint64_t rotl64(uint64_t x, int k) { return (x << k) | (x >> (64 - k)); }
struct Xo { uint64_t s[4];
  explicit Xo(uint64_t seed) { uint64_t z = seed + 0x9e3779b97f4a7c15ULL; for (int i = 0; i < 4; ++i) { z += 0x9e3779b97f4a7c15ULL; uint64_t x = z; x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL; x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL; s[i] = x ^ (x >> 31);} }
  uint64_t next() { const uint64_t r = rotl64(s[0] + s[3], 23) + s[0]; const uint64_t t = s[1] << 17; s[2] ^= s[0]; s[3] ^= s[1]; s[1] ^= s[2]; s[0] ^= s[3]; s[2] ^= t; s[3] = rotl64(s[3], 45); return r; }
  int32_t uniform_int(int32_t lo, int32_t hi) { return lo + (int32_t)(next() % (uint64_t)(hi - lo + 1)); } };

int main(int argc, char** argv) {
  const int64_t N = 5000000; const uint64_t seed = argc > 1 ? strtoull(argv[1], 0, 10) : 20261117ULL;
  L3OrderBook book(32768); Xo rng(seed);
  std::vector<L3Event> stream(N); std::vector<uint64_t> active; active.reserve(16384);
  uint64_t next_id = 100000ULL;
  for (int i = 0; i < 2500; ++i) { uint8_t side = i & 1; int32_t off = 2 + (int32_t)(rng.next() % 45ULL); int32_t tick = side == kSideBid ? 5000 - off : 5000 + off; int32_t q = rng.uniform_int(5, 80); uint64_t oid = next_id++; book.add_limit(oid, side, tick, q, i, false, 0); active.push_back(oid); }
  for (int i = 0; i < 50000; ++i) { uint64_t oid = 900000000ULL + i; book.add_limit(oid, i & 1, (i & 1) ? 5020 : 4980, 10, 0, false, 0); book.cancel(oid); }
  int32_t sim_mid = 5000;
  for (int64_t k = 0; k < N; ++k) {
    const uint64_t r = rng.next(); const int32_t r100 = (int32_t)(r % 100ULL); L3Event ev{};
    if ((r100 < 34 || active.size() > 12000) && active.size() > 600) { size_t pos = (r >> 8) % active.size(); ev.type = 1; ev.order_id = active[pos]; active[pos] = active.back(); active.pop_back(); }
    else if (r100 < 41 && !active.empty()) { size_t pos = (r >> 8) % active.size(); ev.type = 2; ev.order_id = active[pos]; ev.qty = (int16_t)(5 + (int32_t)((r >> 20) % 90ULL)); }
    else if (r100 < 45) { ev.type = 3; ev.side = (r >> 16) & 1ULL; ev.qty = (int16_t)(5 + (int32_t)((r >> 24) % 45ULL)); sim_mid += ev.side == kSideBid ? 1 : -1; sim_mid = std::clamp(sim_mid, 1200, 8800); }
    else { ev.type = 0; ev.order_id = next_id++; ev.side = (r >> 12) & 1ULL; bool cross = ((r >> 15) & 15ULL) == 0ULL; int32_t dist = 1 + (int32_t)((r >> 19) % 24ULL);
      ev.price_tick = ev.side == kSideBid ? (cross ? sim_mid + 3 : sim_mid - dist) : (cross ? sim_mid - 3 : sim_mid + dist); ev.price_tick = std::clamp(ev.price_tick, 100, 9900);
      ev.qty = (int16_t)(5 + (int32_t)((r >> 27) % 60ULL)); if (!cross) active.push_back(ev.order_id); }
    stream[k] = ev;
  }
  long n[4] = {}, add_rest = 0, add_fill = 0, add_rej = 0, add_partial = 0, can_ok = 0, can_miss = 0, mod_ok = 0, mod_miss = 0, mod_up = 0, sweep_empty = 0, sweep_fill = 0;
  int32_t live_min = 1 << 30, live_max = 0; int64_t live_sum = 0; int32_t lvl_max = 0; long samples = 0;
  for (int64_t k = 0; k < N; ++k) { const L3Event& ev = stream[k]; ++n[ev.type];
    switch (ev.type) {
      case 0: { int32_t before = book.best_ask(); (void)before; AddResult a = book.add_limit(ev.order_id, ev.side, ev.price_tick, ev.qty, (uint32_t)k, false, 0);
        if (a.rejected) ++add_rej; else if (a.filled_qty > 0 && a.resting_qty > 0) ++add_partial; else if (a.filled_qty > 0) ++add_fill; else ++add_rest; break; }
      case 1: if (book.cancel(ev.order_id)) ++can_ok; else ++can_miss; break;
      case 2: { int32_t old = book.order_qty(ev.order_id); if (book.modify_qty(ev.order_id, ev.qty, (uint32_t)k)) { ++mod_ok; if (ev.qty > old) ++mod_up; } else ++mod_miss; break; }
      case 3: { SweepResult s = book.market_sweep(ev.side, ev.qty); if (s.filled_qty) ++sweep_fill; else ++sweep_empty; break; }
    }
    if ((k & 1023) == 0) { int32_t lv = book.live_orders(); live_min = std::min(live_min, lv); live_max = std::max(live_max, lv); live_sum += lv; ++samples;
      int32_t bt[256], at[256]; int64_t bq[256], aq[256]; int32_t nb, na; book.l2_snapshot(256, bt, bq, at, aq, &nb, &na); lvl_max = std::max(lvl_max, nb + na); }
  }
  std::printf("seed %llu  N=%lld\n", (unsigned long long)seed, (long long)N);
  std::printf("event mix: add %.1f%%  cancel %.1f%%  modify %.1f%%  sweep %.1f%%\n", 100.0*n[0]/N, 100.0*n[1]/N, 100.0*n[2]/N, 100.0*n[3]/N);
  std::printf("adds: rest %ld, full-fill %ld, partial %ld, REJECTED %ld (%.1f%% of adds)\n", add_rest, add_fill, add_partial, add_rej, 100.0*add_rej/n[0]);
  std::printf("cancels: ok %ld, MISS (id not in book) %ld (%.1f%%)\n", can_ok, can_miss, 100.0*can_miss/n[1]);
  std::printf("modifies: ok %ld (of which increases %ld), MISS %ld (%.1f%%)\n", mod_ok, mod_up, mod_miss, 100.0*mod_miss/n[2]);
  std::printf("sweeps: filled %ld, empty-side %ld\n", sweep_fill, sweep_empty);
  std::printf("live orders: min %d  max %d  mean %.0f ; max occupied price levels (both sides, depth<=256) %d\n", live_min, live_max, (double)live_sum/samples, lvl_max);
  std::printf("pool+map+levels footprint: pool %zu KB, id_map %zu KB, levels %zu KB\n", (size_t)32768*32/1024, (size_t)65536*16/1024, (size_t)2*16384*32/1024);
  return 0;
}
