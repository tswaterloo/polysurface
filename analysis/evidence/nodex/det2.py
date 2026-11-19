import sys, numpy as np, threading
sys.path.insert(0, 'src')
from nodex.network import build_ercot_24bus
from nodex.native import price_ftr_mc_native
g = build_ercot_24bus()
def run(nt, seed=20261117, n=4000):
    p,_ = price_ftr_mc_native(g.n_buses,g.from_bus,g.to_bus,g.susceptance,g.fmax,g.base_demand,g.gen_bus,g.gen_cap,g.gen_cost,g.gen_type,g.gen_for,g.line_outage_prob,np.eye(4),1.1,0.5,0.7,1.0,2.5,5000.0,np.array([0,9,21],np.int32),np.array([15,15,15],np.int32),n,seed,n_threads=nt)
    return p
b=run(2); c=run(3); d=run(24)
print('2v3',np.abs(b-c).max(),'2v24',np.abs(b-d).max())
# single-thread run from a fresh Python thread
out={}
t=threading.Thread(target=lambda: out.__setitem__('a', run(1))); t.start(); t.join()
print('1(in py worker thread) v 2', np.abs(out['a']-b).max())
print('1(main) v 2', np.abs(run(1)-b).max())
