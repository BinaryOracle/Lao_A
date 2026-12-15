"""Follow the original leader, the same three capacity names and other members after a break."""
from statistics import mean,median
from pathlib import Path
import json,math
def measure(d):
    found=[]
    for k,seq in d['cycle'].items():
        last=-99
        for i,v in enumerate(seq):
            if v['tag']!='龙头补跌' or i-last<5:continue
            last=i
            if i+5>d['endFull']: continue
            leader=v['leader']
            cap=d['ts'][k][i][6]
            rest=[s for s in d['themes'][k] if s!=leader and s not in cap]
            def path(s):
                vals=d['rets'][s][i+26:i+31]
                if len(vals)!=5 or None in vals:return
                return [100*(math.prod(1+b/100 for b in vals[:j])-1) for j in range(1,6)]
            a={s:path(s) for s in d['themes'][k]}
            if not all(a.values()):continue
            def basket(group):
                return [round(mean(a[s][j] for s in group),4) for j in range(5)]
            found.append(dict(i=i,k=k,date=v['day'],end=seq[i+5]['day'],s=leader,cap=cap,
                prior=bool(i and seq[i-1]['tag']=='中军掉队' and seq[i-1]['leader']==leader),
                gap=v['gap'],fall=v['leadR'],leader=basket([leader]),middle=basket(cap),rest=basket(rest),group=basket(d['themes'][k])))
    return sorted(found,key=lambda v:v['date'])
if __name__=='__main__':
    z=measure(json.loads((Path(__file__).parent/'radar.json').read_text()))
    for y in ['2025','2026','']:
        q=[x for x in z if x['date'].startswith(y)]
        for name,sub in [('全部',q),('中军先行', [x for x in q if x['prior']]),('次日中军和其余股同涨',[x for x in q if x['middle'][0]>0 and x['rest'][0]>0]),('其余',[x for x in q if x['middle'][0]<=0 or x['rest'][0]<=0])]:
            print(y,name,len(sub),len({x['date'] for x in sub}))
            if not sub:continue
            for k in ['leader','middle','rest','group']:
                vals=([x[k][j] for x in sub] for j in [0,2,4])
                print(k, [(round(median(v),2),sum(b>0 for b in v)) for v in vals])
            print('D+1 to D+5', round(median(100*((100+x['group'][4])/(100+x['group'][0])-1) for x in sub),2),sum(x['group'][4]>x['group'][0] for x in sub))
            if name=='中军先行':print([(x['date'],x['k'],x['s']) for x in sub])
        print('old bounce without durability',sum(x['leader'][0]>0 for x in q),sum(x['leader'][0]>0 and x['leader'][4]<=0 for x in q))
