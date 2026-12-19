"""Point-in-time A-share contrarian and crowded-exit evidence.

These are review scenarios, never orders. Thresholds intentionally reuse the
live engine's observable event rules and sector/mood state labels.
"""
from statistics import mean


HISTORICAL_BASELINES = [
    {
        "标题": "核心补跌后不要默认抄底",
        "数据": "2025年32个完整样本，全组第五日中位数+3.40%；2026年65个样本为-1.29%，全组五日上涨28/65。2026年原龙次日中位数-0.66%，第五日-2.61%。",
        "口径": "固定观察组、补跌日收盘起算，按事件取中位数。",
    },
    {
        "标题": "卡位候选仍需后续验证",
        "数据": "2025年可评估候选29个，确认接替7个；2026年38个，确认12个、失败22个、仅个股独立4个。",
        "口径": "固定观察组，候选后两日观察；样本受人工观察组选择影响。",
    },
    {
        "标题": "利好高开看价格承接，不做单因果判断",
        "数据": "正向业绩预告后高开至少3%的样本，2025年394次中57.36%收低于开盘；2026年至11月20日455次中51.21%收低于开盘。",
        "口径": "事件等权价格样本；高开组不是因果对照，不能推导所有利好必兑现。",
    },
]

_PANIC = {"冰点", "退潮", "弱势"}
_TOP = {"主升", "加速"}
_RISK = {"分歧", "退潮"}


def _num(obj, key, default=None):
    value = obj.get(key) if isinstance(obj, dict) else None
    return value if isinstance(value, (int, float)) and value == value else default


def _pct(value, digits=1):
    return "缺" if value is None else f"{value:+.{digits}f}%"


def _card(title, theme, subject, evidence, confirm, invalidate, kind):
    return {
        "场景": title,
        "板块": theme or "全市场",
        "标的": subject or "板块整体",
        "性质": kind,
        "证据": evidence,
        "确认条件": confirm,
        "失效条件": invalidate,
        "状态": "待验证",
    }


def build_scenarios(market):
    """Build auditable reversal candidates and consensus-risk observations."""
    if not isinstance(market, dict):
        return {"逆向机会候选": [], "一致性兑现风险": [], "历史校准": HISTORICAL_BASELINES}

    mood = market.get("market") or {}
    breadth = market.get("wide") or {}
    groups = market.get("groups") or {}
    themes = market.get("themes") or []
    opportunities, exits = [], []

    # A panic-to-repair transition is only surfaced after breadth/price have
    # already met the engine's repair classification. It is not a blind dip buy.
    phase, previous = mood.get("phase"), market.get("previous")
    if phase == "修复" and previous in _PANIC:
        opportunities.append(_card(
            "恐慌阶段后的首次修复",
            "全市场",
            "市场广度与强弱分",
            [f"情绪阶段 {previous} → {phase}",
             f"上涨占比 {(_num(breadth, 'share')):.1f}%" if _num(breadth, 'share') is not None else "上涨占比缺失",
             f"赚钱效应 {_num(mood, 'gain'):.1f}，亏钱效应 {_num(mood, 'pain'):.1f}" if _num(mood, 'gain') is not None and _num(mood, 'pain') is not None else "盈亏效应分数缺失",
             f"情绪较前值 {_num(mood, 'change'):+.1f} 分" if _num(mood, 'change') is not None else "情绪变化缺失"],
            "下一交易日上涨面维持、赚钱效应继续修复，且跌停/昨日弱势股负反馈不扩散。",
            "修复仅由少数高标拉动，或中位股、昨日弱势股再度扩大亏损。",
            "逆向观察候选",
        ))

    # A strong theme's first divergence-to-repair transition is a different
    # setup from a panic bounce. Require recent category, trend and breadth
    # so a random rebound in a decaying or one-stock theme cannot qualify.
    for t in sorted(themes, key=lambda row: _num(row, "heat", 0), reverse=True):
        if len(opportunities) >= 3:
            break
        if not isinstance(t, dict) or t.get("phase") != "修复" or t.get("previous") != "分歧":
            continue
        if t.get("tag") not in {"分歧回流", "回流修复"}:
            continue
        if t.get("category") not in {"主线", "活跃热点"}:
            continue
        n, up = _num(t, "n"), _num(t, "nup")
        rate = up / n if n else None
        leader = t.get("leader") or {}
        cap, heat, five = _num(t, "cap"), _num(t, "heat"), _num(t, "five")
        ret = _num(t, "ret")
        if (rate is None or rate < .60 or cap is None or cap < 0 or
                _num(leader, "pct") is None or leader["pct"] < 0 or
                heat is None or heat < 60 or five is None or five <= 0 or ret is None or ret <= 0):
            continue
        opportunities.append(_card(
            "强势板块分歧后的回流观察",
            t.get("title"),
            (leader.get("name") or "板块核心") + " / 中军",
            [f"板块阶段 {t.get('previous')} → {t.get('phase')}（{t.get('tag')}）",
             f"热度 {heat:.1f}，近五日板块收益 {_pct(five)}，当日 {_pct(ret)}",
             f"上涨成员 {up:.0f}/{n:.0f}（{rate:.1%}），中军均值 {_pct(cap)}，领涨股 {_pct(leader['pct'])}"],
            "下一交易日核心相对强度仍在、容量股不转负，且板块至少半数成员维持上涨；再判断是否由分歧转向可持续的一致。",
            "核心高开后持续跌回开盘价下方、容量股转负、上涨面跌破一半，或情绪转为退潮。",
            "分歧转一致观察",
        ))

    # Formerly weak sectors qualify only after the computed phase changes and
    # breadth/capacity evidence supports the rebound.
    repair_rows = sorted(themes, key=lambda t: _num(t, "heat", 0), reverse=True)
    for t in repair_rows:
        if len(opportunities) >= 3:
            break
        if not isinstance(t, dict) or t.get("phase") != "修复" or t.get("previous") not in _PANIC:
            continue
        n, up = _num(t, "n"), _num(t, "nup")
        rate = up / n * 100 if n else None
        cap = _num(t, "cap")
        leader = t.get("leader") or {}
        if rate is None or rate < 50 or cap is None or cap < 0:
            continue
        opportunities.append(_card(
            "前期弱势板块首次扩散修复",
            t.get("title"),
            (leader.get("name") or "板块") + " / 中军",
            [f"板块状态 {t.get('previous')} → {t.get('phase')}（{t.get('tag') or '修复'}）",
             f"板块涨跌幅 {_pct(_num(t, 'ret'))}，上涨 {up:.0f}/{n:.0f}（{rate:.1f}%）",
             f"中军均值 {_pct(cap)}，领涨股 {_pct(_num(leader, 'pct'))}"],
            "下一交易日仍有板块扩散，中军不转负，领涨股相对强度没有快速消失。",
            "只有单只高标冲高、上涨成员不足一半，或中军重新转弱。",
            "逆向观察候选",
        ))

    # The engine's replacement candidate is a high-risk transition. Only
    # '初步卡位' with broad follow-through is promoted, and remains unconfirmed.
    for t in repair_rows:
        if len(opportunities) >= 3:
            break
        if not isinstance(t, dict):
            continue
        c = t.get("candidate") or {}
        if c.get("state") != "初步卡位" or not c.get("new"):
            continue
        followers, peers = _num(c, "followers"), _num(c, "peers")
        leader = t.get("leader") or {}
        caps = [x for x in t.get("caps", []) if _num(x, "pct") is not None]
        cap = mean(x["pct"] for x in caps) if caps else _num(t, "cap")
        opportunities.append(_card(
            "老核心补跌后的卡位尝试",
            t.get("title"),
            c.get("name") or c.get("new"),
            [f"原领涨 {leader.get('name', '缺')} {_pct(_num(leader, 'pct'))}",
             f"候选当日 {_pct(_num(c, 'newR'))}，近三日 {_pct(_num(c, 'three'))}",
             f"同组跟随 {followers or 0}/{peers or 0}，中军均值 {_pct(cap)}",
             f"板块状态 {t.get('phase')} / {t.get('tag')}"],
            "卡位股保持强于原核心，下一交易日仍有至少半数可比成员跟随，中军不转弱；同时确认该股可交易。",
            "只有候选个股独涨、同组扩散消失、容量股走弱，或候选封在无法参与的一字涨停/跌停。",
            "高风险逆向候选",
        ))

    # Close-confirmed crossover with peer breadth is a rare, observable
    # reversal clue already screened by the minute engine.
    reviewed = (market.get("intradayReview") or {}).get("精选", [])
    for event in reviewed:
        if len(opportunities) >= 3:
            break
        if event.get("类型") != "板内卡位" or event.get("现象") != "反超有跟随":
            continue
        if event.get("其他可比") and 2 * (event.get("其他跟随") or 0) < event["其他可比"]:
            continue
        moves = event.get("五分钟变化百分点") or []
        close = event.get("收盘涨幅") or []
        opportunities.append(_card(
            "分时反超且收盘保留跟随",
            event.get("板块"),
            event.get("甲") or "候选股",
            [f"发生时间 {event.get('时间', '缺')}",
             f"原核心 {event.get('乙', '缺')}；五分钟变化 {moves}",
             f"收盘涨幅对照 {close}；同组跟随 {event.get('其他跟随', 0)}/{event.get('其他可比', 0)}"],
            "次日仍保持相对强度，且板块中军和多数成员不转弱。",
            "次日高开后持续低于开盘、跟随成员消失，或原核心重新收复相对强度。",
            "分时反转观察",
        ))

    # Consensus exit observations are generated from broad, repeated evidence,
    # not a single red candle or an assumed catalyst.
    gap = market.get("gaps") or {}
    gap_n, gap_negative, gap_move = (_num(gap, "n", 0), _num(gap, "negative", 0), _num(gap, "intra"))
    if gap_n >= 20 and gap_negative / gap_n >= .70 and gap_move is not None and gap_move <= -2:
        exits.append(_card(
            "高开组普遍跌回开盘价下方",
            "全市场高开股",
            f"高开≥3%样本 {gap_n:.0f} 只",
            [f"低于开盘 {gap_negative:.0f}/{gap_n:.0f}（{gap_negative/gap_n:.1%}）",
             f"组内开盘至今均值 {_pct(gap_move)}",
             f"其中跌破前收 {_num(gap, 'red', 0):.0f} 只"],
            "核对催化是否已被预期、相关板块与容量股是否同步走弱；后续观察开盘价能否收复。",
            "高开组快速收复开盘价，板块宽度与中军同步改善；价格数据本身不能证明利好兑现。",
            "一致性兑现观察",
        ))

    failed, sealed = groups.get("今日炸板", {}), groups.get("今日涨停", {})
    fail_n, sealed_n = _num(failed, "n", 0), _num(sealed, "n", 0)
    fail_rate = fail_n / (fail_n + sealed_n) if fail_n + sealed_n else 0
    if fail_n >= 15 and fail_rate >= .45:
        exits.append(_card(
            "涨停接力分歧扩散",
            "全市场连板与涨停梯队",
            "涨停 / 炸板样本",
            [f"炸板 {fail_n:.0f} 只，收盘涨停 {sealed_n:.0f} 只",
             f"炸板占触板样本 {fail_rate:.1%}",
             f"昨日三板及以上开盘至今均值 {_pct(_num(groups.get('昨日三板及以上', {}), 'intra'))}"],
            "观察次日昨日高位股溢价、晋级率和跌停扩散是否继续恶化。",
            "炸板率回落且昨日高位梯队出现真实晋级、容量股同步企稳。",
            "一致性兑现观察",
        ))

    if previous in {"升温", "高潮"} and phase in _RISK:
        exits.append(_card(
            "市场情绪由升温转向分歧",
            "全市场",
            "高位接力与昨强股",
            [f"情绪阶段 {previous} → {phase}",
             f"情绪变化 {_num(mood, 'change'):+.1f} 分" if _num(mood, "change") is not None else "情绪变化缺失",
             f"赚钱效应 {_num(mood, 'gain'):.1f} / 亏钱效应 {_num(mood, 'pain'):.1f}" if _num(mood, 'gain') is not None and _num(mood, 'pain') is not None else "盈亏效应分数缺失",
             f"上涨占比 {_num(breadth, 'share'):.1f}%" if _num(breadth, 'share') is not None else "上涨占比缺失"],
            "观察昨日涨停和高位断板组的隔日可交易溢价，指数反弹不能替代接力验证。",
            "情绪分歧只来自个别板块，广度、昨强股和中军承接保持。",
            "拥挤度转弱观察",
        ))

    for t in repair_rows:
        if len(exits) >= 4:
            break
        if not isinstance(t, dict) or t.get("previous") not in _TOP or t.get("phase") not in _RISK:
            continue
        leader = t.get("leader") or {}
        caps = [x for x in t.get("caps", []) if _num(x, "pct") is not None]
        cap = mean(x["pct"] for x in caps) if caps else _num(t, "cap")
        n, up = _num(t, "n"), _num(t, "nup")
        if _num(leader, "pct", 0) >= 0 or cap is None or cap >= 0 or not n or up / n > .5:
            continue
        exits.append(_card(
            "主升 / 加速转为核心与中军共弱",
            t.get("title"),
            leader.get("name") or "原领涨与中军",
            [f"板块阶段 {t.get('previous')} → {t.get('phase')}（{t.get('tag')}）",
             f"领涨股 {_pct(_num(leader, 'pct'))}，中军均值 {_pct(cap)}",
             f"上涨成员 {up:.0f}/{n:.0f}，板块涨跌幅 {_pct(_num(t, 'ret'))}"],
            "次日看原核心是否继续补跌、容量股是否重新转强，避免把单只卡位当作整组反转。",
            "多数成员回到开盘价上方且中军承接转正，原核心停止扩大亏损。",
            "主线拥挤度转弱观察",
        ))

    return {
        "逆向机会候选": opportunities[:3],
        "一致性兑现风险": exits[:4],
        "历史校准": HISTORICAL_BASELINES,
    }


def build_candidate_pool(market):
    """Collect compact, sourced stock profiles for AI review without selecting a watchlist."""
    if not isinstance(market, dict):
        return []

    pool = {}

    def add(stock, role, relation=None, relay=None, source=None):
        if not isinstance(stock, dict):
            return
        code = str(stock.get("code") or stock.get("s") or stock.get("new") or "").split(".")[0]
        name = stock.get("name")
        if len(code) != 6 or not code.isdigit() or not name:
            return
        row = pool.setdefault(code, {
            "代码": code, "名称": name, "当日涨幅": None, "开盘涨幅": None,
            "开盘至收盘": None, "最高回撤": None, "盘面角色": [],
            "板块关系": [], "接力数据": [], "其他线索": [],
        })
        for key, aliases in {
            "当日涨幅": ("pct", "r", "newR"), "开盘涨幅": ("open",),
            "开盘至收盘": ("intra",), "最高回撤": ("dd",),
        }.items():
            if row[key] is None:
                row[key] = next((_num(stock, k) for k in aliases if _num(stock, k) is not None), None)
        if role and role not in row["盘面角色"]:
            row["盘面角色"].append(role)
        if relation and relation not in row["板块关系"]:
            row["板块关系"].append(relation)
        if relay and relay not in row["接力数据"]:
            row["接力数据"].append(relay)
        if source and source not in row["其他线索"]:
            row["其他线索"].append(source)

    for theme in market.get("themes") or []:
        if not isinstance(theme, dict):
            continue
        relation = {
            "板块": theme.get("title"), "类别": theme.get("category"),
            "当前阶段": theme.get("phase"), "前一阶段": theme.get("previous"),
            "阶段标记": theme.get("tag"), "热度": _num(theme, "heat"),
            "板块涨幅": _num(theme, "ret"), "上涨家数": _num(theme, "nup"),
            "成分数": _num(theme, "n"), "中军均值": _num(theme, "cap"),
            "近五日板块涨幅": _num(theme, "five"),
        }
        # Give the model the complete observed theme membership so it can
        # identify an unanticipated follower or a decaying former leader.
        # The role tags below describe evidence; they do not rank or filter
        # the model's watchlist.
        for member in theme.get("members") or []:
            add(member, "板块成分", relation)
        add(theme.get("leader"), "板块领涨", relation)
        for cap in theme.get("caps") or []:
            add(cap, "容量股", relation)
        add(theme.get("best"), "当日最强", relation)
        candidate = theme.get("candidate") or {}
        if candidate.get("new"):
            member = next((x for x in (theme.get("members") or [])
                           if isinstance(x, dict) and str(x.get("code")) == str(candidate["new"])), {})
            candidate_stock = dict(member)
            candidate_stock.update(code=candidate["new"], name=candidate.get("name") or member.get("name"),
                                   pct=candidate.get("newR", member.get("pct")))
            add(candidate_stock, "卡位候选", relation,
                {k: candidate.get(k) for k in ("state", "newR", "three", "followers", "peers", "edge")
                 if candidate.get(k) is not None})

    # The ladder is a source universe, not a pre-ranked AI answer. Preserve all
    # rows already supplied by the point-in-time engine.
    for stock in market.get("ladder") or []:
        if not isinstance(stock, dict):
            continue
        add(stock, "连板梯队", relay={k: stock.get(k) for k in
            ("y", "h", "r", "open", "intra", "failed", "down", "recover")})

    # Keep the complete anomaly/liquidity boardlist. The upstream engine has
    # already narrowed this to notable price-action records. Do not rank or
    # truncate stocks here because the model needs to compare relationships.
    board_rows = [x for x in (market.get("boardlist") or []) if isinstance(x, dict)]
    for stock in board_rows:
        roles = []
        if _num(stock, "h", 0) or _num(stock, "y", 0):
            roles.append("涨停与连板观察")
        if stock.get("failed"):
            roles.append("炸板观察")
        if stock.get("down"):
            roles.append("跌停负反馈")
        if (_num(stock, "open", 0) or 0) >= 3 and (_num(stock, "intra", 0) or 0) < 0:
            roles.append("高开回落")
        add(stock, " / ".join(roles) or "成交活跃观察", source={k: stock.get(k) for k in
            ("amt", "r", "open", "intra", "dd", "failed", "down", "recover")})

    # Attach same-day disclosed seat totals to the corresponding stock profile.
    board = market.get("board") or {}
    for stock in board.get("picks") or []:
        if not isinstance(stock, dict):
            continue
        add(stock, "龙虎榜披露", source={k: stock.get(k) for k in
            ("theme", "合计", "机构专用", "游资关联", "股通")})

    # A name-only gap sample is joined only when its name maps unambiguously to
    # an existing six-digit stock profile.
    names = {}
    for code, row in pool.items():
        names.setdefault(row["名称"], []).append(code)
    for gap in (market.get("gaps") or {}).get("examples", []):
        matches = names.get(gap.get("name"), []) if isinstance(gap, dict) else []
        if len(matches) == 1:
            pool[matches[0]]["其他线索"].append({k: gap.get(k) for k in ("open", "pct", "intra")})

    # Join close-confirmed intraday comparisons only on unambiguous stock names.
    review = market.get("intradayReview") or {}
    for event in review.get("精选", []):
        if not isinstance(event, dict):
            continue
        for side in ("甲", "乙"):
            matches = names.get(event.get(side), [])
            if len(matches) != 1:
                continue
            pool[matches[0]]["其他线索"].append({k: event.get(k) for k in
                ("时间", "类型", "现象", "板块", "五分钟变化百分点", "十分钟相关", "收盘涨幅", "其他跟随", "其他可比")})

    for row in pool.values():
        if row["开盘至收盘"] is None and row["当日涨幅"] is not None and row["开盘涨幅"] is not None:
            denominator = 1 + row["开盘涨幅"] / 100
            if denominator > 0:
                row["开盘至收盘"] = round(100 * ((1 + row["当日涨幅"] / 100) / denominator - 1), 3)

    return [pool[k] for k in sorted(pool)]
