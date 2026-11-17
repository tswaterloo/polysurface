# POLYSURFACE Trader Masterclass & Technical Interview Guide (Written for Tanush)

Everything in `Polysurface` maps directly onto **Waterloo Electrical Engineering (digital logic, cache architecture, calculus, circuits/probability)**, **poker/Bayesian EV intuition**, and **real institutional options & prediction-market desk mechanics**. Master every equation below so you can walk an interviewer from Jane Street, Optiver, SIG, Citadel Securities, HRT, Jump, or Wintermute through all four layers on a whiteboard.

---

## 1. Pillar 1 — Waterloo Digital Logic & Memory Architecture → Sub-Microsecond C++20 L3 LOB

Most student "C++ LOB" repos use `std::map<double, std::list<Order>>` + `std::unordered_map<uint64_t, iterator>`, triggering `malloc`/`free` syscalls, pointer chasing across heap pages, and tree rebalancing on every quote update. Here is why our [`cpp/src/lob_engine.cpp`](../cpp/src/lob_engine.cpp) hits **`25.40M msgs/sec` (`39.37 ns/msg`)** on Apple Silicon M1 (`arm64`):

1. **Intrusive `32-byte` `OrderNode` Pool (`static_assert(sizeof(OrderNode) == 32)`):**
   Every resting order is pre-allocated once inside a contiguous `std::vector<OrderNode>` using `int32_t prev_idx, next_idx` array indices instead of 64-bit pointers. Two `OrderNode` structs pack cleanly into a single **64-byte CPU cache line**. Zero `new`/`delete` occurs during trading.
2. **2-Level 64-Bit Hierarchical Occupancy Bitset (`16,384` Price Ticks):**
   Think of priority encoders in ECE digital logic! Level 1 has `256` `uint64_t` words (`256 × 64 = 16,384` ticks); Level 0 has `4` `uint64_t` summary words (`4 × 64 = 256` words).
   - Highest Bid = `63 - std::countl_zero(...)` (`CLZ` ARM instruction, 1 cycle!).
   - Lowest Ask = `std::countr_zero(...)` (`CTZ`/`RBIT+CLZ` ARM instruction, 1 cycle!).
   Finding the new BBO when a level empties takes ~2 nanoseconds with zero loops over empty price ticks.
3. **Zero-Tombstone Open-Addressing Map + Knuth Algorithm R Backward-Shift Deletion:**
   Standard open-addressing hash tables leave *tombstones* on `cancel()`, which silently poison probe chains after millions of cancels. Using **Fibonacci hashing** (`order_id * 11400714819323198485ULL`) and **Knuth Algorithm R cyclic backward-shift deletion** (`((j - r) & mask) >= ((j - i) & mask)`), cancelling 95% of orders keeps average probe length near `1.0` forever (`Cancel p50 = 7.8 ns`, `Modify p50 = 5.2 ns`).
4. **Realistic CME / Kalshi Queue-Priority Rule:**
   In [`modify_qty`](../cpp/src/lob_engine.cpp#L483-L526), shrinking `new_qty <= old_qty` updates the node in-place **preserving FIFO queue priority**, while increasing `new_qty > old_qty` unlinks and moves the order to the tail of `PriceLevel` (**losing FIFO priority**).

---

## 2. Pillar 2 — Volatility Smile Physics → SVI & Breeden-Litzenberger Digital Pricing

### Why Flat Black-Scholes $\Phi(d_2)$ Fails on Prediction Markets
In standard Black-Scholes, a binary call paying $\$1$ if $S_T > K$ has undiscounted price $\Phi(d_2)$. Why is that wrong whenever options have volatility skew?
Because a digital call is the **negative strike derivative** of a vanilla call:
$$\mathbb{Q}(S_T > K) = -\frac{\partial C_{\text{undisc}}(K, T)}{\partial K} = -\frac{\partial C_{\text{BS}}(K, w(k))}{\partial K} - \underbrace{\frac{\partial C_{\text{BS}}}{\partial \sigma}\frac{\partial \sigma}{\partial K}}_{\text{Vega} \times \text{Skew Slope}}$$
Under **Raw SVI** total implied variance $w(k) = a + b\big(\rho(k - m) + \sqrt{(k - m)^2 + \sigma^2}\big)$ where $k = \ln(K/F_T)$:
- **Exact Digital Skew Correction:**
  $$\mathbb{Q}(S_T > K) = \Phi(d_2(k)) - \frac{\phi(d_2(k))\,w'(k)}{2\sqrt{w(k)}}$$
  Notice the sign! When downside crypto/equity puts trade at higher IV than upside calls (**negative skew**, $w'(k) < 0$), $-\frac{\phi(d_2)w'(k)}{2\sqrt{w}} > 0$ — meaning the true risk-neutral digital probability near ATM is **HIGHER** than flat Black-Scholes $\Phi(d_2)$! (Why? Because as $K$ increases, implied vol drops, so $C(K+\Delta K)$ falls faster than constant-vol BS predicts, making the call spread $(C(K-\Delta K)-C(K+\Delta K))/(2\Delta K)$ **more valuable**!)
- **Exact Risk-Neutral Density & Durrleman No-Arbitrage Condition:**
  Differentiating once more ($\partial^2 C/\partial K^2 \ge 0$) yields the closed-form **Gatheral-Jacquier / Durrleman** density:
  $$q_{\mathbb{Q}}(K) = \frac{\phi(d_2(k))}{K\sqrt{w(k)}}\,g(k), \qquad g(k) = \left(1 - \frac{k w'(k)}{2w(k)}\right)^2 - \frac{(w'(k))^2}{4}\left(\frac{1}{w(k)} + \frac{1}{4}\right) + \frac{w''(k)}{2} \ge 0$$
  Our [`calibrate_svi_surface`](../src/polysurface/svi_surface.py) also enforces **Roger Lee's wing bound** $b(1+|\rho|) < 2$ and **calendar monotonicity** $w_{e+1}(k) \ge w_e(k)$, guaranteeing **0 static butterfly or calendar arbitrage violations** (`min g(k) = 0.277–0.299` across `14d/30d/60d` empirical Deribit slices).
- **Real Cross-Market Frictions (Why You Can't Just Trade Raw $\mathbb{Q}$):**
  1. **Physical $\mathbb{P}$ vs Risk-Neutral $\mathbb{Q}$:** Options embed crash risk premia; [`compute_physical_survival_esscher`](../src/polysurface/svi_surface.py#L168) applies an Esscher power tilt $q_{\mathbb{P}}(K) \propto (K/F_T)^\eta q_{\mathbb{Q}}(K)$ with $\eta = (\mu_{\mathbb{P}} - r)/\sigma_{\text{ATM}}^2$.
  2. **Collateral Carry & Oracle Haircut:** Locking USDC in a binary forfeits risk-free yield $e^{-(r_{\text{fund}} - r_{\text{pm}})T}$ and faces optimistic-oracle dispute tail risk (`35 bps`).
  3. **Pin Risk & 4h Settlement Basis:** Deribit BTC options expire at **08:00 UTC**, while Polymarket/Kalshi binaries often settle on **12:00 UTC** spot indices using discrete `~7.5%` call-spread strike spacing — creating real pin and basis risk captured directly in our 60d OOS backtest (**`+$85,284.71`, `4.93` Sharpe** vs Naive Flat-BS **`-$105,615.91`, `-5.89` Sharpe**).

---

## 3. Pillar 3 — Convex Polytope Geometry → Frank-Wolfe KL Bregman Arbitrage

Suppose a venue lists `24` binary contracts across `8` BTC price brackets and `4` FOMC decisions (`32` mutually exclusive atomic states). Let $A \in \{0,1\}^{24 \times 32}$ be the contract payoff matrix. Any arbitrage-free mid price vector $\boldsymbol{\mu}$ must lie inside the **Marginal Polytope**:
$$\mathcal{M} = \operatorname{conv}\big(\{A_{\cdot, \omega}\}_{\omega=1}^{32}\big) = \{A\mathbf{p} : \mathbf{p} \in \Delta^{31}\}$$
which automatically enforces every **partition sum (`=1`)**, **cumulative monotonicity**, and **Fréchet-Hoeffding bound** ($\max(0, p_A + p_B - 1) \le p_{A\cap B} \le \min(p_A, p_B)$) simultaneously!

- **KL Bregman Projection (`solve_fw_kl_bregman`):**
  Finds the coherent distribution $\mathbf{p}^* \in \Delta^{31}$ minimizing Bernoulli KL divergence $D_{\text{BER}}(\boldsymbol{\mu}\,\|\,\mathbf{q})$. Instead of building an expensive $O(S^3)$ Hessian barrier, **Pairwise / Away-Step Frank-Wolfe** solves only a linear argmin over the 32 columns of $A$ at each step (via exact 1D Newton line search) and directly shifts probability mass from the worst active vertex $s_{\text{away}}$ to $s_{\text{fw}}$ — avoiding standard FW zig-zagging (`gap = 1.67e-7` vs `6.85e-3` for Standard FW, **`19.35x` faster than `SciPy SLSQP`** with `1.23e-14` KL parity!).
- **Separating-Hyperplane Bid-Ask Arbitrage (`solve_fw_bidask_arb`):**
  Projecting $\mathcal{M}$ onto the observable bid-ask box $[\mathbf{q}^{\text{bid}}, \mathbf{q}^{\text{ask}}]$ by minimizing $\frac{1}{2}\|\boldsymbol{\mu} - \operatorname{clip}(\boldsymbol{\mu}, \mathbf{q}^{\text{bid}}, \mathbf{q}^{\text{ask}})\|_2^2$ yields $\boldsymbol{\delta} = \boldsymbol{\mu}^* - \operatorname{clip}(\boldsymbol{\mu}^*, \mathbf{q}^{\text{bid}}, \mathbf{q}^{\text{ask}})$. By the **Separating Hyperplane Theorem**, whenever $\boldsymbol{\delta} \ne \mathbf{0}$, executing bundle $\boldsymbol{\delta}$ guarantees **strictly positive net payout $\Pi_\omega(\boldsymbol{\delta}) > 0$ in EVERY ONE of the 32 atomic states** (`+48.25 bps/lot` floor on the empirical dataset!).
- **L2 Depth & Partial-Fill Legging Risk (`size_arb_bundle_l2`):**
  Why did Naive Uncapped Arb lose **`-$261,688.50` (`-3.24` Sharpe)** while our FW + L2 Sizer earned **`+$28,863.66` (`2.49` Sharpe)**? Because blasting `20,000` lots exhausts L2 book levels and creates non-linear partial-fill race risk (`p_miss`), turning unhedged legs into toxic directional exposure! Sizing right at the concave Net EV peak ($N^* = 2,153$ lots on empirical depth) preserves clean alpha.

---

## 4. Pillar 4 — Bayes' Rule & Poker EV → Glosten-Milgrom Queue-Reactive MM

Imagine making markets on a coin flip whose true outcome $V \in \{0, 1\}$ is known to an informed fraction $\alpha_t$ of traders with signal accuracy $\psi$:
1. **Exact Sequential Bayesian Posterior (Martingale):**
   $$\pi_{t+1} = \mathbb{P}(V=1 \mid \text{Trade}_t) = \frac{\pi_t\,\mathbb{P}(\text{Trade}_t \mid V=1)}{\pi_t\,\mathbb{P}(\text{Trade}_t \mid V=1) + (1-\pi_t)\,\mathbb{P}(\text{Trade}_t \mid V=0)}$$
   In [`test_glosten_milgrom_mm.py`](../tests/test_glosten_milgrom_mm.py), we prove $\mathbb{E}[\pi_{t+1} \mid \mathcal{F}_t] = \pi_t$ to `<1e-9`.
2. **Regret-Free Adverse-Selection Quotes + Online VPIN:**
   If a trader lifts your ask, they may be informed (`E[V | Buy] > \pi_t`). Setting `Ask_GM >= E[V | Buy]` and `Bid_GM <= E[V | Sell]` guarantees zero expected loss against informed flow on average, while rolling **VPIN** (`|V_buy - V_sell| / V_bucket`) dynamically scales $\hat{\alpha}_t$ during catalyst bursts and triggers **queue-reactive cancels (`268`/session)** before stale quotes get run over.
3. **Binary Variance Inventory Skew (`4π(1-π)`):**
   Unlike linear assets with constant $\sigma^2$, a binary contract's variance $\pi_t(1 - \pi_t)$ peaks at `0.50` and vanishes near `0.00` or `1.00`. Scaling inventory skew by `4π(1-π)` aggressively flattens risk near 50/50 uncertainty without over-skewing near certainty (`Max |Inv| = 68` vs `160` Naive; `+$20,638` vs `-$90,935` Naive OOS).

---

## 5. Interview Pitch Scripts (Memorize Word-for-Word)

### 30-Second Pitch (Coffee Chat / Networking)
> *"I built **Polysurface** in C++20 and Python to connect options volatility surfaces with prediction-market microstructure. At the core is a cache-aligned intrusive L3 order book using `32B` preallocated nodes, 2-level 64-bit `clz/ctz` bitsets, and Knuth backward-shift hashing that replays **25.4M messages/sec** on Apple Silicon. On top of it, I built three zero-leakage strategies: arbitrage-free SVI Breeden-Litzenberger digital pricing vs vanilla call spreads, Pairwise Frank-Wolfe KL Bregman arbitrage across a 24×32 macro-crypto polytope (**19.4x faster than SciPy SLSQP**), and a Glosten-Milgrom + VPIN queue-reactive market maker—generating **`+$134.8k` (`6.78` Sharpe)** across 60 walk-forward OOS days while every naive benchmark loses money."*

### 2-Minute Screen Walkthrough
1. **Low-Latency L3 Engine (30s):** `32B OrderNode`, `16,384`-tick 2-level bitsets (`1-cycle clz/ctz`), zero-tombstone Knuth R backward-shift hash table (`7.8 ns` cancel, `5.2 ns` modify, `25.4M msgs/sec`), CME size-increase FIFO priority loss.
2. **SVI + Breeden-Litzenberger (35s):** Explain why $\Phi(d_2)$ is biased by $-\frac{\phi(d_2)w'(k)}{2\sqrt{w}}$ under smile skew, how Durrleman $g(k) \ge 0$ & Roger Lee bounds eliminate static arbitrage, and why static `7.5%` Deribit call spreads + 4h settlement basis risk explain real OOS variance (`4.93` Sharpe vs `-5.89` Flat-BS).
3. **Frank-Wolfe Marginal Polytope (30s):** Explain $A \in \{0,1\}^{24\times 32}$, why Pairwise/Away-Step FW beats standard FW (`1.67e-7` vs `6.85e-3` gap) and SLSQP (`19.4x`), how Separating-Hyperplane trades guarantee positive payout in all 32 states (`+48.3 bps` floor), and why L2 legging concavity destroys Naive Uncapped Arb (`-$261.7k`).
4. **Glosten-Milgrom + Verification (25s):** Explain sequential Bayes martingale, VPIN queue-reactive cancels (`268`/session), `4π(1-π)` binary inventory skew, and zero-leakage tests (`0.0` bit-for-bit diff under `5x` future corruption).

---

## 6. Hard Interview Follow-Up Q&As
1. **Q: Why does negative equity/crypto skew ($w'(k) < 0$) make an ATM digital call worth MORE than $\Phi(d_2)$, not less?**
   *A:* A digital call is the limit of a tight call spread $\frac{C(K-\Delta K) - C(K+\Delta K)}{2\Delta K}$. When IV slopes downward ($w'(k) < 0$), you buy the lower strike at *higher* IV and sell the upper strike at *lower* IV—so the skew adds positive value $-\frac{\phi(d_2)w'(k)}{2\sqrt{w}} > 0$!
2. **Q: Why use Knuth Algorithm R backward-shift deletion instead of tombstones in your order ID hash table?**
   *A:* High-frequency order books cancel ~90–95% of resting orders. Tombstones accumulate until every lookup scans across dead slots, degrading $O(1)$ into $O(N)$ or forcing pause-the-world rehashes. Backward-shift deletion shifts downstream entries back toward their home bucket whenever `((j-r)&mask) >= ((j-i)&mask)`, keeping probe chains short permanently with zero heap work.
3. **Q: Why did Standard Frank-Wolfe stall at `6.85e-3` duality gap while Pairwise/Away-Step FW hit `1.67e-7`?**
   *A:* When the Bregman optimum lies on a lower-dimensional face of the 32-vertex simplex, standard FW steps always pull toward one vertex `(1-γ)p + γ e_fw`, slowing sublinearly ($O(1/k)$) as it zig-zags across active corners. Shifting mass directly from the worst active vertex $s_{\text{away}} \to s_{\text{fw}}$ preserves the optimal face and achieves linear convergence.
4. **Q: Why doesn't your Glosten-Milgrom hedge always lock in zero-variance profits?**
   *A:* In real cross-market catalyst jumps, liquid Deribit options reprice faster than retail prediction markets (`0.74 * mid + 0.26 * V_true`). Hedging inventory *after* being picked off by an informed sweep locks in adverse-selection slippage—which is why preventing fills first via VPIN + queue-reactive cancels (`268` cancels/session) is just as critical as hedging!

---

## 7. Codebase Map
- **C++20 Kernels ([`cpp/`](../cpp/)):** [`lob.hpp`](../cpp/include/polysurface/lob.hpp), [`lob_engine.cpp`](../cpp/src/lob_engine.cpp), [`svi_surface.cpp`](../cpp/src/svi_surface.cpp), [`frank_wolfe_arb.cpp`](../cpp/src/frank_wolfe_arb.cpp), [`c_api.cpp`](../cpp/src/c_api.cpp), [`bench_main.cpp`](../cpp/src/bench_main.cpp).
- **Python Engines ([`src/polysurface/`](../src/polysurface/)):** [`native.py`](../src/polysurface/native.py), [`svi_surface.py`](../src/polysurface/svi_surface.py), [`combinatorial_arb.py`](../src/polysurface/combinatorial_arb.py), [`market_maker.py`](../src/polysurface/market_maker.py), [`data_connector.py`](../src/polysurface/data_connector.py), [`simulator.py`](../src/polysurface/simulator.py), [`backtest.py`](../src/polysurface/backtest.py), [`run_pipeline.py`](../src/polysurface/run_pipeline.py), [`export_dashboard.py`](../src/polysurface/export_dashboard.py).
- **Verification ([`tests/`](../tests/)):** 5 invariant suites (`15/15` passing).
- **Interactive 5-Tab Cockpit:** [`docs/index.html`](index.html) & [`dashboard/index.html`](../dashboard/index.html).
