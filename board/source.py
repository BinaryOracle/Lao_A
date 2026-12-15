"""Public daily disclosures. Keep raw replies outside the web root and repository."""
import gzip
import json
import html
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import requests

CST = ZoneInfo("Asia/Shanghai")
HERE = Path(__file__).resolve().parent
REPORTS = ["RPT_DAILYBILLBOARD_DETAILS", "RPT_BILLBOARD_DAILYDETAILSBUY",
           "RPT_BILLBOARD_DAILYDETAILSSELL", "RPT_ORGANIZATION_TRADE_DETAILS"]
DIRECTORY = "https://www.tushare.pro/document/2?doc_id=311"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix+".partial")
    temp.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    temp.replace(path)


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def get(url, params=None, raw=False):
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, timeout=(5, 15))
            r.raise_for_status()
            return r.content.decode("utf8") if raw else r.json()
        except (ValueError, requests.RequestException):
            if attempt == 2:
                raise
            time.sleep(1+attempt*2)


def calendar():
    reply = get("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get",
                {"param": "sh000001,day,,,40,qfq"})
    rows = reply["data"]["sh000001"]["day"]
    days = [r[0] for r in rows]
    if len(days) < 14 or sorted(set(days)) != days:
        raise ValueError("交易日序列缺失")
    return days


def report(key, day):
    rows = []
    page = 1
    while True:
        obj = get("https://datacenter-web.eastmoney.com/api/data/v1/get", dict(
            reportName=key, columns="ALL", filter=f"(TRADE_DATE='{day}')",
            pageNumber=page, pageSize=1000, source="WEB", client="WEB"))
        result = obj.get("result")
        if not result:
            if key == REPORTS[3] and "无数据" in str(obj.get("message")):
                return []
            raise ValueError(f"{day} {key} 未发布或无数据")
        rows.extend(result["data"])
        if page >= int(result["pages"]):
            break
        page += 1
    if len(rows) != result["count"] or any(i["TRADE_DATE"][:10] != day for i in rows):
        raise ValueError(f"{day} {key} 页数或交易日不符")
    return rows


def pool(key, day):
    # Public web client ID used by the Eastmoney limit-up page, not a user credential.
    params = dict(ut="7eea3edcaed734bea9cbfc24409ed989", dpt="wz.ztzt", Pageindex=0,
                  pagesize=1000, date=day.replace("-", ""))
    unique = {}
    expected = None
    for order in ["fbt:asc", "c:desc", "c:asc", "amount:asc", "fbt:desc", "amount:desc"]:
        reply = get(f"https://push2ex.eastmoney.com/getTopic{key}Pool", dict(params, sort=order))
        data = reply.get("data") or {}
        items = data.get("pool") or []
        # qdate denotes the latest session even when fetching a historical pool.
        if str(data.get("qdate", "")) < params["date"] or len(items) != data.get("tc"):
            raise ValueError("热点池缺失")
        if expected is not None and expected != data["tc"]:
            raise ValueError("热点池总数变动")
        expected = data["tc"]
        for i in items:
            unique[i["c"]] = [i["c"], i["n"], i.get("hybk", ""), i.get("lbc", 0)]
        if len(unique) == expected:
            return [unique[c] for c in sorted(unique)]
    raise ValueError("热点池去重后数量不符")


def fetch(day):
    with ThreadPoolExecutor(3) as workers:
        tables = list(workers.map(lambda k: report(k, day), REPORTS))
        pools = {}
        for key in ["ZT", "ZB"]:
            try:
                pools[key] = pool(key, day)
            except (ValueError, KeyError, requests.RequestException):
                pools[key] = None
    return dict(day=day, tables=tables, pools=pools,
                fetched=datetime.now(CST).isoformat(timespec="seconds"))


def save_cache(path, obj):
    write(path, gzip.compress(dumps(obj).encode("utf8")))


def read_cache(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def directory(path):
    """Limited reference labels from a published example. Never identify accounts."""
    if path.exists() and time.time()-path.stat().st_mtime < 7*86400:
        return load(path)
    try:
        text = get(DIRECTORY, raw=True)
        labels = {}
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S):
            cols = [html.unescape(re.sub("<[^>]*>", "", x)).strip()
                    for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if len(cols) != 3 or not 1 <= len(cols[0]) <= 18:
                continue
            if re.search("T王|机构|股通|量化|高毅|成泉|总部|竞价抢筹|牛散|境外|撬板王|首板挖掘", cols[0]):
                continue
            for name in re.split("[、，,；]", cols[2]):
                name = name.strip()
                if re.search("(证券营业部|分公司)$", name):
                    labels.setdefault(name, []).append(cols[0])
        if len(labels) < 25:
            raise ValueError("名录格式变化")
        # Keep original exact labels. Broker name changes are separately flagged.
        obj = dict(asof=datetime.now(CST).date().isoformat(), labels=labels)
        write(path, dumps(obj))
        return obj
    except (ValueError, requests.RequestException):
        return load(path) if path.exists() else dict(asof=None, labels={})

