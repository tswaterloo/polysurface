import sys, numpy as np
sys.path.insert(0, 'src')
from nodex.network import build_ercot_24bus
from nodex.market_simulator import simulate_market_history
from nodex.strategies.ftr_portfolio import run_ftr_walkforward
from nodex.strategies.dart_virtuals import run_dart_walkforward
g=build_ercot_24bus(); h=simulate_market_history(g,180,20261117)
f=run_ftr_walkforward(g,h,60)
final={p['src_bus'] for p in f.path_summary if abs(p['final_mw'])>0.5}|{p['sink_bus'] for p in f.path_summary if abs(p['final_mw'])>0.5}
print('final-auction (day 150) FTR buses used for ALL days:', sorted(final))
rep=run_dart_walkforward(g,h,60,active_ftr_buses=final); print('as repo: %.0f'%rep.daily_pnl.sum())
stitched=np.zeros(120)
for m in f.monthly_records:
    w=m['struct_weights_mw']; buses=set()
    for p,wi in zip(g.ftr_paths,w):
        if abs(wi)>0.5: buses|={p['src'],p['sink']}
    r=run_dart_walkforward(g,h,60,active_ftr_buses=buses)
    a,b=m['auction_day']-60,m['end_day']-60; stitched[a:b]=r.daily_pnl[a:b]
    print(' auction day',m['auction_day'],'buses',sorted(buses))
print('causal per-auction FTR buses: %.0f'%stitched.sum())
