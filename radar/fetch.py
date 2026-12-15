"""下载公开报价并保留每个来源的原始口径。python fetch.py，默认滚动取近 650 日。"""
import requests, time, json, sys, datetime as dt
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo
root=Path(__file__).resolve().parent
cache=root/'cache'
cache.mkdir(exist_ok=True)
themes={r.split()[0]:r.split()[1:] for r in """华为算力 000158 002261 600410 600839 000034 002197 600797 002642 002771 000409
算力硬件 000977 603019 688256 688041 601138 000066 000938 002371
AI软件 300033 300418 300229 300624 002230 601360 002229 300339
机器人 603667 003021 002031 300278 603119 601689 002747 002050 002685 603370
半导体 600171 002077 600877 300046 688981 603986 600584 688012 688008
光通信 300308 300502 300394 002281 300548 002463 601869 300570
商业航天 600118 601698 600879 600343 002025 600316 600893 600765
低空经济 000099 002085 002023 300900 002097 002465 600501 000768
新能源车 002594 000625 601127 600418 600733 000957 600066 601633
锂电 300750 300014 002460 002466 002812 002074 300073 002709
光伏 601012 600438 300274 688599 002459 002865 300763 688223
稀土有色 600111 000831 600392 603799 601899 600362 601600 000630
电力 600719 600396 605011 600900 600011 600795 000993 001896
零售餐饮 000721 601933 600859 600693 600827 000759 002697 600258 605179
创新药 600276 300759 688180 688235 000963 300347 603259 688266
大金融 300059 600030 300085 601099 601688 601211 600837 601318 600036
银行 601398 601288 601939 601988 601328 600919 601166 000001
地产 000002 600048 600383 001979 600657 600376 600606 600895
液冷电源 002837 002851 002335 300442 002518 300499 002364 002837
煤炭石油 601088 600188 601225 601898 601857 600028 600938 600985""".replace(' 002837\n',' 300870\n').replace(' 600837 ',' 600958 ').replace(' 002371',' 000021').splitlines()}
codes=list(dict.fromkeys(sum(themes.values(),[])))
indices=['sh000001','sz399001','sz399006','sh000300','sh000688','sh000852','sh000905']
def sym(s):return s if len(s)>6 else ('sh' if s[0]=='6' else 'sz')+s
def em(s):
    c=sym(s)
    return str(int(c[:2]=='sh'))+'.'+c[2:]
def get(url):
    r=requests.get(url,timeout=8)
    r.raise_for_status()
    return r.json()
def dump(file,d):
    p=cache/(file+'.json')
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    tmp.replace(p)
def read(s):return json.loads((cache/(s+'.json')).read_text(encoding='utf8'))
def fetch(s):
    if 'resume' in sys.argv and (cache/(s+'.json')).exists():return
    c=sym(s)
    for attempt in range(3):
        try:
            if attempt==0:
                j=get('https://push2his.eastmoney.com/api/qt/stock/kline/get?secid='+em(s)+'&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=0&lmt=650&end=20500101')['data']
                rows=[r.split(',') for r in j['klines']]
                z=[[r[0],float(r[2]),float(r[8]),float(r[6])/1e8] for r in rows]
                name,source=j['name'],'东财'
            else:
                j=get('https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param='+c+',day,,,640,hfq')['data'][c]
                rows=j.get('hfqday',j.get('day'))
                name,source=j['qt'][c][1],'腾讯'
                z=[[b[0],float(b[2]),round((float(b[2])/float(a[2])-1)*100,3),float(b[5])*float(b[2])/1e6] for a,b in zip(rows,rows[1:])]
            assert len(z)>4 and z[-1][0]>=dt.date.today().__sub__(dt.timedelta(days=15)).isoformat()
            dump(s,[name,source,z]);return
        except Exception as err:
            if attempt==2:print('未取得',s,str(err)[:60],flush=True)
            time.sleep(.4)
def snapshot():
    for s in ['000158','002685','002261','600410','600839']:
        try:
            j=get('https://push2his.eastmoney.com/api/qt/stock/trends2/get?fields1=f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13,f14,f15,f16,f17&fields2=f51,f52,f53,f54,f55,f56,f57,f58&iscr=0&ndays=5&secid='+em(s))['data']
            dump('m'+s,[j['preClose'],[r.split(',') for r in j['trends']]])
        except Exception as e:print(s,str(e)[:50])
    try:
        j=get('https://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&secids=1.000001,0.399001,0.899050&fields=f2,f3,f6,f14,f104,f105,f106,f124')['data']['diff']
        if len(j)==3:dump('breadth',j)
    except Exception as e: print('breadth',str(e)[:70])
    quotes={}
    for i in range(0,len(codes+indices),60):
        ids=','.join(map(sym,(indices+codes)[i:i+60]))
        lines=requests.get('https://qt.gtimg.cn/q='+ids,timeout=10).content.decode('gb18030',errors='replace').splitlines()
        for line in lines:
            f=line.split('~')
            if len(f)<40 or len(f[30])<14:continue
            s=line.split('=')[0][2:]
            if s not in indices:s=s[2:]
            try:quotes[s]=[f[1],f[30],float(f[3]),float(f[32]),float(f[37])/10000]
            except ValueError:pass
    assert len(quotes)>len(codes)*.95
    dump('quote',quotes)
    print('盘中',len(quotes),quotes['000158'],quotes['sh000001'])
if __name__=='__main__':
    if 'snap' not in sys.argv:
        with ThreadPoolExecutor(4) as pool:list(pool.map(fetch,indices+codes))
    snapshot()
    from collections import Counter
    print(len(codes),Counter((read(s)[1],read(s)[2][-1][0]) for s in indices+codes if (cache/(s+'.json')).exists()))
