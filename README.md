# POLYSURFACE — C++20 Intrusive L3 LOB, Arbitrage-Free SVI Event Surface, Frank-Wolfe Polytope Arbitrage & Glosten-Milgrom Market Maker

**Institutional Cross-Market Volatility, Combinatorial Prediction-Market Arbitrage & Low-Latency Microstructure Engine** combining a zero-allocation `arm64` C++20 Intrusive L3 Limit Order Book (`24.0–25.4M msgs/sec`), Arbitrage-Free SVI + Breeden-Litzenberger digital pricing calibrated to empirical Deribit BTC option smiles vs Polymarket binaries, Away-Step/Pairwise Frank-Wolfe KL Bregman projection on a 24-contract $\times$ 32-state `BTC × FOMC` marginal polytope, and a Glosten-Milgrom Bayesian + VPIN + Queue-Reactive L3 Market Maker — complete with an interactive zero-CDN 5-tab trading cockpit & **Event/Vol Market-Making Seat Simulator** ([`docs/index.html`](docs/index.html) / [`dashboard/index.html`](dashboard/index.html)).

> **Live GitHub Pages Ready:** Enable **Settings → Pages → Deploy from branch (`main`) → `/docs`** on GitHub to host the live interactive 5-tab cockpit & Event/Vol Market-Making Seat game directly with zero backend required.

---

## Why This Architecture? (Replacing Toy LOB & Scanner Clichés)

Most student quant projects build either an isolated `std::map` C++ matching engine or a naive prediction-market `Yes + No < $1.00` scraper. Real options market makers and cross-asset prop desks (*Jane Street, Optiver, SIG, Citadel Securities, Five Rings, HRT, DRW, IMC, Jump, Wintermute, Cumberland, Kalshi*) operate across four coupled mathematical layers:

1. **Sub-Microsecond Cache-Aligned Intrusive L3 Microstructure:** Exchange books cannot allocate heap nodes or scan maps on the hot path. Polysurface packs `OrderNode` into **32 bytes** (2 per 64B cache line), indexes `16,384` ticks via **2-level 64-bit occupancy bitsets** (`std::countl_zero` / `std::countr_zero`), maintains a **zero-tombstone Fibonacci open-addressing map** with **Knuth Algorithm R backward-shift deletion**, enforces CME FIFO queue-priority rules on size modification, and replays **5,000,000 L3 events in `196.8–208.3 ms` (`24.01–25.40M msgs/sec`)** on Apple M1 `arm64`.
2. **Arbitrage-Free SVI + Breeden-Litzenberger Digital Skew Correction:** Pricing a digital contract $1_{\{S_T > K\}}$ with flat Black-Scholes $\Phi(d_2)$ ignores volatility smile slope $w'(k) = \partial w/\partial k$, mispricing binaries by **`200–720 bps`**. Polysurface calibrates a joint multi-expiry SVI surface enforcing Durrleman butterfly positivity ($g(k) \ge 0$), Roger Lee wing bounds ($b(1+|\rho|) < 2$), and calendar monotonicity ($w_{e+1} \ge w_e$), extracting exact closed-form Breeden-Litzenberger survival probabilities $\mathbb{Q}(S_T > K) = \Phi(d_2) - \frac{\phi(d_2) w'(k)}{2\sqrt{w}}$, Esscher $\mathbb{P}$-vs-$\mathbb{Q}$ drift tilts, settlement carry, oracle dispute haircuts (`35 bps`), and Deribit static call-spread replication bands.
3. **Combinatorial Marginal Polytope Arbitrage via Frank-Wolfe KL Bregman Projection:** Pairwise scanners miss multi-leg Fréchet-Hoeffding and partition constraints across correlated macro/crypto events. Using **Pairwise / Away-Step Frank-Wolfe** on a **24-contract $\times$ 32-state** (`8 BTC brackets × 4 FOMC outcomes`) polytope $\mathcal{M} = \operatorname{conv}(A)$, our C++20 solver converges **`19.35x` faster than `SciPy SLSQP`** (`1.17 ms` vs `22.66 ms`, **`1.23e-14`** KL objective parity) and constructs separating-hyperplane arbitrage bundles with guaranteed positive payoff across **all 32 atomic states** (`+48.25 bps/lot` floor on empirical dislocations), sized via a C++20 L2 depth-walk & partial-fill legging risk optimizer (`optimal N* = 2,153 lots`).
4. **Glosten-Milgrom Bayesian + VPIN + Queue-Reactive L3 Market Maker:** Naive symmetric mid-quoters get run over during informed catalyst sweeps. Our maker updates exact sequential Bayesian posteriors $\pi_t$, tracks rolling **VPIN** flow toxicity, widens and skews spreads via binary variance $4\pi_t(1-\pi_t)$, fires **queue-reactive toxic cancels (`268`/session)** inside the live C++20 `L3OrderBook`, and static-hedges excess inventory via SVI call spreads.

---

## Verified C++20 Native Benchmarks (`arm64` Apple Silicon)

Measured from [`artifacts/latest_results.json`](artifacts/latest_results.json) and `./build/polysurface_bench`:

| Kernel / Workload | Measured Latency | Throughput / Speedup | Architecture / Precision |
| :--- | :--- | :--- | :--- |
| **Intrusive L3 LOB 5M-Msg Replay** (`bench` / `pipeline`) | `39.37 ns/msg` (`41.65 ns/msg`) | **`25.40M msgs/sec`** (`24.01M` pipeline) | `32B OrderNode`, `2-lvl 64b CLZ/CTZ`, Knuth R |
| **L3 Op Latency (`p50 / p99`, `bench`)** | Add `13.0/28.6 ns`, Cancel `7.8/10.4 ns` | Modify `5.2/5.2 ns`, Match `13.0/26.1 ns` | Zero `malloc` hot path, FIFO priority |
| **SVI + BL 200-Strike Evaluation** (`bench` / `ctypes`) | `18.63 µs` (`71.77 µs` via Python loop) | `93.1 ns/strike` native | Closed-form $g(k)$, density & skew corr. |
| **Frank-Wolfe KL Bregman (`24×32`)** | `1,171.0 µs` vs `22,662.7 µs` (`SLSQP`) | **`19.35x` faster** than `SciPy SLSQP` | `1.23e-14` KL parity, gap `1.67e-7` (Std `6.85e-3`) |

---

## 60-Day Strictly Causal Walk-Forward OOS Results

Days `0..29` (`30` days) used strictly as initial causal warmup; all parameters re-calibrated strictly on trailing history `[0 .. d-1]` across OOS Days `30..89` (measured verbatim from [`artifacts/latest_results.json`](artifacts/latest_results.json)):

| Strategy Sleeve / Benchmark | 60d OOS PnL | Ann. Sharpe | Sortino | Max Drawdown | Win Rate | Profit Factor | Skewness |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Combined Desk Book (3 Sleeves)** | **`+$134,786.66`** | **`6.78`** | `22.39` | `$10,699.36` | `78.3%` | `5.05` | `+2.03` |
| **Sleeve A: SVI + BL Skew Arb** | **`+$85,284.71`** | **`4.93`** | `14.31` | `$12,173.17` | `86.7%` | `3.87` | `+2.48` |
| *Benchmark: Naive Flat-BS Digital* | `-$105,615.91` | `-5.89` | `-5.86` | `$112,067.05` | `8.3%` | `0.17` | `-2.28` |
| **Sleeve B: FW Polytope + L2 Sizer** | **`+$28,863.66`** | **`2.49`** | `5.08` | `$8,467.02` | `31.7%` | `2.29` | `+2.25` |
| *Benchmark: Naive Pairwise Scanner* | `+$1,104.42` | `2.19` | `10.00` | `$0.00` | `5.0%` | `20.00` | `+7.33` |
| *Benchmark: Naive Uncapped Top-of-Book* | `-$261,688.50` | `-3.24` | `-4.08` | `$261,688.50` | `8.3%` | `0.39` | `+0.74` |
| **Sleeve C: GM + VPIN + QR + SVI MM** | **`+$20,638.29`** | **`13.88`** | `31.15` | `$816.76` | `88.3%` | `7.27` | `-0.82` |
| *Benchmark: Naive Symmetric Mid MM* | `-$90,935.35` | `-33.31` | `-14.37` | `$90,935.35` | `1.7%` | `0.01` | `+0.34` |

### Empirical Validation & L3 Microstructure Highlights
- **3-Expiry Empirical Deribit BTC SVI Surface (`14d / 30d / 60d`)**: `min g(k) = 0.277 / 0.291 / 0.299 > 0` (`0` butterfly/calendar violations), `11.3–14.0 bps` IV RMSE, identifying `+185.8 to +278.8 bps` cross-market retail skew & lottery mispricings on 30d strikes (`artifacts/btc_options_pm_empirical.csv`).
- **24-Contract Empirical `BTC × FOMC` Lattice (`artifacts/pm_lattice_empirical.csv`)**: Away-Step Frank-Wolfe separates bid-ask quotes with **`+48.25 bps/lot`** minimum payout across **all 32 atomic states** and sizes optimal L2 bundle $N^* = \mathbf{2,153\text{ lots}}$ (`+$6.71` cluster EV before saturation).
- **C++20 L3 Catalyst Microstructure Session (`900` FIFO Events)**: `GM+VPIN+QR+SVI` earns **`+$33.22`** (`268` toxic cancels, `Max |Inv| = 68`) vs `Avellaneda-Stoikov` **`-$10.92`** (`Max |Inv| = 150`) and `Naive Symmetric Mid` **`-$45.45`** (`Max |Inv| = 160`).

---

## Quickstart, Live API Connector & Verification Suite (`15/15 OK`)

```bash
# Build C++20 shared library & run all 15 LOB, SVI, Frank-Wolfe, GM, and zero-leakage tests
make test

# Run standalone C++20 native arm64 benchmark (5M LOB replay, 200-strike SVI, 24x32 FW)
make bench

# Full pipeline: benchmarks + empirical calibration + 60d OOS backtest + generates docs/ & dashboard/
make all

# Serve interactive 5-tab cockpit & Event/Vol MM Seat Simulator at http://localhost:8766
make serve

# Optional: Fetch live public Deribit, Polymarket & Kalshi REST snapshots (requires internet)
make fetch-live
```

### Verification Suite (`tests/`, `15/15 OK`)
- [`tests/test_lob_invariants.py`](tests/test_lob_invariants.py): FIFO ordering, CME size-increase priority loss vs size-decrease preservation, post-only rejection, uncrossed BBO invariant, `120,000`-op random 64-bit ID conservation across Knuth R backward-shift deletes, `sizeof(OrderNode) == 32`, and multi-million msg/sec throughput.
- [`tests/test_svi_density.py`](tests/test_svi_density.py): Multi-expiry Durrleman $g(k) \ge 0$ and calendar monotonicity $w_{e+1} \ge w_e$, `<5e-5` closed-form BL parity vs 2nd finite difference $\partial^2 C/\partial K^2$, $\int q_{\mathbb{Q}}\,dK = 1.0$, $\mathbb{E}^{\mathbb{Q}}[S_T] = F_T$, and digital skew correction sign physics.
- [`tests/test_frank_wolfe_polytope.py`](tests/test_frank_wolfe_polytope.py): `<1e-6` KL parity vs `SciPy SLSQP`, exact partition sums, threshold monotonicity, Fréchet-Hoeffding bounds, strictly positive worst-case payout across all 32 states under arbitrage, and concave L2 legging sizing.
- [`tests/test_glosten_milgrom_mm.py`](tests/test_glosten_milgrom_mm.py): Exact Bayes posterior martingale invariance ($\mathbb{E}[\pi_{t+1} \mid \mathcal{F}_t] = \pi_t$), GM spread monotonicity in $\alpha$, inventory skew direction, and C++20 L3 toxic-flow outperformance over Naive Mid.
- [`tests/test_walkforward_no_leakage.py`](tests/test_walkforward_no_leakage.py): Corrupting future Days `60..89` violently (`5x` spot jumps, inverted books) yields exact **`0.0`** change across all 8 OOS sleeves on Days `30..59`.

- **Learn Every Equation & Pitch Script:** [`docs/TRADER_MASTERCLASS_GUIDE.md`](docs/TRADER_MASTERCLASS_GUIDE.md)
- **Tailored Resume Bullets & Cold Emails:** [`docs/resume_and_cold_email_kit.md`](docs/resume_and_cold_email_kit.md)
