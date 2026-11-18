# POLYSURFACE Trader Masterclass & Technical Interview Guide (Written for Tanush)

Every component in `Polysurface` bridges **mathematical derivatives pricing**, **real cross-venue execution friction**, and **low-latency systems engineering**. Master the five core trading theses below — interviewers at Optiver, Jane Street, SIG, Citadel Securities, Five Rings, HRT, Jump, Wintermute, and Kalshi care far more about whether you understand *why a backtest breaks in live markets* than whether you can recite formulas.

---

## 1. Thesis 1 — The "Phantom Arb Autopsy" (Jensen Concavity, Variance Clocks & Inverse Call Spreads)

Most retail/student prediction-market bots compare Deribit implied probabilities against Kalshi/Polymarket quotes and claim "+250 bps free arbitrage." Here is the **live mainnet autopsy** captured at `2026-11-17T23:31:56Z` on `KXBTCD-26NOV1817-T64499.99` (`BTC >= $64,500` on Nov 18 at `22:00 UTC`, trading `61.0¢ / 62.0¢`, `200 bps` Kalshi quadratic taker fee):

1. **Mistake #1 — Interpolating Survival Probabilities Across Calendar Time (Jensen Bias = `+273.6 bps`):**
   - Deribit lists `18NOV26` (`0.35d` remaining, `36.86%` ATM IV overnight Asia) and `19NOV26` (`1.35d` remaining, `45.51%` IV).
   - A naive script computes $Q_{\text{18}} = 73.3\%$ and $Q_{\text{19}} = 62.0\%$, blends them linearly by calendar time ($w_t = 0.583$), and outputs **`66.70%`** $\implies$ fake **`+270.1 bps` `BUY_YES`**!
   - Why is that mathematically invalid? Digital survival $P(S_T > K) = \Phi(d_2(w))$ is **strictly nonlinear/concave in total variance $w = \sigma^2 T$**. Blending $P$-space convexly averages endpoints instead of interpolating the heat equation in $w$-space!
2. **Mistake #2 — Ignoring BTC's Intraday Diurnal Variance Clock $\theta(t)$:**
   - Integrating `721` real hourly returns on Deribit `BTC-PERPETUAL` proves **`15:00 UTC` (NYSE / IBIT open) carries `3.16x` the average hourly variance**, vs **`0.23x`** at `19:00 UTC` and quiet Asia hours (`46.0%` of daily variance concentrates inside `13:00–21:00 UTC`).
   - Interpolating SVI total variance parameters $(a, b, \rho, m, \sigma)$ in **empirical variance-time $\theta(t)$** moves fair value from `66.70%` $\to$ **`63.96%`**. Subtracting Kalshi's exact taker fee $\lceil 0.07 \cdot C \cdot P(1-P) \rceil = 2.0\text{¢}$ leaves **`-3.5 bps`** — **zero taker edge!**
3. **Mistake #3 — Ignoring Deribit's Coin-Margined Call Spread Payoff, Strike Pin Width & Expiry Clock Mismatch:**
   - On Deribit, a call `C(K)` pays $\max(S_T - K, 0) / S_T$ BTC. Valued in USD at settlement $S_T$, `1` Deribit call pays identically $\max(S_T - K, 0)$ USD! Buying $\frac{1}{K_2 - K_1}$ units of `C(64000)` and shorting `C(65000)` on `19NOV26` reproduces $(S_T - 64000)^+ - (S_T - 65000)^+$ per `$1,000` notional, hedged upfront into USD via spot/perp.
   - Crossing actual live `19NOV26` two-sided quotes (plus Deribit's `3 bps` capped fee) gives **`51.3¢ bid / 72.0¢ ask`**, while strict `[64500, 65000]` sub-replication bids `41.5¢` and `[64000, 64500]` super-replication asks `88.3¢`, with a **`$1,000` pin width** and **`10.0h` expiry clock gap** vs `22:00 UTC`. Result across all matched contracts: **`0` riskless locked arbs (`-1,272 bps`)**.

---

## 2. Thesis 2 — Exotics Barrier Surface: SLV Vanna-Volga ($\hat{\lambda}_{\text{SLV}} = 0.613$) & BGK Continuity

1. **European Digital Put vs American One-Touch Dip Barrier:**
   Polymarket `"Will Bitcoin dip to $B"` pays `$1` if $\min_{0 \le t \le T} S_t \le B$ at **1-minute Binance `BTCUSDT` lows** (American one-touch), NOT European $S_T \le B$. Under the reflection principle (zero drift), $P(\min S_t \le B) \approx 2.5\times\text{–}4.9\times$ the Deribit European BL put probability.
2. **Discrete Candle Correction (Broadie-Glasserman-Kou 1997):**
   Because Polymarket samples discrete 1-minute lows ($\Delta t = \frac{1}{365 \times 1440}$), spot can briefly breach $B$ intra-minute without closing below it, tightening the effective barrier slightly outward:
   $$B_{\text{eff}} = B \exp\left(-0.5826\,\sigma\,\sqrt{\Delta t}\right)$$
3. **Why Neither Flat ATM Vol Nor Full Wing Vol Works — Calibrating $\hat{\lambda}_{\text{SLV}}$:**
   - Using flat ATM Deribit vol (`38.4%` on `25DEC26`, `40.6%` on `27NOV26`) misses downside fat tails (`Dec $45k`: `0.7¢` model vs `7.3¢` market; curve RMSE = **`660.4 bps`**).
   - Plugging full SVI wing vol (`65.1%` at `$45k`) *overprices* one-touch touches (`12.6¢`, RMSE = **`448.8 bps`**) because deterministic Local Vol assumes spot hits `65%` vol everywhere along the path, whereas Stochastic Vol (Heston/SABR) exhibits vol-of-vol/vanna dampening.
   - Calibrating the **Stochastic-Local-Volatility (SLV) Vanna-Volga mix** $P_{\text{SLV}} = (1-\lambda) P_{\text{Flat}} + \lambda P_{\text{Wing}}$ yields **$\hat{\lambda}_{\text{SLV}} = 0.613$** — matching institutional FX/crypto exotics books (`0.55–0.65`) and cutting **Leave-One-Out OOS RMSE from `660.4 bps` $\to$ `267.3 bps` (`215.2 bps` in-sample)**!
4. **Joint `7×17` Stopping-Time Barrier-Calendar Polytope:**
   Pathwise, $\min_{t \le T_{\text{Dec}}} S_t \le \min_{t \le T_{\text{Nov}}} S_t$ restricts joint interval outcomes from $5 \times 4 = 20$ cells down to **`17` valid stopping states**. C++20 Frank-Wolfe confirms zero static arbitrage in **`51.8 µs`** (`l2_violation = 0.0`) and implies $P(\text{hit } \$60\text{k in Dec} \mid \text{survive Nov}) = \mathbf{36.64\%}$.

---

## 3. Thesis 3 — Event-Vol Desk Greeks: Pin Gamma Sign Flip & Skew-Vanna (`risk_greeks.py`)

In an Optiver/SIG interview, if asked *"How do you hedge a binary option and what Greeks survive?"*, answer using our measured `25DEC26` ladder (`+$5,336` unhedged delta $\to$ `+$637`, **`88.1%` hedged**):
1. **Digital Pin Gamma Flips Sign Across Strike $K$ (`+$711` $\to$ `-$537` per `$1k²`):** Below strike $K$, $P(S_T > K)$ is **convex** (`+Gamma`: you want spot to move up); above $K$, it becomes **concave** (`-Gamma`). Static vanilla call spreads (`[K-4%, K+4%]`) hedge `87.1%` of `-12%` crash risk and `97.6%` of `+10%` squeeze risk, **yet leave `94.6%` of Terminal Pin Risk (`-$51.2k` $\to$ `-$48.4k` at `K-$150`, only `5.4%` reduction)**!
2. **Skew-Vanna Dominates Parallel Vega at ATM:** Right at ATM ($d_2 \approx 0$), parallel Black-Scholes vega $\partial N(d_2)/\partial \sigma = -\frac{\phi(d_2)\sqrt{T}}{2}$ is tiny (`-$890` book parallel vega), whereas **Skew-Vanna** $-\partial P_{\text{BL}}/\partial \rho$ (proportional to $-\frac{\phi(d_2)}{2\sqrt{w}} \frac{\partial w'}{\partial \rho}$) moves the digital **sharply (`atm dP/d\rho = -0.015` per `+0.10` $\rho$, `+$618` per `-0.05` $\rho$ steepening)**!

---

## 4. Thesis 4 — Discretization Tick Overround & Why Avellaneda-Stoikov Fails on Prediction Markets

1. **Kalshi 50-Bracket Minimum-Tick Overround (`KXBTC-26NOV2017`):**
   Sum of asks across all 50 brackets is **`$1.40`** (`sum_bids = $0.58`), not because makers are irrational, but because `34` zero-bid far wings sit at the **`$0.01–$0.02` minimum tick + `$0.01` rounded-up taker fee**. Retail lottery buyers pay `$0.45 + $0.34 = $0.79` for `14.26%` true Deribit SVI-BL mass (**`-81.9%` taker EV**), whereas passive zero-fee `99¢`-NO liquidity captures **`+$0.307` expected edge per complete wing sweep** (carrying bounded kurtosis tail jump risk).
2. **Why Avellaneda-Stoikov Loses Under Informed Flow (`-$26.02` vs GM `+$11.39` vs Naive `-$38.05`):**
   Standard Avellaneda-Stoikov shifts quotes mechanically by $-\gamma q \sigma^2$ around `market_mid` assuming fundamental value is a zero-drift random walk — when informed whales buy all your asks ahead of an FOMC/CPI outcome (`721h` live tape proved `6h` fades lose **`-$365.50/$1k`** at `29.4%` hit rate!), A-S drops its bid to mean-revert back to `q = 0` and gets **run over continuously on informed drift** (`-$35.09` inventory carry!). Our [`GlostenMilgromState`](../src/polysurface/market_maker.py) + C++20 [`L3OrderBook`](../cpp/src/lob_engine.cpp) shifts posterior belief $\pi_t \to \pi_{t+1}$ *permanently* with signed flow, spikes VPIN throttles, fires `202` queue-reactive cancels, and caps `Max |Inv| = 66` vs `152` A-S / `160` Naive.

---

## 5. Architecture & Low-Latency C++20 Engineering Highlights

- **Intrusive `32B` `OrderNode` Pool (`44.0–44.8M msgs/sec`, `22.3–22.8 ns/msg` with LTO):** Two nodes per 64B cache line, zero `new`/`delete`, 2-level 64-bit `countl_zero/countr_zero` price-ladder bitsets (`1` ARM instruction BBO), **single-probe** Fibonacci open-addressing (`map_try_insert` resting fast path + `map_find_slot`/`map_erase_slot` Knuth backward-shift delete: `Cancel p50 = 5.2 ns`, `Modify p50 = 2.6 ns`), atomic bitset `FOK` depth verification, `IOC` sweep semantics, and CME quantity priority rules.
- **Pairwise / Away-Step Frank-Wolfe (`19.86x` vs `SciPy SLSQP`, `379.8 µs`):** Stack-allocated `FwScratch` column-major state matrix `A_col` (unit-stride SIMD LMO), sparse active-coordinate (`nz_idx`) line search, and zero-`log` `g=0` Newton start with lazy upper-bound check — achieving `1.2e-14` KL parity with `SciPy` while cleanly optimizing L2 depth & partial-fill legging risk (`60d` Sharpe `2.49` vs `-3.24` uncapped).

---

## 6. Rapid Interview Pitch Scripts

### 30-Second Hook
> *"I built **Polysurface** in C++20 and Python to study how options vol surfaces and combinatorial prediction markets interact — and why naive scanners get chopped up. At the systems layer, I wrote a `32B` intrusive C++20 L3 order book with `PostOnly`/`IOC`/`FOK` execution, `clz/ctz` bitsets, and single-probe Knuth backward-shift hashing that replays **~45M msgs/sec** on Apple M1 (`5.2 ns` cancels), plus a stack-allocated Pairwise Frank-Wolfe solver **~20x faster than SciPy SLSQP**. On live Deribit (`958` BTC options) × Kalshi × Polymarket data, I uncovered a **`+274 bps` Jensen/variance-clock phantom arb** on Kalshi strikes, calibrated an exotics **SLV barrier surface ($\lambda=0.613$, `267 bps` LOOCV RMSE)** across Polymarket's live one-touch curve, decomposed Kalshi's **`$1.40` 50-bracket overround (`-82%` retail wing EV)**, and proved why **Glosten-Milgrom + VPIN beats Avellaneda-Stoikov** under informed drift."*

### 2-Minute Deep Dive Checklist
1. **Live Phantom Arb Autopsy (30s):** Nov 18 `$64.5k` (`+270` fake vs `-3.5 bps` true after `2.74%` Jensen fix + `3.16x` 15:00 UTC variance peak + Deribit `[64k, 65k]` `51.3/72.0¢` inverse CS).
2. **Exotics SLV & Stopping-Time Polytope (30s):** `7` live Polymarket dip barriers, Flat `660 bps` vs Wing `449 bps` vs SLV $\hat{\lambda}=0.613$ LOOCV `267 bps` + BGK 1m shift + `7×17` polytope (`52 µs`, `Dec|No-Nov = 36.6%`).
3. **Desk Greeks & Risk Honesty (30s):** `88.1%` Delta hedge (`-12%` crash `-87%` reduced), yet discrete `Terminal Pin Corridor` remains `94.6%` exposed (`-$48.4k`), `+Gamma -> -Gamma` flip, ATM Skew-Vanna dominance.
4. **L3 LOB & Credible Ablation (30s):** `~45M msg/s` `32B` `IOC`/`FOK` LOB, competing FIFO queue effects showing why A-S loses (`-$26.02`) vs GM+VPIN (`+$11.39`), backed by `22/22` unit tests and a `4.63` Sharpe risk-attributed 60d ablation.
