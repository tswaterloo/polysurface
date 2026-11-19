import json,sys
R=json.load(open(sys.argv[1],encoding='utf-8'))
L=R['live_market_validation']
b=L['polymarket_barrier_surface']; print({k:v for k,v in b.items() if k not in('barriers',)})
for r in b['barriers']: print(r['short_label'],r['question'][:55],'T=%.1fd'%r['expiry_days'],'bid/ask',r['pm_bid'],r['pm_ask'],'ref',r['deribit_ref_slice'],'atm %.3f wing %.3f'%(r['atm_iv'],r['svi_wing_iv']),'europut %.4f ratio %.2f'%(r['euro_put_bl'],r['bowie_carr_ratio']),'flat_cont %.4f flat_bgk %.4f wing_bgk %.4f slv %.4f'%(r['ot_flat_cont'],r['ot_flat_bgk'],r['ot_wing_bgk'],r['ot_slv_pred']))
print(json.dumps(L['kalshi_bracket_overround']))
print(json.dumps(L['l2_microstructure']))
kp=L['kalshi_btc_polytope']; print({k:v for k,v in kp.items() if k!='legs'})
pf=L['polymarket_fed_polytope']; print({k:v for k,v in pf.items() if k!='legs'}); print(pf['legs'])
t=L['hourly_tape_study']; print({k:v for k,v in t.items() if k!='series_breakdown'}); 
for s in t['series_breakdown']: print(s)
print(len(L['cross_venue_btc_matches']))
for m in L['cross_venue_btc_matches'][:24]: print(m['ticker'],m['kind'],round(m['expiry_days'],2),m['venue_bid'],m['venue_ask'],'bl %.4f naive %.4f net %.1f naive %.1f'%(m['bl_fair'],m['naive_cal_bl_fair'],m['net_edge_bps'],m['naive_net_edge_bps']),m['signal'])
