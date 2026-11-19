import sys, time, numpy as np
sys.path.insert(0, 'src')
from scipy.optimize import linprog
from nodex.network import build_ercot_24bus
from nodex.sced_solver import solve_sced_highs, solve_sced_fast
from nodex.native import compute_post_outage_ptdf, solve_sced_batch_native
g = build_ercot_24bus()
dem = g.base_demand*1.22
# 1) pipeline's measurement
t=time.perf_counter(); 
for _ in range(100): solve_sced_highs(g, dem, g.gen_cap, g.gen_cost, outage_line=33)
t_pipe=(time.perf_counter()-t)/100
# 2) linprog only (prebuilt matrices)
N=g.n_buses; G=g.n_gens; K=G+N
P=compute_post_outage_ptdf(N,g.from_bus,g.to_bus,g.susceptance,g.fmax,33)
bus_of=np.concatenate([g.gen_bus,np.arange(N)]); M=np.zeros((N,K)); M[bus_of,np.arange(K)]=1; PM=P@M; pd=P@dem
A=np.vstack([PM,-PM]); b=np.concatenate([g.fmax+pd,g.fmax-pd]); c=np.concatenate([g.gen_cost,5000+1e-6*np.arange(N)])
bnds=[(0,u) for u in np.concatenate([g.gen_cap,dem])]
t=time.perf_counter()
for _ in range(100): r=linprog(c,A_ub=A,b_ub=b,A_eq=np.ones((1,K)),b_eq=[dem.sum()],bounds=bnds,method='highs')
t_lp=(time.perf_counter()-t)/100
# 3) highspy direct, if available
t_hs=None
try:
    import highspy
    h=highspy.Highs(); h.setOptionValue('output_flag',False)
    from scipy.sparse import csc_matrix
    Afull=np.vstack([np.ones((1,K)),A]); lo=np.concatenate([[dem.sum()],-np.inf*np.ones(len(b))]); hi=np.concatenate([[dem.sum()],b])
    lp=highspy.HighsLp(); lp.num_col_=K; lp.num_row_=Afull.shape[0]; lp.col_cost_=c; lp.col_lower_=np.zeros(K); lp.col_upper_=np.concatenate([g.gen_cap,dem])
    lp.row_lower_=lo; lp.row_upper_=hi; Ac=csc_matrix(Afull); lp.a_matrix_.format_=highspy.MatrixFormat.kColwise; lp.a_matrix_.start_=Ac.indptr; lp.a_matrix_.index_=Ac.indices; lp.a_matrix_.value_=Ac.data
    t=time.perf_counter()
    for _ in range(200): h.passModel(lp); h.run()
    t_hs=(time.perf_counter()-t)/200
except Exception as e: print('highspy not used:', type(e).__name__, e)
# 4) C++ on the SAME problem, batch of 20000 identical rows (one ctypes call)
B=20000
_,l1,_,_=solve_sced_batch_native(P,g.fmax,33,np.tile(dem,(1,1)),g.gen_bus,g.gen_cap[None,:],g.gen_cost[None,:])
t=time.perf_counter(); solve_sced_batch_native(P,g.fmax,33,np.tile(dem,(B,1)),g.gen_bus,np.tile(g.gen_cap,(B,1)),np.tile(g.gen_cost,(B,1))); t_cpp=(time.perf_counter()-t)/B
r=solve_sced_fast(g,dem,g.gen_cap,g.gen_cost,33)
# 5) per-call ctypes C++ (rebuilds topology each call, as strategies do)
t=time.perf_counter()
for _ in range(2000): solve_sced_fast(g,dem,g.gen_cap,g.gen_cost,33)
t_ct=(time.perf_counter()-t)/2000
print(f'pipeline HiGHS (as measured by repo): {t_pipe*1e6:.0f} us')
print(f'scipy linprog only, prebuilt arrays : {t_lp*1e6:.0f} us')
if t_hs: print(f'highspy passModel+run (warm object) : {t_hs*1e6:.0f} us')
print(f'C++ same problem (batch, no ctypes) : {t_cpp*1e6:.2f} us  cuts={r.num_cuts} pivots={r.num_pivots}')
print(f'C++ via ctypes solve_sced_fast       : {t_ct*1e6:.1f} us')
print('ratios: pipe/cpp %.0fx, linprog/cpp %.0fx'%(t_pipe/t_cpp, t_lp/t_cpp) + (', highspy/cpp %.0fx'%(t_hs/t_cpp) if t_hs else ''))
