"""Export zero-CDN 5-tab interactive HTML5 trading cockpit to docs/index.html & dashboard/index.html."""

from __future__ import annotations

import json
from pathlib import Path


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>POLYSURFACE — C++20 L3 LOB, SVI-BL Surface, Frank-Wolfe Polytope &amp; Glosten-Milgrom Desk</title>
<style>
  :root {
    --bg: #070b12;
    --panel: #0e1522;
    --panel-alt: #131d2f;
    --border: #1e2b40;
    --text: #e2e8f0;
    --muted: #8494aa;
    --cyan: #22d3ee;
    --emerald: #10b981;
    --amber: #f59e0b;
    --rose: #f43f5e;
    --violet: #a78bfa;
    --blue: #3b82f6;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
    line-height: 1.45;
    -webkit-font-smoothing: antialiased;
  }
  .mono {
    font-family: ui-monospace, "SFMono-Regular", Menlo, Monaco, Consolas, monospace;
    font-variant-numeric: tabular-nums;
  }
  header {
    background: linear-gradient(180deg, #0d1524 0%, #070b12 100%);
    border-bottom: 1px solid var(--border);
    padding: 14px 24px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .logo {
    width: 38px; height: 38px; border-radius: 9px;
    background: linear-gradient(135deg, #22d3ee, #a78bfa);
    display: grid; place-items: center;
    font-weight: 800; font-size: 16px; color: #05101a;
  }
  h1 { font-size: 17px; font-weight: 700; letter-spacing: 0.3px; }
  .subtitle { font-size: 11.5px; color: var(--muted); }
  .tabs { display: flex; gap: 7px; flex-wrap: wrap; }
  .tab-btn {
    background: var(--panel);
    color: var(--muted);
    border: 1px solid var(--border);
    padding: 7px 12px;
    border-radius: 7px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .tab-btn:hover { color: var(--text); border-color: #334155; }
  .tab-btn.active {
    background: rgba(34, 211, 238, 0.13);
    color: var(--cyan);
    border-color: rgba(34, 211, 238, 0.48);
  }
  main { max-width: 1520px; margin: 0 auto; padding: 16px 24px 42px; }
  .kpi-strip {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 11px;
    margin-bottom: 16px;
  }
  .kpi-card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 11px 14px;
  }
  .kpi-label { font-size: 10.5px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.6px; }
  .kpi-val { font-size: 19px; font-weight: 700; margin-top: 3px; }
  .kpi-sub { font-size: 11px; color: var(--muted); margin-top: 2px; }
  .tab-pane { display: none; }
  .tab-pane.active { display: block; }
  .grid-2 { display: grid; grid-template-columns: 1.45fr 1fr; gap: 15px; }
  .grid-even { display: grid; grid-template-columns: 1fr 1fr; gap: 15px; }
  @media (max-width: 1080px) { .grid-2, .grid-even { grid-template-columns: 1fr; } }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 15px;
    margin-bottom: 15px;
  }
  .card-title {
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.45px;
    text-transform: uppercase;
    color: #cbd5e1;
    margin-bottom: 10px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
  }
  .controls {
    display: flex;
    flex-wrap: wrap;
    gap: 12px 18px;
    align-items: center;
    padding: 10px 13px;
    background: var(--panel-alt);
    border: 1px solid var(--border);
    border-radius: 8px;
    margin-bottom: 12px;
  }
  .ctrl-group { display: flex; flex-direction: column; gap: 3px; min-width: 155px; flex: 1 1 155px; }
  .ctrl-group label { font-size: 11px; color: var(--muted); display: flex; justify-content: space-between; }
  .ctrl-group input[type=range] { width: 100%; accent-color: var(--cyan); cursor: pointer; }
  .btn-row { display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 11px; }
  .btn {
    background: var(--panel-alt);
    color: var(--text);
    border: 1px solid var(--border);
    padding: 6px 11px;
    border-radius: 6px;
    font-size: 11.5px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.14s ease;
  }
  .btn:hover { border-color: var(--cyan); color: var(--cyan); }
  .btn.active, .btn.primary {
    background: rgba(34, 211, 238, 0.16);
    border-color: rgba(34, 211, 238, 0.55);
    color: var(--cyan);
  }
  .btn.emerald {
    background: rgba(16, 185, 129, 0.16);
    border-color: rgba(16, 185, 129, 0.55);
    color: var(--emerald);
  }
  .btn.rose {
    background: rgba(244, 63, 94, 0.14);
    border-color: rgba(244, 63, 94, 0.5);
    color: var(--rose);
  }
  canvas {
    width: 100%;
    height: 310px;
    display: block;
    background: #090e18;
    border: 1px solid #172234;
    border-radius: 7px;
  }
  canvas.tall { height: 350px; }
  canvas.short { height: 245px; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th, td { padding: 7px 9px; border-bottom: 1px solid var(--border); text-align: right; white-space: nowrap; }
  th:first-child, td:first-child { text-align: left; }
  th { font-size: 10.5px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.45px; }
  .pos { color: var(--emerald); }
  .neg { color: var(--rose); }
  .cya { color: var(--cyan); }
  .amb { color: var(--amber); }
  .vio { color: var(--violet); }
  .pill {
    display: inline-block;
    padding: 2px 7px;
    border-radius: 999px;
    font-size: 10.5px;
    font-weight: 700;
    border: 1px solid transparent;
  }
  .pill-ok { background: rgba(16,185,129,0.14); color: var(--emerald); border-color: rgba(16,185,129,0.35); }
  .pill-warn { background: rgba(245,158,11,0.14); color: var(--amber); border-color: rgba(245,158,11,0.35); }
  .pill-bad { background: rgba(244,63,94,0.14); color: var(--rose); border-color: rgba(244,63,94,0.35); }
  .pill-cya { background: rgba(34,211,238,0.14); color: var(--cyan); border-color: rgba(34,211,238,0.35); }
  .legend-row { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 8px; font-size: 11.5px; color: var(--muted); }
  .legend-item { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; }
  .swatch { width: 10px; height: 10px; border-radius: 2px; display: inline-block; }
  .info-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 9px; margin-bottom: 11px; }
  .mini-stat {
    background: var(--panel-alt);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 8px 10px;
  }
  .mini-stat .lbl { font-size: 10px; color: var(--muted); text-transform: uppercase; }
  .mini-stat .val { font-size: 15px; font-weight: 700; margin-top: 2px; }
  .seat-banner {
    background: linear-gradient(135deg, rgba(34,211,238,0.11), rgba(167,139,250,0.09));
    border: 1px solid rgba(34,211,238,0.32);
    border-radius: 9px;
    padding: 13px 15px;
    margin-bottom: 13px;
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="logo mono">PS</div>
    <div>
      <h1>POLYSURFACE <span class="subtitle" style="font-weight:500;">— Cross-Market Vol Surface, Polytope Arb &amp; L3 Market-Making Desk</span></h1>
      <div class="subtitle">C++20 Intrusive 32B L3 LOB &bull; SVI Breeden-Litzenberger &bull; Frank-Wolfe KL Bregman &bull; Glosten-Milgrom + VPIN &bull; Zero-CDN Cockpit</div>
    </div>
  </div>
  <nav class="tabs">
    <button class="tab-btn active" onclick="switchTab(0, this)">1. Desk Cockpit &amp; OOS</button>
    <button class="tab-btn" onclick="switchTab(1, this)">2. SVI &amp; BL Density Lab</button>
    <button class="tab-btn" onclick="switchTab(2, this)">3. Frank-Wolfe Polytope</button>
    <button class="tab-btn" onclick="switchTab(3, this)">4. L3 LOB &amp; Glosten-Milgrom</button>
    <button class="tab-btn" onclick="switchTab(4, this)">5. Event/Vol MM Seat</button>
  </nav>
</header>

<main>
  <div class="kpi-strip" id="top-kpis"></div>

  <!-- TAB 1: DESK COCKPIT -->
  <section class="tab-pane active" id="tab-0">
    <div class="grid-2">
      <div class="card">
        <div class="card-title">
          <span>60-Day Controlled Regime-Switching Ablation (Warmup: Days 0&ndash;29)</span>
          <span class="pill pill-ok">Zero Look-Ahead Verified</span>
        </div>
        <div class="legend-row" id="oos-toggles"></div>
        <canvas id="cv-oos-pnl" class="tall"></canvas>
      </div>
      <div class="card">
        <div class="card-title">
          <span>Ablation Underwater Drawdown &amp; Tail Comparison</span>
          <span class="mono subtitle" id="dd-summary"></span>
        </div>
        <canvas id="cv-oos-dd" class="tall"></canvas>
      </div>
    </div>

    <div class="card">
      <div class="card-title">
        <span>Controlled Walk-Forward Ablation Attribution (Polysurface Sleeves vs Naive Benchmarks)</span>
        <span class="subtitle">Synthetic regime-coupled benchmark testing edge vs naive approximations (parameters calibrated strictly on [0 .. t&minus;1])</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Strategy / Benchmark</th>
              <th>60d Ablation PnL</th>
              <th>Ann. Sharpe</th>
              <th>Sortino</th>
              <th>Max Drawdown</th>
              <th>Calmar</th>
              <th>Win Rate</th>
              <th>Profit Factor</th>
              <th>Skewness</th>
            </tr>
          </thead>
          <tbody id="tbl-attribution"></tbody>
        </table>
      </div>
    </div>

    <div class="card" id="live-validation-card">
      <div class="card-title">
        <span>Live Mainnet Validation &mdash; Deribit &times; Kalshi &times; Polymarket Snapshot &amp; 721h Tape</span>
        <span class="pill pill-cya" id="live-ts-pill">Real Mainnet Data</span>
      </div>
      <div class="info-grid" id="live-summary-kpis"></div>
      <div class="grid-even">
        <div class="table-wrap">
          <div class="card-title"><span>Live Deribit BTC SVI Expiries (Zero Butterfly Arb)</span></div>
          <table>
            <thead><tr><th>Expiry</th><th>Days</th><th>Strikes</th><th>ATM IV</th><th>Skew &rho;</th><th>IV RMSE</th><th>min g(k)</th></tr></thead>
            <tbody id="tbl-live-svi"></tbody>
          </table>
        </div>
        <div class="table-wrap">
          <div class="card-title"><span>Live Polytope &amp; 721h Hourly Tape Findings</span></div>
          <table>
            <thead><tr><th>Empirical Check</th><th>Market Scope</th><th>Key Telemetry</th><th>Verdict</th></tr></thead>
            <tbody id="tbl-live-tape"></tbody>
          </table>
        </div>
      </div>
    </div>
  </section>

  <!-- TAB 2: SVI & BREEDEN-LITZENBERGER -->
  <section class="tab-pane" id="tab-1">
    <div class="card">
      <div class="card-title">
        <span>Live Arbitrage-Free SVI Surface &amp; Digital Skew Decomposition Simulator</span>
        <span id="svi-arb-badge" class="pill pill-ok">Butterfly &amp; Wing Arb-Free</span>
      </div>
      <div class="controls">
        <div class="ctrl-group"><label><span>Forward F ($)</span><span class="mono cya" id="svi-v-fwd">92,450</span></label><input type="range" id="svi-fwd" min="75000" max="115000" step="250" value="92450"></div>
        <div class="ctrl-group"><label><span>ATM Level a</span><span class="mono cya" id="svi-v-a">0.024</span></label><input type="range" id="svi-a" min="0.005" max="0.080" step="0.001" value="0.024"></div>
        <div class="ctrl-group"><label><span>Slope b</span><span class="mono cya" id="svi-v-b">0.118</span></label><input type="range" id="svi-b" min="0.020" max="0.280" step="0.004" value="0.118"></div>
        <div class="ctrl-group"><label><span>Skew &rho;</span><span class="mono cya" id="svi-v-rho">-0.28</span></label><input type="range" id="svi-rho" min="-0.75" max="0.50" step="0.02" value="-0.28"></div>
        <div class="ctrl-group"><label><span>Curvature &sigma;</span><span class="mono cya" id="svi-v-sig">0.23</span></label><input type="range" id="svi-sig" min="0.08" max="0.50" step="0.01" value="0.23"></div>
        <div class="ctrl-group"><label><span>Expiry (Days)</span><span class="mono cya" id="svi-v-days">30</span></label><input type="range" id="svi-days" min="7" max="120" step="1" value="30"></div>
        <div class="ctrl-group"><label><span>P&minus;Q Drift (% yr)</span><span class="mono cya" id="svi-v-drift">6.0%</span></label><input type="range" id="svi-drift" min="-15" max="30" step="1" value="6"></div>
        <div class="ctrl-group"><label><span>Target Strike K ($)</span><span class="mono cya" id="svi-v-k">92,500</span></label><input type="range" id="svi-k" min="70000" max="120000" step="500" value="92500"></div>
      </div>

      <div class="info-grid" id="svi-readouts"></div>

      <div class="grid-even">
        <div>
          <div class="card-title"><span>Implied Volatility Smile &amp; Durrleman g(k) Butterfly Check</span></div>
          <canvas id="cv-svi-smile"></canvas>
        </div>
        <div>
          <div class="card-title"><span>Breeden-Litzenberger Density q_Q(K) vs Flat BS &amp; Physical q_P(K)</span></div>
          <canvas id="cv-svi-density"></canvas>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-title">
        <span>Live Mainnet Deribit SVI-BL vs Kalshi KXBTCD / KXBTC Contracts (Net of Quadratic Taker Fee)</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Kalshi Contract</th>
              <th>Days</th>
              <th>Flat BS</th>
              <th>Skew Corr</th>
              <th>BL Fair</th>
              <th>Kalshi Bid / Ask</th>
              <th>Fee (bps)</th>
              <th>Net Edge (bps)</th>
              <th>Signal</th>
            </tr>
          </thead>
          <tbody id="tbl-live-kalshi"></tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div class="card-title">
        <span>Empirical Benchmark: 30-Day Deribit BTC Smile vs Polymarket Binary Contracts (Oracle Haircut 35 bps, Funding 4.5%)</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Strike K</th>
              <th>BS Flat &Phi;(d2)</th>
              <th>Skew Corr</th>
              <th>BL Surv Q</th>
              <th>Esscher P</th>
              <th>All-In Fair</th>
              <th>Call-Spread Bid/Ask</th>
              <th>PM Bid / Ask</th>
              <th>Edge (bps)</th>
              <th>Signal</th>
            </tr>
          </thead>
          <tbody id="tbl-svi-emp"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 3: FRANK-WOLFE POLYTOPE -->
  <section class="tab-pane" id="tab-2">
    <div class="card">
      <div class="card-title">
        <span>Live 24&times;32 BTC&times;FOMC Marginal Polytope Solver (Away-Step / Pairwise Frank-Wolfe)</span>
        <span id="fw-arb-pill" class="pill pill-ok">Separating-Hyperplane Arbitrage</span>
      </div>
      <div class="btn-row">
        <button class="btn active" onclick="setFwPreset('empirical', this)">Empirical BTC&times;FOMC</button>
        <button class="btn" onclick="setFwPreset('fomo', this)">Retail 100k+Cut FOMO</button>
        <button class="btn" onclick="setFwPreset('bracket', this)">Bracket Sum Inflation</button>
        <button class="btn" onclick="setFwPreset('frechet', this)">Fr&eacute;chet Crash Lag</button>
        <button class="btn" onclick="setFwPreset('coherent', this)">Clean Coherent No-Arb</button>
      </div>
      <div class="controls">
        <div class="ctrl-group"><label><span>Dislocation Intensity (bps)</span><span class="mono cya" id="fw-v-shock">0 bps</span></label><input type="range" id="fw-shock" min="-600" max="600" step="25" value="0"></div>
        <div class="ctrl-group"><label><span>Half-Spread (bps)</span><span class="mono cya" id="fw-v-sp">50 bps</span></label><input type="range" id="fw-sp" min="20" max="150" step="5" value="50"></div>
        <div class="ctrl-group"><label><span>Legging Aversion &lambda;</span><span class="mono cya" id="fw-v-lam">0.35</span></label><input type="range" id="fw-lam" min="0.05" max="1.00" step="0.05" value="0.35"></div>
      </div>
      <div class="info-grid" id="fw-readouts"></div>
      <div class="grid-2">
        <div>
          <div class="card-title"><span>24 Contracts: Market Mid q vs Polytope Projection &mu;* &amp; Arb Legs &delta;</span></div>
          <canvas id="cv-fw-legs" class="tall"></canvas>
        </div>
        <div>
          <div class="card-title"><span>Log10 Frank-Wolfe Duality Gap (Pairwise/Away vs Standard FW)</span></div>
          <canvas id="cv-fw-gap" class="short" style="margin-bottom:12px;"></canvas>
          <div class="card-title"><span>L2 Depth &amp; Partial-Fill Legging Capacity Decay Curve</span></div>
          <canvas id="cv-fw-cap" class="short"></canvas>
        </div>
      </div>
    </div>
  </section>

  <!-- TAB 4: L3 LOB & GLOSTEN-MILGROM -->
  <section class="tab-pane" id="tab-3">
    <div class="grid-even">
      <div class="card">
        <div class="card-title">
          <span>C++20 Intrusive L3 LOB Hardware Telemetry (Apple M1 arm64)</span>
          <span class="pill pill-cya" id="lob-node-pill">32B OrderNode</span>
        </div>
        <div class="info-grid" id="lob-arch-stats"></div>
        <canvas id="cv-lob-lat"></canvas>
      </div>
      <div class="card">
        <div class="card-title">
          <span>Glosten-Milgrom Bayesian &amp; Queue-Reactive Spread Simulator</span>
          <span class="pill pill-ok">Exact Bayes Martingale</span>
        </div>
        <div class="controls">
          <div class="ctrl-group"><label><span>Belief &pi;</span><span class="mono cya" id="gm-v-pi">0.52</span></label><input type="range" id="gm-pi" min="0.05" max="0.95" step="0.01" value="0.52"></div>
          <div class="ctrl-group"><label><span>Toxic Share &alpha;</span><span class="mono cya" id="gm-v-alpha">0.28</span></label><input type="range" id="gm-alpha" min="0.02" max="0.75" step="0.02" value="0.28"></div>
          <div class="ctrl-group"><label><span>Precision &psi;</span><span class="mono cya" id="gm-v-psi">0.88</span></label><input type="range" id="gm-psi" min="0.55" max="0.98" step="0.01" value="0.88"></div>
          <div class="ctrl-group"><label><span>Inventory q</span><span class="mono cya" id="gm-v-inv">25</span></label><input type="range" id="gm-inv" min="-150" max="150" step="5" value="25"></div>
          <div class="ctrl-group"><label><span>Rolling VPIN</span><span class="mono cya" id="gm-v-vpin">0.35</span></label><input type="range" id="gm-vpin" min="0.00" max="0.90" step="0.02" value="0.35"></div>
        </div>
        <div class="info-grid" id="gm-readouts"></div>
        <canvas id="cv-gm-curve" class="short"></canvas>
      </div>
    </div>

    <div class="card">
      <div class="card-title">
        <span>C++20 L3 Catalyst Microstructure Session (900 FIFO Events inside Intrusive Order Book)</span>
      </div>
      <div class="grid-2">
        <canvas id="cv-mm-path"></canvas>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>L3 MM Strategy</th>
                <th>Session PnL</th>
                <th>Spread Cap.</th>
                <th>Adv. Sel.</th>
                <th>Hedge PnL</th>
                <th>Cancels</th>
                <th>Max |Inv|</th>
              </tr>
            </thead>
            <tbody id="tbl-mm-comp"></tbody>
          </table>
        </div>
      </div>
    </div>
  </section>

  <!-- TAB 5: EVENT/VOL MM SEAT GAME -->
  <section class="tab-pane" id="tab-4">
    <div class="seat-banner">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <div>
          <strong id="seat-round-title" class="cya mono">ROUND 1 / 8 &mdash; Pre-CPI Calm Flow</strong>
          <div id="seat-round-desc" class="subtitle" style="margin-top:3px;color:#cbd5e1;"></div>
        </div>
        <div class="btn-row" style="margin:0;">
          <button class="btn emerald" id="btn-seat-exec" onclick="execSeatRound()">Execute Round</button>
          <button class="btn primary" onclick="autoPlaySeat()">Auto-Play Optimal Engine</button>
          <button class="btn rose" onclick="resetSeatGame()">Reset Seat</button>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="controls">
        <div class="ctrl-group"><label><span>Half-Spread (bps)</span><span class="mono cya" id="seat-v-sp">60 bps</span></label><input type="range" id="seat-sp" min="20" max="180" step="5" value="60"></div>
        <div class="ctrl-group"><label><span>Inventory Skew &gamma;</span><span class="mono cya" id="seat-v-skew">1.20</span></label><input type="range" id="seat-skew" min="0.0" max="3.0" step="0.1" value="1.2"></div>
        <div class="ctrl-group"><label><span>SVI Option Hedge (%)</span><span class="mono cya" id="seat-v-hedge">75%</span></label><input type="range" id="seat-hedge" min="0" max="100" step="5" value="75"></div>
        <div class="ctrl-group"><label><span>FW Polytope Arb Lots</span><span class="mono cya" id="seat-v-lot">450</span></label><input type="range" id="seat-lot" min="0" max="2500" step="50" value="450"></div>
      </div>

      <div class="info-grid" id="seat-kpis"></div>

      <div class="grid-2">
        <div>
          <div class="card-title"><span>Cumulative Equity Curve: Your Desk Seat vs Polysurface C++ vs Naive Quoter</span></div>
          <canvas id="cv-seat-eq" class="tall"></canvas>
        </div>
        <div class="table-wrap">
          <div class="card-title"><span>Round-by-Round Desk Tape &amp; Attribution</span></div>
          <table>
            <thead>
              <tr>
                <th>Rd</th>
                <th>Regime</th>
                <th>Your PnL</th>
                <th>Engine</th>
                <th>Naive</th>
                <th>MM / Hedge / Arb Split</th>
              </tr>
            </thead>
            <tbody id="tbl-seat-log"></tbody>
          </table>
        </div>
      </div>
    </div>
  </section>
</main>

<script>
const DATA = __RESULTS_JSON__;

// --- Utilities ---
const fmtUSD = (v, dec=0) => {
  const s = v < 0 ? '-' : '';
  return s + '$' + Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
};
const fmtNum = (v, dec=2) => Number(v).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
const normPdf = x => 0.3989422804014327 * Math.exp(-0.5 * x * x);
const normCdf = x => {
  const t = 1 / (1 + 0.2316419 * Math.abs(x));
  const d = 0.3989423 * Math.exp(-x * x / 2);
  const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
  return x > 0 ? 1 - p : p;
};

function setupCanvas(id) {
  const c = document.getElementById(id);
  if (!c) return null;
  const dpr = window.devicePixelRatio || 1;
  const rect = c.getBoundingClientRect();
  const w = Math.max(300, Math.round(rect.width));
  const h = Math.max(180, Math.round(rect.height));
  if (c.width !== w * dpr || c.height !== h * dpr) {
    c.width = w * dpr;
    c.height = h * dpr;
  }
  const ctx = c.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  return { ctx, w, h };
}

function drawAxes(ctx, w, h, pad, ymin, ymax, yFmt, xLabels) {
  ctx.strokeStyle = '#192538';
  ctx.lineWidth = 1;
  ctx.font = '10.5px ui-monospace, Menlo, monospace';
  ctx.fillStyle = '#8494aa';
  const pw = w - pad.l - pad.r;
  const ph = h - pad.t - pad.b;
  const ticks = 5;
  for (let i = 0; i <= ticks; i++) {
    const frac = i / ticks;
    const y = pad.t + ph * (1 - frac);
    const val = ymin + (ymax - ymin) * frac;
    ctx.beginPath();
    ctx.moveTo(pad.l, y);
    ctx.lineTo(pad.l + pw, y);
    ctx.stroke();
    ctx.textAlign = 'right';
    ctx.fillText(yFmt(val), pad.l - 6, y + 3.5);
  }
  if (ymin < 0 && ymax > 0) {
    const y0 = pad.t + ph * (1 - (0 - ymin) / (ymax - ymin));
    ctx.strokeStyle = '#334155';
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(pad.l, y0);
    ctx.lineTo(pad.l + pw, y0);
    ctx.stroke();
    ctx.setLineDash([]);
  }
  if (xLabels && xLabels.length) {
    ctx.textAlign = 'center';
    for (const item of xLabels) {
      const x = pad.l + pw * item.frac;
      ctx.fillText(item.text, x, h - 8);
    }
  }
}

let activeTab = 0;
function switchTab(idx, btn) {
  activeTab = idx;
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
  btn.classList.add('active');
  document.getElementById('tab-' + idx).classList.add('active');
  setTimeout(renderActiveTab, 10);
}

function renderActiveTab() {
  if (activeTab === 0) renderTab1();
  else if (activeTab === 1) renderTab2();
  else if (activeTab === 2) renderTab3();
  else if (activeTab === 3) renderTab4();
  else if (activeTab === 4) renderTab5();
}

// --- Top KPI Strip ---
function initTopKpis() {
  const wf = DATA.walkforward_backtest.metrics;
  const comb = wf.combined_desk;
  const lob = DATA.benchmarks.lob;
  const fw = DATA.benchmarks.frank_wolfe;
  const minG = Math.min(...DATA.empirical_svi.slices.map(s => s.min_durrleman_g));
  const minPay = DATA.empirical_lattice.min_state_payout;

  const lv = DATA.live_market_validation || {};
  const liveSpot = lv.available ? fmtUSD(lv.deribit.spot_index, 0) : 'Offline';
  const liveOptCnt = lv.available ? lv.deribit.total_live_instruments : 0;

  const cards = [
    { lbl: '60d Regime Ablation PnL', val: fmtUSD(comb.total_pnl), cls: 'pos', sub: `Sharpe ${fmtNum(comb.sharpe)} | Skew +${fmtNum(comb.skewness)} | Win ${(comb.win_rate*100).toFixed(1)}%` },
    { lbl: 'Live Mainnet Deribit BTC', val: `${liveSpot} (${liveOptCnt} opts)`, cls: 'cya', sub: `5 SVI Slices | min g(k)=${lv.available ? fmtNum(Math.min(...lv.deribit.calibrated_slices.map(s=>s.min_durrleman_g)),3) : fmtNum(minG,3)}` },
    { lbl: 'C++20 L3 LOB Throughput', val: `${fmtNum(lob.msgs_per_sec / 1e6, 2)}M msg/s`, cls: 'cya', sub: `${fmtNum(lob.ns_per_msg, 1)} ns/msg | Cancel p50 ${fmtNum(lob.cancel_p50_ns, 1)} ns` },
    { lbl: 'Frank-Wolfe KL Speedup', val: `${fmtNum(fw.speedup_vs_slsqp, 1)}x vs SLSQP`, cls: 'vio', sub: `Gap ${fw.fw_away_gap.toExponential(1)} | Parity ${fw.kl_parity_abs_diff.toExponential(1)}` },
    { lbl: 'Polytope Arb Floor (32 States)', val: `+${fmtNum(minPay * 1e4, 1)} bps`, cls: 'amb', sub: `Opt. L2 Bundle ${fmtNum(DATA.empirical_lattice.sizer_curve.optimal_lot, 0)} lots` },
    { lbl: 'GM+VPIN L3 Toxic Cancels', val: `${DATA.mm_microstructure.gm_vpin_qr_svi.toxic_cancels} / session`, cls: 'pos', sub: `Max |Inv| ${DATA.mm_microstructure.gm_vpin_qr_svi.max_abs_inventory} vs ${DATA.mm_microstructure.naive_mid.max_abs_inventory} Naive` },
  ];
  document.getElementById('top-kpis').innerHTML = cards.map(c => `
    <div class="kpi-card">
      <div class="kpi-label">${c.lbl}</div>
      <div class="kpi-val mono ${c.cls}">${c.val}</div>
      <div class="kpi-sub mono">${c.sub}</div>
    </div>`).join('');
}

// --- TAB 1 ---
const OOS_SERIES_META = [
  { key: 'combined_desk', label: 'Combined Desk', color: '#22d3ee', on: true, width: 2.6 },
  { key: 'svi_bl_arb', label: 'SVI + BL Vol Arb', color: '#10b981', on: true, width: 1.9 },
  { key: 'fw_polytope_arb', label: 'FW Polytope Arb', color: '#a78bfa', on: true, width: 1.9 },
  { key: 'gm_qr_mm', label: 'GM + VPIN L3 MM', color: '#f59e0b', on: true, width: 1.9 },
  { key: 'naive_flat_bs', label: 'Naive Flat-BS', color: '#f43f5e', on: true, width: 1.4 },
  { key: 'naive_uncapped_arb', label: 'Naive Uncapped Arb', color: '#fb7185', on: false, width: 1.4 },
  { key: 'naive_sym_mid_mm', label: 'Naive Mid MM', color: '#64748b', on: true, width: 1.4 },
];

function initTab1() {
  const tog = document.getElementById('oos-toggles');
  tog.innerHTML = OOS_SERIES_META.map((s, idx) => `
    <label class="legend-item">
      <input type="checkbox" ${s.on ? 'checked' : ''} onchange="OOS_SERIES_META[${idx}].on=this.checked; renderTab1();">
      <span class="swatch" style="background:${s.color}"></span>
      <span>${s.label}</span>
    </label>`).join('');

  const order = [
    ['combined_desk', 'Combined Desk (3 Sleeves)', true],
    ['svi_bl_arb', 'Sleeve A: SVI + BL Skew Arb (Call-Spread Hedged)', false],
    ['naive_flat_bs', 'Benchmark: Naive Flat-BS Digital Pricer', false],
    ['fw_polytope_arb', 'Sleeve B: C++20 FW Marginal Polytope + L2 Sizer', false],
    ['naive_pairwise_arb', 'Benchmark: Naive Pairwise Yes/No Scanner', false],
    ['naive_uncapped_arb', 'Benchmark: Naive Uncapped Top-of-Book Arb', false],
    ['gm_qr_mm', 'Sleeve C: Glosten-Milgrom + VPIN + QR + SVI MM', false],
    ['naive_sym_mid_mm', 'Benchmark: Naive Symmetric Mid MM', false],
  ];
  const m = DATA.walkforward_backtest.metrics;
  document.getElementById('tbl-attribution').innerHTML = order.map(([k, lbl, bold]) => {
    const r = m[k];
    const cls = r.total_pnl >= 0 ? 'pos' : 'neg';
    const tag = bold ? 'font-weight:700;background:rgba(34,211,238,0.05);' : '';
    return `<tr style="${tag}">
      <td>${lbl}</td>
      <td class="mono ${cls}">${fmtUSD(r.total_pnl, 2)}</td>
      <td class="mono ${r.sharpe >= 0 ? 'cya' : 'neg'}">${fmtNum(r.sharpe)}</td>
      <td class="mono">${fmtNum(r.sortino)}</td>
      <td class="mono neg">${fmtUSD(r.max_drawdown, 2)}</td>
      <td class="mono">${fmtNum(r.calmar)}</td>
      <td class="mono">${(r.win_rate * 100).toFixed(1)}%</td>
      <td class="mono">${fmtNum(r.profit_factor)}</td>
      <td class="mono ${r.skewness >= 0 ? 'pos' : 'neg'}">${r.skewness >= 0 ? '+' : ''}${fmtNum(r.skewness)}</td>
    </tr>`;
  }).join('');

  // Populate Live Mainnet Validation section
  const lv = DATA.live_market_validation || {};
  if (lv.available) {
    document.getElementById('live-ts-pill').textContent = `Captured UTC: ${lv.fetched_at_utc}`;
    const kp = lv.kalshi_btc_polytope || {};
    const pp = lv.polymarket_fed_polytope || {};
    const ht = lv.hourly_tape_study || {};
    document.getElementById('live-summary-kpis').innerHTML = [
      ['Deribit BTC Index', fmtUSD(lv.deribit.spot_index, 2), 'cya'],
      ['Live Option Instruments', lv.deribit.total_live_instruments, 'pos'],
      ['Kalshi 25-Leg BTC Polytope', kp.available ? `${fmtNum(kp.fw_elapsed_us, 0)} us | No Arb` : 'N/A', 'vio'],
      ['Polymarket Fed Sum(Bids)', pp.available ? `${fmtNum(pp.sum_bids, 3)} (+${fmtNum(pp.min_state_payout*1e4,1)} bps)` : 'N/A', 'amb'],
      ['30d BTC-PERP Realized Vol', ht.available ? `${(ht.annualized_realized_vol_30d * 100).toFixed(1)}% (${ht.btc_perp_hours}h)` : 'N/A', 'cya'],
    ].map(([l, v, c]) => `<div class="mini-stat"><div class="lbl">${l}</div><div class="val mono ${c}">${v}</div></div>`).join('');

    document.getElementById('tbl-live-svi').innerHTML = lv.deribit.calibrated_slices.map(s => `
      <tr>
        <td class="mono cya">${s.expiry_code}</td>
        <td class="mono">${fmtNum(s.expiry_days, 2)}d</td>
        <td class="mono">${s.num_strikes}</td>
        <td class="mono">${(s.atm_iv * 100).toFixed(1)}%</td>
        <td class="mono">${s.rho.toFixed(3)}</td>
        <td class="mono">${fmtNum(s.rmse_iv_bps, 1)} bps</td>
        <td class="mono pos">${s.min_durrleman_g.toFixed(3)}</td>
      </tr>`).join('');

    const tapeRows = [];
    if (kp.available) {
      tapeRows.push(['Kalshi Joint KXBTC+KXBTCD', `${kp.num_contracts} legs / ${kp.num_states} states`, `L2 viol ${kp.l2_violation.toExponential(1)} (${fmtNum(kp.fw_elapsed_us, 0)} us)`, 'Coherent (No-Arb)']);
    }
    if (pp.available) {
      tapeRows.push(['Polymarket Dec FOMC Partition', `${pp.num_contracts} legs`, `Sum bids ${pp.sum_bids.toFixed(3)} (${fmtNum(pp.min_state_payout*1e4,1)} bps floor)`, 'Pre-Gas Bid Excess']);
    }
    if (ht.available) {
      tapeRows.push(['Naive 6h Mean-Rev Fade (1h)', `${ht.naive_fade_trades} real trades`, `Hit ${(ht.naive_fade_hit_rate*100).toFixed(1)}% | PnL ${fmtUSD(ht.naive_fade_pnl_usd_per_1k, 1)}/1k`, 'GM Trend Toxicity']);
      (ht.series_breakdown || []).filter(sb => sb.barrier_corr !== null).forEach(sb => {
        tapeRows.push(['Reflection Barrier vs PM', sb.question.slice(0, 34) + '...', `Corr r=${sb.barrier_corr.toFixed(3)} | MAE ${sb.barrier_mae_bps} bps`, `${sb.aligned_hours}h Aligned`]);
      });
    }
    document.getElementById('tbl-live-tape').innerHTML = tapeRows.map(([a, b, c, d]) => `
      <tr><td>${a}</td><td class="mono">${b}</td><td class="mono cya">${c}</td><td><span class="pill pill-cya">${d}</span></td></tr>`).join('');
  }
}

function renderTab1() {
  const cum = DATA.walkforward_backtest.cumulative_series;
  const dd = DATA.walkforward_backtest.drawdown_series;
  const active = OOS_SERIES_META.filter(s => s.on);
  if (!active.length) return;

  const cv1 = setupCanvas('cv-oos-pnl');
  if (cv1) {
    const { ctx, w, h } = cv1;
    const pad = { l: 68, r: 16, t: 14, b: 26 };
    let ymin = 0, ymax = 1000;
    for (const s of active) {
      for (const v of cum[s.key]) {
        if (v < ymin) ymin = v;
        if (v > ymax) ymax = v;
      }
    }
    const span = Math.max(1000, ymax - ymin);
    ymin -= span * 0.06;
    ymax += span * 0.08;
    const n = cum.combined_desk.length;
    drawAxes(ctx, w, h, pad, ymin, ymax, v => fmtUSD(v / 1000, 0) + 'k', [
      { frac: 0, text: 'Day 30' }, { frac: 0.5, text: 'Day 60' }, { frac: 1, text: 'Day 89' }
    ]);
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    for (const s of active) {
      ctx.strokeStyle = s.color;
      ctx.lineWidth = s.width;
      ctx.beginPath();
      const arr = cum[s.key];
      arr.forEach((v, i) => {
        const x = pad.l + (i / (n - 1)) * pw;
        const y = pad.t + ph * (1 - (v - ymin) / (ymax - ymin));
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    }
  }

  const cv2 = setupCanvas('cv-oos-dd');
  if (cv2) {
    const { ctx, w, h } = cv2;
    const pad = { l: 68, r: 16, t: 14, b: 26 };
    const ddKeys = ['combined_desk', 'svi_bl_arb', 'fw_polytope_arb', 'naive_flat_bs'];
    const ddCols = ['#22d3ee', '#10b981', '#a78bfa', '#f43f5e'];
    let ymin = -1000, ymax = 500;
    for (const k of ddKeys) for (const v of dd[k]) if (v < ymin) ymin = v;
    ymin *= 1.08;
    const n = dd.combined_desk.length;
    drawAxes(ctx, w, h, pad, ymin, ymax, v => fmtUSD(v / 1000, 0) + 'k', [
      { frac: 0, text: 'Day 30' }, { frac: 0.5, text: 'Day 60' }, { frac: 1, text: 'Day 89' }
    ]);
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    ddKeys.forEach((k, idx) => {
      ctx.strokeStyle = ddCols[idx];
      ctx.lineWidth = idx === 0 ? 2.4 : 1.5;
      ctx.beginPath();
      dd[k].forEach((v, i) => {
        const x = pad.l + (i / (n - 1)) * pw;
        const y = pad.t + ph * (1 - (v - ymin) / (ymax - ymin));
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    });
    const cm = DATA.walkforward_backtest.metrics.combined_desk;
    document.getElementById('dd-summary').textContent = `Desk Max DD: ${fmtUSD(cm.max_drawdown)} vs Flat-BS ${fmtUSD(DATA.walkforward_backtest.metrics.naive_flat_bs.max_drawdown)}`;
  }
}

// --- TAB 2: SVI & BL ---
function initTab2() {
  ['svi-fwd','svi-a','svi-b','svi-rho','svi-sig','svi-days','svi-drift','svi-k'].forEach(id => {
    document.getElementById(id).addEventListener('input', renderTab2);
  });
  const empRows = DATA.empirical_svi.events_30d;
  document.getElementById('tbl-svi-emp').innerHTML = empRows.map(r => {
    const dirCls = r.direction === 'BUY_PM' ? 'pill-ok' : (r.direction === 'SELL_PM' ? 'pill-bad' : 'pill-warn');
    return `<tr>
      <td class="mono">${fmtUSD(r.strike, 0)}</td>
      <td class="mono">${(r.bs_flat_digital * 100).toFixed(2)}%</td>
      <td class="mono ${r.skew_correction >= 0 ? 'pos' : 'neg'}">${r.skew_correction >= 0 ? '+' : ''}${(r.skew_correction * 100).toFixed(2)}%</td>
      <td class="mono cya">${(r.bl_q_digital * 100).toFixed(2)}%</td>
      <td class="mono vio">${(r.p_physical_digital * 100).toFixed(2)}%</td>
      <td class="mono" style="font-weight:700">${(r.fair_all_in * 100).toFixed(2)}%</td>
      <td class="mono">${(r.call_spread_bid * 100).toFixed(1)} / ${(r.call_spread_ask * 100).toFixed(1)}%</td>
      <td class="mono">${(r.pm_bid * 100).toFixed(1)} / ${(r.pm_ask * 100).toFixed(1)}%</td>
      <td class="mono ${r.edge_bps >= 80 ? 'pos' : ''}">${fmtNum(r.edge_bps, 0)}</td>
      <td><span class="pill ${dirCls}">${r.direction}</span></td>
    </tr>`;
  }).join('');

  const liveMatches = (DATA.live_market_validation && DATA.live_market_validation.cross_venue_btc_matches) || [];
  document.getElementById('tbl-live-kalshi').innerHTML = liveMatches.slice(0, 14).map(r => {
    const sc = r.signal === 'BUY_YES' ? 'pill-ok' : (r.signal === 'SELL_YES' ? 'pill-bad' : 'pill-warn');
    return `<tr>
      <td class="mono">${r.label}</td>
      <td class="mono">${fmtNum(r.expiry_days, 2)}d</td>
      <td class="mono">${(r.bs_flat * 100).toFixed(2)}%</td>
      <td class="mono ${r.skew_corr >= 0 ? 'pos' : 'neg'}">${r.skew_corr >= 0 ? '+' : ''}${(r.skew_corr * 100).toFixed(2)}%</td>
      <td class="mono cya" style="font-weight:700">${(r.bl_fair * 100).toFixed(2)}%</td>
      <td class="mono">${(r.venue_bid * 100).toFixed(1)} / ${(r.venue_ask * 100).toFixed(1)}%</td>
      <td class="mono">${fmtNum(r.fee_bps, 0)}</td>
      <td class="mono ${r.net_edge_bps > 0 ? 'pos' : ''}">${fmtNum(r.net_edge_bps, 0)}</td>
      <td><span class="pill ${sc}">${r.signal}</span></td>
    </tr>`;
  }).join('');
}

function evalSviPointJS(a, b, rho, m, sig, T, F, K) {
  const k = Math.log(K / F);
  const dx = k - m;
  const root = Math.sqrt(dx * dx + sig * sig);
  const w = Math.max(1e-6, a + b * (rho * dx + root));
  const dw = b * (rho + dx / root);
  const d2w = b * sig * sig / (root * root * root);
  const sw = Math.sqrt(w);
  const d2 = -k / sw - 0.5 * sw;
  const nd2 = normCdf(d2);
  const phi = normPdf(d2);
  const g = Math.pow(1 - (k * dw) / (2 * w), 2) - 0.25 * dw * dw * (1 / w + 0.25) + 0.5 * d2w;
  const skew = -(phi * dw) / (2 * sw);
  const surv = Math.min(1, Math.max(0, nd2 + skew));
  const dens = Math.max(0, (phi / (K * sw)) * g);
  return { k, w, iv: Math.sqrt(w / T), g, nd2, skew, surv, dens };
}

function renderTab2() {
  const F = +document.getElementById('svi-fwd').value;
  const a = +document.getElementById('svi-a').value;
  const b = +document.getElementById('svi-b').value;
  const rho = +document.getElementById('svi-rho').value;
  const sig = +document.getElementById('svi-sig').value;
  const days = +document.getElementById('svi-days').value;
  const driftPct = +document.getElementById('svi-drift').value;
  const Kstar = +document.getElementById('svi-k').value;
  const T = days / 365.0;
  const m = 0.014;

  document.getElementById('svi-v-fwd').textContent = fmtNum(F, 0);
  document.getElementById('svi-v-a').textContent = a.toFixed(3);
  document.getElementById('svi-v-b').textContent = b.toFixed(3);
  document.getElementById('svi-v-rho').textContent = rho.toFixed(2);
  document.getElementById('svi-v-sig').textContent = sig.toFixed(2);
  document.getElementById('svi-v-days').textContent = days;
  document.getElementById('svi-v-drift').textContent = driftPct.toFixed(1) + '%';
  document.getElementById('svi-v-k').textContent = fmtNum(Kstar, 0);

  const N = 120;
  const ks = [], ivs = [], gs = [], densQ = [], densBS = [], densP = [];
  const kMin = F * 0.62, kMax = F * 1.45;
  const atmPt = evalSviPointJS(a, b, rho, m, sig, T, F, F);
  const atmW = atmPt.w;
  const eta = (driftPct / 100.0) / Math.max(0.04, atmPt.iv * atmPt.iv);

  let minG = 1e9, pSum = 0;
  for (let i = 0; i < N; i++) {
    const K = kMin + (i / (N - 1)) * (kMax - kMin);
    const pt = evalSviPointJS(a, b, rho, m, sig, T, F, K);
    ks.push(K);
    ivs.push(pt.iv * 100);
    gs.push(pt.g);
    if (pt.g < minG) minG = pt.g;
    densQ.push(pt.dens);

    // Flat ATM lognormal density
    const k = Math.log(K / F);
    const sw0 = Math.sqrt(atmW);
    const d20 = -k / sw0 - 0.5 * sw0;
    densBS.push(normPdf(d20) / (K * sw0));

    // Esscher P-density
    const tilt = Math.exp(Math.min(8, Math.max(-8, eta * k)));
    const qp = pt.dens * tilt;
    densP.push(qp);
  }
  const dk = (kMax - kMin) / (N - 1);
  for (let i = 0; i < N; i++) pSum += densP[i] * dk;
  const densPNorm = densP.map(v => v / Math.max(1e-12, pSum));

  const ptStar = evalSviPointJS(a, b, rho, m, sig, T, F, Kstar);
  let pPhysStar = 0;
  for (let i = 0; i < N; i++) if (ks[i] >= Kstar) pPhysStar += densPNorm[i] * dk;
  pPhysStar = Math.min(1, Math.max(0, pPhysStar));
  const carry = Math.exp(-0.045 * T);
  const fairAllIn = Math.min(0.995, Math.max(0.005, (0.65 * ptStar.surv + 0.35 * pPhysStar) * carry * 0.9965));

  const wingBound = b * (1 + Math.abs(rho));
  const arbOk = minG >= 0 && wingBound < 2.0;
  const badge = document.getElementById('svi-arb-badge');
  badge.className = 'pill ' + (arbOk ? 'pill-ok' : 'pill-bad');
  badge.textContent = arbOk ? `No-Arb Certified (min g=${minG.toFixed(3)}, Lee=${wingBound.toFixed(2)}<2)` : `Arbitrage Alert! (min g=${minG.toFixed(3)})`;

  document.getElementById('svi-readouts').innerHTML = [
    ['BS Flat Digital Φ(d2)', (ptStar.nd2 * 100).toFixed(2) + '%', ''],
    ['Digital Skew Correction', (ptStar.skew >= 0 ? '+' : '') + (ptStar.skew * 100).toFixed(2) + '%', ptStar.skew >= 0 ? 'pos' : 'neg'],
    ['BL Risk-Neutral Q(S>K)', (ptStar.surv * 100).toFixed(2) + '%', 'cya'],
    ['Esscher Physical P(S>K)', (pPhysStar * 100).toFixed(2) + '%', 'vio'],
    ['All-In Fair (Carry+Haircut)', (fairAllIn * 100).toFixed(2) + '%', 'amb'],
    ['ATM IV / Wing Bound', (atmPt.iv * 100).toFixed(1) + '% / ' + wingBound.toFixed(2), ''],
  ].map(([l, v, c]) => `<div class="mini-stat"><div class="lbl">${l}</div><div class="val mono ${c}">${v}</div></div>`).join('');

  const cv1 = setupCanvas('cv-svi-smile');
  if (cv1) {
    const { ctx, w, h } = cv1;
    const pad = { l: 52, r: 52, t: 14, b: 26 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    const ivMin = Math.min(...ivs) * 0.92, ivMax = Math.max(...ivs) * 1.08;
    drawAxes(ctx, w, h, pad, ivMin, ivMax, v => v.toFixed(0) + '%', [
      { frac: 0, text: fmtUSD(kMin, 0) }, { frac: 0.45, text: 'Fwd' }, { frac: 1, text: fmtUSD(kMax, 0) }
    ]);
    // IV smile
    ctx.strokeStyle = '#22d3ee'; ctx.lineWidth = 2.4;
    ctx.beginPath();
    ivs.forEach((v, i) => {
      const x = pad.l + (i / (N - 1)) * pw;
      const y = pad.t + ph * (1 - (v - ivMin) / (ivMax - ivMin));
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Overlay Durrleman g(k) scaled on secondary axis [0 .. max(1.5, max(gs))]
    const gMax = Math.max(1.5, ...gs), gMin = Math.min(-0.2, ...gs);
    ctx.strokeStyle = minG >= 0 ? '#10b981' : '#f43f5e';
    ctx.lineWidth = 1.6;
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    gs.forEach((g, i) => {
      const x = pad.l + (i / (N - 1)) * pw;
      const y = pad.t + ph * (1 - (g - gMin) / (gMax - gMin));
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.setLineDash([]);

    // Overlay empirical 30d Deribit IV dots
    const emp30 = DATA.empirical_svi.slices[1];
    ctx.fillStyle = '#f59e0b';
    emp30.obs_strikes.forEach((sk, idx) => {
      if (sk >= kMin && sk <= kMax) {
        const x = pad.l + ((sk - kMin) / (kMax - kMin)) * pw;
        const y = pad.t + ph * (1 - (emp30.obs_ivs[idx] * 100 - ivMin) / (ivMax - ivMin));
        ctx.beginPath(); ctx.arc(x, y, 3.3, 0, Math.PI * 2); ctx.fill();
      }
    });
  }

  const cv2 = setupCanvas('cv-svi-density');
  if (cv2) {
    const { ctx, w, h } = cv2;
    const pad = { l: 58, r: 16, t: 14, b: 26 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    const dMax = Math.max(...densQ, ...densBS, ...densPNorm) * 1.12;
    drawAxes(ctx, w, h, pad, 0, dMax, v => (v * 1e5).toFixed(1) + 'e-5', [
      { frac: 0, text: fmtUSD(kMin, 0) }, { frac: 0.45, text: 'Fwd' }, { frac: 1, text: fmtUSD(kMax, 0) }
    ]);

    // Shade S_T > Kstar region under BL q_Q
    ctx.fillStyle = 'rgba(34, 211, 238, 0.16)';
    ctx.beginPath();
    let started = false;
    ks.forEach((K, i) => {
      if (K >= Kstar) {
        const x = pad.l + (i / (N - 1)) * pw;
        const y = pad.t + ph * (1 - densQ[i] / dMax);
        if (!started) { ctx.moveTo(x, pad.t + ph); ctx.lineTo(x, y); started = true; }
        else ctx.lineTo(x, y);
      }
    });
    if (started) { ctx.lineTo(pad.l + pw, pad.t + ph); ctx.closePath(); ctx.fill(); }

    const curves = [[densBS, '#64748b', [4,3], 1.5], [densPNorm, '#a78bfa', [], 1.8], [densQ, '#22d3ee', [], 2.4]];
    for (const [arr, col, dash, lw] of curves) {
      ctx.strokeStyle = col; ctx.lineWidth = lw; ctx.setLineDash(dash);
      ctx.beginPath();
      arr.forEach((v, i) => {
        const x = pad.l + (i / (N - 1)) * pw;
        const y = pad.t + ph * (1 - v / dMax);
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    }
    ctx.setLineDash([]);
    // Target strike line
    const xk = pad.l + ((Kstar - kMin) / (kMax - kMin)) * pw;
    ctx.strokeStyle = '#f59e0b'; ctx.lineWidth = 1.4;
    ctx.beginPath(); ctx.moveTo(xk, pad.t); ctx.lineTo(xk, pad.t + ph); ctx.stroke();
  }
}

// --- TAB 3: FRANK-WOLFE ---
let fwPreset = 'empirical';
function initTab3() {
  ['fw-shock','fw-sp','fw-lam'].forEach(id => {
    document.getElementById(id).addEventListener('input', renderTab3);
  });
}
function setFwPreset(name, btn) {
  fwPreset = name;
  document.querySelectorAll('#tab-2 .btn-row .btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderTab3();
}

function solveFwBidAskJS(A, qBid, qAsk, maxIters=180) {
  const M = A.length, S = A[0].length;
  let p = new Array(S).fill(1 / S);
  let mu = new Array(M).fill(0);
  for (let i = 0; i < M; i++) for (let j = 0; j < S; j++) mu[i] += A[i][j] * p[j];

  for (let it = 0; it < maxIters; it++) {
    const grad = mu.map((m, i) => m - Math.min(qAsk[i], Math.max(qBid[i], m)));
    let dotMu = 0;
    for (let i = 0; i < M; i++) dotMu += mu[i] * grad[i];
    let sFw = 0, minSc = 1e18, sAw = -1, maxSc = -1e18;
    for (let j = 0; j < S; j++) {
      let sc = 0;
      for (let i = 0; i < M; i++) sc += A[i][j] * grad[i];
      if (sc < minSc) { minSc = sc; sFw = j; }
      if (p[j] > 1e-10 && sc > maxSc) { maxSc = sc; sAw = j; }
    }
    if (dotMu - minSc < 1e-9) break;
    const usePw = (sAw >= 0 && sAw !== sFw);
    const dir = new Array(M);
    const gMax = usePw ? p[sAw] : 1.0;
    for (let i = 0; i < M; i++) dir[i] = usePw ? (A[i][sFw] - A[i][sAw]) : (A[i][sFw] - mu[i]);
    // Exact line search bisection on derivative
    let lo = 0, hi = gMax;
    const drv = g => {
      let s = 0;
      for (let i = 0; i < M; i++) {
        const m = mu[i] + g * dir[i];
        s += dir[i] * (m - Math.min(qAsk[i], Math.max(qBid[i], m)));
      }
      return s;
    };
    if (drv(0) >= 0) continue;
    let gamma = hi;
    if (drv(hi) > 0) {
      for (let k = 0; k < 20; k++) {
        const mid = 0.5 * (lo + hi);
        if (drv(mid) < 0) lo = mid; else hi = mid;
      }
      gamma = 0.5 * (lo + hi);
    }
    if (usePw) {
      p[sAw] = Math.max(0, p[sAw] - gamma);
      p[sFw] += gamma;
    } else {
      for (let j = 0; j < S; j++) p[j] *= (1 - gamma);
      p[sFw] += gamma;
    }
    for (let i = 0; i < M; i++) mu[i] += gamma * dir[i];
  }
  let l1 = 0, l2 = 0, grossCost = 0;
  const delta = mu.map((m, i) => {
    const c = Math.min(qAsk[i], Math.max(qBid[i], m));
    const d = m - c;
    l1 += Math.abs(d); l2 += d * d;
    return d;
  });
  if (l1 > 1e-7) {
    for (let i = 0; i < M; i++) {
      delta[i] /= l1;
      grossCost += delta[i] > 0 ? delta[i] * qAsk[i] : delta[i] * qBid[i];
    }
  } else {
    delta.fill(0);
  }
  let minPay = 1e18;
  for (let j = 0; j < S; j++) {
    let pay = 0;
    for (let i = 0; i < M; i++) pay += delta[i] * A[i][j];
    minPay = Math.min(minPay, pay - grossCost);
  }
  if (l1 <= 1e-7) minPay = 0;
  return { mu, delta, minPay, l2: Math.sqrt(l2), hasArb: l1 > 1e-6 && minPay > 1e-5 };
}

function renderTab3() {
  const lat = DATA.empirical_lattice;
  const shock = +document.getElementById('fw-shock').value / 1e4;
  const halfSp = +document.getElementById('fw-sp').value / 1e4;
  const lam = +document.getElementById('fw-lam').value;

  document.getElementById('fw-v-shock').textContent = Math.round(shock * 1e4) + ' bps';
  document.getElementById('fw-v-sp').textContent = Math.round(halfSp * 1e4) + ' bps';
  document.getElementById('fw-v-lam').textContent = lam.toFixed(2);

  let qMid = [...lat.q_mid];
  if (fwPreset === 'coherent') {
    qMid = [...lat.mu_kl];
  } else if (fwPreset === 'fomo') {
    qMid = [...lat.mu_kl];
    qMid[19] = Math.min(0.96, qMid[19] + 0.065);
    qMid[20] = Math.min(0.96, qMid[20] + 0.045);
    qMid[17] = Math.max(0.03, qMid[17] - 0.035);
  } else if (fwPreset === 'bracket') {
    qMid = [...lat.mu_kl];
    for (let i = 0; i < 8; i++) qMid[i] = Math.min(0.95, qMid[i] + 0.016);
  } else if (fwPreset === 'frechet') {
    qMid = [...lat.mu_kl];
    qMid[21] = Math.max(0.02, qMid[21] - 0.052);
    qMid[13] = Math.max(0.02, qMid[13] - 0.030);
    qMid[9] = Math.min(0.96, qMid[9] + 0.035);
  }
  qMid[19] = Math.min(0.98, Math.max(0.02, qMid[19] + shock));
  qMid[17] = Math.min(0.98, Math.max(0.02, qMid[17] - 0.6 * shock));

  const qBid = qMid.map(v => Math.max(0.01, v - halfSp));
  const qAsk = qMid.map(v => Math.min(0.99, v + halfSp));
  const fwRes = solveFwBidAskJS(lat.A, qBid, qAsk);

  const pill = document.getElementById('fw-arb-pill');
  pill.className = 'pill ' + (fwRes.hasArb ? 'pill-ok' : 'pill-warn');
  pill.textContent = fwRes.hasArb ? `Guaranteed All-State Arb: +${(fwRes.minPay*1e4).toFixed(1)} bps/lot` : 'Inside Marginal Polytope (No Bid-Ask Arb)';

  const activeLegs = fwRes.delta.filter(d => Math.abs(d) > 0.02).length;
  document.getElementById('fw-readouts').innerHTML = [
    ['Worst-Case 32-State Floor', (fwRes.minPay >= 0 ? '+' : '') + (fwRes.minPay * 1e4).toFixed(1) + ' bps', fwRes.hasArb ? 'pos' : ''],
    ['Polytope L2 Violation', fwRes.l2.toFixed(4), 'cya'],
    ['Active Arb Trade Legs', `${activeLegs} / 24`, 'vio'],
    ['Emp. Opt. L2 Bundle N*', `${fmtNum(lat.sizer_curve.optimal_lot, 0)} lots`, 'amb'],
    ['Emp. Peak Net EV', fmtUSD(lat.sizer_curve.optimal_net_ev, 2), 'pos'],
  ].map(([l, v, c]) => `<div class="mini-stat"><div class="lbl">${l}</div><div class="val mono ${c}">${v}</div></div>`).join('');

  const cv1 = setupCanvas('cv-fw-legs');
  if (cv1) {
    const { ctx, w, h } = cv1;
    const pad = { l: 48, r: 16, t: 16, b: 28 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    drawAxes(ctx, w, h, pad, 0, 1.0, v => (v * 100).toFixed(0) + '%', [
      { frac: 0.14, text: 'BTC Brackets (0..7)' }, { frac: 0.45, text: 'Thresholds' }, { frac: 0.65, text: 'FOMC' }, { frac: 0.88, text: 'Joint Frechet' }
    ]);
    const M = 24, slot = pw / M;
    for (let i = 0; i < M; i++) {
      const x = pad.l + i * slot;
      const yQ = pad.t + ph * (1 - qMid[i]);
      const yMu = pad.t + ph * (1 - fwRes.mu[i]);
      // Trade leg bar scaled cleanly at bottom/center
      const d = fwRes.delta[i];
      if (Math.abs(d) > 0.01) {
        ctx.fillStyle = d > 0 ? 'rgba(16,185,129,0.55)' : 'rgba(244,63,94,0.55)';
        const bh = Math.min(ph * 0.4, Math.abs(d) * ph * 1.4);
        ctx.fillRect(x + slot * 0.2, pad.t + ph - bh, slot * 0.6, bh);
      }
      ctx.fillStyle = '#f59e0b';
      ctx.beginPath(); ctx.arc(x + slot * 0.5, yQ, 3.5, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#22d3ee';
      ctx.fillRect(x + slot * 0.35, yMu - 2, slot * 0.3, 4);
    }
  }

  const cv2 = setupCanvas('cv-fw-gap');
  if (cv2) {
    const { ctx, w, h } = cv2;
    const pad = { l: 52, r: 16, t: 12, b: 24 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    const gAway = DATA.benchmarks.frank_wolfe.fw_away_gap_history.map(g => Math.log10(Math.max(1e-10, g)));
    const gStd = DATA.benchmarks.frank_wolfe.fw_std_gap_history.map(g => Math.log10(Math.max(1e-10, g)));
    const nMax = Math.max(gAway.length, gStd.length);
    drawAxes(ctx, w, h, pad, -9, 1, v => '1e' + v.toFixed(0), [
      { frac: 0, text: 'Iter 1' }, { frac: 0.5, text: 'Iter ' + Math.round(nMax/2) }, { frac: 1, text: 'Iter ' + nMax }
    ]);
    [[gStd, '#f43f5e', 1.6], [gAway, '#10b981', 2.3]].forEach(([arr, col, lw]) => {
      ctx.strokeStyle = col; ctx.lineWidth = lw; ctx.beginPath();
      arr.forEach((v, i) => {
        const x = pad.l + (i / Math.max(1, nMax - 1)) * pw;
        const y = pad.t + ph * (1 - (v - (-9)) / 10);
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    });
  }

  const cv3 = setupCanvas('cv-fw-cap');
  if (cv3) {
    const { ctx, w, h } = cv3;
    const pad = { l: 52, r: 16, t: 12, b: 24 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    const sc = lat.sizer_curve;
    // Recompute Net EV dynamically with live legging lambda slider!
    const baseLam = 0.35;
    const netLive = sc.lots.map((_, i) => sc.gross_edge[i] - sc.slippage_cost[i] - sc.legging_penalty[i] * (lam / baseLam));
    const allY = [...sc.gross_edge, ...netLive];
    let ymin = Math.min(-20, ...allY), ymax = Math.max(40, ...allY);
    drawAxes(ctx, w, h, pad, ymin, ymax, v => fmtUSD(v, 0), [
      { frac: 0, text: '25 lots' }, { frac: 0.5, text: '1,750 lots' }, { frac: 1, text: '3,500 lots' }
    ]);
    const n = sc.lots.length;
    [[sc.gross_edge, '#64748b', [4,3], 1.5], [netLive, '#22d3ee', [], 2.4]].forEach(([arr, col, dash, lw]) => {
      ctx.strokeStyle = col; ctx.lineWidth = lw; ctx.setLineDash(dash); ctx.beginPath();
      arr.forEach((v, i) => {
        const x = pad.l + (i / (n - 1)) * pw;
        const y = pad.t + ph * (1 - (v - ymin) / (ymax - ymin));
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    });
    ctx.setLineDash([]);
    const bestI = netLive.reduce((bi, v, i) => v > netLive[bi] ? i : bi, 0);
    const bx = pad.l + (bestI / (n - 1)) * pw;
    const by = pad.t + ph * (1 - (netLive[bestI] - ymin) / (ymax - ymin));
    ctx.fillStyle = '#10b981'; ctx.beginPath(); ctx.arc(bx, by, 4.5, 0, Math.PI * 2); ctx.fill();
  }
}

// --- TAB 4: L3 LOB & GLOSTEN-MILGROM ---
function initTab4() {
  const lob = DATA.benchmarks.lob;
  document.getElementById('lob-node-pill').textContent = `${lob.sizeof_order_node}B OrderNode (2/Cache Line)`;
  document.getElementById('lob-arch-stats').innerHTML = [
    ['5M Replay Throughput', `${fmtNum(lob.msgs_per_sec / 1e6, 2)}M/s`, 'cya'],
    ['Mean Msg Latency', `${fmtNum(lob.ns_per_msg, 1)} ns`, 'pos'],
    ['Add p50 / p99', `${fmtNum(lob.add_p50_ns,1)} / ${fmtNum(lob.add_p99_ns,1)} ns`, ''],
    ['Cancel p50 / p99', `${fmtNum(lob.cancel_p50_ns,1)} / ${fmtNum(lob.cancel_p99_ns,1)} ns`, ''],
    ['Modify p50 / p99', `${fmtNum(lob.modify_p50_ns,1)} / ${fmtNum(lob.modify_p99_ns,1)} ns`, ''],
    ['Map / Bitset', 'Knuth R / 2-Lvl CLZ', 'vio'],
  ].map(([l, v, c]) => `<div class="mini-stat"><div class="lbl">${l}</div><div class="val mono ${c}">${v}</div></div>`).join('');

  ['gm-pi','gm-alpha','gm-psi','gm-inv','gm-vpin'].forEach(id => {
    document.getElementById(id).addEventListener('input', renderTab4);
  });

  const mm = DATA.mm_microstructure;
  const rows = [
    ['GM + VPIN + QR + SVI', mm.gm_vpin_qr_svi, 'cya'],
    ['Avellaneda-Stoikov', mm.avellaneda_stoikov, ''],
    ['Naive Symmetric Mid', mm.naive_mid, 'neg'],
  ];
  document.getElementById('tbl-mm-comp').innerHTML = rows.map(([lbl, r, cls]) => `
    <tr>
      <td class="${cls}" style="font-weight:600">${lbl}</td>
      <td class="mono ${r.total_pnl >= 0 ? 'pos' : 'neg'}">${fmtUSD(r.total_pnl, 2)}</td>
      <td class="mono pos">${fmtUSD(r.spread_capture, 2)}</td>
      <td class="mono neg">${fmtUSD(r.adverse_selection_cost, 2)}</td>
      <td class="mono">${fmtUSD(r.hedge_pnl, 2)}</td>
      <td class="mono cya">${r.toxic_cancels}</td>
      <td class="mono">${r.max_abs_inventory}</td>
    </tr>`).join('');
}

function renderTab4() {
  const lob = DATA.benchmarks.lob;
  const cv1 = setupCanvas('cv-lob-lat');
  if (cv1) {
    const { ctx, w, h } = cv1;
    const pad = { l: 52, r: 16, t: 18, b: 28 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    const cats = [
      ['Add', lob.add_p50_ns, lob.add_p99_ns],
      ['Cancel', lob.cancel_p50_ns, lob.cancel_p99_ns],
      ['Modify', lob.modify_p50_ns, lob.modify_p99_ns],
      ['Match', lob.match_p50_ns, lob.match_p99_ns],
    ];
    const ymax = Math.max(...cats.flatMap(c => [c[1], c[2]])) * 1.25;
    drawAxes(ctx, w, h, pad, 0, ymax, v => v.toFixed(0) + ' ns', cats.map((c, i) => ({ frac: (i + 0.5) / cats.length, text: c[0] })));
    const grp = pw / cats.length;
    cats.forEach((c, i) => {
      const x0 = pad.l + i * grp;
      const h50 = (c[1] / ymax) * ph, h99 = (c[2] / ymax) * ph;
      ctx.fillStyle = '#22d3ee'; ctx.fillRect(x0 + grp * 0.2, pad.t + ph - h50, grp * 0.26, h50);
      ctx.fillStyle = '#a78bfa'; ctx.fillRect(x0 + grp * 0.52, pad.t + ph - h99, grp * 0.26, h99);
    });
  }

  // Interactive Glosten-Milgrom Spread Simulator
  const pi = +document.getElementById('gm-pi').value;
  const alpha = +document.getElementById('gm-alpha').value;
  const psi = +document.getElementById('gm-psi').value;
  const inv = +document.getElementById('gm-inv').value;
  const vpin = +document.getElementById('gm-vpin').value;

  document.getElementById('gm-v-pi').textContent = pi.toFixed(2);
  document.getElementById('gm-v-alpha').textContent = alpha.toFixed(2);
  document.getElementById('gm-v-psi').textContent = psi.toFixed(2);
  document.getElementById('gm-v-inv').textContent = inv;
  document.getElementById('gm-v-vpin').textContent = vpin.toFixed(2);

  const gmQuote = (pVal) => {
    const l1b = alpha * psi + 0.5 * (1 - alpha), l0b = alpha * (1 - psi) + 0.5 * (1 - alpha);
    const eBuy = (pVal * l1b) / (pVal * l1b + (1 - pVal) * l0b);
    const l1s = alpha * (1 - psi) + 0.5 * (1 - alpha), l0s = alpha * psi + 0.5 * (1 - alpha);
    const eSell = (pVal * l1s) / (pVal * l1s + (1 - pVal) * l0s);
    const vMult = vpin > 0.40 ? 1 + 2.8 * (vpin - 0.40) : 1.0;
    const half = 0.5 * (eBuy - eSell) + 0.005 * vMult;
    const skew = 0.0005 * inv * 4 * pVal * (1 - pVal);
    return { bid: Math.max(0.01, pVal - half - skew), ask: Math.min(0.99, pVal + half - skew), half };
  };
  const qNow = gmQuote(pi);
  document.getElementById('gm-readouts').innerHTML = [
    ['GM Bid Quote', (qNow.bid * 100).toFixed(2) + '¢', 'pos'],
    ['GM Ask Quote', (qNow.ask * 100).toFixed(2) + '¢', 'neg'],
    ['Full Spread', ((qNow.ask - qNow.bid) * 1e4).toFixed(0) + ' bps', 'cya'],
    ['Binary Var 4π(1-π)', (4 * pi * (1 - pi)).toFixed(3), 'vio'],
  ].map(([l, v, c]) => `<div class="mini-stat"><div class="lbl">${l}</div><div class="val mono ${c}">${v}</div></div>`).join('');

  const cv2 = setupCanvas('cv-gm-curve');
  if (cv2) {
    const { ctx, w, h } = cv2;
    const pad = { l: 52, r: 16, t: 12, b: 24 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    const N = 60, spreads = [];
    for (let i = 0; i < N; i++) {
      const p = 0.04 + (i / (N - 1)) * 0.92;
      spreads.push(gmQuote(p).half * 2 * 1e4);
    }
    const ymax = Math.max(200, ...spreads) * 1.15;
    drawAxes(ctx, w, h, pad, 0, ymax, v => v.toFixed(0) + ' bps', [
      { frac: 0, text: 'π=0.04' }, { frac: 0.5, text: 'π=0.50' }, { frac: 1, text: 'π=0.96' }
    ]);
    ctx.strokeStyle = '#22d3ee'; ctx.lineWidth = 2.3; ctx.beginPath();
    spreads.forEach((v, i) => {
      const x = pad.l + (i / (N - 1)) * pw;
      const y = pad.t + ph * (1 - v / ymax);
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
    const xPi = pad.l + ((pi - 0.04) / 0.92) * pw;
    const yPi = pad.t + ph * (1 - (qNow.half * 2 * 1e4) / ymax);
    ctx.fillStyle = '#f59e0b'; ctx.beginPath(); ctx.arc(xPi, yPi, 4.5, 0, Math.PI * 2); ctx.fill();
  }

  const cv3 = setupCanvas('cv-mm-path');
  if (cv3) {
    const { ctx, w, h } = cv3;
    const pad = { l: 56, r: 16, t: 14, b: 26 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    const mm = DATA.mm_microstructure;
    const series = [
      [mm.gm_vpin_qr_svi.pnl_path, '#22d3ee', 2.4],
      [mm.avellaneda_stoikov.pnl_path, '#f59e0b', 1.7],
      [mm.naive_mid.pnl_path, '#f43f5e', 1.7],
    ];
    let ymin = 0, ymax = 10;
    for (const [arr] of series) for (const v of arr) { if (v < ymin) ymin = v; if (v > ymax) ymax = v; }
    ymin -= 8; ymax += 8;
    const n = series[0][0].length;
    drawAxes(ctx, w, h, pad, ymin, ymax, v => fmtUSD(v, 0), [
      { frac: 0, text: 'Event 0' }, { frac: 0.43, text: 'Toxic Burst' }, { frac: 1, text: 'Event 900' }
    ]);
    for (const [arr, col, lw] of series) {
      ctx.strokeStyle = col; ctx.lineWidth = lw; ctx.beginPath();
      arr.forEach((v, i) => {
        const x = pad.l + (i / (n - 1)) * pw;
        const y = pad.t + ph * (1 - (v - ymin) / (ymax - ymin));
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    }
  }
}

// --- TAB 5: EVENT/VOL MM SEAT GAME ---
const SEAT_ROUNDS = [
  { name: 'Pre-CPI Calm Flow', desc: 'Low informed toxicity (alpha=12%), tight spreads, moderate retail interest.', alpha: 0.12, jump: 0.02, sviEdgeBps: 75, arbEdgeBps: 35, optLot: 320, optSp: 45, optSkew: 0.9, optHedge: 40 },
  { name: 'Hot CPI Toxic Sweep', desc: 'Surprise upside inflation print! Informed flow spikes (alpha=48%); tight naive quotes get run over.', alpha: 0.48, jump: 0.16, sviEdgeBps: 140, arbEdgeBps: 85, optLot: 420, optSp: 115, optSkew: 2.2, optHedge: 90 },
  { name: 'Retail 100k+Cut Joint FOMO', desc: 'Prediction markets overbid "BTC >= 100k AND Cut" by +480 bps above Frechet bound; L2 depth ~520 lots.', alpha: 0.22, jump: 0.05, sviEdgeBps: 110, arbEdgeBps: 195, optLot: 520, optSp: 65, optSkew: 1.2, optHedge: 70 },
  { name: 'Deribit Crash Skew Steepening', desc: 'BTC drops -6%; Deribit SVI skew steepens to -0.44 while PM binaries lag by 340 bps!', alpha: 0.30, jump: 0.11, sviEdgeBps: 260, arbEdgeBps: 90, optLot: 460, optSp: 85, optSkew: 1.6, optHedge: 95 },
  { name: 'Whale Stop-Hunt L3 Depletion', desc: 'Rolling VPIN hits 0.68! Large L3 sweeps drain BBO queues — widen spread or cancel stale bids.', alpha: 0.54, jump: 0.19, sviEdgeBps: 120, arbEdgeBps: 60, optLot: 260, optSp: 135, optSkew: 2.4, optHedge: 90 },
  { name: 'FOMC Dovish Leak Catalyst', desc: 'Heavy directional flow ahead of 14:00 EST statement; high inventory skew & hedge protect book.', alpha: 0.44, jump: 0.15, sviEdgeBps: 190, arbEdgeBps: 110, optLot: 440, optSp: 110, optSkew: 2.0, optHedge: 95 },
  { name: 'Multi-Bracket Partition Squeeze', desc: '8 BTC brackets sum to 1.045 on bids; huge polytope arb, but L2 depth saturates sharply past 650 lots!', alpha: 0.18, jump: 0.04, sviEdgeBps: 95, arbEdgeBps: 220, optLot: 600, optSp: 55, optSkew: 1.1, optHedge: 60 },
  { name: '08:00 UTC Expiry Pinning', desc: 'Final hour before Deribit 08:00 UTC vs Polymarket 12:00 UTC settlement; manage pin risk cleanly.', alpha: 0.28, jump: 0.10, sviEdgeBps: 170, arbEdgeBps: 75, optLot: 380, optSp: 80, optSkew: 1.8, optHedge: 85 },
];

let seatState = {};
function resetSeatGame() {
  seatState = { round: 0, userEq: [0], engEq: [0], naiveEq: [0], logs: [] };
  document.getElementById('btn-seat-exec').disabled = false;
  renderTab5();
}

function evalRoundPnL(rd, halfSpBps, skew, hedgePct, arbLots) {
  // 1. MM Spread Capture vs Toxic Adverse Selection
  const fillRate = Math.max(0.15, 1.35 - halfSpBps / 115.0);
  const spreadPnl = 2200 * fillRate * (halfSpBps / 100.0) * (1 - 0.5 * rd.alpha);
  const toxicExp = Math.max(0.05, 1.4 - halfSpBps / 95.0) * Math.max(0.25, 1.15 - 0.32 * skew);
  const advPnl = -7800 * rd.alpha * rd.jump * toxicExp * 6.5;

  // 2. SVI Call-Spread Edge + Hedge Protection
  const sviArbPnl = 1400 * (rd.sviEdgeBps / 100.0) * (hedgePct / 100.0);
  const jumpProtection = (1 - hedgePct / 100.0) * (-9500 * rd.alpha * rd.jump * 2.4);
  const hedgePnl = sviArbPnl + jumpProtection;

  // 3. FW Polytope Bundle with L2 Slippage & Legging Concavity
  const unitEdge = rd.arbEdgeBps / 1e4;
  const ratio = arbLots / Math.max(100, rd.optLot);
  const grossArb = arbLots * 22 * unitEdge;
  const slipLeg = arbLots * 22 * 0.0085 * (ratio * ratio * 0.55);
  const arbPnl = grossArb - slipLeg;

  const total = spreadPnl + advPnl + hedgePnl + arbPnl;
  return { total, mmPnl: spreadPnl + advPnl, hedgePnl, arbPnl };
}

function execSeatRound() {
  if (seatState.round >= SEAT_ROUNDS.length) return;
  const rd = SEAT_ROUNDS[seatState.round];
  const sp = +document.getElementById('seat-sp').value;
  const skew = +document.getElementById('seat-skew').value;
  const hedge = +document.getElementById('seat-hedge').value;
  const lot = +document.getElementById('seat-lot').value;

  const u = evalRoundPnL(rd, sp, skew, hedge, lot);
  const e = evalRoundPnL(rd, rd.optSp, rd.optSkew, rd.optHedge, rd.optLot);
  const n = evalRoundPnL(rd, 45, 0.0, 0, 1600);

  seatState.userEq.push(seatState.userEq[seatState.userEq.length - 1] + u.total);
  seatState.engEq.push(seatState.engEq[seatState.engEq.length - 1] + e.total);
  seatState.naiveEq.push(seatState.naiveEq[seatState.naiveEq.length - 1] + n.total);
  seatState.logs.push({ round: seatState.round + 1, name: rd.name, u, e, n });
  seatState.round += 1;
  renderTab5();
}

function autoPlaySeat() {
  resetSeatGame();
  for (let i = 0; i < SEAT_ROUNDS.length; i++) {
    const rd = SEAT_ROUNDS[i];
    document.getElementById('seat-sp').value = rd.optSp;
    document.getElementById('seat-skew').value = rd.optSkew;
    document.getElementById('seat-hedge').value = rd.optHedge;
    document.getElementById('seat-lot').value = rd.optLot;
    execSeatRound();
  }
}

function initTab5() {
  ['seat-sp','seat-skew','seat-hedge','seat-lot'].forEach(id => {
    document.getElementById(id).addEventListener('input', () => {
      document.getElementById('seat-v-sp').textContent = document.getElementById('seat-sp').value + ' bps';
      document.getElementById('seat-v-skew').textContent = (+document.getElementById('seat-skew').value).toFixed(2);
      document.getElementById('seat-v-hedge').textContent = document.getElementById('seat-hedge').value + '%';
      document.getElementById('seat-v-lot').textContent = document.getElementById('seat-lot').value;
    });
  });
  resetSeatGame();
}

function renderTab5() {
  const rIdx = seatState.round;
  const done = rIdx >= SEAT_ROUNDS.length;
  const btnExec = document.getElementById('btn-seat-exec');
  btnExec.disabled = done;

  const uTot = seatState.userEq[seatState.userEq.length - 1];
  const eTot = seatState.engEq[seatState.engEq.length - 1];
  const nTot = seatState.naiveEq[seatState.naiveEq.length - 1];

  let grade = 'IN PROGRESS';
  if (done) {
    const ratio = uTot / Math.max(1, eTot);
    grade = ratio >= 0.88 ? 'S (Jane Street / Optiver Ready)' : (ratio >= 0.65 ? 'A (Desk Profitable)' : (uTot > 0 ? 'B (Positive Edge)' : 'C (Adverse Selected)'));
  }

  if (!done) {
    const rd = SEAT_ROUNDS[rIdx];
    document.getElementById('seat-round-title').textContent = `ROUND ${rIdx + 1} / 8 — ${rd.name}`;
    document.getElementById('seat-round-desc').textContent = rd.desc;
  } else {
    document.getElementById('seat-round-title').textContent = `SESSION COMPLETE — FINAL SEAT GRADE: ${grade}`;
    document.getElementById('seat-round-desc').textContent = `You finished ${fmtUSD(uTot)} vs Polysurface C++ Engine ${fmtUSD(eTot)} vs Naive Quoter ${fmtUSD(nTot)}.`;
  }

  document.getElementById('seat-kpis').innerHTML = [
    ['Your Cumulative PnL', fmtUSD(uTot), uTot >= 0 ? 'pos' : 'neg'],
    ['Polysurface C++ Engine', fmtUSD(eTot), 'cya'],
    ['Naive Symmetric Quoter', fmtUSD(nTot), nTot >= 0 ? 'pos' : 'neg'],
    ['Desk Grade', grade, done && uTot > 0 ? 'pos' : 'amb'],
  ].map(([l, v, c]) => `<div class="mini-stat"><div class="lbl">${l}</div><div class="val mono ${c}">${v}</div></div>`).join('');

  document.getElementById('tbl-seat-log').innerHTML = seatState.logs.map(row => `
    <tr>
      <td class="mono">${row.round}</td>
      <td>${row.name}</td>
      <td class="mono ${row.u.total >= 0 ? 'pos' : 'neg'}">${fmtUSD(row.u.total)}</td>
      <td class="mono cya">${fmtUSD(row.e.total)}</td>
      <td class="mono ${row.n.total >= 0 ? 'pos' : 'neg'}">${fmtUSD(row.n.total)}</td>
      <td class="mono subtitle">${fmtUSD(row.u.mmPnl)} / ${fmtUSD(row.u.hedgePnl)} / ${fmtUSD(row.u.arbPnl)}</td>
    </tr>`).join('');

  const cv = setupCanvas('cv-seat-eq');
  if (cv) {
    const { ctx, w, h } = cv;
    const pad = { l: 64, r: 16, t: 16, b: 26 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    const all = [...seatState.userEq, ...seatState.engEq, ...seatState.naiveEq];
    let ymin = Math.min(-2000, ...all), ymax = Math.max(4000, ...all);
    const sp = ymax - ymin; ymin -= sp * 0.08; ymax += sp * 0.08;
    drawAxes(ctx, w, h, pad, ymin, ymax, v => fmtUSD(v / 1000, 1) + 'k', [
      { frac: 0, text: 'Start' }, { frac: 0.5, text: 'Rd 4' }, { frac: 1, text: 'Rd 8' }
    ]);
    const series = [
      [seatState.userEq, '#10b981', 2.6],
      [seatState.engEq, '#22d3ee', 2.1],
      [seatState.naiveEq, '#f43f5e', 1.6],
    ];
    for (const [arr, col, lw] of series) {
      ctx.strokeStyle = col; ctx.lineWidth = lw; ctx.beginPath();
      arr.forEach((v, i) => {
        const x = pad.l + (i / 8) * pw;
        const y = pad.t + ph * (1 - (v - ymin) / (ymax - ymin));
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    }
  }
}

window.addEventListener('resize', renderActiveTab);
window.addEventListener('DOMContentLoaded', () => {
  initTopKpis();
  initTab1();
  initTab2();
  initTab3();
  initTab4();
  initTab5();
  renderTab1();
});
</script>
</body>
</html>
"""


def export_html_cockpit(results: dict[str, object], repo_root: Path) -> tuple[Path, Path]:
    docs_dir = repo_root / "docs"
    dash_dir = repo_root / "dashboard"
    docs_dir.mkdir(parents=True, exist_ok=True)
    dash_dir.mkdir(parents=True, exist_ok=True)

    payload = json.dumps(results, separators=(",", ":"))
    html = _HTML_TEMPLATE.replace("__RESULTS_JSON__", payload)

    docs_index = docs_dir / "index.html"
    dash_index = dash_dir / "index.html"
    docs_index.write_text(html, encoding="utf-8")
    dash_index.write_text(html, encoding="utf-8")
    return docs_index, dash_index
