# Polysurface

**35 BTC trades looked profitable at midpoints. All 35 disappeared at the bid and ask, before fees.** Polysurface tests whether overlapping event contracts can be bought and sold for less than their settlement payoff. The study matches contract rules, screens actual quoted sizes, and checks later outcomes. Its graph solver produces a consistent set of state prices or returns the conflicting quote legs.

[One-page research brief (PDF)](docs/Polysurface-research-brief.pdf) · [Standalone trade replay (download HTML and open in a browser)](docs/index.html) · [Interview walkthrough](docs/TRADER_MASTERCLASS_GUIDE.md)

## One trade you can check by hand

At the November 17 capture, three contracts referred to the same November 18 observation of the BTC Real-Time Index (BRTI), rounded to cents. A ticket paying $1 at or above $64,500 is worth exactly the same at settlement as these two tickets together:

- $1 if the index finishes from $64,500 through $64,749.99.
- $1 if it finishes at or above $64,750.

| YES contract | Bid | Ask |
| --- | ---: | ---: |
| At or above $64,500 | 61¢ | 62¢ |
| $64,500 through $64,749.99 | 6¢ | 7¢ |
| At or above $64,750 | 54¢ | 55¢ |

Selling the first ticket and buying the other two brings in 61¢ and costs 62¢. Settlement cash flows cancel in every state. One of each loses **6¢ after fees**. At 100 of each, the displayed size supports a **$4.87 loss**, including $3.87 in fees. Reversing the trade runs into a different constraint. The 6¢ bid on the bracket is for **0.10 contracts**.

## How often did the identity survive the spread?

The audit matches primary settlement wording outside the strike predicate, secondary rules, close time, two-decimal rounding and $1 payout. Each bracket identity has two directions. At 100 contracts per leg:

| UTC capture | Matched directions | All three sides have size | Also two-sided on all legs | Positive at midpoints¹ | Positive crossing¹ | Positive after fees, all sized |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nov 17, 23:31 | 624 | 91 | 65 | 9 | 0 | 0 |
| Nov 19, 07:02 | 252 | 81 | 69 | 26 | 0 | 0 |

¹ Compared on the same 134 direction-observations with sufficient size on the required side and a valid two-sided quote on every leg. The largest favorable midpoint discrepancy was 1.5¢ per set. Both snapshots contain the November 20 expiry. Counts include repeated observations and complementary directions. Fees assume one fill per leg under the general 7% quadratic taker schedule. The REST quotes were collected sequentially. [Original capture](artifacts/real_live_bundle.json) · [Timestamped follow-up and official results](artifacts/observations/2026-11-19.json.gz)

**What happened at settlement?** The exchange subsequently finalized two of the original closes. All **264 matched identities** agreed with the three official YES/NO results and with the reported BRTI fixing. These are 264 applications of the payoff rules to **two price observations**. The worked trade settled at $62,240.20. If the bracket had failed to fill, that particular outcome would have made $2.59, while a fixing inside the bracket would have lost $97.41. The replay lets you remove individual fills before revealing the outcome.

## Can the rest of the book price a missing contract?

Write $F(k)$ for the price of $1 paid when the rounded fixing is below $k$. A bracket on $[L,H)$ has state price $F(H)-F(L)$. An ask caps that difference. A bid puts a floor under it. Each inequality becomes a directed edge. Bellman–Ford either finds a negative-cost cycle or returns feasible values for $F$. Differences between successive values give nonnegative state weights that sum to one. Summing the weights inside a ticket independently checks the certificate against its quote.

Across **five capture–expiry combinations**, all size-qualified quote sides were consistent even before fees, at both 1 and 100 contracts. This rules out a strictly positive guaranteed gain at those screened quotes under the static payout assumptions. The satisfying distribution need not be unique or predictive.

Remove both quotes for the example bracket. At 100 per leg, shortest paths through the remaining quotes imply a **2.59¢ to 11.39¢** interval including hedge-leg fees. The two optimal paths each use the adjacent thresholds. The observed 6¢ / 7¢ bracket sits inside. [Exact decimal solver](src/polysurface/interval_book.py) · [Independent payoff and certificate tests](tests/test_research_archive.py)

## What changes when the hedge is a Deribit option?

The same 62¢ Kalshi ask breaks even at **64.00¢** for one ticket and **63.65¢** per ticket for a single 100-lot fill. Those are cash costs. The option-implied probability depends on the fitted smile and how its parameters are interpolated to the Kalshi close.

The original saved fit gave **63.96¢**. A Linux rerun of the original calibration on the same inputs gave **64.11¢**. The joint optimizer reached its iteration limit in that rerun. The two estimates straddle the one-lot break-even, so the fitted margin is too fragile to motivate a trade here. Both fits are estimates under a pricing measure. The closest quoted $64k–$65k call spread pays on a ramp and expires at 08:00 UTC, ten hours **after** the binary's 22:00 UTC observation. Buying the ticket and selling the spread leaves exposure to a subsequent BTC move and an index mismatch. [Original saved result](https://github.com/tswaterloo/polysurface/blob/d24d746/artifacts/latest_results.json) · [Current results and software versions](artifacts/latest_results.json)

## Reproduce

Run from the repository root with Python 3.10 or newer.

```sh
make study              # Both observations, midpoint comparison and resolution checks
make serve              # Open http://localhost:8766 for the bundled interactive notebook
```

To inspect every quote row and pricing certificate, run `PYTHONPATH=src python -m polysurface.research --full`. To record a new observation, run `PYTHONPATH=src python -m polysurface.capture /tmp/new-btc.json.gz` and replay it with `PYTHONPATH=src python -m polysurface.research --followup /tmp/new-btc.json.gz`. Each response retains its request URL and receipt time. New data is written to a fresh file.

For the full pipeline, install CMake 3.16+, Make, a C++20 compiler, and the Python dependencies in a virtual environment.

```sh
python -m pip install -e .
make test               # Matching, pricing, solver and execution invariants
make bench              # Time a synthetic 5M-message in-memory replay on this machine
make all                # Refit, run simulations and regenerate the JSON and HTML
```

**Data provenance.** The raw bundle records a fetch start of 2026-11-17 23:31:56 UTC. The two CSVs with “empirical” in their filenames are generated fixtures. The 90-day strategy comparison generates its own regimes, flow and mispricings. It books 21-day settlement P&L against entry dates, so its curve omits daily marks and collateral. The seven-contract Polymarket barrier exercise fits a weighted average of two touch probabilities to quoted mids. Its leave-one-contract-out error measures fit within the same snapshot. Fresh captures from `make fetch-live` go to `artifacts/latest_live_capture.json`. [Fixture generator](src/polysurface/data_connector.py) · [Market simulator](src/polysurface/simulator.py)

**Systems work.** The C++20 book uses fixed storage, FIFO price queues, indexed cancels and IOC/FOK handling. The benchmark records all five replay runs and reports the median in the notebook. Its operation percentiles summarize 16-operation batch averages. The Frank–Wolfe solver, SVI grid checks and market-maker simulations are available in the full pipeline. [Interactive notebook](docs/index.html) · [Interview walkthrough](docs/TRADER_MASTERCLASS_GUIDE.md)

[Résumé wording and outreach draft](docs/resume_and_cold_email_kit.md)
