import sys, types, numpy as np
sys.path.insert(0, 'src')
from nodex.network import build_ercot_24bus
from nodex.market_simulator import simulate_market_history
from nodex.backtest import compute_pnl_metrics
src=open('src/nodex/strategies/ftr_portfolio.py').read()
def variant(haircut, settle):
    s=src.replace("auc_prices = 0.88 *", f"auc_prices = {haircut} *")
    if settle=='DA': s=s.replace("realized_spread = hist.rt_lmp[h0:h1, path_sink] - hist.rt_lmp[h0:h1, path_src]","realized_spread = hist.da_lmp[h0:h1, path_sink] - hist.da_lmp[h0:h1, path_src]")
    m=types.ModuleType('ftrv'); sys.modules['ftrv']=m; exec(compile(s,'ftrv','exec'),m.__dict__); return m
g=build_ercot_24bus()
for seed in [20261117, 1, 5]:
    h=simulate_market_history(g,180,seed)
    for hc in [0.88, 1.0]:
        for st in ['RT','DA']:
            r=variant(hc,st).run_ftr_walkforward(g,h,60)
            ms=compute_pnl_metrics(r.structural_daily_pnl); mn=compute_pnl_metrics(r.naive_daily_pnl)
            print(f'seed {seed} auction={hc}*trailingDA settle={st}: struct {ms["total_pnl"]/1e6:.2f}M Sh {ms["sharpe"]} skew {ms["skewness"]} | naive {mn["total_pnl"]/1e3:.1f}k', flush=True)
