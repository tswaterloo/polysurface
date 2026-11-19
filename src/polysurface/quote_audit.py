"""Audit same-settlement BTC digitals and brackets in one archived Kalshi snapshot."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal, ROUND_CEILING
import json
from pathlib import Path
import re

ARCHIVE = Path(__file__).resolve().parents[2] / "artifacts" / "real_live_bundle.json"
CENT = Decimal("0.01")
PREDICATE = re.compile(r"is (above|below|between) (\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))? at ")


def _fee(contracts: int, price: Decimal) -> Decimal:
    """Assume one fill per leg on the 7% quadratic schedule, rounded up to cents."""
    return (Decimal("0.07") * contracts * price * (1 - price)).quantize(CENT, rounding=ROUND_CEILING)


def kalshi_taker_fee_usd(contracts: int, price_prob: float) -> float:
    return float(_fee(contracts, Decimal(str(price_prob))))


def settlement_interval(market):
    # Require the two-decimal BRTI convention and identical wording outside the predicate.
    rules = market.get("rules_primary") or ""
    match = PREDICATE.search(rules)
    if (not match or "Bitcoin Real-Time Index (BRTI)" not in rules
            or (market.get("custom_strike") or {}).get("round_digits") != "2"
            or Decimal(str(market.get("notional_value_dollars") or 0)) != 1
            or not market.get("close_time") or market.get("status") != "active"):
        return None
    kind, lo, hi = match.groups()
    if kind == "below" and market.get("strike_type") == "less":
        boundary = (Decimal("-Infinity"), Decimal(lo))
    elif kind == "above" and market.get("strike_type") == "greater":
        boundary = (Decimal(lo) + CENT, Decimal("Infinity"))
    elif kind == "between" and market.get("strike_type") == "between" and hi:
        boundary = (Decimal(lo), Decimal(hi) + CENT)
    else:
        return None
    terms = (market["close_time"], PREDICATE.sub("is [condition] at ", rules), market.get("rules_secondary"))
    return terms, boundary


def _quote(legs, size):
    gross = Decimal(0)
    fees = Decimal(0)
    capacity = []
    for market, side in legs:
        price = Decimal(str(market.get(f"yes_{side}_dollars") or 0))
        depth = Decimal(str(market.get(f"yes_{side}_size_fp") or 0))
        if not 0 < price < 1 or depth <= 0:
            return None
        capacity.append(depth)
        gross += price if side == "bid" else -price
        fees += _fee(size, price)
    if min(capacity) < size:
        return None
    return {"net_usd": float(size * gross - fees), "fees_usd": float(fees),
            "gross_per_set": float(gross), "max_displayed_sets": float(min(capacity))}


def audit_brackets(bundle: dict, sizes: tuple[int, ...] = (1, 100)) -> list[dict]:
    """Each matched bracket has B = D(low) - D(high) on every rounded settlement."""
    if any(type(size) is not int or size <= 0 for size in sizes):
        raise ValueError("Sizes must be positive whole contracts")
    thresholds = {}
    brackets = []
    for event in bundle.get("kalshi", {}).get("events", []):
        for market in event.get("markets", []):
            match = settlement_interval(market)
            if match is None:
                continue
            terms, (lo, hi) = match
            # The range series can have a duplicate upper-tail ticket. Always quote the
            # dedicated threshold series for this three-leg benchmark, regardless of page order.
            if hi.is_infinite() and market["ticker"].startswith("KXBTCD-"):
                thresholds[terms, lo] = market
            elif lo.is_finite() and hi.is_finite():
                brackets.append((terms, (lo, hi), market))


    rows = []
    for terms, (lo, hi), bracket in brackets:
        lower, upper = thresholds.get((terms, lo)), thresholds.get((terms, hi))
        if lower is None or upper is None:
            continue
        for direction, sides in (("buy lower", ("ask", "bid", "bid")),
                                 ("sell lower", ("bid", "ask", "ask"))):
            legs = list(zip((lower, upper, bracket), sides))
            for size in sizes:
                quote = _quote(legs, size)
                rows.append({"lower": lower["ticker"], "upper": upper["ticker"],
                             "bracket": bracket["ticker"], "direction": direction,
                             "size": size, "quote": quote})
    return rows


def summary(rows: list[dict]) -> list[dict]:
    counts = Counter()
    for r in rows:
        counts[r["size"], "matched"] += 1
        if r["quote"] is not None:
            counts[r["size"], "sized"] += 1
            if r["quote"]["net_usd"] > 0:
                counts[r["size"], "positive"] += 1
    return [{"contracts_per_leg": size, "matched_directions": counts[size, "matched"],
             "within_displayed_size": counts[size, "sized"], "positive_after_fees": counts[size, "positive"]}
            for size in sorted({r["size"] for r in rows})]


if __name__ == "__main__":
    bundle = json.loads(ARCHIVE.read_text())
    rows = audit_brackets(bundle)
    print(json.dumps({"capture": bundle["fetched_at_utc"], "summary": summary(rows),
                      "example": [r for r in rows if r["bracket"] == "KXBTC-26NOV1817-B64625"]}, indent=2))
