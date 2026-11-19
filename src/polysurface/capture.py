"""Record public Kalshi BTC quotes and later event results with request provenance."""

import argparse
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from polysurface.quote_audit import ARCHIVE

API = "https://api.elections.kalshi.com/trade-api/v2"


def fetch(path, params):
    url = API + path + "?" + urlencode(params)
    start = datetime.now(timezone.utc).isoformat()
    with urlopen(Request(url, headers={"User-Agent": "Polysurface-research/1"}), timeout=20) as response:
        body = json.load(response)
        return {"url": url, "requested": start, "received": datetime.now(timezone.utc).isoformat(),
                "http_date": response.headers.get("Date"), "body": body}


def collect():
    quotes, resolutions = [], []
    for series in ("KXBTC", "KXBTCD"):
        params = {"series_ticker": series, "status": "open", "limit": 100, "with_nested_markets": "true"}
        while True:
            page = fetch("/events", params)
            quotes.append(page)
            cursor = page["body"].get("cursor")
            if not cursor:
                break
            if params.get("cursor") == cursor:
                raise ValueError("API returned a repeated pagination cursor")
            params["cursor"] = cursor

    base = json.loads(ARCHIVE.read_text())
    start = quotes[0]["requested"]
    for event in base["kalshi"]["events"]:
        if event.get("series_ticker") not in ("KXBTC", "KXBTCD"):
            continue
        if not all(m["close_time"] < start for m in event["markets"]):
            continue
        resolutions.append(fetch("/events/" + event["event_ticker"], {"with_nested_markets": "true"}))
    return {"quote_pages": quotes, "resolution_pages": resolutions}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New .json.gz file. An existing capture is preserved.")
    out = parser.parse_args().output
    record = collect()
    encoded = gzip.compress(json.dumps(record, separators=(",", ":")).encode(), mtime=0)
    with out.open("xb") as stream:
        stream.write(encoded)
    print(out, len(encoded), "bytes")
