import sys, numpy as np
from pathlib import Path
sys.path.insert(0, 'src')
from nodex import iso_connector as ic
da=ic.parse_nyiso_lbmp_csv(Path('../nyiso_dl/out/da.csv')); rt=ic.parse_nyiso_lbmp_csv(Path('../nyiso_dl/out/rt.csv'))
p=rt['N.Y.C.']['lbmp']; pda=da['N.Y.C.']['lbmp']; n=len(p)//24
def run(signal):
    e=50.0; eta=0.92; days=[]
    for d in range(7,n):
        h0=d*24; ql=np.percentile(p[:h0],25); qh=np.percentile(p[:h0],75); s=0
        for hr in range(24):
            h=h0+hr; x=signal(h)
            if x<=ql: c=min(50,(95-e)/eta); e+=eta*c; s-=c*(p[h]+2.5)
            elif x>=qh: q=min(50,eta*(e-5)); e-=q/eta; s+=q*(p[h]-2.5)
        days.append(s)
    a=np.array(days); return a.sum(), a.mean()/a.std(ddof=1)*np.sqrt(252), 100*np.mean(a>0)
print('repo rule (decide on same-hour realized RT avg): total %.0f Sharpe %.2f win%% %.0f'%run(lambda h:p[h]))
print('decide on previous-hour RT                     : total %.0f Sharpe %.2f win%% %.0f'%run(lambda h:p[h-1]))
print('decide on same-hour DA price (known day ahead) : total %.0f Sharpe %.2f win%% %.0f'%run(lambda h:pda[h]))
