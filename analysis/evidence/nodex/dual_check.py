import sys, numpy as np
sys.path.insert(0, 'src')
from nodex.network import build_ercot_24bus, GEN_TYPE_GAS, GEN_TYPE_WIND, GEN_TYPE_SOLAR
from nodex.sced_solver import solve_sced_highs, solve_sced_fast
g = build_ercot_24bus()
rng = np.random.default_rng(5)
nb = [k for k in range(g.n_lines) if not g.is_bridge[k]]
print('bridges:', int(g.is_bridge.sum()))
stats = dict(n=0, cpp_fail=0, highs_fail=0, obj_bad=0, lmp_bad=0, lmp_bad_fd_ok=0, cuts=[], maxdl=0.0)
bad_examples=[]
for trial in range(1500):
    ls = rng.uniform(0.5, 1.9)
    dem = g.base_demand*ls*rng.uniform(0.8,1.2,size=g.n_buses)
    cap = g.gen_cap.copy()
    cap[g.gen_type==GEN_TYPE_WIND]*=rng.uniform(0,1); cap[g.gen_type==GEN_TYPE_SOLAR]*=rng.uniform(0,1)
    cap[rng.random(g.n_gens)<0.1]=0
    cost=g.gen_cost.copy(); cost[g.gen_type==GEN_TYPE_GAS]*=rng.uniform(0.6,2.4)
    if trial%3==0: cost=np.round(cost)  # ties -> degeneracy, no perturbation
    out = -1 if trial%2==0 else int(rng.choice(nb))
    stats['n']+=1
    try: ref = solve_sced_highs(g, dem, cap, cost, outage_line=out)
    except Exception as e: stats['highs_fail']+=1; continue
    try: c = solve_sced_fast(g, dem, cap, cost, outage_line=out)
    except Exception as e:
        stats['cpp_fail']+=1; bad_examples.append(('cppfail',trial,ls,out,str(e))); continue
    stats['cuts'].append(c.num_cuts)
    if abs(ref.total_cost-c.total_cost) > 1e-5*max(1,abs(ref.total_cost)): stats['obj_bad']+=1; bad_examples.append(('obj',trial,ref.total_cost,c.total_cost))
    dl = np.max(np.abs(ref.lmp-c.lmp)); stats['maxdl']=max(stats['maxdl'],dl)
    if dl>1e-4:
        stats['lmp_bad']+=1
        # finite-difference check of the C++ LMP at the worst bus (one-sided both ways)
        b=int(np.argmax(np.abs(ref.lmp-c.lmp))); eps=1e-3
        dp=dem.copy(); dp[b]+=eps; dm=dem.copy(); dm[b]-=eps
        up=(solve_sced_highs(g,dp,cap,cost,out).total_cost-ref.total_cost)/eps
        dn=(ref.total_cost-solve_sced_highs(g,dm,cap,cost,out).total_cost)/eps
        lo,hi=min(up,dn)-1e-3,max(up,dn)+1e-3
        ok = lo<=c.lmp[b]<=hi
        stats['lmp_bad_fd_ok']+=ok
        if len(bad_examples)<12: bad_examples.append(('lmp',trial,'bus',b,'cpp',round(c.lmp[b],4),'highs',round(ref.lmp[b],4),'fd[dn,up]',round(dn,4),round(up,4),'cuts',c.num_cuts,'shed',round(float(c.load_shed.sum()),2)))
cuts=np.array(stats.pop('cuts'))
print(stats); print('cuts distribution', np.bincount(cuts)[:20], 'max', cuts.max())
for e in bad_examples[:12]: print(e)
