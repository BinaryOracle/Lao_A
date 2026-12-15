"""Matched group checks and diagnostic decompositions. No order instructions."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from lab_stats import load_data,periods,groups,boot,one,ROOT,rounding,conditions
def pair_check(x,typ,cal,strict=False):
    a=x[x.day.isin(cal)&x.gross.notna()&(x.height>=1)].copy()
    a['large']=(a.gross<=-5)*100.
    a['wins']=(a.gross>0)*100.
    a['hit']=a.boardAgain*100.
    a['bucket']=pd.cut(a.opGap,[-100,-3,0,3,7,100],right=False,labels=False)
    a['amtBucket']=pd.cut(a.amt,[0,3,10,30,1e9],right=False,labels=False)
    ab={'二板和首板':(a.height==2,a.height==1),'高标和首板':(a.height>=3,a.height==1),'大高开和小高开':(a.opGap>=7,(a.opGap>=0)&(a.opGap<3))}
    m,n=ab[typ]
    a['heightBin']=a.height.clip(upper=3)
    keys=['day','board']+(['heightBin'] if '高开' in typ else ['bucket'])
    if strict:keys+=['amtBucket']
    cols=['gross','large','wins','hit','intr']
    x1=a[m].groupby(keys)[cols].mean();x2=a[n].groupby(keys)[cols].mean()
    z=x1.join(x2,how='inner',lsuffix='L',rsuffix='R')
    w=z.groupby(level=0).mean()
    out=dict(n=len(w),cells=len(z),test=int(m.sum()),matched=int(a[m].set_index(keys).index.isin(z.index).sum()))
    for f in cols:
        t=w[f+'L']-w[f+'R']
        out[f]=dict(first=w[f+'L'].mean(),other=w[f+'R'].mean(),delta=t.mean(),interval=boot(t,cal))
    return out
def parts(x):
    b=x[x.buyable&x.gross.notna()]
    p=b[b.delay>0]
    x0=b[b.delay==0]
    now=b.intr>0
    neg=b.gross<0
    return dict(total=len(b),winner=int(now.sum()),flip=int((now&neg).sum()),nextPos=int((~neg).sum()),
        aboveClose=int((b.intr>=5).sum()),turnRisk=int(((b.intr>=5)&neg).sum()),stuck=len(p),easy=len(x0),
        stuckAvg=p.gross.mean(),normalAvg=x0.gross.mean(),allAvg=b.gross.mean(),sumMove=b.intr.mean(),
        tailN=int((p.gross<=-10).sum()),extremeN=int((b.gross<=-10).sum()),markedPct=100*(b.intr>=0).mean(),
        stuckPct=100*len(p)/max(1,len(b)),stillMissing=int((x.buyable&x.gross.isna()).sum()))
def market_checks(d,e,cal):
    # A positive next-day change after a trough can reflect mechanical mean reversion.
    r={}
    z=d.loc[cal]
    for k in ['情绪冰点','情绪退潮','情绪分歧','高位大亏集中','弱股连续跌停','高标断层','封板稳定','高位弱低位强','指数红接力亏']:
        chosen=conditions(d)[k].reindex(cal)
        idx=chosen[chosen].index
        a=e[e.day.isin(idx)&(e.height>0)&e.buyable&e.gross.notna()]
        means=a.groupby('day').agg(gross=('gross','mean'),intra=('intr','mean'),mark=('mark','mean'),base=('base','mean'))
        means['delta']=d.mood.shift(-1)-d.mood
        means['share']=d.share.shift(-1)
        means['dayRet']=d.mid.shift(-1)
        means['priorDay']=d.priorDay.shift(-1)
        means['firstDelta']=d.firstIntra.shift(-1)
        r[k]=dict(n=len(means),moodUp=int((means.delta>0).sum()),broadUp=int((means.share>50).sum()),
            moneyUp=int((means.gross>0).sum()),both=int(((means.gross>0)&(means.delta>0)).sum()),
            disagreement=int(((means.gross<=0)&(means.delta>0)).sum()),mean=means.mean().to_dict(),
            interval=boot(means.gross,cal),examples=means.sort_values('delta',ascending=False).reset_index().to_dict('records')[:4])
    return r
def calc(e,d):
    ys=periods(sorted(e.day.unique()))
    g=groups(e)
    o={}
    for y,cal in ys.items():
        mask=e.day.isin(cal)
        data=dict(pairs={},paths={},market=market_checks(d,e,cal))
        for name in ['二板和首板','高标和首板','大高开和小高开']:
            data['pairs'][name]=[pair_check(e,name,cal,False),pair_check(e,name,cal,True)]
        for k in ['首板','二板','三板及以上','市场最高板','一字涨停','全部涨停','容量趋势','昨日触板未封','连板中断','断一日再板','跌停','昨板开七以上','昨板开零至三']:
            data['paths'][k]=parts(e[mask&g[k]])
        o[y]=data
    return o
def casebook(e,d,b):
    names=b['names'].copy()
    for f in sorted((ROOT.parent/'panels').glob('*.json.gz'))[:1]:
        import gzip
        names.update({k:v[0] for k,v in json.loads(gzip.decompress(f.read_bytes())).items()})
    book={}
    x=e[(e.day>='2025-01-01')&e.buyable&e.gross.notna()].copy()
    for k,t in [('次晨开盘跌停后延迟',x.blocked&(x.height>=3)),('当日浮盈变隔夜亏损',(x.intr>=3)&(x.gross<0)&(x.height>=2)),('高位成功晋级',(x.height>=3)&x.boardAgain&(x.gross>5)),('断板后低开修复',(x.prev>=2)&(x.height==0)&(x.opGap<0)&(x.gross>5)),('断板后继续走弱',(x.prev>=2)&(x.height==0)&(x.gross<=-5)),('高开七点后大亏',(x.opGap>=7)&(x.height>0)&(x.gross<=-5)),('高开七点后晋级',(x.opGap>=7)&(x.height>0)&(x.gross>=5)&x.boardAgain)]:
        y=x[t].sort_values(['day','amt'],ascending=[False,False]).drop_duplicates('day')
        u=pd.concat([y[y.day.str.startswith(p)].head(4) for p in ['2026','2025']]).copy()
        u['name']=u.code.map(names).fillna(u.code)
        book[k]=u[['day','name','code','height','prev','dayR','entryDay','opGap','intr','mark','blocked','exitDay','delay','gross','boardAgain','entryOpen','entryClose']].to_dict('records')
    return book
if __name__=='__main__':
    e,d,b=load_data()
    out=rounding(dict(results=calc(e,d),cases=casebook(e,d,b)))
    (ROOT/'robust.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':'),allow_nan=False))
    for y in ['2025','2026','下半年']:
        a=out['results'][y]
        print(y)
        for k,v in a['pairs'].items():print(k,[(z['matched'],z['n'],z['large']['delta'],z['large']['interval'],z['gross']['delta'],z['hit']['delta']) for z in v])
        print(a['paths']['三板及以上'])
        for k in ['情绪冰点','情绪退潮','高位大亏集中','指数红接力亏']:
            x=a['market'][k]
            print(k, x['n'],x['moodUp'],x['moneyUp'],x['disagreement'],x['mean']['intra'],x['mean']['gross'])
    for k,r in out['cases'].items():print(k, r[0] if r else '-')
