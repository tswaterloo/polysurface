import json,sys,datetime as dt
B=json.load(open(sys.argv[1],encoding='utf-8'))
print('fetched',B['fetched_at_unix'],B['fetched_at_utc'])
d=B['deribit']
print('index',d['index'])
ob=d['options_book_summary']
print('ob keys',list(ob.keys())[:10], 'n',len(ob.get('result',[])))
r=ob['result']
print('sample',json.dumps(r[0])[:600])
cts=[x.get('creation_timestamp') for x in r if x.get('creation_timestamp')]
print('creation ts range',min(cts),max(cts), dt.datetime.utcfromtimestamp(min(cts)/1000), dt.datetime.utcfromtimestamp(max(cts)/1000))
print('usIn/usOut', ob.get('usIn'), ob.get('usOut'), ob.get('usDiff'))
print('index usIn', d['index'].get('usIn'))
up=set(round(x.get('underlying_price',0)) for x in r)
print('n distinct underlying', len(up))
exps=sorted(set(x['instrument_name'].split('-')[1] for x in r))
print('expiries',exps)
p=d['btc_perp_hourly']; res=p.get('result',{})
print('perp keys',list(res.keys()), len(res.get('ticks',[])))
t=res['ticks']; print('perp first/last', dt.datetime.utcfromtimestamp(t[0]/1000), dt.datetime.utcfromtimestamp(t[-1]/1000), 'last close',res['close'][-1], 'status',res.get('status'))
print('hvol', str(d['historical_volatility'])[:200])
k=B['kalshi']; print('kalshi base',k['base_url'],k['query_status'])
print('events',[e['event_ticker'] for e in k['events']])
print('n orderbooks',len(k['orderbooks']), list(k['orderbooks'])[:5])
pm=B['polymarket']; print('pm books',len(pm['orderbooks']),'hist',len(pm['prices_history']))
print([m['question'] for m in pm['top_crypto_macro_markets']][:25])
