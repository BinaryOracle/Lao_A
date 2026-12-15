"""Update an intraday snapshot. The existing daily history sets the reference trading date."""
from fetch import root,read,dump,indices,codes,sym,get,dt,ZoneInfo,requests,ThreadPoolExecutor
from prepare import panel
import pandas as pd
import json, time
TZ=ZoneInfo('Asia/Shanghai')
focus=['000158','002685','002261','600410','600839','600797']
def quotes(syms):
    for retry in range(3):
        try:
            reply=requests.get('https://qt.gtimg.cn/q='+','.join(syms),timeout=10)
            reply.raise_for_status()
            out={}
            for line in reply.content.decode('gb18030','replace').splitlines():
                x=line.split('~')
                if len(x)<49 or len(x[30])!=14:continue
                try:
                    s=line.split('=')[0][2:]
                    k=s if s in indices else x[2]
                    if float(x[6])<=0 or float(x[4])<=0 or float(x[5])<=0:continue
                    out[k]=[x[1],x[30],float(x[3]),float(x[32]),float(x[37])/10000,
                            float(x[4]),float(x[5]),float(x[33]),float(x[34]),
                            float(x[47] or -1),float(x[48] or -1)]
                except (ValueError,IndexError):continue
            if not out:raise ValueError('no data')
            time.sleep(.12)
            return out
        except Exception:
            time.sleep(.5+retry)
    raise RuntimeError('报价批次缺失')
def boards(t):
    base='https://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=100&np=1&fltt=2&invt=2&fid=f3&fields=f12,f14,f3,f104,f105,f106,f128,f140,f124&fs=m:90+t:'+str(t)+'+f:!50&po='
    items={}
    for direction in ('1','0'):
        try:
            for x in get(base+direction)['data']['diff']:
                stamp=dt.datetime.fromtimestamp(x['f124'],TZ)
                if stamp.strftime('%Y%m%d')!=target or not isinstance(x['f3'],(float,int)):continue
                items[x['f12']]=[x['f14'],x['f3'],x['f104'],x['f105'],x['f128'],stamp.strftime('%H:%M'),x['f12']]
        except Exception as err:print('概念榜缺页',str(err)[:80])
    return sorted(items.values(),key=lambda a:-a[1])
def minute(s):
    obj=get('https://web.ifzq.gtimg.cn/appstock/app/minute/query?code='+sym(s))['data'][sym(s)]['data']
    assert obj['date']==target
    return [[date+' '+x[:2]+':'+x[2:4],None,float(x.split()[1])] for x in obj['data'] if x[:4]>='0930']
date=read('sh000001')[2][-1][0]
target=date.replace('-','')
def update():
    wide=pd.read_csv(root/'wide-tail.csv.gz',dtype={'code':str})
    assert wide.date.max()==date
    syms=[('bj' if c[0] in '489' else 'sh' if c[0]=='6' else 'sz')+c for c in sorted(set(wide.code)|set(codes))]
    last=quotes(indices)
    assert last['sh000001'][1][:8]==target,'请先补齐新交易日的历史行情'
    q={}
    with ThreadPoolExecutor(4) as ex:
        for piece in ex.map(quotes,[syms[i:i+65] for i in range(0,len(syms),65)]):q.update(piece)
    # Refresh the observed 167 stocks and benchmarks together, near the end of the sweep.
    for i in range(0,len(codes),60):q.update(quotes(list(map(sym,codes[i:i+60]))))
    q.update(quotes(indices))
    q={k:v for k,v in q.items() if v[1][:8]==target}
    assert len(q)>len(syms)*.98 and all(k in q for k in indices+focus)
    stamp=q['sh000001'][1]
    times=sorted(v[1][8:14] for v in q.values())
    print('采集',len(q),times[0],times[round(len(times)*.01)],times[-1],q['000158'],q['600797'],flush=True)
    # Avoid mixing previous-session values and incomplete suspended stocks.
    fresh=pd.DataFrame([[date,k,x[3],round((x[2]/x[6]-1)*100,4),round((x[2]/x[7]-1)*100,4)] for k,x in q.items() if k not in indices and x[7]>0],
                     columns=['date','code','r','intra','dd'])
    files={}
    for label in ['wide','long']:
        a=pd.read_csv(root/(label+'-tail.csv.gz'),dtype={'code':str})
        pool=set(json.loads((root/'universe.json').read_text())) if label=='long' else set(wide.code)
        tail=pd.concat([a[a.date<date],fresh[fresh.code.isin(pool)]]).sort_values(['date','code'])
        row=panel(tail.set_index(['date','code'])).loc[date]
        old=pd.read_csv(root/(label+'.csv'),index_col=0)
        assert old.index[-1]==date and row.n>=old.n.iloc[-2]*.975
        old.loc[date]=row
        for c in old:
            if old[c].notna().all() and (old[c]%1==0).all():old[c]=old[c].astype(int)
        print(label,row[['n','up','dn','w','l','strong','reverse','more','weak','sink','sink5']].to_dict())
        files[label]=(tail,old)
    mins={}
    for s in focus:
        try:mins[s]=minute(s)
        except Exception:
            prior=read('m'+s)[1]
            mins[s]=[x for x in prior if x[0].startswith(date)]
            if not mins[s]:raise
            print(s,'保留最近分钟',mins[s][-1][0])
    extra=dict(day=date,clock=[times[0],times[round(len(times)*.01)],times[-1]],quotes={s:q[s] for s in codes if s in q},
               concepts=boards(3),industries=boards(2))
    print('东财概念',extra['concepts'][:6],extra['concepts'][-5:],'行业',extra['industries'][:5])
    from ladder import build
    extra['board']=build(q,date)
    if (root/'cache/extra.json').exists():
        old=read('extra')
        if old['day']==date and old.get('board'):
            extra['previousQuote']={k:old['quotes'][k] for k in focus}
            before={v['s']:v for v in old['board']['pool']}
            for v in extra['board']['pool']:
                x=before.get(v['s'],{})
                if x.get('first'):
                    for k in ['first','times','lastSeal']:v[k]=x.get(k)
                    v['back']=bool(x.get('back') and v['h'])
                    v['observed']=x.get('observed',old['clock'][-1][:4])
            for k in ['industries','concepts']:
                if not extra[k]:extra[k]=old.get(k,[])
    for label,(tail,old) in files.items():
        tail.to_csv(root/(label+'-tail.csv.gz'),index=False)
        old.to_csv(root/(label+'.csv'),index_label='day')
    for s,rows in mins.items():
        prev=read('m'+s)[1] if (root/'cache'/('m'+s+'.json')).exists() else []
        dump('m'+s,[q[s][5],[x for x in prev if x[0][:10]<date]+[x for x in rows if x[0][11:].replace(':','')<=stamp[8:12]]])
    dump('quote',{k:v[:5] for k,v in q.items() if k in indices+codes})
    dump('extra',extra)
if __name__=='__main__':update()
