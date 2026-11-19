import sys, json, numpy as np
sys.path.insert(0, 'work/src')
from polysurface import live_market_study as L
res=L.analyze_real_live_bundle(L.Path('../polysurface/artifacts/real_live_bundle.json'))
h=res['phantom_arb_autopsy']['headline_contract']
print('headline', h['ticker'], 'naive %.4f bl %.4f net %.2f bps naive_net %.1f'%(h['naive_cal_bl_fair'],h['bl_fair'],h['net_edge_bps'],h['naive_net_edge_bps']), 'cs', round(h['exec_cs_bid'],4), round(h['exec_cs_ask'],4))
for s in res['deribit']['calibrated_slices']: print(s['expiry_code'],'rmse %.1f'%s['rmse_iv_bps'],'rho %.3f'%s['rho'])
b=res['polymarket_barrier_surface']; print('lambda %.4f loocv %.1f flat %.1f wing %.1f slv %.1f'%(b['lambda_slv'],b['loocv_rmse_bps'],b['flat_rmse_bps'],b['wing_rmse_bps'],b['slv_rmse_bps']))
print('signals', [(m['ticker'][-9:], round(m['net_edge_bps'],1), m['signal']) for m in res['cross_venue_btc_matches'] if m['signal']!='FAIR_IN_BAND'])
json.dump(res, open('live_analysis_local.json','w'), default=str)
