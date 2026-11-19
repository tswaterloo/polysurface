import sys, json, numpy as np
sys.path.insert(0, 'work/src')
import polysurface.svi_surface as S
from scipy.optimize import minimize as _min
MAXIT=int(sys.argv[1]); info={}
def spy(f,x0,**k):
    k['options']=dict(k.get('options',{})); k['options']['maxiter']=MAXIT; k['options']['maxfun']=10**7
    r=_min(f,x0,**k); info['r']=r; return r
S.minimize=spy
from polysurface import live_market_study as L
L.calibrate_svi_surface=S.calibrate_svi_surface
res=L.analyze_real_live_bundle(L.Path('../polysurface/artifacts/real_live_bundle.json'))
r=info['r']; print('maxiter',MAXIT,'success',r.success,'nit',r.nit,'fun %.4f'%r.fun, r.message)
for s in res['deribit']['calibrated_slices']: print(' ',s['expiry_code'],'rmse %.1f bps'%s['rmse_iv_bps'],'rho %.3f'%s['rho'],'min_g %.4f'%s['min_durrleman_g'])
h=res['phantom_arb_autopsy']['headline_contract']
print('headline naive %.4f bl %.4f net %.1f bps naive_net %.1f'%(h['naive_cal_bl_fair'],h['bl_fair'],h['net_edge_bps'],h['naive_net_edge_bps']))
b=res['polymarket_barrier_surface']; print('barrier lambda %.3f loocv %.1f flat %.1f wing %.1f'%(b['lambda_slv'],b['loocv_rmse_bps'],b['flat_rmse_bps'],b['wing_rmse_bps']))
print('signals', [(m['ticker'][-9:], round(m['net_edge_bps'],1), m['signal']) for m in res['cross_venue_btc_matches'] if m['signal']!='FAIR_IN_BAND'])
