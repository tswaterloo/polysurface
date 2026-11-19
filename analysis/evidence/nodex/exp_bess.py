import sys, numpy as np
sys.path.insert(0, 'src')
from nodex.network import build_ercot_24bus
from nodex.market_simulator import simulate_market_history
import nodex.strategies.bess_tolling as bt
from nodex.native import solve_bess_bellman_native
g=build_ercot_24bus(); h=simulate_market_history(g,180,20261117)
B=bt.BESS_BUS; soc=np.linspace(bt.E_MIN,bt.E_MAX,181)
res={}
for mode in ['realized','expected']:
    e=bt.E_INIT; daily=[]
    for d in range(60,180):
        if (d-60)%7==0:
            tr=d*24; rt_mat,as_mat,trans,thr=bt._calibrate_markov_model(h.rt_lmp[:tr,B],h.as_price[:tr],h.hours[:tr])
            term=float(np.median(h.rt_lmp[:tr,B]))
            vt,_,_,_,_=solve_bess_bellman_native(rt_mat,as_mat,bt.AS_DEPLOY_FRAC,trans,181,81,5,bt.E_MIN,bt.E_MAX,bt.P_MAX,bt.ETA_C,bt.ETA_D,bt.DEG_LIN,bt.DEG_QUAD,term,1.0)
        rt=h.rt_lmp[d*24:(d+1)*24,B]; asp=h.as_price[d*24:(d+1)*24]; da=h.da_lmp[d*24:(d+1)*24,B]
        regs=bt._classify_regimes(rt,*thr); beta=bt.AS_DEPLOY_FRAC[regs]
        prev=int(bt._classify_regimes(np.array([da[0]]),*thr)[0]); e0=e; cash=0
        for t in range(24):
            ev=trans[t,prev]@vt[t+1]
            if mode=='realized': p,a,bb=rt[t],asp[t],beta[t]
            else:
                pr=trans[t,prev]; p=pr@rt_mat[t]; a=pr@as_mat[t]; bb=pr@bt.AS_DEPLOY_FRAC
            pc,pd,ru=bt._clear_rtcb_offer_curve(e,float(p),float(a),float(bb),ev,soc)
            e,c,_,_=bt._step_physics(e,pc,pd,ru,float(rt[t]),float(asp[t]),float(beta[t])); cash+=c
            prev=int(regs[t])
        daily.append(cash+term*(e-e0))
    x=np.array(daily); res[mode]=x
    print(mode,'gross total %.0f  win%% %.1f  worst day %.0f  sharpe %.2f'%(x.sum(),100*np.mean(x>0),x.min(),x.mean()/x.std(ddof=1)*np.sqrt(252)))
print('net of repo toll 15951/day: realized %.0f, expected %.0f'%((res['realized']-15951.16).sum(),(res['expected']-15951.16).sum()))
