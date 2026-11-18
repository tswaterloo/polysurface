# Polysurface: Cross-Venue Volatility Surfaces, Prediction Markets & C++20 Order Book

Polysurface connects European options volatility surfaces to binary event contracts and order books. It calibrates implied probability distributions from Deribit options, prices binary and one-touch barrier contracts on Kalshi and Polymarket, and tests execution strategies using an intrusive C++20 limit order book.

The project pairs mathematical pricing with real market data to investigate where naive arbitrage models fail in practice:
- **Intraday variance dynamics:** Why calendar-interpolating digital options creates phantom arbitrage when market activity concentrates in specific trading hours.
- **Barrier pricing on prediction markets:** Why flat Black-Scholes and pure local volatility fail on one-touch contracts, and how an SLV mixture model matches market prices.
- **Order book microstructure:** Why fixed-spread market makers are adversely selected during news events, and how Bayesian flow updates protect resting quotes.

An interactive zero-dependency browser cockpit is included at [`docs/index.html`](docs/index.html) (or run `make serve` to view locally at `http://localhost:8766`).

---

## 1. Live Market Findings

The analysis below uses real snapshots from Deribit (958 BTC options at $64,912 spot), Kalshi (`KXBTCD` and `KXBTC`), and Polymarket order books, captured in [`artifacts/real_live_bundle.json`](artifacts/real_live_bundle.json).

### The Nov 18 $64,500 Phantom Arbitrage

A naive scanner comparing Deribit options to Kalshi's `KXBTCD-26NOV1817-T64499.99` contract ($64,500 or above at 22:00 UTC) appears to find an immediate trading opportunity. Interpolating digital survival probabilities between Deribit's Nov 18 and Nov 19 expiries yields a modeled probability of 66.70%, well above Kalshi's 61¢ / 62¢ screen price. Even after accounting for Kalshi's 200 bps taker fee, the scanner signals a 270 bps edge.

In live execution, this edge does not exist:

1. **Convexity and variance-time interpolation:** Digital option survival $P(S_T > K) = \Phi(d_2)$ is nonlinear in total variance $w = \sigma^2 T$. Linearly blending probabilities across dates averages endpoints in probability space rather than solving the heat equation in variance space. Furthermore, BTC volatility is not evenly distributed across the day. Deribit perpetual tape data shows that 15:00 UTC (US equity open) generates 3.16x average hourly variance, while overnight Asian hours generate only 0.23x. Calibrating total variance along the empirical intraday variance curve moves fair value from 66.70% to 63.96%. After subtracting Kalshi's 200 bps taker fee, the net edge is -3.5 bps.
2. **Replication bounds from listed spreads:** Deribit inverse calls pay $\max(S_T - K, 0) / S_T$ in BTC, which settles to $\max(S_T - K, 0)$ in USD when converted at settlement. Constructing an inverse call spread on Deribit with strikes at $64,000 and $65,000 creates a USD payoff bounded by exchange fees. When crossing actual two-sided quotes on Deribit, the spread trades at 51.3¢ bid / 72.0¢ ask, wide enough to absorb any apparent discrepancy with Kalshi. There is no locked riskless arbitrage across matched strikes.

### Pricing Polymarket One-Touch Barriers with SLV

Polymarket's "Will Bitcoin dip to $K" contracts pay $1 if Binance 1-minute lows touch $K before expiration. Under the reflection principle with zero drift, an American one-touch probability is roughly 2.5x to 4.9x higher than a European digital put probability.

Evaluating 7 live Polymarket barrier contracts (strikes from $45k to $62.5k across November and December) shows that standard models miss market pricing:
- Flat ATM volatility (38.4% on Dec 25) prices the Dec $45k dip at 0.7¢, far below the market quote of 7.3¢ (660 bps root-mean-square error across the curve).
- Pure local volatility using SVI put-wing volatility (65.1%) overshoots in the other direction, pricing the contract at 12.6¢ (449 bps RMSE), because deterministic local volatility assumes spot encounters elevated wing volatility continuously along the entire path.

Blending ATM and wing volatility through a Stochastic-Local-Volatility (SLV) mixture $P_{\text{SLV}} = (1-\lambda) P_{\text{Flat}} + \lambda P_{\text{Wing}}$ yields a calibrated weight of $\hat{\lambda} = 0.613$. Incorporating the Broadie-Glasserman-Kou correction for 1-minute discrete sampling ($B_{\text{eff}} = B \exp(-0.5826\sigma\sqrt{\Delta t})$) cuts out-of-sample leave-one-out cross-validation error to 267 bps across the 7 live contracts (Dec $45k$ prices at 8.0¢ vs. 7.3¢ market).

A 7x17 stopping-time polytope solved in C++ confirms that pathwise monotonicity ($\min_{t \le T_{\text{Dec}}} S_t \le \min_{t \le T_{\text{Nov}}} S_t$) is satisfied across all contract pairs without arbitrage violations.

### Kalshi 50-Bracket Ask Overround & Adverse Selection

Kalshi's 50-bracket BTC market (`KXBTC-26NOV2017`) trades with a bid sum of $0.58 and an ask sum of $1.40. The 40% overround on the ask side is not caused by irrational market makers, but by minimum tick sizes on inactive wings. 

The 16 core brackets near the money trade at active quotes summing to $0.58 bid / $0.95 ask. The remaining 34 tail brackets trade at the exchange minimum tick of 1¢ to 2¢ with zero bids. Buying the entire tail costs 45¢ in asks plus 34¢ in rounded taker fees (79¢ total) for contracts whose Deribit implied probability is only 14.3%. This creates an 81.9% expected loss for retail takers sweeping the tail, while passive liquidity providers post 99¢ NO orders to capture edge while bearing bounded tail-jump risk.

Order flow on BTC-PERP also highlights the risk of fixed-spread quoting. Naive mean-reversion over 6-hour windows lost $365.50 per $1k traded during news-driven momentum periods. In order book simulations with competing passive queues:
- An Avellaneda-Stoikov quoting model lost $26.02, as it lowered bids to shed long inventory precisely while informed participants were buying on positive drift.
- A Glosten-Milgrom model with Bayesian flow updates and VPIN volume-synchronicity made +$11.39 by pulling stale quotes (202 cancels) and restricting maximum inventory to 66 contracts versus 152 for Avellaneda-Stoikov.

---

## 2. Risk Profiles & Greeks

The table below shows Greeks and stress scenarios for a 3-strike binary ladder ($62.75k, $65.25k, $67.75k) calibrated to Dec 25 Deribit SVI, compared to a book hedged with static vanilla call spreads:

| Metric / Scenario | Unhedged Binary Book | Hedged with Call Spreads | Risk Reduction | Structural Insight |
| :--- | :---: | :---: | :---: | :--- |
| **Spot Delta** ($ / +$1k) | +$5,336 | +$637 | 88.1% | Call spreads neutralize broad directional moves |
| **Digital Pin Gamma** ($ / ($1k)²) | Flips from +$711 to -$537 | Residual near strike | Sign flip at strike | Digital gamma changes sign at $K$, making exact hedging impossible |
| **Skew-Vanna** ($ / -0.05 $\rho$) | +$618 | +$82 | 86.8% | Digital contracts have minimal parallel vega at ATM, but high sensitivity to smile slope |
| **-12% Spot Crash with Skew** | -$47,439 | -$6,130 | 87.1% | Vanilla spreads protect against broad market drawdowns |
| **+10% Spot Squeeze** | +$9,030 | +$217 | 97.6% | Call spreads cap upside variance cleanly |
| **14-Hour Clock Gap (08Z to 22Z)** | -$51,151 | -$22,063 | 56.9% | Differing expiry times between exchanges leave intraday basis risk |
| **Terminal Pin Corridor (Spot = K - $150)** | -$51,151 | -$48,397 | 5.4% | Spreads settle near 48¢ while digitals settle to zero, leaving pin risk unhedged |
| **BRTI vs. Deribit 45 bps Basis** | -$2,718 | -$1,495 | 45.0% | Index settlement calculation differences introduce small basis risk |

---

## 3. C++20 Order Book & Performance Benchmarks

Measured on Apple Silicon arm64 (Release build with link-time optimization):

| Component | Benchmark Metric | Result | Design Notes |
| :--- | :--- | :--- | :--- |
| **Intrusive L3 Order Book** | Replay throughput | 44.8M msgs/sec (22.3 ns/msg) | 32-byte order nodes, two per cache line; contiguous pre-allocated arena |
| **Order Operations** | Cancel latency (p50 / p99) | 5.2 ns / 7.8 ns | Single-probe Fibonacci hashing with Knuth backward-shift deletion |
| | Modify latency (p50 / p99) | 2.6 ns / 5.2 ns | In-place volume reduction preserves queue position; increases lose priority |
| | Add latency (p50 / p99) | 10.4 ns / 26.1 ns | Constant-time BBO lookup via 64-bit `countl_zero` / `countr_zero` bitsets |
| **SVI Volatility Surface** | 200-strike density evaluation | 11.4 µs (57.1 ns/strike) | Hoisted surface parameters, closed-form Breeden-Litzenberger derivatives |
| **Frank-Wolfe Polytope** | 24x32 KL Bregman projection | 379.8 µs (19.9x vs. SciPy) | Stack-allocated scratch space, column-major layout, zero-log Newton starting point |

All order operations support post-only, IOC with partial fills, and atomic fill-or-kill depth checks without dynamic memory allocation on the hot path.

---

## 4. Controlled Walk-Forward Backtest

The walk-forward evaluation uses a 60-day causal window (Days 0–29 warmup, Days 30–89 out-of-sample) incorporating exchange fees (45 bps Polymarket, quadratic Kalshi), settlement clock-gap basis, queue competition, and depth slippage:

| Strategy / Benchmark | Out-of-Sample PnL | Sharpe | Sortino | Max Drawdown | Win Rate |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Combined Desk Model** | +$62,109.64 | 4.63 | 9.99 | $11,845.10 | 75.0% |
| **Sleeve A: SVI & BL Skew** | +$28,859.99 | 2.86 | 4.91 | $12,875.76 | 75.0% |
| *Benchmark: Naive Flat Black-Scholes* | -$84,564.56 | -4.33 | -4.86 | $100,862.70 | 15.0% |
| **Sleeve B: Frank-Wolfe Polytope Sizer** | +$28,863.66 | 2.49 | 5.08 | $8,467.02 | 31.7% |
| *Benchmark: Uncapped Top-of-Book Sizing* | -$261,688.50 | -3.24 | -4.08 | $261,688.50 | 8.3% |
| **Sleeve C: Glosten-Milgrom Market Maker** | +$4,385.99 | 3.68 | 5.51 | $2,011.39 | 70.0% |
| *Benchmark: Symmetric Midpoint Quoting* | -$92,138.05 | -39.26 | -14.74 | $92,138.05 | 1.7% |

The naive models lose money under real friction. Quoting symmetric midpoints without tracking flow toxicity leads to adverse selection during price jumps, and flat Black-Scholes systematically misprices wing probabilities.

---

## 5. Build & Verification

```bash
# Build C++20 engine and run all 22 invariant, pricing, and live-data tests
make test

# Run standalone C++ benchmarks (5M order book replay, SVI grid, Frank-Wolfe solver)
make bench

# Re-run full analysis pipeline and regenerate data bundles
make all

# Serve the interactive HTML5 cockpit locally
make serve
```

### Test Suite (`tests/`, 22/22 passing)
- `tests/test_lob_invariants.py`: FIFO queue priority, CME quantity modification rules, post-only, IOC partial fills, atomic FOK sweep semantics, and 120,000-operation order ID conservation across Knuth backward-shift deletions.
- `tests/test_svi_density.py`: Durrleman no-arbitrage conditions ($g(k) \ge 0$), calendar monotonicity, closed-form Breeden-Litzenberger parity against finite differences, risk-neutral density integration to 1, and first-moment martingale consistency.
- `tests/test_frank_wolfe_polytope.py`: Numerical parity against SciPy SLSQP ($<10^{-6}$ KL difference), separating-hyperplane arbitrage detection, and concavity in multi-level L2 depth sizing.
- `tests/test_glosten_milgrom_mm.py`: Martingale property of Bayesian posterior updates ($\mathbb{E}[\pi_{t+1} \mid \mathcal{F}_t] = \pi_t$), inventory-skew monotonicity, and quote adjustments under informed flow.
- `tests/test_walkforward_no_leakage.py`: Zero look-ahead leakage under future data corruption tests.
- `tests/test_live_empirical_bundle.py`: Verification of Kalshi fee formulas, live Deribit surface positivity, intraday variance curves, and absence of locked cross-venue arbitrages on real market snapshots.
- `tests/test_desk_greeks_and_slv.py`: Broadie-Glasserman-Kou barrier shift, call-spread replication bounds, pin gamma sign reversal, and out-of-sample error bounds on SLV calibration.

---

## 6. References & Documentation

- [Technical Interview Notes & Market Mechanics](docs/TRADER_MASTERCLASS_GUIDE.md): Mathematical derivations, risk-neutral density extraction, barrier corrections, and interview questions.
- [Resume Bullets & Cold Outreach Kit](docs/resume_and_cold_email_kit.md): Plain-English project bullets and email templates for trading desks.
