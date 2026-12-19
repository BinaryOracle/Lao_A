"""Point-in-time scoring, using only yesterday's baseline and the current quote batch."""
import math
import sys
from pathlib import Path
from statistics import mean, median

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"radar"))
from regimes import classify,sector_states
from signals import mark,signal
from ladder import build
from feeds import INDICES


def avg(a):
    a=[v for v in a if v is not None]
    return mean(a) if a else None


def compound(a):
    return None if None in a else 100*(math.prod(1+v/100 for v in a)-1)


def rank(values,current):
    if current is None:return 50.
    pairs=[(2**(-i/60),x) for i,x in enumerate(reversed(values[-240:])) if x is not None]
    return 100*sum(w*(1 if x<current else .5 if x==current else 0) for w,x in pairs)/sum(w for w,x in pairs) if pairs else 50.


def tidy(o):
    if isinstance(o,float):return round(o,4) if math.isfinite(o) else None
    if isinstance(o,(list,tuple)):return [tidy(v) for v in o]
    if isinstance(o,dict):return {k:tidy(v) for k,v in o.items()}
    return o


def breadth(q,seed,eligible):
    prior=seed["tail"][-1]
    names=set(eligible)&q.keys()&prior.keys()
    rs=[q[c][3] for c in names]
    if len(names)<100:raise ValueError("有效样本不足")
    strong=[c for c in names if prior[c]>=5]
    weak=[c for c in names if prior[c]<=-5]
    trends=[compound([t.get(c) for t in seed["tail"]]+[q[c][3]]) for c in names]
    n=len(names)
    ratio=lambda x,y:100*x/y if y else None
    intra=lambda c:round(100*(q[c][2]/q[c][6]-1),4)
    strong_returns=[q[c][3] for c in strong]
    weak_returns=[q[c][3] for c in weak]
    weak_intraday=[intra(c) for c in weak]
    intraday_returns=[intra(c) for c in names]
    m=dict(n=n,up=sum(r>0 for r in rs),dn=sum(r<0 for r in rs),mid=median(rs),
           w=sum(r>=5 for r in rs),l=sum(r<=-5 for r in rs),strong=len(strong),weak=len(weak),
           trend=ratio(sum(x>0 for x in trends if x is not None),sum(x is not None for x in trends)),
           earn=avg(q[c][3] for c in strong),follow=avg(intra(c) for c in strong),
           repeat=ratio(sum(q[c][3]>0 for c in strong),len(strong)),
           fail=ratio(sum(q[c][3]<=-5 for c in strong),len(strong)),
           bleed=ratio(sum(q[c][3]<0 for c in weak),len(weak)),
           more=sum(r>0 for r in strong_returns),double=sum(r>=5 for r in strong_returns),
           reverse=sum(r<=-5 for r in strong_returns),followW=sum(intra(c)>0 for c in strong),
           followL=sum(intra(c)<0 for c in strong),weakR=avg(weak_returns),
           weakOpen=avg(weak_intraday),sink=sum(r<0 for r in weak_returns),
           sink5=sum(r<=-5 for r in weak_returns),bounce=sum(r>0 for r in weak_returns),
           medOpen=median(intraday_returns),redOpen=sum(v>0 for v in intraday_returns),
           all5=sum(x is not None for x in trends),
           give=sum(q[c][2]/q[c][7]<=.95+1e-9 for c in names),
           intraLoss=sum(v<=-5 for v in intraday_returns),
           openLoss=sum(v<=-5 for v in intraday_returns))
    for k,v in zip(("share","profit","fall","hurt","giveRate"),("up","w","dn","l","give")):
        m[k]=100*m[v]/n
    return tidy(m)


def sentiment(seed,q,date):
    p=seed["market"]
    m=breadth(q,seed,seed["long"])
    m.update(fall=100*m["dn"]/m["n"],giveRate=100*m["give"]/m["n"])
    def value(r,k):
        if (k in ("repeat","follow","fail") and r["strong"]<10) or (k=="bleed" and r["weak"]<10):return None
        return r[k]
    def score(fields,weights):
        return sum(w*rank([value(r,k) for r in p],value(m,k)) for k,w in zip(fields,weights))
    m["gain"]=score(["share","profit","repeat","follow","trend"],[.25,.25,.2,.15,.15])
    m["pain"]=score(["fall","hurt","fail","bleed","giveRate"],[.2,.3,.2,.15,.15])
    m["cycle"]=.4*p[-1]["cycle"]+.6*(50+.5*(m["gain"]-m["pain"]))
    m["spot"]=50+.5*(m["gain"]-m["pain"])
    m["day"]=date
    m["change"]=m["cycle"]-p[-1]["cycle"]
    return tidy(classify(p,m,len(p)))


def themes(seed,q,date,auction):
    days=seed["days"]+[[date,0 if auction else q["sh000300"][3]]]
    bench=[v[1] for v in days]
    base=[compound(bench[j-4:j+1]) for j in range(4,len(days))]
    values={s:seed["rets"][s]+[q[s][3] if s in q else None] for s in seed["names"]}
    liq={c:avg(v) for c,v in seed["money"].items() if sum(x is not None for x in v)>=16}
    context=dict(themes=seed["themes"],names=seed["names"],days=days[4:],ts={},cycle={},rets=values,
                 extra={"quotes":q},liq={s:[None]*240+[liq.get(s)] for s in values})
    out=[]
    for title,codes in seed["themes"].items():
        past=seed["ts"][title]
        active=[s for s in codes if s in q]
        if len(active)<3:raise ValueError("观察组报价不足 "+title)
        dr=avg(q[s][3] for s in active)
        f5=avg(compound(values[s][-5:]) for s in active)
        up=100*sum(q[s][3]>0 for s in active)/len(active)
        pool=[s for s in codes if s in liq and None not in values[s][-11:-1]]
        if len(pool)<4 or f5 is None:raise ValueError("历史窗口不足 "+title)
        leader=max(pool,key=lambda s:compound(values[s][-11:-1]))
        caps=sorted([s for s in pool if s!=leader],key=lambda s:-liq[s])[:3]
        cap5=avg(compound(values[s][-6:-1]) for s in caps)
        gap=compound(values[leader][-6:-1])-cap5
        def stock(c):
            x=q.get(c)
            return dict(code=c,name=x[0] if x else seed["names"][c],pct=x[3] if x else None,
                        open=round((x[6]/x[5]-1)*100,2) if x else None,
                        cap=c in caps,leader=c==leader,limit=bool(x and x[10]>0 and x[2]==x[10]))
        if auction:
            out.append(dict(title=title,ret=dr,leader=stock(leader),caps=list(map(stock,caps)),
                          cap=avg(values[c][-1] for c in caps),n=len(active),nup=sum(q[c][3]>0 for c in active),
                          category="竞价",phase="开盘定价",tag="待开盘验证",members=list(map(stock,codes))))
            continue
        rel=[x[3]-b if b is not None and x[3] is not None else None for x,b in zip(past,base)]
        heat=.25*rank([x[2] for x in past],dr)+.5*rank(rel,f5-base[-1])+.25*rank([x[4] for x in past],up)
        row=[.5*(past[-1][0]+heat),"",dr,f5,up,leader,caps,gap,cap5,values[leader][-1]]
        context["ts"][title]=past+[row]
        seq=sector_states(context,title)
        context["cycle"][title]=seq
        z=seq[-1]
        z["category"]=mark(context,title,len(seq)-1)
        candidate=signal(context,title,len(seq)-1)
        if candidate and candidate["new"]:candidate["name"]=stock(candidate["new"])["name"]
        phase_history=[{k:v.get(k) for k in ("day","phase","tag","heat","five","ret","breadth","leadR","cap","nup","n")}
                       for v in seq[-10:]]
        out.append(dict(z,title=title,leader=stock(leader),caps=list(map(stock,caps)),members=list(map(stock,codes)),
                        best=stock(z["best"]),candidate=candidate,previous=seq[-2]["phase"],
                        series=[v["heat"] for v in seq[-10:]],phaseHistory=phase_history))
    return sorted(out,key=lambda z:-z.get("heat",z["ret"])),context["ts"]


def evaluate(seed,q,clock,date,auction=False):
    if seed["asof"]>=date:raise ValueError("不能用同日或未来基线")
    if any(v[1][:8]!=date.replace("-","") for v in q.values()):raise ValueError("混合日期")
    previous=seed["market"][-1]
    wide=breadth(q,seed,seed["codes"])
    sectors,ts=themes(seed,q,date,auction)
    board=build(q,date,seed["prior"])
    groups=board["groups"]
    boardlist=[{k:v[k] for k in ("s","name","r","open","intra","dd","y","h","failed","down","recover","flat","amt")} for v in board["pool"]]
    high=[x for x in boardlist if x["y"]>=2 or x["h"]>=2]
    gap=[x for c,x in q.items() if c not in INDICES and x[6]/x[5]>=1.03-1e-9]
    gaps=sorted([dict(name=x[0],open=100*(x[6]/x[5]-1),pct=x[3],intra=100*(x[2]/x[6]-1)) for x in gap],key=lambda z:z["intra"])
    hhmm=clock[1][:4]
    slot="09:25" if auction else "15:00" if hhmm>="1500" else "11:30" if "1130"<=hhmm<"1300" else hhmm[:2]+":"+hhmm[2:]
    m=None if auction else sentiment(seed,q,date)
    history=[{k:r[k] for k in ("day","phase","gain","pain","cycle")} for r in seed["market"][-19:]]
    results=dict(day=date,time=slot,clock=clock,auction=auction,prior=seed["asof"],
                 count=board["n"],wide=wide,market=m,groups=groups,ladder=high,
                 gaps=dict(n=len(gap),negative=sum(x["intra"]<0 for x in gaps),red=sum(x["pct"]<0 for x in gaps),
                           intra=avg(x["intra"] for x in gaps),examples=gaps[:8]),history=history,
                 themes=sectors,indices=[] if auction else [[q[c][0],q[c][2],q[c][3]] for c in INDICES],
                 amount=None if auction else q["sh000001"][4]+q["sz399001"][4],
                 previous=previous["phase"],boardlist=boardlist)
    if auction or slot!="15:00":return tidy(results),None
    next_seed=dict(seed,asof=date,market=seed["market"][1:]+[m],
                   days=seed["days"][1:]+[[date,q["sh000300"][3]]],
                   tail=seed["tail"][1:]+[{c:x[3] for c,x in q.items() if c not in INDICES}],
                   ts={k:v[1:] for k,v in ts.items()},
                   prior=dict(day=date,pool={x["s"]:[x["h"] if x["h"] else -1 if x["down"] else 0,x["r"]]
                                for x in boardlist if x["h"] or x["down"] or x["failed"]}))
    for k,index in (("rets",3),("money",4)):
        next_seed[k]={c:v[1:]+[q[c][index] if c in q else None] for c,v in seed[k].items()}
    return tidy(results),next_seed


def events(x,prev=None):
    if x["auction"]:return []
    out=[]
    def add(key,text):
        out.append({"id":key,"text":text})
    p={r["title"]:r for r in prev["themes"]} if prev and not prev["auction"] and x["day"]==prev["day"] else {}
    failed={v["s"] for v in x["boardlist"] if v["failed"]}
    for r in x["themes"]:
        title=r["title"]
        leader=r["leader"]
        if leader["limit"]:add("floor"+title,title+" · 前十日领涨股"+leader["name"]+"跌停")
        if r["tag"] in ("龙头补跌","中军掉队"):add("break"+title,title+" · "+r["tag"])
        if r["candidate"] and r["candidate"].get("name"):
            z=r["candidate"]
            add("replace"+title+z["new"],title+" · "+z["name"]+" "+z["state"])
        y=p.get(title)
        if y and r["cap"] is not None and y["cap"] is not None and y["cap"]-r["cap"]>=2 and r["cap"]<=-1:
            add("cap"+title,title+" · 中军均值较上次下滑至少 2 个百分点")
        if y and r["category"]=="主线" and y["category"]!="主线":
            add("main"+title,title+" · 进入主线观察")
        if sum(s["code"] in failed for s in r["members"])>=3:
            add("fail"+title,title+" · 组内至少三只炸板")
    for z in x["ladder"]:
        if z["y"]>=3 and not z["h"] and (z["r"]<=-5 or z["failed"] or x["time"]=="15:00"):
            add("high"+z["s"],z["name"]+f' · 昨{z["y"]}板，'+("高位断板" if x["time"]=="15:00" else "尚未封板，承压"))
    u=x["groups"]["今日涨停"]["n"]
    f=x["groups"]["今日炸板"]["n"]
    if f>=15 and f>=.45*(u+f):add("many","炸板率达到 45%，且至少十五只炸板")
    g=x["gaps"]
    if g["n"]>=20 and g["negative"]>=.7*g["n"] and g["intra"]<=-2:
        add("sellnews","高开组至少七成低于开盘，平均回撤超过 2%")
    if p and abs(x["market"]["cycle"]-prev["market"]["cycle"])>=6:
        add("mood"+x["market"]["phase"],"情绪较上次变动至少六分 · "+x["market"]["phase"])
    return out
