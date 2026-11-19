"""Build the standalone research notebook from the same results as the command line."""

from __future__ import annotations

import json
from pathlib import Path

from polysurface.research import replay


def export_html_cockpit(results: dict, repo_root: Path) -> tuple[Path, Path]:
    live = results["live_market_validation"]
    view = {
        "capture": live.get("fetched_at_utc"),
        "research": replay(),
        "case": live.get("phantom_arb_autopsy", {}).get("headline_contract"),
        "lob": results["benchmarks"]["lob"],
        "slices": live.get("deribit", {}).get("calibrated_slices", []),
        "scenarios": results["desk_risk_greeks"]["stress_scenarios"],
    }
    template = Path(__file__).with_name("notebook.html").read_text(encoding="utf-8")
    payload = json.dumps(view, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    script = Path(__file__).with_name("notebook.js").read_text(encoding="utf-8")
    html = template.replace("__SCRIPT__", script).replace("__DATA__", payload)
    outputs = (repo_root / "docs/index.html", repo_root / "dashboard/index.html")
    for path in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
    return outputs
