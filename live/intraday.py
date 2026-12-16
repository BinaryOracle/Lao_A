"""One trading day of aligned quote samples. Only the background repair worker uses the network."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import logging
import math
import threading
import time

from feeds import INDICES, request, symbol
from resonance import screen, brief

MINUTE_URL = "https://web.ifzq.gtimg.cn/appstock/app/minute/query"
TIMES = [f"{i//60:02d}:{i%60:02d}" for start in (570, 780) for i in range(start, start+121)]
SLOT = {t.replace(":", ""): i for i, t in enumerate(TIMES)}


def change(price, previous):
    if not (price > 0 and previous > 0 and math.isfinite(price) and math.isfinite(previous)):
        return None
    return round((price / previous - 1) * 100, 3)


def parse_minutes(data, key, day, previous, end):
    """Discard indicative next-minute bars, other sessions and mismatched price bases."""
    rec = data["data"][key]
    series, quote = rec["data"], rec["qt"][key]
    date = day.replace("-", "")
    if (series["date"] != date or quote[30][:8] != date or
            not math.isclose(float(quote[4]), previous, abs_tol=.0001)):
        return {}
    through = min(TIMES[end].replace(":", ""), quote[30][8:12])
    result = {}
    for row in series["data"]:
        fields = row.split()
        if len(fields) < 2 or fields[0] not in SLOT or fields[0] > through:
            continue
        try:
            value = change(float(fields[1]), previous)
        except ValueError:
            continue
        if value is not None:
            result[SLOT[fields[0]]] = value
    return result


def fetch_minutes(task):
    code, day, previous, end = task
    key = code if code in INDICES else symbol(code)
    try:
        data = request(MINUTE_URL, {"code": key})
        return code, parse_minutes(data, key, day, previous, end)
    except Exception as exc:
        logging.debug("minute history %s: %s", code, type(exc).__name__)
        return code, {}
    finally:
        time.sleep(.15)


def focus_stocks(market, limit=32):
    """Rank short-term focal stocks from theme heat, structural roles and relay status."""
    rows = {}

    def add(stock, theme=None, role="", theme_rank=99, heat=0, category=""):
        if not isinstance(stock, dict):
            return
        code = stock.get("code") or stock.get("new")
        if not isinstance(code, str) or not code:
            return
        row = rows.setdefault(code, dict(code=code, name=stock.get("name") or code,
            score=0.0, themes=[], roles=[], reasons=[], heat=0.0, pct=stock.get("pct")))
        if stock.get("name"):
            row["name"] = stock["name"]
        if stock.get("pct") is not None:
            row["pct"] = stock["pct"]
        row["heat"] = max(row["heat"], heat)
        row["score"] = max(row["score"], heat * .45 + max(0, 8-theme_rank) * .7)
        if theme and theme not in row["themes"]:
            row["themes"].append(theme)
            row["score"] += 2 if len(row["themes"]) > 1 else 0
        if role and role not in row["roles"]:
            row["roles"].append(role)
            row["score"] += {"龙头":18,"卡位候选":16,"板内最强":13,"中军":11,"板内强势":5}.get(role,0)
        if theme:
            tag = ("热门板块" if theme_rank < 6 else "板块观察") + " · " + theme
            if tag not in row["reasons"]:
                row["reasons"].append(tag)
        if category == "主线":
            row["score"] += 7
        elif category == "活跃热点":
            row["score"] += 4
        elif category == "前期热点":
            row["score"] += 5
            tag = "前期热点核心"
            if tag not in row["reasons"]:
                row["reasons"].append(tag)

    themes = sorted(market.get("themes", []), key=lambda z: z.get("heat") or 0, reverse=True)
    for rank, theme in enumerate(themes):
        title = theme.get("title")
        heat = float(theme.get("heat") or 0)
        category = theme.get("category", "")
        add(theme.get("leader"), title, "龙头", rank, heat, category)
        if theme.get("phase") in ("退潮", "弱势"):
            code = (theme.get("leader") or {}).get("code")
            if code in rows and "退潮老核心" not in rows[code]["reasons"]:
                rows[code]["reasons"].append("退潮老核心")
                rows[code]["score"] += 6
        candidate = theme.get("candidate") or {}
        if candidate.get("new"):
            add(candidate, title, "卡位候选", rank, heat, category)
        add(theme.get("best"), title, "板内最强", rank, heat, category)
        for stock in theme.get("caps", []):
            add(stock, title, "中军", rank, heat, category)
        if rank < 6:
            movers = sorted(theme.get("members", []),
                key=lambda s: s.get("pct") if s.get("pct") is not None else -999, reverse=True)
            for stock in movers[:2]:
                add(stock, title, "板内强势", rank, heat, category)

    boards = {row.get("s"): row for row in market.get("boardlist", []) if row.get("s")}
    for stock in market.get("ladder", []):
        boards[stock.get("s")] = stock
    for code, stock in boards.items():
        y, h = int(stock.get("y", 0) or 0), int(stock.get("h", 0) or 0)
        failed, down = bool(stock.get("failed")), bool(stock.get("down"))
        recover = bool(stock.get("recover"))
        if not (h or y >= 2 or failed or down or recover):
            continue
        name = stock.get("name") or code
        row = rows.setdefault(code, dict(code=code, name=name, score=0.0,
            themes=[], roles=[], reasons=[], heat=0.0, pct=stock.get("r")))
        row["name"] = name
        row["pct"] = stock.get("r", row["pct"])
        if h:
            row["score"] += 18 + min(h, 4) * 3
            reason = "今日" + str(h) + "板"
            if "接力梯队" not in row["roles"]:
                row["roles"].append("接力梯队")
        elif y >= 2:
            row["score"] += 12 + min(y, 5) * 2
            reason = "昨日" + str(y) + "板"
            if "高位接力" not in row["roles"]:
                row["roles"].append("高位接力")
        else:
            reason = "炸板" if failed else "跌停" if down else "撬板"
            row["score"] += 8
            if reason not in row["roles"]:
                row["roles"].append(reason)
        if reason not in row["reasons"]:
            row["reasons"].append(reason)
        if failed or down or recover:
            row["score"] += 5

    ordered = sorted(rows.values(), key=lambda z:(-z["score"],-z["heat"],-(z.get("pct") or -999),z["code"]))
    result=[]
    for rank,row in enumerate(ordered[:limit],1):
        result.append(dict(row,rank=rank,score=round(row["score"],1),
                           themes=row["themes"][:3],roles=row["roles"][:4],reasons=row["reasons"][:4]))
    return result


def tracked(market):
    # Load the most useful comparisons first on a cold start.
    yield from INDICES
    yield from (s["code"] for s in focus_stocks(market))
    for t in market["themes"]:
        yield t["leader"]["code"]
        if (t.get("candidate") or {}).get("new"):
            yield t["candidate"]["new"]
    for t in market["themes"]:
        yield from (s["code"] for s in t["members"])
    yield from (s["s"] for s in market["ladder"])
    yield from (s["s"] for s in market["boardlist"])


class MinuteBook:
    def __init__(self, path, on_repair=None):
        self.on_repair = on_repair
        self.path = path
        self.lock = threading.Lock()
        self.worker = None
        self.retry = {}
        self.snapshot = ("", b"{}", None)
        self.data = {}
        if path.exists():
            try:
                raw = gzip.decompress(path.read_bytes())
                data = json.loads(raw)
                if data["times"] == TIMES[:TIMES.index(data["time"])+1] and data["series"]:
                    self.data = data
                    self.calculate()
            except (OSError, EOFError, KeyError, ValueError, TypeError):
                self.data = {}
                logging.warning("Discarding unreadable intraday cache")

    def calculate(self):
        report = screen(self.data, self.data["themes"])
        raw = json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        self.snapshot = (hashlib.sha256(raw).hexdigest()[:16], raw, brief(report))

    def publish(self):
        raw = json.dumps(self.data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        self.calculate()
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(raw, compresslevel=1))
        tmp.replace(self.path)

    def record(self, market, quotes, repair=True):
        day, clock = market["day"], market["time"]
        if market["auction"] or clock not in TIMES:
            return
        end = TIMES.index(clock)
        with self.lock:
            if self.data and (day, clock) < (self.data["day"], self.data["time"]):
                return
            if self.data.get("day") != day:
                self.data = dict(day=day, series={})
                self.retry.clear()
            lines = self.data["series"]
            self.data.update(time=clock, times=TIMES[:end+1])
            self.data["themes"] = [{k:t[k] for k in ("title","leader","members","caps","heat","category") if k in t}
                                   for t in market["themes"]]
            self.data["focus"] = focus_stocks(market)
            for code in dict.fromkeys([*tracked(market), *lines]):
                q = quotes.get(code)
                if not q or q[1][:8] != day.replace("-", "") or not (0 < q[5] < math.inf):
                    continue
                if code not in lines or lines[code]["pc"] != q[5]:
                    lines[code] = dict(name=q[0], pc=q[5], values=[], since=end)
                values = lines[code]["values"]
                values.extend([None] * (end + 1 - len(values)))
                values[0] = change(q[6], q[5])
                # Never stamp a delayed or future quote with the median batch minute.
                stamp = q[1][8:12]
                if end and (stamp == clock.replace(":", "") or
                            (clock == "15:00" and stamp >= "1500") or
                            (clock == "11:30" and "1130" <= stamp < "1300")):
                    values[end] = change(q[2], q[5])
            # Keep rectangular arrays even for missing/suspended rows.
            for line in lines.values():
                line["values"].extend([None] * (end + 1 - len(line["values"])))
            self.publish()
            if repair and end and not (self.worker and self.worker.is_alive()):
                jobs = []
                for code, line in lines.items():
                    if (code in quotes and None in line["values"][:end+1] and
                            self.retry.get(code, 0) <= time.monotonic()):
                        jobs.append((code, day, line["pc"], end))
                if jobs:
                    self.worker = threading.Thread(target=self.repair, args=(jobs,), daemon=True)
                    self.worker.start()

    def repair(self, jobs):
        # One bounded queue per server, independent of page traffic and AI jobs.
        try:
            day = jobs[0][1]
            with ThreadPoolExecutor(3) as pool:
                for start in range(0, len(jobs), 32):
                    batch = jobs[start:start+32]
                    results = list(pool.map(fetch_minutes, batch))
                    with self.lock:
                        if self.data["day"] != day:
                            return
                        changed = False
                        for (_, _, pc, _), (code, points) in zip(batch, results):
                            line = self.data["series"][code]
                            if line["pc"] != pc:
                                continue
                            self.retry[code] = time.monotonic() + (180 if points else 300)
                            values = line["values"]
                            for i, v in points.items():
                                if values[i] is None:
                                    values[i] = v
                                    changed = True
                        if changed:
                            self.publish()
                    if changed and self.on_repair:
                        self.on_repair()
        except Exception:
            logging.exception("Intraday history repair failed")
