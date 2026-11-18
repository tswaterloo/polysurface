# POLYSURFACE Career & Recruiting Kit (Tanush Shah)

- **GitHub Repo:** `https://github.com/tswaterloo/polysurface` *(currently `PRIVATE`; set Visibility → Public on GitHub to enable GitHub Pages at `https://tswaterloo.github.io/polysurface/`)*
- All metrics below are verified verbatim from [`artifacts/latest_results.json`](../artifacts/latest_results.json) (`make all`), [`tests/`](../tests) (`22/22 OK`), and `./build/polysurface_bench` (`make bench`).

---

## 0. Low-GPA 1-Page Resume Hierarchy & Playbook

1. **Education Line (Omit GPA `< 3.5`):**
   `University of Waterloo — B.ASc. Electrical Engineering (Co-op), Class of 2029`
   `US Citizen | SAT: 1580 (800 Math) | 5th of 86 — Waterloo Quant Trading Competition`
2. **Experience First (`StageRail`), Projects Second (`Polysurface` + `Nodex`):**
   Never bury your `$100K` live trading seat under coursework. Put `StageRail — Systematic Trader ($100K Live Capital)` directly under Education, followed by **Projects (`Polysurface`, `Nodex`)**.
3. **Live Discovery vs. Controlled Ablation Discipline:**
   Never describe the 60-day regime ablation (`+$62.1k`, `4.63` Sharpe) as live realized capital P&L. Instead, lead every resume bullet and cold email with your **real mainnet live market findings** (`958` live Deribit options, Kalshi `KXBTCD`/`KXBTC` books, `7` live Polymarket one-touch barriers, `721h` BTC-PERP tape) — especially how you **disproved** a `+270 bps` phantom arb! Quant interviewers *love* candidates who hunt false positives in their own models.
4. **Live CPI/FOMC Tape Recorder:** Run `make record-live INTERVAL=300` over macro releases to log multi-day cross-venue spread & skew dynamics to `artifacts/live_tape.jsonl`.

---

## 1A. 1-Page LaTeX / Jake's Resume Master Block *(Tight 2-Line Bullets, <=30 Words Each)*

Drop this 3-bullet block verbatim into a standard 1-page quant resume template (follows **Bullet 1: Live Pricing Physics $\to$ Bullet 2: Exotics/Microstructure Risk $\to$ Bullet 3: C++20 Systems & Speed**):

> **Polysurface — Cross-Venue Options Vol, Exotics & C++20 L3 Engine** | *C++20, arm64, Python, REST*
> - Audited **958 live Deribit BTC options vs. Kalshi/Polymarket** books; disproved `+270 bps` phantom arbs using a `3.16x` 15Z variance clock, Jensen correction, and inverse call spreads (`0` locked arbs).
> - Calibrated an **SLV barrier surface** ($\lambda=0.613$, `267 bps` LOOCV RMSE) across 7 live Polymarket dip contracts, quantified discrete Pin Gamma risk, and modeled Kalshi's `$1.40` tail overround (`-82%` taker EV).
> - Engineered a `32B` intrusive **C++20 L3 LOB** (`IOC`/`FOK`, `clz/ctz` bitsets, Knuth R hashing: **`44.8M msg/s`**, `5.2 ns` cancel) and stack **Frank-Wolfe solver** (**`19.9x`** vs `SLSQP`; `22/22` tests, `4.63` OOS ablation Sharpe).

---

## 1B. Tailored Desk Variants (For CVs With More Vertical Space)

### Variant A — Options, Exotics & Volatility Market Making
*(Optiver, Jane Street, SIG, IMC, Akuna, Five Rings)*

**Polysurface — Cross-Venue Deribit SVI-BL, SLV Barrier Surface & C++20 L3 Market Maker** | *C++20, Python, REST APIs, JS*
- Audited live **958 Deribit BTC options (`$64,912` spot) vs Kalshi `KXBTCD`/`KXBTC`** books net of quadratic taker fees; proved naive calendar blending creates a **`+270 bps` phantom arb** on Nov 18 `$64.5k` (`-3.5 bps` true after removing `+274 bps` Jensen bias via a `3.16x` `15:00 UTC` empirical variance clock & executable `[64k,65k]` Deribit inverse call spreads).
- Calibrated a **Stochastic-Local-Volatility (SLV) Vanna-Volga mixture ($\hat{\lambda}=0.613$)** + Broadie-Glasserman-Kou 1m shift across 7 live Polymarket one-touch barriers, cutting LOOCV RMSE from **`660` to `267 bps`**, and verified `88.1%` delta hedging / discrete pin-corridor Greeks (`25DEC26`).
- Engineered an intrusive `32B` C++20 L3 Order Book (`IOC`/`FOK`, **`44.0–44.8M msgs/sec`**, `5.2 ns` cancel, single-probe Knuth R) and stack-allocated Pairwise Frank-Wolfe polytope solver (**`19.9x` faster than SLSQP**), demonstrating why Glosten-Milgrom + VPIN beats Avellaneda-Stoikov under informed drift (`22/22` tests, `4.63` Sharpe 60d causal ablation).

### Variant B — Low-Latency C++ & Quantitative Trading
*(HRT, Citadel Securities, Jump Trading, DRW, Tower Research)*

**Polysurface — Zero-Allocation C++20 Intrusive L3 LOB, Frank-Wolfe Polytope & Microstructure Engine** | *C++20, arm64, Python ctypes*
- Built a cache-aligned C++20 intrusive L3 order book (`32B` nodes, 2-level `uint64_t` `countl_zero/countr_zero` bitsets, `PostOnly`/`IOC`/`FOK`, single-probe Fibonacci open-addressing with Knuth backward-shift deletion, CME size-increase priority loss) achieving **`44.0–44.8M msgs/sec`** (`22.3–22.8 ns/msg`, `5.2 ns` cancel, `2.6 ns` modify) on Apple M1 with Release LTO.
- Implemented zero-`malloc` column-major Pairwise Frank-Wolfe KL Bregman projection (**`19.9x` faster than `SciPy SLSQP`**, `379.8 µs`, `<1e-14` parity, `11.4 µs` 200-strike SVI Breeden-Litzenberger evaluator), solving a live 25-leg Kalshi BTC polytope in `89 µs` and a `7×17` Polymarket stopping-time polytope in `52 µs`.
- Verified `0.0` bit-for-bit look-ahead leakage under `5x` future corruption across 60 causal OOS days (`4.63` combined vs `-4.33/-3.24/-39.26` naive Sharpes) and `22/22` invariance/live-mainnet tests.

### Variant C — Crypto, Event & Cross-Asset Prop Desks
*(Wintermute, Cumberland, Kalshi, Flow Traders, Brevan Howard)*

**Polysurface — Deribit SVI-BL × Kalshi/Polymarket Exotics, Overround & L3 Microstructure Engine** | *C++20, Python, REST APIs, HTML5*
- Built a live Deribit/Kalshi/Polymarket REST analyzer & tape recorder (`958` options, `50`-bracket `KXBTC`, `7` one-touch barriers, `721h` `BTC-PERP` tape); decomposed `KXBTC-26NOV2017`'s `$1.40` ask overround into `16` core brackets (`$0.58/$0.95`) vs `34` `$0.01` wings (**`-81.9%` retail EV** vs `+$0.307` passive NO maker edge).
- Eliminated `+274 bps` Jensen phantom arbs via empirical `24h` UTC variance-time (`3.16x` 15:00 UTC peak) and live Deribit inverse call spreads (`0` locked arbs), calibrated SLV ($\hat{\lambda}=0.613$) across Polymarket one-touch curves (`267 bps` LOOCV), and measured `-$365.50/$1k` naive `6h` fade toxicity.
- Shipped a `~45M msg/s` C++20 `IOC`/`FOK` L3 LOB + Glosten-Milgrom MM, Event-Vol Pin Gamma / Skew-Vanna stress suite, `22/22` unit tests, and zero-CDN 5-tab interactive cockpit + 8-dilemma Prop Desk Simulator.

---

## 2. High-Conversion Cold Emails (<110 Words Each)

### Email 1 — Options / Volatility Market Making (Optiver, SIG, Jane Street, Five Rings, IMC)
**Subject:** Waterloo EE '29 (5th/86 UW Quant Comp, $100K live book) — 45M msg/s LOB + Live Deribit×Kalshi/PM SVI & SLV

Hi [First Name],

I'm a 2nd-year Electrical Engineering student at Waterloo (US citizen, 1580 SAT, 5th/86 in UW's Quant Trading Tournament, managing $100K live systematic capital at StageRail) applying for Summer 2027 trading internships.

I built **Polysurface** in C++20/Python: a **`45M msg/s`** `32B` intrusive L3 LOB, `20x`-faster Frank-Wolfe polytope solver, and live cross-venue engine (**958 Deribit BTC options vs Kalshi/Polymarket**). Instead of chasing fake scanner edges, it isolates a **`+274 bps` Jensen/variance-clock phantom arb** on Kalshi strikes, calibrates an SLV barrier mix ($\lambda=0.613$, `267 bps` LOOCV RMSE), and models discrete pin/vanna risk.

Repo + live interactive 5-tab cockpit linked below — would love 10 minutes for Summer '27 Trading.

Best,
Tanush Shah | Waterloo EE '29

---

### Email 2 — Low-Latency C++ / Quant Trading (HRT, Citadel Securities, Jump, DRW)
**Subject:** Waterloo '29 ($100K systematic trader) — 44.8M msg/s 32B C++20 L3 LOB + Frank-Wolfe Engine

Hi [First Name],

I'm a sophomore EE at Waterloo (US citizen, 800 SAT Math, 5th/86 UW Quant Comp, trading a $100K systematic book at StageRail) targeting Summer 2027 quant trading roles.

I built **Polysurface** in C++20/Python: a cache-aligned `32B` intrusive L3 order book (**`44.8M msgs/sec`**, `5.2 ns` cancel via `clz/ctz` bitsets & single-probe Knuth R hashing, `IOC`/`FOK`), zero-`malloc` Pairwise Frank-Wolfe KL Bregman projection (**`19.9x` vs SciPy SLSQP** in `380 µs`, `<1e-14` parity), and SVI + Glosten-Milgrom MM proven on live Deribit/Kalshi/Polymarket depth (`22/22` invariant & zero-leakage tests).

Would value a quick look at my GitHub / interactive simulator for Summer '27 Trading.

Best,
Tanush Shah

---

### Email 3 — Crypto, Event & Cross-Asset Prop Desks (Wintermute, Cumberland, Kalshi, Flow Traders)
**Subject:** Waterloo EE '29 ($100K live book) — Live Deribit SVI/SLV × Kalshi/Polymarket Overround & L3 MM

Hi [First Name],

I'm a 2nd-year Waterloo EE student (US citizen, 5th/86 UW Quant Comp, managing $100K systematic capital) targeting Summer 2027 crypto/event trading seats.

I built **Polysurface** in C++20/Python to model live cross-venue pricing across **958 Deribit options, Kalshi `KXBTC`/`KXBTCD`, and Polymarket CLOBs**: debunking `+270 bps` phantom arbs via a `3.16x` NYSE-open variance clock & executable inverse call spreads (`0` locked arbs), fitting SLV ($\lambda=0.613$) across Polymarket one-touch barriers (`267 bps` LOOCV), decomposing Kalshi's `$1.40` 50-bracket overround (`-82%` tail taker EV), and running a `45M msg/s` Glosten-Milgrom L3 MM.

Would love 10 minutes to share the repo and live interactive cockpit.

Best,
Tanush Shah
