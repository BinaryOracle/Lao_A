"""Rebuild the event archive from vendor files. Official price limits are approximated in cents."""
from pathlib import Path
import numpy as np
import pandas as pd
import gzip, json, hashlib, sys
ROOT=Path(__file__).resolve().parent
RAW=ROOT.parent/'full-market'
TEMP=ROOT.parent/'study'
def historical():
    cols=['date','code','open','high','low','close','preclose','amount','volume','is_st','tradestatus','raw_valid','limit_rule']
    frames=[]
    for y in (2024,2025,2026):
        p=pd.read_parquet(RAW/f'{y}.parquet',columns=cols)
        p['date']=pd.to_datetime(p.date)
        if y==2024:p=p[p.date>='2024-10-01'].copy()
        ok=p.raw_valid & (p.tradestatus=='1') & (p.is_st=='0') & (p.volume>0) & (p.amount>0)
        p['suspended']=p.tradestatus.eq('0')&p.is_st.eq('0')
        p['valid']=ok&p.limit_rule.str.startswith(('ORDINARY_10_','CHINEXT_20_','STAR_20_'))
        p=p[['date','code','open','high','low','close','preclose','amount','valid','suspended']].copy()
        frames.append(p)
    x=pd.concat(frames,ignore_index=True)
    assert not x.duplicated(['code','date']).any()
    return x.sort_values(['date','code'])
def pad(x,k,fill=0):
    a=np.full_like(x,fill)
    if k>0:a[k:]=x[:-k]
    elif k<0:a[:k]=x[-k:]
    else:return x
    return a
def roll(x,width,minn,method):
    z=pd.DataFrame(x).rolling(width,min_periods=minn)
    return getattr(z,method)().to_numpy()
def frame(x,early='2025-01-01',record=True):
    t=sorted(x.date.unique()); c=sorted(x.code.unique())
    dates=np.array([pd.Timestamp(v).strftime('%Y-%m-%d') for v in t])
    codes=np.array(c)
    idx=pd.MultiIndex.from_product([t,c])
    raw=x.set_index(['date','code']).reindex(idx)
    def matrix(k):return raw[k].to_numpy().reshape(len(t),len(c))
    def cents(k):return np.nan_to_num((matrix(k)*100).round(),nan=0).astype('int32')
    op,hi,lo,cl,pc=map(cents,('open','high','low','close','preclose'))
    amt=np.nan_to_num(matrix('amount'),nan=0)/1e8
    limit=np.array([20 if v.startswith(('30','68')) else 10 for v in c],dtype='int32')
    ceil=(pc*(100+limit)+50)//100
    floor=(pc*(100-limit)+50)//100
    if 'up_limit' in x:
        ceil,floor=map(cents,('up_limit','down_limit'))
    suspended=raw.suspended.fillna(False).to_numpy(dtype=bool).reshape(cl.shape)
    good=raw.valid.fillna(False).to_numpy(dtype=bool,copy=True).reshape(cl.shape)
    good&=(hi<=ceil)&(lo>=floor)&(pc>0)&(lo>0)&(hi>=np.maximum(op,cl))&(lo<=np.minimum(op,cl))&(amt>0)
    ok=good & (pad(roll(good.astype(float),20,1,'sum'),1)>=15)
    seal=(cl==ceil)&good
    broken=(hi==ceil)&(cl<ceil)&good
    down=(cl==floor)&good
    flat=(lo==ceil)&seal
    chain=np.zeros_like(op)
    for j in range(1,len(dates)):chain[j]=np.where(seal[j],chain[j-1]+1,0)
    def ret(num,den,m=good):
        return np.where(m& (den>0),(num/np.where(den>0,den,1)-1)*100,np.nan)
    r=ret(cl,pc)
    gap=ret(op,pc)
    intr=ret(cl,op)
    peak=ret(cl,hi)
    turn=pad(roll(np.where(good,amt,np.nan),20,15,'median'),1,np.nan)
    ratio=amt/turn
    def compound(n):
        return np.expm1(roll(np.log1p(r/100),n,n,'sum'))*100
    r5=compound(5)
    r10=compound(10)
    amt_rank=pd.DataFrame(np.where(ok,amt,np.nan)).rank(axis=1,ascending=False,method='first').to_numpy()
    trend=ok&(amt_rank<=100)&(r5>=8)&(r>0)&~seal
    yhigh=pad(chain,1)
    mid=(yhigh>=2)&good
    rebound=seal&(yhigh==0)&(pad(chain,2)>=1)
    loss=(peak<=-8)&good
    upside=seal&(yhigh==0)
    soft_break=mid&~seal
    # Entry is D+1. Eligibility is independent of the subsequent path and final price.
    ready=good&(op!=ceil)&(op!=floor)
    yboard=pad(seal&ok,1)&good
    prev_dn=pad(down&ok,1)&good
    prevmid=pad((chain>=2)&ok,1)&good
    prevfirst=pad((chain==1)&ok,1)&good
    prior_can=yboard&ready
    prior_high=prevmid&ready
    def cnt(m):return m.sum(axis=1)
    def mean(a,m):
        valid=np.isfinite(a)&m
        return np.divide(np.where(valid,a,0).sum(axis=1),cnt(valid),out=np.full(len(t),np.nan),where=cnt(valid)>0)
    amt5=pad(roll(np.where(good,amt,np.nan),5,3,'mean'),1,np.nan)
    def daystats():
        h=np.where(ok,chain,0).max(axis=1)
        top=(chain==h[:,None])&ok&(chain>=2)
        ytop=pad(top,1)&good
        z=dict(n=cnt(ok),w=cnt(ok&seal),l=cnt(ok&down),fail=cnt(ok&broken),first=cnt(ok&upside),second=cnt(ok&(chain==2)),third=cnt(ok&(chain>=3)),
            height=h,flat=cnt(ok&flat),yboard=cnt(yboard),yopens=cnt(prior_can),highN=cnt(prevmid),highOpenN=cnt(prior_high),highHit=cnt(prevmid&seal),highHitFree=cnt(prior_high&seal),
            highLoss=cnt(prevmid&(r<=-5)),highFloor=cnt(prevmid&down),priorIntra=mean(intr,prior_can),priorAll=mean(intr,yboard),priorDay=mean(r,yboard),
            midIntra=mean(intr,prior_high),firstIntra=mean(intr,prevfirst&ready),topR=mean(r,ytop),topLost=cnt(ytop&~seal),topN=cnt(ytop),topFloor=cnt(ytop&down),
            priorFirst=cnt(prevfirst),firstTo=cnt(prevfirst&seal),openFirst=cnt(prevfirst&ready),openFirstTo=cnt(prevfirst&seal&ready),
            yDown=cnt(prev_dn),moreDown=cnt(prev_dn&down),puke=cnt(ok&loss),redo=cnt(rebound&ok),floorAll=cnt(ok&down&(hi==lo)),
            yuan=np.where(ok,amt,0).sum(axis=1),big=mean(r,ok&(amt_rank<=100)),share=100*cnt(ok&(r>0))/np.maximum(cnt(ok),1),
            bigShare=100*np.where(ok&(amt_rank<=100),amt,0).sum(axis=1)/np.maximum(np.where(ok,amt,0).sum(axis=1),1),
            bigPrior=mean(intr,pad(trend,1)&ready),liquid=cnt(trend),mid=mean(r,ok),
            up10=cnt(ok&seal&(limit==10)),up20=cnt(ok&seal&(limit==20)),n10=cnt(ok&(limit==10)),n20=cnt(ok&(limit==20)),
            y20=mean(intr,prior_can&(limit==20)),y10=mean(intr,prior_can&(limit==10)),down8=cnt(ok&(r<=-8)),bounce=cnt(ok&(lo==floor)&~down))
        return pd.DataFrame(z,index=dates).round(5)
    days=daystats()
    # Only use entry dates once D+2 .. D+6 have all elapsed, including for uncomplicated exits.
    def outcomes(ii,jj):
        def v(a,shift=0):return a[ii+shift,jj]
        n=len(ii)
        d1=v(ready,1);b1=v(good,1)
        a=dict(day=dates[ii],code=codes[jj],entryDay=dates[ii+1],nextDay=dates[ii+2],board=limit[jj],height=v(chain),prev=v(yhigh),isFlat=v(flat),broken=v(broken),down=v(down),
               isTop=(v(chain)>=2)&(v(chain)==days.height.to_numpy()[ii]),rebound=v(rebound),trend=v(trend),
               dayR=v(r),five=v(r5),ten=v(r10),draw=v(peak),rank=v(amt_rank),amt=v(amt),amountX=v(ratio),amt5=v(amt5),
               opGap=v(gap,1),mark=v(r,1),intr=v(intr,1),buyable=d1,obs=b1,openCap=b1&(v(op,1)==v(ceil,1)),openFloor=b1&(v(op,1)==v(floor,1)),
               boardAgain=v(seal,1),onePrice=v(flat,1),drop=v(down,1),touch=v(broken,1),entryHigh=v(hi,1),entryLow=v(lo,1),entryOpen=v(op,1),entryClose=v(cl,1),
               blocked=v(good,2)&(v(op,2)==v(floor,2)),missing=~v(good,2),nextGap=v(gap,2))
        eligible=d1.copy()
        bad=np.zeros(n,dtype=bool);paused=np.zeros(n,dtype=bool)
        a.update(firstPause=d1&v(suspended,2),firstUnknown=d1&~v(suspended,2)&~v(good,2))
        gross=np.full(n,np.nan);delay=np.full(n,-1,dtype=int);exDate=np.full(n,'',dtype='<U10')
        # Factor based on ex-rights preclose. No interpolation of a missing trading session.
        value=(1+v(intr,1)/100)
        for u in range(2,7):
            q=v(good,u)
            paused|=eligible&v(suspended,u)
            bad|=eligible&~q&~v(suspended,u)
            eligible&=~bad
            sell=eligible&q&(v(op,u)>v(floor,u))
            gross[sell]=100*(value[sell]*(1+v(gap,u)[sell]/100)-1)
            exDate[sell]=dates[ii[sell]+u];delay[sell]=u-2
            eligible&=~sell
            value*=np.where(q,1+v(r,u)/100,1)
        a.update(unclassified=bad,paused=paused,gross=gross,delay=delay,exitDay=exDate,mae=np.where(d1,100*(v(lo,1)/np.maximum(v(op,1),1)-1),np.nan))
        return pd.DataFrame(a)
    # Same-day, same-board benchmark includes all opening-eligible peers in the signal universe.
    sample_date=(dates>=early)&(np.arange(len(dates))<len(dates)-6)
    interested=seal|broken|down|soft_break|trend|loss
    byboard=[]
    for regime in [10,20]:
        ix=np.where(ok&(limit==regime)&sample_date[:,None]&pad(ready,-1))
        sub=outcomes(*ix)
        agg=sub.groupby('day').agg(base=('gross','mean'),benchIntra=('intr','mean'),baseN=('gross','count'),baseRisk=('gross',lambda a:np.mean(a.dropna()<=-5)))
        agg['board']=regime; byboard.append(agg.reset_index())
        del sub
    events=outcomes(*np.where(ok&sample_date[:,None]&interested))
    events=events.merge(pd.concat(byboard),on=['day','board'],validate='m:1',how='left')
    assert not events.duplicated(['day','code']).any()
    if record:
        events.round(6).to_csv(ROOT/'samples.csv.gz',index=False,compression={'method':'gzip','mtime':0})
        days.loc[days.index>=early].to_csv(ROOT/'daily_short.csv',index_label='day')
        print('dates',len(days.loc[days.index>=early]),days.index[-1],'events',len(events),events.day.min(),events.day.max())
        print('exits',events.loc[events.buyable,'delay'].value_counts().to_dict())
        print('recent',days[['n','w','l','height','highN','priorDay','priorAll','midIntra']].tail(4))
        print('limits',pd.crosstab(events.board,events.height.clip(upper=4)))
    return days,events
if __name__=='__main__':
    frame(historical())
