"""Daily swing rules on Nifty. Decide at the close, trade at the close (MOC-like).
Position held from close t to close t+1 when pos[t]==1. Cost 0.035% per round trip
charged on each entry. IS 2017-2022, OOS 2023-2026."""
import numpy as np, pandas as pd
d = pd.read_pickle("nifty_daily.pkl"); d = d[d.bars >= 300].copy()
c, o, h, l = d.close, d.open, d.high, d.low
r_cc = c.pct_change().shift(-1) * 100           # close t -> close t+1
r_co = (o.shift(-1) / c - 1) * 100              # close t -> open t+1
COST = 0.035
def rsi(s, n):
    dlt = s.diff(); up = dlt.clip(lower=0).ewm(alpha=1/n, adjust=False).mean(); dn = (-dlt.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)
def evaluate(pos, label, ret=r_cc):
    pos = pos.fillna(0).astype(int)
    entries = (pos.diff().fillna(pos) > 0).astype(int)
    daily = pos * ret - entries * COST
    out = []
    for name, m in (("IS", d.index <= "2022-12-31"), ("OOS", d.index > "2022-12-31")):
        x = daily[m].dropna(); p = pos[m]
        n_tr = int(entries[m].sum()); yrs = len(x) / 248
        eq = (1 + x / 100).cumprod(); dd = (eq / eq.cummax() - 1).min() * 100
        ann = ((eq.iloc[-1]) ** (1 / yrs) - 1) * 100
        sh = x.mean() / x.std() * np.sqrt(248) if x.std() > 0 else 0
        per_tr = x.sum() / n_tr if n_tr else 0
        out.append(f"{name}: tr/yr={n_tr/yrs:5.1f} inmkt={p.mean()*100:4.0f}% ann={ann:6.1f}% dd={dd:6.1f}% sh={sh:4.2f} /trade={per_tr:+.3f}%")
    print(f"{label:38s}", " | ".join(out))
r2 = rsi(c, 2); sma200 = c.rolling(200).mean(); sma5 = c.rolling(5).mean(); sma50 = c.rolling(50).mean()
ibs = (c - l) / (h - l)
evaluate(pd.Series(1, index=d.index), "buy & hold")
evaluate(pd.Series(1, index=d.index), "every night (close->open)", r_co)
# Connors RSI2: enter RSI2<10 above SMA200, exit close>SMA5
def stateful(enter, exit_):
    pos = np.zeros(len(d)); s = 0
    for i in range(len(d)):
        if s == 0 and enter.iloc[i]: s = 1
        elif s == 1 and exit_.iloc[i]: s = 0
        pos[i] = s
    return pd.Series(pos, index=d.index)
for th in (5, 10, 20):
    evaluate(stateful((r2 < th) & (c > sma200), c > sma5), f"RSI2<{th} & >SMA200, exit >SMA5")
    evaluate(stateful(r2 < th, c > sma5), f"RSI2<{th}, exit >SMA5")
evaluate(stateful(ibs < 0.2, c > h.shift(1)), "IBS<0.2, exit close>prev high")
evaluate(stateful((ibs < 0.2) & (c > sma200), c > h.shift(1)), "IBS<0.2 & >SMA200, exit >prev high")
# trend following
for n in (50, 100, 200):
    evaluate((c > c.rolling(n).mean()).astype(int), f"above SMA{n} (close-to-close)")
for n in (20, 55):
    evaluate(stateful(c >= c.rolling(n).max(), c <= c.rolling(n // 2).min()), f"Donchian {n}/{n//2} breakout")
# turn of month: last 2 and first 3 trading days
mon = d.index.to_period("M"); rank = d.groupby(mon).cumcount(); left = d.groupby(mon).cumcount(ascending=False)
evaluate(((left <= 1) | (rank <= 2)).astype(int).shift(1).fillna(0) * 0 + ((left.shift(-1) <= 1) | (rank.shift(-1) <= 2)).astype(float).fillna(0), "turn of month (hold into TOM days)")
