import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"live"))
from feeds import INDICES
from intraday import SLOT, TIMES, MinuteBook, change, focus_stocks, parse_minutes
from resonance import brief, corr, features, overtook, pick, screen, sustained


def fixture(close=False):
    n=242
    times=TIMES if close else TIMES[:142]
    # Monotone, low-volatility baselines make each comparison deterministic.
    idx={c:[(i*.006 if i%121<120 else 0.72) for i in range(n)] for c in INDICES}
    def stock(fn):
        return [round(fn(i),4) for i in range(n)]
    old=stock(lambda i: 0 if i<120 else 2.5-(i-120)*.1 if i<150 else -0.5)
    new=stock(lambda i: -.005*i if i<120 else -.6+(i-120)*.3 if i<150 else 8.4+(i-150)*.02)
    peer1=stock(lambda i: new[i]*.8)
    peer2=stock(lambda i: new[i]*.7)
    cap1=stock(lambda i: i*.02)
    cap2=stock(lambda i: i*.018)
    codes=["600001","600002","600003","600004","600005","600006"]
    lines=dict(idx,
      **{"600001":old,"600002":new,"600003":peer1,"600004":peer2,"600005":cap1,"600006":cap2})
    lines={k:v[:len(times)] for k,v in lines.items()}
    names={k:f"股票{k}" for k in codes}
    for k in INDICES:names[k]=k
    series={k:dict(name=names[k],pc=100,values=v) for k,v in lines.items()}
    theme=dict(title="测试主线",leader=dict(code="600001",name=names["600001"]),
        caps=[dict(code="600005",name=names["600005"]),dict(code="600006",name=names["600006"])],
        members=[dict(code=k,name=names[k]) for k in codes],
        candidate=dict(new="600002"))
    return dict(day="2026-12-16",time=times[-1],times=times,series=series,
                themes=[{k:theme[k] for k in ("title","leader","caps","members")}],
                quotes={},auction=False),theme


class TestResonance(unittest.TestCase):
    def test_focus_pool_prioritizes_hot_theme_roles_and_recent_ladder(self):
        market=dict(themes=[
            dict(title="机器人",heat=90,category="主线",phase="加速",
                 leader=dict(code="600001",name="机器人龙头",pct=5),
                 candidate=dict(new="600002",name="卡位候选"),
                 best=dict(code="600003",name="板内最强"),
                 caps=[dict(code="600004",name="中军")],
                 members=[dict(code="600005",name="组内成员",pct=2)]),
            dict(title="旧热点",heat=30,category="前期热点",phase="退潮",
                 leader=dict(code="600006",name="退潮老核心",pct=-9),candidate=None,best=None,caps=[],members=[]),
        ],ladder=[dict(s="600007",name="高位接力",y=3,h=0,r=-4,failed=False,down=False,recover=False)],
            boardlist=[])
        focus=focus_stocks(market)
        codes=[x["code"] for x in focus]
        self.assertLess(codes.index("600001"),codes.index("600006"))
        self.assertIn("600002",codes)
        self.assertIn("600007",codes)
        self.assertIn("退潮老核心",next(x["reasons"] for x in focus if x["code"]=="600006"))

    def test_focal_stock_resonance_is_ranked_ahead_of_broad_noise(self):
        items=[dict(group="板内卡位",label="反超有跟随",a="600001",b="600003",i=140,score=9,priority=0),
               dict(group="板内卡位",label="反超有跟随",a="600002",b="600003",i=136,score=3,priority=90)]
        self.assertEqual(pick(items,False)[0]["a"],"600002")

    def test_percent_change_and_rolling_correlation(self):
        self.assertEqual(change(110,100),10)
        self.assertIsNone(change(0,100))
        a=[1,3,2,6,4,9,7,11,8,14,12]
        self.assertEqual(corr(a,a),1)
        self.assertAlmostEqual(corr(a,[-x for x in a]),-1)
        self.assertIsNone(corr([1]*11,[1,2]*5+[1]))

    def test_afternoon_window_never_crosses_lunch(self):
        x=[0.0]*242
        # A synthetic +3pp jump straddling the lunch seam must not be screened.
        x[121:]=[3]*121
        self.assertNotIn(125,features(x,.1))
        self.assertNotIn(126,features(x,.1))
        self.assertNotIn(127,features(x,.1))
        # A new, sustained move within the afternoon session is measurable.
        for i in range(126,137):x[i]=3+(i-125)*.35
        self.assertIn(126,features(x,.1))
        x[123]=None
        self.assertNotIn(126,features(x,.1))

    def test_crossover_requires_actual_lead_reversal(self):
        a=[0.0]*80;b=[0.0]*80
        for i in range(30):a[i]=i*.1
        for i in range(30,45):
            a[i]=3-(i-30)*.1
            b[i]=-.6+(i-30)*.25
        for i in range(45,80):
            a[i]=1.5;b[i]=3.15+(i-45)*.02
        self.assertTrue(overtook(b,a,43))
        self.assertFalse(overtook(a,b,43))

    def test_live_events_are_fresh_and_closed_review_demands_followthrough(self):
        d,t=fixture(False)
        live=screen(d,[t])
        self.assertFalse(live["closed"])
        self.assertTrue(live["events"])
        latest=min(e["i"] for e in live["events"])
        self.assertGreaterEqual(latest,len(live["times"])-1-12)
        self.assertEqual(len({(e["a"],e["b"]) for e in live["events"]}),len(live["events"]))
        d2,t2=fixture(True)
        d2["series"]["600002"]["values"][-5:]=[None]*5
        closed=screen(d2,[t2])
        self.assertTrue(closed["closed"])
        self.assertFalse(any("600002" in (e["a"],e["b"]) for e in closed["events"]))
        self.assertTrue(all(len(d2["series"][c]["values"])==len(d2["times"]) for c in d2["series"]))

    def test_minute_parse_uses_shanghai_session_and_fresh_quote_clock(self):
        key="sh000001"
        q=[""]*49;q[4]="100";q[30]="20261216131945"
        rows=["0930 100.0 0","1130 101.0 0","1300 101.0 0",
              "1318 102.0 0","1319 103.0 0","1320 104.0 0","1321 105.0 0"]
        payload={"data":{key:{"data":{"date":"20261216","data":rows},"qt":{key:q}}}}
        end=SLOT["1320"]
        result=parse_minutes(payload,key,"2026-12-16",100,end)
        self.assertEqual(set(result),{SLOT[k] for k in ("0930","1130","1300","1318","1319")})
        self.assertEqual(result[SLOT["1319"]],3.0)
        self.assertEqual(parse_minutes(payload,key,"2026-12-16",99,end),{})

    def test_snapshot_keeps_every_line_on_a_rectangular_session_axis(self):
        d,t=fixture(False)
        with tempfile.TemporaryDirectory() as tmp:
            book=MinuteBook(Path(tmp)/"intraday.json.gz")
            market=dict(day=d["day"],time="09:35",auction=False,themes=[t],ladder=[],boardlist=[])
            # Equal 100-based previous closes and per-symbol timestamp checks.
            q={c:["沪指" if c in INDICES else "股票", "20261216093500",100.5,.5,1,100,
                  100.5,101,99,1,1] for c in INDICES}
            q.update({s["code"]:["股票","20261216093500",100.5,.5,1,100,100.5,101,99,1,1]
                      for s in t["members"]})
            q["600001"]=["股票","20261216093500",100.5,.5,1,100,100.5,101,99,1,1]
            book.record(market,q,repair=False)
            saved=json.loads(gzip.decompress((Path(tmp)/"intraday.json.gz").read_bytes()))
            self.assertEqual(saved["time"],"09:35")
            self.assertTrue(all(len(v["values"])==6 for v in saved["series"].values()))
            self.assertTrue(book.snapshot[0])
            self.assertEqual(book.snapshot,MinuteBook(book.path).snapshot)
            market.update(time="09:36")
            del q["600001"]
            book.record(market,q,repair=False)
            lines=json.loads(book.snapshot[1])["series"]
            self.assertIsNone(lines["600001"]["values"][-1])
            self.assertIsNone(lines["@测试主线"]["values"][-1])
            self.assertIsNone(lines["600002"]["values"][-1])
            market.update(day="2026-12-17",time="09:30")
            book.record(market,{},repair=False)
            self.assertNotIn("600001",book.data["series"])

    def test_close_retention_and_evidence(self):
        d,t=fixture(True)
        out=screen(d,[t])
        self.assertTrue(out["events"])
        self.assertLessEqual(len(out["events"]),8)
        self.assertEqual(brief(out)["日期"],d["day"])
        self.assertTrue(brief(out)["精选"])
        self.assertNotIn("values",json.dumps(brief(out)))
        self.assertIsNone(brief(dict(out,closed=False)))
        a=[0.]*10+[1.]*232
        b=[-v for v in a]
        self.assertTrue(sustained(a,b,10,False))
        self.assertFalse(sustained(a,b,115,False))
        a[-1]=.1
        self.assertFalse(sustained(a,b,10,False))

    def test_window_starts_exactly_at_five_minutes(self):
        r=features([0,.1,.3,.6,.85,1.12],1.)
        self.assertEqual(list(r),[5])
        self.assertEqual(len(r[5][-1]),5)
