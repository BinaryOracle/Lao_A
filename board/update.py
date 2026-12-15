"""Build the complete, offline-capable post-close board. Python 3.9+."""
import argparse
import csv
import fcntl
import io
import sys
from collections import defaultdict, Counter
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from ledger import amounts, normalize, DAILY, INST, TAGGED, CHANNEL, SPECIAL
from source import (HERE, CST, calendar, directory, dumps, fetch, get, load,
                    read_cache, save_cache, write)

PAGE = "龙虎榜.html"
FILES = ["龙虎榜逐股.csv", "龙虎榜席位明细.csv", "龙虎榜席位汇总.csv"]
N = 10
WARM = 4


def verify_sz(doc):
    reply = get("https://www.szse.cn/api/report/ShowReport/data", {
        "SHOWTYPE": "JSON", "CATALOGID": "1842_xxpl", "txtStart": doc["day"], "txtEnd": doc["day"]})
    n = int(reply[0]["metadata"]["recordcount"])
    # Bulletin index may also include B shares.
    actual = sum(x["MARKET"] == "SZ" for x in doc["tables"][0])
    if n != actual:
        raise ValueError(f"深交所索引 {n} 条，主榜深市 {actual} 条")
    return n


def validate(doc, labels):
    data = normalize(doc, labels)
    if data["issues"]:
        raise ValueError(doc["day"]+" "+str(data["issues"][:4]))
    if not any(r["kind"] == DAILY for r in data["lists"]):
        raise ValueError("单日榜尚未齐备")
    data["sz"] = doc.get("sz")
    return data


def snapshots(days, state, info, offline=False):
    out = []
    for day in days:
        path = state/(day+".json.gz")
        doc = read_cache(path) if path.exists() else None
        if offline and doc is None:
            raise ValueError("缺少本地数据 "+day)
        bad = [k for k,v in doc["pools"].items() if v is None or
               len(v) != len({i[0] for i in v})] if doc else []
        if offline and doc:
            for k in bad:
                doc["pools"][k] = None
        if not offline and (not doc or day == days[-1] or bad):
            fresh = fetch(day)
            if day == days[-1]:
                fresh["sz"] = verify_sz(fresh)
            if doc:
                for k, items in fresh["pools"].items():
                    if items is None and k not in bad:
                        fresh["pools"][k] = doc["pools"].get(k)
                prev = {str(r["TRADE_ID"]) for r in doc["tables"][0]}
                if not prev.issubset({str(r["TRADE_ID"]) for r in fresh["tables"][0]}):
                    raise ValueError(day+" 二次采集榜单减少，保留已核验版本")
            validate(fresh, info["labels"])
            doc = fresh
            save_cache(path, doc)
        if doc["day"] != day:
            raise ValueError("缓存日期不符")
        out.append(validate(doc, info["labels"]))
    return out


def prepare(data, watch):
    fixed = {}
    for group, members in watch.items():
        for code, name in members:
            fixed[code] = [name, group, "", []]
    for i in range(WARM, len(data)):
        tracked = {k: [v[0], v[1], "", []] for k, v in fixed.items()}
        row = data[i]
        for d in data[i-WARM:i+1]:
            for t, sample in d["pools"].items():
                if sample is None:
                    row["warnings"].append(d["day"]+(" 涨停" if t == "ZT" else " 炸板")+"池缺失")
                    continue
                for c, n, sector, h in sample:
                    v = tracked.setdefault(c, [n, "", "", []])
                    v[0], v[2] = n, sector
                    label = (f"{h}板" if h and h > 1 else "涨停") if t == "ZT" else "炸板"
                    v[3].append(d["day"][5:]+label)
            for z in d["lists"]:
                v = tracked.setdefault(z["c"], [z["n"], "", "", []])
                v[0] = z["n"]
                if d is not row and d["day"][5:]+"上榜" not in v[3]:
                    v[3].append(d["day"][5:]+"上榜")
        row["stocks"] = tracked
    return data[WARM:]


def cell(v):
    if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\r", "\t")):
        return "'"+v
    return v


def money(values):
    return [None if v is None else Decimal(v).scaleb(-2) for v in values]


def csv_text(rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerows([cell(v) for v in r] for r in rows)
    return "\ufeff"+buf.getvalue()


def tables(days):
    header = ["日期", "代码", "名称", "固定主题", "近五日触板行业", "口径", "上榜原因", "榜单ID"]
    def cols(label):
        return [label+x+"(元)" for x in ["买入", "卖出", "披露净额"]]
    stocks = [header+sum([cols(k) for k in ["合计", INST, TAGGED, CHANNEL]], [])+["近五日记录"]]
    detail = [header+["席位", "类别", "历史关联", "买榜", "卖榜"]+cols("席位")]
    seats = [["窗口交易日数", "开始日", "截止日", "席位", "类别", "历史关联", "上榜天数", "股票数",
              "披露记录数", "存在单边披露"]+cols("单日榜合计")+["涉及股票"]]
    for d in reversed(days):
        book = defaultdict(list)
        for z in d["lists"]:
            book[z["c"]].append(z)
        for c, (name, theme, sector, tags) in sorted(d["stocks"].items()):
            head = [d["day"], c, name, theme, sector]
            if not book[c]:
                stocks.append(head+["未上榜", "", ""]+[None]*12+[" / ".join(tags)])
            for z in book[c]:
                prefix = head+[z["kind"], " / ".join(z["reason"]), " ".join(z["ids"])]
                line = prefix+money(z["total"]) if z["kind"] != SPECIAL else prefix+[None]*3
                for cat in [INST, TAGGED, CHANNEL]:
                    line += money(amounts([r for r in z["rows"] if r["cat"] == cat]))
                stocks.append(line+[" / ".join(tags)])
                for r in z["rows"]:
                    detail.append(prefix+[r[k] for k in ["name", "cat", "tag", "br", "sr"]]+money(amounts([r])))
    for period in [1, 3, 5, 10]:
        window = days[-period:]
        by_name = defaultdict(list)
        for d in window:
            for z in d["lists"]:
                if z["kind"] == DAILY:
                    for r in z["rows"]:
                        by_name[r["name"]].append((d["day"], z["c"]+" "+z["n"], r))
        for name, items in sorted(by_name.items()):
            rows = [x[2] for x in items]
            members = sorted({i[1] for i in items})
            seats.append([len(window), window[0]["day"], window[-1]["day"], name,
                          rows[0]["cat"], rows[0]["tag"], len({i[0] for i in items}),
                          len(members), len(rows), "是" if any(None in (r["b"],r["s"]) for r in rows) else "否"]
                         +money(amounts(rows))+["、".join(members)])
    return [csv_text(a) for a in (stocks, detail, seats)]


def publish(days, info, out):
    d = days[-1]
    meta = dict(day=d["day"], asof=d["fetched"], count=d["raw"], labels=info["asof"],
                codes=len({z["c"] for z in d["lists"]}), watch=len(d["stocks"]),
                single=sum(z["kind"] == DAILY for z in d["lists"]), sz=d["sz"], warnings=d["warnings"])
    if (out/"status.json").exists() and load(out/"status.json")["day"] > d["day"]:
        raise ValueError("历史日期请使用单独的输出目录")
    template = (HERE/"board.html").read_text(encoding="utf8")
    payload = dumps(dict(days=days, meta=meta)).replace("<", r"\u003c")
    page = template.replace("/*STYLE*/", (HERE/"board.css").read_text(encoding="utf8"))
    page = page.replace("/*CODE*/", (HERE/"board.js").read_text(encoding="utf8")).replace("/*PAYLOAD*/", payload)
    if "/*PAYLOAD*/" in page or len(page) < len(payload):
        raise ValueError("页面生成失败")
    for name, content in zip(FILES, tables(days)):
        write(out/name, content)
    write(out/PAGE, page)
    write(out/"status.json", dumps(meta))
    print(dumps(meta))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", type=Path, default=Path("state"))
    ap.add_argument("--out", type=Path, default=Path("public"))
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--as-of", type=date.fromisoformat)
    args = ap.parse_args()
    args.state.mkdir(exist_ok=True, parents=True)
    now = datetime.now(CST)
    today = now.date()
    target = args.as_of or today
    if target > today:
        raise ValueError("不支持未来日期")
    with (args.state/"update.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.offline:
            days = sorted(p.name[:10] for p in args.state.glob("????-??-??.json.gz"))
            info = load(args.state/"labels.json")
        else:
            if target.weekday() >= 5:
                print(target, "周末，保留上一交易日")
                return
            if target == today and (now.hour, now.minute) < (16, 30):
                raise ValueError("北京时间 16:30 后再取榜")
            days = calendar()
            if target.isoformat() not in days:
                if target == today:
                    # Verify the date with an independent index quote before skipping.
                    import requests
                    quote = requests.get("https://qt.gtimg.cn/q=sh000001", timeout=10).content.decode("gb18030").split("~")
                    if quote[30][:8] == days[-1].replace("-", "") and days[-1] < str(target):
                        print("两处指数均未更新，保留上期", days[-1])
                        return
                raise ValueError("目标日期缺少交易数据")
            info = directory(args.state/"labels.json")
        days = [x for x in days if x <= str(target)][-(N+WARM):]
        if len(days) < N+WARM or (args.as_of and days[-1] != str(target)):
            raise ValueError("交易日或本地缓存不足")
        data = snapshots(days, args.state, info, args.offline)
        if not info["labels"]:
            data[-1]["warnings"].append("名录暂不可用，游资关联缺失")
        publish(prepare(data, load(HERE/"watch.json")), info, args.out)


if __name__ == "__main__":
    main()

