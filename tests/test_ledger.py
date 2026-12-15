import sys
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"board"))
from ledger import (INST, DAILY, SPECIAL, RANGE, CHANNEL, TAGGED, BROKER,
                    amounts, classify, kind, merge, normalize)


def line(name, b, s, code="0", sec="000001.SZ", uid="1"):
    return dict(OPERATEDEPT_NAME=name, OPERATEDEPT_CODE=code, BUY=b, SELL=s,
                TRADE_DATE="2026-12-15", SECUCODE=sec, TRADE_ID=uid)


def header(sec, uid, reason, b=9):
    return dict(TRADE_DATE="2026-12-15", SECUCODE=sec, TRADE_ID=uid,
                SECURITY_TYPE_CODE="058001001", SECURITY_CODE=sec[:6],
                SECURITY_NAME_ABBR="示例", MARKET=sec[-2:], EXPLANATION=reason,
                CHANGE_RATE=1, BILLBOARD_BUY_AMT=b, BILLBOARD_SELL_AMT=5,
                BILLBOARD_NET_AMT=b-5)


class TestLedger(unittest.TestCase):
    def test_pool_missing_codes(self):
        from source import pool
        def mock(codes):
            return dict(data=dict(qdate=20261215, tc=2, pool=[dict(c=c,n=c) for c in codes]))
        with patch("source.get", side_effect=[mock(["a","a"]),mock(["b","b"])]):
            self.assertEqual([v[0] for v in pool("ZT","2026-12-10")], ["a","b"])
        with patch("source.get", return_value=mock(["a","a"])):
            self.assertRaises(ValueError, pool, "ZT","2026-12-10")

    def test_merge_anonymous(self):
        a = line(INST, 3.01, 2)
        b = line(INST, 1, 5)
        rows = merge([a, a, b], [b, a], {})
        self.assertEqual(len(rows), 3)
        self.assertEqual(amounts(rows), [702, 900, -198])
        self.assertEqual(rows[-1]["sr"], 1)

    def test_shanghai(self):
        a = line("营业部", 5, None, "10")
        b = line("营业部", None, 8, "10")
        self.assertEqual(amounts(merge([a], [], {})), [500, None, 500])
        self.assertEqual(len(merge([a], [b], {})), 1)
        self.assertEqual(len(merge([line(INST, 5, None)], [line(INST, None, 8)], {})), 2)
        self.assertEqual(amounts([]), [None, None, None])

    def test_unknowns(self):
        self.assertEqual(kind("日换手率", []), DAILY)
        self.assertEqual(kind("连续三个交易日", []), RANGE)
        self.assertEqual(kind("严重异常期间", {"自然人"}), SPECIAL)
        self.assertNotEqual(kind("其他", []), DAILY)
        self.assertEqual(classify("沪股通专用", {"沪股通专用":["某人"]})[0], CHANNEL)
        labels = {"甲证券南京营业部":["示例"]}
        self.assertEqual(classify("甲证券南京营业部", labels)[0], TAGGED)
        self.assertEqual(classify("乙证券南京营业部", labels)[0], BROKER)

    def test_duplicate_reason_and_other_instrument(self):
        main = [header("000001.SZ",1,"日跌幅"), header("000001.SZ",2,"日换手"),
                header("000001.SZ",3,"连续三个交易日"), header("600000.SH",4,"日涨幅")]
        rows = [line("营业部",9,5,sec=r["SECUCODE"],uid=str(r["TRADE_ID"])) for r in main]
        rows.append(line("转债营业部",1000,300,sec="111012.SH",uid="5"))
        doc = dict(day="2026-12-15", fetched="17:00", tables=[main,rows,rows,[]], pools={})
        result = normalize(doc,{})
        self.assertFalse(result["issues"])
        self.assertEqual(len(result["lists"]), 3)
        self.assertEqual(len(result["lists"][0]["reason"]), 2)
        main[0]["BILLBOARD_BUY_AMT"] = 2
        self.assertTrue(normalize(doc,{})["issues"])
        rows[0]["TRADE_DATE"] = "2000-01-01"
        self.assertRaises(ValueError, normalize, doc, {})


if __name__ == "__main__":
    unittest.main()
