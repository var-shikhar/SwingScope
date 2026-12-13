"""Chart pattern detectors (breakout day = signal at close), vectorised over all stocks."""
import pandas as pd, numpy as np
from patlib import O, H, L, Cc, IS_END
def rmax(x, n, lag=0): return x.shift(lag).rolling(n, min_periods=int(n * 0.8)).max()
def rmin(x, n, lag=0): return x.shift(lag).rolling(n, min_periods=int(n * 0.8)).min()
def detect(o, h, l, c):
    S = {}
    sma50 = c.rolling(50, min_periods=40).mean(); sma200 = c.rolling(200, min_periods=160).mean()
    up = (c > sma50) & (sma50 > sma200)
    # 1 bull flag: >=20% pole into t-10, tight 10-day flag (<12% range), close breaks the flag high
    pole = c.shift(10) / rmin(l, 20, 10) - 1
    flag_rng = rmax(h, 10, 1) / rmin(l, 10, 1) - 1
    S["bull flag"] = (pole >= 0.20) & (flag_rng <= 0.12) & (c > rmax(h, 10, 1))
    # 2 ascending triangle: flat top touched in both halves of 40 days, rising lows, close above top
    res = rmax(h, 40, 1)
    t1 = rmax(h, 20, 21) >= 0.98 * res; t2 = rmax(h, 20, 1) >= 0.98 * res
    rising = rmin(l, 20, 1) > 1.03 * rmin(l, 20, 21)
    S["ascending triangle"] = t1 & t2 & rising & (c > res)
    # 3 tight base (volatility contraction): 20-day range under 40% of 60-day range, uptrend, breakout
    r20 = rmax(h, 20, 1) / rmin(l, 20, 1) - 1; r60 = rmax(h, 60, 1) / rmin(l, 60, 1) - 1
    S["tight base breakout"] = up & (r20 <= 0.4 * r60) & (c > rmax(h, 20, 1))
    # 4 cup and handle: lip 60-130 days ago, cup 15-45% deep, right side back near lip, small handle, breakout
    lip = rmax(c, 70, 60); bottom = rmin(c, 50, 10)
    depth = 1 - bottom / lip
    right = rmax(c, 15, 1) >= 0.95 * lip
    handle = 1 - rmin(l, 10, 1) / rmax(h, 15, 1) <= 0.12
    S["cup and handle"] = ((depth >= 0.15) & (depth <= 0.45)) & right & handle & (c > rmax(h, 15, 1)) & (c >= 0.97 * lip)
    # 5 double bottom: two lows within 4%, middle peak >=10% above, close above the middle peak
    b1 = rmin(l, 30, 30); b2 = rmin(l, 20, 5); peak = rmax(h, 25, 6)
    S["double bottom"] = ((b2 / b1 - 1).abs() <= 0.04) & (peak >= 1.10 * np.maximum(b1, b2)) & (c > peak) & (c.shift(1) <= peak)
    # 6 52-week-high breakout (Darvas style)
    S["52-week high breakout"] = (c > rmax(h, 250, 1)) & (c.shift(1) <= rmax(h, 250, 2))
    # 7 head-and-shoulders top (bearish, for avoidance): breakdown below neckline after a lower right shoulder
    ls = rmax(h, 20, 41); hd = rmax(h, 20, 21); rs = rmax(h, 20, 1); neck = rmin(l, 40, 1)
    S["head and shoulders (bearish)"] = (hd > 1.05 * ls) & (hd > 1.05 * rs) & ((rs / ls - 1).abs() < 0.05) & (c < neck)
    return {k: v.fillna(False) for k, v in S.items()}
if __name__ == "__main__":
    M = pd.read_pickle("mask500.pkl"); cols = M.columns[M.any()]
    o, h, l, c = (x[cols].astype("float64") for x in (O, H, L, Cc))
    S = detect(o, h, l, c); pd.to_pickle(S, "chartsig.pkl")
    fwd = {}
    for k in (5, 10, 20, 60):
        r = (c.shift(-k) / o.shift(-1) - 1).where(M[cols]); fwd[k] = r.sub(r.mean(axis=1), axis=0)
    rows = []
    for p, e0 in S.items():
        e = e0 & M[cols]; side = -1 if "bearish" in p else 1
        for k in fwd:
            pdm = fwd[k].where(e).mean(axis=1).dropna()
            for per, sel in (("IS", pdm.index <= IS_END), ("OOS", pdm.index > IS_END)):
                d = pdm[sel]; n = int(e[(e.index <= IS_END) if per == "IS" else (e.index > IS_END)].sum().sum())
                rows.append(dict(pattern=p, h=k, per=per, n=n, ex=d.mean() * 100, t=d.mean() / d.std() * np.sqrt(len(d))))
    T = pd.DataFrame(rows); T.to_pickle("chartpat.pkl")
    W = T.pivot_table(index=["pattern", "h"], columns="per", values=["n", "ex", "t"]).round(2)
    W.columns = [f"{a}_{b}" for a, b in W.columns]; print(W.to_string())
