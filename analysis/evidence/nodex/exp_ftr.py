import sys, json, numpy as np
sys.path.insert(0, 'src')
from nodex.network import build_ercot_24bus
from nodex.market_simulator import simulate_market_history
from nodex.strategies.ftr_portfolio import run_ftr_walkforward
g=build_ercot_24bus(); h=simulate_market_history(g,180,20261117)
oos=60*24
for b in [0,9,10,14,15,16]:
    print('bus',b,'mean DA %.2f RT %.2f  DA-RT %.2f'%(h.da_lmp[oos:,b].mean(),h.rt_lmp[oos:,b].mean(),(h.da_lmp[oos:,b]-h.rt_lmp[oos:,b]).mean()))
print('RT hours with line outage: %.1f%%'%(100*np.mean(h.rt_outage_line[oos:]>=0)), ' gen forced-out share mean %.3f'%h.gen_forced_out[oos:].mean())
print('DA caps include forced outages?', bool((h.da_gen_cap[h.gen_forced_out]==0).all()))
f=run_ftr_walkforward(g,h,60)
src=np.array([p['src'] for p in g.ftr_paths]); snk=np.array([p['sink'] for p in g.ftr_paths])
tot_rt=0; tot_da=0; tot_da_naive=0
for m in f.monthly_records:
    w=np.array(m['struct_weights_mw']); wn=np.array(m['naive_weights_mw']); a=np.array(m['auction_prices'])
    h0,h1=m['auction_day']*24,m['end_day']*24
    da=h.da_lmp[h0:h1][:,snk]-h.da_lmp[h0:h1][:,src]; rt=h.rt_lmp[h0:h1][:,snk]-h.rt_lmp[h0:h1][:,src]
    fee=(h1-h0)*0.25*np.abs(w).sum()
    tot_rt+=((rt-a)@w).sum()-fee; tot_da+=((da-a)@w).sum()-fee
    tot_da_naive+=((da-a)@wn).sum()-(h1-h0)*0.25*np.abs(wn).sum()
print('FTR struct settled on RT (repo): %.0f   settled on DA (real FTR/CRR settlement): %.0f ; naive on DA: %.0f'%(tot_rt,tot_da,tot_da_naive))
