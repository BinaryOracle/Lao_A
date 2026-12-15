"""Build a filtered, price-based consecutive limit board from public quote fields."""
import csv, gzip, json, re
from pathlib import Path
from statistics import mean
from decimal import Decimal, ROUND_HALF_UP
BASE=Path(__file__).resolve().parent
def baseline():
    root=BASE.parent/'full-market'
    files=sorted(root.glob('20??-??-??.csv.gz'))[-15:]
    prev={}
    for f in files:
        rows={}
        with gzip.open(f,'rt',encoding='utf-8-sig') as stream:
            for x in csv.DictReader(stream):
                c=x['symbol'][:6]
                if not c.startswith(('00','60','30','68')) or float(x['vol'] or 0)<=0:continue
                p=Decimal(x['pre_close'])
                if p<=0:continue
                lim=Decimal('0.20' if c[:2] in ('30','68') else '0.10')
                at=lambda v:(p*(1+v)).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
                close=Decimal(x['close'])
                if close==at(lim):
                    rows[c]=[max(prev.get(c,[0])[0],0)+1,round(float(x['pct_chg']),2)]
                elif close==at(-lim):rows[c]=[-1,round(float(x['pct_chg']),2)]
                elif Decimal(x['high'])==at(lim):rows[c]=[0,round(float(x['pct_chg']),2)]
        prev=rows
    (BASE/'prior.json').write_text(json.dumps(dict(day=files[-1].name[:10],pool=prev)))
def build(q,date,ref=None):
    if ref is None:
        ref=json.loads((BASE/'prior.json').read_text())
        assert ref['day']==json.loads((BASE/'cache/sh000001.json').read_text())[2][-2][0]
    prev=ref['pool'];pool=[];n=0
    for c,x in q.items():
        if not c.startswith(('00','60','30','68')) or re.match(r'^([*＊]?ST|N|C|退)',x[0],re.I):continue
        name,clock,last,r,amt,pc,op,hi,lo,up,dn=x
        if not (up>pc>dn>0) or not (.07<up/pc-1<.23):continue
        n+=1
        y=prev.get(c,[-2])[0]
        top=last==up;bottom=last==dn;fail=hi==up and not top
        h=max(0,y)+1 if top else 0
        a=dict(s=c,name=name,r=r,amt=amt,ceiling=up,open=round((op/pc-1)*100,2),intra=round((last/op-1)*100,2),
               dd=round((last/hi-1)*100,2),rise=round((last/lo-1)*100,2),high=round((hi/pc-1)*100,2),
               y=y,h=h,failed=fail,down=bottom,recover=lo==dn and not bottom,flat=lo==up,
               floor=hi==dn,openBroken=op==up and fail,board=20 if c[:2] in ('30','68') else 10)
        if top or bottom or fail or y!=-2 or a['recover'] or a['dd']<=-8 or a['rise']>=8 or amt>=50 or (a['open']>=3 and r<=-3):pool.append(a)
    def group(fn):
        part=[p for p in pool if fn(p)]
        avg=lambda k:mean([x[k] for x in part]) if part else None
        return dict(n=len(part),green=sum(x['r']<0 for x in part),up=sum(x['r']>0 for x in part),sealed=sum(x['h']>0 for x in part),
                    heavy=sum(x['r']<=-5 for x in part),down=sum(x['down'] for x in part),
                    premium=avg('r'),open=avg('open'),intra=avg('intra'))
    groups={k:group(f) for k,f in [('昨日涨停',lambda x:x['y']>0),('昨日首板',lambda x:x['y']==1),('昨日二板',lambda x:x['y']==2),
        ('昨日三板及以上',lambda x:x['y']>=3),('昨日炸板',lambda x:x['y']==0),('昨日跌停',lambda x:x['y']==-1),
        ('今日炸板',lambda x:x['failed']),('今日跌停',lambda x:x['down']),('今日涨停',lambda x:x['h']>0),
        ('今日首板',lambda x:x['h']==1),('盘中撬板',lambda x:x['recover']),('大幅回落',lambda x:x['dd']<=-8),
        ('高位断板',lambda x:x['y']>=2 and not x['h']),('弱转强',lambda x:x['open']<=0 and x['h']>0),
        ('强转弱',lambda x:x['open']>=3 and x['r']<=-3),('20厘米涨停',lambda x:x['board']==20 and x['h']>0)]}
    return dict(day=date,prior=ref['day'],n=n,groups=groups,pool=sorted(pool,key=lambda v:(-v['h'],-v['y'],-v['amt'])))
if __name__=='__main__':baseline()
