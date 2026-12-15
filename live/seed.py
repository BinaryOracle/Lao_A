"""Export a warm start from a completed research workspace. No raw data in git."""
import csv
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path


def build(root):
    read = lambda f: json.loads((root/f).read_text())
    d = read("radar.json")
    prior = read("prior.json")
    date = prior["day"]
    assert date == d["days"][-2][0]
    history = defaultdict(dict)
    with gzip.open(root/"wide-tail.csv.gz","rt") as f:
        for row in csv.DictReader(f):
            if row["date"] <= date:
                history[row["date"]][row["code"]] = float(row["r"])
    codes = sorted(set().union(*history.values()))
    money = {}
    for c in d["names"]:
        rows = {x[0]:x[3] for x in read("cache/"+c+".json")[2]}
        money[c] = [rows.get(x[0]) for x in d["days"][-21:-1]]
    def trim(a,n=240):
        return a[-n-1:-1]
    with (root/"long.csv").open() as f:
        original={x["day"]:x for x in csv.DictReader(f)}
    for item in d["market"][-241:-1]:
        row=original[item["day"]]
        for k in ("repeat","fail","follow","share","profit","hurt","trend","bleed"):
            item[k]=float(row[k]) if row[k] else None
        item["giveRate"]=100*item["give"]/item["n"]
        item["fall"]=100*item["dn"]/item["n"]
    return dict(asof=date, themes=d["themes"], names=d["names"], long=read("universe.json"),
                codes=codes, tail=[history[x] for x in sorted(history)[-4:]],
                market=trim(d["market"]), money=money, prior=prior,
                days=[[x[0],x[10][3][1]] for x in trim(d["days"],244)],
                ts={k:trim(v) for k,v in d["ts"].items()},
                rets={c:trim(v,265) for c,v in d["rets"].items()})


if __name__=="__main__":
    obj=build(Path(sys.argv[1]))
    Path(sys.argv[2]).write_bytes(gzip.compress(json.dumps(obj,ensure_ascii=False).encode()))
    print(obj["asof"],len(obj["codes"]),len(obj["market"]))
