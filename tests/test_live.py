import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"live"))
import service as svc
import analyst
import feeds
import engine
from resonance import screen
from test_intraday import fixture


def at(hm, day="2026-12-15"):
    return datetime.fromisoformat(day+"T"+hm+":05+08:00")


class TestLive(unittest.TestCase):
    def test_trading_calendar(self):
        dates=["2026-12-11","2026-12-14","2026-12-15"]
        pre=svc.plan(at("08:30"),dates)
        self.assertEqual((pre["day"],pre["prior"]),("2026-12-14","2026-12-11"))
        self.assertTrue(svc.plan(at("09:25"),dates)["auction"])
        self.assertFalse(svc.plan(at("12:05"),dates)["active"])
        self.assertFalse(svc.plan(at("09:45","2026-12-19"),dates)["today"])
        self.assertEqual(svc.due(at("09:30")),("",""))
        self.assertEqual(svc.due(at("17:38"))[1],"龙虎榜复盘")

    def test_auction_uses_open_and_rejects_other_dates(self):
        fields=["0"]*49
        fields[0]="v_sz000001="
        fields[1:6]=["股票","000001","12","10","10.5"]
        fields[30]="20261215092506"
        fields[32:35]=["20","12","9"]
        with patch.object(feeds,"request",return_value="~".join(fields)):
            self.assertEqual(feeds.batch(["sz000001"],"20261215",True)["000001"][2:4],[10.5,5.0])
            self.assertEqual(feeds.batch(["sz000001"],"20261216",True),{})
        with self.assertRaisesRegex(ValueError,"未来基线"):
            engine.evaluate({"asof":"2026-12-15"},{},[],"2026-12-15")

    def test_future_and_old_quotes(self):
        symbols=["000001"]+feeds.INDICES
        with patch.object(feeds,"now",return_value=at("10:00")):
            for hm in ["150000","093000"]:
                with patch.object(feeds,"batch",return_value={s:["示例","20261215"+hm] for s in symbols}):
                    with self.assertRaises(ValueError):
                        feeds.quotes({"codes":["000001"],"names":{}},"2026-12-15")

    def test_live_theme_snapshot_keeps_recent_phase_path(self):
        codes=["600001","600002","600003","600004"]
        days=[[f"2026-11-{i+1:02d}",.2] for i in range(19)]
        rets={c:[.2+i*.01 for i in range(40)] for c in codes}
        money={c:[100+i for i in range(20)] for c in codes}
        history=[[61+i*.2,"",.5,1.4,65,codes[0],codes[1:],0,1.1,.2] for i in range(15)]
        seed=dict(days=days,rets=rets,money=money,ts={"样例主线":history},
                  themes={"样例主线":codes},names={c:"样例"+c[-1] for c in codes})
        quotes={c:[seed["names"][c],"20261218150000",101,2,1000,99,100,103,97,108,88] for c in codes}
        quotes["sh000300"]=["沪深300","20261218150000",4100,1.2,99999,4000,4010,4120,3990,4400,3600]

        rows,_=engine.themes(seed,quotes,"2026-12-18",False)
        self.assertEqual(len(rows[0]["phaseHistory"]),10)
        self.assertEqual(rows[0]["phaseHistory"][-1]["day"],"2026-12-18")
        self.assertIn("phase",rows[0]["phaseHistory"][-1])

    def test_one_review_per_slot_and_event_limits(self):
        with tempfile.TemporaryDirectory() as root,patch.object(svc,"STATE",Path(root)),patch.object(svc,"CONTROL",{}):
            day="2026-12-15"
            self.assertTrue(svc.reserve("timer","10:00",day,2000))
            self.assertFalse(svc.reserve("timer","10:00",day,2001))
            self.assertTrue(svc.reserve("event","",day,2000))
            self.assertFalse(svc.reserve("event","",day,2599))
            for i in range(1,8):self.assertTrue(svc.reserve("event","",day,2000+600*i))
            self.assertFalse(svc.reserve("event","",day,8000))
            self.assertTrue(svc.reserve("event","","2026-12-16",9000))

    def test_score_after_deadline_only(self):
        item=dict(issued="2026-12-15T10:00:00",target="当日午收",metric="上涨占比",base=40,prediction="转强")
        market=dict(auction=False,day="2026-12-15",prior="2026-12-14",wide={"share":43},time="11:29")
        analyst.score([item],market)
        self.assertNotIn("review",item)
        market["time"]="11:30"
        late=dict(item,generated="2026-12-15T11:30:01")
        analyst.score([item,late],market)
        self.assertTrue(item["review"]["hit"])
        self.assertTrue(late["expired"])
        self.assertNotIn("review",late)
        market["wide"]["share"]=39
        analyst.score([item],market)
        self.assertTrue(item["review"]["hit"])

    def test_weekend_and_missing_outcome(self):
        item=dict(issued="2026-12-18T17:40:00",target="下一交易日收盘",metric="情绪分数",base=50,prediction="转弱")
        monday=dict(auction=False,day="2026-12-21",prior="2026-12-18",market={"cycle":47},time="15:00")
        missed=dict(item,issued="2026-12-17T17:40:00")
        analyst.score([item,missed],monday)
        self.assertTrue(item["review"]["hit"])
        self.assertTrue(missed["expired"])

    def test_partial_board_not_published(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            (p/"status.json").write_text(json.dumps(dict(day="2026-12-15",single=2)))
            (p/"龙虎榜逐股.csv").write_text("日期,口径\n2026-12-15,单日\n2026-12-15,累计\n")
            self.assertIsNone(analyst.board_summary(p,"2026-12-15"))
            self.assertIsNone(analyst.board_summary(p,"2026-12-14"))

    def test_daily_ai_receives_fact_pool_and_returns_ai_selected_watchlist(self):
        history_context=dict(历史校准=[dict(标题="历史样本",数据="样例数值",口径="独立样本")],
                             方法边界="不按阈值生成买点、卖点或观察名单。")
        candidate=dict(代码="600001",名称="样例核心",当日涨幅=4.2,开盘涨幅=1.1,
                       开盘至收盘=3.0,最高回撤=-1.3,盘面角色=["板块领涨"],
                       板块关系=[dict(板块="样例主线",类别="主线",当前阶段="主升")],
                       接力数据=[],其他线索=[])
        market=dict(day="2026-12-18",time="15:00",sample="2026-12-18T15:00:05+08:00",
                    auction=False,market=dict(cycle=54),wide=dict(share=57),
                    context=dict(missing=[]),board=None,intradayReview=False)
        reply={key:"按当前证据观察，等待下一交易日确认。" for key in analyst.FIELDS}
        reply["预测方向"]="持平"
        reply["重点观察清单"]=[dict(代码="600001",关注级别="重点",逻辑判断="核心和板块表现同步，需观察持续性。",
            支持证据=["今日上涨 4.2%，板块处于主升"],反证与矛盾="高开后仍可能兑现。",
            观察点="竞价后相对指数强弱和板块扩散。",撤销观察条件="跌回开盘下方且板块承接消失。")]
        response=dict(model=analyst.DEFAULT_MODEL,
                      choices=[dict(message=dict(content=json.dumps(reply,ensure_ascii=False)))])
        records=[dict(issued="2026-12-17T17:40:00",reason="盘后",metric="情绪分数",
                      prediction="持平",target="下一交易日收盘")]
        with tempfile.TemporaryDirectory() as root,patch.dict("os.environ",{"CREDENTIALS_DIRECTORY":root}), \
                patch.object(analyst,"summary",return_value={}), \
                patch.object(analyst,"build_historical_context",return_value=history_context), \
                patch.object(analyst,"build_candidate_pool",return_value=[candidate]), \
                patch.object(analyst,"now",side_effect=[at("15:08","2026-12-18"),at("15:08","2026-12-18")]), \
                patch.object(analyst,"relay",return_value=response) as relay:
            (Path(root)/"relay").write_text("token-for-tests")
            result=analyst.assess(market,"盘后测试",records,True)
        payload=json.loads(relay.call_args.args[2]["messages"][1]["content"])
        self.assertEqual(payload["历史样本校准"],history_context)
        self.assertEqual(payload["候选个股池"],[candidate])
        self.assertIn("反人性买卖点",result["text"])
        self.assertIn("观察期判断逻辑",result["text"])
        self.assertEqual(result["historicalContext"],history_context)
        self.assertEqual(result["watchlist"][0]["名称"],"样例核心")
        self.assertEqual(result["watchlist"][0]["板块与角色"],["板块领涨"])

    def test_ai_watchlist_rejects_unknown_codes_and_uses_canonical_names(self):
        pool=[dict(代码="000001",名称="平安样例",盘面角色=["主线领涨"],板块关系=[])]
        rows=[dict(代码="1",逻辑判断="无效代码不应被接受。"),
              dict(代码="000001",名称="模型编造名称",逻辑判断="代码必须使用行情源名称。",
                   支持证据=["代码来自行情快照。"],反证与矛盾="目前可核验证据仍然有限。",
                   观察点="等待明日验证。",撤销观察条件="若结构明显走坏则撤销。"),
              dict(代码="999999",逻辑判断="候选池外的名称应被隐藏。")]
        result=analyst.validate_watchlist(rows,pool)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["名称"],"平安样例")
        self.assertEqual(result[0]["代码"],"000001")

    def test_refresh_and_duplicate_submit(self):
        h=Mock(path="/state",headers={})
        with patch.object(svc.MODEL,"submit") as task, patch.object(svc,"BUSY","分析中"):
            svc.Handler.do_GET(h)
            h.reply.assert_called_once_with(200,svc.CACHED)
            h.path="/analyze"
            svc.Handler.do_POST(h)
            self.assertEqual(h.reply.call_args.args[0],403)
            h.headers={"X-Lao-Action":"review"}
            svc.Handler.do_POST(h)
            self.assertEqual(h.reply.call_args.args[0],409)
            task.assert_not_called()

    def test_intraday_post_uses_the_shared_manual_budget_and_same_origin(self):
        h=Mock(path="/analyze/intraday",headers={"X-Lao-Action":"intraday","Sec-Fetch-Site":"cross-site"})
        svc.Handler.do_POST(h)
        self.assertEqual(h.reply.call_args.args[0],403)
        h.headers["Sec-Fetch-Site"]="same-origin"
        t=at("13:20")
        c=dict(day="2026-12-15",calls={"manual":12})
        report=dict(day=c["day"],time="13:20",closed=False,times=["13:20"],series={"600001":{}})
        book=Mock(data={"day":c["day"],"time":"13:20","times":["13:20"],"series":{"600001":{}}},
                  snapshot=("hash",json.dumps(report).encode(),None))
        with tempfile.TemporaryDirectory() as tmp,patch.object(svc,"STATE",Path(tmp)), \
                patch.object(svc,"now",return_value=t),patch.object(svc,"LATEST",dict(day=c["day"],time="13:20",auction=False)), \
                patch.object(svc,"CONTROL",c),patch.object(svc,"MANUAL",0),patch.object(svc,"REFRESH",""), \
                patch.object(svc,"BUSY",""),patch.object(svc,"MINUTES",book),patch.object(svc,"SCAN") as scan, \
                patch.object(svc.MODEL,"submit") as model,patch.object(svc,"state"), \
                patch.object(svc.threading,"Thread") as worker:
            scan.locked.return_value=False
            svc.Handler.do_POST(h)
            self.assertEqual(h.reply.call_args.args[0],429)
            worker.assert_not_called()
            c["calls"]["manual"]=0
            svc.Handler.do_POST(h)
            self.assertEqual(h.reply.call_args.args[0],202)
            worker.assert_not_called()
            self.assertEqual(model.call_args.args[0],svc.analyze_intraday_snapshot)
            self.assertEqual(model.call_args.args[3],"盘中全面 AI 分析")
            self.assertEqual(svc.BUSY,"盘中全面 AI 分析")
            svc.BUSY=""
            svc.REFRESH=""
            h.path="/analyze"
            h.headers["X-Lao-Action"]="review"
            svc.Handler.do_POST(h)
            self.assertEqual(h.reply.call_args.args[0],429)

    def test_state_supports_conditional_reads_and_closed_snapshots(self):
        d,theme=fixture(close=True)
        report=screen(d,[theme])
        book=Mock(data={"day":d["day"],"time":"15:00","times":report["times"],"series":report["series"]},
                  snapshot=("hash",b"{}"))
        with patch.object(svc,"LATEST",dict(day=d["day"],time="15:00",auction=False)), \
                patch.object(svc,"MINUTES",book),patch.object(svc,"now",return_value=at("15:26")), \
                patch.object(svc,"CONTROL",{}),patch.object(svc,"HISTORY",[]), \
                patch.object(svc,"INTRADAY_ANALYSIS",None):
            svc.state()
            body=json.loads(svc.CACHED)
            self.assertTrue(body["canAnalyze"])
            self.assertEqual(body["analysisMode"],"最近可用")
            req=Mock(path="/state",headers={"If-None-Match":"W/"+svc.STATE_TAG})
            handler=object.__new__(svc.Handler)
            handler.path=req.path;handler.headers=req.headers
            handler.send_response=Mock();handler.send_header=Mock();handler.end_headers=Mock()
            handler.do_GET()
            handler.send_response.assert_called_once_with(304)
            handler.end_headers.assert_called_once()

    def test_intraday_post_accepts_a_completed_close_snapshot(self):
        t=at("15:26")
        report=dict(day="2026-12-15",time="15:00",closed=True,times=["15:00"],series={"600001":{}})
        book=Mock(data={"day":"2026-12-15","time":"15:00","times":["15:00"],"series":{"600001":{}}},
                  snapshot=("hash",json.dumps(report).encode(),None))
        with tempfile.TemporaryDirectory() as tmp,patch.object(svc,"STATE",Path(tmp)), \
                patch.object(svc,"now",return_value=t), \
                patch.object(svc,"LATEST",dict(day="2026-12-15",time="15:00",auction=False)), \
                patch.object(svc,"MINUTES",book),patch.object(svc,"CONTROL",dict(day="2026-12-16",calls={"manual":0})), \
                patch.object(svc,"MANUAL",0),patch.object(svc,"BUSY",""),patch.object(svc,"REFRESH",""), \
                patch.object(svc,"SCAN") as scan,patch.object(svc.MODEL,"submit") as model,patch.object(svc,"state"):
            scan.locked.return_value=False
            h=Mock(path="/analyze/intraday",headers={"X-Lao-Action":"intraday","Sec-Fetch-Site":"same-origin"})
            svc.Handler.do_POST(h)
            self.assertEqual(h.reply.call_args.args[0],202)
            self.assertEqual(svc.BUSY,"最近盘面 AI 分析")
            self.assertEqual(model.call_args.args[0],svc.analyze_intraday_snapshot)
            self.assertEqual(model.call_args.args[3],"最近盘面 AI 分析")

    def test_intraday_rejects_mixed_times_and_filters_relay_references(self):
        d,theme=fixture()
        report=screen(d,[theme])
        for s in [theme["leader"],*theme["caps"]]:s["pct"]=1
        market=dict(day=d["day"],time=d["time"],prior="2026-12-15",auction=False,indices=[],events=[],
            previous="分歧",board=None,history=[],gaps={},ladder=[],trail=[],timeline=[],
            sample=d["day"]+"T"+d["time"]+":05+08:00",
            market=dict(cycle=51,gain=50,pain=37),wide=dict(share=58),themes=[theme],
            groups={k:{} for k in ("昨日涨停","昨日三板及以上","今日涨停","今日跌停","今日炸板","高位断板")},
            context=dict(missing=[],news=[dict(time="2026-12-16 15:30:00",title="不应进入快照")]))
        with self.assertRaisesRegex(ValueError,"快照时点不一致"):
            analyst.assess_intraday(dict(market,time="13:40"),report,"测试")
        answer=dict(总览="观察组短时修复但跟随需要确认",情绪阶段="赚钱效应回升且亏钱效应收敛",
            板块研判=[dict(板块="不存在",判断="判断",依据="依据"),dict(板块=theme["title"],判断="分歧",依据="中军表现")],
            分时组合=[dict(名称="三股比较",代码列表=["600002","600001","600003","999999","600001"],分时规则编号="S1"),
                      dict(名称="无效",代码列表=["999999","600001"])],
            关键节点=[dict(时间="15:00",节点="无效",证据="没有"),dict(节点="候选反超",分时规则编号="S1")],
            风险清单=[],后续观察=[])
        result=dict(model=analyst.DEFAULT_MODEL,choices=[dict(message=dict(content=json.dumps(answer)))])
        with tempfile.TemporaryDirectory() as root,patch.dict("os.environ",{"CREDENTIALS_DIRECTORY":root}), \
                patch.object(analyst,"now",return_value=at(d["time"],d["day"])),patch.object(analyst,"relay",return_value=result) as relay:
            (Path(root)/"relay").write_text("token-for-tests")
            item=analyst.assess_intraday(market,report,"测试")
        payload=json.loads(relay.call_args.args[2]["messages"][1]["content"])
        self.assertNotIn('"values"',json.dumps(payload))
        self.assertEqual(payload["快讯"],[])
        self.assertEqual(len(item["results"]["板块研判"]),1)
        self.assertEqual(item["results"]["分时组合"][0]["代码列表"],["600002","600001","600003"])
        self.assertEqual(len(item["results"]["分时组合"]),1)
        self.assertEqual(len(item["results"]["关键节点"]),1)
        self.assertEqual(item["plot"]["time"],market["time"])
        self.assertEqual(set(item["plot"]["series"]),{"600002","600001","600003"})
        self.assertEqual(item["plot"]["series"]["600002"]["values"],report["series"]["600002"]["values"])

    def test_failed_intraday_analysis_keeps_the_previous_result(self):
        with patch.object(svc,"assess_intraday",side_effect=RuntimeError("Relay HTTP 503")), \
                patch.object(svc,"BUSY","盘中全面 AI 分析"),patch.object(svc,"FAIL",""), \
                patch.object(svc,"INTRADAY_ANALYSIS",{"quote":"旧快照"}),patch.object(svc,"state"):
            with self.assertLogs(level="ERROR"):
                svc.analyze_intraday_snapshot({},{},"盘中全面 AI 分析")
            self.assertEqual(svc.INTRADAY_ANALYSIS,{"quote":"旧快照"})
            self.assertEqual(svc.BUSY,"")
            self.assertIn("Relay HTTP 503",svc.FAIL)
