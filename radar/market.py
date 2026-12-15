"""Read date-partitioned public daily quotes. Cache raw rows outside the distribution."""
from pathlib import Path
import io,csv,time,json,requests,datetime as dt,sys,gzip,collections
from zoneinfo import ZoneInfo
base=Path(__file__).resolve().parent
temp=base.parent/'full-market'
temp.mkdir(exist_ok=True)
calendar=[x[0] for x in json.loads((base/'cache/sh000001.json').read_text())[2]]
def dest(day):return temp/(day+'.csv.gz')
def historical(day):
    f=dest(day)
    if f.exists():return
    key=day.replace('-','')
    url='https://money-tree.eyunzhu.com/daily_kline/date/'+key+'.csv'
    resp=requests.get(url,timeout=16)
    resp.raise_for_status()
    assert resp.content.startswith(b'symbol,trade_date') and resp.content.count(b'\n')>=4650, (day,len(resp.content),resp.content[:42])
    assert key.encode() in resp.content[:180]
    f.write_bytes(gzip.compress(resp.content,compresslevel=2))
def rows(day):
    with gzip.open(dest(day),'rt',encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
def aggregate():
    days=calendar[-(int(sys.argv[2]) if len(sys.argv)>2 else 42):-1][::-1]
    fails=[];t=time.time();last=0
    for i,day in enumerate(days):
        if dest(day).exists():continue
        time.sleep(max(0,last+24-time.time()))
        last=time.time()
        try:historical(day)
        except Exception as e:
            fails.append(day);print('missing',day,str(e)[:125],flush=True)
            if isinstance(e,requests.exceptions.HTTPError) and e.response.status_code==429:break
            if len(fails)>8 and len(fails)/(i+1)>.3:break
        if i%40==0:print(day,i+1,len(fails),round(time.time()-t),flush=True)
        if time.time()-t>0 and not dest(day).exists():time.sleep(.6)
    print('missing total',len(fails),fails[:20])
def current():
    y=calendar[-2];d=calendar[-1]
    historical(y)
    pool=[r['symbol'] for r in rows(y)]
    print(y,len(pool),collections.Counter(k[-2:] for k in pool),flush=True)
    result={}; bad=[]
    for i in range(0,len(pool),70):
        sl=pool[i:i+70]
        syms=','.join(s[-2:].lower()+s[:6] for s in sl)
        try:
            response=requests.get("https://qt.gtimg.cn/q="+syms,timeout=7)
            response.raise_for_status()
            for l in response.content.decode('gb18030','replace').splitlines():
                a=l.split('~')
                if len(a)<40 or len(a[30])<14 or a[30][:8]!=d.replace('-','') or not a[6].isdigit() or float(a[6])<=0:continue
                try:result[a[2]]=[a[1],a[30],float(a[32]),float(a[3]),float(a[4]),float(a[5]),float(a[33]),float(a[34])]
                except ValueError:pass
        except Exception as e:bad.append((i,str(e)[:60]))
        if i%1050==0:print(i,len(result),flush=True)
        time.sleep(.12)
    print('received',len(result),bad[:6], 'missing',[s for s in pool if s[:6] not in result][:18],flush=True)
    if len(result)>4500:
        (temp/(d+'-live.json')).write_text(json.dumps(result,ensure_ascii=False))
        print(result.get('000158'),result.get('002685'),sum(x[2]>0 for x in result.values()))
def inspect():
    for d in [calendar[-2],calendar[-3],calendar[-10],calendar[-120],calendar[-251],calendar[-472]]:
        historical(d)
        q=rows(d)
        print(d,len(q),len(set(x['symbol'] for x in q)),collections.Counter(x['symbol'][-2:] for x in q),[len([x for x in q if float(x['pct_chg'] or '0')*p>=5]) for p in (1,-1)],sum(float(x['pct_chg'] or 0)>0 for x in q))
if __name__=='__main__':{'hist':aggregate,'now':current,'inspect':inspect}[sys.argv[1]]()
