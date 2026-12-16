"""Descriptive intraday events. All timestamps are China exchange minutes.

Method references (independent standard-library implementation):
TA-Lib CORREL, SciPy median_abs_deviation(scale='normal') and the minimum
spacing idea of find_peaks. Thresholds are local screening heuristics.
"""
import math
from collections import Counter
from statistics import median

from feeds import INDICES

FLOORS = {"index": .12, "theme": .45, "cap": .60, "stock": 1.0}
SPAN = 5
COOLDOWN = 12
FOLLOW = 10


def equal_weight(lines, codes, n):
    """Fixed constituents throughout the sample. No changing denominator at a gap."""
    rows = [lines[c]["values"] for c in codes if c in lines]
    if len(rows) != len(codes) or not rows:
        return [None] * n
    return [round(sum(v)/len(rows), 3) if None not in v else None for v in zip(*rows)]


def corr(a, b):
    n = len(a)
    ax, bx = sum(a)/n, sum(b)/n
    va = sum((v-ax)**2 for v in a)
    vb = sum((v-bx)**2 for v in b)
    if min(va, vb) < 1e-10:
        return None
    return round(sum((x-ax)*(y-bx) for x,y in zip(a,b)) / math.sqrt(va*vb), 3)


def features(values, floor):
    """Only compare consecutive points in the same session, excluding the test window from MAD."""
    features = {}
    for start in (0, 121):
        moves = []
        for i in range(start+1, min(start+121, len(values))):
            if values[i] is None or values[i-1] is None:
                moves.clear()
                continue
            moves.append(values[i]-values[i-1])
            if len(moves) < SPAN:
                continue
            delta = values[i]-values[i-SPAN]
            if abs(delta) < floor:
                continue
            past = moves[-30-SPAN:-SPAN]
            threshold = floor
            if len(past) >= 10:
                center = median(past)
                mad = median(abs(v-center) for v in past)
                threshold = max(floor, 2 * math.sqrt(SPAN) * mad / .67449)
            if abs(delta) >= threshold:
                features[i] = (delta, abs(delta)/threshold, moves[-10:])
    return features


def overtook(a, b, i):
    """A lagged during the window and then held the lead for at least three samples."""
    if i % 121 < SPAN:
        return False
    gap = [x-y for x,y in zip(a[i-SPAN:i+1], b[i-SPAN:i+1]) if x is not None and y is not None]
    return (len(gap) == SPAN+1 and gap[0] <= -.2 and min(gap[-3:]) > 0 and
            gap[-1] >= .6 and gap[-1]-gap[0] >= 1.4)


def sustained(a, b, i, switch):
    """Post-close only. Demand a complete 10-minute follow-up and a retained close."""
    if i % 121 + FOLLOW > 120 or i+FOLLOW >= len(a) or a[-1] is None or b[-1] is None:
        return False
    for line in (a,b):
        if None in line[i:i+FOLLOW+1]:
            return False
    if switch:
        return min(a[j]-b[j] for j in (*range(i+1,i+FOLLOW+1),len(a)-1)) >= .2 and a[-1] > a[i-SPAN]
    for line in (a,b):
        base, move = line[i-SPAN], line[i]-line[i-SPAN]
        if not move:
            return False
        keep = lambda j: (line[j]-base)/move >= .4
        if not keep(-1) or not keep(i+FOLLOW) or sum(keep(j) for j in range(i+1, i+FOLLOW+1)) < 7:
            return False
    return True


def screen(data, themes):
    times, src = data["times"], data["series"]
    n = len(times)
    closed = times[-1] == "15:00"
    lines = {k:dict(name=v["name"], values=v["values"], kind="index" if k in INDICES else "stock")
             for k,v in src.items() if len(v["values"]) == n}
    pairs = []
    leaders = {}
    groups = {}
    focus_rows = data.get("focus", [])
    focus_rank = {v.get("code"):v.get("rank", i+1) for i,v in enumerate(focus_rows)
                  if isinstance(v, dict) and v.get("code")}
    theme_rank = {v.get("title"):i+1 for i,v in enumerate(
                  sorted(themes, key=lambda x:x.get("heat") or 0, reverse=True))}
    indices = [c for c in INDICES if c in lines]
    for t in themes:
        title, leader = t["title"], t["leader"]["code"]
        group, caps = "@"+title, "#"+title
        members = [s["code"] for s in t["members"]]
        groups[title] = members
        for code, name, kind, stocks in [(group,title,"theme",members),
                                          (caps,title+"中军","cap",[s["code"] for s in t["caps"]])]:
            lines[code] = dict(name=name, kind=kind, values=equal_weight(lines,stocks,n))
        if leader in lines:
            leaders.setdefault(leader,title)
            pairs.append((leader,caps,"龙头与中军",title))
            for c in members:
                if c in lines and c != leader:
                    pairs.append((c,leader,"板内卡位",title))
        for index in indices:
            pairs.append((group,index,"板块与指数",title))
    for j, (a, first) in enumerate(leaders.items()):
        for b, second in list(leaders.items())[j+1:]:
            pairs.append((a,b,"跨板龙头",first+" / "+second))
    core = {s for members in groups.values() for s in members}
    for c in lines:
        if lines[c]["kind"] == "stock":
            for index in ("sh000001","sz399006","sh000852"):
                if index in lines:
                    pairs.append((c,index,"个股与指数",leaders.get(c,"")))
    feat = {c:features(v["values"], FLOORS[v["kind"]]) for c,v in lines.items()}
    def series(c):
        return lines[c]["values"]
    hits, tested = [], 0
    for a,b,group,theme in pairs:
        la, lb = series(a), series(b)
        switch = group == "板内卡位"
        last_event = -COOLDOWN
        for i, (da, za, ma) in feat[a].items():
            # A late entrant to the board pool has no live signal before first observation.
            if group == "个股与指数" and a not in core and i < src[a].get("since", 0):
                continue
            if i//121 == last_event//121 and i-last_event < COOLDOWN:
                continue
            if switch:
                if da < 1 or la[i] < 2 or not overtook(la,lb,i):
                    continue
                db = lb[i]-lb[i-SPAN]
                peers = [series(k) for k in groups[theme] if k in lines and k not in (a,b)]
                peers = [v for v in peers if None not in v[i-SPAN:i+1]]
                followers = sum(v[i] > v[i-SPAN] for v in peers)
                backing = len(peers) >= 3 and 2*followers >= len(peers)
                label = "反超有跟随" if backing else "反超待跟随"
                strength = za + min(4, (da-db)/1.4)
                r = None
            else:
                other = feat[b].get(i)
                if not other:
                    continue
                db, zb, mb = other
                # A correlation of cumulative price levels can be spuriously high.
                if len(ma) < 10 or len(mb) < 10 or min(sum(v!=0 for v in m) for m in (ma,mb)) < 3:
                    continue
                r = corr(ma,mb)
                if r is None or (r if da*db > 0 else -r) < .45:
                    continue
                label = ("同步上攻" if da>0 else "同步回落") if da*db > 0 else "此消彼长"
                strength = min(za,zb)*abs(r) + .25*(min(za,5)+min(zb,5))
            last_event = i
            tested += 1
            if closed and ((switch and not backing) or not sustained(la,lb,i,switch)):
                continue
            ranks=[focus_rank[c] for c in (a,b) if c in focus_rank]
            hot_rank=min(ranks) if ranks else None
            priority=(100-min(hot_rank,100) if hot_rank is not None else 0)
            if not ranks and group=="板块与指数":
                priority=max(priority, max(0, 20-theme_rank.get(theme,99)))
            row = dict(a=a,b=b,i=i,group=group,theme=theme,label=label,da=round(da,2),db=round(db,2),
                       corr=r,score=round(strength,2),focusRank=hot_rank,priority=priority)
            if switch:
                row.update(followers=followers,peers=len(peers))
            hits.append(row)
    # Group diversity and burst suppression, so a single index move cannot flood the feed.
    cutoff = max((n-1)//121*121, n-1-COOLDOWN)
    recent = [h for h in hits if h["i"] >= cutoff]
    live = pick(recent, False)
    daily = pick(hits, True)
    return dict(day=data["day"], time=times[-1], times=times, series=lines, closed=closed,
                focus=focus_rows,
                events=daily if closed else live, highlights=[] if closed else daily,
                tested=tested, retained=len(hits), pairs=len(pairs),
                coverage=sum(v["values"][-1] is not None for v in lines.values()),
                lineCount=len(lines))


def pick(hits, strongest):
    hits.sort(key=lambda h: (h.get("priority",0), h["score"] if strongest else h["i"]//5,
                             h["score"],h["i"]),reverse=True)
    counts, seen, buckets, selected = Counter(), set(), Counter(), []
    for h in hits:
        k = h["group"]
        pair = (k,h["a"]) if "指数" in k else (h["a"],h["b"])
        bucket = (k,h["i"]//10,h["label"])
        if pair in seen or counts[k] >= (2 if strongest else 6) or buckets[bucket] >= 2:
            continue
        counts[k] += 1
        buckets[bucket] += 1
        seen.add(pair)
        selected.append(h)
        if strongest and len(selected) == 8:
            break
    return selected


def brief(report):
    """Numerical evidence only, never raw minute arrays, for an existing close review."""
    if not report.get("closed"):
        return None
    lines = report["series"]
    return dict(日期=report["day"],初筛=report["tested"],符合规则=report["retained"],
                精选=[dict(时间=report["times"][e["i"]],类型=e["group"],现象=e["label"],板块=e["theme"],
                         甲=lines[e["a"]]["name"],乙=lines[e["b"]]["name"],
                         五分钟变化百分点=[e["da"],e["db"]],十分钟相关=e["corr"],
                         收盘涨幅=[lines[c]["values"][-1] for c in (e["a"],e["b"])],
                         其他跟随=e.get("followers"),其他可比=e.get("peers")) for e in report["events"]])
