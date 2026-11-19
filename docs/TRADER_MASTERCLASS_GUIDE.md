# Walking through Polysurface at a whiteboard

## Start with the trade

Draw a number line with breaks at 64,500 and 64,750. Use the rounded BRTI settlement value on the horizontal axis. Fill in this table from the contract language.

| Settlement | Lower YES | Upper YES | Bracket YES | Short lower + long upper + long bracket |
| --- | ---: | ---: | ---: | ---: |
| Below 64,500 | 0 | 0 | 0 | 0 |
| 64,500 through 64,749.99 | 1 | 0 | 1 | 0 |
| At least 64,750 | 1 | 1 | 0 | 0 |

At the archived quotes, sell the lower YES for 61¢, pay 55¢ for the upper YES and 7¢ for the bracket. The three tickets cost 1¢ net before fees and have zero net payout at settlement. On a binary venue the sale can be implemented by buying NO at the complementary ask. That requires upfront collateral. The economic P&L after the complementary $1 payoff is the same.

## Why order size changes the answer

For this exercise the fee in dollars is $\lceil100(0.07)n p(1-p)\rceil/100$ for a fill of $n$ tickets at price $p$. On one set the fees are 2¢, 2¢ and 1¢. On 100 sets the three fees are $1.67, $1.74 and $0.46. The resulting losses are 6¢ and $4.87. Splitting the 100-lot into separately rounded executions could cost more.

Try changing the bracket ask to 4¢ in the trading exercise. Before fees, the gross edge is 2¢ per set. Check both sizes and work out why that hypothetical improvement still falls short. Then try 1¢. Which size works? Check displayed size, timestamps and execution order before describing any positive number as attainable.

## From one identity to every ticket in an expiry

Suppose a ticket pays one dollar when the final index is below a strike. Call its state price $F(k)$. The difference $F(H)-F(L)$ prices the bracket between two strikes. An ask of 7¢ for the bracket implies $F(H) \le F(L)+0.07$. Draw an arrow from L to H labeled 0.07. A bid of 6¢ gives a reverse arrow labeled −0.06. Add monotonicity arrows and cash limits at the two tails. Quotes apply only to their stated side at the chosen size.

A path adds inequalities. The cheapest path between two strikes gives the tightest upper bound implied by the other quotes. A cycle with negative total cost would say a state price is strictly less than itself. The quote edges identify the legs, and monotonicity accounts for payoff dominance. If every inequality is feasible, differences between consecutive state prices give a witness you can check by adding intervals. This is a price-consistency argument and needs no assumption about the next BTC return.

**Whiteboard challenge.** Remove the $64,500–$64,749.99 bracket. Sell the lower threshold and buy the upper one, both in size 100. Net proceeds after fees are $59.33 − $56.74 = $2.59. Reverse those legs and the hedge costs $63.65 − $52.26 = $11.39. Divide each by 100. These are bounds obtained without looking at either original bracket quote.

**Challenge the certificate.** In the quote audit, reduce the bracket's hypothetical ask to 2¢ and select a lot of 100. Buying the bracket costs $2.14 including fees. The two threshold legs bring in $2.59. All three fully filled legs would lock in $0.45 in every state. At a 3¢ ask the solver again finds a consistent distribution. At one contract even a 1¢ ask only breaks even on this package because each leg fee rounds up separately. The experiment changes the bracket to a one-sided offer, leaving the other tickets untouched.

**Empirical check.** At size 100, 172 direction-observations had size on the three required sides across both captures. Of these, 134 also had two-sided quotes on every leg, so a midpoint comparison was possible. There were 35 positive apparent midpoint edges and zero positive crossed-price edges. Their maximum apparent edge was 1.5¢ per set. The observations share strikes and expiries. They cannot support a statistical estimate treating each direction as an independent trade.

**Execution challenge.** In the replay, miss only the bracket at size 100. Outside the interval the thresholds offset and you keep $2.59. Inside it the short lower threshold loses $100 and total P&L is −$97.41. Reveal the official fixing only after choosing whether to take that risk. Official resolutions check the mapping between written rules and payoffs. A realized outcome cannot establish the quality of an ex-ante directional forecast.

## Why the options comparison answers a different question

For a smooth European call-price curve under deterministic discounting, $-D^{-1}\partial C/\partial K$ gives risk-neutral survival at a strike and $D^{-1}\partial^2 C/\partial K^2$ gives the density. Adjacent listed call prices only approximate a slope. With a volatility smile, differentiating the call price includes a strike-dependent volatility term. The simple Black–Scholes digital using one constant IV misses that term.

Deribit has maturities on either side of Kalshi's close. One estimator blends survival probabilities at the two expiries. The other blends raw SVI parameters on a clock weighted by squared historical hourly BTC returns. The two methods change both the quantity interpolated and the time weights. Their difference cannot identify an isolated “US open effect.” The implementation penalizes butterfly and calendar violations at sampled points. That provides a numerical diagnostic with finite coverage.

At a 62¢ ask, a one-lot buyer needs 64¢ after fees. The archived model fit and a rerun fall on opposite sides of that threshold. A risk-neutral option price includes the market price of risk. Turning it into expected trading profit would also require a physical probability estimate or a sufficiently faithful hedge.

## Give a counterexample to the hedge

Assume the Kalshi observation averages $64,499, and that BTC subsequently settles at $65,100 on Deribit. A long $64,500 YES pays zero. A short normalized $64k–$65k vertical pays out its full dollar to its buyer. Both legs can lose together. Even with simultaneous settlement on the same index, the spread would pay about 50¢ at the strike while the digital jumps by $1.

The hedge quote converts BTC premiums at the observed spot index and uses the relevant bid or ask and capped fee for each option leg. The book summaries lack matched executable size on both legs. Funding, fill timing, expiry mismatch and index basis remain.

## Which evidence would change the decision?

- **A claim about the same-venue identity.** Different observation windows, oracle rules or rounding break the state table. A new capture with timely quotes, positive net cash and all three sizes would warrant checking the cost of a missed leg.
- **A claim about options fair value.** Save independent captures before settlement, freeze both estimators in advance, record outcomes and compare probability scores against the market quote. Use separate dates for evaluation and account for common BTC exposure. This archive supplies a worked example.
- **A claim about a strategy.** The simulator injects dislocations and informed flow. It also groups 21-day settlement P&L by entry date. Its annualized statistics cannot establish a tradable return stream. Its most informative checks are payoff accounting, inventory limits and behavior when depth runs out.

## If the interviewer wants systems detail

A resting order lives in a fixed arena. A hash lookup finds its node, then links remove it from a price-level FIFO. Reducing quantity preserves its position. Increasing quantity loses priority. Probe chains and hash deletions have data-dependent cost. A bitset tracks occupied price levels. A fill-or-kill request checks available depth before mutating the book.

Run the native benchmark and name the hardware, message mix, sample size and timing boundary. Throughput counts attempted synthetic messages, including cancels or modifications of orders that may already have traded. The operation histogram measures per-operation averages within batches of 16. A true per-order tail-latency study would need a different measurement protocol.

The Frank–Wolfe exercise uses a matrix with contracts as rows and atomic outcomes as columns. Any coherent probability vector over outcomes maps to coherent marginal prices. A midpoint outside that set motivates checking the bid and ask. Given a proposed trade vector, enumerate every outcome's payoff, subtract side-specific entry costs and test the smallest remainder. Sizes and fills are a separate step. The three-contract audit is a small instance you can solve without a numerical optimizer.

## A one-minute rehearsal

Pick the three quotes from the table. Explain the zero payoff in each state, compute the six-cent loss, then explain why reversing the legs runs into a 0.10-contract bid. Finish with the later-expiring call spread counterexample. If you can repeat the calculation at a different price and size, you can take the conversation wherever the interviewer wants to go.
