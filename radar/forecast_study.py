"""Timestamped earnings notices matched to daily quotes, using only public announcement data."""
from pathlib import Path
from bisect import bisect_right
from collections import Counter
import json,re
import pandas as pd
import numpy as np
SOURCE=Path(__file__).resolve().parent.parent/'study'/'notices'
def records(tag):
    files=sorted(SOURCE.glob(tag+'-*.json'))
    assert len(files)==8,(tag,len(files))
    for f in files:
        a=json.loads(f.read_text(encoding='utf-8'))
        assert len(a['records'])==a['total']
        yield from a['records']
def prepare(cal):
    f=pd.DataFrame(records('F')).rename(columns={'SECURITY_CODE':'code','NOTICE_DATE':'nd','REPORT_DATE':'period','PREDICT_TYPE':'kind','ADD_AMP_LOWER':'lo','PREDICT_AMT_LOWER':'amt','PREYEAR_SAME_PERIOD':'last'})
    f.nd=f.nd.str[:10];f.period=f.period.str[:10]
    assert not f.duplicated(['code','period']).any()
    f=f.drop_duplicates(['code','nd'],keep=False)
    clock=[day+' 09:15:00' for day in cal]
    counts=Counter(); store=[];seen=set()
    for row in records('A'):
        counts['全部公告']+=1
        art=row['art_code']
        if art in seen:continue
        seen.add(art)
        title=row['title']
        codes=[c for c in row['codes'] if re.fullmatch(r'(?:00|30|60|68)\d{4}',c)]
        if len(codes)!=1 or re.search('修正|更正|补充|变更|调整|致歉|澄清|取消|撤销|说明|风险提示|业绩快报',title):continue
        counts['沪深单股及标题初筛']+=1
        stamps=[row[k][:19] for k in ['display_time','eiTime'] if row[k] and len(row[k])>=19]
        if not stamps:continue
        pos=bisect_right(clock,max(stamps))
        if pos==0 or pos>=len(cal) or min(stamps)<cal[pos-1]+' 15:00:00' or not ('2025-01-02'<=cal[pos]<='2026-11-20'):continue
        counts['盘后至开市前']+=1
        store.append(dict(day=cal[pos],code=codes[0],nd=row['notice_date'][:10],title=title,visible=max(stamps),dual=len(stamps)==2,art=art))
    a=pd.DataFrame(store).drop_duplicates(['code','nd'],keep=False)
    a=a.merge(f,on=['code','nd'],how='inner',validate='1:1')
    counts['公告日期匹配']=len(a)
    def period_ok(x):
        title=x.title.replace(' ','').replace('〇','0')
        if x.period[:4] not in title:return False
        if re.search('半年度|半年|中期|1[-至—~]6月|上半',title):return x.period.endswith('06-30')
        if re.search('一季|1季度|1[-至—~]3月',title):return x.period.endswith('03-31')
        if re.search('三季|3季度|1[-至—~]9月',title):return x.period.endswith('09-30')
        return x.period.endswith('12-31') and re.search('年度|全年|年业绩',title) is not None
    a=a[a.apply(period_ok,axis=1)].drop_duplicates(['code','day'],keep=False).copy()
    counts['期别复核']=len(a)
    positive=(a['last']>0)&(a.amt>0)&(a.lo>0)&a.kind.isin(['预增','略增'])
    a['cat']=np.select([positive&(a.lo>=100),positive,(a.kind=='扭亏')&(a.amt>0)&(a['last']<0),a.kind.isin(['预减','略减','首亏','增亏'])],['翻倍预增','其他增长','扭亏','预减或转差'],default='其他')
    return a,dict(counts)

def history(x,cal,ci):
    if not len(x):return dict(n=0,days=0)
    n=len(x)
    by=x.groupby('day')
    neg=x.intraday<0
    negday=(neg*100).groupby(x.day).mean()
    return dict(n=n,days=x.day.nunique(),names=x.code.nunique(),dual=int(x.dual.sum()),gap=x.gap.mean(),hold=x.close_ret.mean(),
        mean=x.intraday.mean(),median=x.intraday.median(),red=100*neg.mean(),count=int(neg.sum()),
        back=100*x.close_ret.le(0).mean(),loss=100*x.intraday.le(-3).mean(),diff=100*((x.close_ret>0)&neg).mean(),
        daily=by.intraday.mean().mean(),daily_ci=ci(by.intraday.mean(),cal),red_day=negday.mean(),red_ci=ci(negday,cal),
        next_n=x.next_open_ret.count(),nxt=x.next_open_ret.mean(),exit_n=x.exit_ret.count(),exit=x.exit_ret.mean(),
        delayed=x.delayed.sum(),tail=100*x.exit_ret.dropna().le(-5).mean(),maxday=by.size().max())
def controls(base,events,cal,ci):
    """Compare same-day comparable prints outside matched announcements. No treatment effect inferred."""
    columns=['day','code','board','pre5_bin','gap_bin','intraday','next_open_ret']
    q=base.loc[base.day.isin(events.day)&~base.open_at_limit&base.gap.ge(3),columns].copy()
    q=q.merge(events[['day','code','cat']],on=['day','code'],how='left',validate='1:1')
    q['red']=100*q.intraday.lt(0)
    keys=['day','board','gap_bin','pre5_bin']
    ref=q[q.cat.isna()].groupby(keys,observed=True)[['intraday','next_open_ret','red']].mean().reset_index()
    z=q[q.cat.isin(['翻倍预增','其他增长','扭亏'])].merge(ref,on=keys,suffixes=['','_r'])
    data={}
    for y in ['2025','2026','合计']:
        sub=z if y=='合计' else z[z.day.str.startswith(y)]
        xcal=cal if y=='合计' else [d for d in cal if d.startswith(y)]
        ans={'n':len(sub),'days':sub.day.nunique()}
        for key in ['intraday','next_open_ret','red']:
            dif=(sub[key]-sub[key+'_r']).groupby(sub.day).mean()
            ans[key]=dif.mean();ans[key+'_ci']=ci(dif,xcal)
        data[y]=ans
    return data
def study(d,radar,phases,ci):
    calendar=sorted(d.day.unique())
    a,counts=prepare(radar['pre']+[x[0] for x in radar['days']])
    z=d[d.day.isin(a.day)&d.code.isin(a.code)].merge(a,how='inner',on=['day','code'],validate='1:1')
    counts['有效行情含限价']=len(z)
    pos=z.cat.isin(['翻倍预增','其他增长','扭亏'])
    z['prev']=z.day.map(phases)
    z['positive']=pos
    z['open_cap']=z.open.ge(z.up_limit-.004)
    z['faded_cap']=z.open_cap&z.close.lt(z.up_limit-.004)
    controls_out=controls(d,a,calendar,ci)
    z.to_csv(SOURCE.parent/'mapped_events.csv.gz',index=False)
    results={}
    for y in ['2025','2026','合计']:
        x=z if y=='合计' else z[z.year.eq(y)]
        cal=calendar if y=='合计' else [d for d in calendar if d.startswith(y)]
        all_pos=x[x.positive]
        cap=all_pos[all_pos.open_cap]
        free=x[~x.open_at_limit]
        p=free[free.positive]
        big=p[p.gap>=3]
        high=p[p.gap>=5]
        bad=free[free.cat.eq('预减或转差')]
        buckets={'正向预告':p,'正向低开':p[p.gap<0],'平开至不足3%':p[p.gap.between(0,3,inclusive='left')],'高开≥3%':big,
          '高开≥5%':high,'高开≥7%':p[p.gap>=7],'翻倍预增':p[p.cat.eq('翻倍预增')],'其他增长':p[p.cat.eq('其他增长')],'扭亏':p[p.cat.eq('扭亏')],
          '翻倍且高开':big[big.cat.eq('翻倍预增')],'其他增长且高开':big[big.cat.eq('其他增长')],'扭亏且高开':big[big.cat.eq('扭亏')],
          '已涨≥10%':big[big.pre5.ge(10)],'已涨<10%':big[big.pre5.lt(10)],'10%板':big[big.board.eq(10)],'20%板':big[big.board.eq(20)],
          '双时间戳':big[big.dual],'预减或转差':bad,'负向低开≤−3%':bad[bad.gap<=-3],
          '上日退潮或冰点':big[big.prev.isin(['退潮','冰点','弱势'])],'上日修复或升温':big[big.prev.isin(['修复','升温','高潮'])],
          '上日震荡或分歧':big[big.prev.isin(['震荡','分歧'])]}
        for horizon,cut in [(20,20),(60,50)]:
            prior=big['pre'+str(horizon)]
            buckets[f'{horizon}日≥{cut}%']=big[prior.ge(cut)]
            buckets[f'{horizon}日<{cut}%']=big[prior.lt(cut)]
        buckets['先涨组去单笔最差']=buckets['已涨≥10%'].sort_values('exit_ret').iloc[1:]
        buckets['20日先涨去最差']=buckets['20日≥20%'].sort_values('exit_ret').iloc[1:]
        for period,q in big.groupby('period'):
            buckets[period]=q
        results[y]={'n':len(x),'eligible':len(all_pos),'cap':len(cap),'failed':int(cap.faded_cap.sum()),'floor':int((all_pos.open_at_limit&~all_pos.open_cap).sum()),
            'groups':{k:history(v,cal,ci) for k,v in buckets.items()},'control':controls_out[y],'heatcheck':matched_heat(big,cal,ci)}
        assert len(all_pos)==len(p)+len(cap)+results[y]['floor']
        assert len(big)==len(buckets['翻倍且高开'])+len(buckets['其他增长且高开'])+len(buckets['扭亏且高开'])
    print('events',counts,flush=True)
    return {'counts':counts,'years':results,'source':'东方财富公告分类与业绩预告表 · 按较晚可见时间对齐'}

def matched_heat(big,calendar,ci):
    """Additional ex-post diagnostic within positive notices, with matched dates."""
    core=big.loc[big.pre20.notna()&big.exit_ret.notna()].copy()
    core['tail']=100*core.exit_ret.le(-5)
    core['loss']=100*core.intraday.le(-3)
    hi=core[core.pre20>=20]
    lo=core[core.pre20<20]
    metrics=['tail','intraday','exit_ret','loss']
    out={}
    for label,keys in [('同日同板',['day','board']),('同日同板同开幅',['day','board','gap_bin'])]:
        t=hi.merge(lo.groupby(keys,observed=True)[metrics].mean(),on=keys,suffixes=('','_control'),validate='m:1')
        v={'events':len(t),'days':t.day.nunique()}
        for k in metrics:
            w=(t[k]-t[k+'_control']).groupby(t.day).mean()
            v[k]=w.mean()
            v[k+'_ci']=ci(w,calendar)
        out[label]=v
    return out
