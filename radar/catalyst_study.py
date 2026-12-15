"""Exploratory A-share opening-gap and catalyst repricing study.

The gap analysis is a price-path proxy. It does not identify news or establish
that news caused any observed return. Full parquet inputs are research-local.
"""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent
START, END = "2025-01-02", "2026-11-20"
RNG_SEED, REPS = 20261215, 1200


def clean(x):
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return float(x) if np.isfinite(x) else None
    if pd.isna(x) if not isinstance(x, (str, bool)) else False:
        return None
    return x


def load_market(with_limits=False):
    cols = "date code open high low close preclose amount up_limit down_limit valid suspended".split()
    d = pd.read_parquet(WORK / "study" / "second.parquet", columns=cols)
    d["date"] = pd.to_datetime(d["date"])
    d = d.sort_values(["code","date"],ignore_index=True)
    assert not d.duplicated(["code","date"]).any()
    idx,cal = pd.factorize(d.date,sort=True)
    dates = cal.strftime("%Y-%m-%d").to_numpy()
    d["day"] = dates[idx]
    d["board"] = np.where(d.code.str.startswith(("30","68")),20,10)
    # screen_panel.valid has already checked both limits to the cent, dated ST, N/C,
    # delisting prefixes, volume, prices and turnover from the daily file.
    ok = d.valid.eq(True) & d.suspended.eq(False) & (d.close>0) & (d.open>0)
    ok = ok & (d.open>=d.down_limit-.004) & (d.open<=d.up_limit+.004)
    d["valid_now"]=ok
    d["factor"]=d.close.div(d.preclose).where(ok)
    d["ordinal"]=idx
    g=d.groupby("code",sort=False)
    pre=np.ones(len(d))
    for i in range(1,6):
        pre*=g.factor.shift(i).to_numpy()
    consecutive=g.ordinal.shift(5).eq(idx-5)
    d["pre5"]=np.round((pre-1)*100,8)
    for horizon in [20,60]:
        # Full trailing horizon, shifted before the opening day.
        trailing=np.log(d.factor).rolling(horizon,min_periods=horizon).sum().shift(1)
        d["pre"+str(horizon)]=(np.expm1(trailing)*100).where(g.ordinal.shift(horizon).eq(idx-horizon)).round(7)
    d["pre_amount"]=g.amount.shift()
    next_ok=(g.ordinal.shift(-1).eq(idx+1)&g.valid_now.shift(-1).eq(True))
    d["next_open"]=g.open.shift(-1).where(next_ok)
    d["next_down"]=g.down_limit.shift(-1).where(next_ok)
    d["gap"]=((d.open/d.preclose-1)*100).round(8)
    d["intraday"]=((d.close/d.open-1)*100).round(8)
    d["close_ret"]=((d.factor-1)*100).round(8)
    d["next_open_ret"]=(d.close/d.open*d.next_open/g.preclose.shift(-1)-1)*100
    d["open_at_limit"]=(d.open>=d.up_limit-.004)|(d.open<=d.down_limit+.004)
    d["exit_ret"]=d.next_open_ret.copy()
    stuck=d.next_open.le(d.next_down+.004)
    d.loc[stuck,"exit_ret"]=np.nan
    d["delayed"]=stuck
    # No imputation for a missing session. Only an observed limit-down opening
    # can be followed through to a later valid print. Hold at most 5 open dates.
    left=np.flatnonzero(stuck)
    rebase=(d.close/d.open).to_numpy()[left]
    for i in range(1,6):
        if not len(left):break
        near=np.minimum(left+i,len(d)-1)
        path=d.iloc[near]
        present=(idx[near]==idx[left]+i)&(d.code.to_numpy()[near]==d.code.to_numpy()[left])&ok.to_numpy()[near]
        free=present&(path.open.to_numpy()>path.down_limit.to_numpy()+.004)
        d.loc[left[free],"exit_ret"]=100*(rebase[free]*(path.open/path.preclose).to_numpy()[free]-1)
        hold=present&~free
        rebase=rebase[hold]*path.factor.to_numpy()[hold]
        left=left[hold]
    keep=ok&consecutive&d.pre5.notna()&d.day.between(START,END)
    d=d.loc[keep, "day code open high low close preclose up_limit down_limit gap intraday close_ret next_open next_down next_open_ret exit_ret delayed pre5 pre20 pre60 board pre_amount open_at_limit".split()].copy()
    d["limit_pct"]=(d.up_limit/d.preclose-1)*100
    d["pre_liquidity_bin"]=pd.cut(d.groupby(["day","board"]).pre_amount.rank(pct=True),
         [0,.2,.4,.6,.8,1.000001],labels=["Q1","Q2","Q3","Q4","Q5"],include_lowest=True)
    if not with_limits:d=d[~d.open_at_limit].copy()
    d["year"]=d.day.str[:4]
    d["pre5_bin"]=pd.cut(d.pre5,[-np.inf,-10,0,10,np.inf],labels=["<−10","−10至0","0至10","≥10"],right=False)
    d["gap_bin"]=pd.cut(d.gap,[-np.inf,0,3,5,7,np.inf],labels=["低开","0至3","3至5","5至7","≥7"],right=False)
    return d


def block_ci(series, calendar, reps=REPS, block=5):
    vals = pd.Series(series, dtype=float).reindex(calendar).to_numpy()
    if np.isfinite(vals).sum() < 15:
        return [None, None]
    rng = np.random.default_rng(RNG_SEED)
    n = len(vals)
    pieces = int(np.ceil(n / block))
    starts = rng.integers(0, n, size=(reps, pieces))
    ix = ((starts[:, :, None] + np.arange(block)[None, None, :]) % n).reshape(reps, -1)[:, :n]
    sample = vals[ix]
    denom = np.isfinite(sample).sum(axis=1)
    means = np.nansum(sample, axis=1)[denom>0] / denom[denom>0]
    return [float(q) for q in np.quantile(means, [0.025, 0.975])]


def summarize(df):
    if df.empty:
        return {"n": 0, "days": 0}
    daily = df.groupby("day")["intraday"].mean()
    next_daily = df.groupby("day")["next_open_ret"].mean()
    return {
        "n": int(len(df)), "days": int(df["day"].nunique()),
        "next_open_n": int(df["next_open_ret"].notna().sum()),
        "red": float((df.intraday < 0).mean()*100),
        "delayed": int(df.delayed.sum()),"exit_n":int(df.exit_ret.count()),
        "exit_mean": float(df.exit_ret.mean()), "close_mean":float(df.close_ret.mean()),
        "gap_mean": float(df["gap"].mean()),
        "intraday_mean": float(df["intraday"].mean()),
        "intraday_median": float(df["intraday"].median()),
        "close_below_preclose": float((df["close_ret"] <= 0).mean() * 100),
        "intraday_down3": float((df["intraday"] <= -3).mean() * 100),
        "open_buy_next_open_mean": float(df["next_open_ret"].mean()),
        "open_buy_next_open_median": float(df["next_open_ret"].median()),
        "next_open_down_limit": float((df.loc[df["next_open"].notna(), "next_open"] <=
                                        df.loc[df["next_open"].notna(), "next_down"] + 0.004).mean() * 100),
        "daily_intraday_mean": float(daily.mean()),
        "daily_intraday_ci": block_ci(daily, sorted(df["day"].unique())),
        "daily_next_open_mean": float(next_daily.mean()),
        "daily_next_open_ci": block_ci(next_daily, sorted(df["day"].unique())),
    }


def matched_comparison(df, year, strict_liquidity=False):
    x = df[df["year"].eq(year) & df["gap"].ge(0) & df["gap"].lt(3) |
           df["year"].eq(year) & df["gap"].ge(5)].copy()
    x["arm"] = np.where(x["gap"].ge(5), "high", "reference")
    keys = ["day", "board", "pre5_bin"]
    if strict_liquidity:
        keys.append("pre_liquidity_bin")
    keys.append("arm")
    x["below"]=100*x.close_ret.le(0)
    m = x.groupby(keys, observed=True).agg(
        n=("code", "size"), intraday=("intraday", "mean"),
        next_open=("next_open_ret", "mean"), below=("below","mean")
    ).reset_index()
    index_keys = ["day", "board", "pre5_bin"]
    if strict_liquidity:
        index_keys.append("pre_liquidity_bin")
    wide = m.pivot(index=index_keys, columns="arm",
                   values=["n", "intraday", "next_open", "below"])
    if not {("n", "high"), ("n", "reference"), ("intraday", "high"),
            ("intraday", "reference"), ("next_open", "high"),
            ("next_open", "reference")}.issubset(set(wide.columns)):
        return {"days": 0, "cells": 0, "matched_rows": 0}
    wide = wide.dropna(subset=[("n", "high"), ("n", "reference")])
    if wide.empty:
        return {"days": 0, "cells": 0, "matched_rows": 0}
    cell = pd.DataFrame(index=wide.index)
    for name, col in [("intraday", "intraday"), ("next_open", "next_open"), ("below", "below")]:
        cell[name] = wide[(col, "high")] - wide[(col, "reference")]
    by_day = cell.groupby(level="day").mean()
    calendar = sorted(df.loc[df["year"].eq(year), "day"].unique())
    return {
        "days": int(len(by_day)), "cells": int(len(cell)),
        "matched_rows": int(wide[("n", "high")].sum() + wide[("n", "reference")].sum()),
        "intraday_delta": float(by_day["intraday"].mean()),
        "intraday_ci": block_ci(by_day["intraday"], calendar),
        "next_open_delta": float(by_day["next_open"].mean()),
        "next_open_ci": block_ci(by_day["next_open"], calendar),
        "below_preclose_delta": float(by_day["below"].mean()),
        "below_preclose_ci": block_ci(by_day["below"], calendar),
    }


def matched_by_phase(df, year):
    """Liquidity-matched opening-gap comparison split by the market cycle label."""
    x = df[df["year"].eq(year) & (((df["gap"].ge(0)) & (df["gap"].lt(3))) |
                                  df["gap"].ge(5))].copy()
    x["arm"] = np.where(x["gap"].ge(5), "high", "reference")
    keys = ["day", "board", "pre5_bin", "pre_liquidity_bin", "arm"]
    x["below"]=100*x.close_ret.le(0)
    m = x.groupby(keys, observed=True).agg(
        n=("code", "size"), intraday=("intraday", "mean"),
        next_open=("next_open_ret", "mean"),
        below=("below","mean")).reset_index()
    index_keys = keys[:-1]
    wide = m.pivot(index=index_keys, columns="arm",
                   values=["n", "intraday", "next_open", "below"])
    required = [(metric, arm) for metric in ["n", "intraday", "next_open"]
                for arm in ["high", "reference"]]
    if not set(required).issubset(set(wide.columns)):
        return {}
    wide = wide.dropna(subset=[("n", "high"), ("n", "reference")])
    if wide.empty:
        return {}
    cell = pd.DataFrame(index=wide.index)
    for name in ["intraday", "next_open", "below"]:
        cell[name] = wide[(name, "high")] - wide[(name, "reference")]
    by_day = cell.groupby(level="day").mean()
    by_day["matched_rows"]=wide["n"].sum(axis=1).groupby(level="day").sum()
    phase_map = df[["day", "market_phase"]].drop_duplicates("day").set_index("day")["market_phase"]
    by_day["market_phase"] = phase_map.reindex(by_day.index)
    calendar = sorted(df.loc[df["year"].eq(year), "day"].unique())
    result = {}
    for phase, q in by_day.groupby("market_phase", observed=True):
        result[str(phase)] = {
            "days": int(len(q)), "matched_rows": int(q["matched_rows"].sum()),
            "intraday_delta": float(q["intraday"].mean()),
            "intraday_ci": block_ci(q["intraday"], calendar),
            "next_open_delta": float(q["next_open"].mean()),
            "next_open_ci": block_ci(q["next_open"], calendar),
            "below_preclose_delta": float(q["below"].mean()),
        }
    return result


def momentum_slices(df, year):
    x = df[df["year"].eq(year)].copy()
    result = {}
    for p in ["<−10", "−10至0", "0至10", "≥10"]:
        q = x[x["pre5_bin"].astype(str).eq(p) & x["gap"].ge(5)]
        result[p] = summarize(q)
    return result


def theme_case_rows(d, radar, dates, themes, dates_to_show):
    out = []
    theme_codes = radar["themes"]
    panel = radar["ts"]
    mood = {row["day"]: {"score": row["cycle"], "phase": row["phase"]} for row in radar["market"]}
    d=d[d.day.isin(dates_to_show)]
    for day in dates_to_show:
        if day not in dates:
            continue
        for theme in themes:
            codes = [str(c).zfill(6) for c in theme_codes[theme]]
            q = d[d["day"].eq(day) & d["code"].isin(codes)]
            if q.empty:
                continue
            i = dates.index(day)
            p = panel[theme][i]
            out.append({
                "day": day, "theme": theme, "n": int(len(q)),
                "open_gap": float(q["gap"].mean()),
                "intraday": float(q["intraday"].mean()),
                "close_return": float(q["close_ret"].mean()),
                "breadth_up": float((q["close_ret"] > 0).mean() * 100),
                "board_limit_up": int((q["close"] >= q["up_limit"] - .004).sum()),
                "cycle_heat": p[0], "cycle_state": radar["cycle"][theme][i]["phase"],
                "cycle_mean_return": p[2], "cycle_breadth": p[4],
                "market_mood": mood.get(day, {}).get("score"),
                "market_phase": mood.get(day, {}).get("phase"),
            })
    return out


def case_studies(d, radar):
    dates = [x[0] for x in radar["days"]]
    specs = [
        {
            "id": "deepseek_r1_cny",
            "title": "DeepSeek-R1 发布后，春节前后分段定价",
            "published": "2025-01-20",
            "published_time": "官方更新日志记录日期，未提供精确时刻",
            "first_session": "2025-01-21",
            "window": ["2025-01-17", "2025-01-20", "2025-01-21", "2025-01-22", "2025-01-23", "2025-01-24", "2025-01-27", "2025-02-05", "2025-02-06", "2025-02-07", "2025-02-10"],
            "themes": ["AI软件", "华为算力", "算力硬件", "光通信"],
            "interpretation": "R1 于 1 月 20 日公布。上交所公告显示 1 月 28 日至 2 月 4 日休市，2 月 5 日开市。1 月 21 日至 27 日已是可交易的初始反应，假期又积累了多项全球 AI 信息。节后上涨不能单独归因于 R1，也不能把节后第一天叫作首次消息反应。",
            "sources": ["deepseek", "sse_cny"],
        },
        {
            "id": "ai_plus_policy",
            "title": "国务院“人工智能+”意见，晚间公开后的分化",
            "published": "2025-08-26",
            "published_time": "17:57，北京时间，收盘后",
            "first_session": "2025-08-27",
            "window": ["2025-08-21", "2025-08-22", "2025-08-25", "2025-08-26", "2025-08-27", "2025-08-28", "2025-08-29", "2025-09-01"],
            "themes": ["华为算力", "算力硬件", "AI软件", "半导体", "光通信", "机器人"],
            "interpretation": "政策文件落款为 8 月 21 日，工信部官网于 8 月 26 日 17:57 发布。此前市场已有相关政策讨论，不能把首个完整反应日视为市场第一次听到该方向。首个完整反应日的 AI 子主题表现分化，随后部分算力与光通信方向又走强。该窗口不能支持简单的消息因果判断。",
            "sources": ["ai_plus_policy"],
        },
        {
            "id": "robot_training_2026",
            "title": "2026 人形机器人实景实训专项行动，先修复后回落",
            "published": "2026-06-08",
            "published_time": "16:52，北京时间，收盘后",
            "first_session": "2026-06-09",
            "window": ["2026-06-05", "2026-06-08", "2026-06-09", "2026-06-10", "2026-06-11", "2026-06-12"],
            "themes": ["机器人", "华为算力", "算力硬件", "AI软件", "半导体", "光通信"],
            "interpretation": "工信部与国资委通知在 6 月 8 日收盘后公开。机器人固定观察组此前处于走强轨迹，但全市场情绪低迷。6 月 9 日的组内反应与随后两日必须连着看，不能把政策落地等同于短线主线得到确认。",
            "sources": ["robot_policy_2026"],
        },
    ]
    for s in specs:
        s["rows"] = theme_case_rows(d, radar, dates, s["themes"], s["window"])
    return specs


def run():
    d = load_market(with_limits=True)
    radar = json.loads((ROOT / "radar.json").read_text(encoding="utf-8"))
    market_phases = {row["day"]: radar["market"][j-1]["phase"] for j,row in enumerate(radar["market"]) if j}
    from forecast_study import study
    forecasts=study(d,radar,market_phases,block_ci)
    from transmission import transmission
    spill=transmission(d,radar,block_ci)
    d=d[~d.open_at_limit].copy()
    d["market_phase"] = d["day"].map(market_phases).fillna("未标注")
    bins = ["低开", "0至3", "3至5", "5至7", "≥7"]
    years = {}
    monthly = []
    reversal = {}
    paired = {}
    paired_liquidity = {}
    phase_matches = {}
    momentum = {}
    for y in ["2025", "2026"]:
        dy = d[d["year"].eq(y)]
        years[y] = {b: summarize(dy[dy["gap_bin"].astype(str).eq(b)]) for b in bins}
        paired[y] = matched_comparison(d, y)
        paired_liquidity[y] = matched_comparison(d, y, strict_liquidity=True)
        phase_matches[y] = matched_by_phase(d, y)
        momentum[y] = momentum_slices(d, y)
        z = dy[dy["gap"].ge(3)]
        reversal[y] = {
            "gap_ge3_n": int(len(z)),
            "close_below_open_pct": float((z["intraday"] < 0).mean() * 100) if len(z) else None,
            "close_at_or_below_preclose_pct": float((z["close_ret"] <= 0).mean() * 100) if len(z) else None,
            "intraday_down3_pct": float((z["intraday"] <= -3).mean() * 100) if len(z) else None,
            "open_buy_next_open_mean": float(z["next_open_ret"].mean()) if len(z) else None,
            "gap_ge5_and_intraday_red_n": int((dy["gap"].ge(5) & dy["intraday"].lt(0)).sum()),
        }
        for month, q in dy.groupby(dy["day"].str[:7]):
            for b in ["0至3", "3至5", "5至7", "≥7"]:
                g = q[q["gap_bin"].astype(str).eq(b)]
                if len(g):
                    monthly.append({"month": month, "gap_bin": b,
                                    "n": int(len(g)), "days": int(g.day.nunique()),
                                    "intraday": float(g.intraday.mean()),
                                    "next_open": float(g.next_open_ret.mean()),
                                    "close_below_preclose": float((g.close_ret <= 0).mean() * 100)})
    total = {
        "schema": "catalyst-study-v2",
        "period": [START, END],
        "generated": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M Asia/Shanghai"),
        "stock_days": int(len(d)), "stocks": int(d.code.nunique()),
        "trading_days": int(d.day.nunique()), "gap_bins": bins,
        "definitions": {
            "price_proxy": "高开指开盘相对前收至少 3% 或至少 5%，这是价格路径条件，不是新闻标签。",
            "t1_exit": "假设当日开盘买入，按 A 股 T+1 最早可卖的下一交易日开盘观察。开盘价不保证成交，次日跌停开盘单列。",
            "matching": "同日、同 10%/20% 涨幅制度、同前五日收益档。高开组缺口至少 5%，参照组为 0 至不足 3%。单元内等权，随后日期等权，五交易日区块抽样 1200 次。",
            "liquidity_sensitivity": "在主要配对结果之后追加探索性稳健性检查。额外控制前一日成交额在当日同板别的横截面五分位。",
            "limitations": "全市场缺口分组没有新闻标签。业绩预告只核对公告类型和归母净利润变动，不识别一致预期、账户或因果关系。股票池历史状态和停牌处理限制了结论。",
        },
        "years": years, "matched": paired, "matched_liquidity": paired_liquidity,
        "phase_matches": phase_matches, "forecasts":forecasts,"transmission":spill,
        "prior_momentum": momentum, "reversal_proxy": reversal,
        "monthly": monthly, "cases": case_studies(d, radar),
        "sources": {
            "deepseek": {"title": "DeepSeek-R1 正式发布记录", "url": "https://api-docs.deepseek.com/news/news250120/"},
            "sse_cny": {"title": "上交所 2025 年春节休市安排", "url": "https://big5.sse.com.cn/site/cht/www.sse.com.cn/disclosure/announcement/general/c/c_20250123_10770570.shtml"},
            "ai_plus_policy": {"title": "国务院“人工智能+”意见，工信部官网 17:57 发布", "url": "https://www.miit.gov.cn/xwfb/szyw/art/2025/art_f8bd63905b384841a84e643c1b9455c7.html"},
            "robot_policy_2026": {"title": "工信部、国资委 2026 年机器人实景实训专项行动通知", "url": "https://www.miit.gov.cn/zwgk/zcwj/wjfb/tz/art/2026/art_f291ccd3da4c47ce95741de63cc088e6.html"},
        },
    }
    (ROOT / "catalyst.json").write_text(
        json.dumps(clean(total), ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf-8")
    print("stock_days", total["stock_days"], "stocks", total["stocks"],
          "days", total["trading_days"])
    for y in years:
        print("YEAR", y)
        for b in bins:
            z = years[y][b]
            print(b, z.get("n"), "intra", round(z.get("intraday_mean") or 0, 3),
                  "below", round(z.get("close_below_preclose") or 0, 2),
                  "nextopen", round(z.get("open_buy_next_open_mean") or 0, 3),
                  "nextfloor", round(z.get("next_open_down_limit") or 0, 2))
        print("matched", paired[y])
        print("matched_liquidity", paired_liquidity[y])

        print("reversal", reversal[y])
    for c in total["cases"]:
        print("CASE", c["id"], len(c["rows"]))


if __name__ == "__main__":
    run()
