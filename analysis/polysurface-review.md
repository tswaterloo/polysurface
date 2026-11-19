# Polysurface: deep review (tswaterloo/polysurface @ d24d746)

Reviewed 2026-11-18/19 at commit `d24d746` (`main`). Experiments ran on a local scratch clone; the scripts are in `analysis/evidence/polysurface/`. No project file was modified; this branch only adds the `analysis/` folder.
Hardware: AMD Ryzen AI 9 HX 370, Windows 11, MinGW-w64 g++ 13.2, CMake 3.29/Ninja, Python 3.14.7, numpy 2.5.3, scipy 1.18.1.

Legend: **CONFIRMED** means I verified it by running something or by direct computation. **LIKELY** means I reasoned it from the code or docs but did not run it.

---

## 1) What it actually is

Polysurface is roughly 2.4k lines of C++20 and about 4k lines of Python (plus a 1.8k-line HTML template), all written in one evening: six commits between 17:28 and 23:05 EST on 2026-11-17. It has four parts:

- **A real, correct C++ L3 limit order book.** It uses an intrusive index-linked node pool, a two-level bitset over 16,384 ticks, and open addressing with backward-shift deletion, behind a C ABI and ctypes bindings.
- **A one-shot snapshot.** One call to the public Deribit, Kalshi and Polymarket REST APIs was saved as `artifacts/real_live_bundle.json`. A Python analysis then fits SVI to Deribit mark IVs, prices Kalshi digitals and Polymarket "dip-to" one-touches, and computes a few marginal-polytope checks with a C++ Frank-Wolfe solver.
- **Synthetic experiments.** A 90-day synthetic "world" plus a walk-forward backtest and a toy market-making simulator.
- **Presentation layer.** A self-contained HTML dashboard (two identical copies) and two documents written for interviews and job outreach.

The engineering core (the LOB, the FW bid/ask separating-hyperplane solver, the SVI and Breeden-Litzenberger formulas, the one-touch formula, the Kalshi fee formula) is mostly **correct**. Where this report says the code is "correct", the differential test and the math checks below back it up.

The **headline findings are not reliable.** The "phantom arbitrage" number comes from an SVI optimizer that stopped at its iteration cap. Once that optimizer converges, the conclusion flips sign. The effect attributed to the "intraday variance curve" is about 3 bps of the 270 bps. The backtest Sharpe ratios come from a simulator that builds market quotes out of the strategy's own model. Many labels (SLV, local vol, VPIN, Avellaneda-Stoikov, "Jensen bias", "-3.5 bps", "Apple M1") either do not match what the code does or cannot be reproduced. On top of that, the docs and resume kit turn single-snapshot model output into claims like "proved" and "in live execution".

---

## 2) What works / genuinely good

- **The LOB is correct under a randomized differential test (CONFIRMED).** I wrote `lob_diff.cpp`, which compares `L3OrderBook` against a naive `std::map<price, deque>` reference book. It checked add (GTC, post-only, IOC, FOK, post-only+IOC rejection, id 0 for IOC/FOK, out-of-range prices, qty <= 0), cancel of unknown ids, modify (reduce keeps priority, increase goes to the tail, <= 0 cancels), market sweeps, full L2 snapshots (depth 64), queue position (qty ahead/behind), total volumes, live counts and reset. It ran four regimes of 400k ops each:
  - a dense crossing band;
  - the full tick range 0..16383, which exercises bitset word and group boundaries;
  - ids chosen so they all hash into 6 home slots around the table's wrap-around point, which stresses backward-shift deletion across slot 0;
  - a tiny 1,024-slot arena kept at exhaustion (about 1,003 live orders).

  Result: **0 mismatches over 1.6M ops**. It was also clean under `-fsanitize=undefined -fsanitize-undefined-trap-on-error -D_GLIBCXX_ASSERTIONS` (bounds-checked vectors). ASan is not available in this MinGW toolchain (`cannot find -lasan`).
- **Builds and tests pass.** It builds warning-free with `-Wall -Wextra -Wpedantic` (CONFIRMED). All 22 tests pass on Windows once the scratch copy of `native.py` gets the `.dll` fix described in section 5 (CONFIRMED, 20.5 s).
- **The math checks out:**
  - The SVI derivative, Durrleman g(k), B-L density `phi(d2)·g/(K·sqrt w)` and digital `N(d2) − phi(d2)·w'/(2·sqrt w)` (`cpp/src/svi_surface.cpp:451-475`) are correct. The test compares them against finite differences of the call price. This is real, non-trivial verification.
  - The zero-drift one-touch formula `N((ln(B/S)+½σ²T)/σ√T) + (S/B)·N((ln(B/S)−½σ²T)/σ√T)` (`live_market_study.py:1172`) is the correct driftless-martingale hitting probability.
  - The BGK constant 0.5826 and its sign (shifting a down-barrier away from spot) are right. It is just the wrong tool here; see section 3.
  - The Kalshi fee `ceil(0.07·C·P·(1−P)·100)/100` (`live_market_study.py:41-46`) matches Kalshi's published general taker fee.
  - The bid/ask FW solver (`frank_wolfe_arb.cpp:423-596`) is a correct separating-hyperplane construction. If `d = mu* − clip(mu*)` at the projection optimum, then `d·a_j − cost ≥ |d|²` for every state. So `arb_found` really does mean a positive payout in every state, before fees.
  - The KL-FW result matches SciPy SLSQP to 1.2e-14 (CONFIRMED from the artifact and in my rerun).
- **The live bundle appears to be a genuine capture (CONFIRMED as far as I can check):**
  - It has Deribit `usIn/usOut` microsecond stamps, all 958 `creation_timestamp`s within 34 ms of each other (23:31:56.251–.285 UTC), `testnet: false`, Deribit's duplicated first point in the historical-vol series, and a last perp candle at 23:00 that is still in progress.
  - The index ($64,912.18) agrees with the perp close ($64,934.5).
  - Kalshi tickers decode consistently (KXBTCD-26NOV1817 is 17:00 EST, i.e. 22:00 UTC).
  - My one allowed public fetch (`api.elections.kalshi.com/.../markets/KXBTCD-26NOV1817-T64499.99`, saved to `kalshi_one_fetch.json`) returned that exact market: strike 64,499.99, close 2026-11-18T22:00Z. It has since **settled NO at $62,240.20**.
- **Honest touches.** The resume kit tells the author *not* to put the simulated Sharpe ratios on the resume. The phantom-arb analysis does check real Deribit two-sided quotes, including Deribit's fee cap.

---

## 3) Critical issues (these invalidate headline results)

### C1. The "phantom arbitrage" conclusion (−3.5 bps) is an optimizer-non-convergence artifact; at convergence it flips to +103 bps BUY (CONFIRMED)

- `calibrate_svi_surface` jointly fits 30 parameters with L-BFGS-B at `maxiter: 220` (`svi_surface.py:146-152`). On the live bundle it stops with `success=False, nit=220, "TOTAL NO. OF ITERATIONS REACHED LIMIT", fun=4.004` (`a1.py`).
- Fit quality of the committed fits (`latest_results.json`): IV RMSE of **195, 52, 160, 147, 127 and 205 bps** across the 6 slices. Every slice has rho ≈ −0.155, which is where the optimizer started (x0 = −0.15).
- An unconstrained per-slice refit reaches 26 / 39 / 24 / 16 / 7.5 bps on the 19NOV through 26MAR slices (`a1.py`).
- **Same code, same data, different CPU:** my build gives a headline net edge of **−15.6 bps**, not −3.5, and naive 254 bps, not 270 (`a2.py`). Different hardware takes a different non-converged path.
- With the repo's **own** objective and constraints allowed to converge (`maxiter` raised; L-BFGS-B converges at nit = 3655, fun = 0.590), the headline contract becomes **bl_fair 0.6503, net +103 bps, signal BUY_YES**. Seven Kalshi strikes now flag BUY or SELL (`a3.py 20000`).
- So the claim "the arbitrage vanishes (−3.5 bps)" (README:24, resume kit:30/42, emails, masterclass:32) depends on stopping the optimizer at 220 iterations. Ex post the contract settled NO, so buying YES would have lost. But that is one outcome; it supports neither version.

### C2. The intraday variance curve explains about 3 bps of the 270 bps, not the move (CONFIRMED)

- README:24 and resume kit:42 say "Calibrating total variance along the empirical intraday variance curve moves fair value from 66.70% to 63.96%."
- In `_interp_svi_digital_v2` (`live_market_study.py:599-622`), the diurnal clock moves the interpolation weight only from **w_cal 0.5833 to w_theta 0.5784**. Re-running with a flat clock (all hourly weights = 1) gives 0.6381 against 0.6384 (`a4.py`).
- The entire drop comes from interpolating **SVI parameters instead of probabilities** (and from the poor short-dated fit). That is a separate effect, and the code calls it "jensen_bias_bps".
- The resume line "drops to −3.5 bps once total variance is interpolated along BTC's intraday activity curve (where 15:00 UTC carries 3.2x…)" is therefore false on the code's own numbers.

### C3. The "−3.5 bps net of 200 bps fee" uses a one-contract rounded fee; at any real size the code's own fair value gives +26 to +31 bps (CONFIRMED)

- `fee_1 = kalshi_taker_fee_usd(1, mid_p)` (`live_market_study.py:860`) is ceil(1.65¢) = 2¢. Per contract at P = 0.62 the fee is 2.00¢ for 1 contract, 1.70¢ for 10, and 1.65¢ for 100 or 1,000.
- With bl_fair = 0.6396 and the 62¢ ask, the net edge is **−3.5 / +26.5 / +31.5 / +31.5 bps** (`a4.py`).
- "Kalshi's 200 bps taker fee" (README:20,24) describes a quadratic, per-order-rounded fee as a flat rate.
- The same 1-lot rounding produces the "34¢ in rounded taker fees" and the "−81.9% EV" in the 50-bracket analysis (README:43): 34 one-contract orders at 1¢ each become 1¢ apiece.

### C4. Benchmark latency figures are clock-quantization artifacts (CONFIRMED)

- Latencies are timed over batches of 16 operations with `steady_clock` (`lob_engine.cpp:1008-1071`). The comment there even names the 24 MHz (41.67 ns) Apple timer.
- The committed numbers are exact tick multiples divided by 16: modify p50 2.625 = 42/16 (1 tick), cancel 5.1875 = 83/16 (2 ticks), p99 7.8125 = 125/16 (3 ticks), add 10.375 = 166/16 (4 ticks).
- On Windows (10 MHz QPC) every value I got was a multiple of 6.25 ns (100/16): 6.2, 12.5, 18.8, 25.0, 31.2.
- So "2.6 ns modify / 5.2 ns cancel" mean "1–2 timer ticks per 16 ops". The ops are also cache-hot: the code cancels the 16 orders it just added, in a book under 40k orders.

### C5. The walk-forward backtest is circular, so its Sharpe ratios (4.63, etc.) say nothing about markets (CONFIRMED)

- `simulator.py:113-118` builds PM quotes as `(1−lag)·BL_true + lag·BS_flat` from the *same SVI parameters* the strategy then calibrates, plus a hand-injected "longshot bias". It then draws outcomes from a spot process roughly consistent with that SVI.
- The lattice book injects fixed mispricings into contracts 19, 17, 9 and 21 on 78% of days (`simulator.py:143-152`), which is exactly what the FW detector is built to find.
- P&L is inflated by magic multipliers: `scale = 65.0` (`backtest.py:198`) and MM P&L ×35.2 (`backtest.py:286-287`).
- Each day books a 21-day binary as same-day P&L, so the returns overlap and the daily Sharpe is not meaningful.
- The test `test_credible_walkforward_ablation_sharpe_bounds` (`tests/test_desk_greeks_and_slv.py:51-61`) asserts the combined Sharpe sits between 2.0 and **5.5**. In other words, the test pins the result to a believable-looking band.
- README:85-99 calls this "Controlled Walk-Forward Backtest… under real friction" and never says the data is synthetic.
- The README table also leaves out the `naive_pairwise_arb` baseline, which was positive: +$1,104, Sharpe 2.19, max drawdown 0 (artifact).

### C6. The market-maker comparison (+$11.39 GM vs −$26.02 "Avellaneda-Stoikov") is rigged by design (CONFIRMED)

- Only mode 2 (GM) gets a hedge: it sells half its inventory near the sim's own mid whenever |inv| ≥ 70 (`lob_engine.cpp:1398-1409`). Of GM's $11.39, **$10.64 is hedge P&L**. With the hedge disabled, GM makes **−$9.59** (`mmvar/mm_main.cpp`).
- GM also wins **400/400 seeds** against AS. The outcome is structural, not an empirical finding.
- The hedge price leaks the true outcome: `opt_lead_mid = (1−lead_w)·mid + lead_w·v_true`, line 1401. The final mark is also partly the true outcome, `gap_w·v_true`, lines 1418-1420, with gap_w chosen from `alpha_true` and `seed % 3`. Setting lead_w = 0 actually *raises* GM's P&L to +17.25, so the leak does not inflate this particular result. It is still look-ahead in the design.
- Other behaviour depends on `seed % 3` and `seed % 4` (lines 1179, 1292, 1301, 1418).
- "Avellaneda-Stoikov" (mode 1) is just a linear inventory skew plus widening (lines 1204-1211). There is no reservation price γσ²(T−t) and no ln(1+γ/k) spread term.
- "VPIN" is |Σ last-30 trade signs| / 30. That is a trade-count order-imbalance measure, not volume-bucketed VPIN.

### C7. The "Order flow on BTC-PERP… lost $365.50 per $1k" claim describes a different computation (CONFIRMED)

- `_analyze_real_hourly_tape` (`live_market_study.py:1552-1569`) fades **Polymarket price histories** (2 dip contracts, 68 trades, 29% hit rate), with P&L in units of (Δp − 0.6¢)·1000.
- It does not use BTC-PERP order flow, does not identify "news-driven momentum periods" or "macro release days", and does not test fixed-spread quoting or inventory mean reversion.
- The text that misdescribes it: README:45, masterclass:128 ("On 721 hours of BTC tape data, naive inventory mean-reversion lost…"), resume kit:61 ("Measured adverse selection on 721 hours of BTC trade data…").
- The companion "barrier" strategy also lost money (−3.5, 6 trades), and that is not reported.
- `spot_now = btc_px[idx]` is the *close* of the candle that started before the PM timestamp (lines 1540-1542). That leaks up to 1 h of future BTC price into the signal (LIKELY minor impact).

---

## 4) Contradictions table

| Claim | Where | Reality | Evidence |
|---|---|---|---|
| 35M msg/s | GitHub repo description | 44.8M in the artifact and README; history goes 25.4M → 35.9M → 47.8M → 44.8M within 6 h | `gh repo view`; `git show <c>:README.md` per commit |
| 44.8M msg/s "on Apple Silicon / M1" | README:70,74, resume kit:32,51, email 2 | Not reproducible here. I measured 37.6–39.7M on a Ryzen AI 9 HX 370. The pipeline reports the **max of 2 runs** (`run_pipeline.py:48-49`). 17.5% of messages are cheap misses (40% of cancels and modifies target ids already filled) | `bench_static.exe` ×3; `bench_audit.cpp` |
| Add p99 26.1 ns | README:77 | Artifact says 23.44 ns | `latest_results.json` `add_p99_ns` |
| SVI 200 strikes 11.4 µs (57.1 ns/strike) | README:78 | Artifact says 28.7 µs (143 ns). I measured 29–33 µs in the C++ bench | artifact `svi_200_us`; bench output |
| FW 379.8 µs, "parity <1e-6" / "<1e-14" | README:79,122; masterclass:166 | The time is correct, but FW **never converges**: 500/500 iterations, gap 1.7e-7 > tol 1e-9. The speedup compares a C++-internal timer with SciPy wall time including Python callbacks | artifact `fw_away_iters: 500` |
| "25-leg Kalshi polytope in 89 µs" | masterclass:166 | Artifact says 62.7 µs | `kalshi_btc_polytope.fw_elapsed_us` |
| Bench banner "Apple Silicon / arm64"; dashboard "Apple M1 arm64" | `bench_main.cpp:12`, `export_dashboard.py:495` | Hard-coded strings, printed on x86 too | run output |
| 15:00 UTC = "US equity open" | README:24, masterclass:30 | In November the US open is 14:30 UTC (hour-14 bucket, weight 3.00). Hour 15 is 15–16 UTC. The dashboard says "Peak 14–15 UTC" (`export_dashboard.py:366`) | artifact hourly weights |
| "Overnight Asian hours only 0.23x" | README:24, masterclass:30 | The 0.23x troughs are **10 UTC and 19 UTC** (Europe morning, US afternoon). Hour **02 UTC** (Asia) is 3.13x, the second-highest | artifact `hourly_weights` |
| "3.16x" peak at hour 15 | README, resume kit, emails | Based on 30 samples per hour. The largest single hour is 44% of hour 15's variance. Bootstrap: P(peak = 15) = 0.35, 90% CI for the weight [1.29, 5.48] | `a4.py` |
| Fair value moves 66.70% → 63.96% because of the intraday curve | README:24 | The curve contributes about 3 bps (see C2) | `a4.py` |
| Net edge −3.5 bps; "proved" / "in live execution this edge does not exist" | README:22-24, resume kit:30,42 | Optimizer-dependent: −15.6 bps on my build, +103 bps at convergence. No execution happened. Neighbouring strikes in the artifact itself flag BUY_YES (T64249.99: +68.7 bps) | C1; artifact `cross_venue_btc_matches` |
| "Kalshi's 200 bps taker fee" | README:20,24, dashboard:1626 | Quadratic fee; 1.65¢ per contract at P = 0.62 for ≥100 contracts | C3 |
| One-touch is "2.5x–4.9x" a European digital "under the reflection principle" | README:29 | The reflection principle gives about 2x. 2.48–4.95 is the **market price / BL put** ratio (`bowie_carr_ratio`). Masterclass:54 instead attributes it to "drift and fat tails" | artifact barriers |
| Reflection formula `= 2·P_digital` | masterclass:52 | The code uses the exact two-term formula (correct). The doc's formula does not match the code | `live_market_study.py:1172` |
| "Pure local volatility" at 65.1% | README:33, masterclass:69 | A constant vol equal to the SVI IV at the barrier strike. Not local vol | `live_market_study.py:1258` |
| "SLV mixture" / "SLV Vanna-Volga" | README:35, masterclass:71 | A one-parameter linear blend of two constant-vol prices. Neither SLV nor Vanna-Volga | `live_market_study.py:1288-1291` |
| λ = 0.613 "matches institutional crypto/FX exotics desks (0.55–0.65)" | masterclass:76 | No source given; it is a fitted blend weight. At SVI convergence λ = 0.562 and LOO = 305 bps | `a3.py` |
| "BGK cuts LOO error to 267 bps"; Dec $45k at 8.0¢ shown as out-of-sample | README:35, masterclass:76 | Without BGK the LOO is 278 bps, so BGK accounts for 11 bps. 8.0¢ is the **in-sample** prediction; the LOO prediction is 8.17¢. LOO 267 bps is still 4–18x the market half-spreads (15–70 bps) | `a5.py` |
| BGK applies because Polymarket "checks 1-minute candles" | masterclass:57 | Resolution uses each candle's **Low**, i.e. the intraminute trade minimum, which is effectively continuous monitoring. BGK corrects discrete *close* sampling, so it moves the wrong way here | bundle market `description` |
| Fees: "45 bps Polymarket, quadratic Kalshi" in the backtest | README:87 | The backtest uses a flat 0.45% (`backtest.py:165`) and 8 bps on the lattice. No Kalshi fee anywhere. The live bundle shows Polymarket `feesEnabled: True, rate 0.07/0.05, takerOnly`, yet the live analysis applies **no** Polymarket fee | grep; bundle |
| "No locked riskless arbitrage" | README:25 | The code *does* flag `arb_found: True` on the Polymarket Dec-FOMC partition (sum of bids 1.003). It is fee-blind and not mentioned. Fees almost certainly kill it (LIKELY) | artifact `polymarket_fed_polytope` |
| GM "inventory within 66 vs fixed-spread run over for 150+" | resume kit:53 | 152 is the "Avellaneda-Stoikov" mode. The fixed-spread mode is 160, which is simply its `max_inventory` cap | artifact `mm_microstructure` |
| Fibonacci hash `(id·φ) >> (64−shift)` | masterclass:153 | Code: `(h ^ (h>>29)) & mask`, using low bits. A different hash | `lob.hpp:187-190` |
| FW objective `Σ q ln(q/p)` | masterclass:160 | Code minimises Σ w·KL_Bernoulli(μ‖q) | `frank_wolfe_arb.cpp:13-27` |
| GM posterior `π(α+(1−α)ψ)/(απ+(1−α)ψ)` | masterclass:135 | Code uses a different model, `αψ + ½(1−α)`, plus ad-hoc smoothing (0.75/0.25, then 0.92/0.08 toward the mid) that breaks the martingale property in the C++ sim | `lob_engine.cpp:1378-1394` |
| Binary gamma `−…(1 + d1/(σ√T))`, sign flip "at d2 = 0" | masterclass:87-91 | The correct form is `−e^{−rT}φ(d2)·d1/(S²σ²T)`: the bracket is (1 + d2/(σ√T)) and the sign flips at **d1 = 0**, not d2 = 0 | derivation |
| "Exactly arbitrage-free" SVI ("enforcing" g ≥ 1e-4, calendar) | README:121, `svi_surface.py:64-68` | Soft quadratic penalties (g ≥ 5e-4 on a 33-point grid, calendar on [−1.25, 1.25]). Only checked afterwards | `svi_surface.py:127-139` |
| "Zero-malloc" / "stack-allocated" FW | README:79, resume kit:32 | Falls back to the heap when M > 64, S > 128, M·S > 8192, or M > 128 in the line search. Allocations inside `noexcept` functions terminate on bad_alloc | `frank_wolfe_arb.cpp:29-55, 84-87` |
| "Empirical" datasets | `data_connector.py:330`, file names `*_empirical.csv` | Entirely synthetic, with hand-injected "retail" mispricings | `data_connector.py:371-379, 416-421` |
| "60-day window (Days 0–29 warmup, 30–89 OOS)" | README:87 | That is 90 days | README |
| CI "22-Test Verification Suite" | `ci.yml` | **CI has never run**: all 5 runs failed in 2–4 s with "Actions budget is preventing further use" | `gh run view 44234864407` |
| Dashboard Greeks "Pin Gamma +711 → −537" | README:58 | That is a single-strike profile. The *book* gamma is −1,171 | artifact `greeks` |

---

## 5) Other bugs & engineering issues

- **C ABI hang (CONFIRMED).** `ps_lob_create(n)` for n > 2^30 loops forever: `next_pow2_at_least` (`lob_engine.cpp:57-63`) overflows `p <<= 1` to 0. Both `ps_lob_create(2147483647)` and `ps_lob_create(1073741825)` hung until `timeout` killed them (rc 124).
- **C ABI exceptions (LIKELY).** `new` and vector growth can throw `bad_alloc` through `extern "C"` into ctypes, which is UB or a crash. There are no null checks on the snapshot, sizer and MM output arrays.
- **Overloaded C parameter (CONFIRMED).** The `uint8_t post_only` parameter of `ps_lob_add_limit` is silently reused as the IOC/FOK flag word (`c_api.cpp:37-38`). The header doesn't document this.
- **Inconsistent add result.** When the arena is full in the crossing path, `add_limit` returns `rejected = 1` *after* fills have already happened (`lob_engine.cpp:533-537`), so callers see filled_qty > 0 together with rejected = 1.
- **Dead fields and misleading comments.** `OrderNode.active`, `ts_ns_low` and `flags` are written but never read. `mid_price_ticks` returns a magic 5000.0 for an empty book. The comment "keeps entire pool + map inside 2.5 MB L2" is wrong: about 3 MB (1 MB each for the pool, id map and levels) plus 2 MB of PriceLevels.
- **Windows-only problems (not repo bugs, but the project claims portability):**
  - `native.py:17` only looks for `.dylib` or `.so`. On Windows the build produces `libpolysurface_core.dll`. The scratch copy got two patched lines: a `.dll` extension and `os.add_dll_directory` for the MinGW runtime.
  - The CMake-built `polysurface_bench.exe` aborts with "32 bit pseudo relocation … out of range" (MinGW LTO plus DLL auto-import). A static build works.
  - CMake uses `-march=native` and `-mcpu=apple-m1`, so binaries are not portable.
- **Packaging (CONFIRMED by code).** `pyproject.toml` allows `numpy>=1.24`, but the tests use `np.trapezoid`, which exists only in numpy ≥ 2.0. `pip install` doesn't build the C++ library, so the wheel is unusable. `live_market_study.py:17-19` mutates `sys.path`. There is **no LICENSE file** (`gh` reports `licenseInfo: null`).
- **Tests that are true by construction or regression-only:**
  - `test_future_corruption…` only checks that the loop never reads `day_states[d+1:]`, which is guaranteed by `trailing = day_states[:d]`. It cannot detect leakage *inside* a state, such as the `v_true` use in the C++ MM.
  - `test_live_mainnet_bundle…` asserts thresholds on numbers derived from the one cached JSON: exactly 7 barriers, 17 states, 50 brackets, λ in [0.35, 0.85] (`tests/test_live_empirical_bundle.py:54-55`), and peak weight > 2.0. It cannot catch my C1 result: the test still passes when the conclusion flips.
  - The 120k-op LOB test never crosses: bids are 4800–4998 and asks 5001–5199, so the matching path is never exercised. It always cancels `next(iter(dict))` and checks only `level_total_qty >= q`.
  - `test_bgk…` asserts `p_cont > p_bgk`, which is true by construction.
  - `tests/test_glosten_milgrom_mm.py:29` contains a dead `hasattr(s_high, "step_spreads")` branch.
- **Determinism and reproducibility (CONFIRMED).** Results depend on CPU and BLAS paths because optimizers are stopped at fixed iteration caps (SVI 220, FW 500). The SVI benchmark in `run_pipeline.py` times Python ctypes calls, while the README quotes a C++-only number.
- **Docs and the code they describe:**
  - `price_event_contracts_from_svi` sets fair = **0.65·Q + 0.35·P** (`svi_surface.py:276`), an arbitrary blend of the risk-neutral and Esscher-tilted physical probabilities.
  - A comment says `0.012 * 0.25 = 30 bps`, but the default is 0.018 (`svi_surface.py:261`).
  - Garbled comments sit around the one-touch formula (`live_market_study.py:1169-1171`), next to unused `d_minus` and `d_plus`.
- **Stress scenarios with hard-coded outputs (CONFIRMED).** In `risk_greeks.py`:
  - scenario 3 is hedged = 0.45 × unhedged + … (line 181);
  - scenario 4 uses a constant 0.48 call-spread payoff (line 192);
  - scenario 5 is hedged = **0.55 × unhedged** (line 204).

  The README's "45.0% risk reduction" for the BRTI basis is literally 1 − 0.55, and the "5.4%" pin row falls out of the constant 0.48.
- **Duplication.** `docs/index.html` and `dashboard/index.html` are byte-identical (313 KB each, `cmp`), and each embeds the full `latest_results.json`. The "Prop Desk Seat" game's P&L is a hand-tuned formula (`export_dashboard.py` `evalRoundPnL`: constants 2200, 7800, 6.5, 9500…).
- **Personal data.** `docs/resume_and_cold_email_kit.md` contains personal details (test scores, citizenship, competition rank, GPA advice) inside a repo that is meant to be shown to employers.

---

## 6) AI-slop inventory (short quotes)

- **Buzzword stacking in commit messages and names:** "Elevate Polysurface to institutional trading depth" (commit 368b6c1); "zero-malloc A_col Frank-Wolfe & 1-page resume kit" (e818ee8); "de-hype and humanize documentation" (d24d746). Also `gm_vpin_qr_svi`, "Glosten-Milgrom + VPIN + Queue-Reactive + SVI Anchor" (`lob_engine.cpp:1213`), and "Exotics Desk" (`live_market_study.py:931`).
- **Authority claims without a source:** "matches institutional crypto and FX exotics desks" (masterclass:76); "Institutional desks execute tight vertical call spreads…" (`svi_surface.py:254`).
- **Fake precision on single-snapshot, under-converged numbers:** "−3.5 bps", "λ = 0.613", "3.16x", "+$11.39", "Sharpe −39.26" (`naive_sym_mid_mm` in the artifact).
- **Labels that do not match the code:** `bowie_carr_ratio` (it is a market/European ratio, not Bowie-Carr), `jensen_bias_bps` (mostly a parameter-vs-probability interpolation difference), "SLV", "local vol", "VPIN", "Avellaneda-Stoikov", "Fréchet-Hoeffding intersection contracts" (ordinary joint contracts), "Realistic API/gateway cancel latency: 25% of burst ticks" (`lob_engine.cpp:1276`, implemented as `(t & 3) != 0`).
- **Seed-dependent behaviour presented as realism:** `seed % 3ULL == 0ULL` and `seed % 4ULL` (`lob_engine.cpp:1179, 1292, 1418`).
- **Tests named to sound robust:** `test_credible_walkforward_ablation_sharpe_bounds`; README:120 says "120,000-operation order ID conservation across Knuth backward-shift deletions", but no orders ever cross in that test.
- **Interview-oriented documentation:** a "30-Second Summary" and a "2-Minute Explanation Structure" (masterclass:170-179), with desk-specific resume variants that each repeat the same numbers.
- **The "humanized" commit still reads like AI output:** "The arbitrage vanishes." (masterclass:32); "Call spreads cap upside variance cleanly" (README:61).

---

## 7) Domain-realism problems

- **Fitting target.** The model fits Deribit `mark_iv` (Deribit's own smoothed surface), not bid/ask IVs. Then it fits a 0.35-day slice with 12 strikes and 195 bps RMSE, and uses it to price a contract 22 hours out to basis-point precision.
- **One snapshot, one outcome.** There are no repeated captures, so nothing is "live execution". The tape recorder exists but was never used.
- **Fee realism.**
  - Kalshi: real fees are quadratic and rounded per order; maker fees and the cost of resting a quote are ignored.
  - Polymarket: the bundle itself shows taker fees enabled (rate 0.07 for crypto, 0.05 for Fed), yet the live analysis uses none and the backtest uses a flat 45 bps.
- **Index basis.** Polymarket dip markets settle on Binance BTC/USDT 1-minute lows, while the model uses the Deribit index and Deribit IVs. The USDT/USD and venue basis is ignored. The one-touch "in November" and "by Dec 31" markets started measuring in 2025, so the calibration only covers the remaining period. That is fine, but it is not stated.
- **Replication.** The "inverse call spread" replication converts the BTC premium using the *forward* rather than spot. It's minor, but the claim "settles to max(S−K, 0) USD" also ignores that a BTC-margined position carries BTC delta on the premium.
- **Benchmarks.** Kalshi bracket "tail expected loss −81.9%" applies only to 1-lot buyers who pay per-order fee rounding. "Passive 99¢ NO… positive EV" ignores the capital lock-up of $0.99 per $0.01 and the tail risk itself.
- **Market-making sim.** Uninformed flow direction depends on the maker's own quote skew (`lob_engine.cpp:1317`). Informed traders' willingness to pay depends on `true_outcome`, and adverse selection is multiplied by an arbitrary 0.25. None of it is calibrated to anything.

---

## 8) Prioritized fix list (ordered by impact)

1. **Fix the SVI calibration and re-derive every live headline.** Fit per slice, with hard constraints (SLSQP or a parametrisation that is arbitrage-free by construction, e.g. SSVI or Gatheral-Jacquier), then enforce calendar constraints. Check convergence and fail loudly when it fails. Use bid/ask IVs, not mark IVs. Report the fit RMSE next to every price.
2. **Rewrite or remove the "phantom arb" story.** Show the result over many snapshots, with uncertainty bands from the fit error, a realistic Kalshi fee by size, and the parameter-vs-probability decomposition stated honestly. Drop the claim that the intraday curve explains it, or demonstrate it on data where it matters, such as an expiry right after 14:30 UTC.
3. **Label all synthetic results as synthetic.** Rename `*_empirical.csv`. Remove the "credible" Sharpe-bound test, the magic multipliers (65, ×35.2), and the seed-dependent branches. Show the omitted baselines.
4. **Make the MM comparison fair or delete it.** Give every strategy the same hedge, implement real Avellaneda-Stoikov, rename "VPIN" to order-flow imbalance, remove `v_true` from the hedge price and the final mark, and report the distribution across seeds and parameters.
5. **Fix the benchmark methodology.** Time with rdtsc or `cntvct` over large batches, warm and cold, on large books (≥1M orders). Report the hardware actually used. Stop taking the max of two runs. Avoid ~40% no-op cancels, or report them. Remove the "Apple Silicon" banners and fix the repo description.
6. **Fix the factual errors in the docs:** the US-open hour, the Asian-hours claim, the reflection-principle ratio, local vol / SLV naming, BGK applicability, the binary-gamma formula, the hash formula, the FW objective, the GM formula, the 200 bps fee, the 36.9% figure, and the "per $1k BTC tape" claims.
7. **Harden the C ABI:** cap or validate `max_orders`, catch exceptions at the boundary, add null checks, add an explicit `flags` parameter, and keep `rejected` and `filled` consistent.
8. **Packaging and CI:** use `numpy>=2.0`, build the native library from the Python package (scikit-build-core), support Windows `.dll`, add a LICENSE, and get CI actually running (the Actions budget is exhausted). Add my differential test to the suite.
9. **Clean up:** delete the duplicate dashboard and the dead fields and branches. Move the resume kit and personal data out of the repo.

## 9) How to make it genuinely impressive

- **Lead with what is true and verifiable.** "A C++20 L3 book, differential-tested against a reference implementation over millions of randomized ops (FIFO, IOC/FOK, modify-priority rules, hash collisions), with a reproducible benchmark harness and honest p50/p99 using rdtsc." That one claim survives any interview.
- **Turn the snapshot into a study.** Run the recorder every 5–15 minutes for 2–4 weeks across Kalshi KXBTCD/KXBTC and Polymarket dips. Then fit a proper surface per snapshot, measure Kalshi−Deribit residuals with confidence intervals and realistic fees, and check those residuals against **settled outcomes**. Kalshi publishes `expiration_value`, as the one fetch showed. Even a null result ("no tradable edge after fees over N = 300 contracts") is far more credible than −3.5 bps from one snapshot.
- **For the barriers:** drop the "SLV" label. Either implement a real model (Heston or SABR Monte Carlo with a calibrated leverage function, or Dupire local vol from the SVI surface) and compare it to the linear blend, or call the blend a one-parameter empirical model and report LOO against the bid/ask.
- **Replace the synthetic backtest** with an evaluation on the recorded tape, or present the simulator as a didactic toy with no Sharpe ratios.
- **Remove or correct every number that can be falsified** (sections 3 and 4) before sharing the repo with any desk. Interviewers at the targeted firms would spot several of these quickly: the 2.6 ns timer quantization, "local vol", the reflection 2x, the 15:00 UTC open, and the fee rounding.

---

### Reproduction notes

All scripts are in `analysis/evidence/polysurface/`:

| File | What it does |
|---|---|
| `lob_diff.cpp` | LOB differential test |
| `bench_audit.cpp` | Benchmark stream audit |
| `mmvar/mm_main.cpp` | Market-maker counterfactuals. The no-lead and true-settle variants were made with `sed` on `lob_engine.cpp`, changing line 1400 (`lead_w = 0.0`) and line 1419 (`settle_mark = v_true`) |
| `capi_edge.cpp` | C ABI create overflow probe |
| `q1-q4.py` | Artifact queries |
| `a1-a5.py` | SVI convergence, headline flip, decomposition, barriers |
| `kalshi_one_fetch.json` | The single public fetch |
| `tests_run.log`, `pipeline_run.log` | Test and pipeline logs |

The `a*.py` scripts expect a scratch clone of this repo with the C++ library built and the 2-line `.dll` patch applied to `native.py`. That clone and all build outputs were deleted afterwards.

Pipeline rerun (`python -m polysurface.run_pipeline`, 10 s): the backtest metrics reproduce closely (combined Sharpe 4.63). LOB throughput was 39.7M msg/s, FW 1,017 µs, SLSQP 19.7 ms.
