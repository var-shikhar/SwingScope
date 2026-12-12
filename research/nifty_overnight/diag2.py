import numpy as np, pandas as pd
d = pd.read_pickle("nifty_daily.pkl"); d = d[d.bars >= 300].copy()
d["on_next"] = (d.open.shift(-1) / d.close - 1) * 100      # tonight's return (buy close, sell next open)
d["cc_next"] = (d.close.shift(-1) / d.close - 1) * 100
d["intra"] = (d.close / d.open - 1) * 100
d["ibs"] = (d.close - d.low) / (d.high - d.low)
d["sma200"] = d.close.rolling(200).mean(); d["sma50"] = d.close.rolling(50).mean()
d["dow"] = d.index.dayofweek
d["ret5"] = d.close.pct_change(5) * 100
d = d.dropna(subset=["on_next"])
def show(mask, lab, col="on_next"):
    out = []
    for per, sl in [("IS", slice(None, "2022")), ("OOS", slice("2023", None))]:
        x = d.loc[sl][mask.loc[sl]][col]
        out.append(f"{per}: n={len(x):4d} mean={x.mean():+.3f}% win={100*(x>0).mean():.0f}% t={x.mean()/x.std()*np.sqrt(len(x)):+.1f}")
    print(f"{lab:34s} " + " | ".join(out))
T = pd.Series(True, index=d.index)
print("--- overnight (close -> next open), cost to beat ~0.035%")
show(T, "all nights")
show(d.ibs < 0.25, "IBS < 0.25"); show(d.ibs.between(0.25, 0.75), "IBS mid"); show(d.ibs > 0.75, "IBS > 0.75")
show(d.intra < 0, "down day"); show(d.intra > 0, "up day")
show(d.intra < -0.5, "down day < -0.5%")
show(d.close > d.sma200, "above SMA200"); show(d.close < d.sma200, "below SMA200")
show(d.close > d.sma50, "above SMA50"); show(d.close < d.sma50, "below SMA50")
for k in range(5): show(d.dow == k, f"dow {k} (0=Mon)")
show((d.ibs < 0.5) & (d.close > d.sma200), "IBS<0.5 & >SMA200")
show((d.ibs < 0.25) & (d.close > d.sma200), "IBS<0.25 & >SMA200")
show(d.ret5 < -2, "5d drop > 2%")
print("--- close -> next close")
show(T, "all", "cc_next"); show(d.ibs < 0.25, "IBS<0.25", "cc_next"); show(d.ibs > 0.75, "IBS>0.75", "cc_next")
show(d.ret5 < -2, "5d drop>2%", "cc_next")
