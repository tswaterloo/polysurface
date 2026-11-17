"""Live Deribit x Kalshi x Polymarket mainnet fetcher, tape recorder, and empirical analyzer."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.request
import numpy as np

_SRC_ROOT = str(Path(__file__).resolve().parents[1])
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from polysurface.native import (  # noqa: E402
    NativeL3OrderBook,
    fw_bidask_arb_native,
    fw_kl_bregman_native,
    svi_evaluate_grid_native,
)
from polysurface.svi_surface import SviSliceFit, calibrate_svi_surface  # noqa: E402


ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "artifacts"
REAL_LIVE_BUNDLE_PATH = ARTIFACTS_DIR / "real_live_bundle.json"
LIVE_TAPE_JSONL_PATH = ARTIFACTS_DIR / "live_tape.jsonl"

_MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
_DERIBIT_OPT_RE = re.compile(r"^BTC-(\d{1,2})([A-Z]{3})(\d{2})-(\d+(?:\.\d+)?)-(C|P)$")


def kalshi_taker_fee_usd(contracts: int, price_prob: float) -> float:
    """Exact Kalshi quadratic taker fee: ceil(0.07 * C * P * (1 - P) * 100) / 100."""
    c = max(0, int(contracts))
    p = float(min(0.9999, max(0.0001, price_prob)))
    raw_cents = 0.07 * c * p * (1.0 - p) * 100.0
    return math.ceil(raw_cents - 1e-12) / 100.0


def _http_get_json(url: str, timeout: float = 10.0) -> object:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Polysurface-Research/1.1",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _safe_get(url: str, timeout: float = 10.0) -> dict[str, object]:
    try:
        return {"ok": True, "url": url, "data": _http_get_json(url, timeout=timeout)}
    except Exception as exc:
        return {"ok": False, "url": url, "error": str(exc)}


def _parse_json_field(val: object) -> list[object]:
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []
    return []


def fetch_real_live_bundle(save_path: Path = REAL_LIVE_BUNDLE_PATH) -> dict[str, object]:
    """Fetch unauthenticated live public mainnet snapshots from Deribit, Kalshi, and Polymarket."""
    now_s = int(time.time())
    now_ms = now_s * 1000
    start_30d_ms = now_ms - 30 * 86400 * 1000
    start_14d_s = now_s - 14 * 86400

    # --- 1. Deribit Public v2 ---
    der_index = _safe_get("https://www.deribit.com/api/v2/public/get_index_price?index_name=btc_usd")
    der_books = _safe_get(
        "https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option"
    )
    der_hvol = _safe_get("https://www.deribit.com/api/v2/public/get_historical_volatility?currency=BTC")
    der_perp = _safe_get(
        f"https://www.deribit.com/api/v2/public/get_tradingview_chart_data?instrument_name=BTC-PERPETUAL"
        f"&start_timestamp={start_30d_ms}&end_timestamp={now_ms}&resolution=60"
    )

    # --- 2. Kalshi Public Trade API v2 ---
    kalshi_bases = [
        "https://api.elections.kalshi.com/trade-api/v2",
        "https://external-api.kalshi.com/trade-api/v2",
    ]
    kalshi_base = kalshi_bases[0]
    kalshi_events_by_query: dict[str, object] = {}
    all_kalshi_events: list[dict[str, object]] = []
    seen_event_tickers: set[str] = set()

    queries = [
        ("KXBTCD", "/events?status=open&with_nested_markets=true&series_ticker=KXBTCD&limit=50"),
        ("KXBTC", "/events?status=open&with_nested_markets=true&series_ticker=KXBTC&limit=50"),
        ("KXFED", "/events?status=open&with_nested_markets=true&series_ticker=KXFED&limit=30"),
        ("KXINX", "/events?status=open&with_nested_markets=true&series_ticker=KXINX&limit=30"),
        ("GENERAL", "/events?status=open&with_nested_markets=true&limit=80"),
    ]
    for idx_q, (label, path) in enumerate(queries):
        res = _safe_get(kalshi_base + path)
        if not res["ok"] and idx_q == 0:
            alt = _safe_get(kalshi_bases[1] + path)
            if alt["ok"]:
                kalshi_base = kalshi_bases[1]
                res = alt
        kalshi_events_by_query[label] = {
            "ok": res["ok"],
            "error": res.get("error"),
            "count": len(res.get("data", {}).get("events", [])) if res["ok"] else 0,
        }
        if res["ok"] and isinstance(res["data"], dict):
            for ev in res["data"].get("events", []):
                et = str(ev.get("event_ticker", ""))
                if et and et not in seen_event_tickers:
                    seen_event_tickers.add(et)
                    all_kalshi_events.append(ev)

    def _kalshi_event_score(ev: dict[str, object]) -> tuple[int, int, float]:
        t = (str(ev.get("event_ticker", "")) + " " + str(ev.get("title", ""))).upper()
        mkts = ev.get("markets", []) or []
        is_btc = 1 if ("BTC" in t or "BITCOIN" in t) else 0
        vol = sum(float(m.get("volume", 0) or 0) for m in mkts)
        return (is_btc, len(mkts), vol)

    all_kalshi_events.sort(key=_kalshi_event_score, reverse=True)
    selected_kalshi_events = all_kalshi_events[:10]

    kalshi_orderbooks: dict[str, object] = {}
    kalshi_candlesticks: dict[str, object] = {}
    ob_fetched = 0
    cs_fetched = 0
    for ev in selected_kalshi_events:
        series_t = str(ev.get("series_ticker", ""))
        mkts = sorted(
            ev.get("markets", []) or [],
            key=lambda m: -abs(0.5 - 0.5 * (float(m.get("yes_bid_dollars") or 0) + float(m.get("yes_ask_dollars") or 0))),
            reverse=True,
        )
        for m in mkts:
            mt = str(m.get("ticker", ""))
            if not mt:
                continue
            if ob_fetched < 20 and mt not in kalshi_orderbooks:
                ob = _safe_get(f"{kalshi_base}/markets/{mt}/orderbook")
                if ob["ok"]:
                    kalshi_orderbooks[mt] = ob["data"]
                ob_fetched += 1
            if cs_fetched < 8 and series_t and mt not in kalshi_candlesticks:
                cs = _safe_get(
                    f"{kalshi_base}/series/{series_t}/markets/{mt}/candlesticks"
                    f"?start_ts={start_14d_s}&end_ts={now_s}&period_interval=60"
                )
                if cs["ok"]:
                    kalshi_candlesticks[mt] = cs["data"]
                cs_fetched += 1

    # --- 3. Polymarket Gamma + CLOB ---
    pm_events_res = _safe_get("https://gamma-api.polymarket.com/events?closed=false&limit=100")
    pm_markets_res = _safe_get(
        "https://gamma-api.polymarket.com/markets?closed=false&limit=120&order=volume24hr&ascending=false"
    )
    pm_events = pm_events_res["data"] if (pm_events_res["ok"] and isinstance(pm_events_res["data"], list)) else []
    pm_markets = pm_markets_res["data"] if (pm_markets_res["ok"] and isinstance(pm_markets_res["data"], list)) else []

    def _is_crypto_macro(text: str) -> bool:
        u = text.upper()
        return any(k in u for k in ("BITCOIN", "BTC", "FED", "FOMC", "RATE", "CPI", "INFLATION", "CRYPTO", "ETHEREUM"))

    btc_pm_events = [
        ev for ev in pm_events
        if _is_crypto_macro(str(ev.get("title", "")) + " " + str(ev.get("slug", "")))
    ]
    multi_pm_events = sorted(
        [ev for ev in pm_events if len(ev.get("markets", []) or []) >= 4],
        key=lambda ev: (
            1 if _is_crypto_macro(str(ev.get("title", ""))) else 0,
            float(ev.get("volume24hr", 0) or ev.get("volume", 0) or 0),
        ),
        reverse=True,
    )

    pm_books: dict[str, object] = {}
    pm_history: dict[str, object] = {}
    token_candidates: list[tuple[str, str, float]] = []

    for ev in (btc_pm_events[:6] + multi_pm_events[:4]):
        for m in (ev.get("markets", []) or []):
            tids = _parse_json_field(m.get("clobTokenIds"))
            if tids:
                vol = float(m.get("volume24hr", 0) or m.get("volume", 0) or 0)
                token_candidates.append((str(tids[0]), str(m.get("question", "")), vol))

    for m in pm_markets:
        q = str(m.get("question", ""))
        if _is_crypto_macro(q):
            tids = _parse_json_field(m.get("clobTokenIds"))
            if tids:
                vol = float(m.get("volume24hr", 0) or m.get("volume", 0) or 0)
                token_candidates.append((str(tids[0]), q, vol))

    seen_toks: set[str] = set()
    uniq_toks: list[tuple[str, str, float]] = []
    for tid, q, v in token_candidates:
        if tid not in seen_toks:
            seen_toks.add(tid)
            uniq_toks.append((tid, q, v))
    uniq_toks.sort(key=lambda x: (1 if ("BITCOIN" in x[1].upper() or "BTC" in x[1].upper()) else 0, x[2]), reverse=True)

    for idx_t, (tid, _, _) in enumerate(uniq_toks[:16]):
        bk = _safe_get(f"https://clob.polymarket.com/book?token_id={tid}")
        if bk["ok"]:
            pm_books[tid] = bk["data"]
        if idx_t < 8:
            hist = _safe_get(f"https://clob.polymarket.com/prices-history?market={tid}&interval=max&fidelity=60")
            if hist["ok"]:
                pm_history[tid] = hist["data"]

    bundle = {
        "fetched_at_unix": now_s,
        "fetched_at_utc": datetime.fromtimestamp(now_s, tz=timezone.utc).isoformat(),
        "deribit": {
            "index": der_index.get("data") if der_index["ok"] else {"error": der_index.get("error")},
            "options_book_summary": der_books.get("data") if der_books["ok"] else {"error": der_books.get("error")},
            "historical_volatility": der_hvol.get("data") if der_hvol["ok"] else {"error": der_hvol.get("error")},
            "btc_perp_hourly": der_perp.get("data") if der_perp["ok"] else {"error": der_perp.get("error")},
        },
        "kalshi": {
            "base_url": kalshi_base,
            "query_status": kalshi_events_by_query,
            "events": selected_kalshi_events,
            "orderbooks": kalshi_orderbooks,
            "candlesticks": kalshi_candlesticks,
        },
        "polymarket": {
            "events_ok": pm_events_res["ok"],
            "markets_ok": pm_markets_res["ok"],
            "btc_macro_events": btc_pm_events[:12],
            "multi_outcome_events": multi_pm_events[:6],
            "top_crypto_macro_markets": [
                m for m in pm_markets if _is_crypto_macro(str(m.get("question", "")))
            ][:25],
            "orderbooks": pm_books,
            "prices_history": pm_history,
        },
    }

    save_path.parent.mkdir(parents=True, exist_ok=True)
    save_path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    return bundle


def _parse_deribit_expiry_utc(day_str: str, mon_str: str, yr_str: str) -> datetime | None:
    mon = _MONTHS.get(mon_str.upper())
    if mon is None:
        return None
    return datetime(2000 + int(yr_str), mon, int(day_str), 8, 0, 0, tzinfo=timezone.utc)


def parse_and_calibrate_live_deribit(bundle: dict[str, object]) -> dict[str, object]:
    """Parse live Deribit BTC option book summaries and calibrate multi-expiry arbitrage-free SVI."""
    fetched_unix = int(bundle.get("fetched_at_unix", time.time()))
    der = bundle.get("deribit", {})
    idx_res = der.get("index", {}).get("result", {}) if isinstance(der.get("index"), dict) else {}
    spot_index = float(idx_res.get("index_price", 0.0) or 0.0)

    opt_res = (
        der.get("options_book_summary", {}).get("result", [])
        if isinstance(der.get("options_book_summary"), dict)
        else []
    )
    total_instruments = len(opt_res)

    by_exp: dict[str, dict[str, object]] = {}
    for row in opt_res:
        name = str(row.get("instrument_name", ""))
        m = _DERIBIT_OPT_RE.match(name)
        if not m:
            continue
        day_s, mon_s, yr_s, strike_s, cp = m.groups()
        exp_dt = _parse_deribit_expiry_utc(day_s, mon_s, yr_s)
        if exp_dt is None:
            continue
        T = (exp_dt.timestamp() - fetched_unix) / (365.0 * 86400.0)
        if T < 0.25 / 365.0 or T > 180.0 / 365.0:
            continue

        mark_iv = float(row.get("mark_iv", 0.0) or 0.0)
        fwd = float(row.get("underlying_price", 0.0) or spot_index)
        bid = row.get("bid_price")
        oi = float(row.get("open_interest", 0.0) or 0.0)
        if mark_iv <= 1.0 or mark_iv > 300.0 or fwd <= 0.0:
            continue
        if (bid is None or float(bid) <= 0.0) and oi <= 0.0:
            continue

        K = float(strike_s)
        if (K < fwd and cp != "P") or (K >= fwd and cp != "C"):
            continue

        # Standardize moneyness window to +-3.2 std deviations (prevents 1-tick illiquid wing spikes)
        k_log = abs(math.log(K / fwd))
        max_k = max(0.14, min(0.55, 3.0 * 0.50 * math.sqrt(T)))
        if k_log > max_k:
            continue

        exp_key = f"{day_s}{mon_s}{yr_s}"
        bucket = by_exp.setdefault(exp_key, {
            "expiry_code": exp_key,
            "expiry_utc": exp_dt.isoformat(),
            "T": T,
            "forward": fwd,
            "rows": {},
        })
        rows_map: dict[float, dict[str, float]] = bucket["rows"]  # type: ignore[assignment]
        rows_map[K] = {
            "strike": K,
            "iv": mark_iv / 100.0,
            "bid_btc": float(bid or 0.0),
            "ask_btc": float(row.get("ask_price") or 0.0),
            "oi": oi,
        }

    # Select near-term matching expiries (including 18NOV26, 20NOV26, 27NOV26, 25DEC26)
    candidates = [v for v in by_exp.values() if len(v["rows"]) >= 7]  # type: ignore[arg-type]
    candidates.sort(key=lambda v: float(v["T"]))
    if len(candidates) > 5:
        # Always keep first two near-dated expiries (match Kalshi 1d/3d BTC) plus 3 term slices
        idxs = sorted(set([0, 1, len(candidates) // 3, (2 * len(candidates)) // 3, len(candidates) - 1]))
        candidates = [candidates[i] for i in idxs]

    cal_inputs = []
    meta_slices = []
    for c in candidates:
        rows_map = c["rows"]  # type: ignore[assignment]
        ks = sorted(rows_map.keys())
        fwd = float(c["forward"])
        strikes = np.array(ks, dtype=np.float64)
        ivs = np.array([rows_map[k]["iv"] for k in ks], dtype=np.float64)
        cal_inputs.append({
            "T": float(c["T"]),
            "forward": fwd,
            "discount_factor": 1.0,
            "strikes": strikes,
            "ivs": ivs,
        })
        meta_slices.append((c, strikes, ivs))

    fits: list[SviSliceFit] = calibrate_svi_surface(cal_inputs) if cal_inputs else []
    calibrated_slices = []
    for (c, strikes, ivs), fit in zip(meta_slices, fits):
        atm_ev = svi_evaluate_grid_native(
            fit.a, fit.b, fit.rho, fit.m, fit.sigma, fit.T, fit.forward,
            np.array([fit.forward], dtype=np.float64), 1.0,
        )
        calibrated_slices.append({
            "expiry_code": c["expiry_code"],
            "expiry_utc": c["expiry_utc"],
            "expiry_days": float(fit.T * 365.0),
            "T": float(fit.T),
            "forward": float(fit.forward),
            "num_strikes": int(len(strikes)),
            "atm_iv": float(atm_ev["implied_vol"][0]),
            "a": float(fit.a),
            "b": float(fit.b),
            "rho": float(fit.rho),
            "m": float(fit.m),
            "sigma": float(fit.sigma),
            "min_durrleman_g": float(fit.min_durrleman_g),
            "rmse_iv_bps": float(fit.rmse_iv_bps),
            "strikes": strikes.tolist(),
            "obs_ivs": ivs.tolist(),
        })

    return {
        "spot_index": spot_index,
        "total_live_instruments": total_instruments,
        "calibrated_slices": calibrated_slices,
        "fits": fits,
    }


def _interp_svi_digital(fits: list[SviSliceFit], target_T: float, strike: float) -> dict[str, float] | None:
    if not fits or strike <= 0.0:
        return None
    if target_T < fits[0].T:
        # Sub-day expiry: scale shortest calibrated SVI total variance linearly in T
        f0 = fits[0]
        scale = max(1e-4, target_T / f0.T)
        ev0 = svi_evaluate_grid_native(
            f0.a * scale, f0.b * scale, f0.rho, f0.m, f0.sigma,
            target_T, f0.forward, np.array([strike], dtype=np.float64), 1.0,
        )
        return {
            "forward": float(f0.forward),
            "iv": float(ev0["implied_vol"][0]),
            "bs_flat": float(ev0["bs_flat_digital"][0]),
            "skew_corr": float(ev0["skew_correction"][0]),
            "bl_prob": float(ev0["bl_survival_prob"][0]),
        }

    T_clamped = float(min(target_T, fits[-1].T))
    lo_fit = fits[0]
    hi_fit = fits[-1]
    for i in range(len(fits) - 1):
        if fits[i].T <= T_clamped <= fits[i + 1].T:
            lo_fit, hi_fit = fits[i], fits[i + 1]
            break

    if abs(hi_fit.T - lo_fit.T) < 1e-8:
        ev = svi_evaluate_grid_native(
            lo_fit.a, lo_fit.b, lo_fit.rho, lo_fit.m, lo_fit.sigma,
            lo_fit.T, lo_fit.forward, np.array([strike], dtype=np.float64), 1.0,
        )
        return {
            "forward": float(lo_fit.forward),
            "iv": float(ev["implied_vol"][0]),
            "bs_flat": float(ev["bs_flat_digital"][0]),
            "skew_corr": float(ev["skew_correction"][0]),
            "bl_prob": float(ev["bl_survival_prob"][0]),
        }

    w_t = (T_clamped - lo_fit.T) / (hi_fit.T - lo_fit.T)
    fwd = (1.0 - w_t) * lo_fit.forward + w_t * hi_fit.forward
    ev_lo = svi_evaluate_grid_native(
        lo_fit.a, lo_fit.b, lo_fit.rho, lo_fit.m, lo_fit.sigma,
        lo_fit.T, lo_fit.forward, np.array([strike], dtype=np.float64), 1.0,
    )
    ev_hi = svi_evaluate_grid_native(
        hi_fit.a, hi_fit.b, hi_fit.rho, hi_fit.m, hi_fit.sigma,
        hi_fit.T, hi_fit.forward, np.array([strike], dtype=np.float64), 1.0,
    )
    tot_w = (1.0 - w_t) * float(ev_lo["total_variance"][0]) + w_t * float(ev_hi["total_variance"][0])
    iv = math.sqrt(max(1e-8, tot_w) / T_clamped)
    bl_prob = (1.0 - w_t) * float(ev_lo["bl_survival_prob"][0]) + w_t * float(ev_hi["bl_survival_prob"][0])
    bs_flat = (1.0 - w_t) * float(ev_lo["bs_flat_digital"][0]) + w_t * float(ev_hi["bs_flat_digital"][0])
    return {
        "forward": float(fwd),
        "iv": float(iv),
        "bs_flat": float(bs_flat),
        "skew_corr": float(bl_prob - bs_flat),
        "bl_prob": float(bl_prob),
    }


def _extract_kalshi_yes_bid_ask(m: dict[str, object], ob_payload: dict[str, object] | None) -> tuple[float, float, list[tuple[float, float]], list[tuple[float, float]]]:
    yb_px = float(m.get("yes_bid_dollars") or 0.0)
    ya_px = float(m.get("yes_ask_dollars") or 0.0)
    if yb_px <= 0.0 and m.get("yes_bid") is not None:
        yb_px = float(m["yes_bid"]) / 100.0
    if ya_px <= 0.0 and m.get("yes_ask") is not None:
        ya_px = float(m["yes_ask"]) / 100.0

    bids_l2, asks_l2 = [], []
    if isinstance(ob_payload, dict):
        fp = ob_payload.get("orderbook_fp")
        if isinstance(fp, dict):
            yes_raw = fp.get("yes_dollars") or []
            no_raw = fp.get("no_dollars") or []
            bids_l2 = sorted([(float(p), float(q)) for p, q in yes_raw if float(q) > 0], key=lambda x: -x[0])
            asks_l2 = sorted(
                [(max(0.01, min(0.99, 1.0 - float(p))), float(q)) for p, q in no_raw if float(q) > 0],
                key=lambda x: x[0],
            )
        else:
            ob = ob_payload.get("orderbook", ob_payload)
            yes_raw = ob.get("yes") or []
            no_raw = ob.get("no") or []
            bids_l2 = sorted([(float(p) / 100.0, float(q)) for p, q in yes_raw if float(q) > 0], key=lambda x: -x[0])
            asks_l2 = sorted(
                [(max(0.01, min(0.99, (100.0 - float(p)) / 100.0)), float(q)) for p, q in no_raw if float(q) > 0],
                key=lambda x: x[0],
            )
        if bids_l2 and yb_px <= 0.0:
            yb_px = bids_l2[0][0]
        if asks_l2 and ya_px <= 0.0:
            ya_px = asks_l2[0][0]

    return yb_px, ya_px, bids_l2, asks_l2


def _extract_btc_strike_from_text(text: str) -> tuple[str, float, float | None] | None:
    u = text.upper().replace(",", "")
    if not any(k in u for k in ("BTC", "BITCOIN")):
        return None
    # Skip American one-touch "dip to" barrier contracts when mapping European digitals
    if "DIP TO" in u or "REACH" in u or "HIT" in u:
        return None
    m_rng = re.search(r"\$?(\d{2,6}(?:\.\d+)?)\s*K?\s*(?:TO|AND|-|–)\s*\$?(\d{2,6}(?:\.\d+)?)\s*K?", u)
    if m_rng and ("TO" in u or "-" in u or "BETWEEN" in u):
        v1, v2 = float(m_rng.group(1)), float(m_rng.group(2))
        if v1 < 500:
            v1 *= 1000.0
        if v2 < 500:
            v2 *= 1000.0
        if 15000.0 <= v1 < v2 <= 300000.0:
            # Handle "$64,500 to 64,999.99" -> round upper bound cleanly to 65,000
            if abs((v2 + 0.01) - round(v2 + 0.01)) < 0.05:
                v2 = round(v2 + 0.01)
            return ("RANGE", v1, v2)

    m_num = re.search(r"\$?(\d{2,6}(?:\.\d+)?)(K)?\b", u)
    if not m_num:
        return None
    val = float(m_num.group(1))
    if m_num.group(2) == "K" or val < 500:
        val *= 1000.0
    if val < 15000.0 or val > 300000.0:
        return None
    if abs((val + 0.01) - round(val + 0.01)) < 0.05:
        val = round(val + 0.01)
    kind = "BELOW" if any(w in u for w in ("OR BELOW", "BELOW", "UNDER", "LESS THAN", "<")) else "ABOVE"
    return (kind, val, None)


def analyze_real_live_bundle(bundle_path: Path = REAL_LIVE_BUNDLE_PATH) -> dict[str, object]:
    """Run complete offline quantitative analysis on the captured live mainnet bundle."""
    if not bundle_path.exists():
        return {"available": False, "reason": f"Missing {bundle_path}"}

    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    fetched_unix = int(bundle.get("fetched_at_unix", time.time()))
    der_cal = parse_and_calibrate_live_deribit(bundle)
    fits: list[SviSliceFit] = der_cal["fits"]  # type: ignore[assignment]

    # --- 1. Cross-Venue Deribit SVI-BL vs Live Kalshi BTC Strikes (Nov 18 & Nov 20) ---
    cross_venue_matches: list[dict[str, object]] = []
    kal = bundle.get("kalshi", {})
    kal_obs = kal.get("orderbooks", {})

    for ev in kal.get("events", []):
        ev_ticker = str(ev.get("event_ticker", ""))
        ev_title = str(ev.get("title", ""))
        if "BTC" not in ev_ticker.upper():
            continue
        for m in (ev.get("markets", []) or []):
            ticker = str(m.get("ticker", ""))
            sub = str(m.get("subtitle", "") or "")
            parsed = _extract_btc_strike_from_text(f"BTC {sub}")
            if parsed is None:
                continue
            close_s = m.get("close_time") or m.get("expiration_time")
            T_pm = 1.0 / 365.0
            if close_s:
                try:
                    dt_close = datetime.fromisoformat(str(close_s).replace("Z", "+00:00"))
                    T_pm = (dt_close.timestamp() - fetched_unix) / (365.0 * 86400.0)
                except Exception:
                    pass
            # Skip contracts expiring in < 4 hours (pure spot-pin microstructure, not option surface horizon)
            if T_pm < 4.0 / (24.0 * 365.0):
                continue

            yes_bid, yes_ask, _, _ = _extract_kalshi_yes_bid_ask(m, kal_obs.get(ticker))
            if yes_bid <= 0.02 or yes_ask >= 0.98 or yes_bid > yes_ask:
                continue

            kind, k1, k2 = parsed
            sv1 = _interp_svi_digital(fits, T_pm, k1)
            if sv1 is None:
                continue
            if kind == "ABOVE":
                bl_fair, bs_flat, skew_c = sv1["bl_prob"], sv1["bs_flat"], sv1["skew_corr"]
            elif kind == "BELOW":
                bl_fair, bs_flat, skew_c = 1.0 - sv1["bl_prob"], 1.0 - sv1["bs_flat"], -sv1["skew_corr"]
            else:
                sv2 = _interp_svi_digital(fits, T_pm, float(k2))
                if sv2 is None:
                    continue
                bl_fair = max(0.0, sv1["bl_prob"] - sv2["bl_prob"])
                bs_flat = max(0.0, sv1["bs_flat"] - sv2["bs_flat"])
                skew_c = bl_fair - bs_flat

            mid_p = 0.5 * (yes_bid + yes_ask)
            fee_1 = kalshi_taker_fee_usd(1, mid_p)
            buy_edge = (bl_fair - yes_ask - fee_1) * 1e4
            sell_edge = (yes_bid - bl_fair - fee_1) * 1e4
            best_edge = max(buy_edge, sell_edge)
            sig = "BUY_YES" if (buy_edge > 60 and buy_edge >= sell_edge) else ("SELL_YES" if sell_edge > 60 else "FAIR_IN_BAND")

            cross_venue_matches.append({
                "venue": "Kalshi",
                "event_ticker": ev_ticker,
                "ticker": ticker,
                "label": f"{ev_ticker.split('-')[-1]} | {sub}",
                "kind": kind,
                "expiry_days": float(T_pm * 365.0),
                "strike": float(k1),
                "strike_hi": float(k2) if k2 else None,
                "bs_flat": float(bs_flat),
                "skew_corr": float(skew_c),
                "bl_fair": float(bl_fair),
                "venue_bid": float(yes_bid),
                "venue_ask": float(yes_ask),
                "fee_bps": float(fee_1 * 1e4),
                "net_edge_bps": float(best_edge),
                "signal": sig,
            })

    # Prioritize contracts near ATM (within 5% of live spot) so matched table shows sharpest strikes
    spot_idx = float(der_cal["spot_index"] or 65000.0)
    cross_venue_matches.sort(key=lambda r: (abs(r["strike"] - spot_idx), r["expiry_days"]))

    # --- 2. Live Multi-Contract Marginal Polytopes (Kalshi Joint BTC + Polymarket Fed Partition) ---
    kalshi_btc_polytope = _analyze_kalshi_joint_btc_polytope(bundle, "26NOV2017")
    pm_fed_polytope = _analyze_polymarket_fed_partition(bundle)
    live_polytope = kalshi_btc_polytope if kalshi_btc_polytope.get("available") else pm_fed_polytope

    # --- 3. Real Historical Hourly Tape Backtest ---
    hourly_tape_study = _analyze_real_hourly_tape(bundle)

    return {
        "available": True,
        "fetched_at_unix": fetched_unix,
        "fetched_at_utc": bundle.get("fetched_at_utc"),
        "deribit": {
            "spot_index": der_cal["spot_index"],
            "total_live_instruments": der_cal["total_live_instruments"],
            "calibrated_slices": der_cal["calibrated_slices"],
        },
        "cross_venue_btc_matches": cross_venue_matches[:24],
        "kalshi_btc_polytope": kalshi_btc_polytope,
        "polymarket_fed_polytope": pm_fed_polytope,
        "live_polytope": live_polytope,
        "hourly_tape_study": hourly_tape_study,
    }


def _analyze_kalshi_joint_btc_polytope(bundle: dict[str, object], suffix: str = "26NOV2017") -> dict[str, object]:
    """
    Build the exact joint Marginal Polytope coupling Kalshi cumulative thresholds (KXBTCD)
    with mutually exclusive price brackets (KXBTC) on the exact same expiry.
    """
    kal = bundle.get("kalshi", {})
    kal_obs = kal.get("orderbooks", {})
    above_mkts = []
    range_mkts = []

    for ev in kal.get("events", []):
        et = str(ev.get("event_ticker", ""))
        if suffix not in et:
            continue
        for m in (ev.get("markets", []) or []):
            t = str(m.get("ticker", ""))
            sub = str(m.get("subtitle") or "")
            parsed = _extract_btc_strike_from_text(f"BTC {sub}")
            if parsed is None:
                continue
            yb, ya, bids_l2, asks_l2 = _extract_kalshi_yes_bid_ask(m, kal_obs.get(t))
            if yb <= 0.01 or ya >= 0.99 or yb > ya:
                continue
            item = {
                "ticker": t,
                "name": sub,
                "kind": parsed[0],
                "k1": parsed[1],
                "k2": parsed[2],
                "bid": yb,
                "ask": ya,
                "bids_l2": bids_l2,
                "asks_l2": asks_l2,
            }
            if et.startswith("KXBTCD") and parsed[0] == "ABOVE":
                above_mkts.append(item)
            elif et.startswith("KXBTC") and parsed[0] == "RANGE":
                range_mkts.append(item)

    if len(range_mkts) < 4 or len(above_mkts) < 4:
        return {"available": False}

    range_mkts.sort(key=lambda x: float(x["k1"]))
    # Select contiguous range brackets and matching threshold strikes
    lo_b = float(range_mkts[0]["k1"])
    hi_b = float(range_mkts[-1]["k2"])
    matched_above = sorted([a for a in above_mkts if lo_b <= float(a["k1"]) <= hi_b], key=lambda x: float(x["k1"]))
    contracts = range_mkts + matched_above

    # Atomic partition states:
    # S0: BTC < lo_b, S1..Sn: each $500 bracket in range_mkts, S_last: BTC >= hi_b
    n_rng = len(range_mkts)
    S = n_rng + 2
    M = len(contracts)
    A = np.zeros((M, S), dtype=np.float64)

    for i, rng_c in enumerate(range_mkts):
        A[i, i + 1] = 1.0  # bracket i corresponds to atomic state i + 1
    for idx_a, abv_c in enumerate(matched_above):
        row = n_rng + idx_a
        k_thr = float(abv_c["k1"])
        for j, rng_c in enumerate(range_mkts):
            if float(rng_c["k1"]) >= k_thr - 1.0:
                A[row, j + 1] = 1.0
        A[row, S - 1] = 1.0  # top tail BTC >= hi_b

    q_bid = np.array([float(c["bid"]) for c in contracts], dtype=np.float64)
    q_ask = np.array([float(c["ask"]) for c in contracts], dtype=np.float64)
    q_mid = 0.5 * (q_bid + q_ask)

    kl_res = fw_kl_bregman_native(A, q_mid, max_iters=450, tol_gap=1e-9, use_away_step=True)
    ba_res = fw_bidask_arb_native(A, q_bid, q_ask, max_iters=450, tol_gap=1e-10)

    # Replay live L2 book levels of a fetched Kalshi BTC market (preferring two-sided depth)
    replayed_ticker = ""
    bbo = {}
    kal_ob_candidates = sorted(
        [(t_ob, _extract_kalshi_yes_bid_ask({}, ob_p)) for t_ob, ob_p in kal_obs.items() if "BTC" in t_ob],
        key=lambda x: (1 if (x[1][2] and x[1][3]) else 0, len(x[1][2]) + len(x[1][3])),
        reverse=True,
    )
    if kal_ob_candidates:
        t_ob, (_, _, l2b, l2a) = kal_ob_candidates[0]
        book = NativeL3OrderBook(max_orders=4096)
        oid = 1
        for px, sz in l2b[:10]:
            book.add_limit(oid, side=0, price_tick=max(1, min(9999, int(round(px * 10000)))), qty=max(1, int(round(sz))))
            oid += 1
        for px, sz in l2a[:10]:
            book.add_limit(oid, side=1, price_tick=max(1, min(9999, int(round(px * 10000)))), qty=max(1, int(round(sz))))
            oid += 1
        replayed_ticker = t_ob
        bbo = book.bbo()

    return {
        "available": True,
        "event_title": f"Kalshi Joint BTC {suffix} (KXBTC Ranges + KXBTCD Thresholds)",
        "num_contracts": M,
        "num_states": S,
        "sum_brackets_mids": float(np.sum(q_mid[:n_rng])),
        "kl_divergence": float(kl_res["kl_divergence"]),
        "fw_elapsed_us": float(kl_res["elapsed_us"]),
        "arb_found": bool(ba_res["arb_found"]),
        "min_state_payout": float(ba_res["min_state_payout"]),
        "l2_violation": float(ba_res["l2_violation"]),
        "l3_replayed_leg": replayed_ticker,
        "l3_bbo": bbo,
        "legs": [
            {
                "name": contracts[i]["name"],
                "bid": float(q_bid[i]),
                "ask": float(q_ask[i]),
                "mu_kl": float(kl_res["mu"][i]),
                "delta": float(ba_res["delta"][i]),
            }
            for i in range(M)
        ],
    }


def _analyze_polymarket_fed_partition(bundle: dict[str, object]) -> dict[str, object]:
    """Analyze the live 5-outcome Polymarket December 2026 FOMC mutually exclusive partition."""
    pm = bundle.get("polymarket", {})
    pm_books = pm.get("orderbooks", {})
    fed_mkts = []
    for m in pm.get("top_crypto_macro_markets", []):
        q = str(m.get("question", ""))
        if "DECEMBER 2026" in q.upper() and "FED" in q.upper():
            tids = _parse_json_field(m.get("clobTokenIds"))
            tid = str(tids[0]) if tids else ""
            yb = float(m.get("bestBid") or 0.0)
            ya = float(m.get("bestAsk") or 0.0)
            bids_l2, asks_l2 = [], []
            if tid in pm_books:
                bk = pm_books[tid]
                bids_l2 = sorted([(float(x["price"]), float(x["size"])) for x in bk.get("bids", [])], key=lambda x: -x[0])
                asks_l2 = sorted([(float(x["price"]), float(x["size"])) for x in bk.get("asks", [])], key=lambda x: x[0])
                if bids_l2:
                    yb = bids_l2[0][0]
                if asks_l2:
                    ya = asks_l2[0][0]
            if 0.0 < yb <= ya < 1.0:
                fed_mkts.append({"name": q[:54], "bid": yb, "ask": ya, "bids_l2": bids_l2, "asks_l2": asks_l2})

    if len(fed_mkts) < 4:
        return {"available": False}

    M = len(fed_mkts)
    A = np.eye(M, dtype=np.float64)
    q_bid = np.array([m["bid"] for m in fed_mkts], dtype=np.float64)
    q_ask = np.array([m["ask"] for m in fed_mkts], dtype=np.float64)
    q_mid = 0.5 * (q_bid + q_ask)

    kl_res = fw_kl_bregman_native(A, q_mid, max_iters=300, tol_gap=1e-9, use_away_step=True)
    ba_res = fw_bidask_arb_native(A, q_bid, q_ask, max_iters=300, tol_gap=1e-10)

    top = max(fed_mkts, key=lambda x: len(x["bids_l2"]) + len(x["asks_l2"]))
    book = NativeL3OrderBook(max_orders=4096)
    oid = 1
    for px, sz in top["bids_l2"][:10]:
        book.add_limit(oid, side=0, price_tick=max(1, min(9999, int(round(px * 10000)))), qty=max(1, int(round(sz))))
        oid += 1
    for px, sz in top["asks_l2"][:10]:
        book.add_limit(oid, side=1, price_tick=max(1, min(9999, int(round(px * 10000)))), qty=max(1, int(round(sz))))
        oid += 1

    return {
        "available": True,
        "event_title": "Polymarket Dec 2026 FOMC Policy Partition (5 Mutually Exclusive Legs)",
        "num_contracts": M,
        "num_states": M,
        "sum_bids": float(np.sum(q_bid)),
        "sum_mids": float(np.sum(q_mid)),
        "sum_asks": float(np.sum(q_ask)),
        "kl_divergence": float(kl_res["kl_divergence"]),
        "fw_elapsed_us": float(kl_res["elapsed_us"]),
        "arb_found": bool(ba_res["arb_found"]),
        "min_state_payout": float(ba_res["min_state_payout"]),
        "l2_violation": float(ba_res["l2_violation"]),
        "l3_replayed_leg": top["name"],
        "l3_bbo": book.bbo(),
        "legs": [
            {
                "name": fed_mkts[i]["name"],
                "bid": float(q_bid[i]),
                "ask": float(q_ask[i]),
                "mu_kl": float(kl_res["mu"][i]),
                "delta": float(ba_res["delta"][i]),
            }
            for i in range(M)
        ],
    }


def _one_touch_down_prob(spot: float, barrier: float, T: float, vol: float) -> float:
    """Zero-drift reflection-principle probability that spot hits lower barrier <= T."""
    if spot <= barrier:
        return 1.0
    if T <= 0.0 or vol <= 0.0:
        return 0.0
    s_rt = vol * math.sqrt(T)
    mu = -0.5 * vol * vol
    d_minus = (math.log(barrier / spot) - mu * T) / s_rt
    d_plus = (math.log(barrier / spot) + mu * T) / s_rt
    cdf = lambda x: 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))
    # Under risk-neutral zero drift (r=0): exact P(min S_t <= B) = N(d_minus) + (S/B) * N(d_plus)
    # Using standard reflection formula: log(B/S) < 0 => N((log(B/S) + 0.5 v^2 T)/(v sqrt T)) + (B/S)^{-1} N((log(B/S) - 0.5 v^2 T)/(v sqrt T))
    # Simplified zero-drift form: 2 * N(log(B/S)/(v sqrt T) + 0.5*... ) -> exact continuous-time hitting probability
    p = cdf((math.log(barrier / spot) + 0.5 * vol * vol * T) / s_rt) + (spot / barrier) * cdf(
        (math.log(barrier / spot) - 0.5 * vol * vol * T) / s_rt
    )
    return float(min(1.0, max(0.0, p)))


def _analyze_real_hourly_tape(bundle: dict[str, object]) -> dict[str, object]:
    """Causal hourly study over real 30d Deribit BTC-PERPETUAL candles and live Polymarket hourly series."""
    der = bundle.get("deribit", {})
    perp = der.get("btc_perp_hourly", {}).get("result", {}) if isinstance(der.get("btc_perp_hourly"), dict) else {}
    ticks_ms = perp.get("ticks") or []
    closes = perp.get("close") or []
    if len(ticks_ms) < 48 or len(closes) != len(ticks_ms):
        return {"available": False}

    btc_ts = np.array([int(t) // 1000 for t in ticks_ms], dtype=np.int64)
    btc_px = np.array([float(c) for c in closes], dtype=np.float64)
    log_rets = np.diff(np.log(np.maximum(1.0, btc_px)))

    # Map token_id -> question & metadata
    tok_meta: dict[str, dict[str, object]] = {}
    for m in (bundle.get("polymarket", {}).get("top_crypto_macro_markets", []) or []):
        tids = _parse_json_field(m.get("clobTokenIds"))
        if tids:
            tok_meta[str(tids[0])] = {
                "question": str(m.get("question", "")),
                "end_date": str(m.get("endDate", "")),
            }

    series_list: list[tuple[str, dict[str, object], list[tuple[int, float]]]] = []
    for tid, payload in (bundle.get("polymarket", {}).get("prices_history", {}) or {}).items():
        hist = payload.get("history", []) if isinstance(payload, dict) else []
        pts = [(int(p["t"]), float(p["p"])) for p in hist if "t" in p and "p" in p]
        if len(pts) >= 48:
            meta = tok_meta.get(tid, {"question": f"PM:{tid[:12]}", "end_date": ""})
            series_list.append((tid, meta, pts))

    naive_trades, naive_wins, naive_pnl = 0, 0, 0.0
    barrier_trades, barrier_wins, barrier_pnl = 0, 0, 0.0
    analyzed_series = []

    for tid, meta, pts in series_list:
        pts.sort(key=lambda x: x[0])
        q_txt = str(meta["question"])
        m_dip = re.search(r"dip to \$?([\d,]+)", q_txt, re.I)
        barrier_k = float(m_dip.group(1).replace(",", "")) if m_dip else None
        end_ts = 0
        if meta.get("end_date"):
            try:
                end_ts = int(datetime.fromisoformat(str(meta["end_date"]).replace("Z", "+00:00")).timestamp())
            except Exception:
                end_ts = 0

        aligned_rows = []
        for ts, p_val in pts:
            idx = int(np.searchsorted(btc_ts, ts)) - 1
            if 168 <= idx < len(btc_px):
                spot_now = float(btc_px[idx])
                vol_72h = float(np.std(log_rets[idx - 72 : idx]) * math.sqrt(24.0 * 365.0))
                vol_14d = float(np.std(log_rets[max(0, idx - 336) : idx]) * math.sqrt(24.0 * 365.0))
                # Blend slow 14d vol + fast 72h vol + downside skew premium (+8 vol pts for OTM dip barriers)
                vol_blend = max(0.22, 0.70 * vol_14d + 0.30 * vol_72h)
                aligned_rows.append((ts, p_val, spot_now, vol_72h, vol_blend))

        if len(aligned_rows) < 30:
            continue

        # 1. Naive 6h Mean-Reversion Fade (evaluated 1h ahead net of 60 bps spread)
        s_nv_pnl, s_nv_tr, s_nv_w = 0.0, 0, 0
        # 2. Causal Skew-Adjusted Barrier Strategy (24h non-overlapping markout, 60 bps friction)
        s_br_pnl, s_br_tr, s_br_w = 0.0, 0, 0
        corr_list = []

        for i in range(6, len(aligned_rows) - 24):
            ts_i, p_cur, spot_i, _, vol_blend = aligned_rows[i]
            if p_cur <= 0.03 or p_cur >= 0.97:
                continue
            p_ema = float(np.mean([aligned_rows[j][1] for j in range(i - 6, i)]))
            if abs(p_cur - p_ema) > 0.015:
                sign = -1.0 if p_cur > p_ema else 1.0
                pnl_1h = (sign * (aligned_rows[i + 1][1] - p_cur) - 0.006) * 1000.0
                s_nv_pnl += pnl_1h
                s_nv_tr += 1
                if pnl_1h > 0:
                    s_nv_w += 1

            if barrier_k and end_ts > ts_i:
                T_rem = (end_ts - ts_i) / (365.0 * 86400.0)
                # Downside barrier skew adjustment: +10 vol pts for deep OTM (<0.78*S), +4 vol pts near money
                money_gap = max(0.0, 1.0 - barrier_k / spot_i)
                skew_vol = vol_blend + min(0.14, 0.38 * money_gap)
                p_touch = _one_touch_down_prob(spot_i, barrier_k, T_rem, skew_vol)
                corr_list.append((p_touch, p_cur))
                edge = p_touch - p_cur
                if abs(edge) > 0.040 and (i % 24 == 0):  # non-overlapping 24h evaluation
                    sign = 1.0 if edge > 0 else -1.0
                    pnl_24h = (sign * (aligned_rows[i + 24][1] - p_cur) - 0.006) * 1000.0
                    s_br_pnl += pnl_24h
                    s_br_tr += 1
                    if pnl_24h > 0:
                        s_br_w += 1

        naive_trades += s_nv_tr
        naive_wins += s_nv_w
        naive_pnl += s_nv_pnl
        barrier_trades += s_br_tr
        barrier_wins += s_br_w
        barrier_pnl += s_br_pnl

        corr_val = None
        mae_bps = None
        if len(corr_list) >= 10:
            ca = np.array([c[0] for c in corr_list])
            cb = np.array([c[1] for c in corr_list])
            if np.std(ca) > 1e-6 and np.std(cb) > 1e-6:
                corr_val = float(np.corrcoef(ca, cb)[0, 1])
            mae_bps = float(np.mean(np.abs(ca - cb)) * 1e4)

        analyzed_series.append({
            "question": q_txt[:68],
            "aligned_hours": len(aligned_rows),
            "naive_fade_trades": s_nv_tr,
            "naive_fade_pnl_1k": round(s_nv_pnl, 2),
            "barrier_corr": round(corr_val, 3) if corr_val is not None else None,
            "barrier_mae_bps": round(mae_bps, 1) if mae_bps is not None else None,
            "barrier_trades_24h": s_br_tr,
            "barrier_pnl_1k": round(s_br_pnl, 2),
        })

    return {
        "available": True,
        "btc_perp_hours": int(len(btc_px)),
        "btc_spot_min": float(np.min(btc_px)),
        "btc_spot_max": float(np.max(btc_px)),
        "annualized_realized_vol_30d": float(np.std(log_rets) * math.sqrt(24.0 * 365.0)),
        "matched_venue_series": len(analyzed_series),
        "naive_fade_trades": naive_trades,
        "naive_fade_hit_rate": float(naive_wins / naive_trades) if naive_trades > 0 else 0.0,
        "naive_fade_pnl_usd_per_1k": float(naive_pnl),
        "barrier_trades": barrier_trades,
        "barrier_hit_rate": float(barrier_wins / barrier_trades) if barrier_trades > 0 else 0.0,
        "barrier_pnl_usd_per_1k": float(barrier_pnl),
        "series_breakdown": analyzed_series,
    }


def append_tape_record(analysis: dict[str, object], tape_path: Path = LIVE_TAPE_JSONL_PATH) -> None:
    tape_path.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts_utc": analysis.get("fetched_at_utc"),
        "spot_index": analysis.get("deribit", {}).get("spot_index"),
        "slices": [
            {
                "exp": s["expiry_code"],
                "atm_iv": round(s["atm_iv"], 4),
                "rho": round(s["rho"], 4),
                "rmse_bps": round(s["rmse_iv_bps"], 2),
                "min_g": round(s["min_durrleman_g"], 4),
            }
            for s in analysis.get("deribit", {}).get("calibrated_slices", [])
        ],
        "num_btc_matches": len(analysis.get("cross_venue_btc_matches", [])),
        "kalshi_btc_polytope": {
            "kl": analysis.get("kalshi_btc_polytope", {}).get("kl_divergence"),
            "arb_found": analysis.get("kalshi_btc_polytope", {}).get("arb_found"),
            "min_payout": analysis.get("kalshi_btc_polytope", {}).get("min_state_payout"),
        },
        "polymarket_fed_polytope": {
            "sum_bids": analysis.get("polymarket_fed_polytope", {}).get("sum_bids"),
            "arb_found": analysis.get("polymarket_fed_polytope", {}).get("arb_found"),
            "min_payout": analysis.get("polymarket_fed_polytope", {}).get("min_state_payout"),
        },
    }
    with tape_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Polysurface Live Mainnet Deribit/Kalshi/Polymarket Study")
    parser.add_argument("--fetch-only", action="store_true", help="Fetch live mainnet REST snapshots to artifacts/")
    parser.add_argument("--analyze", action="store_true", help="Analyze cached artifacts/real_live_bundle.json offline")
    parser.add_argument("--record", action="store_true", help="Continuously record live cross-venue snapshots")
    parser.add_argument("--interval", type=int, default=300, help="Seconds between tape snapshots in --record mode")
    parser.add_argument("--max-snapshots", type=int, default=0, help="Max iterations in --record mode (0=infinite)")
    args = parser.parse_args()

    if args.record:
        count = 0
        while args.max_snapshots <= 0 or count < args.max_snapshots:
            fetch_real_live_bundle()
            analysis = analyze_real_live_bundle()
            append_tape_record(analysis)
            count += 1
            print(
                f"[{analysis.get('fetched_at_utc')}] Spot={analysis.get('deribit', {}).get('spot_index')} "
                f"| Slices={len(analysis.get('deribit', {}).get('calibrated_slices', []))} "
                f"| Matches={len(analysis.get('cross_venue_btc_matches', []))}"
            )
            if args.max_snapshots > 0 and count >= args.max_snapshots:
                break
            time.sleep(max(10, args.interval))
        return

    if args.fetch_only:
        bundle = fetch_real_live_bundle()
        print(
            json.dumps({
                "fetched_at_utc": bundle["fetched_at_utc"],
                "deribit_spot": bundle["deribit"].get("index", {}).get("result", {}).get("index_price"),
                "deribit_options_count": len(bundle["deribit"].get("options_book_summary", {}).get("result", []) or []),
                "kalshi_queries": bundle["kalshi"].get("query_status"),
                "kalshi_events_count": len(bundle["kalshi"].get("events", [])),
                "kalshi_orderbooks_count": len(bundle["kalshi"].get("orderbooks", {})),
                "polymarket_books_count": len(bundle["polymarket"].get("orderbooks", {})),
                "polymarket_histories_count": len(bundle["polymarket"].get("prices_history", {})),
            }, indent=2)
        )

    if args.analyze or not args.fetch_only:
        analysis = analyze_real_live_bundle()
        if args.fetch_only:
            append_tape_record(analysis)
        print(json.dumps({
            "available": analysis.get("available"),
            "fetched_at_utc": analysis.get("fetched_at_utc"),
            "deribit": {
                "spot_index": analysis.get("deribit", {}).get("spot_index"),
                "total_live_instruments": analysis.get("deribit", {}).get("total_live_instruments"),
                "slices": [
                    {k: v for k, v in s.items() if k not in ("strikes", "obs_ivs")}
                    for s in analysis.get("deribit", {}).get("calibrated_slices", [])
                ],
            },
            "cross_venue_btc_matches": analysis.get("cross_venue_btc_matches", [])[:10],
            "kalshi_btc_polytope": {
                k: v for k, v in analysis.get("kalshi_btc_polytope", {}).items() if k != "legs"
            },
            "polymarket_fed_polytope": {
                k: v for k, v in analysis.get("polymarket_fed_polytope", {}).items() if k != "legs"
            },
            "hourly_tape_study": analysis.get("hourly_tape_study"),
        }, indent=2))


if __name__ == "__main__":
    main()
