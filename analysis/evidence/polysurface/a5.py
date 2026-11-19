import json, math, numpy as np, sys
sys.path.insert(0,'work/src')
from polysurface import live_market_study as L
R=json.load(open('../polysurface/artifacts/latest_results.json',encoding='utf-8'))
bs=R['live_market_validation']['polymarket_barrier_surface']['barriers']; S=64912.18
def fit(fl,wi,y):
    d=wi-fl; return float(np.clip(np.dot(y-fl,d)/np.dot(d,d),0,1))
for label,bgk in (('with BGK',True),('without BGK (continuous)',False)):
    fl=np.array([(L._one_touch_down_bgk if bgk else L._one_touch_down_prob)(S,r['barrier'],r['expiry_days']/365,r['atm_iv']) for r in bs])
    wi=np.array([(L._one_touch_down_bgk if bgk else L._one_touch_down_prob)(S,r['barrier'],r['expiry_days']/365,r['svi_wing_iv']) for r in bs])
    y=np.array([r['pm_mid'] for r in bs]); lam=fit(fl,wi,y)
    loo=[]; preds=[]
    for i in range(len(y)):
        m=np.arange(len(y))!=i; li=fit(fl[m],wi[m],y[m]); p=(1-li)*fl[i]+li*wi[i]; preds.append(p); loo.append(p-y[i])
    print(label,'lambda %.4f in-sample rmse %.1f LOO rmse %.1f bps'%(lam, 1e4*np.sqrt(np.mean(((1-lam)*fl+lam*wi-y)**2)), 1e4*np.sqrt(np.mean(np.square(loo)))), 'LOO pred Dec45k %.4f (mid %.4f)'%(preds[-1],y[-1]))
    # half-spread benchmark: what does quoting the market mid of neighbours give? constant-ratio baseline: y_hat = c * euro_put
eu=np.array([r['euro_put_bl'] for r in bs]); y=np.array([r['pm_mid'] for r in bs])
loo=[]
for i in range(len(y)):
    m=np.arange(len(y))!=i; c=np.dot(y[m],eu[m])/np.dot(eu[m],eu[m]); loo.append(c*eu[i]-y[i])
print('1-param baseline  y = c * EuropeanPut_BL :  LOO rmse %.1f bps'%(1e4*np.sqrt(np.mean(np.square(loo)))))
print('reflection 2x baseline (y=2*EuroPut) rmse %.1f bps'%(1e4*np.sqrt(np.mean((2*eu-y)**2))))
print('BGK barrier shift at sigma=0.651, B=45000: %.1f USD'%(45000*(1-math.exp(-0.5826*0.651*math.sqrt(1/(365*1440))))))
print('half-spreads (bps):',[round((r['pm_ask']-r['pm_bid'])/2*1e4) for r in bs])
