"""Append verified closed sessions from the live service to the research page.

The live service keeps a compact warm-start seed and timestamped close evidence.
This updater joins those artifacts to the published research page, recomputes the
new theme state, and publishes a new light page only after all consistency checks
pass. Intraday snapshots are never used as a research close.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PAGE_NAME = "A股情绪与板块周期.html"
ARCHIVE_RE = re.compile(r"research-[a-f0-9]{16}\.json")
GROUP_NAMES = (
    "昨日涨停", "昨日首板", "昨日二板", "昨日三板及以上", "昨日炸板", "昨日跌停",
    "今日炸板", "今日跌停", "今日涨停", "今日首板", "盘中撬板", "大幅回落",
    "高位断板", "弱转强", "强转弱", "20厘米涨停",
)
GROUP_FIELDS = ("n", "green", "up", "sealed", "heavy", "down", "premium", "open", "intra")
DETAIL_FIELDS = (
    "more", "double", "reverse", "followW", "followL", "weakR", "weakOpen",
    "sink", "sink5", "bounce", "medOpen", "redOpen", "all5", "intraLoss",
)


def read_json(path: Path) -> Any:
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    return json.loads(path.read_text(encoding="utf-8"))


def dump_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def extract_page(page: Path) -> tuple[dict[str, Any], str]:
    source = page.read_text(encoding="utf-8")
    marker = "const B="
    start = source.find(marker)
    if start < 0:
        raise ValueError("研究页缺少数据快照")
    obj, end = json.JSONDecoder().raw_decode(source[start + len(marker):])
    return obj, source


def archive_name(page_source: str) -> str | None:
    m = re.search(r'data-archive="(' + ARCHIVE_RE.pattern + r')"', page_source)
    return m.group(1) if m else None


def date_of_seed(path: Path) -> str | None:
    try:
        obj = read_json(path)
        return str(obj.get("asof") or "") or None
    except Exception:
        return None


def close_evidence(evidence_dir: Path, day: str) -> tuple[Path | None, dict[str, Any] | None]:
    candidates = []
    for path in evidence_dir.glob(day + "T15-*.json.gz"):
        try:
            obj = read_json(path)
            if obj.get("day") == day and obj.get("time") == "15:00":
                candidates.append((path, obj))
        except Exception:
            continue
    if not candidates:
        return None, None
    candidates.sort(key=lambda item: item[0].name)
    return candidates[-1]


def close_groups(evidence: dict[str, Any], current: dict[str, Any] | None = None) -> dict[str, Any]:
    # Never carry a prior day's group count forward as if it were today's data.
    groups: dict[str, Any] = {}
    evidence_groups = evidence.get("接力") or {}
    current_groups = current or {}
    for key in set(GROUP_NAMES) | set(evidence_groups) | set(current_groups):
        prior = evidence_groups.get(key) or {}
        latest = current_groups.get(key) or {}
        groups[key] = {
            field: latest.get(field) if latest.get(field) is not None else prior.get(field)
            for field in GROUP_FIELDS
        }
    return groups


def board_rows(rows: Any) -> list[list[Any]]:
    """Convert the live board feed shape into the research page's row format."""
    result = []
    for row in rows or []:
        if isinstance(row, dict):
            result.append([
                row.get("name", ""), row.get("pct"), row.get("up", 0),
                row.get("down", 0), row.get("leader", ""), row.get("time", ""),
                row.get("code", row.get("name", "")),
            ])
        elif isinstance(row, (list, tuple)) and len(row) >= 5:
            result.append(list(row[:7]))
    return result


def latest_seed_value(seed: dict[str, Any], key: str) -> Any:
    rows = seed.get(key) or []
    if not rows:
        raise ValueError(f"收盘种子缺少 {key}")
    return rows[-1]


def append_session(
    d: dict[str, Any], seed: dict[str, Any], evidence: dict[str, Any], live: dict[str, Any] | None = None
) -> None:
    day = str(seed.get("asof") or evidence.get("day") or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or evidence.get("day") != day:
        raise ValueError("收盘种子与证据日期不一致")
    if d["days"] and day <= d["days"][-1][0]:
        return

    names = d.get("names", {})
    themes = d.get("themes", {})
    seed_days = seed.get("days") or []
    if not seed_days or seed_days[-1][0] != day:
        raise ValueError("收盘种子缺少同日指数基准")
    if len(seed_days) < 2 or seed_days[-2][0] != d["days"][-1][0]:
        raise ValueError("收盘种子与研究页之间缺少连续交易日")
    if not seed.get("market") or seed["market"][-1].get("day") != day:
        raise ValueError("收盘种子的情绪数据与交易日不一致")
    if set(names) - set(seed.get("rets", {})):
        missing = sorted(set(names) - set(seed.get("rets", {})))[:5]
        raise ValueError("收盘种子缺少观察组行情 " + ",".join(missing))

    market = dict(latest_seed_value(seed, "market"))
    market["day"] = day
    for field in DETAIL_FIELDS:
        market.setdefault(field, None)
    indices = evidence.get("indices") or []
    if not indices:
        raise ValueError("收盘证据缺少指数快照")
    index_row = [[float(row[1]), float(row[2])] for row in indices if len(row) >= 3]
    if len(index_row) < 3:
        raise ValueError("收盘证据指数数量不足")

    # Daily rows keep the stable shape used by the browser. The extra factor
    # columns are descriptive copies of the as-of market metrics.
    d["days"].append([
        day,
        float(seed_days[-1][1]),
        market.get("phase", ""),
        market.get("spot"),
        [market.get("share"), market.get("profit"), market.get("pain"), market.get("gain"), market.get("trend")],
        [market.get("gain"), market.get("pain"), market.get("share"), market.get("trend"), market.get("spot")],
        int(market.get("w") or 0),
        int(market.get("l") or 0),
        int(market.get("n") or 0),
        float(live.get("amount")) if live and live.get("amount") is not None else None,
        index_row,
    ])
    d["market"].append(market)
    recent = dict(evidence.get("wide") or {})
    if not recent.get("n"):
        raise ValueError("收盘证据缺少全市场可比样本数")
    recent["n"] = int(recent["n"])
    for field in DETAIL_FIELDS:
        recent.setdefault(field, None)
    recent["detailMissing"] = [field for field in DETAIL_FIELDS if recent.get(field) is None]
    d.setdefault("recent", {})[day] = recent

    for code, values in d["rets"].items():
        values.append(float(seed["rets"][code][-1]) if seed["rets"][code][-1] is not None else None)
    for title in themes:
        row = list(seed.get("ts", {}).get(title, []))
        if not row:
            raise ValueError("收盘种子缺少板块行情 " + title)
        d["ts"].setdefault(title, []).append(row[-1])

    live = live if live and live.get("day") == day and live.get("time") == "15:00" else None
    boardlist = live.get("boardlist", []) if live else (evidence.get("梯队") or [])
    boardpool = [{
        "s": str(x.get("s", "")), "name": x.get("name", str(x.get("s", ""))),
        "r": x.get("r"), "open": x.get("open"), "intra": x.get("intra"),
        "dd": x.get("dd"), "y": x.get("y", -2), "h": x.get("h", 0),
        "failed": bool(x.get("failed")), "down": bool(x.get("down")),
        "recover": bool(x.get("recover")), "flat": bool(x.get("flat")),
        "amt": x.get("amt", 0), "board": 20 if str(x.get("s", "")).startswith(("30", "68")) else 10,
    } for x in boardlist if x.get("s")]
    clock = (live or {}).get("clock") or []
    def clock_hhmm(value: Any) -> str:
        text = str(value or "")
        return text[8:12] if len(text) >= 12 else text[:4]
    groups = close_groups(evidence, (live or {}).get("groups"))
    boards = (live or {}).get("context", {}).get("boards") or {}
    d["extra"] = {
        "day": day,
        "clock": [clock_hhmm(x) for x in clock[:3]] or ["1500", "1500", "1500"],
        "quotes": {},
        "concepts": board_rows(boards.get("concepts") or evidence.get("题材")),
        "industries": board_rows(boards.get("industries")),
        "board": {
            "day": day,
            "prior": str((live or {}).get("prior") or evidence.get("prior") or ""),
            "n": int(live["count"]) if live and live.get("count") is not None else None,
            "groups": groups,
            "pool": boardpool,
            "partial": live is None or "boardlist" not in live or live.get("count") is None,
        },
        "previousQuote": {},
    }
    # Preserve the already verified minute-close tape only when it belongs to
    # this date. No intraday quote fields are inferred from percentage returns.

    # Closed research has no valid current-session minute tape.
    d["partial"] = False
    d["tm"] = "15:00"
    d["stamp"] = day.replace("-", "") + "150000"
    d["endFull"] = len(d["days"]) - 1
    if not (d.get("intraday") or {}).get("day") == day:
        d["mins"] = []
        d["intraday"] = None
    d.pop("noon", None)
    d["intraday"] = None
    d["ai"] = None


def recompute_cycle(d: dict[str, Any], seed: dict[str, Any]) -> None:
    import sys
    sys.path.insert(0, str(HERE))
    from regimes import sector_states
    from signals import mark, outcome, signal
    from aftermath import measure

    d["cycle"] = {title: sector_states(d, title) for title in d["themes"]}
    current = len(d["days"]) - 1
    for title, seq in d["cycle"].items():
        seq[current]["category"] = mark(d, title, current)

    # Rebuild only the newly observable handoff. Older outcomes are retained
    # from the research archive, while the current one has no future window.
    old_handoffs = [z for z in d.get("handoffs", []) if z.get("i") < current]
    liquid: dict[str, list[Any]] = {}
    for code in d["names"]:
        prior = (seed.get("money", {}).get(code) or [None])[-1]
        liquid[code] = [None] * current + [prior]
    d["liq"] = liquid
    for title in d["themes"]:
        candidate = signal(d, title, current)
        if candidate:
            candidate["counted"] = True
            candidate["outcome"] = outcome(d, candidate)
            old_handoffs.append(candidate)
    d["handoffs"] = sorted(old_handoffs, key=lambda z: (z.get("i", -1), z.get("limit", False), bool(z.get("new"))), reverse=True)
    d.pop("liq", None)
    d["aftermath"] = measure(d)


def build_complete_page(d: dict[str, Any], template_path: Path, output_path: Path) -> None:
    # Start from a valid published template and replace only the embedded object.
    template = template_path.read_text(encoding="utf-8")
    marker = "const B="
    start = template.find(marker)
    if start < 0:
        raise ValueError("研究页模板缺少数据快照")
    data_start = start + len(marker)
    _, data_end = json.JSONDecoder().raw_decode(template[data_start:])
    encoded = json.dumps(d, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    output_path.write_text(template[:data_start] + encoded + template[data_start + data_end:], encoding="utf-8")


def update(page: Path, archive_dir: Path, daily_dir: Path, evidence_dir: Path, public_dir: Path) -> list[str]:
    page_obj, page_source = extract_page(page)
    archive = archive_name(page_source)
    if not archive:
        raise ValueError("研究页缺少历史分片引用")
    archive_path = archive_dir / archive
    if not archive_path.exists():
        raise FileNotFoundError(archive_path)
    archived = read_json(archive_path)
    if archived.get("date") != page_obj["days"][-1][0]:
        raise ValueError("研究页与历史分片日期不一致")
    for key in ("cycle", "ts", "rets", "lab", "robust", "micro"):
        if key in archived:
            page_obj[key] = archived[key]

    seeds = []
    for path in sorted(daily_dir.glob("*.json.gz")):
        day = date_of_seed(path)
        if day and day > page_obj["days"][-1][0]:
            seeds.append((day, path))
    if not seeds:
        return []

    updated: list[str] = []
    for day, path in seeds:
        evidence_path, evidence = close_evidence(evidence_dir, day)
        if evidence is None:
            continue
        seed = read_json(path)
        if seed.get("asof") != day or evidence.get("time") != "15:00":
            continue
        live_path = daily_dir.parent / "latest.json"
        live = read_json(live_path) if live_path.exists() else None
        if not live or live.get("day") != day or live.get("time") != "15:00":
            live = None
        append_session(page_obj, seed, evidence, live)
        recompute_cycle(page_obj, seed)
        updated.append(day)
    if not updated:
        return []

    # The current page cannot safely reuse an AI paragraph generated for an
    # earlier close. web.py will match a same-day comment only when its hash
    # agrees with the newly assembled snapshot.
    page_obj["version"] = "3.0"
    page_obj["coverage"] = page_obj.get("coverage") or [0, 0]
    page_obj["stamp"] = updated[-1].replace("-", "") + "150000"

    temp_root = Path(tempfile.mkdtemp(prefix=".research-next-", dir=str(public_dir)))
    try:
        complete = temp_root / "complete.html"
        # Use the current page as a template, now carrying full arrays from the
        # archive and the verified close append.
        build_complete_page(page_obj, page, complete)
        from web import build
        generated = temp_root / "public"
        build(str(complete), str(generated))
        new_page = generated / PAGE_NAME
        if not new_page.exists():
            raise RuntimeError("研究页构建未生成页面")
        final_obj, _ = extract_page(new_page)
        if final_obj["days"][-1][0] != updated[-1]:
            raise RuntimeError("生成页面日期校验失败")
        new_archive = archive_name(new_page.read_text(encoding="utf-8"))
        if not new_archive or not (generated / new_archive).exists():
            raise RuntimeError("生成页面缺少历史分片")
        # Replace the public page only after the new archive and metadata pass.
        os.replace(generated / new_archive, public_dir / new_archive)
        os.replace(new_page, public_dir / PAGE_NAME)
        for asset in ("echarts.min.js", "lucide.min.js"):
            if (generated / asset).exists():
                os.replace(generated / asset, public_dir / asset)
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)
    return updated


def main() -> None:
    parser = argparse.ArgumentParser(description="Append verified close sessions to the A-share research page")
    parser.add_argument("--state", type=Path, default=Path("/var/lib/lao-a-live"))
    parser.add_argument("--public", type=Path, default=Path("/var/www/lao-a"))
    args = parser.parse_args()
    page = args.public / PAGE_NAME
    if not page.exists():
        raise SystemExit(f"研究页不存在: {page}")
    days = update(page, args.public, args.state / "daily", args.state / "evidence", args.public)
    print("updated", ",".join(days) if days else "none", flush=True)


if __name__ == "__main__":
    main()
