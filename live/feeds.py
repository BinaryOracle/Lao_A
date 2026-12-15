"""Bounded public feed requests. Times in Asia/Shanghai unless explicitly marked."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import json
import re
import time
import requests

TZ = ZoneInfo("Asia/Shanghai")
INDICES = ["sh000001","sz399001","sz399006","sh000300","sh000688","sh000852","sh000905"]
FEED = "https://qt.gtimg.cn/q="
SESSION = "https://www.szse.cn/api/report/exchange/onepersistenthour/monthList"
TOPICS = "https://push2.eastmoney.com/api/qt/clist/get"


def now():
    return datetime.now(TZ)


def request(url, params=None, quote=False):
    res=requests.get(url,params=params,timeout=(3,5))
    res.raise_for_status()
    return res.content.decode("gb18030","replace") if quote else res.json()


def sessions(date):
    rows=[]
    day=datetime.fromisoformat(date)
    for dt in (day.replace(day=1)-timedelta(days=1),day):
        rows.extend(request(SESSION,{"month":dt.strftime("%Y-%m")})["data"])
    if not any(x["jyrq"]==date and str(x["jybz"]) in ("0","1") for x in rows):
        raise ValueError("交易日历不完整")
    dates=sorted({x["jyrq"] for x in rows if str(x["jybz"])=="1" and x["jyrq"]<=date})
    if len(dates)<3:
        raise ValueError("交易日序列过短")
    return dates[-3:]


def symbol(c):
    return ("bj" if c[0] in "489" else "sh" if c[0]=="6" else "sz")+c


def batch(symbols, day, auction):
    q={}
    for attempt in range(2):
        try:
            text=request(FEED+",".join(symbols),quote=True)
            for line in text.splitlines():
                a=line.split("~")
                if len(a)<49 or len(a[30])!=14 or a[30][:8]!=day or a[30][8:12]<'0925':
                    continue
                sym=line.split("=")[0][2:]
                try:
                    last,pc,op,hi,lo,amt,up,dn=[float(a[i] or 0) for i in (3,4,5,33,34,37,47,48)]
                    if op<=0 or pc<=0 or last<=0 or (not auction and min(hi,lo)<=0):
                        continue
                    code=sym if sym in INDICES else a[2]
                    if auction:
                        last=hi=lo=op
                    q[code]=[a[1],a[30],last,round((op/pc-1)*100,2) if auction else float(a[32]),
                             amt/10000,pc,op,hi,lo,up,dn]
                except (ValueError,IndexError):
                    continue
            if q:
                break
        except requests.RequestException:
            if attempt:break
            time.sleep(.25)
    return q


def quotes(seed,date,auction=False):
    day=date.replace("-","")
    names=sorted(set(seed["codes"])|set(seed["names"]))
    syms=[symbol(c) for c in names]
    def get(a):
        return batch(a,day,auction)
    q={}
    with ThreadPoolExecutor(4) as pool:
        for part in pool.map(get,[syms[i:i+85] for i in range(0,len(syms),85)]):
            q.update(part)
    n=len(q)
    if n<len(syms)*(.90 if auction else .97):
        raise ValueError(f"今日有效报价 {n}/{len(syms)}，等待下一轮")
    if not auction:
        q.update(get(INDICES))
        if any(c not in q for c in INDICES):
            raise ValueError("同日指数尚未齐备")
    clocks=sorted(q[c][1][8:14] for c in q if c not in INDICES)
    middle=clocks[len(clocks)//2]
    t=now()
    hm=t.strftime("%H%M")
    if date==t.date().isoformat():
        stamp=datetime.strptime(day+middle,"%Y%m%d%H%M%S").replace(tzinfo=TZ)
        if stamp>t+timedelta(seconds=60):
            raise ValueError("行情时间超前")
        if auction and (middle>="093000" or hm>="0930"):
            raise ValueError("已超出集合竞价时段")
        if "0933"<=hm<"1130" and middle>="113000" or "1300"<=hm<"1500" and middle>="150000":
            raise ValueError("行情时点与交易阶段不符")
        if "1132"<=hm<"1300" and middle<"113000":
            raise ValueError("午间报价尚未到齐")
    if date==t.date().isoformat() and not auction:
        if hm>="1502" and middle<"150000":
            raise ValueError("收盘价尚未到齐")
        if ("0933"<=hm<="1131" or "1303"<=hm<="1500"):
            age=(t-datetime.strptime(day+middle,"%Y%m%d%H%M%S").replace(tzinfo=TZ)).total_seconds()
            if age>180 or age< -90:
                raise ValueError("行情时间与当前交易时刻不符")
    return q,[clocks[0],middle,clocks[-1]]


def boards(date):
    def query(k):
        rows=request(TOPICS,dict(pn=1,pz=40,np=1,fltt=2,invt=2,po=1,fid="f3",
             fields="f12,f14,f3,f104,f105,f106,f128,f140,f124",fs=f"m:90+t:{k}+f:!50"))["data"]["diff"]
        out=[]
        for x in rows:
            ts=datetime.fromtimestamp(x["f124"],TZ)
            if str(ts.date())==date and isinstance(x["f3"],(float,int)):
                out.append(dict(name=x["f14"],pct=x["f3"],up=x["f104"],down=x["f105"],
                                leader=x["f128"],time=ts.strftime("%H:%M")))
        return out[:10]
    return dict(concepts=query(3),industries=query(2))


def world():
    r=request(FEED+"us.DJI,us.IXIC,us.INX,usSOXX,usNVDA,hkHSI",quote=True)
    return [dict(name=x[1],pct=float(x[32]),time=x[30].replace("/","-")[:16],
                 zone="香港" if x[0].startswith("v_hk") else "美东")
            for x in (v.split("~") for v in r.splitlines()) if len(x)>32 and x[32]]


def news(t):
    r=request("https://np-weblist.eastmoney.com/comm/web/getFastNewsList",dict(
        client="web",biz="web_724",fastColumn=102,pageSize=100,sortEnd="",req_trace=1))
    out=[]
    for x in r["data"]["fastNewsList"]:
        stamp=x["showTime"][:19]
        if (t-timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")<=stamp and stamp<=t.strftime("%Y-%m-%d %H:%M:%S"):
            if not re.fullmatch(r"\d+",str(x["code"])):continue
            out.append(dict(time=stamp,title=(x.get("title") or x.get("summary") or "")[:115],
                            url="https://finance.eastmoney.com/a/"+str(x["code"])+".html"))
    return out


def notices(t,watch):
    result={}
    for page in range(1,4):
        r=request("https://np-anotice-stock.eastmoney.com/api/security/ann",
                  dict(sr=-1,page_size=100,page_index=page,ann_type="A",
                       begin_time=str((t-timedelta(days=2)).date()),end_time=str((t+timedelta(days=2)).date())))
        for x in r["data"]["list"]:
            stamp=max((x.get(k) or "")[:19] for k in ["display_time","eiTime"])
            title=x.get("title") or ""
            if not stamp or not ((t-timedelta(hours=36)).strftime("%Y-%m-%d %H:%M:%S")<=stamp<=t.strftime("%Y-%m-%d %H:%M:%S")):
                continue
            codes=[v["stock_code"] for v in x.get("codes",[]) if v.get("stock_code")]
            if not codes or not re.fullmatch("AN[0-9]+",x["art_code"]):continue
            hit=next((c for c in codes if c in watch),None)
            if not hit and not re.search("异常波动|风险提示|重大合同|中标|业绩预告|停牌|重组|立案|减持|回购|澄清",title):continue
            code=hit or codes[0]
            result[x["art_code"]]=dict(time=stamp,title=title[:110],code=code,tracked=bool(hit),
                       url=f'https://data.eastmoney.com/notices/detail/{code}/{x["art_code"]}.html')
        if len(r["data"]["list"])<100:break
    return sorted(result.values(),key=lambda z:(z["tracked"],z["time"]),reverse=True)[:20]


def context(date,watch,with_boards=True):
    t=now()
    sources={"world":world,"news":lambda:news(t),"notices":lambda:notices(t,watch)}
    if with_boards:sources["boards"]=lambda:boards(date)
    result={"time":t.isoformat(timespec="seconds"),"missing":[]}
    with ThreadPoolExecutor(4) as pool:
        tasks={k:pool.submit(fn) for k,fn in sources.items()}
        for k,task in tasks.items():
            try:
                v=task.result()
                if not v or (k=="boards" and not v["concepts"]):raise ValueError()
                result[k]=v
            except Exception:
                result["missing"].append(k)
    return result
