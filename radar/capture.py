"""One independent, timestamped market observation. Keep raw batches outside the dashboard."""
import json, time, datetime, gzip, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo
from fetch import codes, indices, sym
from refresh import quotes, root, date
import pandas as pd
TZ=ZoneInfo("Asia/Shanghai")
path=root.parent/'panels'
path.mkdir(exist_ok=True)
def take():
    wide=pd.read_csv(root/'wide-tail.csv.gz',dtype={'code':str})
    symbols=sorted(set(wide.code)|set(codes))
    syms=[('bj' if x[0] in '489' else 'sh' if x[0]=='6' else 'sz')+x for x in symbols]
    check=quotes(indices)
    day=check['sh000001'][1][:8]
    assert day==datetime.datetime.now(TZ).strftime('%Y%m%d'),day
    q={}
    batches=[syms[i:i+65] for i in range(0,len(syms),65)]
    with ThreadPoolExecutor(4) as ex:
        for part in ex.map(quotes,batches):q.update(part)
    for i in range(0,len(codes),60):
        q.update(quotes([sym(s) for s in codes[i:i+60]]))
    q.update(quotes(indices))
    q={k:v for k,v in q.items() if v[1].startswith(day)}
    stamp=q['sh000001'][1]
    stamps=sorted(v[1][8:] for v in q.values())
    assert len(q)>.975*len(syms) and all(s in q for s in indices)
    name=path/(stamp+'.json.gz')
    tmp=name.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(json.dumps(q,ensure_ascii=False,separators=(',',':')).encode()))
    tmp.replace(name)
    print(name.name,len(q),stamps[0],stamps[len(stamps)//100],stamps[-1],sum(v[3]>0 for k,v in q.items() if len(k)==6))
    print([(q[s][0],q[s][1],q[s][3]) for s in ('000158','600797','002685','603370','600719','000721') if s in q])
if __name__=='__main__':take()
