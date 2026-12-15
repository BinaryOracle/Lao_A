"""计算收盘情绪、板块阶段和历史对照。数据由 fetch.py 生成，未收盘不进入历史结果。"""
from fetch import *
import numpy as np
import pandas as pd
import warnings
warnings.filterwarnings('ignore',category=RuntimeWarning)
src={s:read(s) for s in indices+codes}
dates=[r[0] for r in src[indices[0]][2]]
N=len(dates)
quote=read('quote')
stamp=quote['sh000001'][1]
assert stamp[:8]==dates[-1].replace('-',''), '日线和快照不在同一交易日'
tm=stamp[8:10]+':'+stamp[10:12]
partial=tm<'15:00'
if '11:30'<=tm<'13:00':tm='11:30'
if not partial:tm='15:00'
full=N-int(partial)
start=next(i for i,d in enumerate(dates) if d>='2025-01-01' and i>=120)
data={}
for s,(name,origin,a) in src.items():
    if origin!='东财':raise ValueError(s+' 成交金额口径不一致，请重试日线')
    df=pd.DataFrame(a,columns=['date','close','r','vol']).set_index('date').reindex(dates)
    if df.close.first_valid_index() and df.close.first_valid_index()>dates[0]:df.iloc[:df.close.notna().argmax()+5]=np.nan
    if s in quote and quote[s][1][:8]==stamp[:8] and quote[s][2]>0 and quote[s][4]>0:df.iloc[-1]=quote[s][2:]
    data[s]=df
# Replace price-return artifacts with market-reference returns, retaining the audit file.
for row in pd.read_csv(root/'corrections.csv',dtype={'code':str}).itertuples():
    if row.day in dates and row.day!=dates[-1] and np.isfinite(data[row.code].loc[row.day,'r']):
        data[row.code].loc[row.day,'r']=row.reference
r=pd.DataFrame({s:data[s].r for s in codes})
v=pd.DataFrame({s:data[s].vol for s in codes})
assert r.notna().sum(axis=1).iloc[start:].min()>150
def cum(ret,w):return (np.expm1(np.log1p(ret/100).rolling(w,min_periods=w).sum())*100)
r5=cum(r,5)
r10=cum(r,10)
up=(r>0).sum(axis=1)/r.count(axis=1)*100
tails=((r>=5).sum(axis=1)-(r<=-5).sum(axis=1))/r.count(axis=1)*100
prev=r5.shift().rank(axis=1,ascending=False,method='first')<=16
follow=r.where(prev).mean(axis=1)
style=data['sh000852'].r-data['sh000300'].r
trend=(r5>0).sum(axis=1)/r5.count(axis=1)*100
raw=pd.concat([up,tails,follow,style,trend],axis=1).values
weights=np.array([.25,.2,.2,.1,.25])
def rank(x):
    y=np.full_like(x,np.nan,dtype=float)
    for i in range(40,len(x)):
        a=x[max(0,i-240):i]
        w=np.exp2(-np.arange(len(a)-1,-1,-1)/60)[:,None]
        y[i]=100*((1.*(a<x[i])+.5*(a==x[i]))*w).sum(0)/((np.isfinite(a)*w).sum(0))
    return y
factor=rank(raw)
fast=factor@weights
score=pd.Series(fast).ewm(span=3,adjust=False).mean().values
def stage(i):
    delta=score[i]-score[i-3]
    if score[i]<=25:return '低迷'
    if score[i]>=70:return '过热'
    if delta<=-10:return '退潮'
    if delta>=10:return '修复' if score[i]<55 else '升温'
    if score[i]>=55:return '活跃'
    return '偏弱' if score[i]<45 else '分歧'
def clean(x):
    if isinstance(x,(float,np.floating)):return round(float(x),3) if np.isfinite(x) else None
    if isinstance(x,np.integer):return int(x)
    if isinstance(x,(list,np.ndarray,tuple)):return [clean(y) for y in x]
    if isinstance(x,dict):return {k:clean(vv) for k,vv in x.items()}
    return x
T={}; events=[];hots=[]
for title,g in themes.items():
    daily=r[g].mean(axis=1)
    five=r5[g].mean(axis=1)
    breadth=(r[g]>0).sum(axis=1)/r[g].count(axis=1)*100
    rel=five-cum(data['sh000300'].r,5)
    heat=rank(pd.concat([daily,rel,breadth],axis=1).values)@np.array([.25,.50,.25])
    scores=pd.Series(heat).ewm(span=3,adjust=False).mean().values
    res=[];last=-999;peak=-999
    liq=v[g].rolling(20,min_periods=16).mean().shift()
    for i in range(start-25,N):
        # 以昨日的 10 日收益锁定领涨股，避免补跌当日把它从样本删除。
        pool=[s for s in g if pd.notna(r10[s].iloc[i-1]) and pd.notna(liq[s].iloc[i]) and pd.notna(r5[s].iloc[i-1])]
        if len(pool)<4:raise ValueError((i,title,pool))
        leader=max(pool,key=lambda s:r10[s].iloc[i-1])
        caps=sorted([s for s in pool if s!=leader],key=lambda s:-liq[s].iloc[i])[:3]
        q=scores[i];old=scores[i-3]
        state=('退潮' if q-old<=-12 and q<58 else '主升' if q>=65 and five.iloc[i]>0 and breadth.iloc[i]>=50 else '修复' if q-old>=10 and q<55 else '转强' if q-old>=10 else '偏弱' if q<40 else '分歧')
        grp=r5[caps].iloc[i-1].mean()
        gap=r5[leader].iloc[i-1]-grp
        now=r[leader].iloc[i]
        res.append([q,state,daily.iloc[i],five.iloc[i],breadth.iloc[i],leader,caps,gap,grp,now])
        if i<start or i>=full:continue
        if q>=67 and five.iloc[i]>4 and i-peak>=15:
            window=list(range(i,min(i+11,full)))
            end=max(window,key=lambda k:scores[k])
            hots.append([dates[i],title,leader,q,five.iloc[i],dates[end],scores[end],scores[i+10] if i+10<full else None])
            peak=i
        # 预警候选时间为 i-1 收盘，i 日为待观察日。去重只参考过去。
        if grp<0 and gap>0 and r10[leader].iloc[i-1]>=5 and i-last>=5:
            fut=r[leader].iloc[i:i+5]
            if pd.notna(now):
                events.append([dates[i-1],title,leader,gap,grp,now,((1+fut/100).prod()-1)*100 if i+5<=full and fut.notna().all() else None, dates[i]])
                last=i
    T[title]=res[25:]
D=[]
for i in range(start,N):
    D.append([dates[i],score[i],stage(i),fast[i],raw[i],factor[i],int((r.iloc[i]>=5).sum()),int((r.iloc[i]<=-5).sum()),int(r.iloc[i].count()),data['sh000001'].vol.iloc[i]+data['sz399001'].vol.iloc[i],[[data[s].close.iloc[i],data[s].r.iloc[i]] for s in indices]])
hist=[]
for i in range(start,full):
    if i+5>=full:continue
    hist.append([dates[i],score[i],score[i]-score[i-3],*(factor[i].tolist()),score[i+1]-score[i],score[i+3]-score[i],cum(data['sh000300'].r.iloc[i:i+6],5).iloc[-1]])
B=None
if (cache/'breadth.json').exists():
    a=read('breadth'); t=dt.datetime.fromtimestamp(min(j['f124'] for j in a),ZoneInfo('Asia/Shanghai'))
    if t.date().isoformat()==dates[-1]:B=[sum(j[f] for j in a) for f in ('f104','f105','f106')]+[t.strftime('%H:%M')]
S=['000158','002685','002261','600410','600839','600797']
def minute():
    allm={}
    for s in S:
        if (cache/('m'+s+'.json')).exists():
            last,z=read('m'+s)
            rows={a[0][11:]:float(a[2]) for a in z if a[0].startswith(dates[-1])}
            if rows:allm[s]=rows
        if s not in allm:
            try:
                j=get('https://web.ifzq.gtimg.cn/appstock/app/minute/query?code='+sym(s))['data'][sym(s)]['data']
                if j['date']==dates[-1].replace('-',''):
                    allm[s]={a[:2]+':'+a[2:4]:float(a.split()[1]) for a in j['data'] if a[:4]>='0930'}
                    dump('m'+s,[data[s].close.iloc[-2],[[dates[-1]+' '+k,None,p] for k,p in allm[s].items()]])
            except Exception as e: print(str(e)[:70])
    if len(allm)!=len(S):return []
    return [[k]+[allm[s][k] for s in S] for k in sorted(set.intersection(*[set(a) for a in allm.values()])) if k<='15:00']
M=minute()
# 只保留可视区前 25 个交易日，供窗口回放。
block=dict(days=D,themes=themes,ts=T,events=events,hot=sorted(hots),idx=[src[s][0] for s in indices],names={s:src[s][0] for s in codes},b=B,tm=tm,partial=partial,hist=hist,mins=M,focus=S,pre=dates[start-25:start],rets={s:r[s].iloc[start-25:].values for s in codes},price={s:data[s].close.iloc[start-25:].values for s in S},stamp=stamp)
block['liq']={s:v[s].rolling(20,min_periods=16).mean().shift().iloc[start:].values for s in codes}
block['extra']=read('extra') if (cache/'extra.json').exists() else {}
block['b']=None
block=clean(block)
(root/'data.json').write_text(json.dumps(block,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf8')
print('dates',len(D),sum(x[0][:4]=='2026' for x in D),'breadth',B,'mins',len(M),M[:2],M[-1:])
print('last',block['days'][-1],block['days'][-2][1:3])
print('events',len(events),'hot',len(hots))
