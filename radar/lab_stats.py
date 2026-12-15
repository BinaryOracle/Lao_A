"""Descriptive event tests. Calendar blocks preserve within-day and short-lag dependence."""
from pathlib import Path
import numpy as np, pandas as pd, json, hashlib, statistics
from cycle import rounding
ROOT=Path(__file__).resolve().parent
def load_data():
    e=pd.read_csv(ROOT/'samples.csv.gz',dtype={'code':str})
    d=pd.read_csv(ROOT/'daily_short.csv',index_col='day')
    b=json.loads((ROOT/'radar.json').read_text())
    ind=pd.Series({x[0]:x[10][0][1] for x in b['days']})
    d['sh']=ind
    m=pd.DataFrame(b['market']).set_index('day')
    d['phase']=m.phase
    d['mood']=m.cycle
    d['hot']=d.w/(d.w+d.fail)
    d['risk']=d.highLoss/d.highN.replace(0,np.nan)
    d['speed']=d.highHit/d.highN.replace(0,np.nan)
    d['heightDelta']=d.height.diff()
    d['match']=d.highN>=5
    d['amountRatio']=d.yuan/d.yuan.shift(1).rolling(5,min_periods=5).mean()
    d['breadth20']=d.up20/d.n20
    d['breadth10']=d.up10/d.n10
    return e,d,b
def groups(e):
    h=e.height
    return {
        '全部涨停':h>=1,'首板':h==1,'二板':h==2,'三板及以上':h>=3,'市场最高板':e.isTop,
        '一字涨停':e.isFlat,'非一字涨停':(h>0)&~e.isFlat,
        '首板缩量':(h==1)&(e.amountX<1),'首板常量':(h==1)&e.amountX.between(1,2,inclusive='left'),'首板放量':(h==1)&(e.amountX>=2),
        '昨日触板未封':e.broken,'连板中断':(h==0)&(e.prev>=2),'断板大跌':(h==0)&(e.prev>=2)&(e.dayR<=-5),
        '跌停':e.down,'高点回撤八点':e.draw<=-8,'断一日再板':e.rebound,'容量趋势':e.trend,
        '大额涨停':(h>=1)&(e['rank']<=100),'非大额涨停':(h>=1)&(e['rank']>100),
        '加速高标':(h>=3)&(e.amt<e.amt5),'放量高标':(h>=3)&(e.amt>=e.amt5),
        '二板及以上':h>=2,'全部触板':(h>0)|e.broken,'非一字首板':(h==1)&~e.isFlat,
        '昨板低开':(h>0)&(e.opGap<0),'昨板开零至三':(h>0)&e.opGap.between(0,3,inclusive='left'),
        '昨板开三至七':(h>0)&e.opGap.between(3,7,inclusive='left'),'昨板开七以上':(h>0)&(e.opGap>=7),
        '涨停开盘':(h>0)&e.openCap,'首板有旧板':(h==1)&e.rebound,
        '低量连板':(h>=2)&(e.amt<e.amt5),'增量连板':(h>=2)&(e.amt>=e.amt5)
    }
def conditions(d):
    return {'指数红接力亏':(d.sh>0)&(d.priorIntra<0),'指数红接力赚':(d.sh>0)&(d.priorIntra>0),
        '指数绿接力赚':(d.sh<0)&(d.priorIntra>0),'指数绿接力亏':(d.sh<0)&(d.priorIntra<0),
        '高位大亏集中':d.match&(d.risk>=.35),'高位大亏较少':d.match&(d.risk<.15),
        '空间下降':(d.heightDelta<0)&(d.height.shift()>=4),'空间提升':d.heightDelta>0,
        '高标断层':(d.topLost==d.topN)&(d.topN>0)&(d.height.shift()>=4),
        '高标跌停':d.topFloor>0,'弱股连续跌停':(d.yDown>=5)&(d.moreDown/d.yDown>=.4),
        '触板未封偏多':d.hot<=.6,'封板稳定':d.hot>=.8,
        '高位弱低位强':d.match&(d.midIntra<0)&(d.firstIntra>0),
        '普涨但接力亏':(d.share>55)&(d.priorIntra<0),'涨少接力好':(d.share<=40)&(d.priorIntra>0),
        '量增面窄':(d.amountRatio>=1.15)&(d.share<40),'量增面宽':(d.amountRatio>=1.15)&(d.share>60),
        '大额强于接力':(d.bigPrior-d.priorIntra>=1)&(d.priorIntra<0),'高位降温且断层':(d.topLost==d.topN)&(d.topN>0)&(d.height.shift()>=4)&(d.priorIntra<0),
        '情绪退潮':d.phase=='退潮','情绪分歧':d.phase=='分歧','情绪修复':d.phase=='修复','情绪升温':d.phase=='升温','情绪冰点':d.phase=='冰点','情绪高潮':d.phase=='高潮'}
def boot(ser,calendar,reps=1200):
    vals=ser.reindex(calendar).values
    if np.isfinite(vals).sum()<15:return [None,None]
    k=5;n=len(vals)
    rng=np.random.default_rng(20261215)
    starts=rng.integers(0,n,size=(reps,int(np.ceil(n/k))))
    idx=((starts[:,:,None]+np.arange(k)[None,None,:])%n).reshape(reps,-1)[:,:n]
    s=vals[idx]
    avg=np.nansum(s,axis=1)/np.maximum(np.isfinite(s).sum(axis=1),1)
    return [float(t) for t in np.quantile(avg,[.025,.975])]
def pct(a):return 100*a.mean() if len(a) else None
def one(a,cal,ci=False):
    obs=a[a.obs]
    b=a[a.buyable];v=b[b.gross.notna()]
    u=v.gross
    def rate(s):return 100*float(s.mean()) if len(s) else None
    daily=v.groupby('day').gross.mean()
    excess=(v.gross-v.base).groupby(v.day).mean()
    out=dict(n=len(a),dates=a.day.nunique(),seen=len(obs),nextBoard=int(obs.boardAgain.sum()),oneNext=int(obs.onePrice.sum()),openCap=int(obs.openCap.sum()),openFloor=int(obs.openFloor.sum()),
        cont=rate(obs.boardAgain),mark=obs.mark.mean(),open=obs.opGap.mean(),openP=rate(obs.opGap>0),
        ok=len(b),adv=int(b.boardAgain.sum()),accessible=rate(b.boardAgain),intra=b.intr.mean(),intraTail=rate(b.intr<=-5),intraWin=rate(b.intr>0),
        medIntr=b.intr.median(),pain=rate(b.mae<=-5),sale=len(v),nd=len(daily),missing=len(b)-len(v),sameGap=v.opGap.mean(),sameIntra=v.intr.mean(),sameMark=v.mark.mean(),fromBell=(u-v.intr).mean(),eligibleMark=b.mark.mean(),eligibleGap=b.opGap.mean(),N5=int((u<=-5).sum()),N10=int((u<=-10).sum()),N0=int((u>0).sum()),
        delayed=int((b.delay>0).sum()),blocked=int(b.blocked.sum()),noQuote=int(b.missing.sum()),suspend=int(b.firstPause.sum()),invalid=int(b.firstUnknown.sum()),unknownPath=int(b.unclassified.sum()),
        overnight=v.nextGap.mean(),gross=u.mean(),p50=u.median(),p10=u.quantile(.1),p90=u.quantile(.9),
        worst=u.min(),best=u.max(),positive=rate(u>0),netWin=rate(u>.2),loss=rate(u<=-5),dd=rate(u<=-10),
        dayAvg=daily.mean(),excess=excess.mean(),baseline=v.base.mean(),equalEvent=(u-v.base).mean(),
        fixedExit=(v.loc[v.delay==0,'gross']).mean(),markLow=b.gross.fillna(-30).mean(),below=rate(daily<0),
        robust=u.clip(lower=-15,upper=15).mean(),avgDelay=(b.loc[b.delay>0,'delay']).mean(),
        unfilledJump=rate(obs.openCap),sameDayHit=rate(b['drop']),onePriceShare=rate(obs.loc[obs.boardAgain,'onePrice']))
    if ci:
        out['range']=boot(daily,cal)
        out['exRange']=boot(excess,cal)
    return out
def periods(cal):
    return {'2025':[i for i in cal if i[:4]=='2025'],'2026':[i for i in cal if i[:4]=='2026'],
        '上半年':[i for i in cal if '2026-01'<=i<'2026-07'],'下半年':[i for i in cal if i>='2026-07'],
        '近60日':cal[-60:],'两年':cal}
def estimate(e,d,b):
    cal=sorted(d.index[d.index<=e.day.max()].tolist());years=periods(cal)
    types=groups(e)
    data={}
    for y,dates in years.items():
        data[y]={}
        for board in [0,10,20]:
            def calc(s):
                return one(e[s&mask],dates,ci=y in ['2026','2025'] and bool(board==0 or s.sum()>500))
            mask=e.day.isin(dates)
            if board:mask&=e.board==board
            data[y][str(board)]={k:calc(v) for k,v in types.items()}
    env={}
    for y in ['2025','2026','两年']:
        dates=years[y];env[y]={}
        for k,v in conditions(d).items():
            ix=d.index[v&d.index.isin(dates)]
            sub=e[e.day.isin(ix)&(e.height>0)]
            z=one(sub,dates,True);z['count']=len(ix)
            z['after1']=d.mood.shift(-1).loc[ix].sub(d.mood.loc[ix]).mean()
            z['recovered']=pct(d.mood.shift(-1).loc[ix].sub(d.mood.loc[ix])>0)
            z['after3']=d.mood.shift(-3).loc[ix].sub(d.mood.loc[ix]).mean()
            z['reb3']=pct(d.mood.shift(-3).loc[ix].sub(d.mood.loc[ix])>0)
            z['list']=list(reversed(ix.tolist()))
            env[y][k]=z
    months={}
    for k in ['全部涨停','首板','二板','三板及以上','容量趋势','昨日触板未封','连板中断','跌停','断一日再板','高点回撤八点']:
        a=e[types[k]&e.gross.notna()]
        months[k]=[]
        for ym,z in a.groupby(a.day.str[:7]):
            daily=z.groupby('day').gross.mean()
            months[k].append(dict(month=ym,n=len(z),daily=daily.mean(),mean=z.gross.mean(),loss=pct(z.gross<=-5)))
    # Disjoint within-day comparisons; no claim of causal attribution.
    pairs={}
    for y in years:
        dates=years[y]
        pairs[y]={}
        for p,q in [('二板','首板'),('三板及以上','首板'),('昨日触板未封','全部涨停'),('容量趋势','全部涨停'),('低量连板','增量连板'),('断一日再板','首板'),('一字涨停','非一字涨停'),('大额涨停','非大额涨停'),('首板放量','首板缩量'),('跌停','全部涨停'),('20%涨停','10%涨停'),('昨板开七以上','昨板开零至三'),('昨板开三至七','昨板开零至三'),('昨板低开','昨板开零至三')]:
            mask=e.day.isin(dates)&e.gross.notna()
            if p.startswith('20'):
                m1=(e.board==20)&(e.height>0);m2=(e.board==10)&(e.height>0)
            else:
                m1=types[p];m2=types[q]&~m1
            left=e[m1&mask].groupby('day').gross.mean()
            right=e[m2&mask].groupby('day').gross.mean()
            diff=(left-right).dropna()
            loss1=100*(e.loc[m1&mask,'gross']<=-5).groupby(e.loc[m1&mask,'day']).mean();loss2=100*(e.loc[m2&mask,'gross']<=-5).groupby(e.loc[m2&mask,'day']).mean();risk=(loss1-loss2).dropna();pairs[y][p+' / '+q]=dict(risk=risk.mean(),riskInterval=boot(risk,dates),n=len(diff),a=left.reindex(diff.index).mean(),b=right.reindex(diff.index).mean(),edge=diff.mean(),win=pct(diff>0),interval=boot(diff,dates))
    total=dict(table=data,market=env,months=months,pairs=pairs,periods={k:[v[0],v[-1],len(v)] for k,v in years.items()},
           base=[len(e),e.code.nunique(),len(d),int(d.n.min()),int(d.n.max())],states=d.reset_index().to_dict('records'))
    return rounding(total)
if __name__=='__main__':
    e,d,b=load_data()
    obj=estimate(e,d,b)
    (ROOT/'stats.json').write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False))
    print('base',obj['base'],obj['periods'])
    for k,z in obj['table']['2026']['0'].items():
        a=obj['table']['2025']['0'][k]
        print(k,z['n'],z['ok'],z['mark'],z['intra'],z['gross'],z['p50'],z['loss'],z['dayAvg'],z['range'],a['dayAvg'])
    for k,p in obj['pairs']['2026'].items():print(k,p['n'],p['edge'],p['interval'],obj['pairs']['2025'][k]['edge'])
    for k,m in obj['market']['2026'].items():print(k,m['count'],m['after1'],m['recovered'],m['dayAvg'],m['excess'],obj['market']['2025'][k]['dayAvg'])
