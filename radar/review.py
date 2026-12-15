"""Enrich observed limit events with independently sampled minute paths."""
from refresh import date,minute,target,boards
from fetch import read,dump,ThreadPoolExecutor,root
import json,time
def run():
    e=read('extra')
    cached=root/'cache/industry.json'
    if not e['concepts']:e['concepts']=boards(3)
    if not e['industries']:e['industries']=boards(2)
    if e['concepts'] and e['industries']:
        dump('industry',dict(day=date,concepts=e['concepts'],industries=e['industries']))
    elif cached.exists() and read('industry')['day']==date:
        history=read('industry')
        for k in ['concepts','industries']:
            if not e[k]:e[k]=history[k]
    limit=e['clock'][-1][:4]
    stocks=e['board']['pool']
    try:minute('000158')
    except Exception:
        print('分钟服务暂不可用，保留已有路径')
        dump('extra',e)
        return
    def trace(p):
        if not p['h'] and not p['failed']:return
        try:
            data=[(t[-5:],v) for t,_,v in minute(p['s']) if t[-5:].replace(':','')<limit]
            if len(data)<10:return
            at_top=max(x[1] for x in data)
            # Exact limit prices are retained from the same quote batch.
            price=p.get('ceiling')
            if not price or at_top!=price:return
            hits=[i for i,(_,v) in enumerate(data) if v==price]
            starts=[j for j in hits if j==0 or data[j-1][1]<price]
            p.update(first=data[hits[0]][0],lastSeal=data[starts[-1]][0],times=len(starts),observed=limit,
                     back=bool(p['h'] and len(starts)>1 and data[-1][1]==price))
        except Exception:return
        finally:time.sleep(.15)
    with ThreadPoolExecutor(3) as pool:list(pool.map(trace,stocks))
    print('复核',len(e['concepts']),len(e['industries']),sum('first' in x for x in stocks),[x['name'] for x in stocks if x.get('back')])
    dump('extra',e)
if __name__=='__main__':run()
