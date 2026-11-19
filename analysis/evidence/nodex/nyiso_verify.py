import sys, zipfile, json
from pathlib import Path
sys.path.insert(0, 'src')
from nodex import iso_connector as ic
dl=Path('../nyiso_dl')
def merged(prefix):
    texts=[]
    for z in sorted(dl.glob(f'*{prefix}*.zip')):
        with zipfile.ZipFile(z) as zf:
            for n in sorted(zf.namelist()):
                if n.endswith('.csv'): texts.append(zf.read(n).decode('utf-8','replace'))
    lines=[]
    for i,t in enumerate(texts):
        ls=[l for l in t.splitlines() if l.strip()]
        lines += ls if i==0 else ls[1:]
    print(prefix, 'daily files', len(texts), 'header:', lines[0][:120])
    return ic.parse_nyiso_csv_text('\n'.join(lines))
da=merged('damlbmp'); rt=merged('realtime')
print('zones in file:', sorted(da.keys()))
out=Path('../nyiso_dl/out'); out.mkdir(exist_ok=True)
ic._write_canonical_hourly_csv(da,out/'da.csv'); ic._write_canonical_hourly_csv(rt,out/'rt.csv')
s=ic.analyze_nyiso_pair(out/'da.csv',out/'rt.csv','verify','20260701..20260831')
a=json.load(open('artifacts/latest_results.json'))  # scratch copy regenerated -> use original
a=json.load(open('../../nodex/artifacts/latest_results.json'))['nyiso']
mine={'n_intervals':s.n_intervals,'west_to_nyc_da_spread':s.west_to_nyc_da_spread,'west_to_nyc_rt_spread':s.west_to_nyc_rt_spread,'nyc_dart_mean':s.nyc_dart_mean,'nyc_bess_net_pnl':s.nyc_bess_net_pnl,'nyc_bess_sharpe':s.nyc_bess_sharpe,'west_nyc_dart_pnl':s.west_nyc_dart_pnl}
for k,v in mine.items(): print(k,'refetched',v,'| repo artifact',a[k])
for z in s.zones:
    az=[x for x in a['zones'] if x['zone']==z['zone']][0]
    print(z['zone'], 'da_mean', z['da_mean_lbmp'], az['da_mean_lbmp'], 'rt_cong', z['rt_mean_cong'], az['rt_mean_cong'])
