"""Normalise two ranked sides, retain unknowns and reconcile in integer cents."""
from collections import defaultdict, Counter
from decimal import Decimal
import re

DAILY = "单日"
SPECIAL = "投资者分类"
RANGE = "累计"
INST = "机构专用"
CHANNEL = "股通"
TAGGED = "游资关联"
BROKER = "其他营业部"


def cents(x):
    return None if x is None else int((Decimal(str(x))*100).to_integral_value())


def kind(reason, names):
    if any(s in names for s in ["自然人", "机构投资者", "中小投资者", "其他自然人", "机构"]):
        return SPECIAL
    if re.search("累计|连续|异常期间|几个交易日|[二两三五十0-9]个交易日", reason):
        return RANGE
    if "日" in reason or "无价格涨跌幅限制" in reason:
        return DAILY
    return "待核区间"


def classify(name, labels):
    if name == INST:
        return INST, ""
    if name in ("深股通专用", "沪股通专用", "沪股通", "深股通"):
        return CHANNEL, ""
    # Match full names, or a small whitelist of reviewed changes. No road substring matching.
    old = {"国泰海通证券股份有限公司南京太平南路证券营业部": "国泰君安证券股份有限公司南京太平南路证券营业部",
           "国盛证券股份有限公司宁波桑田路证券营业部": "国盛证券有限责任公司宁波桑田路证券营业部"}
    source = name if name in labels else old.get(name)
    if source in labels:
        return TAGGED, " / ".join(labels[source])+(" · 旧称" if source != name else "")
    return BROKER, ""


def merge(buys, sells, labels, special=False):
    """Match repeated dual-side rows one-to-one, including anonymous institution rows."""
    found = defaultdict(list)
    rows = []
    for side, items in (("b", buys), ("s", sells)):
        items = sorted(items, key=lambda r: -(r["BUY" if side == "b" else "SELL"] or 0))
        for rank, r in enumerate(items, 1):
            name, key = r["OPERATEDEPT_NAME"], str(r["OPERATEDEPT_CODE"])
            b, s = cents(r["BUY"]), cents(r["SELL"])
            cls, tag = classify(name, labels) if not special else (SPECIAL, "")
            if (b if side == "b" else s) is None or not name:
                raise ValueError("榜单金额或名称缺失")
            row = None
            if side == "s":
                for prev in found[(key, name)]:
                    if prev["sr"]:
                        continue
                    same = (prev["b"], prev["s"]) == (b, s)
                    complementary = (cls in [BROKER, TAGGED, CHANNEL] and
                                     prev["s"] is None and b is None)
                    if same or complementary:
                        row = prev
                        break
            if row is None:
                row = dict(name=name, id=key, cat=cls, tag=tag, b=b, s=s, br=None, sr=None)
                rows.append(row)
                found[(key, name)].append(row)
            if side == "s":
                row["s"] = s
            row[side+"r"] = rank
    return rows


def amounts(rows):
    values = []
    for side in ["b", "s"]:
        known = [i[side] for i in rows if i[side] is not None]
        values.append(sum(known) if known else None)
    return [*values, (values[0] or 0)-(values[1] or 0) if rows else None]


def normalize(doc, labels):
    main, buyers, sellers, orgs = doc["tables"]
    day = doc["day"]
    if any(q["TRADE_DATE"][:10] != day for table in doc["tables"] for q in table):
        raise ValueError("混入其他交易日")
    sides = defaultdict(lambda: [[], []])
    for j, table in enumerate([buyers, sellers]):
        for r in table:
            sides[str(r["TRADE_ID"]), r["SECUCODE"]][j].append(r)
    org = {(q["SECUCODE"], q["EXPLANATION"]): q for q in orgs}
    seen, listings, issues = {}, [], []
    count = checked = 0
    warnings = []
    for q in main:
        if q["SECURITY_TYPE_CODE"] != "058001001":
            continue
        count += 1
        code, name = q["SECURITY_CODE"], q["SECURITY_NAME_ABBR"]
        reason = q["EXPLANATION"]
        b, s = sides[str(q["TRADE_ID"]), q["SECUCODE"]]
        category = kind(reason, {r["OPERATEDEPT_NAME"] for r in b+s})
        if not b or not s:
            issues.append(code+" 缺榜")
        rows = merge(b, s, labels, category == SPECIAL)
        total = [cents(q["BILLBOARD_"+k+"_AMT"]) for k in ["BUY", "SELL", "NET"]]
        if category != SPECIAL:
            measured = [x or 0 for x in amounts(rows)]
            if measured != total:
                issues.append(f"{code} 主榜差额(分) "+str([i-(j or 0) for i,j in zip(measured,total)]))
            inst = [r for r in rows if r["cat"] == INST]
            o = org.get((q["SECUCODE"], reason))
            if o or inst:
                if not o:
                    warnings.append(code+" 机构汇总表缺行，按席位明细计算")
                elif [cents(o[k]) or 0 for k in ["BUY_AMT","SELL_AMT","NET_BUY_AMT"]] != [v or 0 for v in amounts(inst)]:
                    issues.append(code+" 机构表不符")
                else:
                    checked += 1
        fingerprint = (code, category, tuple(total), tuple(sorted(
            (r["id"], r["name"], str(r["b"]), str(r["s"])) for r in rows)))
        if fingerprint in seen and category == DAILY:
            seen[fingerprint]["reason"].append(reason)
            seen[fingerprint]["ids"].append(str(q["TRADE_ID"]))
            continue
        rec = dict(c=code, n=name, ex=q["MARKET"], kind=category, reason=[reason],
                   ids=[str(q["TRADE_ID"])], rows=rows, total=total, pct=q["CHANGE_RATE"])
        listings.append(rec)
        seen[fingerprint] = rec
    repeated = Counter(q["c"] for q in listings if q["kind"] == DAILY)
    if any(v > 1 for v in repeated.values()):
        issues.append("同股多份单日榜金额不一致")
    if not {"SH","SZ"} <= {r["ex"] for r in listings}:
        issues.append("沪深市场缺失")
    return dict(day=day, fetched=doc["fetched"], raw=count, instChecks=checked, lists=listings,
                pools=doc["pools"], issues=issues, warnings=warnings)

