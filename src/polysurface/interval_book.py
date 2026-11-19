"""Exact difference-constraint certificates for a book of $1 interval payoffs."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from polysurface.quote_audit import _fee, settlement_interval

LEFT = Decimal("-Infinity")
RIGHT = Decimal("Infinity")


@dataclass(frozen=True)
class Offer:
    # x[end] - x[start] <= cost. x[k] is the price of a dollar if settlement < k.
    start: Decimal
    end: Decimal
    cost: Decimal
    label: str


def _solve(edges):
    """Bellman–Ford with an implicit zero-weight source to every node."""
    nodes = sorted({node for e in edges for node in (e.start, e.end)})
    x = dict.fromkeys(nodes, Decimal(0))
    parent = {}
    for _ in nodes:
        updated = None
        for e in edges:
            bound = x[e.start] + e.cost
            if x[e.end] > bound:
                x[e.end] = bound
                parent[e.end] = e
                updated = e.end
        if updated is None:
            return x, []
    # Walk into the improving cycle, discarding the path leading away from it.
    node = updated
    for _ in nodes:
        node = parent[node].start
    cycle_start = node
    cycle = []
    while True:
        e = parent[node]
        cycle.append(e)
        node = e.start
        if node == cycle_start:
            return {}, cycle[::-1]


def _book_edges(markets, size, include_fees, boundaries=()):
    if type(size) is not int or size < 1:
        raise ValueError("A lot must contain a positive whole number of contracts")
    edges = []
    for market, (lo, hi) in markets:
        for side in ("bid", "ask"):
            p = Decimal(str(market.get(f"yes_{side}_dollars") or 0))
            depth = Decimal(str(market.get(f"yes_{side}_size_fp") or 0))
            if not 0 < p < 1 or depth < size:
                continue
            fees = _fee(size, p) if include_fees else Decimal(0)
            cost = (p if side == "ask" else -p) * size + fees
            start, end = (lo, hi) if side == "ask" else (hi, lo)
            edges.append(Offer(start, end, cost, f"{side} {market['ticker']}"))
    sides = len(edges)
    nodes = sorted({LEFT, RIGHT, *boundaries} | {node for e in edges for node in (e.start, e.end)})
    # Work in dollars for the entire lot to preserve exact arithmetic at every step.
    edges.extend(Offer(b, a, Decimal(0), "monotonicity") for a, b in zip(nodes, nodes[1:]))
    edges.extend([Offer(LEFT, RIGHT, Decimal(size), "buy cash"),
                  Offer(RIGHT, LEFT, Decimal(-size), "sell cash")])
    return edges, nodes, sides


def certify(markets, size, include_fees=True):
    """Certify or contradict displayed, size-qualified bounds for one settlement group."""
    edges, nodes, sides = _book_edges(markets, size, include_fees)
    x, cycle = _solve(edges)
    result = {"contracts_per_leg": size, "fees_included": include_fees, "quoted_sides": sides}
    if cycle:
        trades = [e for e in cycle if e.label.startswith(("bid ", "ask "))]
        cash = -sum(e.cost for e in trades)
        # Independently enumerate terminal outcomes for the actual ticket legs. The
        # proof may also use monotonicity or cash edges, which are never venue orders.
        pnl = []
        for fixing in nodes[:-1]:
            payout = sum(size * (1 if e.start < e.end else -1) for e in trades
                         if min(e.start, e.end) <= fixing < max(e.start, e.end))
            pnl.append(cash + payout)
        cycle_margin = -sum(e.cost for e in cycle)
        if min(pnl) < cycle_margin:
            raise ArithmeticError("Negative cycle fails the terminal payoff check")
        result.update(coherent=False, guaranteed_cash_usd=float(min(pnl)),
                      entry_cash_usd=float(cash), best_case_usd=float(max(pnl)),
                      cycle=[{"leg": e.label, "cost_usd": float(e.cost),
                              "from": str(e.start), "to": str(e.end)} for e in cycle])
    else:
        # Differences are nonnegative state prices with total mass equal to the lot.
        masses = [(a, b, x[b] - x[a]) for a, b in zip(nodes, nodes[1:])]
        result.update(coherent=True, state_prices=[
            {"from_inclusive": str(a), "to_exclusive": str(b), "mass_usd": float(m)}
            for a, b, m in masses if m > 0])
    return result


def implied_bracket(book, ticker, size):
    """Tight bounds from all *other* quotes. Each path sums to a hedge for the held-out ticket."""
    target = next((interval for m, interval in book if m["ticker"] == ticker), None)
    if target is None:
        return None
    lo, hi = target
    other = [(m, interval) for m, interval in book if m["ticker"] != ticker]
    edges, nodes, _ = _book_edges(other, size, True, target)
    _, cycle = _solve(edges)
    if cycle:
        return None

    def shortest(start, end):
        distance = dict.fromkeys(nodes, Decimal("Infinity"))
        distance[start] = Decimal(0)
        parent = {}
        for _ in range(len(nodes) - 1):
            changed = False
            for e in edges:
                candidate = distance[e.start] + e.cost
                if candidate < distance[e.end]:
                    distance[e.end] = candidate
                    parent[e.end] = e
                    changed = True
            if not changed:
                break
        path, node = [], end
        while node != start:
            e = parent[node]
            path.append({"leg": e.label, "cost_usd": float(e.cost)})
            node = e.start
        return distance[end], list(reversed(path))

    upper, upper_legs = shortest(lo, hi)
    reverse, lower_legs = shortest(hi, lo)
    return {"size": size, "bid_equivalent": float(-reverse / size), "ask_equivalent": float(upper / size),
            "lower_path": lower_legs, "upper_path": upper_legs}


def settlement_books(bundle):
    groups = defaultdict(list)
    for event in bundle["kalshi"]["events"]:
        if event.get("series_ticker") not in ("KXBTC", "KXBTCD"):
            continue
        for market in event["markets"]:
            match = settlement_interval(market)
            if match:
                terms, interval = match
                groups[terms].append((market, interval))
    return groups
