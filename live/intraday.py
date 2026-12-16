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


def tracked(market):
    # Load the most useful comparisons first on a cold start.
    yield from INDICES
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
            self.data["themes"] = [{k:t[k] for k in ("title","leader","members","caps")} for t in market["themes"]]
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
