"""Overnight strategy: decide at 15:27 from today's bars, buy at the 15:28 open,
sell next morning. Costs 0.035% round trip."""
import numpy as np, pandas as pd
from harness import Days, Trade, stats, report, COST_PCT
m = pd.read_pickle("nifty_1min.pkl"); D = Days(m)
closes = pd.Series([b["c"][-1] for b in D.bars], index=D.dates)
def run(rule, exit_min=0, label=""):
    tr = []
    for k in range(len(D.dates) - 1):
        b, nb = D.bars[k], D.bars[k + 1]
        i = len(b["c"]) - 2  # 15:28 bar: decide on bars up to 15:27
        h, l, c = b["h"][:i].max(), b["l"][:i].min(), b["c"][i - 1]
        ibs = (c - l) / (h - l) if h > l else 0.5
        intra = c / b["o"][0] - 1
        hist = closes.iloc[max(0, k - 200):k]  # previous closes only
        ctx = dict(ibs=ibs, intra=intra, c=c, sma50=hist.iloc[-50:].mean() if len(hist) >= 50 else np.nan,
                   sma200=hist.mean() if len(hist) >= 200 else np.nan, dow=D.dates[k].dayofweek,
                   gap_days=(D.dates[k + 1] - D.dates[k]).days)
        if not rule(ctx): continue
        e = b["o"][i]
        x = nb["o"][0] if exit_min == 0 else nb["c"][exit_min - 1]
        tr.append(Trade(D.dates[k], 1, e, x, "open", 0))
    return report(label, tr), tr
run(lambda x: True, label="every night")
for e in (0, 1, 5, 15, 30):
    run(lambda x: x["ibs"] > 0.75, e, f"IBS>0.75 exit at minute {e}")
run(lambda x: x["ibs"] > 0.5, label="IBS>0.5")
run(lambda x: x["intra"] > 0, label="up day")
run(lambda x: x["ibs"] > 0.75 and x["c"] > x["sma50"], label="IBS>0.75 & >SMA50")
run(lambda x: x["ibs"] > 0.75 and x["c"] > x["sma200"], label="IBS>0.75 & >SMA200")
run(lambda x: x["c"] > x["sma50"], label=">SMA50 only")
(_, _), tr = run(lambda x: x["ibs"] > 0.75, label="IBS>0.75 (base)")
r = pd.Series([t.ret for t in tr], index=[t.day for t in tr])
print("per year sum %:", r.groupby(r.index.year).sum().round(1).to_dict())
print("per year trades:", r.groupby(r.index.year).size().to_dict())
print("worst 5 nights:", r.nsmallest(5).round(2).to_dict())
