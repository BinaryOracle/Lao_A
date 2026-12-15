"""Create the two summary files used by the offline model. Do not stitch breadth across universes."""
from market import base,temp,calendar
import pandas as pd
import numpy as np
import json,csv
import warnings
warnings.filterwarnings("ignore",category=RuntimeWarning)
def panel(a):
    daily=a.r.unstack().sort_index()
    def count(b):return b.sum(axis=1)
    prior=daily.shift()
    complete=prior.notna()&daily.notna()
    positive=(prior>=5)&complete
    negative=(prior<=-5)&complete
    r=daily.where(complete)
    intraday=a.intra.unstack().reindex_like(r).where(complete)
    draw=a.dd.unstack().reindex_like(r).where(complete)
    five=np.expm1(np.log1p(daily/100).rolling(5).sum())*100
    fields=dict(n=r.count(1),up=count(r>0),dn=count(r<0),w=count(r>=5),l=count(r<=-5),
        mid=r.median(1),medOpen=intraday.median(1),redOpen=count(intraday>0),intraLoss=count(intraday<=-5),give=count(draw<=-5),
        strong=count(positive),more=count(positive&(r>0)),reverse=count(positive&(r<=-5)),double=count(positive&(r>=5)),
        earn=r.where(positive).mean(1),follow=intraday.where(positive).mean(1),followW=count(positive&(intraday>0)),followL=count(positive&(intraday<=-5)),
        weak=count(negative),sink=count(negative&(r<0)),sink5=count(negative&(r<=-5)),bounce=count(negative&(r>0)),weakR=r.where(negative).mean(1),weakOpen=intraday.where(negative).mean(1),
        trend=100*count(five>0)/five.count(1),all5=five.count(1))
    z=pd.DataFrame(fields)
    z['share']=100*z.up/z.n
    z['profit']=100*z.w/z.n
    z['hurt']=100*z.l/z.n
    z['repeat']=100*z.more/z.strong.replace(0,np.nan)
    z['fail']=100*z.reverse/z.strong.replace(0,np.nan)
    z['bleed']=100*z.sink/z.weak.replace(0,np.nan)
    return z[z.n>0].round(4)
def compact(a,which):
    df=panel(a)
    df.to_csv(base/(which+'.csv'),index_label='day')
    print(which,df.shape,df.n.min(),df.n.max(),df.index[-1])
    print(df.iloc[-6:][['n','share','w','l','strong','more','reverse','earn','follow','weak','sink','weakR']])
    last=a.loc[sorted(set(a.index.get_level_values(0)))[-7:]]
    last.reset_index().to_csv(base/(which+'-tail.csv.gz'),index=False)
def corrections(a):
    # Use exchange-reference daily returns where the old unadjusted series diverges.
    daily=a.r.unstack()
    with (base/'corrections.csv').open('w',encoding='utf8',newline='') as f:
        log=csv.writer(f);log.writerow(['day','code','original','reference'])
        for s in json.loads((base/'data.json').read_text())['names']:
            if s not in daily:continue
            original=json.loads((base/'cache'/(s+'.json')).read_text())
            for day,price,value,vol in original[2]:
                if day not in daily.index or day>='2026-11-21':continue
                ref=daily.loc[day,s]
                if pd.notna(ref) and abs(ref-value)>.05:log.writerow([day,s,value,ref])
if __name__=='__main__':
    for label in ['long','wide']:
        df=pd.read_parquet(temp/(label+'.parquet'))
        compact(df,label)
        if label=='long':corrections(df)
