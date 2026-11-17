# POLYSURFACE Career & Recruiting Kit (Tanush Shah)

All metrics below are verified verbatim from [`artifacts/latest_results.json`](../artifacts/latest_results.json) (`make all`) and `./build/polysurface_bench` (`make bench`).

---

## 1. Tailored Resume Bullets (Pick Variant Matching Target Firm)

### Variant A — Options & Volatility Market Making
*(Optiver, Jane Street, SIG, IMC, Akuna, Five Rings)*

**Polysurface — Arbitrage-Free SVI Event Surface, Polytope Arb & C++20 L3 Market Maker** | *C++20, Python, SciPy, JS*
- Calibrated a joint 3-expiry SVI volatility surface enforcing Durrleman butterfly positivity (`min g(k) = 0.277`), Roger Lee wing bounds, and calendar monotonicity; extracted closed-form Breeden-Litzenberger digital skew corrections (`200–720 bps`), Esscher P-vs-Q tilts, and static call-spread hedges earning **`+$85.3k` (`4.93` Sharpe, `+2.48` skew)** across 60 causal OOS days vs **`-$105.6k` (`-5.89` Sharpe)** for flat Black-Scholes.
- Engineered an intrusive C++20 L3 Order Book (`32B` `OrderNode`, 2-level 64-bit `clz/ctz` bitsets, Knuth backward-shift hashing) replaying **25.4M msgs/sec** (`39.4 ns/msg`, `7.8 ns` cancel) and driving a Glosten-Milgrom Bayesian + VPIN + `4π(1-π)` binary-skew market maker (`+$20.6k` vs `-$90.9k` naive mid; `268` toxic cancels/session).
- Solved KL Bregman & Separating-Hyperplane arbitrage over a 24-contract × 32-state `BTC × FOMC` marginal polytope via C++20 Pairwise/Away-Step Frank-Wolfe (**`19.4x` faster than SLSQP**, `1.2e-14` KL parity), locking **`+48.3 bps`** worst-case state floor and sizing L2 bundles (`+$28.9k`, `2.49` Sharpe vs `-$261.7k` uncapped).

### Variant B — Low-Latency C++ / Quantitative Trading
*(HRT, Citadel Securities, Jump Trading, DRW, Tower Research)*

**Polysurface — Zero-Allocation C++20 Intrusive L3 LOB, Frank-Wolfe Polytope & Microstructure Engine** | *C++20, arm64, Python ctypes*
- Built a cache-aligned C++20 intrusive L3 order book (`32B` nodes, 2-level `uint64_t` `countl_zero/countr_zero` occupancy bitsets, zero-tombstone Fibonacci open-addressing map with Knuth R backward-shift deletion, CME size-increase priority loss) achieving **`25.4M msgs/sec`** (`13.0 ns` add p50, `7.8 ns` cancel p50, `5.2 ns` modify p50) over 5M events on Apple M1.
- Implemented C++20 Pairwise/Away-Step Frank-Wolfe Bregman projection (`19.4x` faster than `SciPy SLSQP`, `1.2e-14` parity, gap `1.7e-7` vs `6.9e-3` standard FW) plus an L2 depth-walk & partial-fill legging risk optimizer and `18.6 µs` 200-strike SVI Breeden-Litzenberger evaluator.
- Validated a 3-sleeve cross-market desk (`+$134.8k` OOS PnL, **`6.78` Sharpe**, `78.3%` win rate, `+2.03` skew) against 4 naive baselines across 60 causal walk-forward days with `15/15` invariant tests confirming `0.0` bit-for-bit look-ahead leakage under `5x` future corruption.

### Variant C — Crypto, Event & Cross-Asset Prop Desks
*(Wintermute, Cumberland, Kalshi, Flow Traders, Brevan Howard)*

**Polysurface — Cross-Market Deribit SVI-BL Surface, Polymarket/Kalshi Polytope Arb & L3 MM** | *C++20, Python, REST APIs, HTML5*
- Built an end-to-end cross-venue pricing & market-making engine linking live Deribit BTC option smiles to Polymarket/Kalshi binary books; isolated `186–279 bps` retail skew/lottery dislocations via Durrleman-certified SVI Breeden-Litzenberger pricing net of 35 bps oracle haircut, carry, and 4h settlement basis risk (`+$85.3k`, `4.93` Sharpe).
- Detected multi-leg Fréchet-Hoeffding & partition arbitrage across a 24×32 `BTC × FOMC` lattice via C++20 Away-Step Frank-Wolfe (`+48.3 bps` floor across all 32 states; `2,153`-lot L2 optimal size vs `-$261.7k` uncapped blowup) and ran a live-LOB Glosten-Milgrom + VPIN market maker (`268` toxic cancels/session, `+$20.6k` vs `-$90.9k` naive).
- Shipped a live Deribit/Polymarket/Kalshi public REST connector, `15/15` invariant tests, and a zero-CDN 5-tab interactive HTML5 cockpit featuring a live Frank-Wolfe polytope visualizer and 8-round Event/Vol MM Seat simulator.

---

## 2. High-Conversion Cold Emails (<110 Words Each)

*(Pairs both `Nodex` and `Polysurface` + your Waterloo EE '29 profile, `5th/86` UW Quant Comp, and `$100K` StageRail live systematic book!)*

### Email 1 — Options & Market Making Desks (Optiver, SIG, Jane Street, Five Rings, IMC)
**Subject:** Waterloo EE '29 (5th/86 UW Quant Comp, $100K live book) — 25M msg/s C++20 LOB + SVI-BL Engine

Hi [First Name],

I'm a 2nd-year Electrical Engineering student at Waterloo (US citizen, 1580 SAT, 5th/86 in UW's Quant Trading Tournament, managing $100K live systematic capital at StageRail) targeting Summer 2027 trading internships.

Because GPA screens filter before interviews, I built two C++20/Python trading systems: **Polysurface** (25.4M msg/s intrusive L3 LOB, arbitrage-free SVI Breeden-Litzenberger digital pricing, 19.4x-faster Frank-Wolfe polytope arb, and a Glosten-Milgrom + VPIN market maker achieving 6.78 OOS Sharpe) and **Nodex** (29µs C++20 dual-simplex nodal power & Bellman storage engine).

Live 5-tab browser simulators & GitHub below — would appreciate 10 minutes for Summer '27 Trading.

Best,
Tanush Shah | Waterloo EE '29

---

### Email 2 — Low-Latency C++ / Quant Trading (HRT, Citadel Securities, Jump, DRW)
**Subject:** Waterloo '29 ($100K systematic trader) — 25.4M msg/s 32B L3 LOB + Frank-Wolfe Bregman Engine

Hi [First Name],

I'm a sophomore EE at Waterloo (US citizen, 800 SAT Math, 5th/86 UW Quant Comp, trading a $100K systematic book at StageRail) applying for Summer 2027 quant trading roles.

I recently built **Polysurface** in C++20/Python: a cache-aligned 32B intrusive L3 order book (`25.4M msgs/sec`, `7.8 ns` cancel via `clz/ctz` bitsets & Knuth backward-shift hashing), Pairwise Frank-Wolfe KL Bregman projection (`19.4x` vs SLSQP, `1e-14` parity), and SVI Breeden-Litzenberger + Glosten-Milgrom VPIN MM (`+$135k`, `6.78` zero-leakage OOS Sharpe across 60 days).

Would value a quick look at the repo / live interactive cockpit for Summer '27 Trading.

Best,
Tanush Shah

---

### Email 3 — Crypto, Event & Cross-Asset Desks (Wintermute, Cumberland, Kalshi, Flow Traders)
**Subject:** Waterloo EE '29 ($100K live book) — Deribit SVI-BL × Polymarket/Kalshi Polytope Arb & L3 MM

Hi [First Name],

I'm a 2nd-year Waterloo EE student (US citizen, 5th/86 UW Quant Comp, managing $100K live systematic capital) targeting Summer 2027 crypto/event trading seats.

I built **Polysurface** in C++20/Python: pricing prediction-market binaries from Deribit SVI Breeden-Litzenberger densities (`4.93` Sharpe vs `-5.89` flat-BS), solving 24×32 `BTC × FOMC` marginal polytope arbitrage via Away-Step Frank-Wolfe + L2 legging sizing (`19.4x` vs SLSQP), and running a `25.4M msg/s` C++20 L3 Glosten-Milgrom + VPIN market maker (`6.78` combined OOS Sharpe).

Attached my resume + live browser cockpit — would love 10 minutes to connect.

Best,
Tanush Shah
