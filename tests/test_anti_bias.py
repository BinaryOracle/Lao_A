import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "live"))
from anti_bias import build_scenarios, build_candidate_pool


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

    def test_no_candidate_without_a_confirmed_structure(self):
        m = dict(market=dict(phase="退潮", gain=20, pain=85), previous="弱势",
                 wide=dict(share=20), themes=[theme(phase="退潮", cap=-2, nup=1)],
                 groups={}, gaps={})
        result = build_scenarios(m)
        self.assertEqual(result["逆向机会候选"], [])
        self.assertEqual(result["一致性兑现风险"], [])
        self.assertEqual(len(result["历史校准"]), 3)

    def test_panic_repair_and_followed_replacement_are_candidates(self):
        m = dict(previous="退潮", market=dict(phase="修复", change=8.2, gain=71, pain=49),
                 wide=dict(share=58), groups={}, gaps={},
                 themes=[theme(), theme("补跌题材", phase="退潮", tag="龙头补跌", ret=-5.2,
                     nup=1, cap=.1, leader=dict(name="原核心", pct=-10.0),
                     candidate=dict(state="初步卡位", name="卡位股", new="000002", newR=6.2,
                                    three=5.1, followers=2, peers=3))])
        signals = build_scenarios(m)["逆向机会候选"]
        self.assertEqual(len(signals), 3)
        self.assertEqual(signals[0]["场景"], "恐慌阶段后的首次修复")
        replacement = next(x for x in signals if x["场景"] == "老核心补跌后的卡位尝试")
        self.assertIn("2/3", " ".join(replacement["证据"]))
        self.assertIn("下一交易日", replacement["确认条件"])
        self.assertIn("一字", replacement["失效条件"])

    def test_crowded_sell_requires_broad_thresholds_and_preserves_caveat(self):
        m = dict(previous="高潮", market=dict(phase="分歧", change=-9, gain=30, pain=75),
                 wide=dict(share=35), themes=[],
                 gaps=dict(n=25, negative=19, red=15, intra=-2.3),
                 groups={"今日炸板":dict(n=16), "今日涨停":dict(n=15),
                         "昨日三板及以上":dict(intra=-3.2)})
        signals = build_scenarios(m)["一致性兑现风险"]
        labels = [x["场景"] for x in signals]
        self.assertIn("高开组普遍跌回开盘价下方", labels)
        self.assertIn("涨停接力分歧扩散", labels)
        self.assertIn("市场情绪由升温转向分歧", labels)
        gap = next(x for x in signals if x["场景"].startswith("高开组"))
        self.assertIn("不能证明利好兑现", gap["失效条件"])

    def test_high_open_subset_alone_does_not_trigger(self):
        m = dict(market={}, wide={}, themes=[], groups={},
                 gaps=dict(n=19, negative=19, intra=-4))
        self.assertEqual(build_scenarios(m)["一致性兑现风险"], [])

    def test_strong_theme_divergence_to_repair_needs_breadth_and_capacity(self):
        row = theme("强势主线", phase="修复", previous="分歧", tag="分歧回流",
                    category="活跃热点",
                    heat=74, five=3.8, ret=2.4, n=5, nup=4, cap=1.1,
                    leader=dict(name="核心股", pct=3.2))
        m = dict(previous="分歧", market=dict(phase="修复", change=4.0, gain=66, pain=43),
                 wide=dict(share=57), themes=[row], groups={}, gaps={})
        signals = build_scenarios(m)["逆向机会候选"]
        self.assertEqual(len(signals), 1)
        self.assertEqual(signals[0]["场景"], "强势板块分歧后的回流观察")
        self.assertIn("分歧转一致", signals[0]["性质"])
        self.assertIn("下一交易日", signals[0]["确认条件"])

    def test_strong_theme_repair_is_suppressed_without_breadth_or_capacity(self):
        row = theme("假回流", phase="修复", previous="分歧", tag="分歧回流",
                    category="活跃热点",
                    heat=74, five=3.8, ret=2.4, n=5, nup=2, cap=-1.1,
                    leader=dict(name="独立上涨股", pct=8.0))
        m = dict(previous="分歧", market=dict(phase="修复", change=4.0, gain=66, pain=43),
                 wide=dict(share=57), themes=[row], groups={}, gaps={})
        self.assertEqual(build_scenarios(m)["逆向机会候选"], [])

    def test_single_stock_anomaly_does_not_receive_theme_repair_label(self):
        row = theme("单股异动", phase="修复", previous="分歧", tag="分歧回流",
                    category="异动", heat=74, five=3.8, ret=2.4,
                    n=5, nup=4, cap=1.1, leader=dict(name="强势股", pct=8.0))
        m = dict(previous="分歧", market=dict(phase="修复"), wide=dict(share=57),
                 themes=[row], groups={}, gaps={})
        self.assertEqual(build_scenarios(m)["逆向机会候选"], [])


if __name__ == "__main__":
    unittest.main()
