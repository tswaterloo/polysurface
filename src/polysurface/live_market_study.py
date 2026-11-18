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


def compute_empirical_diurnal_variance_clock(bundle: dict[str, object]) -> dict[str, object]:
    """
    Estimate the 24h UTC intraday variance clock & weekday/weekend ratio from real
    Deribit BTC-PERPETUAL hourly candles so option variance-time integrates NYSE/ETF opens properly.
    """
    der = bundle.get("deribit", {})
    perp = der.get("btc_perp_hourly", {}).get("result", {}) if isinstance(der.get("btc_perp_hourly"), dict) else {}
    ticks_ms = perp.get("ticks") or []
    closes = perp.get("close") or []
    if len(ticks_ms) < 48 or len(closes) != len(ticks_ms):
        return {
            "available": False,
            "hourly_weights": [1.0] * 24,
            "hourly_ann_vols": [0.40] * 24,
        }

    ts = np.array([int(t) // 1000 for t in ticks_ms], dtype=np.int64)
    px = np.array([float(c) for c in closes], dtype=np.float64)
    log_rets = np.diff(np.log(np.maximum(1.0, px)))

    hr_var = np.zeros(24, dtype=np.float64)
    hr_cnt = np.zeros(24, dtype=np.float64)
    wd_vars: list[float] = []
    we_vars: list[float] = []

    for t_sec, r in zip(ts[1:], log_rets):
        dt = datetime.fromtimestamp(int(t_sec), tz=timezone.utc)
        v = float(r * r)
        hr_var[dt.hour] += v
        hr_cnt[dt.hour] += 1.0
        if dt.weekday() < 5:
            wd_vars.append(v)
        else:
            we_vars.append(v)

    hr_mean_var = hr_var / np.maximum(1.0, hr_cnt)
    mean_all = max(1e-12, float(np.mean(hr_mean_var)))
    hr_weights = hr_mean_var / mean_all
    hr_ann_vols = np.sqrt(np.maximum(0.0, hr_mean_var) * 24.0 * 365.0)

    wd_mean = max(1e-12, float(np.mean(wd_vars))) if wd_vars else mean_all
    we_mean = max(1e-12, float(np.mean(we_vars))) if we_vars else mean_all

    return {
        "available": True,
        "hours_sample": int(len(px)),
        "hourly_weights": [round(float(x), 4) for x in hr_weights],
        "hourly_ann_vols": [round(float(x), 4) for x in hr_ann_vols],
        "peak_hour_utc": int(np.argmax(hr_weights)),
        "peak_weight": float(np.max(hr_weights)),
        "trough_hour_utc": int(np.argmin(hr_weights)),
        "trough_weight": float(np.min(hr_weights)),
        "us_cash_13_21_var_share": float(np.sum(hr_mean_var[13:22]) / max(1e-12, float(np.sum(hr_mean_var)))),
        "weekday_ann_vol": float(math.sqrt(wd_mean * 24.0 * 365.0)),
        "weekend_ann_vol": float(math.sqrt(we_mean * 24.0 * 365.0)),
        "weekday_weekend_var_ratio": float(wd_mean / we_mean),
    }


def _variance_time_years(t_start_unix: float, t_end_unix: float, hr_weights: list[float]) -> float:
    """Integrate empirical hourly variance weights over [t_start_unix, t_end_unix] in UTC."""
    if t_end_unix <= t_start_unix:
        return 0.0
    total_sec = float(t_end_unix - t_start_unix)
    full_days = int(total_sec // 86400.0)
    var_sec = full_days * 86400.0  # sum(hr_weights) == 24.0 identically per full day
    cur = float(t_start_unix) + full_days * 86400.0
    while cur < t_end_unix - 1e-6:
        hr = datetime.fromtimestamp(cur, tz=timezone.utc).hour
        nxt_hr = (math.floor(cur / 3600.0) + 1.0) * 3600.0
        seg = min(float(t_end_unix), nxt_hr) - cur
        w = float(hr_weights[hr]) if hr < len(hr_weights) else 1.0
        var_sec += seg * w
        cur += seg
    return var_sec / (365.0 * 86400.0)


def parse_and_calibrate_live_deribit(bundle: dict[str, object]) -> dict[str, object]:
    """
    Parse live Deribit BTC option summaries, filter crossed/1-tick wing quotes, apply
    liquidity/spread weighting, and calibrate a 6-expiry arbitrage-free SVI term structure.
    """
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
    by_exp_fallback: dict[str, dict[str, object]] = {}
    calls_by_exp: dict[str, dict[str, object]] = {}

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
        if T < 0.10 / 365.0 or T > 180.0 / 365.0:
            continue

        K = float(strike_s)
        fwd = float(row.get("underlying_price", 0.0) or spot_index)
        mark_iv = float(row.get("mark_iv", 0.0) or 0.0)
        bid = row.get("bid_price")
        ask = row.get("ask_price")
        oi = float(row.get("open_interest", 0.0) or 0.0)
        if fwd <= 0.0:
            continue

        has_two_sided = (
            bid is not None and ask is not None
            and float(bid) > 0.0 and float(ask) >= float(bid)
        )
        exp_key = f"{day_s}{mon_s}{yr_s}"

        if cp == "C" and has_two_sided:
            c_bucket = calls_by_exp.setdefault(exp_key, {
                "expiry_code": exp_key,
                "expiry_unix": float(exp_dt.timestamp()),
                "T": T,
                "forward": fwd,
                "calls": {},
            })
            c_bucket["calls"][K] = {  # type: ignore[index]
                "bid_btc": float(bid),
                "ask_btc": float(ask),
                "oi": oi,
            }

        if mark_iv <= 1.0 or mark_iv > 250.0:
            continue
        if (K < fwd and cp != "P") or (K >= fwd and cp != "C"):
            continue
        # Reject crossed quotes
        if bid is not None and ask is not None and float(ask) > 0.0 and float(bid) > float(ask):
            continue

        k_log = abs(math.log(K / fwd))
        max_k = max(0.18, min(0.60, 3.2 * 0.50 * math.sqrt(T)))
        if k_log > max_k:
            continue

        bid_f = float(bid) if bid is not None else 0.0
        ask_f = float(ask) if ask is not None else 0.0
        spread_btc = max(0.0004, (ask_f - bid_f) if (bid_f > 0 and ask_f >= bid_f) else 0.0020)
        liq_weight = math.log(2.0 + max(0.0, oi)) / spread_btc

        item = {
            "strike": K,
            "iv": mark_iv / 100.0,
            "weight": liq_weight,
            "bid_btc": bid_f,
            "ask_btc": ask_f,
            "oi": oi,
        }
        if oi > 0.0 or bid_f > 0.0:
            fb_b = by_exp_fallback.setdefault(exp_key, {
                "expiry_code": exp_key,
                "expiry_utc": exp_dt.isoformat(),
                "expiry_unix": float(exp_dt.timestamp()),
                "T": T,
                "forward": fwd,
                "rows": {},
            })
            fb_b["rows"][K] = item  # type: ignore[index]

        if has_two_sided:
            ts_b = by_exp.setdefault(exp_key, {
                "expiry_code": exp_key,
                "expiry_utc": exp_dt.isoformat(),
                "expiry_unix": float(exp_dt.timestamp()),
                "T": T,
                "forward": fwd,
                "rows": {},
            })
            ts_b["rows"][K] = item  # type: ignore[index]

    # Merge two-sided primary quotes with fallback only for expiries with fewer than 6 two-sided strikes
    merged_by_exp: dict[str, dict[str, object]] = {}
    for k_exp, fb_val in by_exp_fallback.items():
        if k_exp in by_exp and len(by_exp[k_exp]["rows"]) >= 6:  # type: ignore[arg-type]
            merged_by_exp[k_exp] = by_exp[k_exp]
        elif len(fb_val["rows"]) >= 7:  # type: ignore[arg-type]
            merged_by_exp[k_exp] = fb_val

    priority_codes = ["18NOV26", "19NOV26", "20NOV26", "27NOV26", "25DEC26", "26MAR27"]
    if all(code in merged_by_exp for code in priority_codes):
        candidates = [merged_by_exp[code] for code in priority_codes]
    else:
        candidates = sorted(merged_by_exp.values(), key=lambda v: float(v["T"]))
        if len(candidates) > 6:
            idxs = sorted(set([0, 1, 2, len(candidates) // 2, (3 * len(candidates)) // 4, len(candidates) - 1]))
            candidates = [candidates[i] for i in idxs]

    cal_inputs = []
    meta_slices = []
    for c in candidates:
        rows_map = c["rows"]  # type: ignore[assignment]
        ks = sorted(rows_map.keys())
        fwd = float(c["forward"])
        strikes = np.array(ks, dtype=np.float64)
        ivs = np.array([rows_map[k]["iv"] for k in ks], dtype=np.float64)
        weights = np.array([rows_map[k]["weight"] for k in ks], dtype=np.float64)
        cal_inputs.append({
            "T": float(c["T"]),
            "forward": fwd,
            "discount_factor": 1.0,
            "strikes": strikes,
            "ivs": ivs,
            "weights": weights,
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
            "expiry_unix": float(c["expiry_unix"]),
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
        "calls_by_exp": calls_by_exp,
    }


def _interp_svi_digital_v2(
    fits: list[SviSliceFit],
    slice_meta: list[dict[str, object]],
    fetched_unix: int,
    target_unix: float,
    strike: float,
    hr_weights: list[float],
) -> dict[str, float] | None:
    """
    Compare Naive Calendar Probability Blending (which violates Jensen's inequality in total variance)
    against Convexity-Consistent Diurnal Variance-Time Total-Variance SVI Parameter Interpolation.
    """
    target_T = (target_unix - fetched_unix) / (365.0 * 86400.0)
    if not fits or strike <= 0.0 or target_T <= 0.0:
        return None

    if target_T < fits[0].T:
        f0 = fits[0]
        scale = max(1e-4, target_T / f0.T)
        ev0 = svi_evaluate_grid_native(
            f0.a * scale, f0.b * scale, f0.rho, f0.m, f0.sigma,
            target_T, f0.forward, np.array([strike], dtype=np.float64), 1.0,
        )
        bl = float(ev0["bl_survival_prob"][0])
        bs = float(ev0["bs_flat_digital"][0])
        return {
            "forward": float(f0.forward),
            "iv": float(ev0["implied_vol"][0]),
            "bs_flat": bs,
            "naive_cal_bl_prob": bl,
            "var_time_bl_prob": bl,
            "jensen_bias_bps": 0.0,
            "skew_corr": bl - bs,
            "bl_prob": bl,
        }

    T_clamped = float(min(target_T, fits[-1].T))
    lo_idx = 0
    hi_idx = len(fits) - 1
    for i in range(len(fits) - 1):
        if fits[i].T <= T_clamped <= fits[i + 1].T:
            lo_idx, hi_idx = i, i + 1
            break

    lo_fit = fits[lo_idx]
    hi_fit = fits[hi_idx]
    if abs(hi_fit.T - lo_fit.T) < 1e-8:
        ev = svi_evaluate_grid_native(
            lo_fit.a, lo_fit.b, lo_fit.rho, lo_fit.m, lo_fit.sigma,
            lo_fit.T, lo_fit.forward, np.array([strike], dtype=np.float64), 1.0,
        )
        bl = float(ev["bl_survival_prob"][0])
        bs = float(ev["bs_flat_digital"][0])
        return {
            "forward": float(lo_fit.forward),
            "iv": float(ev["implied_vol"][0]),
            "bs_flat": bs,
            "naive_cal_bl_prob": bl,
            "var_time_bl_prob": bl,
            "jensen_bias_bps": 0.0,
            "skew_corr": bl - bs,
            "bl_prob": bl,
        }

    w_cal = (T_clamped - lo_fit.T) / (hi_fit.T - lo_fit.T)
    th_lo = _variance_time_years(fetched_unix, float(slice_meta[lo_idx]["expiry_unix"]), hr_weights)
    th_hi = _variance_time_years(fetched_unix, float(slice_meta[hi_idx]["expiry_unix"]), hr_weights)
    th_pm = _variance_time_years(fetched_unix, float(target_unix), hr_weights)
    w_th = float(min(1.0, max(0.0, (th_pm - th_lo) / max(1e-9, th_hi - th_lo))))

    ev_lo = svi_evaluate_grid_native(
        lo_fit.a, lo_fit.b, lo_fit.rho, lo_fit.m, lo_fit.sigma,
        lo_fit.T, lo_fit.forward, np.array([strike], dtype=np.float64), 1.0,
    )
    ev_hi = svi_evaluate_grid_native(
        hi_fit.a, hi_fit.b, hi_fit.rho, hi_fit.m, hi_fit.sigma,
        hi_fit.T, hi_fit.forward, np.array([strike], dtype=np.float64), 1.0,
    )
    naive_cal_bl = (1.0 - w_cal) * float(ev_lo["bl_survival_prob"][0]) + w_cal * float(ev_hi["bl_survival_prob"][0])
    naive_bs = (1.0 - w_cal) * float(ev_lo["bs_flat_digital"][0]) + w_cal * float(ev_hi["bs_flat_digital"][0])

    # Convexity-consistent total-variance SVI parameter interpolation in Diurnal Variance-Time w_th
    a_t = (1.0 - w_th) * lo_fit.a + w_th * hi_fit.a
    b_t = (1.0 - w_th) * lo_fit.b + w_th * hi_fit.b
    rho_t = (1.0 - w_th) * lo_fit.rho + w_th * hi_fit.rho
    m_t = (1.0 - w_th) * lo_fit.m + w_th * hi_fit.m
    sig_t = (1.0 - w_th) * lo_fit.sigma + w_th * hi_fit.sigma
    fwd_t = (1.0 - w_th) * lo_fit.forward + w_th * hi_fit.forward

    ev_var = svi_evaluate_grid_native(
        a_t, b_t, rho_t, m_t, sig_t, T_clamped, fwd_t, np.array([strike], dtype=np.float64), 1.0,
    )
    var_time_bl = float(ev_var["bl_survival_prob"][0])
    var_time_bs = float(ev_var["bs_flat_digital"][0])

    return {
        "forward": float(fwd_t),
        "iv": float(ev_var["implied_vol"][0]),
        "bs_flat": float(var_time_bs),
        "naive_bs_flat": float(naive_bs),
        "naive_cal_bl_prob": float(naive_cal_bl),
        "var_time_bl_prob": float(var_time_bl),
        "jensen_bias_bps": float((naive_cal_bl - var_time_bl) * 1e4),
        "skew_corr": float(var_time_bl - var_time_bs),
        "bl_prob": float(var_time_bl),
        "w_cal": float(w_cal),
        "w_theta": float(w_th),
    }


def _executable_deribit_call_spread_bounds(
    calls_by_exp: dict[str, dict[str, object]],
    target_unix: float,
    strike: float,
) -> dict[str, object]:
    """
    Compute actual executable Deribit inverse vertical call-spread replication bounds
    on listed strikes [K_lo, K_hi] straddling K, incorporating bid-ask spreads, Deribit's
    0.03% capped BTC fee, USD pin width, and expiry clock mismatch in hours.
    """
    best_exp = None
    best_dt = 1e18
    for exp_data in calls_by_exp.values():
        dt_h = abs(float(exp_data["expiry_unix"]) - float(target_unix)) / 3600.0
        if dt_h < best_dt and len(exp_data["calls"]) >= 4:  # type: ignore[arg-type]
            best_dt = dt_h
            best_exp = exp_data

    if best_exp is None:
        return {"available": False}

    calls_map: dict[float, dict[str, float]] = best_exp["calls"]  # type: ignore[assignment]
    fwd = float(best_exp["forward"])
    strikes = sorted(calls_map.keys())
    lo_cands = [k for k in strikes if k < strike - 10.0]
    hi_cands = [k for k in strikes if k > strike + 10.0]
    if not lo_cands or not hi_cands:
        return {"available": False}

    k_lo = lo_cands[-1]
    k_hi = hi_cands[0]
    c_lo = calls_map[k_lo]
    c_hi = calls_map[k_hi]
    width = max(1.0, k_hi - k_lo)

    # Deribit option fee cap: min(0.0003, 0.125 * px_btc) per leg
    fee_lo = min(0.0003, 0.125 * c_lo["bid_btc"])
    fee_hi = min(0.0003, 0.125 * c_hi["ask_btc"])
    fee_roundtrip_usd = (fee_lo + fee_hi) * fwd / width

    # Executable centered call spread (long K_lo, short K_hi) in normalized $[0, 1] digital units
    cs_bid = max(0.0, (c_lo["bid_btc"] - c_hi["ask_btc"]) * fwd / width - fee_roundtrip_usd)
    cs_ask = min(1.0, (c_lo["ask_btc"] - c_hi["bid_btc"]) * fwd / width + fee_roundtrip_usd)

    # Exact sub-replication [K, K_hi] and super-replication [K_lo, K] if exact strike K is listed
    sub_bid = None
    sup_ask = None
    exact_k = min(strikes, key=lambda x: abs(x - strike))
    if abs(exact_k - strike) <= 25.0 and exact_k in calls_map:
        ck = calls_map[exact_k]
        if k_hi > exact_k:
            sub_bid = max(0.0, (ck["bid_btc"] - c_hi["ask_btc"]) * fwd / (k_hi - exact_k) - fee_roundtrip_usd)
        if exact_k > k_lo:
            sup_ask = min(1.0, (c_lo["ask_btc"] - ck["bid_btc"]) * fwd / (exact_k - k_lo) + fee_roundtrip_usd)

    return {
        "available": True,
        "deribit_expiry": best_exp["expiry_code"],
        "clock_gap_hours": round(float(best_dt), 2),
        "k_lo": float(k_lo),
        "k_hi": float(k_hi),
        "pin_width_usd": float(width),
        "exec_cs_bid": float(cs_bid),
        "exec_cs_ask": float(cs_ask),
        "exec_cs_mid": float(0.5 * (cs_bid + cs_ask)),
        "sub_rep_bid": float(sub_bid) if sub_bid is not None else None,
        "sup_rep_ask": float(sup_ask) if sup_ask is not None else None,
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
    diurnal_clock = compute_empirical_diurnal_variance_clock(bundle)
    hr_weights: list[float] = diurnal_clock["hourly_weights"]  # type: ignore[assignment]

    der_cal = parse_and_calibrate_live_deribit(bundle)
    fits: list[SviSliceFit] = der_cal["fits"]  # type: ignore[assignment]
    slice_meta: list[dict[str, object]] = der_cal["calibrated_slices"]  # type: ignore[assignment]
    calls_by_exp: dict[str, dict[str, object]] = der_cal["calls_by_exp"]  # type: ignore[assignment]

    # --- 1. Cross-Venue Deribit SVI-BL vs Live Kalshi BTC Strikes ("Phantom Arb Autopsy") ---
    cross_venue_matches: list[dict[str, object]] = []
    kal = bundle.get("kalshi", {})
    kal_obs = kal.get("orderbooks", {})

    for ev in kal.get("events", []):
        ev_ticker = str(ev.get("event_ticker", ""))
        if "BTC" not in ev_ticker.upper():
            continue
        for m in (ev.get("markets", []) or []):
            ticker = str(m.get("ticker", ""))
            sub = str(m.get("subtitle", "") or "")
            parsed = _extract_btc_strike_from_text(f"BTC {sub}")
            if parsed is None:
                continue
            close_s = m.get("close_time") or m.get("expiration_time")
            target_unix = float(fetched_unix + 86400)
            T_pm = 1.0 / 365.0
            if close_s:
                try:
                    dt_close = datetime.fromisoformat(str(close_s).replace("Z", "+00:00"))
                    target_unix = dt_close.timestamp()
                    T_pm = (target_unix - fetched_unix) / (365.0 * 86400.0)
                except Exception:
                    pass
            # Skip contracts expiring in < 4 hours (pure spot-pin microstructure)
            if T_pm < 4.0 / (24.0 * 365.0):
                continue

            yes_bid, yes_ask, _, _ = _extract_kalshi_yes_bid_ask(m, kal_obs.get(ticker))
            if yes_bid <= 0.02 or yes_ask >= 0.98 or yes_bid > yes_ask:
                continue

            kind, k1, k2 = parsed
            sv1 = _interp_svi_digital_v2(fits, slice_meta, fetched_unix, target_unix, k1, hr_weights)
            if sv1 is None:
                continue
            if kind == "ABOVE":
                bl_fair = sv1["var_time_bl_prob"]
                naive_cal_bl = sv1["naive_cal_bl_prob"]
                bs_flat = sv1["bs_flat"]
                skew_c = sv1["skew_corr"]
                exec_bounds = _executable_deribit_call_spread_bounds(calls_by_exp, target_unix, k1)
            elif kind == "BELOW":
                bl_fair = 1.0 - sv1["var_time_bl_prob"]
                naive_cal_bl = 1.0 - sv1["naive_cal_bl_prob"]
                bs_flat = 1.0 - sv1["bs_flat"]
                skew_c = -sv1["skew_corr"]
                exec_bounds = {"available": False}
            else:
                sv2 = _interp_svi_digital_v2(fits, slice_meta, fetched_unix, target_unix, float(k2), hr_weights)
                if sv2 is None:
                    continue
                bl_fair = max(0.0, sv1["var_time_bl_prob"] - sv2["var_time_bl_prob"])
                naive_cal_bl = max(0.0, sv1["naive_cal_bl_prob"] - sv2["naive_cal_bl_prob"])
                bs_flat = max(0.0, sv1["bs_flat"] - sv2["bs_flat"])
                skew_c = bl_fair - bs_flat
                exec_bounds = {"available": False}

            mid_p = 0.5 * (yes_bid + yes_ask)
            fee_1 = kalshi_taker_fee_usd(1, mid_p)
            buy_edge = (bl_fair - yes_ask - fee_1) * 1e4
            sell_edge = (yes_bid - bl_fair - fee_1) * 1e4
            best_edge = max(buy_edge, sell_edge)
            naive_buy_edge = (naive_cal_bl - yes_ask - fee_1) * 1e4
            naive_sell_edge = (yes_bid - naive_cal_bl - fee_1) * 1e4
            naive_best_edge = max(naive_buy_edge, naive_sell_edge)

            # Actual executable locked cross-venue arb after crossing Deribit call-spread screen + Kalshi + fees
            locked_arb_bps = 0.0
            if exec_bounds.get("available"):
                cs_b = float(exec_bounds["exec_cs_bid"])
                cs_a = float(exec_bounds["exec_cs_ask"])
                lock_buy_pm = (cs_b - yes_ask - fee_1) * 1e4
                lock_sell_pm = (yes_bid - cs_a - fee_1) * 1e4
                locked_arb_bps = max(lock_buy_pm, lock_sell_pm)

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
                "naive_cal_bl_fair": float(naive_cal_bl),
                "bl_fair": float(bl_fair),
                "jensen_bias_bps": float((naive_cal_bl - bl_fair) * 1e4),
                "venue_bid": float(yes_bid),
                "venue_ask": float(yes_ask),
                "fee_bps": float(fee_1 * 1e4),
                "naive_net_edge_bps": float(naive_best_edge),
                "net_edge_bps": float(best_edge),
                "locked_exec_arb_bps": float(locked_arb_bps),
                "exec_cs_bid": exec_bounds.get("exec_cs_bid"),
                "exec_cs_ask": exec_bounds.get("exec_cs_ask"),
                "sub_rep_bid": exec_bounds.get("sub_rep_bid"),
                "sup_rep_ask": exec_bounds.get("sup_rep_ask"),
                "pin_width_usd": exec_bounds.get("pin_width_usd"),
                "clock_gap_hours": exec_bounds.get("clock_gap_hours"),
                "deribit_hedge_exp": exec_bounds.get("deribit_expiry"),
                "signal": sig,
            })

    spot_idx = float(der_cal["spot_index"] or 65000.0)
    cross_venue_matches.sort(key=lambda r: (abs(r["strike"] - spot_idx), r["expiry_days"]))

    # Extract explicit Phantom Arb Autopsy headline case (Nov 18 $64,500 above) + Nov 20 $65,000
    above_only = [r for r in cross_venue_matches if r["kind"] == "ABOVE" and r.get("exec_cs_bid") is not None]
    phantom_case = next((r for r in above_only if abs(r["strike"] - 64500.0) < 50.0 and r["expiry_days"] < 1.2), None)
    if phantom_case is None and above_only:
        phantom_case = above_only[0]
    atm_nov20 = next((r for r in above_only if abs(r["strike"] - 65000.0) < 50.0 and r["expiry_days"] > 1.5), None)
    phantom_arb_autopsy = {
        "available": phantom_case is not None,
        "headline_contract": phantom_case,
        "nov20_atm_contract": atm_nov20,
        "mean_jensen_bias_bps": float(np.mean([abs(r["jensen_bias_bps"]) for r in above_only[:8]])) if above_only else 0.0,
        "locked_executable_arbs_count": int(sum(1 for r in above_only if r["locked_exec_arb_bps"] > 0.0)),
    }

    # --- 2. Live Multi-Contract Marginal Polytopes ---
    kalshi_btc_polytope = _analyze_kalshi_joint_btc_polytope(bundle, "26NOV2017")
    pm_fed_polytope = _analyze_polymarket_fed_partition(bundle)
    live_polytope = kalshi_btc_polytope if kalshi_btc_polytope.get("available") else pm_fed_polytope

    # --- 3. Exotics Desk: 7-Contract Polymarket SLV Barrier Surface & Stopping-Time Polytope ---
    pm_barrier_surface = _analyze_polymarket_barrier_surface(bundle, der_cal)

    # --- 4. Kalshi 50-Bracket Overround & Cross-Venue L2 Microstructure Scaling ---
    kalshi_bracket_overround, l2_microstructure = _analyze_kalshi_bracket_overround_and_microstructure(
        bundle, der_cal, hr_weights
    )

    # --- 5. Real Historical Hourly Tape Backtest ---
    hourly_tape_study = _analyze_real_hourly_tape(bundle)

    return {
        "available": True,
        "fetched_at_unix": fetched_unix,
        "fetched_at_utc": bundle.get("fetched_at_utc"),
        "diurnal_variance_clock": diurnal_clock,
        "deribit": {
            "spot_index": der_cal["spot_index"],
            "total_live_instruments": der_cal["total_live_instruments"],
            "calibrated_slices": der_cal["calibrated_slices"],
        },
        "cross_venue_btc_matches": cross_venue_matches[:24],
        "phantom_arb_autopsy": phantom_arb_autopsy,
        "polymarket_barrier_surface": pm_barrier_surface,
        "kalshi_bracket_overround": kalshi_bracket_overround,
        "l2_microstructure": l2_microstructure,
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


def _one_touch_down_bgk(spot: float, barrier: float, T: float, vol: float, dt_years: float = 1.0 / (365.0 * 1440.0)) -> float:
    """Broadie-Glasserman-Kou (1997) discrete-monitoring continuity-corrected down-touch probability."""
    b_eff = float(barrier) * math.exp(-0.5826 * float(vol) * math.sqrt(max(1e-9, dt_years)))
    return _one_touch_down_prob(spot, b_eff, T, vol)


def _analyze_polymarket_barrier_surface(
    bundle: dict[str, object],
    der_cal: dict[str, object],
) -> dict[str, object]:
    """
    Exotics Desk Analysis on live Polymarket BTC 'dip to' American one-touch barriers:
      - Calibrate Stochastic-Local-Vol (SLV) Vanna-Volga mixing weight lambda in [0, 1]
        blending Flat ATM Reflection vs SVI Downside-Wing Reflection with BGK 1m candle shift.
      - Evaluate strict Leave-One-Out Cross-Validation (LOOCV) RMSE vs naive baselines.
      - Construct & solve the Joint 2D Stopping-Time Barrier-Calendar Polytope via C++20 Frank-Wolfe.
    """
    fits: list[SviSliceFit] = der_cal.get("fits", [])  # type: ignore[assignment]
    slices_meta: list[dict[str, object]] = der_cal.get("calibrated_slices", [])  # type: ignore[assignment]
    spot = float(der_cal.get("spot_index") or 0.0)
    fetched_unix = int(bundle.get("fetched_at_unix", time.time()))
    if not fits or spot <= 0.0:
        return {"available": False}

    pm = bundle.get("polymarket", {})
    pm_books = pm.get("orderbooks", {})
    raw_mkts = pm.get("top_crypto_macro_markets", []) or []

    barriers: list[dict[str, object]] = []
    seen_q: set[str] = set()
    for m in raw_mkts:
        q = str(m.get("question", ""))
        u = q.upper()
        if "BITCOIN" not in u or "DIP TO" not in u:
            continue
        m_k = re.search(r"dip to \$?([\d,]+)", q, re.I)
        end_s = str(m.get("endDate", ""))
        if not m_k or not end_s or q in seen_q:
            continue
        B = float(m_k.group(1).replace(",", ""))
        try:
            end_ts = datetime.fromisoformat(end_s.replace("Z", "+00:00")).timestamp()
        except Exception:
            continue
        T_pm = (end_ts - fetched_unix) / (365.0 * 86400.0)
        if T_pm < 2.0 / 365.0 or B >= spot:
            continue

        yb = float(m.get("bestBid") or 0.0)
        ya = float(m.get("bestAsk") or 0.0)
        tids = _parse_json_field(m.get("clobTokenIds"))
        tid = str(tids[0]) if tids else ""
        if tid in pm_books:
            bk = pm_books[tid]
            bids_l2 = sorted([(float(x["price"]), float(x["size"])) for x in bk.get("bids", [])], key=lambda x: -x[0])
            asks_l2 = sorted([(float(x["price"]), float(x["size"])) for x in bk.get("asks", [])], key=lambda x: x[0])
            if bids_l2:
                yb = bids_l2[0][0]
            if asks_l2:
                ya = asks_l2[0][0]
        if yb <= 0.01 or ya >= 0.99 or yb > ya:
            continue

        seen_q.add(q)
        # Match closest longer/mid-term SVI slice (e.g., 27NOV26 for Nov, 25DEC26 for Dec)
        best_idx = min(range(len(fits)), key=lambda i: abs(fits[i].T - T_pm))
        f = fits[best_idx]
        ref_code = str(slices_meta[best_idx]["expiry_code"]) if best_idx < len(slices_meta) else f"T{f.T*365:.0f}d"
        ev_atm = svi_evaluate_grid_native(
            f.a, f.b, f.rho, f.m, f.sigma, f.T, f.forward, np.array([f.forward], dtype=np.float64), 1.0,
        )
        ev_b = svi_evaluate_grid_native(
            f.a, f.b, f.rho, f.m, f.sigma, f.T, f.forward, np.array([B], dtype=np.float64), 1.0,
        )
        atm_iv = float(ev_atm["implied_vol"][0])
        wing_iv = float(ev_b["implied_vol"][0])
        euro_put_bl = max(1e-4, 1.0 - float(ev_b["bl_survival_prob"][0]))

        p_flat_cont = _one_touch_down_prob(spot, B, T_pm, atm_iv)
        p_flat_bgk = _one_touch_down_bgk(spot, B, T_pm, atm_iv)
        p_wing_bgk = _one_touch_down_bgk(spot, B, T_pm, wing_iv)
        mid = 0.5 * (yb + ya)

        barriers.append({
            "question": q,
            "short_label": ("Dec " if "DECEMBER" in u else "Nov ") + f"${B:,.0f}",
            "horizon_group": "DEC" if "DECEMBER" in u else "NOV",
            "expiry_days": float(T_pm * 365.0),
            "barrier": float(B),
            "pm_bid": float(yb),
            "pm_ask": float(ya),
            "pm_mid": float(mid),
            "deribit_ref_slice": ref_code,
            "atm_iv": float(atm_iv),
            "svi_wing_iv": float(wing_iv),
            "euro_put_bl": float(euro_put_bl),
            "bowie_carr_ratio": float(mid / euro_put_bl),
            "ot_flat_cont": float(p_flat_cont),
            "ot_flat_bgk": float(p_flat_bgk),
            "ot_wing_bgk": float(p_wing_bgk),
        })

    barriers.sort(key=lambda r: (0 if r["horizon_group"] == "NOV" else 1, -float(r["barrier"])))
    if len(barriers) < 4:
        return {"available": False}

    flats = np.array([float(r["ot_flat_bgk"]) for r in barriers], dtype=np.float64)
    wings = np.array([float(r["ot_wing_bgk"]) for r in barriers], dtype=np.float64)
    y_obs = np.array([float(r["pm_mid"]) for r in barriers], dtype=np.float64)

    diff_fw = wings - flats
    denom = max(1e-12, float(np.dot(diff_fw, diff_fw)))
    lam_slv = float(np.clip(np.dot(y_obs - flats, diff_fw) / denom, 0.0, 1.0))
    slv_preds = (1.0 - lam_slv) * flats + lam_slv * wings

    loocv_errs = []
    for i in range(len(barriers)):
        mask = np.arange(len(barriers)) != i
        dm = diff_fw[mask]
        li = float(np.clip(np.dot(y_obs[mask] - flats[mask], dm) / max(1e-12, float(np.dot(dm, dm))), 0.0, 1.0))
        pred_i = (1.0 - li) * flats[i] + li * wings[i]
        loocv_errs.append((pred_i - y_obs[i]) * 1e4)

    for i, r in enumerate(barriers):
        r["ot_slv_pred"] = float(slv_preds[i])
        r["slv_edge_bps"] = float((slv_preds[i] - y_obs[i]) * 1e4)

    flat_rmse_bps = float(np.sqrt(np.mean((flats - y_obs) ** 2)) * 1e4)
    wing_rmse_bps = float(np.sqrt(np.mean((wings - y_obs) ** 2)) * 1e4)
    slv_rmse_bps = float(np.sqrt(np.mean((slv_preds - y_obs) ** 2)) * 1e4)
    loocv_rmse_bps = float(np.sqrt(np.mean(np.square(loocv_errs))))

    # --- 2D Stopping-Time Barrier-Calendar Polytope via C++20 Frank-Wolfe ---
    nov_bs = sorted([float(r["barrier"]) for r in barriers if r["horizon_group"] == "NOV"], reverse=True)
    dec_bs = sorted([float(r["barrier"]) for r in barriers if r["horizon_group"] == "DEC"], reverse=True)
    stop_poly = {"available": False}
    if nov_bs and dec_bs:
        nov_intervals = [(nov_bs[0], 1e9)] + [(nov_bs[i + 1], nov_bs[i]) for i in range(len(nov_bs) - 1)] + [(0.0, nov_bs[-1])]
        dec_intervals = [(dec_bs[0], 1e9)] + [(dec_bs[i + 1], dec_bs[i]) for i in range(len(dec_bs) - 1)] + [(0.0, dec_bs[-1])]
        valid_states = []
        for n_lo, n_hi in nov_intervals:
            for d_lo, d_hi in dec_intervals:
                # Pathwise monotonicity: min_{<= Dec} S_t <= min_{<= Nov} S_t  =>  d_lo < n_hi
                if d_lo < n_hi:
                    valid_states.append((n_lo, n_hi, d_lo, d_hi))

        A_st = np.zeros((len(barriers), len(valid_states)), dtype=np.float64)
        for r_i, row in enumerate(barriers):
            B_i = float(row["barrier"])
            hor = str(row["horizon_group"])
            for s_i, (_, n_hi, _, d_hi) in enumerate(valid_states):
                if hor == "NOV" and n_hi <= B_i:
                    A_st[r_i, s_i] = 1.0
                elif hor == "DEC" and d_hi <= B_i:
                    A_st[r_i, s_i] = 1.0

        qb = np.array([float(r["pm_bid"]) for r in barriers], dtype=np.float64)
        qa = np.array([float(r["pm_ask"]) for r in barriers], dtype=np.float64)
        qm = 0.5 * (qb + qa)
        kl_st = fw_kl_bregman_native(A_st, qm, weights=None, max_iters=400, tol_gap=1e-9, use_away_step=True)
        ba_st = fw_bidask_arb_native(A_st, qb, qa, max_iters=400, tol_gap=1e-10)

        p_nov60 = next((float(kl_st["mu"][i]) for i, r in enumerate(barriers) if r["horizon_group"] == "NOV" and abs(float(r["barrier"]) - 60000.0) < 10.0), None)
        p_dec60 = next((float(kl_st["mu"][i]) for i, r in enumerate(barriers) if r["horizon_group"] == "DEC" and abs(float(r["barrier"]) - 60000.0) < 10.0), None)
        fwd_dec60_given_surv_nov = None
        if p_nov60 is not None and p_dec60 is not None and p_nov60 < 0.99:
            fwd_dec60_given_surv_nov = max(0.0, (p_dec60 - p_nov60) / (1.0 - p_nov60))

        stop_poly = {
            "available": True,
            "num_contracts": len(barriers),
            "num_valid_states": len(valid_states),
            "kl_divergence": float(kl_st["kl_divergence"]),
            "fw_elapsed_us": float(kl_st["elapsed_us"]),
            "arb_found": bool(ba_st["arb_found"]),
            "l2_violation": float(ba_st["l2_violation"]),
            "implied_fwd_dec60_given_surv_nov": float(fwd_dec60_given_surv_nov) if fwd_dec60_given_surv_nov is not None else None,
        }

    return {
        "available": True,
        "num_contracts": len(barriers),
        "spot": spot,
        "lambda_slv": float(lam_slv),
        "flat_rmse_bps": flat_rmse_bps,
        "wing_rmse_bps": wing_rmse_bps,
        "slv_rmse_bps": slv_rmse_bps,
        "loocv_rmse_bps": loocv_rmse_bps,
        "barriers": barriers,
        "stopping_time_polytope": stop_poly,
    }


def _analyze_kalshi_bracket_overround_and_microstructure(
    bundle: dict[str, object],
    der_cal: dict[str, object],
    hr_weights: list[float],
) -> tuple[dict[str, object], dict[str, object]]:
    """
    1. Decompose Kalshi KXBTC-26NOV2017's 50 mutually exclusive brackets into Core Active
       Zone vs $0.01 minimum-tick tail lottery overhang vs Deribit SVI-BL probabilities.
    2. Measure live cross-venue L2 spread and top-5 depth scaling against binary variance sqrt(p(1-p)).
    """
    kal = bundle.get("kalshi", {})
    kal_obs = kal.get("orderbooks", {})
    pm = bundle.get("polymarket", {})
    pm_books = pm.get("orderbooks", {})
    fetched_unix = int(bundle.get("fetched_at_unix", time.time()))
    fits: list[SviSliceFit] = der_cal.get("fits", [])  # type: ignore[assignment]
    slice_meta: list[dict[str, object]] = der_cal.get("calibrated_slices", [])  # type: ignore[assignment]

    bracket_overround: dict[str, object] = {"available": False}
    for ev in kal.get("events", []):
        if str(ev.get("event_ticker", "")) != "KXBTC-26NOV2017":
            continue
        mkts = ev.get("markets", []) or []
        total_bids, total_asks = 0.0, 0.0
        core_cnt, core_bids, core_asks = 0, 0.0, 0.0
        tail_cnt, tail_asks, tail_bl_sum, tail_fee_sum = 0, 0.0, 0.0, 0.0

        for m in mkts:
            yb, ya, _, _ = _extract_kalshi_yes_bid_ask(m, None)
            total_bids += yb
            total_asks += ya
            if yb > 0.0:
                core_cnt += 1
                core_bids += yb
                core_asks += ya
            else:
                tail_cnt += 1
                tail_asks += ya
                fee_1 = kalshi_taker_fee_usd(1, ya)
                tail_fee_sum += fee_1
                sub = str(m.get("subtitle") or "")
                parsed = _extract_btc_strike_from_text(f"BTC {sub}")
                close_s = m.get("close_time") or m.get("expiration_time")
                t_unix = float(fetched_unix + 3 * 86400)
                if close_s:
                    try:
                        t_unix = datetime.fromisoformat(str(close_s).replace("Z", "+00:00")).timestamp()
                    except Exception:
                        pass
                if parsed is not None and fits:
                    kind, k1, k2 = parsed
                    sv1 = _interp_svi_digital_v2(fits, slice_meta, fetched_unix, t_unix, k1, hr_weights)
                    if sv1 is not None:
                        if kind == "BELOW":
                            p_bl = 1.0 - sv1["bl_prob"]
                        elif kind == "ABOVE":
                            p_bl = sv1["bl_prob"]
                        else:
                            sv2 = _interp_svi_digital_v2(fits, slice_meta, fetched_unix, t_unix, float(k2), hr_weights)
                            p_bl = max(0.0, sv1["bl_prob"] - sv2["bl_prob"]) if sv2 else 0.0
                        tail_bl_sum += p_bl

        tail_taker_cost = tail_asks + tail_fee_sum
        tail_taker_ev_pct = ((tail_bl_sum - tail_taker_cost) / max(1e-9, tail_taker_cost)) * 100.0 if tail_cnt > 0 else 0.0
        # Passive 99c-NO maker edge across tail brackets (0 bps maker fee, capital cost $0.99/leg -> earn $0.01 if fails)
        tail_no_maker_edge = (tail_asks - tail_bl_sum)

        bracket_overround = {
            "available": True,
            "event_ticker": "KXBTC-26NOV2017",
            "total_brackets": len(mkts),
            "sum_bids": float(total_bids),
            "sum_asks": float(total_asks),
            "full_overround": float(total_asks - 1.0),
            "core_brackets": core_cnt,
            "core_sum_bids": float(core_bids),
            "core_sum_asks": float(core_asks),
            "tail_zero_bid_brackets": tail_cnt,
            "tail_sum_asks": float(tail_asks),
            "tail_sum_taker_fees": float(tail_fee_sum),
            "tail_svi_bl_prob_sum": float(tail_bl_sum),
            "tail_retail_taker_ev_pct": float(tail_taker_ev_pct),
            "tail_passive_no_maker_edge_usd": float(tail_no_maker_edge),
        }
        break

    # Cross-venue L2 orderbook variance scaling
    l2_obs: list[dict[str, float]] = []
    for t_ob, ob_p in kal_obs.items():
        yb, ya, l2b, l2a = _extract_kalshi_yes_bid_ask({}, ob_p)
        if 0.02 < yb <= ya < 0.98 and l2b and l2a:
            mid = 0.5 * (yb + ya)
            sp_bps = (ya - yb) * 1e4
            dep5 = sum(q for _, q in l2b[:5]) + sum(q for _, q in l2a[:5])
            l2_obs.append({"venue": "Kalshi", "ticker": t_ob, "mid": mid, "std": math.sqrt(mid * (1 - mid)), "spread_bps": sp_bps, "depth5": dep5})

    for tid, bk in pm_books.items():
        lb = sorted([(float(x["price"]), float(x["size"])) for x in bk.get("bids", [])], key=lambda x: -x[0])
        la = sorted([(float(x["price"]), float(x["size"])) for x in bk.get("asks", [])], key=lambda x: x[0])
        if lb and la:
            yb, ya = lb[0][0], la[0][0]
            if 0.02 < yb <= ya < 0.98:
                mid = 0.5 * (yb + ya)
                sp_bps = (ya - yb) * 1e4
                dep5 = sum(q for _, q in lb[:5]) + sum(q for _, q in la[:5])
                l2_obs.append({"venue": "Polymarket", "ticker": tid[:12], "mid": mid, "std": math.sqrt(mid * (1 - mid)), "spread_bps": sp_bps, "depth5": dep5})

    atm_rows = [r for r in l2_obs if 0.30 <= r["mid"] <= 0.70]
    wing_rows = [r for r in l2_obs if r["mid"] < 0.25 or r["mid"] > 0.75]
    l2_micro = {
        "available": len(l2_obs) > 0,
        "num_two_sided_books": len(l2_obs),
        "mean_spread_bps": float(np.mean([r["spread_bps"] for r in l2_obs])) if l2_obs else 0.0,
        "atm_mean_spread_bps": float(np.mean([r["spread_bps"] for r in atm_rows])) if atm_rows else 0.0,
        "wing_mean_spread_bps": float(np.mean([r["spread_bps"] for r in wing_rows])) if wing_rows else 0.0,
        "mean_top5_depth": float(np.mean([r["depth5"] for r in l2_obs])) if l2_obs else 0.0,
    }
    return bracket_overround, l2_micro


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
            "phantom_arb_autopsy": analysis.get("phantom_arb_autopsy"),
            "polymarket_barrier_surface": analysis.get("polymarket_barrier_surface"),
            "kalshi_bracket_overround": analysis.get("kalshi_bracket_overround"),
            "cross_venue_btc_matches": analysis.get("cross_venue_btc_matches", [])[:8],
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
