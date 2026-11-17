# POLYSURFACE — C++20 Intrusive L3 LOB, Arbitrage-Free SVI Event Surface, Frank-Wolfe Polytope Arbitrage & Glosten-Milgrom Market Maker

**Institutional Cross-Market Volatility, Combinatorial Prediction-Market Arbitrage & Low-Latency Microstructure Engine** combining a zero-allocation `arm64` C++20 Intrusive L3 Limit Order Book (`34.5–35.9M msgs/sec`), Arbitrage-Free SVI + Breeden-Litzenberger digital pricing validated on **live mainnet Deribit BTC option smiles (`958` options @ `$64,912.18`) vs live Kalshi (`KXBTCD`/`KXBTC`) & Polymarket CLOB order books**, Pairwise/Away-Step Frank-Wolfe KL Bregman projection on marginal polytopes (`20.2x` faster than `SciPy SLSQP`), and a Glosten-Milgrom Bayesian + VPIN + Queue-Reactive L3 Market Maker — complete with a live tape recorder (`make record-live`) and a zero-CDN 5-tab interactive cockpit + **Event/Vol Market-Making Seat Simulator** ([`docs/index.html`](docs/index.html) / [`dashboard/index.html`](dashboard/index.html)).

> **Live GitHub Pages Ready:** Enable **Settings → Pages → Deploy from branch (`main`) → `/docs`** on GitHub to host the live interactive 5-tab cockpit & Event/Vol Market-Making Seat game directly with zero backend required.

---

## Live Mainnet Validation (`Deribit × Kalshi × Polymarket`, Captured `2026-11-17T23:31:56Z`)

Run via [`src/polysurface/live_market_study.py`](src/polysurface/live_market_study.py) (`make fetch-live` / `make record-live`), saved in [`artifacts/real_live_bundle.json`](artifacts/real_live_bundle.json):

- **Live Deribit Multi-Expiry SVI Surface (`958` live BTC options, Index `$64,912.18`):** Calibrated 5 term-structure expiries (`18NOV26` `0.35d`, `19NOV26` `1.35d`, `21NOV26` `3.35d`, `25DEC26` `37.35d`, `26MAR27` `128.35d`) with **0 butterfly or calendar violations** (`min g(k) = 0.179–0.369`, `21NOV26` IV RMSE `62.3 bps`).
- **Live Deribit SVI-BL vs Live Kalshi `KXBTCD` / `KXBTC` Contracts (Net of Kalshi Quadratic Fee $\lceil 0.07 \cdot C \cdot P(1-P) \rceil$):**
  - `KXBTCD-26NOV2017-T64999.99` (`$65,000 or above` Nov 20): Kalshi quote **`0.500 / 0.510`**. Flat BS gives `0.4809`, **Live Digital Skew Correction adds `+214 bps`**, yielding **BL Fair `0.5024`** (dead inside Kalshi's live spread!).
  - `KXBTCD-26NOV1817-T64499.99` (`$64,500 or above` Nov 18): Kalshi quote **`0.610 / 0.620`**, BL Fair **`0.6645`** (`+385 bps` skew correction $\implies$ **`+244.6 bps`** net `BUY_YES` edge after `200 bps` fee).
- **Live Multi-Contract Marginal Polytopes & L3 Replay:**
  - **Kalshi `26NOV2017` Joint BTC (`25` Range + Threshold legs, `14` states):** C++20 Frank-Wolfe converges in **`124.3 µs`** (`l2_violation = 5.86e-10`, **`arb_found = False`** — proving Kalshi market makers maintain cross-contract range/threshold coherence inside fees).
  - **Polymarket Dec 2026 FOMC Partition (`5` mutually exclusive legs):** `sum_bids = 1.003` (`sum_asks = 1.019`), C++20 Frank-Wolfe detects **`+6.0 bps/unit` pre-gas bid excess** in **`31.5 µs`** and replays live CLOB depth (`300` bid $\times$ `404` / `330` ask $\times$ `10`) into `NativeL3OrderBook`.
- **Real 30-Day Hourly Tape Study (`721` hours of Deribit `BTC-PERPETUAL`, `$62,559–$84,785`, `42.7%` Realized Vol vs Polymarket Hourly History):**
  - **Skew-Adjusted Reflection-Principle Barrier Model** matches live Polymarket one-touch prices with **`r = 0.959`** (`304.6 bps` MAE on *"Will Bitcoin dip to $57,500 in November?"*, `392h`) and **`r = 0.850`** (`343.0 bps` MAE on *"Will Bitcoin dip to $45,000 by Dec 31?"*, `509h`, where naive `40%` ATM vol underprices the `7.3¢` market by `630 bps`!).
  - **Naive 6h Mean-Reversion Fading** suffers **`29.4%` hit rate (`-$365.50/$1k` over 68 real trades)**, empirically validating **Glosten-Milgrom informed drift toxicity** on prediction-market order flow.

---

## Verified C++20 Native Benchmarks (`arm64` Apple Silicon)

Measured from [`artifacts/latest_results.json`](artifacts/latest_results.json) and `./build/polysurface_bench`:

| Kernel / Workload | Measured Latency | Throughput / Speedup | Architecture / Precision |
| :--- | :--- | :--- | :--- |
| **Intrusive L3 LOB 5M-Msg Replay** (`pipeline` / `bench`) | `28.97 ns/msg` (`27.84 ns/msg`) | **`34.52M msgs/sec`** (`35.92M` bench) | `32B OrderNode`, `2-lvl 64b CLZ/CTZ`, Knuth R |
| **L3 Op Latency (`p50 / p99`, `pipeline`)** | Add `20.8/72.9 ns`, Cancel `5.3/18.3 ns` | Modify `2.6/7.8 ns`, Match `18.3/62.6 ns` | Zero `malloc` hot path, FIFO priority |
| **SVI + BL 200-Strike Evaluation** (`bench` / `ctypes`) | `15.44 µs` (`39.81 µs` via Python loop) | `77.2 ns/strike` native | Closed-form $g(k)$, density & skew corr. |
| **Frank-Wolfe KL Bregman (`24×32`)** | `548.9 µs` vs `11,087.5 µs` (`SLSQP`) | **`20.20x` faster** than `SciPy SLSQP` | `1.23e-14` KL parity, gap `1.67e-7` (Std `6.85e-3`) |

---

## 60-Day Controlled Regime-Switching Walk-Forward Ablation

> **Methodology Note:** In addition to the live mainnet snapshot & 721h real hourly tape validation above, this controlled synthetic regime-switching ablation (Days `0..29` causal warmup, Days `30..89` strictly causal OOS) isolates *why* each naive approximation fails under skew shifts, L2 legging risk, and toxic bursts. Measured verbatim from [`artifacts/latest_results.json`](artifacts/latest_results.json):

| Strategy Sleeve / Naive Benchmark | 60d Ablation PnL | Ann. Sharpe | Sortino | Max Drawdown | Win Rate | Profit Factor | Skewness |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Combined Desk Book (3 Sleeves)** | **`+$135,008.17`** | **`6.79`** | `22.43` | `$10,564.53` | `78.3%` | `5.08` | `+2.03` |
| **Sleeve A: SVI + BL Skew Arb** | **`+$85,495.87`** | **`4.94`** | `14.35` | `$12,172.54` | `86.7%` | `3.89` | `+2.48` |
| *Benchmark: Naive Flat-BS Digital* | `-$105,670.12` | `-5.89` | `-5.86` | `$112,087.39` | `8.3%` | `0.17` | `-2.28` |
| **Sleeve B: FW Polytope + L2 Sizer** | **`+$28,863.66`** | **`2.49`** | `5.08` | `$8,467.02` | `31.7%` | `2.29` | `+2.25` |
| *Benchmark: Naive Pairwise Scanner* | `+$1,104.42` | `2.19` | `10.00` | `$0.00` | `5.0%` | `20.00` | `+7.33` |
| *Benchmark: Naive Uncapped Top-of-Book* | `-$261,688.50` | `-3.24` | `-4.08` | `$261,688.50` | `8.3%` | `0.39` | `+0.74` |
| **Sleeve C: GM + VPIN + QR + SVI MM** | **`+$20,648.63`** | **`13.89`** | `31.24` | `$816.80` | `88.3%` | `7.30` | `-0.81` |
| *Benchmark: Naive Symmetric Mid MM* | `-$90,935.36` | `-33.31` | `-14.37` | `$90,935.36` | `1.7%` | `0.01` | `+0.34` |

---

## Quickstart, Live Tape Recorder & Verification Suite (`17/17 OK`)

```bash
# Build C++20 shared library & run all 17 invariant, calibration, live-bundle & zero-leakage tests
make test

# Run standalone C++20 native arm64 benchmark (5M LOB replay, 200-strike SVI, 24x32 FW)
make bench

# Full pipeline: benchmarks + empirical/live mainnet analysis + 60d ablation + generates docs/ & dashboard/
make all

# Serve interactive 5-tab cockpit & Event/Vol MM Seat Simulator at http://localhost:8766
make serve

# Fetch fresh live Deribit + Kalshi + Polymarket snapshots (requires internet)
make fetch-live

# Record continuous live cross-venue tape every 5 minutes to artifacts/live_tape.jsonl
make record-live INTERVAL=300
```

### Verification Suite (`tests/`, `17/17 OK`)
- [`tests/test_lob_invariants.py`](tests/test_lob_invariants.py): FIFO ordering, CME size-increase priority loss vs size-decrease preservation, post-only rejection, uncrossed BBO invariant, `120,000`-op random 64-bit ID conservation across Knuth R backward-shift deletes, `sizeof(OrderNode) == 32`, and multi-million msg/sec throughput.
- [`tests/test_svi_density.py`](tests/test_svi_density.py): Multi-expiry Durrleman $g(k) \ge 0$ and calendar monotonicity $w_{e+1} \ge w_e$, `<5e-5` closed-form BL parity vs 2nd finite difference $\partial^2 C/\partial K^2$, $\int q_{\mathbb{Q}}\,dK = 1.0$, $\mathbb{E}^{\mathbb{Q}}[S_T] = F_T$, and digital skew correction sign physics.
- [`tests/test_frank_wolfe_polytope.py`](tests/test_frank_wolfe_polytope.py): `<1e-6` KL parity vs `SciPy SLSQP`, exact partition sums, threshold monotonicity, Fréchet-Hoeffding bounds, strictly positive worst-case payout across all 32 states under arbitrage, and concave L2 legging sizing.
- [`tests/test_glosten_milgrom_mm.py`](tests/test_glosten_milgrom_mm.py): Exact Bayes posterior martingale invariance ($\mathbb{E}[\pi_{t+1} \mid \mathcal{F}_t] = \pi_t$), GM spread monotonicity in $\alpha$, inventory skew direction, and C++20 L3 toxic-flow outperformance over Naive Mid.
- [`tests/test_walkforward_no_leakage.py`](tests/test_walkforward_no_leakage.py): Corrupting future Days `60..89` violently (`5x` spot jumps, inverted books) yields exact **`0.0`** change across all 8 OOS sleeves on Days `30..59`.
- [`tests/test_live_empirical_bundle.py`](tests/test_live_empirical_bundle.py): Exact Kalshi quadratic fee $\lceil 0.07 \cdot C \cdot P(1-P) \rceil$ verification plus live mainnet `real_live_bundle.json` 5-slice SVI Durrleman positivity, Kalshi 25-leg joint BTC polytope, Polymarket Dec FOMC partition, and 721h Deribit hourly tape checks.

- **Learn Every Equation & Pitch Script:** [`docs/TRADER_MASTERCLASS_GUIDE.md`](docs/TRADER_MASTERCLASS_GUIDE.md)
- **Low-GPA Resume Strategy, Bullets & Cold Emails:** [`docs/resume_and_cold_email_kit.md`](docs/resume_and_cold_email_kit.md)
