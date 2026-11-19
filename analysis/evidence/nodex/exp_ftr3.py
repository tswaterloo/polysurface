import sys, json, numpy as np
sys.path.insert(0, 'src')
from nodex.network import build_ercot_24bus
from nodex.market_simulator import simulate_market_history
from nodex.backtest import compute_pnl_metrics
g=build_ercot_24bus(); h=simulate_market_history(g,180,20261117)
d=json.load(open('artifacts/latest_results.json'))
src=np.array([p['src'] for p in g.ftr_paths]); snk=np.array([p['sink'] for p in g.ftr_paths])
def bt(wfun):
    daily=np.zeros(120)
    for m in d['ftr']['monthly_records']:
        a=np.array(m['auction_prices']); w=wfun(m)
        for day in range(m['auction_day'],m['end_day']):
            h0=day*24; rt=h.rt_lmp[h0:h0+24][:,snk]-h.rt_lmp[h0:h0+24][:,src]
            daily[day-60]=((rt-a)@w).sum()-24*0.25*np.abs(w).sum()
    return compute_pnl_metrics(daily)
for name,f in [('equal long 15MW all 8 paths',lambda m: np.full(8,15.0)),
               ('long 40MW on 3 Houston-import paths with highest auction price',lambda m: np.where(np.isin(np.arange(8),np.argsort(m['auction_prices'])[-3:]),40.0,0.0))]:
    r=bt(f); print(name, '-> total %.2fM Sharpe %s skew %s'%(r['total_pnl']/1e6,r['sharpe'],r['skewness']))
