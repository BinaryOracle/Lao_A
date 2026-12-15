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
