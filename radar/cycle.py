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
        y=moments[-1] if i else m
        before=y.get('phase','震荡')
        last=moments[max(0,i-3):i]
        pressure=m['pain']-m['gain']
        fall=m['change']
        profit=m['gain'];pain=m['pain'];crisis=m['share']<=16 and m['hurt']>=7
        if i<22:
            phase='震荡'
        elif crisis or (pain>=85 and profit<25 and m['share']<20 and m['hurt']>=4):
            phase='冰点'
        elif m['share']>=72 and m['profit']>=7 and profit>=75 and m['repeat']>=50:
            phase='高潮'
        elif m['share']>=53 and m['mid']>0 and (before in ('冰点','退潮','弱势','分歧') or y['share']<=35) and (fall>=6 or m['spot']>65):
            phase='修复'
        elif (m['share']<=38 and (m['l']>m['w'] or m['earn']<0) and (pressure>=28 or fall<=-12)) or (m['cycle']<37 and pressure>12):
            phase='退潮'
        elif (m['gain']>=58 and m['pain']>=53) or (fall<=-7 and m['share']<54) or (m['share']<48 and m['earn']>0):
            phase='分歧'
        elif m['cycle']>=58 and m['share']>=53 and m['gain']>=53:
            phase='升温'
        elif m['cycle']<43 and m['share']<48:
            phase='弱势'
        elif m['share']>=58 and fall>=5:
            phase='修复'
        else:phase='震荡'
        m['phase']=phase
        m['streak']=1 if before!=phase or i==0 else y['streak']+1
        if phase=='退潮' and before=='修复':node='修复受挫'
        elif phase=='退潮' and before in ('升温','高潮'):node='强转弱'
        elif phase=='修复' and before in ('冰点','退潮','弱势'):node='首次修复'
        elif phase=='分歧' and before in ('升温','高潮'):node='高位分歧'
        elif phase=='升温' and before=='修复':node='修复延续'
        elif phase=='冰点':node='恐慌放大'
        elif phase=='高潮':node='普涨高潮'
        else:node=phase
        m['node']=node if m['streak']==1 else ''
        m['direction']='转强' if fall>=6 else '转弱' if fall<=-6 else '持平'
        m['gainDelta']=profit-y['gain'];m['painDelta']=pain-y['pain']
        moments.append(m)
    return {r['day']:r for r in moments}
def sector_states(block,title):
    rows=block['ts'][title];codes=block['themes'][title]
    vals=block['rets'];names=block['names']
    answer=[]
    for j,t in enumerate(rows):
        h,_,ret,five,up,leader,caps,gap,capfive,leaderret=t
        s=j+25
        x={k:vals[k][s] for k in codes if vals[k][s]!=None}
        prev={k:vals[k][s-1] for k in x if vals[k][s-1]!=None}
        st=[x[k] for k in prev if prev[k]>=5]
        mean=lambda a:sum(a)/len(a) if a else None
        cc=[x[k] for k in caps if k in x]
        cap=mean(cc); worst=min(x,key=x.get);best=max(x,key=x.get)
        nup=sum(y>0 for y in x.values());w=sum(y>=5 for y in x.values());l=sum(y<=-5 for y in x.values())
        prior=answer[-1] if j else None;before=prior['phase'] if prior else '盘整'
        past=rows[max(0,j-10):j]
        high=max([r[0] for r in past],default=h)
        drop=high-h
        swing=h-(past[-1][0] if past else h)
        hot=any(r[0]>=65 and r[3]>=3 for r in past)
        strong=h>=65 and five>=3 and up>=50 and ret>0
        broad=ret>=1 and up>=60
        broken=bool(leaderret!=None and leaderret<=-5 and gap>=10 and capfive<0 and up<=40)
        group=bool(leaderret!=None and leaderret>=2 and cap!=None and cap<=-1.5 and capfive<0 and up<=50)
        if broken:
            phase='退潮';sig='龙头补跌'
        elif group:
            phase='退潮' if five<0 and hot else '分歧';sig='中军掉队'
        elif (hot and ((h<53 and five<0 and ret<=-.5 and up<=50) or (ret<=-3 and up<=30 and drop>=14))) or (before=='退潮' and h<50 and ret<.8 and up<=50):
            phase='退潮';sig='退潮加速' if ret<-3 and l>=2 else '转入退潮'
        elif strong and (before in ('主升','加速') or any(x['phase'] in ('主升','启动','加速') for x in answer[-4:]) or (h>=74 and five>=6)):
            if h>=80 and ret>=3 and up>=70 and w>=2:
                phase='加速';sig='强势扩散'
            else:
                phase='主升';sig='主升确认' if before not in ('主升','加速') else '主升延续'
        elif broad and before in ('退潮','弱势') and (swing>=5 or ret>=1.8):
            phase='修复';sig='首次修复'
        elif broad and (swing>=6 or (h>=55 and five>0)) and (before in ('修复','盘整','弱势') or not hot):
            phase='启动';sig='走强启动'
        elif strong:
            phase='启动';sig='走强启动'
        elif (hot or h>=58 or before in ('启动','主升','加速')) and (up<50 or ret<=0 or swing<=-6):
            phase='分歧';sig='高位分歧' if high>=70 else '出现分歧'
        elif broad and (swing>4 or up>=70):
            phase='修复';sig='回流修复'
        elif h<42 and five<0:
            phase='弱势';sig='延续弱势'
        elif before=='修复' and up>=50 and ret>0:
            phase='修复';sig='修复延续'
        elif before=='启动' and ret>0 and up>=50:
            phase='启动';sig='启动延续'
        else:phase='盘整';sig='转入盘整'
        if phase=='退潮' and before=='修复' and not broken and not group:sig='修复受挫'
        if phase=='修复' and before=='分歧' and hot:sig='分歧回流'
        if phase=='分歧' and before=='加速':sig='加速后分歧'
        if phase=='分歧' and before=='修复' and ret<=-1:sig='修复受挫'
        if phase=='主升' and before=='加速' and ret>0:sig='强势减速'
        if group and broken:raise AssertionError(title)
        streak=prior['streak']+1 if prior and phase==before else 1
        special=broken or group or (l>=2 and ret<-3) or (w>=2 and l>=1)
        if special and phase in ('主升','加速') and w>=2 and l>=1:sig='强势内部分化'
        significant=abs(swing)>=7 or abs(ret)>=1.5 or (prior and prior['streak']>=2)
        node=sig if (streak==1 and significant and phase not in ('盘整','弱势')) or (special and (not prior or prior['tag']!=sig)) else ''
        other=[y for k,y in x.items() if k!=leader]
        tags=[]
        if w>=2 and l>=1:tags.append('强弱并存')
        if cap!=None and cap>=1 and leaderret!=None and leaderret<0:tags.append('中军先修复')
        if up<50 and ret>0:tags.append('少数股拉动')
        if up>=70 and ret>0:tags.append('多数上涨')
        if up<=30 and ret<0:tags.append('多数下跌')
        answer.append(dict(phase=phase,tag=sig,node=node,streak=streak,day=block['days'][j][0],cap=cap,leader=leader,
            w=w,l=l,n=len(x),nup=nup,down=sum(v<0 for v in x.values()),nstrong=len(st),fail=sum(y<=-5 for y in st),repeat=sum(y>0 for y in st),
            strong=mean(st),median=float(np.median(list(x.values()))),worst=worst,best=best,delta=swing,worstR=x[worst],bestR=x[best],
            drop=drop,tags=tags,ret=ret,heat=h,five=five,breadth=up,leadR=leaderret,gap=gap,cap5=capfive))
    return answer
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
