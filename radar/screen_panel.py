"""Second source with per-date coverage. Do not splice the universes."""
from pathlib import Path
import pandas as pd
import numpy as np
import json, sys, gc
from event_panel import frame,ROOT,TEMP
from cycle import rounding
CACHE=ROOT.parent/'screens'
COLS='symbol name open high low close pre_close amount vol up_limit down_limit is_st turnover_rate_f fd_amount first_time last_time m_price auc_amt auc_vol theme_names_kpl'.split()
def source():
    expected=pd.read_csv(ROOT/'long.csv',usecols=['day']).day
    days=[d for d in expected if '2024-11-01'<=d<='2026-11-30']
    missing=[d for d in days if not (CACHE/(d+'.parquet')).is_file()]
    assert not missing,(len(missing),missing[:5])
    obs=[]; detail=[];health=[]
    for d in days:
        a=pd.read_parquet(CACHE/(d+'.parquet'),columns=COLS)
        a=a[a.symbol.str.startswith(('00','60','30','68'))].copy()
        a=a.rename(columns={'symbol':'code','pre_close':'preclose'})
        for k in list(a.columns):
            if k not in ('code','name','is_st','first_time','last_time','theme_names_kpl'):a[k]=pd.to_numeric(a[k],errors='coerce').astype('float64')
        assert a.code.is_unique
        ordinary=a.is_st.astype(str).str.lower().eq('false')&~a.name.str.contains(r'^(?:[＊*]?ST|退|N|C)|退市|退$',case=False,na=True)
        normal=(a.amount>0)&(a.vol>0)&(a.preclose>0)&(a.open>0)&(a.low>0)
        regime=np.where(a.code.str.startswith(('30','68')),20,10)
        ref=a.preclose.mul(100).round()
        limits=((ref*(100+regime)+50)//100==a.up_limit.mul(100).round())&((ref*(100-regime)+50)//100==a.down_limit.mul(100).round())
        a['valid']=(ordinary&normal&limits).fillna(False)
        a['suspended']=False
        a['date']=pd.Timestamp(d)
        obs.append(a['date code open high low close preclose amount up_limit down_limit valid suspended'.split()])
        cap=a.valid&(a.close==a.up_limit)
        check=(a.m_price>0)&(a.auc_amt>0)&(a.auc_vol>0)&(a.auc_amt<=a.amount)&a.auc_amt.div(a.m_price*a.auc_vol).between(95,105)
        priceeq=(a.m_price-a.open).abs().lt(.005)
        a['auc']=a.auc_amt.where(check&priceeq)
        a['day']=d
        health.append([d,len(a),a.valid.sum(),(normal&ordinary&~limits).sum(),check.sum(),(check&priceeq).sum(),cap.sum(),(cap&a.first_time.notna()).sum(),(cap&a.theme_names_kpl.notna()).sum()])
        detail.append(a['day code name auc turnover_rate_f fd_amount first_time last_time theme_names_kpl'.split()])
    data=pd.concat(obs,ignore_index=True)
    data.to_parquet(TEMP/'second.parquet')
    info=pd.concat(detail,ignore_index=True)
    info.to_parquet(TEMP/'features.parquet')
    health=pd.DataFrame(health,columns='day raw good limitDiff auc eq seal times theme'.split())
    health.to_csv(ROOT/'source_health.csv',index=False)
    print(health.groupby(health.day.str[:4]).sum(numeric_only=True).to_string(),flush=True)
def rebuild():
    obs=pd.read_parquet(TEMP/'second.parquet')
    daily,e=frame(obs,record=False)
    del obs
    gc.collect()
    f=pd.read_parquet(TEMP/'features.parquet')
    e=e.merge(f.drop(columns='auc'),on=['day','code'],validate='1:1',how='left')
    e=e.merge(f[['day','code','auc']].rename(columns={'day':'entryDay'}),on=['entryDay','code'],validate='1:1',how='left')
    e['bid']=100*e.auc/(e.amt*1e8)
    e['order']=100*e.fd_amount/(e.amt*1e8)
    e['topic']=e.theme_names_kpl.str.split(',').str[0].str.strip()
    e.loc[e.topic.isin(['其他','其它','其他概念','公告','其他题材','ST板块','独立逻辑','未知','-','无',''])|e.height.lt(1),'topic']=None
    e['sizeT']=e.groupby(['day','topic']).code.transform('size')
    daily[daily.index>='2025-01-01'].to_csv(ROOT/'second_daily.csv',index_label='day')
    e=e.drop(columns=['auc','fd_amount'])
    e.round(6).to_csv(ROOT/'second.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    a=pd.read_csv(ROOT/'samples.csv.gz',dtype={'code':str})
    x=a[a.height>0]
    y=e[(e.height>0)&(e.day<=a.day.max())]
    both=x.merge(y,on=['day','code'],suffixes=('_a','_b'),validate='1:1')
    complete=both.dropna(subset=['gross_a','gross_b'])
    check=dict(a=len(x),b=len(y),seen=len(both),open=int((both.entryOpen_a==both.entryOpen_b).sum()),height=int((both.height_a==both.height_b).sum()),
        complete=len(complete),same=int((abs(complete.gross_a-complete.gross_b)<.01).sum()),last=e.day.max(),events=len(e),stocks=e.code.nunique(),days=e.day.nunique())
    (ROOT/'source_check.json').write_text(json.dumps(check,ensure_ascii=False))
    print(check)
    for yy in ['2025','2026']:
        v=e[e.day.str.startswith(yy)&(e.height>0)]
        print(yy,v[['day','first_time','last_time','topic','turnover_rate_f','order','bid','gross']].count().to_dict(),v.topic.value_counts().head(12).to_dict())
        print(v[['bid','order','turnover_rate_f']].quantile([.01,.25,.50,.75,.99]))
if __name__=='__main__':
    if '--cache' not in sys.argv:source()
    rebuild()
