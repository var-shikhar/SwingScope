import numpy as np, pandas as pd
d = pd.read_pickle("nifty_daily.pkl"); d = d[d.bars >= 300]
d["prev"] = d.close.shift()
on = (d.open / d.prev - 1) * 100; intra = (d.close / d.open - 1) * 100
for name, s in [("overnight", on), ("intraday", intra)]:
    for lab, x in [("IS", s[:"2022"]), ("OOS", s["2023":])]:
        print(f"{name:9s} {lab}: mean={x.mean():.4f}% std={x.std():.3f} ann_sum={x.mean()*252:.1f}% t={x.mean()/x.std()*np.sqrt(x.count()):.2f}")
# intraday horizon predictability: return first k minutes vs rest of day
m = pd.read_pickle("nifty_1min.pkl")
m["date"] = m.index.date
g = m.groupby("date")
rows = []
for dt, x in g:
    if len(x) < 370: continue
    c = x.close.to_numpy(); o = x.open.iloc[0]
    rows.append({"date": pd.Timestamp(dt), "o": o, "c15": c[14], "c30": c[29], "c60": c[59], "c120": c[119], "c240": c[239], "c345": c[344], "close": c[-1]})
r = pd.DataFrame(rows).set_index("date"); r["prev"] = d.close.reindex(r.index).shift().values
r = r.dropna()
def corr(a, b, lab):
    for per, sl in [("IS", slice(None, "2022")), ("OOS", slice("2023", None))]:
        x, y = a[sl], b[sl]
        hit = (np.sign(x) == np.sign(y)).mean()
        print(f"{lab:38s} {per}: corr={np.corrcoef(x, y)[0,1]:+.3f} same-sign={hit:.3f} n={len(x)}")
corr(r.c30/r.prev-1, r.close/r.c345-1, "prevclose->9:45 vs last 30m")
corr(r.c30/r.o-1, r.close/r.c30-1, "first 30m vs rest of day")
corr(r.c60/r.o-1, r.close/r.c60-1, "first 60m vs rest of day")
corr(r.o/r.prev-1, r.close/r.o-1, "gap vs open->close")
corr(r.c120/r.o-1, r.close/r.c120-1, "first 2h vs rest")
corr(r.c240/r.o-1, r.close/r.c240-1, "first 4h vs last ~2h")
corr(r.close/r.o-1, (r.o.shift(-1)/r.close-1), "intraday vs next overnight")
