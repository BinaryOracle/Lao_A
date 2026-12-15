"""As-of minute breadth for fixed theme groups, market gap samples and yesterday's boards."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import time,requests,gzip,json,re,sys
from statistics import mean,median
from decimal import Decimal,ROUND_HALF_UP
ROOT=Path(__file__).resolve().parent
B=json.loads((ROOT/'radar.json').read_text())
day=B['extra']['day'];target=day.replace('-','')
folder=ROOT.parent/'study'/('intraday-'+day)
folder.mkdir(exist_ok=True)
out=ROOT/'intraday.json'
def minute(c):
    file=folder/(c+'.json')
    if file.exists():return
    sym=('sh' if c[0]=='6' else 'sz')+c
    for retry in range(3):
        try:
            r=requests.get('https://web.ifzq.gtimg.cn/appstock/app/minute/query',params={'code':sym},timeout=10)
            if r.status_code in [403,429]:return
            q=r.json()['data'][sym]['data']
            if q['date']!=target:return
            data={x[:4]:float(x.split()[1]) for x in q['data'] if x[:4]>='0930'}
            if data:file.write_text(json.dumps(data))
            time.sleep(.16)
            return
        except Exception:time.sleep(retry+1)
def getmarket():
    path=folder/'closing.json.gz'
    if path.exists():return json.load(gzip.open(path))
    files=sorted((ROOT.parent/'panels').glob(target+'*.json.gz'))
    syms=[('sh' if c.startswith('6') else 'sz')+c for c in json.load(gzip.open(files[-1])) if c.startswith(('00','30','60','68'))]
    from refresh import quotes
    a={}
    with ThreadPoolExecutor(3) as pool:
        for piece in pool.map(quotes,[syms[j:j+64] for j in range(0,len(syms),64)]):a.update(piece)
    a={c:q for c,q in a.items() if q[1][:8]==target and q[1][8:12]>='1500'}
    print('quotes',len(a),len(syms),flush=True)
    assert len(a)>len(syms)*.98
    with gzip.open(path,'wt') as f:json.dump(a,f)
    return a
def acceptable(c,q):
    if re.search(r'^([*＊]?ST|N|C|退)|退市|退$',q[0],re.I):return False
    if not q[9]>q[5]>q[10]>0 or q[4]<=0:return False
    p=round(q[5]*100);r=20 if c[:2] in ('30','68') else 10
    return (p*(100+r)+50)//100==round(q[9]*100) and (p*(100-r)+50)//100==round(q[10]*100)
def build():
    market=getmarket()
    universe={c:q for c,q in market.items() if acceptable(c,q)}
    mismatch=[c for c,q in B['extra']['quotes'].items() if c not in market or any(q[i]!=market[c][i] for i in [2,5,6])]
    print('checks',len(universe),mismatch[:5],flush=True)
    assert not mismatch
    cap=[c for c,q in universe.items() if q[6]==q[9]]
    op=[c for c,q in universe.items() if q[6]<q[9] and q[6]*100>=q[5]*103-1e-8]
    prev=[p['s'] for p in B['extra']['board']['pool'] if p['y']>0 and p['s'] in universe]
    wanted=sorted(set(B['names'])|set(prev)|set(op)|set(cap))
    with ThreadPoolExecutor(3) as t:list(t.map(minute,wanted))
    minutes={}
    for c in wanted:
        f=folder/(c+'.json')
        if not f.exists():continue
        v=json.load(open(f));q=market[c]
        if v.get('1500')!=q[2] or v.get('0930')!=q[6]:continue
        minutes[c]=v
    times=['0930','0945','1000','1030','1130','1330','1430','1500']
    print('coverage',len(minutes),len(wanted),'missing',set(wanted)-set(minutes),flush=True)
    def pathway(codes,cap_codes=(),lead=''):
        rows=[]
        for t in times:
            current={c:(market[c][6] if t=='0930' else market[c][2] if t=='1500' else minutes.get(c,{}).get(t)) for c in codes}
            current={c:v for c,v in current.items() if v}
            pct={c:100*(v/market[c][5]-1) for c,v in current.items()}
            intra={c:100*(v/market[c][6]-1) for c,v in current.items()}
            safe=lambda a:round(mean(a),4) if a else None
            vals=[pct[c] for c in cap_codes if c in pct]
            rows.append(dict(t=t,n=len(current),r=safe(list(pct.values())),intra=safe(list(intra.values())),cap=safe(vals),capN=len(vals),lead=pct.get(lead),
                up=sum(r>0 for r in pct.values()),red=sum(r<0 for r in intra.values()),back=sum(r<=0 for r in pct.values()),loss=sum(r<=-3+1e-8 for r in intra.values()),
                diff=sum(pct[c]>0 and intra[c]<0 for c in current),above=sum(r>0 for r in intra.values()),sealed=sum(v==market[c][9] for c,v in current.items())))
        return rows
    groups={}
    for theme,cs in B['themes'].items():
        leader,capacity=B['ts'][theme][-1][5:7]
        groups[theme]=pathway(cs,capacity,leader)
    data=dict(day=day,n=len(universe),times=times,quoted=[min(v[1][8:] for v in market.values()),max(v[1][8:] for v in market.values())],
        all=len(wanted),valid=len(minutes),themes=groups,gap=pathway(op),openingCap=pathway(cap),previous=pathway(prev),
        examples={c:dict(name=market[c][0],pc=market[c][5],pts=[market[c][6] if t=='0930' else market[c][2] if t=='1500' else minutes.get(c,{}).get(t) for t in times]) for c in ['000158','002685','600797','603370','300278','600171','002261','600410']})
    def roster(codes):
        def row(c):
            q=market[c]
            return dict(s=c,name=q[0],gap=round(100*(q[6]/q[5]-1),4),r=round(100*(q[2]/q[5]-1),4),
                 intra=round(100*(q[2]/q[6]-1),4),sealed=q[2]==q[9],prior=c in prev)
        return sorted([row(c) for c in codes],key=lambda x:x['intra'])
    data['rosters']={'gap':roster(op),'openingCap':roster(cap),'previous':roster(prev)}
    print('gap',data['gap'],flush=True)
    out.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False))
if __name__=='__main__':build()
