# POLYSURFACE Career & Recruiting Kit (Tanush Shah)

- **GitHub Repo:** `https://github.com/tswaterloo/polysurface` *(set Visibility → Public on GitHub to enable GitHub Pages at `https://tswaterloo.github.io/polysurface/`)*
- All metrics below are verified verbatim from [`artifacts/latest_results.json`](../artifacts/latest_results.json) (`make all`) and `./build/polysurface_bench` (`make bench`).

---

## 0. Low-GPA Resume Header & Outreach Playbook (Critical!)

1. **Education Line Format (Omit GPA if `< 3.5`):**
   `University of Waterloo — B.ASc. Electrical Engineering (Co-op), Class of 2029`
   `US Citizen | SAT: 1580 (800 Math) | 5th of 86 — Waterloo Quant Trading Competition`
2. **Lead Experience Above Projects:**
   `StageRail — Systematic Trader ($100K Live Capital)` (summarize strategy risk management, Sharpe/drawdown discipline, live execution).
3. **Rule on Framing Metrics:** Always separate **Live Mainnet Market Validation** (real Deribit `958` options, real Kalshi `KXBTCD`/`KXBTC` order books, real `721h` Deribit/Polymarket hourly tape) from our **60-Day Controlled Regime-Switching Ablation** (`+$135.0k`, `6.79` Sharpe vs `-5.89` Flat-BS, `-3.24` Uncapped Arb, `-33.31` Naive MM). Never imply synthetic ablation PnL is live capital PnL!
4. **Continuous Real-Tape Edge:** Run `make record-live INTERVAL=300` over any CPI/FOMC week to append live basis & polytope snapshots to `artifacts/live_tape.jsonl`, then mention your live empirical spread/fee findings on interviews.

---

## 1. Tailored Resume Bullets (Pick Variant Matching Target Firm)

### Variant A — Options & Volatility Market Making
*(Optiver, Jane Street, SIG, IMC, Akuna, Five Rings)*

**Polysurface — Live Deribit SVI-BL Surface, Polytope Arb & C++20 L3 Market Maker** | *C++20, Python, REST APIs, JS*
- Calibrated a 5-expiry arbitrage-free SVI surface (`min g(k) >= 0.179`) across **958 live Deribit BTC options** (`$64,912` spot) vs live **Kalshi `KXBTCD`/`KXBTC`** books net of quadratic taker fees; isolated `+214 bps` digital skew corrections (`50.24%` BL vs `48.09%` flat-BS inside `50–51¢` live Nov 20 `$65k` spread) and achieved `r = 0.959` barrier correlation across `721h` live Deribit/Polymarket tape.
- Engineered an intrusive C++20 L3 Order Book (`32B` `OrderNode`, 2-level 64-bit `clz/ctz` bitsets, Knuth backward-shift hashing) replaying **34.5–35.9M msgs/sec** (`5.3 ns` cancel p50) and powering a Glosten-Milgrom Bayesian + VPIN + `4π(1-π)` binary-skew market maker (`268` toxic cancels/session, `68` vs `160` max `|inv|`).
- Implemented Pairwise/Away-Step Frank-Wolfe KL Bregman projection (**`20.2x` faster than SLSQP**, `1.2e-14` parity) validating live Kalshi 25-leg BTC polytope coherence (`124 µs`) and outperforming naive flat-BS (`-5.89` Sharpe) and uncapped arb (`-3.24` Sharpe) in a 60d causal ablation (`6.79` combined Sharpe).

### Variant B — Low-Latency C++ / Quantitative Trading
*(HRT, Citadel Securities, Jump Trading, DRW, Tower Research)*

**Polysurface — Zero-Allocation C++20 Intrusive L3 LOB, Frank-Wolfe Polytope & Microstructure Engine** | *C++20, arm64, Python ctypes*
- Built a cache-aligned C++20 intrusive L3 order book (`32B` nodes, 2-level `uint64_t` `countl_zero/countr_zero` occupancy bitsets, zero-tombstone Fibonacci open-addressing map with Knuth R backward-shift deletion, CME size-increase priority loss) achieving **`34.5–35.9M msgs/sec`** (`27.8–29.0 ns/msg`, `5.25 ns` cancel, `2.62 ns` modify) over 5M events on Apple M1.
- Implemented C++20 Pairwise/Away-Step Frank-Wolfe KL Bregman & Separating-Hyperplane arbitrage (`20.2x` faster than `SciPy SLSQP`, `1.2e-14` parity, gap `1.7e-7` vs `6.9e-3` standard FW), an L2 legging-risk sizer, and a `15.4 µs` 200-strike SVI Breeden-Litzenberger evaluator.
- Validated across `958` live Deribit options, live Kalshi/Polymarket L2 books, `721h` real BTC-PERP/Polymarket tape, and `17/17` invariant tests confirming `0.0` bit-for-bit look-ahead leakage under `5x` future corruption (`6.79` vs `-5.89/-3.24/-33.31` naive ablation Sharpes).

### Variant C — Crypto, Event & Cross-Asset Prop Desks
*(Wintermute, Cumberland, Kalshi, Flow Traders, Brevan Howard)*

**Polysurface — Cross-Venue Deribit SVI-BL × Kalshi/Polymarket Polytope Arb & L3 MM** | *C++20, Python, REST APIs, HTML5*
- Built a live Deribit/Kalshi/Polymarket REST pipeline & tape recorder (`958` live BTC options, `KXBTCD`/`KXBTC` L2 books, `721h` `BTC-PERP` × Polymarket histories); proved flat ATM vol underprices live Polymarket `$45k` Dec 31 dip barriers by `630 bps` (`1.0¢` vs `7.3¢`) while skewed downside wing vol achieves `r = 0.850–0.959` (`305–343 bps` MAE).
- Projected live **Kalshi `26NOV2017` 25-contract range/threshold BTC polytopes** in `124 µs` via C++20 Frank-Wolfe (`5.9e-10` L2 violation inside quadratic fees), flagged `1.003` bid-sum excess on Polymarket Dec FOMC (`31.5 µs`), and proved naive 6h mean-reversion fading loses `-$365.50/$1k` (`29.4%` hits) on real tape due to Glosten-Milgrom drift toxicity.
- Shipped a `35M msg/s` C++20 L3 LOB + GM/VPIN market maker, `17/17` invariant tests, and a zero-CDN 5-tab interactive HTML5 cockpit featuring live SVI/Frank-Wolfe calculators and an 8-round Event/Vol MM Seat simulator.

---

## 2. High-Conversion Cold Emails (<110 Words Each)

*(Pairs both `Polysurface` and `Nodex` + Waterloo EE '29 + `1580 SAT` + `5th/86` UW Quant Comp + `$100K` StageRail live book!)*

### Email 1 — Options & Market Making Desks (Optiver, SIG, Jane Street, Five Rings, IMC)
**Subject:** Waterloo EE '29 (5th/86 UW Quant Comp, $100K live book) — 35M msg/s C++20 LOB + Live Deribit×Kalshi SVI-BL

Hi [First Name],

I'm a sophomore Electrical Engineering student at Waterloo (US citizen, 1580 SAT, 5th/86 in UW's Quant Trading Tournament, managing $100K live systematic capital at StageRail) targeting Summer 2027 trading internships.

Because GPA screens filter before interviews, I built two C++20/Python engines: **Polysurface** (a `35M msg/s` `32B` intrusive L3 LOB, arbitrage-free SVI Breeden-Litzenberger pricing validated on **958 live Deribit BTC options vs live Kalshi `KXBTCD`/Polymarket books**, `20.2x`-faster Frank-Wolfe polytope arb, and a Glosten-Milgrom + VPIN MM) and **Nodex** (`29 µs` C++20 dual-simplex power & Bellman storage engine).

Live 5-tab interactive browser cockpit & GitHub below — would appreciate 10 minutes for Summer '27 Trading.

Best,
Tanush Shah | Waterloo EE '29

---

### Email 2 — Low-Latency C++ / Quant Trading (HRT, Citadel Securities, Jump, DRW)
**Subject:** Waterloo '29 ($100K systematic trader) — 35.9M msg/s 32B L3 LOB + Frank-Wolfe Bregman Engine

Hi [First Name],

I'm a 2nd-year EE at Waterloo (US citizen, 800 SAT Math, 5th/86 UW Quant Comp, trading a $100K systematic book at StageRail) applying for Summer 2027 quant trading roles.

I built **Polysurface** in C++20/Python: a cache-aligned `32B` intrusive L3 order book (`35.9M msgs/sec`, `5.2 ns` cancel via `clz/ctz` bitsets & Knuth backward-shift hashing), Pairwise Frank-Wolfe KL Bregman projection (`20.2x` vs SLSQP, `1.2e-14` parity), and SVI Breeden-Litzenberger + Glosten-Milgrom MM validated on live Deribit/Kalshi/Polymarket L2 books (`17/17` invariant & zero-leakage tests).

Would value a quick look at my GitHub / live interactive cockpit for Summer '27 Trading.

Best,
Tanush Shah

---

### Email 3 — Crypto, Event & Cross-Asset Desks (Wintermute, Cumberland, Kalshi, Flow Traders)
**Subject:** Waterloo EE '29 ($100K live book) — Live Deribit SVI-BL × Kalshi/Polymarket Polytope & L3 MM

Hi [First Name],

I'm a 2nd-year Waterloo EE student (US citizen, 5th/86 UW Quant Comp, managing $100K live systematic capital) targeting Summer 2027 crypto/event trading seats.

I built **Polysurface** in C++20/Python: calibrating arbitrage-free SVI across `958` live Deribit BTC options against live **Kalshi `KXBTCD`/`KXBTC`** books (`+214 bps` digital skew correction matching live `Nov 20 $65k` `50–51¢` spreads), solving live 25-leg BTC polytopes in `124 µs` via C++20 Frank-Wolfe, and measuring `r = 0.959` barrier correlation & Glosten-Milgrom drift toxicity across `721h` of real Polymarket/Deribit tape.

Attached resume + live interactive cockpit — would love 10 minutes to connect.

Best,
Tanush Shah
