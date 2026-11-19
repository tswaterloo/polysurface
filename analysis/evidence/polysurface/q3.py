import json,sys
R=json.load(open(sys.argv[1],encoding='utf-8'))
L=R['live_market_validation']
dc=L['diurnal_variance_clock']; print({k:v for k,v in dc.items() if k not in('hourly_ann_vols',)})
for s in L['deribit']['calibrated_slices']: print(s['expiry_code'],round(s['expiry_days'],3),round(s['forward']),s['num_strikes'],'atm',round(s['atm_iv'],4),'rho',round(s['rho'],3),'ming',round(s['min_durrleman_g'],5),'rmse',round(s['rmse_iv_bps'],1),'a',round(s['a'],5),'b',round(s['b'],4),'m',round(s['m'],4),'sig',round(s['sigma'],4))
pa=L['phantom_arb_autopsy']; print(json.dumps(pa,indent=0)[:3000])
