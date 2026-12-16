"""A single service owns scheduling, the quote cache and the model job queue."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import gzip
import threading
import time
import os
import json
import hashlib
import logging
import socket

from feeds import now, quotes, context, sessions
from engine import evaluate, events
from intraday import MinuteBook
from analyst import assess, assess_intraday, score, board_summary

STATE=Path(os.getenv("LIVE_STATE","/var/lib/lao-a-live"))
PUBLIC=Path(os.getenv("PUBLIC_DIR","/var/www/lao-a"))
SLOTS={"08:30":"盘前预判","09:25":"开盘竞价","09:35":"开盘验证","10:00":"早盘研判",
       "11:30":"午间复盘","13:30":"午后研判","14:30":"尾盘预判","15:05":"收盘复盘",
       "17:37":"龙虎榜复盘","21:30":"次日推演"}
LOCK=threading.RLock()
SCAN=threading.Lock()
MODEL=ThreadPoolExecutor(1)
BUSY=""
REFRESH=""
ERROR=""
FAIL=""
LATEST=None
HISTORY=[]
CONTROL={}
CAL={}
LAST=""
MANUAL=0.
CACHED=b'{}'
STATE_TAG='"empty"'
MINUTES=None
INTRADAY_ANALYSIS=None
INTRADAY_PLOT=b"{}"


def dump(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()


def store(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    data=dump(obj)
    if path.suffix==".gz":data=gzip.compress(data,compresslevel=3)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def read(path,default=None):
    if not path.exists():return default
    data=path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix==".gz" else data)


def session(t):
    d=str(t.date())
    if d not in CAL:
        try:
            CAL[d]=sessions(d)
            store(STATE/"calendar.json",dict(day=d,dates=CAL[d]))
        except Exception:
            old=read(STATE/"calendar.json",{})
            if old.get("day")!=d:raise
            CAL[d]=old["dates"]
    return CAL[d]


def plan(t,dates):
    hm=t.strftime("%H:%M")
    today=str(t.date())==dates[-1]
    pre=today and hm<"09:25"
    auction=today and "09:25"<=hm<"09:30"
    active=today and ("09:25"<=hm<="11:31" or "13:00"<=hm<="15:05")
    return dict(day=dates[-2] if pre else dates[-1],prior=dates[-3] if pre else dates[-2],
                active=active,auction=auction,today=today,
                stage="休市" if not today else "盘前" if pre else "开盘竞价" if auction else
                      "午间" if "11:30"<=hm<"13:00" else "盘后" if hm>="15:00" else "盘中")


def due(t):
    hm=t.strftime("%H:%M")
    minutes=lambda s:int(s[:2])*60+int(s[3:])
    for k,name in SLOTS.items():
        if 0<=minutes(hm)-minutes(k)<(5 if k=="09:25" else 8):
            return k,name
    return "",""


def state():
    global CACHED,STATE_TAG
    stamp=now()
    current=CONTROL if CONTROL.get("day")==str(stamp.date()) else {}
    minute_data=MINUTES.data if MINUTES else {}
    ready=bool(LATEST and minute_data.get("day")==LATEST.get("day") and
               minute_data.get("time")==LATEST.get("time") and
               LATEST.get("time") in minute_data.get("times",[]) and
               minute_data.get("series"))
    CACHED=dump(dict(market=LATEST,intraday=MINUTES.snapshot[0] if MINUTES else "",history=HISTORY[-100:][::-1],
                     intradayAnalysis=INTRADAY_ANALYSIS,busy=BUSY,refresh=REFRESH,
                     error=ERROR,modelError=FAIL,schedule=SLOTS,
                     manualUsed=current.get("calls",{}).get("manual",0),
                     canAnalyze=ready,analysisMode="盘中最新" if ready and continuous(stamp) else "最近可用",
                     used=sum(CONTROL.get("calls",{}).values()),received=stamp.isoformat(timespec="seconds")))
    STATE_TAG='"'+hashlib.sha256(CACHED).hexdigest()[:32]+'"'


def continuous(t):
    hm=t.strftime("%H:%M")
    return "09:30"<=hm<"11:30" or "13:00"<=hm<"15:00"


def minutes_ready():
    with LOCK:
        state()


def controls(day):
    if CONTROL.get("day")!=day:
        CONTROL.clear()
        CONTROL.update(day=day,seen=[],done=[],calls={"event":0,"manual":0,"timer":0},lastEvent=0)
    return CONTROL


def reserve(kind,job,day,stamp):
    c=controls(day)
    if job and job in c["done"]:return False
    if kind=="event" and (stamp-c["lastEvent"]<600 or c["calls"]["event"]>=8):return False
    if kind=="manual" and c["calls"]["manual"]>=12:return False
    if kind=="timer" and c["calls"]["timer"]>=12:return False
    if kind=="event":c["lastEvent"]=stamp
    if job:c["done"].append(job)
    c["calls"][kind]+=1
    store(STATE/"control.json",c)
    return True


def analyze(x,reason,is_open):
    global BUSY,FAIL
    try:
        with LOCK:
            prior=[dict(v) for v in HISTORY]
        evidence=MINUTES.snapshot[2] if MINUTES else None
        if evidence and evidence["日期"]==x["day"] and x["time"]=="15:00":
            x=dict(x,intradayReview=evidence)
        item=assess(x,reason,prior,is_open)
        store(STATE/"evidence"/(item["issued"][:19].replace(":","-")+".json.gz"),item["facts"])
        del item["facts"]
        with LOCK:
            HISTORY.append(item)
            if LATEST:score(HISTORY,LATEST)
            store(STATE/"history.json",HISTORY)
            FAIL=""
            logging.info("AI 完成 %s %s %s",reason,item["quote"],item["model"])
    except Exception as e:
        logging.error("AI failed %s %s",reason,type(e).__name__)
        with LOCK:
            FAIL=reason+"未完成，保留上一次结果。"+(str(e) if isinstance(e,RuntimeError) and str(e).startswith("Relay HTTP ") else type(e).__name__)
    finally:
        with LOCK:
            BUSY=""
            state()


def analyze_intraday_snapshot(market,report,reason):
    global BUSY,FAIL,INTRADAY_ANALYSIS,INTRADAY_PLOT
    try:
        item=assess_intraday(market,report,reason)
        facts=item.pop("facts")
        store(STATE/"evidence"/(item["issued"][:19].replace(":","-")+"-intraday.json.gz"),facts)
        store(STATE/"intraday-analysis.json",item)
        plot=dump(dict(item.pop("plot"),issued=item["issued"]))
        with LOCK:
            INTRADAY_PLOT=plot
            INTRADAY_ANALYSIS=item
            FAIL=""
            logging.info("AI 盘中全局分析完成 %s %s",item["quote"],item["model"])
    except Exception as e:
        logging.error("intraday AI failed %s",type(e).__name__)
        with LOCK:
            FAIL="盘中全面分析未完成，保留上一次结果。"+(str(e) if isinstance(e,RuntimeError) and str(e).startswith("Relay HTTP ") else type(e).__name__)
    finally:
        with LOCK:
            BUSY=""
            state()


def minute_point(x):
    m=x["market"]
    return dict(time=x["time"],gain=m["gain"] if m else None,pain=m["pain"] if m else None,
                cycle=m["cycle"] if m else None,phase=m["phase"] if m else "竞价",
                share=x["wide"]["share"],limit=x["groups"]["今日涨停"]["n"],
                failed=x["groups"]["今日炸板"]["n"],premium=x["groups"]["昨日涨停"]["premium"])


def run(t,manual=False,boot=False,global_ai=False):
    global LATEST,ERROR,REFRESH,BUSY,FAIL
    with SCAN:
        try:
            with LOCK:
                REFRESH="正在获取行情"
                state()
            p=plan(t,session(t))
            if global_ai:
                if not p["today"] or not continuous(t):
                    raise ValueError("盘中全面分析仅在连续竞价时段开放")
            day=p["day"]
            d=str(t.date())
            slot,label=due(t) if p["today"] else ("","")
            ctrl=controls(d)
            scheduled=bool(slot and slot not in ctrl["done"])
            if not (boot or manual or scheduled or p["active"] or t.strftime("%H:%M")=="00:01" or
                    (p["today"] and t.strftime("%H:%M") in ("16:37","17:07","17:37","18:37"))):
                return
            base=read(STATE/"daily"/(p["prior"]+".json.gz"))
            if not base or base["asof"]!=p["prior"]:
                raise ValueError("缺少前一交易日收盘基线 "+p["prior"]+"，暂停推算")
            with LOCK:
                old=LATEST
            q=None
            if day<d and old and old["day"]==day and old["time"]=="15:00" and (not MINUTES or MINUTES.data.get("day")==day):
                x,nxt=dict(old),None
                x["cachedClose"]=True
            else:
                q,clock=quotes(base,day,p["auction"])
                x,nxt=evaluate(base,q,clock,day,p["auction"])
                if not p["auction"] and day==d and x["time"]>t.strftime("%H:%M"):
                    raise ValueError("交易时间已变化，等待下一轮")
                x["sample"]=now().isoformat(timespec="seconds")
            if day<d and not nxt and not x.get("cachedClose"):raise ValueError("前收行情不完整")
            if old and old["day"]==day and old["time"]>x["time"]:
                raise ValueError("行情时间回退，保留上一版")
            if nxt and (day<d or t.strftime("%H:%M")>="15:00"):
                store(STATE/"daily"/(day+".json.gz"),nxt)
            if MINUTES and q:
                try:
                    MINUTES.record(x,q)
                except Exception:
                    logging.exception("Intraday sampling failed")
            x["stage"]=p["stage"]
            x["events"]=events(x,old)
            recent=old and old["day"]==day
            trail=old.get("trail",[]) if recent else []
            x["trail"]=[r for r in trail if r["time"]<x["time"]]+[minute_point(x)]
            firsts=set(ctrl["seen"]) if day==d else {e["id"] for e in x["events"]}
            new=[e for e in x["events"] if e["id"] not in firsts]
            past=old.get("timeline",[]) if recent else []
            x["timeline"]=(past+[dict(e,time=x["time"]) for e in new if e["id"] not in {i["id"] for i in past}])[-100:]
            x["board"]=board_summary(PUBLIC,day)
            if slot=="17:37" and t.strftime("%H:%M")<"17:43":
                scheduled=scheduled and bool(x["board"] and x["board"]["time"][11:16]>="17:35")
            if slot and "09:30"<=slot<"15:00" and x["time"]<slot:scheduled=False
            if slot=="11:30" and x["time"]!="11:30":scheduled=False
            if slot=="15:05" and x["time"]!="15:00":scheduled=False
            queued=[e for e in ctrl.get("pending",[]) if e["id"] in {v["id"] for v in x["events"]}]
            if day==d and p["active"] and not boot:
                queued.extend(new)
            trigger=bool(queued and p["active"] and not boot and "09:30"<=x["time"]<"15:00" and
                         not ("09:25"<=t.strftime("%H:%M")<"09:30"))
            # Merge events into the next scheduled review if it is imminent.
            if trigger and any(0<=int(h[:2])*60+int(h[3:])-t.hour*60-t.minute<=2 for h in SLOTS):
                trigger=False
            if trigger and (t.timestamp()-ctrl["lastEvent"]<600 or ctrl["calls"]["event"]>=8):
                trigger=False
            fresh_context=manual or global_ai or scheduled or trigger or not recent or boot or t.minute%5==0 or (
                old and old.get("auction") and not x["auction"])
            if fresh_context:
                x["context"]=context(day,set(base["names"])|{v["s"] for v in x["ladder"]},not p["auction"])
            else:x["context"]=dict(old["context"])
            x["context"]["news"]=x["context"].get("news",[])[:25]
            if x["auction"]:x["context"].pop("boards",None)
            if fresh_context and "boards" in x["context"]["missing"] and recent:
                x["context"]["lastBoards"]=old["context"].get("boards") or old["context"].get("lastBoards")
            with LOCK:
                if boot or manual or global_ai or scheduled or trigger or not p["active"]:
                    logging.info("sample %s %s %s n=%s board=%s missing=%s",day,x["time"],p["stage"],
                                 x["wide"]["n"],bool(x["board"]),x["context"]["missing"])
                if x["time"] in ["11:30","15:00"]:
                    score(HISTORY,x)
                    store(STATE/"history.json",HISTORY)
                LATEST=x
                store(STATE/"latest.json",x)
                ERROR=""
                if day==d:ctrl["seen"]=sorted(firsts|{e["id"] for e in new})
                pending=queued if day==d and x["time"]<"15:00" else []
                if new or ctrl.get("pending",[])!=pending:
                    ctrl["pending"]=pending
                    store(STATE/"control.json",ctrl)
                if manual or global_ai or scheduled or trigger:
                    why="盘中全面 AI 分析" if global_ai else "手动深度研判" if manual else label if scheduled else "节点 · "+queued[0]["text"]
                    kind="manual" if manual or global_ai else "timer" if scheduled else "event"
                    if global_ai:
                        # The book publishes immutable bytes as a unit. Read that version once.
                        report=json.loads(MINUTES.snapshot[1]) if MINUTES else {}
                        if report.get("day")!=x["day"] or report.get("time")!=x["time"]:
                            raise ValueError("分钟快照与行情时点不一致，请稍后重试")
                        if report.get("closed") or not report.get("coverage"):
                            raise ValueError("当前没有可用的盘中连续竞价快照")
                    if BUSY:
                        if manual or global_ai:FAIL="已有研判正在生成"
                    elif reserve(kind,slot if scheduled and not manual and not global_ai else "",d,t.timestamp()):
                        if ctrl.get("pending") and not global_ai:
                            ctrl["pending"]=[]
                            store(STATE/"control.json",ctrl)
                        BUSY=why
                        FAIL=""
                        if global_ai:
                            MODEL.submit(analyze_intraday_snapshot,x,report,why)
                        else:
                            MODEL.submit(analyze,x,why,p["today"])
                    elif manual or global_ai:FAIL="今日手动研判已达 12 次"
        except Exception as e:
            logging.error("sample failed %s",type(e).__name__)
            with LOCK:
                ERROR=str(e)[:100] if type(e)==ValueError else "数据源暂不可用 · "+type(e).__name__
        finally:
            with LOCK:
                REFRESH=""
                state()


def scheduler():
    global LAST
    boot=True
    while True:
        t=now()
        key=t.strftime("%Y%m%d%H%M")
        hm=t.strftime("%H:%M")
        if key!=LAST and (boot or t.second>=5):
            LAST=key
            if boot or hm=="00:01" or due(t)[0] or "09:25"<=hm<="11:31" or "13:00"<=hm<="15:05" or hm in ("16:37","17:07","17:37","18:37"):
                run(t,boot=boot)
            boot=False
        time.sleep(1)


class Server(HTTPServer):
    daemon_threads=True
    request_queue_size=64
    address_family=socket.AF_UNIX
    def server_bind(self):
        self.socket.bind(self.server_address)
        os.chmod(self.server_address,0o660)


class ThreadedServer(ThreadingMixIn,Server):
    pass


class Handler(BaseHTTPRequestHandler):
    def address_string(self):return "local"

    def log_message(self,*args):
        pass

    def reply(self,status,body):
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Cache-Control","private, no-store")
        self.send_header("Content-Length",str(len(body)))
        if self.path=="/state":
            self.send_header("ETag",STATE_TAG)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path=="/intraday":
            return self.reply(200,MINUTES.snapshot[1] if MINUTES else b'{}')
        if self.path=="/analysis-plot":
            return self.reply(200,INTRADAY_PLOT)
        if self.path!="/state":return self.reply(404,b"{}")
        validators=[v.strip() for v in self.headers.get("If-None-Match","").split(",")]
        if "*" in validators or any(v.removeprefix("W/")==STATE_TAG for v in validators):
            self.send_response(304)
            self.send_header("ETag",STATE_TAG)
            self.send_header("Cache-Control","private, no-store")
            self.end_headers()
            return
        self.reply(200,CACHED)

    def do_POST(self):
        global MANUAL,REFRESH,BUSY,FAIL
        action={"/analyze":"review","/analyze/intraday":"intraday"}.get(self.path)
        if not action or self.headers.get("X-Lao-Action")!=action or self.headers.get("Sec-Fetch-Site","same-origin")!="same-origin":
            return self.reply(403,b"{}")
        with LOCK:
            if BUSY or REFRESH or SCAN.locked():return self.reply(409,dump({"message":"正在更新，请稍后再试"}))
            t=now()
            if action=="intraday":
                minute_data=MINUTES.data if MINUTES else {}
                ready=bool(LATEST and not LATEST.get("auction") and
                           minute_data.get("day")==LATEST.get("day") and
                           minute_data.get("time")==LATEST.get("time") and
                           LATEST.get("time") in minute_data.get("times",[]) and
                           minute_data.get("series"))
                if not ready:
                    return self.reply(409,dump({"message":"尚无同一时点的完整行情与分时快照，请稍后同步"}))
            if time.time()-MANUAL<60:return self.reply(429,dump({"message":"请间隔一分钟再请求"}))
            if controls(str(t.date()))["calls"]["manual"]>=12:
                return self.reply(429,dump({"message":"今日手动研判已达 12 次"}))
            MANUAL=time.time()
            if action=="intraday":
                report=json.loads(MINUTES.snapshot[1])
                frozen_market=json.loads(dump(LATEST))
                frozen_report=json.loads(dump(report))
                label="盘中全面 AI 分析" if continuous(t) else "最近盘面 AI 分析"
                if not reserve("manual","",str(t.date()),t.timestamp()):
                    return self.reply(429,dump({"message":"今日手动研判已达 12 次"}))
                BUSY=label
                FAIL=""
                state()
                MODEL.submit(analyze_intraday_snapshot,frozen_market,frozen_report,label)
            else:
                REFRESH="正在刷新快照并请求研判"
                state()
                threading.Thread(target=run,args=(t,True,False,False),daemon=True).start()
        self.reply(202,dump({"message":"已提交盘中全面分析" if action=="intraday" else "已提交深度研判"}))


def main():
    global LATEST,HISTORY,CONTROL,MINUTES,INTRADAY_ANALYSIS,INTRADAY_PLOT
    logging.basicConfig(level=logging.INFO,format="%(message)s")
    MINUTES=MinuteBook(STATE/"intraday.json.gz", minutes_ready)
    LATEST=read(STATE/"latest.json")
    HISTORY=read(STATE/"history.json",[])
    CONTROL=read(STATE/"control.json",{})
    INTRADAY_ANALYSIS=read(STATE/"intraday-analysis.json")
    if INTRADAY_ANALYSIS:
        INTRADAY_PLOT=dump(dict(INTRADAY_ANALYSIS.pop("plot"),issued=INTRADAY_ANALYSIS["issued"]))
    for record in HISTORY[-100:]:
        if "missing" not in record:
            key=record["issued"][:19].replace(":","-")+".json.gz"
            record["missing"]=read(STATE/"evidence"/key,{}).get("缺失")
    state()
    sock=Path(os.getenv("LIVE_SOCKET","/run/lao-a-live/app.sock"))
    if sock.is_socket():sock.unlink()
    server=ThreadedServer(str(sock),Handler)
    threading.Thread(target=scheduler,daemon=True).start()
    server.serve_forever()


if __name__=="__main__":
    main()
