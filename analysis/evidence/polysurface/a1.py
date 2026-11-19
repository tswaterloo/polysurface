import sys, json, numpy as np, time
sys.path.insert(0, 'work/src')
import polysurface.svi_surface as S
from scipy.optimize import minimize as _min
calls=[]
def spy(*a, **k):
    r=_min(*a, **k); calls.append(r); return r
S.minimize=spy
from polysurface import live_market_study as L
B=json.load(open('../polysurface/artifacts/real_live_bundle.json',encoding='utf-8'))
t0=time.time(); dc=L.parse_and_calibrate_live_deribit(B); print('calib secs %.1f'%(time.time()-t0))
r=calls[-1]; print('L-BFGS-B success',r.success,'nit',r.nit,'nfev',r.nfev,'msg',r.message,'fun',r.fun)
# per-slice independent unpenalized-ish refit (raw SVI, same weights) to see achievable RMSE
from polysurface.native import svi_evaluate_grid_native as ev
rows=[]
for c,(fit) in zip(dc['calibrated_slices'], dc['fits']):
    K=np.array(c['strikes']); iv=np.array(c['obs_ivs']); F=fit.forward; T=fit.T; k=np.log(K/F)
    def loss(p):
        a,b,rho,m,sig=p
        w=a+b*(rho*(k-m)+np.sqrt((k-m)**2+sig**2));
        if np.any(w<=0): return 1e3
        return float(np.mean((np.sqrt(w/T)-iv)**2))
    best=None
    for x0 in [[fit.a,fit.b,fit.rho,fit.m,fit.sigma],[0.5*iv.min()**2*T,0.05,-0.3,0,0.1],[0.5*iv.min()**2*T,0.1,0.0,0.0,0.05],[0.5*iv.min()**2*T,0.02,0.3,0.0,0.02]]:
        rr=_min(loss,x0,method='Nelder-Mead',options={'maxiter':20000,'xatol':1e-10,'fatol':1e-14})
        if best is None or rr.fun<best.fun: best=rr
    a,b,rho,m,sig=best.x
    g=ev(a,b,rho,m,sig,T,F,F*np.exp(np.linspace(-1.25,1.25,101)),1.0)['durrleman_g'].min()
    print(c['expiry_code'],'n=%d'%len(K),'repo rmse %.1f bps'%c['rmse_iv_bps'],'| free refit rmse %.1f bps'%(np.sqrt(best.fun)*1e4),'rho %.3f'%rho,'min g %.4f'%g)
    rows.append((c['expiry_code'],best.x.tolist()))
json.dump(rows,open('refits.json','w'))
