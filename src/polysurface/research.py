"""Replay the quote-time decisions, then join finalized results by ticker for scoring."""

import argparse
from collections import Counter
from decimal import Decimal
import gzip
import json
from pathlib import Path

from polysurface.interval_book import certify, implied_bracket, settlement_books
from polysurface.quote_audit import ARCHIVE, audit_brackets, summary

FOLLOWUP = ARCHIVE.parent / "observations/2026-11-19.json.gz"
CASE = "KXBTC-26NOV1817-B64625"


def check_resolutions(markets, rows, pages):
    settled = {m["ticker"]: m for p in pages for m in p["body"]["event"]["markets"]
               if m["status"] == "finalized" and m["result"] in ("yes", "no")}
    results = {}
    for terms, contracts in markets.items():
        for m, (lo, hi) in contracts:
            outcome = settled.get(m["ticker"])
            if outcome is None:
                continue
            fix = Decimal(outcome["expiration_value"])
            bit = int(outcome["result"] == "yes")
            results[m["ticker"]] = (fix, bit, int(lo <= fix < hi), terms[0])

    checked = Counter()
    failures = []
    examined = set()
    for row in rows:
        legs = (row["lower"], row["upper"], row["bracket"])
        if legs in examined or not all(k in results for k in legs):
            continue
        examined.add(legs)
        lower, upper, bracket = [results[k] for k in legs]
        checked[bracket[3]] += 1
        if (len({v[0] for v in (lower, upper, bracket)}) != 1 or lower[1] != upper[1] + bracket[1]
                or any(v[1] != v[2] for v in (lower, upper, bracket))):
            failures.append(legs)
    return {"fixes": {close: str(fix) for fix, _, _, close in results.values()},
            "checked": dict(checked), "mismatches": failures,
            "case_fix": str(results[CASE][0]) if CASE in results else None,
            "case_results": {k: v[1] for k, v in results.items() if k in {
                CASE, "KXBTCD-26NOV1817-T64499.99", "KXBTCD-26NOV1817-T64749.99"}}}


def midpoint_comparison(rows, tickets, size):
    """Use exactly the same eligible directions for midpoint and crossed-price counts."""
    comparable = at_mid = at_touch = after_fees = 0
    largest_gap = Decimal(0)
    for r in rows:
        if r["size"] != size or r["quote"] is None:
            continue
        mids = []
        for role in ("lower", "bracket", "upper"):
            m = tickets[r[role]]
            bid = Decimal(m["yes_bid_dollars"] or 0)
            ask = Decimal(m["yes_ask_dollars"] or 0)
            if not (0 < bid <= ask < 1 and Decimal(m["yes_bid_size_fp"] or 0) > 0
                    and Decimal(m["yes_ask_size_fp"] or 0) > 0):
                break
            mids.append((bid + ask) / 2)
        if len(mids) != 3:
            continue
        gap = mids[0] - mids[1] - mids[2]
        if r["direction"] == "buy lower":
            gap = -gap
        comparable += 1
        at_mid += gap > 0
        at_touch += r["quote"]["gross_per_set"] > 0
        after_fees += r["quote"]["net_usd"] > 0
        largest_gap = max(largest_gap, gap)
    return {"size": size, "comparable": comparable, "at_mid": at_mid, "at_touch": at_touch,
            "after_fees": after_fees, "largest_mid_gap": float(largest_gap)}


def replay(path=FOLLOWUP):
    first = json.loads(ARCHIVE.read_text())
    with gzip.open(path, "rt") as f:
        followup = json.load(f)
    pages = followup["quote_pages"]
    second = {"fetched_at_utc": pages[0]["requested"], "kalshi": {
        "events": [e for p in pages for e in p["body"]["events"]]}}
    observations = []
    for bundle in (first, second):
        rows = audit_brackets(bundle)
        books = settlement_books(bundle)
        tickets = {}
        for book in books.values():
            for market, (lo, hi) in book:
                tickets[market["ticker"]] = {
                    "lo": str(lo), "hi": str(hi), "close": market["close_time"],
                    **{field: market.get(field) for field in ("yes_bid_dollars", "yes_ask_dollars",
                                                              "yes_bid_size_fp", "yes_ask_size_fp")}}
        observations.append({"tickets": tickets, "timestamp": bundle["fetched_at_utc"], "rows": rows, "summary": summary(rows),
                             "midpoints": [midpoint_comparison(rows, tickets, n) for n in (1, 100)],
                             "books": [{"close": terms[0], "contracts": len(book),
                                        "certificates": [certify(book, size, fees)
                                                         for size in (1, 100) for fees in (False, True)]}
                                       for terms, book in sorted(books.items())]})
    first_books = settlement_books(first)
    case_book = next(book for book in first_books.values() if any(m["ticker"] == CASE for m, _ in book))
    resolutions = check_resolutions(first_books, observations[0]["rows"], followup["resolution_pages"])
    scenarios = []
    for ask_cents in range(1, 8):
        # Replace the example bracket with a one-sided offer to avoid a crossed book.
        changed = [(dict(m, yes_ask_dollars=str(Decimal(ask_cents) / 100),
                         yes_bid_size_fp="0") if m["ticker"] == CASE else m, interval)
                   for m, interval in case_book]
        for size in (1, 100):
            proof = certify(changed, size)
            proof.pop("state_prices", None)
            scenarios.append({"ask_cents": ask_cents, **proof})
    return {"observations": observations, "resolutions": resolutions, "offer_scenarios": scenarios,
            "held_out_bracket": [implied_bracket(case_book, CASE, n) for n in (1, 100)]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--followup", type=Path, default=FOLLOWUP)
    parser.add_argument("--full", action="store_true", help="Include all quote rows and certificate witnesses")
    args = parser.parse_args()
    study = replay(args.followup)
    if not args.full:
        for obs in study["observations"]:
            del obs["tickets"]
            obs["example"] = [r for r in obs.pop("rows") if r["bracket"] == CASE]
            for book in obs["books"]:
                for cert in book["certificates"]:
                    cert.pop("state_prices", None)
    print(json.dumps(study, indent=2))
