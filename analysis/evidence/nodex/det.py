import sys, numpy as np
sys.path.insert(0, 'src')
from nodex.network import build_ercot_24bus
from nodex.native import price_ftr_mc_native
g = build_ercot_24bus()
def run(nt, seed=20261117, n=4000):
    p,_ = price_ftr_mc_native(g.n_buses,g.from_bus,g.to_bus,g.susceptance,g.fmax,g.base_demand,g.gen_bus,g.gen_cap,g.gen_cost,g.gen_type,g.gen_for,g.line_outage_prob,np.eye(4),1.1,0.5,0.7,1.0,2.5,5000.0,np.array([0,9,21],np.int32),np.array([15,15,15],np.int32),n,seed,n_threads=nt)
    return p
a=run(1); b=run(1); c=run(8); d=run(8); e=run(2)
print('1v1',np.abs(a-b).max(),'8v8',np.abs(c-d).max(),'1v8',np.abs(a-c).max(),'1v2',np.abs(a-e).max())
diff=np.abs(a-c).max(axis=1); idx=np.nonzero(diff)[0]; print('n scen differing', len(idx), idx[:10])
