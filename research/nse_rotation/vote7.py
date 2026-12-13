"""Consensus rule with chart-pattern votes and bearish-pattern vetoes."""
import pandas as pd, numpy as np, talib
import vote
from xs import DATES, split, R, NIFTY, month_ends, COST, score, universe
S = pd.read_pickle("chartsig.pkl")
def recent(name, t, days=20):
    i = DATES.get_loc(t); x = S[name].iloc[max(0, i - days + 1):i + 1]
    return x.any()
_orig = vote.methods
MODE = {}
def methods(t, u, q=0.3):
    M = _orig(t, u, q)
    if MODE.get("tight"): M["tight base breakout 20d"] = recent("tight base breakout", t).reindex(u).fillna(False).values
    if MODE.get("hi52"): M["52w-high breakout 20d"] = recent("52-week high breakout", t).reindex(u).fillna(False).values
    if MODE.get("flag"): M["bull flag 20d"] = recent("bull flag", t).reindex(u).fillna(False).values
    if MODE.get("veto"):
        bad = recent("head and shoulders (bearish)", t, 20).reindex(u).fillna(False).values
        M.loc[bad, :] = False
    return M
vote.methods = methods
rows = []
def run(name, need, mode, **kw):
    MODE.clear(); MODE.update(mode)
    r, cnt = vote.backtest_vote(need, n=500, k=30, regime="sma200", **kw); a, b = split(r)
    rows.append(dict(rule=name, avg_names=round(cnt.mean()), **{f"IS_{x}": v for x, v in a.items()}, **{f"OOS_{x}": v for x, v in b.items()}))
    print(name, flush=True); return r
base = run("base 4 of 6", 4, {})
run("4 of 7 (+tight base)", 4, dict(tight=1))
run("5 of 7 (+tight base)", 5, dict(tight=1))
run("4 of 7 (+52w breakout)", 4, dict(hi52=1))
run("5 of 8 (+tight base, +52w breakout)", 5, dict(tight=1, hi52=1))
run("4 of 6 + H&S veto", 4, dict(veto=1))
best = run("5 of 7 (+tight base) + H&S veto", 5, dict(tight=1, veto=1))
run("4 of 7 (+tight base) + H&S veto", 4, dict(tight=1, veto=1))
T = pd.DataFrame(rows); T.to_pickle("vote7.pkl"); pd.set_option("display.width", 250)
print(T.round(2).to_string(index=False))
