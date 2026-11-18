# Polysurface: Resume Bullets & Cold Outreach

Repository: `https://github.com/tswaterloo/polysurface` (private)  
Live demo: `docs/index.html` (zero-dependency HTML5 cockpit)

All benchmarks and figures match `artifacts/latest_results.json` (`make all`), `tests/` (`22/22 OK`), and `./build/polysurface_bench` (`make bench`).

---

## 1. Resume Strategy for Quant Trading

1. **Education line:**  
   `University of Waterloo — B.ASc. Electrical Engineering (Co-op), Class of 2029`  
   `US Citizen | SAT: 1580 (800 Math) | 5th of 86 — Waterloo Quant Trading Competition`  
   Leave off GPA when it is below 3.5. Lead with SAT Math and the competition result instead.

2. **Order of sections:**  
   Put StageRail first under Experience (`StageRail — Systematic Trader, $100K Live Capital`). Put personal projects (`Polysurface`, `Nodex`) under Projects directly below.

3. **No simulated Sharpes on the resume:**  
   Listing simulated backtest Sharpes (e.g. 4.63) on a student resume triggers skepticism. The $100K live capital at StageRail already proves live execution. For Polysurface, emphasize concrete findings from real market data: auditing 958 Deribit options, disproving a 270 bps phantom arbitrage, and measuring Kalshi's $1.40 50-bracket ask sum.

---

## 2. Master Resume Bullets (1-Page LaTeX / Jake's Template)

Use this 3-bullet block under `Projects`:

> **Polysurface — Options Vol Surface, Prediction Markets & C++20 Order Book**  
> - Priced live Kalshi and Polymarket BTC contracts against 958 Deribit options. Showed an apparent 2.7% strike mispricing disappears (-3.5 bps net) after adjusting for US-open intraday volatility and exchange fees.  
> - Modeled Polymarket one-touch contracts using an SLV barrier mixture (2.7¢ out-of-sample error across 7 barriers vs. 6.6¢ under flat Black-Scholes), and analyzed why Kalshi's 50-bracket market trades at a $1.40 ask sum.  
> - Built a zero-allocation C++20 limit order book (45M msgs/sec on M1) with single-probe open addressing and a stack-allocated Frank-Wolfe convex solver (20x faster than SciPy) to test execution against informed order flow.

---

## 3. Desk-Specific Variants

### Variant A: Options & Volatility Trading
*(Optiver, Jane Street, SIG, IMC, Akuna, Five Rings)*

**Polysurface — Cross-Venue Vol Surface, Exotics Pricing & Order Book** | *C++20, Python*
- Audited 958 live Deribit BTC options against Kalshi binary contracts. Proved that linearly interpolating digital probabilities across calendar dates creates a false 270 bps arbitrage signal, which drops to -3.5 bps once total variance is interpolated along BTC's intraday activity curve (where 15:00 UTC carries 3.2x average hourly variance).
- Calibrated a stochastic-local-volatility mixture ($\hat{\lambda} = 0.613$) with Broadie-Glasserman-Kou discrete monitoring corrections across 7 live Polymarket one-touch barriers, lowering cross-validated pricing error from 6.6¢ to 2.7¢.
- Evaluated digital pin risk on a live 3-strike ladder. Showed that static call-spread hedges absorb 87% of broad market selloffs but leave 95% of discrete pin risk unhedged within $150 of the strike due to the sign flip in digital gamma.

### Variant B: Low-Latency C++ & Quantitative Research
*(HRT, Citadel Securities, Jump Trading, DRW, Tower Research)*

**Polysurface — Zero-Allocation C++20 Order Book & Convex Solver** | *C++20, arm64, Python*
- Designed an intrusive 32-byte order book in C++20 using contiguous node pools, two-level 64-bit price bitsets (`countl_zero`/`countr_zero`), and single-probe Fibonacci open addressing with Knuth backward-shift deletion.
- Replays 44.8M messages/second with 5.2 ns cancel and 2.6 ns modify latencies on Apple M1. Implemented post-only, IOC partial fills, and atomic fill-or-kill depth checks without dynamic allocation.
- Wrote a stack-allocated Pairwise Frank-Wolfe solver in C++ that projects market probabilities onto no-arbitrage polytopes in 380 µs (20x faster than SciPy SLSQP at identical numerical precision).
- Tested a Glosten-Milgrom market maker against simulated informed jumps. Updating Bayesian beliefs on trade flow kept inventory within 66 contracts, while fixed-spread quoting was run over for 150+ contracts.

### Variant C: Crypto & Event-Driven Trading
*(Wintermute, Cumberland, Kalshi, Flow Traders)*

**Polysurface — Event Contract Pricing, Overround & Execution Engine** | *C++20, Python*
- Audited live order books across Deribit, Kalshi, and Polymarket. Decomposed Kalshi's $1.40 50-bracket ask sum into 16 active core brackets ($0.58 bid / $0.95 ask) and 34 out-of-the-money wing contracts whose 1¢–2¢ minimum tick sizes create an 82% expected loss for retail takers.
- Calibrated one-touch barrier prices on Polymarket using an SLV mixture model, and used a 7x17 stopping-time polytope to confirm forward conditional probabilities remained arbitrage-free.
- Measured adverse selection on 721 hours of BTC trade data, showing naive short-term mean-reversion lost money on macro release days. Built a queue-reactive quoting model that pulls bids when order flow imbalances signal informed trading.

---

## 4. Cold Outreach Emails

Keep each email short, specific, and focused on one technical detail relevant to the desk.

### Email 1: Volatility & Options Desks (Optiver, SIG, Jane Street, IMC)
**Subject:** Waterloo EE / Summer 2027 Trading

Hi [First Name],

I'm a second-year Electrical Engineering student at Waterloo (US citizen, 1580 SAT / 800 Math, 5th of 86 in the Waterloo Quant Trading Competition) managing a $100K systematic book at StageRail.

I recently built Polysurface, a C++20 and Python project that prices Kalshi and Polymarket event contracts against live Deribit options surfaces. One interesting finding: a seemingly obvious 270 bps arbitrage between Deribit and Kalshi on BTC strikes disappears completely (-3.5 bps net) once you account for the 3.2x volatility spike around the US market open and Kalshi's fee structure.

I also wrote an SLV barrier calibration for Polymarket one-touch contracts and a 45M msg/s order book in C++20.

The private repository and interactive browser cockpit are linked below. I would welcome the chance to speak for 10 minutes about Summer 2027 trading opportunities.

Best regards,  
Tanush Shah  
[GitHub link] | [Cockpit demo link]

---

### Email 2: Automated Trading & Systems Desks (HRT, Citadel Securities, Jump, DRW)
**Subject:** Waterloo EE / low-latency C++20 order book

Hi [First Name],

I'm a sophomore Electrical Engineering student at Waterloo (US citizen, 800 SAT Math, 5th of 86 in UW Quant Comp) trading $100K in live systematic capital at StageRail.

I recently wrote Polysurface, an intrusive C++20 limit order book that runs at 44.8M messages/second on M1 with 5.2 ns cancel times. It uses 32-byte cache-aligned nodes, two-level 64-bit bitsets for constant-time BBO lookups, and single-probe Fibonacci hashing with Knuth backward-shift deletion to avoid memory allocation on order operations.

I also added a stack-allocated Frank-Wolfe solver that checks multi-leg arbitrage bounds in 380 µs (20x faster than SciPy).

I have attached my resume and linked the private repo below. I would appreciate 10 minutes to discuss Summer 2027 trading roles.

Best regards,  
Tanush Shah  
[GitHub link]

---

### Email 3: Crypto & Prediction Market Desks (Wintermute, Cumberland, Kalshi)
**Subject:** Waterloo EE / Deribit & prediction market pricing

Hi [First Name],

I'm a second-year Waterloo EE student (US citizen, $100K live book at StageRail, 5th of 86 in UW Quant Comp) targeting Summer 2027 trading internships.

I built Polysurface to study how prediction markets like Kalshi and Polymarket interact with Deribit options. A few things I mapped out using live book data:
- Why Kalshi's 50-bracket BTC market trades at a $1.40 ask sum (driven by the 1¢ minimum tick on 34 inactive wings, creating an 82% taker penalty).
- Why naive cross-venue calendar arbitrages vanish once you calibrate along BTC's intraday variance curve.
- A 45M msg/s C++20 order book simulating how informed flow runs over fixed-spread market makers during news jumps.

I would love to walk through the repo and interactive simulator with someone on the desk.

Best regards,  
Tanush Shah  
[GitHub link] | [Cockpit demo link]
