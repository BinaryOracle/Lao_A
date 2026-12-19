import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "live"))
from anti_bias import build_historical_context, build_candidate_pool


def theme(title="旧热点", **updates):
    row = dict(title=title, phase="修复", previous="退潮", tag="首次修复",
               heat=71, ret=2.1, n=4, nup=3, cap=0.8,
               leader=dict(name="旧龙头", pct=2.5), caps=[dict(name="容量股", pct=.8)],
               candidate=None)
    row.update(updates)
    return row


class TestAntiBias(unittest.TestCase):
    def test_candidate_pool_merges_theme_roles_and_preserves_raw_facts(self):
        main = theme("强势主线", phase="主升", previous="主升", tag="延续",
                     category="主线", ret=3.2, heat=84,
                     leader=dict(code="600001", name="主线核心", pct=5.1, open=2.2, limit=False),
                     caps=[dict(code="600002", name="容量承接", pct=1.8, limit=False)],
                     members=[dict(code="600001", name="主线核心", pct=5.1)])
        repair = theme("分歧回流", phase="修复", previous="分歧", tag="分歧回流",
                       category="活跃热点", ret=2.4, heat=76,
                       leader=dict(code="000003", name="回流核心", pct=3.3, limit=False),
                       members=[dict(code="300004", name="卡位候选", pct=7.0)])
        repair["candidate"] = dict(state="初步卡位", name="卡位候选", new="300004",
                                  newR=7.0, three=8.2, followers=3, peers=4)
        m = dict(themes=[main, repair], boardlist=[], ladder=[dict(s="000005", name="高位接力",
                 h=3, y=2, r=4.1, open=1.0, intra=3.0, failed=False)])

        rows = build_candidate_pool(m)
        by_code = {row["代码"]: row for row in rows}
        self.assertIn("600001", by_code)
        self.assertIn("600002", by_code)
        self.assertIn("300004", by_code)
        self.assertIn("000005", by_code)
        self.assertIn("板块领涨", by_code["600001"]["盘面角色"])
        self.assertIn("连板梯队", by_code["000005"]["盘面角色"])
        self.assertEqual(by_code["600001"]["当日涨幅"], 5.1)
        self.assertEqual(by_code["300004"]["板块关系"][0]["板块"], "分歧回流")

    def test_candidate_pool_includes_full_boardlist_instead_of_top_n_shortlisting(self):
        rows=[dict(s=f"600{i:03d}",name=f"样本{i}",r=i/10,open=0,intra=0,amt=60)
              for i in range(100)]
        pool=build_candidate_pool(dict(themes=[],ladder=[],boardlist=rows))
        self.assertEqual(len(pool),100)
        self.assertEqual([x["代码"] for x in pool],sorted(x["代码"] for x in pool))

    def test_candidate_pool_deduplicates_codes_without_a_fixed_candidate_threshold(self):
        row = theme("同一主线", phase="主升", previous="主升", category="主线",
                    leader=dict(code="600001", name="核心", pct=2, limit=False),
                    caps=[dict(code="600001", name="核心", pct=2, limit=False)])
        row["candidate"] = dict(state="仅逆势独立", name="核心", new="600001", newR=2)
        rows = build_candidate_pool(dict(themes=[row], boardlist=[], ladder=[]))
        self.assertEqual(sum(item["代码"] == "600001" for item in rows), 1)
        self.assertEqual(build_candidate_pool(dict(themes=[], boardlist=[], ladder=[])), [])

    def test_candidate_pool_retains_counterevidence_and_weak_card_attempt_for_ai_review(self):
        row = theme("弱势卡位", phase="退潮", previous="退潮", tag="龙头补跌",
                    category="前期热点", n=5, nup=1, cap=-2,
                    leader=dict(code="600001", name="旧核心", pct=-10, limit=True))
        row["candidate"] = dict(state="卡位尝试", name="独涨股", new="000002",
                                newR=8, three=12, followers=0, peers=4)
        rows = build_candidate_pool(dict(themes=[row], boardlist=[], ladder=[]))
        by_code = {item["代码"]: item for item in rows}
        self.assertIn("000002", by_code)
        self.assertIn("卡位候选", by_code["000002"]["盘面角色"])
        self.assertIn("龙头补跌", by_code["600001"]["板块关系"][0]["阶段标记"])

    def test_historical_context_never_prelabels_today_buy_or_sell_scenarios(self):
        panic = dict(previous="退潮", market=dict(phase="修复", gain=75, pain=20),
                     wide=dict(share=85), themes=[theme(phase="修复", nup=4, cap=2)],
                     groups={"今日炸板":dict(n=100)}, gaps=dict(n=200, negative=200, intra=-9))
        collapse = dict(previous="高潮", market=dict(phase="退潮", gain=10, pain=95),
                        wide=dict(share=5), themes=[theme(phase="退潮", nup=0, cap=-9)],
                        groups={"今日炸板":dict(n=0)}, gaps=dict(n=0, negative=0, intra=0))
        a, b = build_historical_context(panic), build_historical_context(collapse)
        self.assertEqual(a, b)
        self.assertEqual(len(a["历史校准"]), 3)
        self.assertIn("不按阈值生成买点、卖点或观察名单", a["方法边界"])
        self.assertNotIn("逆向机会候选", a)
        self.assertNotIn("一致性兑现风险", a)


if __name__ == "__main__":
    unittest.main()
