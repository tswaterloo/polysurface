# Analysis: nodex and polysurface

This folder is the same on the `analysis-sod` branch of both repos. It holds:

- `README.md`: this summary of both projects.
- [`nodex-review.md`](nodex-review.md): the full nodex review with file:line evidence, a contradictions table and a prioritized fix list.
- [`polysurface-review.md`](polysurface-review.md): the same for polysurface.
- `evidence/nodex/` and `evidence/polysurface/`: the scripts, test harnesses, patches and logs behind the numbers in the reviews.

Reviewed commits: nodex `0aa5f62`, polysurface `d24d746` (both `main`, 2026-11-17). Everything was built and run on Windows 11 (MinGW-w64 GCC 13.2, CMake, Ninja, Python 3.14). Every claim in the reviews is marked CONFIRMED (checked by running code or reading it) or LIKELY (reasoned, not run). This branch adds only this folder; no project file is changed.

**Bottom line:** both projects share a pattern. There is a small core that genuinely works: the nodex DC-OPF solver, the polysurface order book, and the real NYISO and Deribit/Kalshi/Polymarket data handling. Around it are headline numbers that come from simulations the strategies were designed to win, plus several hard-coded or mis-specified values. The README then presents those numbers as findings.

---

## nodex (power-grid trading engine)

**What it is:** a synthetic 24-bus "ERCOT-like" grid. A C++ DC-OPF/SCED solver produces nodal prices, and three strategies run on simulated prices: FTRs, DA/RT virtuals, and a Bellman battery. It claims $10.5M out-of-sample PnL at Sharpe 3.33.

### What's good

- **The C++ simplex solver is correct.** It matched HiGHS on 1,500 random cases (including ties and line outages), with LMPs agreeing to within 4e-9.
- **The NYISO data is real.** The four public Jul–Aug 2026 archives reproduce the repo's numbers exactly.
- **It builds and mostly passes.** The build is clean with no warnings, and 12 of the 13 tests pass.

### What breaks the headline numbers

- **FTRs are settled on Real-Time prices.** Real FTRs/CRRs settle on Day-Ahead prices, and the repo's own guide (`docs/TRADER_MASTERCLASS_GUIDE.md:73`) says Day-Ahead. The code (`ftr_portfolio.py:229`) uses `rt_lmp`.
  - The simulator also leaves forced outages out of DA, so the strategy is built to profit from the gap.
  - Settling on DA cuts FTR PnL from $7.28M to $3.31M.
- **The auction price is hard-coded.** It is `0.88 × trailing DA spread + 0.25` (`ftr_portfolio.py:158`). Without the 0.88 discount, FTR PnL falls to $1.91M.
- **Results depend on the seed.** Changing only the simulator seed moves combined PnL from -$3.87M to +$18.4M across 8 seeds. BESS net alpha is negative on 4 of 8, and 3 days make 60% of the reported PnL.
- **Some reported statistics are fallbacks, not measurements.** `backtest.py:26,32,39` returns Sortino = Sharpe × 1.4, Calmar = 10 and profit factor = 99.9 when there are no losing days.
- **The battery toll is a fudge factor.** It is `max(1.05·det, 0.52·model)` (`bess_tolling.py:412`), which gives $4.79/kW-mo. The model's own break-even for the same battery is $13.38.
- **The battery's gross record is optimistic, not proof of skill.** The 100% win rate and $0 drawdown come from three modelling choices:
  - it clears a full hour at the hourly average RT price with a perfect response;
  - it uses the same day's realized reserve-deployment fraction (`beta_day`, built from `rt_day` at `bess_tolling.py:498`);
  - it has no price impact.

  Clearing an offer curve at the realized price is legitimate for a price-taker. But deciding from previous-hour information drops net BESS from $2.43M to $0.55M.
- **The FTR "Mean-CVaR vs naive" comparison is a strawman.** Equal-weight long on all 8 paths makes $3.97M (Sharpe 2.35).

### Contradictions and overstated claims

- **"N-1 SCED" has no N-1 constraints.** It enforces no contingency constraints.
- **"245x faster than HiGHS" is not like-for-like.** It is measured against SciPy `linprog` including Python overhead, on a different grid.
- **The ERCOT terms and rules are wrong.**
  - ERCOT has CRRs, not FTRs.
  - ERCOT falls mainly under the Texas regulator, not FERC.
  - The cited rule, 18 CFR 1c.1, is likely the natural-gas rule; electricity is 1c.2 (LIKELY).
- **The "FERC guard blocked 4,351" count is wrong.** The actual number is 2,466.
- **"Bit-for-bit deterministic" fails on GCC.** The 1-thread path compiles differently (`ftr_monte_carlo.cpp`); a fix is in `evidence/nodex/determinism_fix.patch`.
- **The zero-leakage test can't catch the main problems.** It only corrupts data 20+ days ahead.
- **The gas hedge is broken.** It has a unit error, it raised volatility, and the code clips that result to 0%.

---

## polysurface (crypto options, prediction markets, order book)

**What it is:** a C++ L3 order book, an SVI volatility surface on Deribit BTC options, pricing of Kalshi and Polymarket binary and barrier contracts, and a market-making simulator.

### What's good

- **The order book is correct.** A randomized differential test against a naive reference book found 0 mismatches over 1.6M operations (including forced hash collisions and a full pool), and it is clean under UBSan.
- **The core option math holds up.**
- **The live snapshot looks genuine.** The Kalshi contract exists and settled NO.
- **The tests pass on Windows.** All 22 pass after a 2-line Windows `.dll` fix.

### What breaks it

- **The "phantom arbitrage" result comes from an unconverged fit.** The SVI fit stops at its 220-iteration cap (`svi_surface.py:151`) with the skew parameter still at its starting value. Run to convergence, the "-3.5 bps, no edge" headline becomes about +103 bps, a BUY_YES signal, which reverses the conclusion.
- **The intraday variance curve barely moves the price.** It explains about 3 bps of the 270 bps move, yet the docs and resume credit it for the result.
- **The "200 bps fee" is a 1-contract rounding effect.** At 10+ contracts the edge is +26 to +31 bps. The tail-bracket "-81.9% EV" analysis has the same rounding problem.
- **The nanosecond latencies are timer ticks.** "2.6 ns modify" is 1–3 ticks of Apple's 41.67 ns clock divided by 16.
  - Throughput is quoted as 25.4M, 35.9M, 47.8M and 44.8M msg/s across commits, plus 35M in the repo description; we measured 38–40M.
  - About 40% of the benchmark's cancels and modifies hit ids that are already gone.
- **The backtest is circular.**
  - The simulator builds quotes from the strategy's own SVI model and injects mispricings on 78% of days.
  - A test pins combined Sharpe between 2.0 and 5.5 and requires the naive baselines to lose (`tests/test_desk_greeks_and_slv.py:58-64`).
  - A profitable naive baseline (Sharpe 2.19) is left out of the README.
- **The market-maker comparison is rigged.** Only the Glosten-Milgrom mode gets a hedge (`lob_engine.cpp:1398`).
  - $10.64 of its $11.39 profit is hedge profit; without the hedge it makes -$9.59.
  - The hedge price and the final mark both use the true outcome.
- **The model labels don't match the code.** "Avellaneda-Stoikov", "VPIN", "SLV", "local vol" and the BGK correction do not describe what the code does. The BGK correction is also wrong here, because settlement uses each candle's low.
- **Several stated facts are wrong.** The "$365.50 on BTC-PERP" is actually a fade of Polymarket histories. The US equity open is 14:30 UTC, not 15:00.

### Engineering gaps

- **No LICENSE file.**
- **CI has never run.** The Actions budget is exhausted.
- **The dashboards are duplicates.** `docs/index.html` and `dashboard/index.html` are byte-identical.
- **The "empirical" CSVs are synthetic.**
- **Large books hang.** `ps_lob_create` hangs for sizes above 2^30.
- **IOC/FOK reuse the post-only flag.** The post-only argument is silently reused as the IOC/FOK flags.
- **The numpy pin is wrong.** The package says numpy ≥ 1.24, but the tests need numpy 2.0.

---

## Signs of generated code and docs, in both repos

- **One-day histories.** Each repo was written in a single day over 5–6 commits, with messages like "Humanize documentation: remove AI jargon" and "Elevate to institutional trading depth".
- **Inflated names and fake precision.** Code and docs are full of buzzword names and figures quoted to the cent.
- **Interview kits inside the repos.** Each has a "masterclass" interview guide and a resume and cold-email kit.
- **Tests that lock in the narrative.** Several tests assert the story instead of catching bugs.

## Biggest risk

The resume kits and cold emails (to Optiver, SIG, Jane Street, IMC) quote these simulated numbers as achievements. An interviewer can unravel most of them with one question each: "What do your FTRs settle on?", "Sharpe across seeds?", "How do you time 2.6 ns?". The polysurface kit also commits personal details (citizenship, SAT score, class year) to the repo, so consider moving it out.

## How to make them strong

1. **Lead with what is real.** That means the verified solver, the order book and its randomized differential test, and the real NYISO and live-snapshot analysis.
2. **Fix the critical bugs.**
   - Settle FTRs on DA.
   - Remove the 0.88 auction discount and the toll fudge.
   - Run the SVI fit to convergence.
   - Drop the fallback statistics.
   - Give every market-making mode the same hedge.
3. **Report honestly.**
   - Show results across many seeds, with confidence intervals.
   - Benchmark latency with histograms and a realistic book size.
   - Keep the losing and profitable baselines in the README.
   - Stop tests from pinning Sharpe ranges.
4. **Rewrite the resume claims.** Focus on what was built and what was learned, not dollar figures from a simulator. "The apparent edge disappears after fees and a converged fit" is more credible than a large PnL number.

The full reviews have the exact evidence and a prioritized fix list for each project.
