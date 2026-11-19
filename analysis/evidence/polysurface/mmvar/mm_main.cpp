#include "polysurface/lob.hpp"
#include <cstdio>
#include <vector>
#include <algorithm>
using namespace polysurface;
int main(){
  // pipeline params (run_pipeline.py lines 166-180)
  auto run=[&](int mode, uint64_t seed, int outcome, double edge, int hedge_thr){ return simulate_mm_session(mode,900,seed,0.52,outcome,0.38,0.90,edge,0.0062,0.0014,0.40,160,hedge_thr,12.0,nullptr); };
  for(int mode=0;mode<3;++mode){ auto r=run(mode,202699,1,0.032,70); std::printf("headline seed mode %d: pnl %+.2f hedge_pnl %+.2f maxinv %.0f cancels %d\n",mode,r.total_pnl,r.hedge_pnl,r.max_abs_inventory,r.toxic_cancels);}
  { auto r=run(2,202699,1,0.032,1000000); std::printf("headline seed GM with hedge disabled: pnl %+.2f\n",r.total_pnl);}
  { auto r=run(2,202699,1,0.0,70); std::printf("headline seed GM with svi_signal_edge=0: pnl %+.2f\n",r.total_pnl);}
  // seed sweep, outcome random 50/50, edge sign matching outcome as pipeline/test do
  std::vector<double> d; int gm_win=0; double s_gm=0,s_as=0;
  for(int s=0;s<400;++s){ int oc=s&1; double e= oc?0.032:-0.032; auto g=run(2,1000+s,oc,e,70), a=run(1,1000+s,oc,e,70); s_gm+=g.total_pnl; s_as+=a.total_pnl; d.push_back(g.total_pnl-a.total_pnl); gm_win+= g.total_pnl>a.total_pnl; }
  std::sort(d.begin(),d.end());
  std::printf("400 seeds (edge sign = true outcome): mean GM %+.2f  mean AS %+.2f  GM>AS in %d/400  diff p5 %+.2f p50 %+.2f p95 %+.2f\n",s_gm/400,s_as/400,gm_win,d[20],d[200],d[380]);
  d.clear(); gm_win=0; s_gm=s_as=0;
  for(int s=0;s<400;++s){ int oc=s&1; auto g=run(2,1000+s,oc,0.0,70), a=run(1,1000+s,oc,0.0,70); s_gm+=g.total_pnl; s_as+=a.total_pnl; gm_win+= g.total_pnl>a.total_pnl; }
  std::printf("400 seeds, NO external signal (edge=0): mean GM %+.2f  mean AS %+.2f  GM>AS in %d/400\n",s_gm/400,s_as/400,gm_win);
}
