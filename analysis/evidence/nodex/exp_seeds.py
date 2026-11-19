import sys, numpy as np
sys.path.insert(0, 'src')
from nodex.network import build_ercot_24bus
from nodex.market_simulator import simulate_market_history
from nodex.backtest import run_full_desk_backtest
g=build_ercot_24bus()
print('seed | combined $M (Sharpe) | FTR struct $M (Sh) | FTR naive $k | DART $k (Sh) | BESS net $k (Sh) | BESS gross winrate | top-day share of combined')
for seed in [20261117, 1, 2, 3, 4, 5, 6, 7]:
    h=simulate_market_history(g,180,seed); b=run_full_desk_backtest(g,h,60); m=b.metrics
    c=b.combined_daily_pnl
    print(f"{seed} | {m['combined']['total_pnl']/1e6:.2f} ({m['combined']['sharpe']}) | {m['ftr_structural']['total_pnl']/1e6:.2f} ({m['ftr_structural']['sharpe']}) | {m['ftr_naive']['total_pnl']/1e3:.1f} | {m['dart_virtuals']['total_pnl']/1e3:.0f} ({m['dart_virtuals']['sharpe']}) | {m['bess_bellman_net']['total_pnl']/1e3:.0f} ({m['bess_bellman_net']['sharpe']}) | {m['bess_bellman_gross']['win_rate_pct']} | {100*c.max()/c.sum():.0f}%", flush=True)
