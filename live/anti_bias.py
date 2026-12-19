"""Historical A-share calibration and a sourced evidence pool for AI review."""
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

def _num(obj, key, default=None):
    value = obj.get(key) if isinstance(obj, dict) else None
    return value if isinstance(value, (int, float)) and value == value else default


def build_historical_context(_market=None):
    """Return historical reference samples without pre-labeling today's signals."""
    return {
        "历史校准": HISTORICAL_BASELINES,
        "方法边界": "这里只提供既有样本与口径，不按阈值生成买点、卖点或观察名单。模型应回到本次全盘证据，自主提出并检验解释。",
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
