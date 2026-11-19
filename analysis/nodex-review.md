# Nodex (tswaterloo/nodex) - skeptical end-to-end review

Reviewed at commit `0aa5f62` (5 commits, all 2026-11-17, single author). Every file was read (the 10k-line `artifacts/latest_results.json` was queried with Python). Everything was built and run on Windows 11 with Strawberry MinGW-w64 GCC 13.2, CMake 3.29, Ninja 1.12, Python 3.14.7, numpy 2.5.3, scipy 1.18.1, sklearn 1.9.1, on an AMD Ryzen AI 9 HX 370 (24 threads). The experiments ran in a local scratch copy, and the scripts are in `analysis/evidence/nodex/`. No project file was modified; this branch only adds the `analysis/` folder.

Labels: **CONFIRMED** means I ran it or the code makes it certain. **LIKELY** means reasoned but not run or fetched.

---

## 1. What it actually is

Nodex is a compact (~4.5k lines of real code) C++20 shared library plus a Python package, glued together with ctypes. The C++ side has four kernels:
- a DC PTDF/LODF builder;
- a custom "lazy-cut" bounded-variable dual simplex for single-period DC-OPF with LMP recovery from the duals;
- a multithreaded Monte Carlo that solves one OPF per random scenario and records LMP spreads on 8 FTR paths;
- a grid-search Bellman DP for a 100 MW / 200 MWh battery over 4 price regimes.

The Python side builds a hand-made 24-bus "ERCOT-like" grid. It **generates 180 days of synthetic DA and RT prices with that same OPF engine**, then runs three "walk-forward" strategies (FTR portfolio, DART virtuals, battery) on the synthetic prices. It then computes desk metrics and Greeks, runs a separate toy battery/virtual rule on NYISO zonal prices, and bakes everything into an identical pair of static HTML dashboards.

Two pieces of engineering are genuinely real: the solver and the NYISO data. The solver matched HiGHS on 1,500 random cases I generated. The NYISO numbers match public data that I re-downloaded.

The headline trading results ($10.5M, Sharpe 3.33, FTR $7.28M vs -$27k, BESS $2.43M net) do not hold up as evidence of skill:
- They are produced on data whose generating process the strategies share.
- The FTR settlement is mis-specified.
- The battery decides each hour after seeing that hour's realized price.
- Several reported statistics are hard-coded fallbacks.
- The results swing from -$3.9M to +$18.4M when only the simulator seed changes.

The docs (an "interview reference" guide and a resume/cold-email kit) present the synthetic results as if they were trading results. That is the main reputational risk.

---

## 2. What works / genuinely good

- **The DC-OPF dual simplex is correct (CONFIRMED).**
  - I generated 1,500 random cases: load 0.5 to 1.9x, random wind/solar, 10% random generator outages, gas 0.6 to 2.4x, half of them under an N-1 outage, and one third with *rounded* (tied, degenerate) costs and no perturbation.
  - Results: 0 failures, 0 objective mismatches, max |LMP_cpp - LMP_HiGHS| = **4.1e-9**, and 0 to 6 cuts per solve (`analysis/evidence/nodex/dual_check.py`).
  - This is stronger than the repo's own 50-case test, which adds cost jitter to avoid degeneracy (`tests/test_sced_duality.py:35`).
- **PTDF / LODF / post-outage PTDF formulas are standard and correct (CONFIRMED).**
  - `grid_physics.cpp:104` gives PTDF = b(X_u - X_v), slack at bus 0.
  - `:112-126` gives LODF = (PTDF_l,uk - PTDF_l,vk) / (1 - (PTDF_k,uk - PTDF_k,vk)).
  - `:155` gives PTDF' = PTDF + LODF*PTDF_k.
  - The repo tests check these against a full rebuild to 1e-10, and they pass.
- **The LMP sign convention is right (CONFIRMED).** `sced_simplex.cpp:453-471` gives LMP_i = c_marginal - sum(mu * s * (PTDF_i - PTDF_marg)). The repo's envelope-theorem finite-difference test passes.
- **The Mean-CVaR LP is a correct Rockafellar-Uryasev formulation (CONFIRMED by reading).** `ftr_portfolio.py:57-82` uses u_s >= -g_s - zeta, CVaR = zeta + sum(u)/((1-alpha)S), with long and short split into two non-negative variables.
- **The NYISO data path is real (CONFIRMED).**
  - I fetched the four public monthly archives once each (DAM zone Jul and Aug 2026, realtime zone Jul and Aug 2026, about 2.4 MB, HTTP 200).
  - Running the repo's own parser on them reproduces the artifact **exactly**: 1,488 h, WEST to NYC DA 11.46 / RT 15.68, NYC RT congestion 8.53, Zone J BESS $72,514.92 / Sharpe 6.36, virtual -$37,852.15 (`analysis/evidence/nodex/nyiso_verify.py`).
  - The zone names and PTIDs are real NYISO identifiers.
  - The NYISO battery rule does not depend on peeking: deciding on the previous hour's RT price gives $75,974 (Sharpe 5.45), and deciding on the same-hour DA price gives $60,597 (`analysis/evidence/nodex/nyiso_bess.py`).
- **Reproducible and builds clean.**
  - It builds with `-Wall -Wextra -Wpedantic` and produces zero warnings.
  - On Windows, `run_pipeline` reproduces every synthetic backtest number in the committed artifact to the cent ($10,517,433.43 and so on) in 16 s.
  - The CI workflow did run green once (run 44199047026). The last two runs "failed" only because the GitHub Actions budget was exhausted ("The job was not started because an Actions budget is preventing further use").
- **Sensible design choices.**
  - The causal Cholesky, outage-rate and Markov calibration use only trailing windows.
  - The BESS has a same-start daily oracle as an upper bound, and the test that the oracle bounds Bellman every day passes.
  - The ctypes wrappers keep the arrays alive and contiguous.
  - The in-browser JS DC-OPF is a real port of the solver.
- **Honest touches.** It nets the BESS against a toll, reports a naive benchmark, reports a capacity-decay curve that turns negative, and reports that the gas hedge did not help.

---

## 3. Critical issues (these invalidate headline results)

### C1. FTRs are settled on Real-Time LMPs; real FTRs/CRRs settle on Day-Ahead congestion (CONFIRMED)
- **What the code does:** `ftr_portfolio.py:229` uses `realized_spread = hist.rt_lmp[...]`.
- **Contradiction in the repo's own guide:** "An FTR obligation pays the hourly difference in Day-Ahead LMPs" (`docs/TRADER_MASTERCLASS_GUIDE.md:73`).
- **Why it matters:** the simulator solves DA on the intact network with full nameplate capacity. DA ignores forced generator outages, because `market_simulator.py` caps DA at nameplate and zeroes only the RT caps (I checked: `da_gen_cap` is never zeroed on forced-out hours). RT gets the outages and line trips. As a result RT congestion into Houston is systematically about 20% above DA:

| OOS mean (days 60-179) | DA | RT | DA-RT |
|---|---|---|---|
| bus 14 | $62.43 | $75.84 | -$13.41 |
| bus 15 | $53.29 | $65.10 | -$11.81 |
| bus 16 | $56.11 | $68.31 | -$12.20 |

  The auction is priced off DA but the position is paid on RT, so the edge is built into the simulator.
- **Impact on the headline:**
  - With DA settlement, the structural FTR PnL falls from **$7.28M to $3.31M** (Sharpe 2.77 to 1.72).
  - If the auction is also priced at the full trailing DA mean instead of the hard-coded **0.88x discount** (`ftr_portfolio.py:158`), it falls to **$1.91M** (Sharpe 1.31). On seed 1 it is **-$0.14M** (`analysis/evidence/nodex/exp_ftr2.py`).

### C2. The FTR "Mean-CVaR beats naive" comparison is a strawman; trivial long-only books match it (CONFIRMED)
- **Trivial baselines** (same auction prices and RT settlement, `analysis/evidence/nodex/exp_ftr3.py`):
  - Equal-weight +15 MW on all 8 paths: **$3.97M, Sharpe 2.35, skew +6.8**.
  - +40 MW on the 3 highest-priced paths: **$6.28M, Sharpe 2.34, skew +6.85**.
- **What the optimizer actually does:** the "+7.14 skew" is the payoff shape of being long import congestion, not something the optimizer creates. The optimizer mostly pins 40 MW caps on 3 Houston-import paths (artifact `monthly_records`).
- **Why the naive benchmark is weak:**
  - Its weights are `solve(cov, mu) * 100` (`ftr_portfolio.py:108`), which gives 3 to 11 MW positions, mixed long and short.
  - It is trained on DA spreads but paid on RT.
  - Its -$27k is noise around zero across seeds (-36.6k to +20.3k).
- **The resume claim is inaccurate:** "Shifted FTR tail risk from -6.53 to +7.14 skew" (`docs/resume_and_cold_email_kit.md:22`). These are the skews of two different books, not a shift.

### C3. Headline results are one draw of a synthetic world and are not robust to the seed (CONFIRMED)
The seed `20261117` is the commit date. I re-ran the full desk with 7 other seeds (`analysis/evidence/nodex/exp_seeds.py`):

| seed | combined | Sharpe | FTR struct | DART | BESS net |
|---|---|---|---|---|---|
| 20261117 (repo) | $10.52M | 3.33 | $7.28M | $811k | $2,425k |
| 1 | $0.62M | 0.52 | $2.29M | -$487k | -$1,185k |
| 2 | $0.52M | 0.54 | $1.03M | $14k | -$524k |
| 3 | $4.24M | 1.86 | $3.77M | $316k | $150k |
| 4 | $4.01M | 1.67 | $3.13M | $1,233k | -$354k |
| 5 | **-$3.87M** | **-1.65** | $1.05M | $479k | **-$5,404k** |
| 6 | $17.19M | 2.87 | $10.54M | $4,267k | $2,383k |
| 7 | $18.39M | 3.56 | $9.16M | $6,549k | $2,684k |

- The "net alpha" BESS sleeve is negative on 4 of the 8 seeds.
- Within the repo's own run, **3 days produce 60% of the combined PnL**, and day 69 alone gives $3.42M (32.5%).
- DART is negative without its top 3 days (-$170k).
- A 2-decimal Sharpe on 120 lumpy days is not meaningful.

### C4. The battery chooses each hour's action after seeing that hour's realized price (CONFIRMED in code; severity debatable)
> Reviewer note: a price-taking battery submitting an offer curve really is dispatched against the realized RT price, so clearing at `rt_t` is not cheating by itself. The real problems are (a) clearing a full hour at the hourly average price with a perfect response, (b) using the realized same-day deployment fraction `beta_day` (built from `rt_day` at `:498`), and (c) no price impact. So this is better described as optimistic execution modelling than as plain look-ahead.

- **What the code does:** `bess_tolling.py:536-538` calls `_clear_rtcb_offer_curve(e_bell, rt_t, as_t, beta_t, ...)` with the realized `rt_t`, `as_t` and `beta_t` (and `beta_t` comes from `regs_day = _classify_regimes(rt_day)` at `:498`), then argmaxes over 41x5 actions. The README calls this "causal ... offer-curve clearing".
- **Why the offer-curve framing is weak here:** a price-taker's offer curve is defensible in principle. Here, though, it is evaluated at the *hourly average* price for a full hour of dispatch, and it also uses the realized deployment fraction. That is why the gross BESS shows **100% win rate and $0 max drawdown** on every one of the 8 seeds (99.2 to 100%).
- **The benchmark comparison is not like-for-like:** the "Det. Forecast LP" benchmark must commit a DA-based schedule, while the Bellman agent gets to see RT.
- **Committing from information at t-1 instead:** if the action is chosen using the regime-expected price given the previous regime (same value function, same physics, realized settlement), gross falls from **$4.34M to $2.47M**, net of the repo's toll falls from **$2.43M to $0.55M**, and the worst day becomes -$226,880 (`analysis/evidence/nodex/exp_bess.py`).
- **The 63.1%-of-oracle figure** is therefore measured against a policy that already has same-hour information.
- **The dashboard contradicts the narrative:** on the "most volatile week" it highlights, the deterministic LP beats Bellman ($1.48M vs $0.52M, artifact `bess.sample_week_trace`).

### C5. The toll that makes BESS "net alpha" is a fudge factor, far below the model's own break-even (CONFIRMED)
- **The formula:** `bess_tolling.py:412` returns `max(det_mean * 1.05, 0.52 * bell_model_daily)`. The comment on the line above says "blends 100% trailing Det-LP + 55% stochastic", which matches neither the operation (max, not a blend) nor the constant (0.52).
- **The gap:** the result is $4.79/kW-mo. The model's own duration curve gives a **$13.38/kW-mo** break-even for the same 2h battery (artifact `duration_tolling_curve`), and realized gross revenue was $10.85/kW-mo.
- **Consequence:** "net of toll" here means net of an arbitrary 36% of fair value.

### C6. Several reported statistics are hard-coded fallbacks, not measurements (CONFIRMED)
- **The fallbacks:** `backtest.py:26` sets Sortino = `sharpe * 1.4` when there are no losing days. `:32` sets Calmar = `10.0`. `:39` sets profit factor = `99.9`.
- **Where they show up in the README table:**
  - BESS gross Sortino **7.82** = 5.59 x 1.4.
  - Heuristic Sortino **11.52** = 8.23 x 1.4.
  - Oracle 7.96 = 5.69 x 1.4.
  - Calmar 10.0 and PF 99.9 for each of those.
- **Absurd values that are printed anyway:** Det-LP gross Sortino 669.99 and Calmar 3,483.69 are in the artifact.
- **Other metric issues:**
  - The Sortino denominator is the RMS over losing days only (`:25`), which is not the standard downside deviation.
  - Annualization uses sqrt(252) for a 7-day-a-week book (sqrt(365) would give combined Sharpe 4.01). That is conservative but wrong.
  - Zero-PnL days count as losses in win rate: the heuristic shows 42.5% win rate with no losing days.

### C7. The "zero-leakage" test cannot detect the leaks that matter (CONFIRMED)
- **What the test does:** `tests/test_walkforward_no_leakage.py:24-44` corrupts only days 80 to 99 and checks days 60 to 79.
- **What it misses:**
  - It cannot detect same-day or same-hour use of realized data (C4).
  - It does not corrupt the features (load/wind/temperature/gas).
  - It calls DART with `active_ftr_buses=None`, so the real cross-sleeve leak below is never exercised.
- **That cross-sleeve leak:** `backtest.py:79-81` builds DART's "FERC" bus set from the *final* (day-150) FTR auction and applies it to all OOS days from day 60. The impact is small: making it causal changes DART from $810,760 to $825,942 (`analysis/evidence/nodex/exp_dart.py`). It is still a genuine future-information leak that the test claims to rule out.

### C8. The "bit-for-bit deterministic regardless of thread count" claim fails, and the repo's own test fails (CONFIRMED)
- **The failure:** `test_parallel_cpp_mc_determinism` fails with `5.684341886080802e-14 != 0.0`. The other 12 of 13 tests pass.
- **What I checked:** 1-thread vs 1-thread and 8 vs 8 are identical, 2 vs 3 vs 24 are identical, and 1 vs 2+ differs in 216 to 225 of 4,000 scenarios. Zero-init and pattern-init builds (`-ftrivial-auto-var-init`) and `-ffp-contract=off` all still fail.
- **Root cause:** `ftr_monte_carlo.cpp:141` runs the lambda inline when `workers == 1` but through `std::thread` otherwise, and the compiler generates different floating-point code for the two copies. Forcing the 1-worker case through `std::thread` makes the difference 0.0 (patch in `analysis/evidence/nodex/determinism_fix.patch`).
- **Scope:** it may pass with Apple clang, but the guarantee is compiler-dependent and the test uses exact equality.

---

## 4. Contradictions table

| Claim | Where | Reality | Evidence |
|---|---|---|---|
| FTR pays DA LMP difference | GUIDE.md:73 | Code settles on RT LMPs | ftr_portfolio.py:229 (CONFIRMED) |
| "Dispatch bids are determined causally" | README:25 | Decision uses realized same-hour RT/AS price | bess_tolling.py:498,536 (CONFIRMED) |
| "zero-leakage walk-forward" | README:5,44 | Final-auction FTR buses used from day 60; test only checks >20-day-ahead corruption | backtest.py:79; test file :24 (CONFIRMED) |
| "Deterministic (0.0 diff vs 1-thread)" | README:37, resume:13 | 5.7e-14 diff on GCC 13; repo test fails; bench never checks determinism | test run; bench_main.cpp (CONFIRMED) |
| "13/13 passing" | README:85 | 12/13 on Windows/MinGW (determinism) | unittest output (CONFIRMED) |
| "1,488 hours ... NYISO **nodal** market data" | README:5 | Zonal LBMP files (7 of 11 zones used) | iso_connector.py:17, fetched files (CONFIRMED) |
| NYISO "validation" of the system | README:61, resume:22,49 | Real data, but tests a separate 25/75-percentile threshold rule. No FTR, Bellman, virtual or OPF model is validated. In the synthetic ERCOT run the same kind of heuristic was the worst benchmark ($60k) | iso_connector.py:390-417 (CONFIRMED) |
| "0.0% reduction in PnL variance ... demonstrating ... N-1 jumps" | README:59, GUIDE:103 | The hedge *increased* vol (417.3k to 422.2k, +1.2%); the value is clipped to 0 | risk_greeks.py:119; artifact greeks (CONFIRMED) |
| Hedge "-17.49 MMBtu/hr" | artifact/dashboard | Dimension error: delta is $/hr per $/MMBtu, so the hedge should be about -1,749 MMBtu/hr; code divides by 100 ("0.10 MMBtu contract scaling") | risk_greeks.py:144 (CONFIRMED) |
| BESS gross Sortino 7.82, heuristic 11.52, MaxDD $0 | README:53,55 | Hard-coded fallback (sharpe x 1.4); MaxDD 0 and win 100% come from C4 | backtest.py:26 (CONFIRMED) |
| Toll "calibrated against trailing history", "competitive market" | README:25, GUIDE:89 | max(1.05 x det, 0.52 x model); the comment says "55% blend" | bess_tolling.py:411-412 (CONFIRMED) |
| "Optimal capacity at 15 MW/signal (+$1.60M)" vs strategy "+$810.8k" | README:22 | The "portfolio-aware SCED sizer" earns half of a dumb fixed-15 MW rule; 30 MW still earns $1.47M; the size is picked on OOS | artifact dart.capacity_curve (CONFIRMED) |
| "Sizing ... rapidly eroding trade margin" | README:22 | Realized self-impact of the live strategy: $0.008/MWh | artifact dart.avg_self_impact_per_mwh (CONFIRMED) |
| "FERC Guard Blocked: 4,351 trades" | dashboard | Counts every FTR-bus signal with 0.70 <= edge < 1.65, including ones the normal 1.10 hurdle rejects anyway. Only 2,466 were blocked by the FTR hurdle | dart_virtuals.py:193-196; evidence/ferc.py (CONFIRMED) |
| "100,000 correlated scenarios" price the FTR book (475 ms) | GUIDE:76, resume:21 | The strategy draws 8,000 per block (96k total) but the LP uses only 1,200 sampled rows. The 100k/475 ms figure is the bench grid, whose lines, demands and costs differ from the strategy grid | ftr_portfolio.py:208-214; bench_main.cpp:318-411 vs network.py (CONFIRMED) |
| "245.2x faster than SciPy HiGHS" | README:36, resume | Ratio vs `scipy.optimize.linprog` wall time including Python validation; the two sides solve *different* problems; noise across commits 288.9 / 275.2 / 245.2; 398x on my machine | run_pipeline.py:39-46; git history (CONFIRMED) |
| "arm64 Apple Silicon, 8 Threads" | README:29 | Artifact records only `hw_threads: 8`, no CPU/OS, so it cannot be verified | latest_results.json (CONFIRMED that it is unrecorded) |
| Negative storage shadow value -$13.12/MWh | GUIDE:88,119; resume:102 | Only in a hand-made unit-test price set; the backtest surface minimum is +$0.71 | evidence/misc.py (CONFIRMED) |
| Naive FTR "shorting N-1 contingency paths" fails | README:19, GUIDE:75,113 | Naive book is 3-11 MW, mixed long and short, PnL about 0 +/- 30k across seeds | artifact monthly_records; exp_seeds (CONFIRMED) |
| "N-1 SCED" / "Security-Constrained" | everywhere | The OPF enforces only the limits of one topology (intact or post-outage). No contingency constraints, so it is DC-OPF on an outaged network, not SCED; DA is N-0 | sced_simplex.cpp; market_simulator.py:165 (CONFIRMED) |
| "Sherman-Morrison-Woodbury perturbation solver" | resume:13 | Closed-form LODF formula; no matrix update code exists | grid_physics.cpp:108-130 (CONFIRMED) |
| Synthetic NYISO labeled "empirical" | iso_connector.py:159, run_pipeline fallback | A fresh clone (CSVs gitignored) and CI produce RNG data labeled `empirical_nyiso_snapshot`, "2026-08-01..30". The first commit's README presented these synthetic numbers as an "empirical backtest" ($37,796, Sharpe 5.25) | iso_connector.py:158-220; `git show 18ce3c2:README.md` (CONFIRMED) |
| Resume "All metrics ... verified directly from artifacts" | resume:3 | They match the JSON, but the JSON is synthetic (except NYISO) | above |

---

## 5. Other bugs & engineering issues

- **Packaging is broken outside the source tree (CONFIRMED by reading).**
  - `native.py:13-27` looks for `<repo>/build/libnodex_core.{so,dylib}` and loads it at *import* time.
  - `pip install .` ships no native library (pyproject has no extension build), so any installed import fails.
- **Windows-only build issues (separate from real bugs).**
  - `native.py:14` never looks for `.dll`. I worked around it by copying the DLL to `.so` and adding the MinGW runtime DLLs.
  - The Makefile uses POSIX `VAR=x cmd` syntax.
  - `run_pipeline` works on Windows only because CreateProcess appends `.exe`.
- **C ABI safety (CONFIRMED by reading).**
  - `gen_bus`, `path_src` and `path_sink` are never range-checked. They index stack arrays and the PTDF directly (`sced_simplex.cpp:57-66,119`, `ftr_monte_carlo.cpp:131`), so a bad bus index is undefined behaviour.
  - `nodex_solve_bess_bellman` and `nodex_run_ftr_mc` return 0 even when the kernel exits early on bad input (`c_api.cpp:223,279`).
  - C++ exceptions (`bad_alloc`, `std::system_error` from `std::thread`) can escape `extern "C"` functions.
  - Failed MC scenarios are silently zeroed (`ftr_monte_carlo.cpp:133-137`).
- **Bridge outages are treated as no-ops** (`grid_physics.cpp:141`). The PTDF is copied while the flow on the line is set to 0, which is physically inconsistent. Islanding is not modelled. The grid has 2 radial bridges (lines to buses 17 and 23).
- **Stack-heavy calls.** `nodex_solve_sced` puts roughly 600 KB on the caller's stack (GridTopology ~200 KB, tableau 199 KB, PM 164 KB, eff_ptdf 64 KB). MC worker threads use about 370 KB of macOS's 512 KB default. LIKELY fine but fragile.
- **Performance waste.** The strategies call `solve_sced_native`, which rebuilds the topology and inverts B on every call (DART trials, Greeks). That measured 50 us per call via ctypes vs 7 us for the actual solve.
- **The BESS model is inconsistent internally.** C++ DP uses 81 action steps while Python clearing uses 41. The value table is indexed by the current regime but queried with the previous regime (`bess_tolling.py:535`).
- **The CVaR is computed on single-hour scenarios** while positions are held for a month with 2-4 hour multi-hour outages. Tail risk of the actual monthly PnL is not what is constrained. LIKELY methodological flaw.
- **The dashboard "Prop Trader Seat" is scripted.** "Nodex Systematic Engine" positions are hard-coded per scenario, and its BESS PnL is a made-up formula: `bessGross = 11000 + 85*asRt + 160*spike + 65*asRt` (`export_dashboard.py` around line 1110, mirrored in docs/index.html).
- **Build flags.** `-O3 -march=native` is hard-coded into a shared library, which makes it non-portable. There is no CTest, no install rules, and no sanitizer or debug configuration.
- **CI.**
  - It runs only `make test`, `make bench` and the *synthetic* NYISO smoke test, and is now blocked by the Actions budget.
  - It does not regenerate or diff artifacts, so docs and artifact drift is undetectable.
  - There is no README badge.
- **Dead code (pyflakes).** Unused `n_paths` (`ftr_portfolio.py:124`), unused import in tests, and unused parameter `traded_buses` (`dart_virtuals.py:30`).
- **License.** MIT, fine. The `LICENSE` file is present and consistent with pyproject (no license field there, a minor gap).

---

## 6. AI-slop inventory (short quotes)

- **Buzzword-padded docstrings.**
  - `export_dashboard.py:1` "Standalone Zero-CDN 5-Tab Institutional Cockpit + Prop Trader Seat Simulator".
  - `backtest.py:17` "institutional trading desk metrics".
  - `sced_simplex.hpp:21-22` "exact dual LMP recovery".
- **Misnamed finance terms.**
  - "Wind basis vega" is a first difference in the wind capacity-factor *level* (`risk_greeks.py:98`), not a volatility sensitivity.
  - "PSD projection guard" is a 0.92/0.08 shrink (`ftr_portfolio.py:37`).
  - "ERCOT RTC+B offer curve clearing" is a 41x5 argmax (`bess_tolling.py:342`).
  - The "FERC 18 CFR 1c.1 safeguard" is a hurdle rate.
- **Comment and code disagree:** "blends 100% trailing Det-LP + 55%" above `max(..., 0.52*...)` (`bess_tolling.py:411-412`).
- **Fabricated or default statistics:** sharpe x 1.4, calmar 10.0, PF 99.9 (`backtest.py:26,32,39`).
- **Fake precision:** "$10,517,433.43", "245.2x", "1,202 ns", Sharpe to 2 decimals on 120 days. The speedup varied 245 to 289x across the 5 commits.
- **Duplicated file:** `docs/index.html` and `dashboard/index.html` are byte-identical (md5 3e2c2033...), each containing a full copy of the artifact JSON.
- **Docs written for interviews, not users.** GUIDE §5 "Technical Interview Questions & Reference Responses" gives scripted answers ("How did your C++20 solver achieve a 245x speedup over HiGHS?"). The resume kit lists target firms per variant.
- **A commit says it plainly:** "Humanize documentation: remove AI jargon and refine technical outreach templates" (0aa5f62). The text still reads as generated: "convex option portfolio", "Pure option alpha above toll".
- **Tests that are true by construction or weak.**
  - Leakage test (C7).
  - "Bellman > Det-LP" (`test_bess_bellman.py:86`), which holds because Bellman sees RT (C4).
  - NYISO test asserts that the synthetic generator's built-in spread is > 10 (`test_risk_and_tolling.py:55`).
  - Greeks test asserts gamma > 0 on one hand-picked state.
- **Narrative-first history.** The initial commit claimed a "GreenHat Lesson" and an "empirical" NYISO backtest that was RNG output.

---

## 7. Domain-realism problems

- **ERCOT has no FTRs. It has CRRs** (monthly and long-term auctions, obligations and options), settled on **DAM** settlement-point price differences. CONFIRMED as general knowledge; the code calls them FTRs throughout.
- **FERC citation is likely wrong twice. LIKELY (high confidence, not fetched).**
  - 18 CFR **1c.1** is the *natural gas* anti-manipulation rule; the electric one is **1c.2**.
  - ERCOT wholesale trading is largely outside FERC's FPA jurisdiction. The relevant rule is PUCT's 16 TAC §25.503.
  - The real control for virtual/FTR interaction in ISO/RTO markets is an FTR *forfeiture* rule, which depends on whether the virtual's flow benefits the FTR path, not a profitability hurdle.
- **DA is modelled as N-0 and blind to forced outages**, which creates a permanent RT premium of about $12/MWh in Houston (C1). In real markets virtual arbitrage keeps average DART near zero. The simulator plants the edge the FTR and DART sleeves then "discover".
- **The auction "clears" at 0.88 x trailing DA mean + $0.25 with unlimited liquidity at that price.** There is no simultaneous-feasibility auction, no counterparties, and no credit or collateral.
- **The battery sells close to 100 MW of Reg-Up almost every hour** (artifact week trace shows 98-100 MW) as a price-taker. ERCOT's Reg-Up requirement is only a few hundred MW system-wide, so this is LIKELY infeasible at scale. Reg-Down, ECRS and Non-Spin are not modelled, and AS prices are a synthetic exp(reserve margin) formula.
- **Hourly prices only.** Real-time SCED is 5-minute, and hourly-average clearing overstates a price-taker's responsiveness.
- **Toll level.** $4.79/kW-mo is presented as "market", but it is a formula output (C5). Real ERCOT tolls depend on contract terms. LIKELY not comparable.
- **"SCED"** means *security-constrained*. The solver enforces no contingency constraints. Calling post-outage DC-OPF "N-1 SCED" would be flagged immediately by an ISO engineer.
- **NYISO used zonal data** while the README says nodal. The PTIDs and zone names are correct.

---

## 8. Prioritized fix list (by impact)

1. **Settle FTRs on DA LMPs** (`ftr_portfolio.py:229`). Price the auction from the MC (or a market-clearing proxy) rather than a hard-coded 0.88 haircut. Re-report the results.
2. **Make the simulator's DA see expected forced outages and contingencies** (derate DA capacity by forced-outage rates, or solve DA with contingency constraints) so DART is about 0 on average. Otherwise every edge is planted.
3. **Make the battery commit before the price is known.** Either use an offer curve built from information at t-1 and cleared on 5-minute prices, or decide with expected prices (my variant: gross $2.47M, net $0.55M). Give the Det-LP the same re-optimization rights.
4. **Replace the toll fudge with the model's own fair value** (or a quoted market range). Report the sensitivity of net PnL to the toll.
5. **Remove the metric fallbacks** (`backtest.py:26,32,39`). Print "n/a" instead of sharpe x 1.4, 10.0 or 99.9. Use the standard downside deviation and sqrt(365).
6. **Report results as a distribution over at least 20 simulator seeds** (mean, interquartile range, share of seeds with positive PnL), plus top-day concentration. Drop 2-decimal precision.
7. **Add trivial baselines:** equal-weight long FTR, and a fixed-size virtual rule. Show the optimizer beats them, or say it doesn't.
8. **Fix the leakage tests.** Corrupt the hour being decided (and later hours of the same day) and assert the decision is unchanged. Make the FTR bus set used by DART per-auction. Pass the real `active_ftr_buses` in the test.
9. **Fix determinism.** Always run the worker out-of-line (also for 1 thread), or test with a tolerance and drop the "bit-for-bit" wording.
10. **Fix the hedge.** Correct units (`risk_greeks.py:144`) and report negative variance reduction honestly. Rename "vega".
11. **Benchmark honestly.** Time C++ and HiGHS on the *same* LP. Add native HiGHS (highspy or the C API, warm-started) and state that the baseline is `scipy.linprog` including Python overhead. Record CPU, OS and compiler in the JSON.
12. **Fix terminology and citations.** CRR vs FTR, DC-OPF vs SCED, 1c.2 / PUCT, zonal NYISO. Drop "safeguard" or implement a direction-aware forfeiture check. Make `ferc_blocked_count` count only FTR-specific blocks.
13. **Engineering.** Validate C-ABI inputs, return error codes, catch exceptions at the boundary, find `.dll`, build the library via scikit-build-core or setuptools extension, drop `-march=native` from defaults, delete one dashboard copy, and stop labeling RNG NYISO data "empirical".
14. **Rewrite the resume kit** to claims that survive questions (see §9).

---

## 9. How to make it genuinely impressive

- **Lead with what is real.**
  - A correct custom DC-OPF dual simplex with lazy constraint generation that matches HiGHS duals to 1e-9 on 1,500 random degenerate and N-1 cases, at about 7 us vs about 3 ms for scipy linprog on the same LP.
  - A working public-NYISO ingestion and analysis pipeline.
  - These two hold up under questioning.
- **Replace the synthetic P&L with real data:**
  - Use real NYISO (or PJM or MISO) DA/RT zonal or nodal prices and real auction results (NYISO TCC auction results are public).
  - Run a simple, honestly costed DART and TCC study with proper out-of-sample splits and seed or bootstrap confidence intervals.
  - Modest, well-qualified numbers (for example "virtual spread signal, t-stat 1.8 over 2 summers, after fees") are far more credible to a power desk than Sharpe 3.33 on simulated data.
- **If the simulator stays, present it as a simulator.** Say "in a stylized 24-bus model with a built-in DA/RT inconsistency, strategy X captures Y", and show the result is robust across seeds and to the inconsistency being removed.
- **Add one hard engineering result:**
  - Warm-started re-solves across consecutive intervals.
  - Contingency-constrained (real SCED) cuts using LODF-based post-contingency limits.
  - A head-to-head against HiGHS's C API.
  - Each of these would make the speed claims meaningful.
- **Resume wording an interviewer cannot easily falsify:** "Implemented a lazy-constraint dual simplex for DC-OPF with exact LMP duals (verified against HiGHS on 1.5k randomized cases, about 400x faster than scipy.linprog on a 24-bus case); built a synthetic nodal market simulator and walk-forward framework; analyzed Jul-Aug 2026 NYISO zonal DA/RT congestion."

**Reputational risk summary.** As written, the resume kit and cold emails cite synthetic, partly fabricated or mis-specified figures ($10.52M / Sharpe 3.33, FTR skew "shift", BESS "net alpha", 245x vs HiGHS, "validated on 1,488h of live NYISO data") as accomplishments. A power trader would ask "what do your FTRs settle on?" or "is ERCOT even FERC-jurisdictional / do they have FTRs?" within minutes. A quant would ask "Sharpe across seeds?" or "how is Sortino 7.82 computed?". Each of those questions unravels a headline number.

The personal claims in the outreach templates (competition rank, test score, live book) are outside this review and were not checked.

