from regimes import classify, sector_states
"""As-of state classification. Future returns are never used for today's annotation."""
from pathlib import Path
import json, math, csv
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parent
def load_raw(f):
    return json.loads((ROOT/f).read_text(encoding='utf8'))
def rounding(obj):
    if isinstance(obj,(float,np.floating)):return round(float(obj),3) if np.isfinite(obj) else None
    if isinstance(obj,np.integer):return int(obj)
    if isinstance(obj,np.bool_):return bool(obj)
    if isinstance(obj,(list,tuple,np.ndarray)):return [rounding(v) for v in obj]
    if isinstance(obj,dict):return {k:rounding(v) for k,v in obj.items()}
    return obj
def ranks(values):
    a=np.asarray(values,dtype=float)
    out=np.full_like(a,np.nan)
    for i in range(20,len(a)):
        h=a[max(i-240,0):i]
        wt=np.exp2(-np.arange(len(h)-1,-1,-1)/60)[:,None]
        valid=np.isfinite(h)
        denom=(valid*wt).sum(0)
        out[i]=np.divide((((h<a[i])+0.5*(h==a[i]))*wt).sum(0),denom,out=np.full(a.shape[1],.5),where=denom>0)*100
        out[i,~np.isfinite(a[i])]=50
    return out
def market_states(panel):
    p=panel.copy()
    # Two separate tails. If fewer than ten names were in a cohort, its percentile is set to neutral.
    p['giveRate']=100*p.give/p.n
    p['fall']=100*p.dn/p.n
    a=p[['share','profit','repeat','follow','trend','fall','hurt','fail','bleed','giveRate']].copy()
    a.loc[p.strong<10,['repeat','follow','fail']]=np.nan
    a.loc[p.weak<10,'bleed']=np.nan
    rr=ranks(a.values)
    p['gain']=rr[:,:5]@np.array([.25,.25,.20,.15,.15])
    p['pain']=rr[:,5:]@np.array([.20,.30,.20,.15,.15])
    p['spot']=50+(p.gain-p.pain)*.5
    p['cycle']=p.spot.ewm(alpha=.6,adjust=False).mean()
    p['change']=p.cycle.diff()
    p['day']=p.index
    p['percs']=list(rr)
    moments=[]
    for i,m in enumerate(p.to_dict('records')):
        classify(moments,m,i)
        moments.append(m)
    return {r['day']:r for r in moments}
def annotate(d):
    long=pd.read_csv(ROOT/'long.csv',index_col=0)
    wide=pd.read_csv(ROOT/'wide.csv',index_col=0)
    seq=market_states(long)
    days=[r[0] for r in d['days']]
    assert all(x in seq for x in days) and days[-1] in wide.index
    d['market']=[seq[x] for x in days]
    d['recent']=wide.to_dict('index')
    d['cycle']={k:sector_states(d,k) for k in d['themes']}
    d['endFull']=len(days)-1-int(d['partial'])
    from signals import enrich
    d['version']='3.0'
    if (ROOT/'noon.json').exists():
        noon=load_raw('noon.json')
        if noon['day']==days[-1] and noon['tm']<d['tm']:d['noon']=noon
    enrich(d)
    d['coverage']=[int(long.loc[days,'n'].min()),int(long.loc[days,'n'].max())]
    return rounding(d)
if __name__=='__main__':
    out=annotate(load_raw('data.json'))
    (ROOT/'radar.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')
    print('样本',out['coverage'],len(out['market']))
    for r in out['market'][-17:]:print(r['day'],r['phase'],r['node'],round(r['cycle']),round(r['gain']),round(r['pain']),round(r['share']),r['earn'])
    for title,s in out['cycle'].items():
        print(title,' '.join(r['day'][5:]+' '+r['node'] for r in s[-9:] if r['node']),s[-1]['phase'])
