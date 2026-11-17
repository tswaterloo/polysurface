# POLYSURFACE Trader Masterclass & Technical Interview Guide (Written for Tanush)

Everything in `Polysurface` maps directly onto **Waterloo Electrical Engineering (digital logic, cache architecture, calculus, circuits/probability)**, **poker/Bayesian EV intuition**, and **real institutional options & prediction-market desk mechanics**. Master every equation and live mainnet finding below so you can defend your work in technical screens at Jane Street, Optiver, SIG, Citadel Securities, HRT, Jump, DRW, and Wintermute.

---

## 1. Pillar 1 — Waterloo Digital Logic & Memory Architecture → Sub-Microsecond C++20 L3 LOB

Most student "C++ LOB" repos use `std::map<double, std::list<Order>>` + `std::unordered_map<uint64_t, iterator>`, triggering `malloc`/`free` syscalls, pointer chasing across heap pages, and tree rebalancing on every quote update. Here is why our [`cpp/src/lob_engine.cpp`](../cpp/src/lob_engine.cpp) hits **`34.52–35.92M msgs/sec` (`27.84–28.97 ns/msg`)** on Apple Silicon M1 (`arm64`):

1. **Intrusive `32-byte` `OrderNode` Pool (`static_assert(sizeof(OrderNode) == 32)`):**
   Every resting order is pre-allocated once inside a contiguous `std::vector<OrderNode>` using `int32_t prev_idx, next_idx` array indices instead of 64-bit pointers. Two `OrderNode` structs pack cleanly into a single **64-byte CPU cache line**. Zero `new`/`delete` occurs during trading.
2. **2-Level 64-Bit Hierarchical Occupancy Bitset (`16,384` Price Ticks):**
   Think of priority encoders in ECE digital logic! Level 1 has `256` `uint64_t` words (`256 × 64 = 16,384` ticks); Level 0 has `4` `uint64_t` summary words (`4 × 64 = 256` words).
   - Highest Bid = `63 - std::countl_zero(...)` (`CLZ` ARM instruction, 1 cycle!).
   - Lowest Ask = `std::countr_zero(...)` (`CTZ`/`RBIT+CLZ` ARM instruction, 1 cycle!).
3. **Zero-Tombstone Open-Addressing Map + Knuth Algorithm R Backward-Shift Deletion:**
   Standard open-addressing hash tables leave *tombstones* on `cancel()`, which silently poison probe chains after millions of cancels. Using **Fibonacci hashing** (`order_id * 11400714819323198485ULL`) and **Knuth Algorithm R cyclic backward-shift deletion** (`((j - r) & mask) >= ((j - i) & mask)`), cancelling 95% of orders keeps average probe length near `1.0` forever (`Cancel p50 = 5.25 ns`, `Modify p50 = 2.62 ns`).
4. **Realistic CME / Kalshi Queue-Priority Rule:**
   In [`modify_qty`](../cpp/src/lob_engine.cpp#L483-L526), shrinking `new_qty <= old_qty` updates the node in-place **preserving FIFO queue priority**, while increasing `new_qty > old_qty` unlinks and moves the order to the tail of `PriceLevel` (**losing FIFO priority**).

---

## 2. Pillar 2 — Volatility Smile Physics → SVI & Breeden-Litzenberger Digital Pricing

### Why Flat Black-Scholes $\Phi(d_2)$ Fails on Prediction Markets
A digital call paying $\$1$ if $S_T > K$ is the **negative strike derivative** of an undiscounted vanilla call:
$$\mathbb{Q}(S_T > K) = -\frac{\partial C_{\text{undisc}}(K, T)}{\partial K} = \Phi(d_2(k)) - \frac{\phi(d_2(k))\,w'(k)}{2\sqrt{w(k)}}$$
Under **Raw SVI** total implied variance $w(k) = a + b\big(\rho(k - m) + \sqrt{(k - m)^2 + \sigma^2}\big)$ where $k = \ln(K/F_T)$:
- When downside puts trade at higher IV than upside calls (**negative skew**, $w'(k) < 0$), $-\frac{\phi(d_2)w'(k)}{2\sqrt{w}} > 0$ — meaning the true risk-neutral digital probability near ATM is **HIGHER** than flat Black-Scholes $\Phi(d_2)$!
- **Real Mainnet Example (Captured `2026-11-17T23:31:56Z` on Live Deribit + Kalshi):**
  On Kalshi `KXBTCD-26NOV2017-T64999.99` (`BTC >= $65,000` on Nov 20), Kalshi's live market quoted **`50.0¢ / 51.0¢`**. Using live Deribit options (`$64,912.18` BTC index), flat Black-Scholes $\Phi(d_2)$ gave **`48.09%`** (`191–291 bps` too low!), while our SVI Breeden-Litzenberger skew correction added **`+214 bps`**, yielding **`50.24%`** — dead center inside Kalshi's live spread!
  Even more dramatically, on Polymarket's `"Will Bitcoin dip to $45,000 by Dec 31?"` (`7.3¢` live), flat `40%` Deribit ATM vol priced the reflection-principle one-touch barrier at **`1.0¢`** (`630 bps` underpriced), whereas applying Deribit's downside put-wing implied vol (`~55–57%`) recovered **`6.6–7.5¢`** (`r = 0.850` over 509h; `r = 0.959` on the `$57.5k` Nov barrier over 392h)!
- **Durrleman Butterfly Condition & Real Frictions:**
  $$q_{\mathbb{Q}}(K) = \frac{\phi(d_2(k))}{K\sqrt{w(k)}}\,g(k), \qquad g(k) = \left(1 - \frac{k w'(k)}{2w(k)}\right)^2 - \frac{(w'(k))^2}{4}\left(\frac{1}{w(k)} + \frac{1}{4}\right) + \frac{w''(k)}{2} \ge 0$$
  Our [`calibrate_svi_surface`](../src/polysurface/svi_surface.py) enforces $g(k) \ge 0$, Roger Lee wing bounds ($b(1+|\rho|) < 2$), and calendar monotonicity across all 5 live Deribit expiries (`min g(k) = 0.179–0.369`), while pricing **Kalshi's exact quadratic taker fee** $\lceil 0.07 \cdot C \cdot P(1-P) \times 100 \rceil / 100$, settlement clock basis (Deribit `08:00 UTC` vs Kalshi `22:00 UTC` / PM `12:00 UTC`), collateral funding carry, and `35 bps` oracle dispute haircuts.

---

## 3. Pillar 3 — Convex Polytope Geometry → Frank-Wolfe KL Bregman Arbitrage

Suppose a venue lists mutually exclusive ranges and cumulative strike contracts over atomic states $\omega = 1 \dots S$, with payoff matrix $A \in \{0,1\}^{M \times S}$. Any arbitrage-free price vector $\boldsymbol{\mu}$ lies in the **Marginal Polytope** $\mathcal{M} = \operatorname{conv}(A)$.
- **Pairwise / Away-Step Frank-Wolfe:** Solves KL Bregman projection $D_{\text{BER}}(\boldsymbol{\mu}\,\|\,\mathbf{q})$ via linear vertex selection + exact 1D Newton line search, converging **`20.20x` faster than `SciPy SLSQP`** (`548.9 µs` vs `11,087.5 µs`, `1.23e-14` parity) and escaping Standard FW zig-zagging (`gap = 1.67e-7` vs `6.85e-3`).
- **Live Mainnet Findings (`KXBTC` + `KXBTCD` vs Polymarket FOMC):**
  - On **Kalshi `26NOV2017`** (`25` range + threshold BTC contracts over `14` atomic states), C++20 Frank-Wolfe solved in **`124.3 µs`** and found **`l2_violation = 5.86e-10` (`arb_found = False`)** — proving live Kalshi makers hold range/threshold parity tightly inside spreads + fees!
  - On **Polymarket's Dec 2026 FOMC 5-outcome partition**, `sum_bids = 1.003` (`sum_asks = 1.019`), where Frank-Wolfe detected **`+6.0 bps/unit`** pre-gas bid excess in **`31.5 µs`**.
- **L2 Legging Risk Concavity (`size_arb_bundle_l2`):** Blasting size beyond top-of-book depth triggers quadratic partial-fill race losses (`-$261.7k` uncapped ablation vs `+$28.9k` sized at $N^* = 2,153$ lots).

---

## 4. Pillar 4 — Bayes' Rule & Real Tape Toxicity → Glosten-Milgrom Queue-Reactive MM

1. **Empirical Real-Tape Proof of Informed Flow Toxicity:** On `721` real hours of Deribit `BTC-PERPETUAL` aligned with Polymarket hourly prices, a naive `6h` mean-reversion fade lost **`-$365.50/$1k`** (`29.4%` hit rate over 68 trades) because prediction-market moves reflect **Glosten-Milgrom informed news drift**, not random noise!
2. **Exact Sequential Bayes Martingale + VPIN + `4π(1-π)` Binary Skew:**
   $$\pi_{t+1} = \frac{\pi_t\,\mathbb{P}(\text{Trade}_t \mid V=1)}{\pi_t\,\mathbb{P}(\text{Trade}_t \mid V=1) + (1-\pi_t)\,\mathbb{P}(\text{Trade}_t \mid V=0)}$$
   Online VPIN (`|V_buy - V_sell| / V_bucket`) detects toxic flow bursts and triggers **queue-reactive cancels (`268`/session)** inside `L3OrderBook`, while `4π(1-π)` binary variance skew + options-led SVI hedges contain `Max |Inv|` (`68` vs `160` Naive).

---

## 5. Framing Controlled Ablation vs Live Empirical Validation (Critical!)

Never misrepresent synthetic PnL as historical live market PnL:
- **Live Mainnet Validation (100% Real Data):** Live Deribit `958` BTC options SVI calibration (`min g(k) >= 0.179`), live Kalshi `KXBTCD`/`KXBTC` strike basis (`+214 bps` skew correction explaining `50.24%` vs `48.09%` flat-BS), live Kalshi 25-leg polytope coherence (`124 µs`), Polymarket Dec FOMC `sum_bids = 1.003`, and 721h reflection-barrier (`r = 0.959`) + GM toxicity study (`-$365.50/$1k` naive fade).
- **60-Day Controlled Regime-Switching Ablation:** Our `+$135.0k` (`6.79` Sharpe) walk-forward backtest is explicitly a **causal regime-switching stress test** isolating *why* flat-BS (`-5.89` Sharpe), uncapped arb (`-3.24` Sharpe), and naive mid MM (`-33.31` Sharpe) fail under skew shifts, L2 legging saturation, and catalyst bursts.

---

## 6. Interview Pitch Scripts

### 30-Second Pitch
> *"I built **Polysurface** in C++20 and Python to connect options volatility surfaces with prediction-market microstructure. At the core is a cache-aligned `32B` intrusive L3 order book using 2-level 64-bit `clz/ctz` bitsets and Knuth backward-shift hashing that replays **34.5–35.9M messages/sec** on Apple Silicon. On top of it, I built arbitrage-free SVI Breeden-Litzenberger digital pricing, a Pairwise Frank-Wolfe marginal polytope solver (**20.2x faster than SciPy SLSQP**), and a Glosten-Milgrom + VPIN queue-reactive market maker—validated directly on **958 live Deribit BTC options, live Kalshi `KXBTCD`/`KXBTC` order books, and 721 hours of Polymarket/Deribit hourly tape**."*

### 2-Minute Screen Walkthrough
1. **L3 Engine (25s):** `32B OrderNode`, 2-level `uint64_t` bitsets (`clz/ctz`), zero-tombstone Knuth R backward-shift hash map (`5.2 ns` cancel, `2.6 ns` modify, `35.9M msgs/sec`), CME size-increase FIFO priority loss.
2. **Live Deribit × Kalshi × Polymarket SVI-BL (35s):** Show how negative skew raises ATM digitals by `+214 bps` on live Kalshi `Nov 20 $65k` (`50.24%` BL vs `48.09%` flat-BS vs `50–51¢` live market), and how `$45k` Dec 31 Polymarket one-touch (`7.3¢`) needs downside put-wing vol (`1.0¢` at flat ATM vs `6.6–7.5¢` skewed, `r = 0.850–0.959` over 721h).
3. **Frank-Wolfe Polytope & L2 Legging (30s):** `24×32` polytope (`20.2x` vs SLSQP, `1.2e-14` parity), live Kalshi 25-leg coherence (`124 µs`, `l2_violation = 5.9e-10`), live Polymarket Dec FOMC `sum_bids = 1.003`, and L2 legging concavity in the 60d ablation.
4. **Glosten-Milgrom + Verification (30s):** Real-tape naive fade losing `-$365.50/$1k` (`29.4%` hits) proving GM drift toxicity, Bayesian martingale + VPIN queue-reactive cancels, and `17/17` invariant/zero-leakage tests.
