import sys, json, math, numpy as np
sys.path.insert(0, 'work/src')
from polysurface import live_market_study as L
B=json.load(open('../polysurface/artifacts/real_live_bundle.json',encoding='utf-8'))
fu=int(B['fetched_at_unix'])
dc=L.compute_empirical_diurnal_variance_clock(B); hw=dc['hourly_weights']
der=L.parse_and_calibrate_live_deribit(B); fits=der['fits']; meta=der['calibrated_slices']
from datetime import datetime
tgt=datetime.fromisoformat('2026-11-18T22:00:00+00:00').timestamp()
for name,w in [('diurnal',hw),('flat-clock',[1.0]*24)]:
    r=L._interp_svi_digital_v2(fits,meta,fu,tgt,64500.0,w)
    print(name,'w_cal %.4f w_theta %.4f naive_prob_interp %.4f param_interp %.4f'%(r['w_cal'],r['w_theta'],r['naive_cal_bl_prob'],r['var_time_bl_prob']))
# Kalshi fee at realistic size
for c in (1,10,100,1000):
    f=L.kalshi_taker_fee_usd(c,0.62)/c
    print('contracts',c,'fee/contract %.4f'%f,'net edge (bl=0.6396, ask 0.62) %.1f bps'%((0.6396487794855295-0.62-f)*1e4))
# diurnal clock robustness: per-hour sample count and share of the single largest squared return
perp=B['deribit']['btc_perp_hourly']['result']; ts=np.array(perp['ticks'])//1000; px=np.array(perp['close'],float)
r=np.diff(np.log(px)); hrs=np.array([datetime.utcfromtimestamp(int(t)).hour for t in ts[1:]])
for h in (2,14,15,10,19):
    v=r[hrs==h]**2; print('hour',h,'n',len(v),'weight %.2f'%(v.mean()/np.mean([ (r[hrs==k]**2).mean() for k in range(24)])),'largest single sq-ret share %.0f%%'%(100*v.max()/v.sum()), 'weight w/o top-1 %.2f'%(np.sort(v)[:-1].mean()/np.mean([ (r[hrs==k]**2).mean() for k in range(24)])))
# bootstrap: how often is hour 15 the peak / CI of weight
rng=np.random.default_rng(0); days=len(r)//24; peaks=[]; w15=[]
R=r[:days*24].reshape(days,24) if False else None
idx_by_h={h:np.where(hrs==h)[0] for h in range(24)}
for b in range(2000):
    m=np.array([np.mean(r[rng.choice(idx_by_h[h],len(idx_by_h[h]))]**2) for h in range(24)]); m/=m.mean(); peaks.append(int(np.argmax(m))); w15.append(m[15])
print('bootstrap P(peak hour==15) %.2f ; hour-15 weight 90%% CI [%.2f, %.2f]'%(np.mean(np.array(peaks)==15), np.percentile(w15,5), np.percentile(w15,95)))
print('last candle tick', datetime.utcfromtimestamp(int(ts[-1])), 'fetched', B['fetched_at_utc'])
