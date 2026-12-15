"""Prepare daily return panels from annual research files and recent public market files.
Only the derived aggregates and minimal rolling state are distributed."""
from pathlib import Path
import json, gzip
import numpy as np
import pandas as pd
from market import base,temp,calendar,dest
def daily(day):
    p=dest(day)
    if p.is_file():
        df=pd.read_csv(p,dtype={'symbol':str})
        assert set(df.trade_date.astype(str))=={day.replace('-','')}
        df=df[(df.vol>0)&(df.pre_close>0)&(df.open>0)&(df.close>0)&(~df.symbol.str.startswith(('200','900')))].copy()
        df.index=df.symbol.str[:6]
        df['r']=np.round((df.close/df.pre_close-1)*100,2)
        df['intra']=np.round((df.close/df.open-1)*100,4)
        df['dd']=np.round((df.close/df.high-1)*100,4)
    else:
        x=json.loads((temp/(day+'-live.json')).read_text())
        df=pd.DataFrame.from_dict(x,orient='index',columns=['name','time','pct','close','pre','open','high','low'])
        assert df.time.str[:8].eq(day.replace('-','')).all()
        df=df[(df.open>0)&(df.pre>0)&(df.close>0)].copy()
        df['r']=df.pct.round(2)
        df['intra']=np.round((df.close/df.open-1)*100,4)
        df['dd']=np.round((df.close/df.high-1)*100,4)
    assert not df.index.duplicated().any()
    return df[['r','intra','dd']]
def annual():
    import pyarrow.parquet as pq
    frames=[];pool=None
    for year in [2024,2025,2026]:
        f=temp/(str(year)+'.parquet')
        df=pq.read_table(f,columns=['date','code','close','preclose','open','high','tradestatus','volume','raw_valid']).to_pandas()
        if pool is None:pool=sorted(set(df.code))
        assert set(pool)==set(df.code)
        df=df[(df.raw_valid)&(df.tradestatus=='1')&(df.volume>0)&(df.preclose>0)&(df.open>0)&(df.high>0)&(df.close>0)].copy()
        df['r']=np.round(100*(df.close/df.preclose-1),2)
        df['intra']=np.round(100*(df.close/df.open-1),4)
        df['dd']=np.round(100*(df.close/df.high-1),4)
        df['date']=pd.to_datetime(df.date).dt.strftime('%Y-%m-%d')
        frames.append(df[['date','code','r','intra','dd']])
    a=pd.concat(frames).set_index(['date','code']).sort_index()
    assert a.index.is_unique
    return pool,a
def check(data):
    print('valid rows',len(data),data.groupby(level=0).size().describe().round().to_dict(), 'big moves',int((data.r.abs()>32).sum()))
    errors=[]; seen=0;mask=0
    # Compare official return field in independently cached theme records with calculated preclose returns.
    for s in json.loads((base/'data.json').read_text())['names']:
        if s not in data.index.levels[1]:continue
        q=json.loads((base/'cache'/(s+'.json')).read_text())
        d=pd.Series({r[0]:r[2] for r in q[2]})
        err=(d-data.xs(s,level=1).r).dropna().abs()
        seen+=len(err); mask+=int((err>.05).sum())
        if err.max()>.5:errors.append((s,err.idxmax(),round(err.max(),2)))
    print('cross-check',seen,'abs err > 0.05',mask,'examples',errors[:12])
def create():
    pool,h=annual()
    check(h)
    known=sorted(set(h.index.get_level_values(0)))
    overlap=[d for d in calendar if d in known and dest(d).is_file()]
    delta=[]
    for d in overlap:
        x=(h.loc[d].r-daily(d).r).dropna().abs()
        delta+=x.tolist()
    print('overlap',len(overlap),'comparisons',len(delta),'delta > .05',sum(x>.05 for x in delta))
    extra=[d for d in calendar if d>known[-1]]
    assert not set(d for d in calendar if d<=known[-1])-set(known)
    m=pd.concat({d:daily(d).reindex(pool).dropna() for d in extra},names=['date','code'])
    combined=pd.concat([h,m]).sort_index()
    print('panel',len(combined),len(pool),combined.groupby(level=0).size().tail())
    assert combined.groupby(level=0).size().min()>3100
    long=combined.loc[combined.index.get_level_values(0).isin(calendar)]
    long.to_parquet(temp/'long.parquet')
    # Keep recent wider panel consecutive, with no fake backfill for suspensions.
    recent=[]
    for d in reversed(calendar):
        if not dest(d).exists() and not (temp/(d+'-live.json')).exists():break
        recent.append(d)
    z=pd.concat({d:daily(d) for d in reversed(recent)},names=['date','code']).sort_index()
    z.to_parquet(temp/'wide.parquet')
    print('wide',len(z),len(recent),z.groupby(level=0).size().tail())
    (base/'universe.json').write_text(json.dumps(pool))
if __name__=='__main__':create()
