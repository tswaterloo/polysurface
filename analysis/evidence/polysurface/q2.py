import json,sys
R=json.load(open(sys.argv[1],encoding='utf-8'))
b=R['benchmarks']; print(json.dumps(b['lob'],indent=0)); 
fw=b['frank_wolfe']; print({k:v for k,v in fw.items() if 'history' not in k}); print('svi',b['svi_200_us'],b['svi_ns_per_strike'])
print('fw away hist len',len(fw['fw_away_gap_history']),'std hist len',len(fw['fw_std_gap_history']))
mm=R['mm_microstructure']
for k,v in mm.items(): print(k,{kk:(round(vv,3) if isinstance(vv,float) else vv) for kk,vv in v.items() if kk!='pnl_path'})
m=R['walkforward_backtest']['metrics']
for k,v in m.items(): print(k, {kk:round(vv,2) for kk,vv in v.items() if kk in('total_pnl','sharpe','sortino','max_drawdown','win_rate')})
g=R['desk_risk_greeks']; print(g['book_description'], g['forward_ref'], g['expiry_days']); print(g['greeks'])
for s in g['stress_scenarios']: print(s['name'], round(s['unhedged_pnl']), round(s['hedged_pnl']), round(s['var_reduction_pct'],1))
pp=g['pin_gamma_profile']; print([(round(p['moneyness_pct'],1), round(p['pin_gamma_usd_per_1k2'])) for p in pp])
L=R['live_market_validation']; print(L.keys())
