import sys, numpy as np, json
sys.path.insert(0, 'src')
from nodex.native import solve_bess_bellman_native
from nodex.strategies.bess_tolling import AS_DEPLOY_FRAC, E_MIN,E_MAX,P_MAX,ETA_C,ETA_D
rt=np.zeros((24,4)); asp=np.zeros((24,4))
for t in range(24):
    r=1+0.6*np.exp(-0.5*((t-17)/2.5)**2); rt[t]=[-15,30*r,85*r,450*r]; asp[t]=[8,14*r,38*r,140*r]
tr=np.zeros((24,4,4))
for t in range(24): tr[t]=np.full((4,4),0.12); np.fill_diagonal(tr[t],0.64)
vt,sp,op,orr,_=solve_bess_bellman_native(rt,asp,AS_DEPLOY_FRAC,tr,181,81,5,E_MIN,E_MAX,P_MAX,ETA_C,ETA_D,2.5,1.25,42.0,1.0)
print('test-config sp[23,0,-1] =',round(sp[23,0,-1],2),' min sp', round(sp.min(),2))
d=json.load(open('../../nodex/artifacts/latest_results.json'))
print('artifact (backtest) shadow surface min', np.min(d['bess']['shadow_surface']))
# metrics fallbacks
m=d['metrics']
for k in ['bess_bellman_gross','bess_heuristic','bess_oracle']:
    print(k,'sortino',m[k]['sortino'],'sharpe*1.4=',round(m[k]['sharpe']*1.4,3),'calmar',m[k]['calmar'],'PF',m[k]['profit_factor'])
# hedge: book delta and hedge sizing
g=d['greeks']; print('gas delta $/hr per $/MMBtu', g['gas_delta_per_mmbtu'], 'reported hedge MMBtu/hr', g['optimal_hh_hedge_mmbtu_hr'])
