"""Board quality, realized opening benchmark and holding-period risk."""
from lab_stats import ROOT,periods,boot,rounding
import pandas as pd, numpy as np, json
def inputs():
    e=pd.read_csv(ROOT/'second.csv.gz',dtype={'code':str})
    a=e[e.height.ge(1)].copy()
    a['bracket']=a.height.clip(upper=3)
    a['band']=pd.cut(a.opGap,[-100,-3,0,3,7,100],right=False,labels=False)
    a['size']=pd.cut(a.amt,[0,3,10,30,1e7],right=False,labels=False)
    a['amountBin']=pd.cut(a.amountX,[0,.5,1,2,4,10,1e6],right=False,labels=False)
    a['turnBin']=pd.cut(a.turnover_rate_f,[0,5,10,20,40,1e6],right=False,labels=False)
    a['risk']=np.where(a.gross.notna(),100.*a.gross.le(-5),np.nan)
    a['again']=np.where(a.obs,100.*a.boardAgain,np.nan)
    return a
def masks(a):
    t=a.first_time
    good=(t.fillna('')>='09:25:00')&(t.fillna('')<='15:00:00')&a.last_time.ge(t)&a.last_time.le('15:00:00')
    # A positive gap between registered first/last seals proves resealing, not the time off board.
    early=good&(t<'10:00:00')&~a.isFlat
    queue=a.order
    slip=a.turnover_rate_f
    m={
        '梯队':{'全体涨停':a.height>=1,'首板':a.height==1,'二板':a.height==2,'三板以上':a.height>=3,'市场最高板':a.isTop},
        '首封时间':{'早盘首封':early,'上午后段':good&t.ge('10:00:00')&t.le('11:30:00')&~a.isFlat,'午后首封':good&t.gt('11:30:00')&t.lt('14:30:00')&~a.isFlat,'尾盘首封':good&t.ge('14:30:00')&~a.isFlat},
        '回封':{'早封无间隔':early&a.last_time.eq(t),'早封有回封':early&a.last_time.gt(t),'早封下午回封':early&a.last_time.ge('13:00:00')},
        '封单':{'封单比低':queue.between(0,5,inclusive='left')&~a.isFlat,'封单比中':queue.between(5,20,inclusive='left')&~a.isFlat,'封单比高':(queue>=20)&~a.isFlat},
        '换手':{'自由换手低':slip.between(0,10,inclusive='left')&~a.isFlat,'自由换手中':slip.between(10,25,inclusive='left')&~a.isFlat,'自由换手高':(slip>=25)&~a.isFlat},
        '题材':{'同题至多两只':a.sizeT.le(2),'同题三至四只':a.sizeT.between(3,4),'同题至少五只':a.sizeT.ge(5)},
        '竞价':{'竞价比不足2%':(a.bid>0)&a.bid.lt(2)&~a.isFlat,'竞价比2至5%':a.bid.between(2,5,inclusive='left')&~a.isFlat,'竞价比5至10%':a.bid.between(5,10,inclusive='left')&~a.isFlat,'竞价比至少10%':a.bid.ge(10)&~a.isFlat}}
    return {t:{k:v.fillna(False) for k,v in group.items()} for t,group in m.items()}
def describe(z):
    q=z[z.obs]
    b=z[z.buyable]
    f=b[b.gross.notna()]
    perday=f.groupby('day').gross.mean()
    return dict(n=len(z),observed=len(q),closed=len(f),days=len(perday),entry=len(b),delayed=int((f.delay>0).sum()),stuck=len(b)-len(f),
        mark=q.mark.mean(),gap=q.opGap.mean(),again=q.again.mean(),hit=b.again.mean(),intra=f.intr.mean(),gross=f.gross.mean(),
        median=f.gross.median(),risk=f.risk.mean(),daily=perday.mean(),one=int(q.openCap.sum()),rdays=f.groupby('day').risk.mean().mean())
def contrast(a,m,n,cal,strictness):
    cols=['day','board','bracket']
    if strictness>=1:cols+=['band']
    if strictness>=2:cols+=['amountBin','turnBin']
    fields=['gross','risk','again','intr','opGap']
    sel=a.day.isin(cal)&a.gross.notna()
    u=a[sel&m];v=a[sel&n]
    x=u.groupby(cols)[fields].mean()
    y=v.groupby(cols)[fields].mean()
    delta=(x-y).dropna()
    p=delta.groupby(level=0).mean()
    coverage=int(u.set_index(cols).index.isin(delta.index).sum())
    res=dict(n=len(p),matched=coverage,target=len(u),cells=len(delta),mean=p.mean().to_dict(),ci={key:boot(p[key],cal) for key in ['gross','risk','again']})
    return res
def touch_summary(e,cal):
    x=e[e.day.isin(cal)&((e.height.ge(1))|e.broken)].copy()
    t=x.first_time.fillna('')
    x['timeGroup']=np.select([t.ge('09:25:00')&t.lt('09:30:00'),t.ge('09:30:00')&t.lt('10:00:00'),t.ge('10:00:00')&t.lt('11:30:00'),t.ge('13:00:00')&t.lt('14:30:00'),t.ge('14:30:00')&t.le('15:00:00')],['集合竞价/开盘','09:30–10:00','10:00–11:30','13:00–14:30','14:30–收盘'],default='无可用时间')
    out={}
    for label,z in x.groupby('timeGroup',sort=False):
        q=z[z.obs];b=z[z.buyable];v=b[b.gross.notna()]
        out[label]=dict(touches=len(z),timeKnown=int(t[z.index].ne('').sum()),sealed=int(z.height.ge(1).sum()),sealRate=100*z.height.ge(1).mean(),failed=int(z.broken.sum()),entry=len(b),exit=len(v),gross=v.gross.mean(),risk=100*v.gross.le(-5).mean() if len(v) else None,again=100*v.boardAgain.mean() if len(v) else None,openGap=q.opGap.mean(),intraday=v.intr.mean() if len(v) else None,days=v.day.nunique())
    return out
def matrix(a,mask):
    entries=a[mask&~a.isFlat&(a.bid>0)&a.gross.notna()]
    z=entries.assign(bidGroup=pd.cut(entries.bid,[0,2,5,10,np.inf],labels=False,right=False))
    out=[]
    for i in range(4):
        row=[]
        for j in range(5):
            b=z[(z.bidGroup==i)&(z.band==j)]
            row.append(dict(n=len(b),loss=b.risk.mean(),hit=b.again.mean(),gross=b.gross.mean(),intra=b.intr.mean()))
        out.append(row)
    return out
def run():
    a=inputs()
    print('rows',len(a),a.day.min(),a.day.max(),flush=True)
    ys=periods(sorted(a.day.unique()))
    groups=masks(a)
    checklist={'首封时间':('早盘首封','尾盘首封'),'回封':('早封有回封','早封无间隔'),'封单':('封单比高','封单比低'),
           '换手':('自由换手高','自由换手低'),'题材':('同题至少五只','同题至多两只'),'竞价':('竞价比至少10%','竞价比不足2%')}
    o={}
    for y,c in ys.items():
        mask=a.day.isin(c)
        d={}
        for k,gm in groups.items():
            results={label:describe(a[m&mask]) for label,m in gm.items()}
            comparisons=[]
            if k in checklist:
                x,z=checklist[k]
                comparisons=[contrast(a,gm[x],gm[z],c,strict) for strict in [0,1,2]]
            d[k]=dict(stats=results,contrast=comparisons)
        o[y]=dict(period=[c[0],c[-1],len(c)],panels=d,matrix=matrix(a,mask))
        if y in ('2025','2026'):
            for k,p in d.items():
                print(y,k,[(label,b['closed'],round(b['mark'],2),round(b['gross'],2),round(b['risk'],1)) for label,b in p['stats'].items()],flush=True)
                for v in p['contrast']:
                    print(' ',v['n'],round(v['mean']['gross'],3),[round(t,3) for t in v['ci']['gross'] if t is not None],round(v['mean']['risk'],2))
    check=json.loads((ROOT/'source_check.json').read_text())
    h=pd.read_csv(ROOT/'source_health.csv')
    quality=h[h.day.ge('2025')].groupby(h.day.str[:4]).sum(numeric_only=True).to_dict('index')
    all_events=pd.read_csv(ROOT/'second.csv.gz',dtype={'code':str})
    touch={y:touch_summary(all_events,c) for y,c in ys.items() if y in ('2025','2026','上半年','下半年','近60日','两年')}
    obj=rounding(dict(byYear=o,touches=touch,check=check,health=quality,comparison=checklist))
    (ROOT/'micro.json').write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False))
if __name__=='__main__':run()
