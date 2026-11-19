import sys, types, numpy as np
sys.path.insert(0, 'src')
from nodex.network import build_ercot_24bus
from nodex.market_simulator import simulate_market_history
s=open('src/nodex/strategies/dart_virtuals.py').read()
s=s.replace("if abs_edge >= 0.70 and bus in active_ftr_buses:\n                        ferc_blocked += 1","if abs_edge >= 1.10 and bus in active_ftr_buses:\n                        ferc_blocked += 1")
assert 'abs_edge >= 1.10' in s
m=types.ModuleType('dv'); sys.modules['dv']=m; exec(compile(s,'dv','exec'),m.__dict__)
g=build_ercot_24bus(); h=simulate_market_history(g,180,20261117)
r=m.run_dart_walkforward(g,h,60,active_ftr_buses={0,6,10,14,15,16})
print('signals blocked only because of the FTR hurdle (1.10<=|edge|<1.65 on FTR buses):', r.ferc_blocked_count, ' pnl', round(r.daily_pnl.sum()))
