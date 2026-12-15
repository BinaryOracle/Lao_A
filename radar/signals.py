"""All signal dates use t or earlier. Evaluate outcomes separately at t+2 close."""
from statistics import mean
def ret(d,s,j,n):
    a=d['rets'][s][j+26-n:j+26]
    if len(a)!=n or None in a:return None
    z=1
    for v in a:z*=1+v/100
    return (z-1)*100
def mark(d,k,i):
    seq=d['cycle'][k];r=seq[i];prev=seq[max(0,i-10):i]
    peaks=sum(t['heat']>=65 and t['five']>=3 for t in prev)
    trend=sum(t['heat']>=60 for t in prev[-4:])
    r['priorHot']=peaks
    if r['phase'] in ('主升','加速') and trend>=2 and r['breadth']>=60 and r['five']>=3:
        return '主线'
    if r['tag']=='龙头补跌' or (peaks>=2 and r['phase'] in ('分歧','退潮','弱势') and r['ret']<=-.35):
        return '前期热点'
    if (r['ret']>=1.4 and r['breadth']>=55 and (r['delta']>=5 or r['w']>=2)) or (r['bestR']>=8 and r['breadth']<50):
        return '异动'
    if r['heat']>=60 or (r['ret']>0 and r['w']>=2):return '活跃热点'
    if peaks>=2 and r['heat']<52:return '前期热点'
    return '观察'
def signal(d,k,i):
    r=d['cycle'][k][i];a=r['leader'];cohort=d['themes'][k]
    limit=20 if a.startswith(('30','68')) else 10
    if r['leadR'] is None or r['leadR']>-5:return
    past=ret(d,a,i-1,10)
    if past is None or past<10 or (not r['priorHot'] and r['gap']<10):return
    hard=r['leadR']<=-limit+.15
    if i==len(d['days'])-1 and a in d['extra']['quotes']:
        q=d['extra']['quotes'][a]
        hard=q[10]>0 and q[2]==q[10]
    z=dict(i=i,theme=k,old=a,oldR=r['leadR'],oldTen=past,limit=hard,new=None,state='暂无接替',followers=0)
    candidates=[]
    for s in cohort:
        x=d['rets'][s][i+25]
        if s==a or x is None or x<3 or x-r['leadR']<8 or x-r['median']<2:continue
        amount=d['liq'][s][i]
        if amount is None or amount<1:continue
        strength=ret(d,s,i-1,3)
        if strength is None:continue
        score=x+max(-2,min(4,strength/5))+min(1,amount/30)
        candidates.append((score,s,x,strength,amount))
    if not candidates:return z
    _,s,x,strength,amount=max(candidates)
    others=[d['rets'][p][i+25] for p in cohort if p not in [a,s] and d['rets'][p][i+25]!=None]
    followers=sum(v>0 for v in others)
    z.update(new=s,newR=x,three=strength,amt=amount,followers=followers,peers=len(others),
             edge=x-r['leadR'],state='初步卡位' if followers>=len(others)*.5 and x>=5 and r['cap']!=None and r['cap']>=0 else
             '卡位尝试' if followers>=2 else '仅逆势独立')
    return z
def outcome(d,z):
    j=z['i'];k=z['theme'];s=z['new'];a=z['old']
    if j+2>d['endFull']:return
    seq=d['cycle'][k][j+1:j+3]
    old=ret(d,a,j+2,2)
    v=100*((1+seq[0]['ret']/100)*(1+seq[1]['ret']/100)-1)
    result=dict(end=j+2,group=v,afterOld=old)
    if s and old!=None:
        new=ret(d,s,j+2,2)
        if new!=None:
            confirmed=new>0 and new>old and new>v and v>0 and any(t['breadth']>=50 for t in seq)
            result.update(afterNew=new,judge='确认接替' if confirmed else '卡位失败' if new<=0 or new<=old else '仅逆势独立')
    return result
def enrich(d):
    from pathlib import Path
    import json
    cache=Path(__file__).resolve().parent/'cache/industry.json'
    if cache.exists():
        earlier=json.loads(cache.read_text())
        if earlier['day']==d['days'][-1][0]:
            for k in ['industries','concepts']:
                if not d['extra'][k]:d['extra'][k]=earlier[k]
    changes=[]
    for k,series in d['cycle'].items():
        last=-10
        for i,r in enumerate(series):
            r['category']=mark(d,k,i)
            z=signal(d,k,i)
            if z:
                z['counted']=i-last>=3
                if z['counted']:last=i
                z['outcome']=outcome(d,z)
                changes.append(z)
    d['handoffs']=sorted(changes,key=lambda z:(z['i'],z['limit'],bool(z['new'])),reverse=True)
    d.pop('liq')
    d.pop('hist');d.pop('hot')
    print('卡位观察',len(changes),'有候选',sum(z['new']!=None for z in changes))
