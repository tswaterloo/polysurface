# Polysurface

**When do three BTC event contracts have identical combined cash flows, and can you trade the difference?** Polysurface uses archived Kalshi quotes to answer that question before bringing in an options model. The core study runs offline with Python's standard library.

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

The audit matches primary settlement wording outside the strike predicate, secondary rules, close time, two-decimal rounding, and $1 payout. It found **312 bracket identities across three expiries** in the bundled capture. Each identity has two directions. The table counts a direction only when every required side shows a price and enough size.

| Contracts per leg | Matched directions | All three sides have size | Positive after fees |
| ---: | ---: | ---: | ---: |
| 1 | 624 | 123 | 0 |
| 100 | 624 | 91 | 0 |

Fees assume a single fill on each leg under the general quadratic taker schedule, rounded up to the cent per leg. The REST responses were collected sequentially. These counts describe one cross-section and one family of trades. Partial fills would leave directional exposure. [Raw snapshot](artifacts/real_live_bundle.json) · [Audit code](src/polysurface/quote_audit.py)

## What changes when the hedge is a Deribit option?

The same 62¢ Kalshi ask breaks even at **64.00¢** for one ticket and **63.65¢** per ticket for a single 100-lot fill. Those are cash costs. The option-implied probability depends on the fitted smile and how its parameters are interpolated to the Kalshi close.

The original saved fit gave **63.96¢**. A Linux rerun of the original calibration on the same inputs gave **64.11¢**. The joint optimizer reached its iteration limit in that rerun. The two estimates straddle the one-lot break-even, so the fitted margin is too fragile to motivate a trade here. Both fits are estimates under a pricing measure. The closest quoted $64k–$65k call spread pays on a ramp and expires at 08:00 UTC, ten hours **after** the binary's 22:00 UTC observation. Buying the ticket and selling the spread leaves exposure to a subsequent BTC move and an index mismatch. [Original saved result](https://github.com/tswaterloo/polysurface/blob/d24d746/artifacts/latest_results.json) · [Current results and software versions](artifacts/latest_results.json)

## Reproduce

Run from the repository root with Python 3.10 or newer.

```sh
make study              # Archive time, coverage by size and both sides of the worked trade
make serve              # Open http://localhost:8766 for the bundled interactive notebook
```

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
