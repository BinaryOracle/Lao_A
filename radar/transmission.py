"""Does a broad loss from the opening print persist into the next session?"""
import numpy as np,pandas as pd

def transmission(d,radar,block_ci):
    gaps=d[(d.gap>=3)&~d.open_at_limit].copy()
    gaps['loss']=100*gaps.intraday.le(-3)
    gaps['red']=100*gaps.intraday.lt(0)
    dates=sorted(d.day.unique())
    z=gaps.groupby('day').agg(n=('code','size'),loss=('loss','mean'),red=('red','mean'),intraday=('intraday','mean')).reindex(dates)
    z['score']=pd.Series({q['day']:q['cycle'] for q in radar['market']})
    z['phase']=pd.Series({q['day']:q['phase'] for q in radar['market']})
    z['mood']=z.score.diff().shift(-1)
    z['new']=z.intraday.shift(-1)
    z['fresh_loss']=z.loss.shift(-1)
    # Form tomorrow's yesterday-limit cohort using D information. Match free openings only.
    sealed=d.loc[d.close>=d.up_limit-.004,['code','day']].copy()
    sealed['next']=sealed.day.map(dict(zip(dates,dates[1:])))
    also=d.loc[~d.open_at_limit,['code','day','intraday']].rename(columns={'day':'next'})
    res=sealed.merge(also,on=['code','next'],validate='many_to_one')
    z['board']=res.groupby('day').intraday.mean()
    z['hit']=z.n.ge(20)&z.loss.ge(50)
    z['first']=z.hit&~z.hit.shift(fill_value=False)
    z.loc[z.index[-1],['new','board','mood','fresh_loss']]=np.nan
    result={}
    for yr in ['2025','2026','合计']:
        sub=z if yr=='合计' else z[z.index.str.startswith(yr)]
        base=sub[sub.n.ge(20)].dropna(subset=['new','board','mood'])
        a=base[base['first']];c=base[~base.hit]
        def agg(x):
            return {'days':len(x),'board':x.board.mean(),'new':x.new.mean(),'fresh_loss':x.fresh_loss.mean(),'mood':x.mood.mean(),
                    'board_loss':int(x.board.lt(0).sum()),'improved':int(x.mood.gt(0).sum()),'mixed':int((x.mood.gt(0)&x.board.lt(0)).sum()),
                    'board_ci':block_ci(x.board,sub.index),'new_ci':block_ci(x.new,sub.index)}
        extra={}
        for threshold in (40,50,60):
            condition=z.n.ge(20)&z.loss.ge(threshold-1e-9)
            first=condition&~condition.shift(fill_value=False)
            extra[str(threshold)]=agg(base.loc[first.reindex(base.index)])
        result[yr]={'hit':agg(a),'other':agg(c),'sensitivity':extra,'split':agg(a[a.phase.eq('分歧')]),'split_other':agg(c[c.phase.eq('分歧')]),'dates':list(a.index),'total':len(base),'skipped':len(base)-len(a)-len(c),
                    'quantile':float(100*(base.loss.le(60)).mean())}
    return result
