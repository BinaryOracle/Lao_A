"""Independent checks for chronological inputs, future-free state and packaged data."""
from cycle import load_raw,ROOT,sector_states,market_states,rounding
from relay import matching
from signals import mark,signal
import pandas as pd
import json
d=load_raw('radar.json')
a=load_raw('data.json')
days=[r[0] for r in d['days']]
assert all(m['day']==day for m,day in zip(d['market'],days))
assert len(d['market'])==len(days)
long=pd.read_csv(ROOT/'long.csv',index_col=0)
for j in [0,139,285,454,len(days)-2]:
    m=rounding(market_states(long.loc[:days[j]])[days[j]])
    assert m==d['market'][j]
    c={**a,'days':a['days'][:j+1],'ts':{k:s[:j+1] for k,s in a['ts'].items()},'rets':{k:s[:j+26] for k,s in a['rets'].items()},'cycle':{}}
    for name in a['themes']:
        seq=sector_states(c,name)
        c['cycle'][name]=seq
        r=seq[-1]
        r['category']=mark(c,name,j)
        assert rounding(r)==d['cycle'][name][j]
for x in d['handoffs']:
    if x['outcome']:assert x['outcome']['end']==x['i']+2<=d['endFull']
for row in list(d['recent'].values())+d['market']:
    assert row['up']+row['dn']<=row['n']
    assert row['more']+row['reverse']<=row['strong'] and row['sink']>=row['sink5']
b=d['extra']['board']
assert len(set(p['s'] for p in b['pool']))==len(b['pool'])
assert sum(p['h']>1 for p in b['pool'])==b['groups']['昨日涨停']['sealed']
assert d['days'][-1][0]==b['day'] and all(x[1][:8]==b['day'].replace('-','') for x in d['extra']['quotes'].values())
print('Chronology, groups and states OK',len(days),'model', (matching(d) or {}).get('model'))
