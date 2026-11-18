# Polysurface: Interview Notes & Market Mechanics

These notes cover the mathematical models, market microstructure details, and execution considerations behind Polysurface, structured around common quant trading interview questions.

---

## 1. Cross-Venue Binary Pricing & The Phantom Arbitrage

### The Setup
Suppose a retail prediction market bot compares Deribit options to Kalshi's `KXBTCD-26NOV1817-T64499.99` contract ($64,500 or above at 22:00 UTC). The contract is quoted at 61¢ bid / 62¢ ask. 

Deribit lists contracts expiring at 08:00 UTC on Nov 18 (0.35 days left, 36.9% ATM volatility) and Nov 19 (1.35 days left, 45.5% ATM volatility). A naive calculation prices the Nov 18 digital survival at 73.3% and Nov 19 at 62.0%. Linearly interpolating between these two dates by calendar time (weight 0.583) gives 66.70%. Comparing 66.70% to Kalshi's 62.0¢ ask price produces a seemingly attractive 270 bps edge, even after paying Kalshi's 200 bps taker fee.

In practice, this arbitrage is an illusion caused by two modeling errors:

### Convexity in Calendar Space (Jensen Bias)
Digital option survival $P(S_T > K) = \Phi(d_2)$ is nonlinear in total variance $w = \sigma^2 T$:

$$d_2 = \frac{\ln(S_0/K) + (r - q - \frac{1}{2}\sigma^2)T}{\sigma\sqrt{T}} = \frac{k - \frac{1}{2}w}{\sqrt{w}}$$

Because $\Phi(d_2)$ is concave for in-the-money options ($d_2 > 0$) and convex for out-of-the-money options ($d_2 < 0$), linearly interpolating survival probabilities between two maturities overestimates the fair value of an ITM digital contract:

$$\mathbb{E}[\Phi(d_2(w))] \ne \Phi(d_2(\mathbb{E}[w]))$$

Instead of interpolating in probability space, the correct approach interpolates total variance $w(k, t)$ along the volatility surface, preserving the heat equation across maturities.

### Intraday Variance Distribution ($\theta(t)$)
Financial models typically assume volatility accumulates uniformly across calendar time. In cryptocurrency markets, realized volatility follows a distinct diurnal pattern tied to global liquidity centers.

Integrating 721 hours of Deribit perpetual tape data shows that 15:00 UTC (the US equity market open) carries 3.16x the average hourly variance, while overnight Asian hours carry only 0.23x. Roughly 46% of total daily variance occurs between 13:00 and 21:00 UTC.

When Kalshi's 22:00 UTC expiry is evaluated using the empirical variance curve rather than uniform calendar time, total accrued variance by settlement is substantially higher than a flat 0.583 calendar weight implies. Calibrating SVI parameters along this empirical curve moves fair value from 66.70% to 63.96%. After subtracting Kalshi's exact taker fee $\lceil 0.07 \cdot C \cdot P(1-P) \rceil = 2.0¢$, the net edge is -3.5 bps. The arbitrage vanishes.

### Executable Replication Bounds
Deribit inverse calls pay in BTC:

$$\text{Payoff (BTC)} = \frac{\max(S_T - K, 0)}{S_T}$$

When converted back to USD at settlement price $S_T$, the payoff is exactly $\max(S_T - K, 0)$ dollars. A bull call spread constructed by buying $K_1 = \$64,000$ and selling $K_2 = \$65,000$ reproduces a digital step payoff bounded by $(S_T - K_1)^+ - (S_T - K_2)^+$, with residual risk inside the $\$1,000$ pin corridor.

Crossing the two-sided quotes on Deribit for the Nov 19 expiry gives 51.3¢ bid / 72.0¢ ask (after Deribit's 3 bps capped fee). Strict sub-replication bids 41.5¢ and super-replication asks 88.3¢. Any executable cross-venue trade must fit inside this spread, and the actual Kalshi quotes sit comfortably within these bounds. There is no locked riskless arbitrage.

---

## 2. Barrier Pricing on Prediction Markets (Polymarket Dips)

### American One-Touch vs. European Digital Options
Polymarket's "Will Bitcoin dip to $B" contracts pay $1 if spot touches or drops below barrier $B$ at any point before expiration, based on Binance 1-minute lows. This is an American one-touch down-and-in option, not a European digital option.

Under the reflection principle for a driftless Brownian motion with absorbing barrier $B < S_0$:

$$P\left(\min_{0 \le t \le T} S_t \le B\right) = 2 \Phi\left(\frac{\ln(B/S_0) - \frac{1}{2}\sigma^2 T}{\sigma\sqrt{T}}\right) = 2 P_{\text{digital}}(S_T \le B)$$

In practice, with drift and fat tails, the touch probability is roughly 2.5x to 4.9x larger than the European digital put probability.

### Discrete Monitoring Correction (Broadie-Glasserman-Kou)
Polymarket checks 1-minute candle lows rather than continuous continuous paths. Because discrete sampling can miss continuous intraday excursions through the barrier, continuous barrier formulas systematically overstate touch probabilities.

The Broadie-Glasserman-Kou (1997) correction adjusts the effective barrier level outward:

$$B_{\text{eff}} = B \exp\left(-0.5826 \sigma \sqrt{\Delta t}\right)$$

For 1-minute Binance candles ($\Delta t = 1 / (365 \times 1440)$), this shifts a $45,000 barrier downward to approximately $44,978, accounting for intra-minute bounce behavior.

### Why Flat ATM Volatility and Pure Local Volatility Fail
Evaluating 7 live Polymarket dip contracts across November and December reveals that standard models fail on opposite sides:

1. **Flat Black-Scholes using ATM volatility:** Using Dec 25 ATM volatility (38.4%) prices the Dec $45k dip at 0.7¢, compared to the market quote of 7.3¢ (660 bps RMSE across the curve). Flat volatility completely misses the fat downside tails implied by the crypto volatility smile.
2. **Pure Local Volatility using wing volatility:** Using SVI put-wing volatility (65.1%) prices the contract at 12.6¢ (449 bps RMSE). Local volatility overstates touch probabilities because it assumes volatility remains permanently elevated at 65% everywhere along the path, ignoring mean reversion and stochastic vol-of-vol.

### Calibrated SLV Vanna-Volga Mixture
We blend flat ATM and wing volatility through an empirical Stochastic-Local-Volatility mixture:

$$P_{\text{SLV}} = (1 - \lambda) P_{\text{Flat}}(\sigma_{\text{ATM}}) + \lambda P_{\text{Wing}}(\sigma_{\text{Wing}})$$

Calibrating against live Polymarket quotes yields $\hat{\lambda} = 0.613$. This weight matches institutional crypto and FX exotics desks, where empirical mixture weights typically settle between 0.55 and 0.65. Incorporating the BGK discrete correction lowers leave-one-out cross-validation error to 267 bps across the 7 contracts (pricing the Dec $45k dip at 8.0¢ vs. 7.3¢ market, and Nov $55k$ at 10.5¢ vs. 11.2¢ market).

---

## 3. Digital Greeks & Pin Risk

### Pin Gamma Sign Reversal
For a European binary call paying $1 if $S_T > K$, the price under Black-Scholes is $e^{-rT}\Phi(d_2)$. Differentiating with respect to spot $S$ gives:

$$\Delta_{\text{binary}} = \frac{e^{-rT} \phi(d_2)}{S \sigma \sqrt{T}} > 0$$

$$\Gamma_{\text{binary}} = \frac{\partial \Delta}{\partial S} = -\frac{e^{-rT} \phi(d_2)}{S^2 \sigma \sqrt{T}} \left(1 + \frac{d_1}{\sigma\sqrt{T}}\right)$$

At the strike ($d_2 \approx 0$), $d_1 = \sigma\sqrt{T} > 0$, and gamma is negative. More generally:
- Below strike ($S < K$): $d_2 < 0$, so $\Gamma > 0$ (the option is locally convex; rising spot increases delta).
- Above strike ($S > K$): $d_2 > 0$, so $\Gamma < 0$ (the option is locally concave; rising spot decreases delta).

Because digital gamma changes sign directly across $K$, static vanilla call spreads cannot hedge binary step risk inside the strike corridor. On a 3-strike binary ladder hedged with vanilla call spreads:
- Vanilla spreads hedge 88.1% of spot delta and 87.1% of a -12% crash.
- Within $150 of the strike (the terminal pin corridor), vanilla call spreads reduce risk by only 5.4%. If spot finishes at $K - \$150$, the call spread settles near 48¢ while the binary settles to zero, leaving $48.4k of loss unhedged on a $100k notional position.

### Skew-Vanna vs. Parallel Vega
At the money ($d_2 \approx 0$), parallel Black-Scholes vega is near zero:

$$\frac{\partial N(d_2)}{\partial \sigma} = \phi(d_2) \left(-\frac{\sqrt{T}}{2}\right) \approx 0$$

However, binary contracts are highly sensitive to the slope of the volatility smile. Under Breeden-Litzenberger, the binary price depends on the strike derivative of the volatility surface:

$$P(S_T > K) = -\frac{\partial C}{\partial K} = N(d_2) - S\sqrt{T}\phi(d_1)\frac{\partial \sigma}{\partial K}$$

A steepening put skew ($\partial \sigma / \partial K$ becoming more negative) increases the digital call probability even if parallel ATM volatility remains unchanged. On our live book, ATM skew-vanna ($\partial P / \partial \rho$) produced a $618 PnL impact per 0.05 shift in SVI correlation $\rho$, despite parallel vega being negligible.

---

## 4. Market Microstructure & Market Making

### Kalshi 50-Bracket Ask Overround
In Kalshi's `KXBTC-26NOV2017` contract (50 mutually exclusive $500-wide brackets), bids sum to $0.58 and asks sum to $1.40. 

This 40% ask overround is driven by tick discretization rather than maker irrationality:
- The 16 core brackets near current spot trade actively, with bids and asks summing to $0.58 and $0.95.
- The remaining 34 tail brackets trade at the exchange minimum tick of 1¢ to 2¢ with zero bids.
- Sweeping the ask side across all 34 tail brackets costs 45¢ in contract asks plus 34¢ in rounded-up taker fees, totaling 79¢. Deribit SVI density assigns these tail brackets an aggregate probability of only 14.3%.
- Retail takers buying out-of-the-money lottery brackets face an expected loss of -81.9%. Passive liquidity providers posting 99¢ NO orders earn positive expected value while managing tail-jump risk.

### Why Avellaneda-Stoikov Fails on Directional Jumps
The standard Avellaneda-Stoikov framework centers quotes around a reservation price:

$$r(s, q, t) = s - q \gamma \sigma^2 (T - t)$$

This assumes the asset price follows a zero-drift Brownian motion and that trades contain no private information.

When an informed market participant buys aggressively ahead of a catalyst (such as a CPI release or ETF flow announcement), the price move is permanent. Avellaneda-Stoikov responds to accumulating short inventory by lowering quotes to encourage buying, selling repeatedly into an informed upward trend. On 721 hours of BTC tape data, naive inventory mean-reversion lost $365.50 per $1k traded during news periods.

### Glosten-Milgrom with Volume-Synchronized Flow (VPIN)
In our simulation, quoting with Glosten-Milgrom Bayesian belief updates protects resting inventory:
- Let $\alpha$ represent the probability of an informed trade, and $\pi_t$ represent the market maker's belief that fair value is high ($V = V_H$).
- Upon receiving a buy order, the posterior belief updates via Bayes' rule:

$$\pi_{t+1} = \frac{\pi_t (\alpha + (1-\alpha)\psi)}{\alpha \pi_t + (1-\alpha)\psi}$$

- Bids and asks widen dynamically with flow imbalance, and resting orders are cancelled when toxicity spikes (measured via VPIN).
- In backtests against informed jumps, the Glosten-Milgrom model earned +$11.39 and kept net inventory within 66 contracts (firing 202 cancels), while Avellaneda-Stoikov lost -$26.02 and accumulated 152 contracts of adverse inventory.

---

## 5. C++20 Systems Architecture & Optimizations

### Memory Layout & Intrusive Node Pool
The C++ order book is designed to eliminate dynamic allocations (`malloc`/`free`) on the critical path:
- Orders are stored in a contiguous, pre-allocated arena of 32-byte `OrderNode` structs. Each node contains a 64-bit order ID, 32-bit price, 32-bit volume, 32-bit timestamp, and two 32-bit intrusive pool indices (`prev`, `next`).
- Exactly two 32-byte nodes fit into a single 64-byte L1 cache line.
- BBO discovery uses a two-level 64-bit bitset hierarchy. Top-of-book lookup compiles to single ARM64 `clz` (count leading zeros) or `ctz` (count trailing zeros) instructions, providing deterministic $O(1)$ price queries.

### Hash Map with Single-Probe Fibonacci Hashing
Looking up order locations by ID uses open-addressing with Fibonacci multiplicative hashing:

$$\text{slot} = (\text{order\_id} \times 11400714819323198485\text{ULL}) \gg (64 - \text{shift})$$

Order deletions use Knuth's backward-shift algorithm to maintain contiguous probe sequences without tombstone markers. This achieves 5.2 ns median cancel latency and 2.6 ns modify latency, supporting 44.8 million message replays per second on Apple Silicon.

### Stack-Allocated Frank-Wolfe Polytope Solver
Projecting market quotes onto multi-leg no-arbitrage polytopes requires solving a convex optimization problem under linear constraints:

$$\min_{p \in \mathcal{P}} \sum_{i} q_i \ln\left(\frac{q_i}{p_i}\right)$$

Instead of general-purpose interior-point libraries (e.g. SciPy SLSQP taking 7.5 ms), we implement a stack-allocated Pairwise Frank-Wolfe solver:
- Scratch memory is pre-allocated on the stack (`FwScratch`).
- The constraint matrix is stored in column-major order to maximize cache locality during the linear minimization oracle (LMO) step.
- Line search uses a zero-log Newton starting point.
- The solver reaches numerical parity with SciPy ($<10^{-14}$ KL difference) in 380 µs (a 19.9x speedup), solving a 25-leg Kalshi polytope in 89 µs.

---

## 6. Interview Talking Points

### 30-Second Summary
> "I built Polysurface to study how options volatility surfaces connect to binary prediction markets like Kalshi and Polymarket. At the infrastructure level, I wrote a zero-allocation C++20 limit order book that processes 45M messages/second with 5.2 ns cancels, plus a stack-allocated Frank-Wolfe convex solver that is 20x faster than SciPy. On live market data across 958 Deribit options and Kalshi order books, I showed that an apparent 270 bps cross-venue arbitrage disappears once you account for the 3.2x intraday volatility spike at the US market open and exchange fees. I also calibrated an SLV barrier mixture model across Polymarket one-touch contracts, cutting pricing error from 6.6¢ to 2.7¢."

### 2-Minute Explanation Structure
1. **The Core Question (30s):** Why retail prediction market arbitrage scanners lose money in practice. Walk through the Nov 18 $64.5k Kalshi contract: linear probability interpolation misses the 3.2x intraday variance concentration at the US open, and actual Deribit call-spread replication bounds absorb the difference.
2. **Exotics & Barrier Calibration (30s):** How American one-touch contracts differ from European digitals. Explain why flat Black-Scholes underprices the tail (660 bps error) while pure local volatility overprices it (449 bps error). Show how an SLV mixture ($\hat{\lambda} = 0.613$) with Broadie-Glasserman-Kou discrete monitoring corrections drops error to 267 bps.
3. **Risk & Digital Greeks (30s):** The physics of digital options. Explain why digital gamma flips sign at the strike and why vanilla call spreads can hedge 87% of broad crashes but leave 95% of discrete pin risk unhedged within $150 of the strike.
4. **Systems & Order Book Microstructure (30s):** The C++20 order book design. Explain cache line alignment (32-byte nodes), bitset BBO lookups via `clz`/`ctz`, and why Bayesian flow updates in Glosten-Milgrom protect resting quotes where Avellaneda-Stoikov gets adversely selected.
