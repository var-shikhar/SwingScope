"""Single-stock swing lab on NSE daily data (eod2_data, adjusted for splits/bonus).
Signal at a bar's close, fill at the next bar's open.
Cost per side default 0.15% (delivery: STT 0.1% + stamp/exchange/GST + slippage).
IS 2000-2014, OOS 2015-2026."""
import os, sys, numpy as np, pandas as pd
def sma(s, n): return s.rolling(n).mean()
def ema(s, n): return s.ewm(span=n, adjust=False).mean()
def rsi(s, n):
    d = s.diff(); up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)
def atr(df, n):
    pc = df.close.shift()
    tr = pd.concat([df.high - df.low, (df.high - pc).abs(), (df.low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()
def stateful(enter_long, exit_long):
    el, xl = enter_long.to_numpy(), exit_long.to_numpy(); pos = np.zeros(len(el)); s = 0
    for i in range(len(el)):
        if s == 1 and xl[i]: s = 0
        if s == 0 and el[i]: s = 1
        pos[i] = s
    return pd.Series(pos, index=enter_long.index)
DATA = os.environ.get("EOD2_DIR", "eod2_data") + "/daily/{}.csv"
IS_END = pd.Timestamp("2014-12-31")
START = pd.Timestamp("2000-01-01")
PER_YEAR = {"1D": 248, "1W": 52}
COST_SIDE = 0.15 / 100
# demergers not adjusted in the source: (date, factor applied to earlier prices)
FIXES = {"reliance": [("2006-01-18", None), ("2023-07-20", None)]}

def load(sym):
    d = pd.read_csv(DATA.format(sym), parse_dates=["Date"], index_col="Date")
    d = d[["Open", "High", "Low", "Close", "Volume"]].rename(columns=str.lower)
    d = d[~d.index.duplicated()].sort_index()
    for t, f in FIXES.get(sym, []):
        t = pd.Timestamp(t); i = d.index.get_loc(t)
        pc = d.close.iloc[i - 1]
        if f is None:
            # 2006: open print is bad; treat the whole close-to-close move as the demerger
            f = d.close.iloc[i] / pc if t.year == 2006 else d.open.iloc[i] / pc
        if t.year == 2006: d.iloc[i, 0] = pc * f
        d.loc[d.index < t, ["open", "high", "low", "close"]] *= f
    # unadjusted splits/bonuses in the source (old years): a one-day fall of more than 40%
    r = d.close / d.close.shift() - 1
    for t in r.index[r < -0.40]:
        i = d.index.get_loc(t); f = d.close.iloc[i] / d.close.iloc[i - 1]
        d.loc[d.index < t, ["open", "high", "low", "close"]] *= f
    return d[d.index >= START - pd.Timedelta(days=400)]

def weekly(d):
    w = d.resample("W-FRI").agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    return w.dropna()

def simulate(df, pos, cost=COST_SIDE):
    p1 = pos.shift(1).fillna(0); p2 = pos.shift(2).fillna(0)
    gap = (df.open / df.close.shift() - 1).fillna(0); body = df.close / df.open - 1
    ret = (1 + p2 * gap) * (1 + p1 * body) - 1 - (p1 - p2).abs() * cost
    return ret, p1

def trades(ret, p1):
    out = []; cur = 0.0; inpos = False
    for r, p in zip(ret.to_numpy(), p1.to_numpy()):
        if p != 0 and not inpos: inpos, cur = True, 0.0
        if inpos: cur = (1 + cur) * (1 + r) - 1
        if p == 0 and inpos: out.append(cur); inpos = False
    if inpos: out.append(cur)
    return np.array(out)

def metrics(ret, p1, tf):
    if len(ret) < 20: return {}
    eq = (1 + ret).cumprod(); yrs = len(ret) / PER_YEAR[tf]; tr = trades(ret, p1)
    return dict(ann=(eq.iloc[-1] ** (1 / yrs) - 1) * 100, dd=(eq / eq.cummax() - 1).min() * 100,
                sh=ret.mean() / ret.std() * np.sqrt(PER_YEAR[tf]) if ret.std() > 0 else 0,
                n=len(tr), tpy=len(tr) / yrs, win=(tr > 0).mean() * 100 if len(tr) else 0,
                avg=tr.mean() * 100 if len(tr) else 0, expo=(p1 != 0).mean() * 100)

def split(df, pos, tf, cost=COST_SIDE):
    ret, p1 = simulate(df, pos, cost)
    keep = df.index >= START; ret, p1 = ret[keep], p1[keep]
    m = ret.index <= IS_END
    return metrics(ret[m], p1[m], tf), metrics(ret[~m], p1[~m], tf)

def voltarget(df, pos, n=20, target=0.25, per=248):
    vol = df.close.pct_change().rolling(n).std() * np.sqrt(per)
    return pos * (target / vol).clip(upper=1.0).fillna(0)

def strategies(df, per):
    c, h, l = df.close, df.high, df.low
    S = {}
    S["buy & hold"] = pd.Series(1.0, index=c.index)
    for f, s in ((10, 30), (20, 50), (50, 200)):
        S[f"EMA {f}/{s}"] = (ema(c, f) > ema(c, s)).astype(float)
    for n in (20, 50, 100, 200):
        S[f"above SMA{n}"] = (c > sma(c, n)).astype(float)
    for n, x in ((20, 10), (55, 20), (100, 50)):
        S[f"Donchian {n}/{x}"] = stateful(c > h.rolling(n).max().shift(), c < l.rolling(x).min().shift())
    for p, k in ((10, 3.0),):
        a = atr(df, p); mid = (h + l) / 2
        ub, lb = (mid + k * a).to_numpy(), (mid - k * a).to_numpy(); cc = c.to_numpy()
        fu, fl, tr = ub.copy(), lb.copy(), np.ones(len(cc))
        for i in range(1, len(cc)):
            fu[i] = ub[i] if (ub[i] < fu[i-1] or cc[i-1] > fu[i-1]) else fu[i-1]
            fl[i] = lb[i] if (lb[i] > fl[i-1] or cc[i-1] < fl[i-1]) else fl[i-1]
            tr[i] = 1 if cc[i] > fu[i-1] else (-1 if cc[i] < fl[i-1] else tr[i-1])
        S[f"Supertrend {p},{k}"] = pd.Series((tr > 0).astype(float), index=c.index)
    for n in (per // 4, per // 2, per):
        S[f"TSMOM {n} bars"] = (c > c.shift(n)).astype(float)
    m = ema(c, 12) - ema(c, 26); S["MACD > signal"] = (m > ema(m, 9)).astype(float)
    hi52 = h.rolling(per).max()
    S["near 52w high (<5%), exit >15% off"] = stateful(c >= 0.95 * hi52, c < 0.85 * hi52)
    trend = c > sma(c, 200 if per > 100 else 40)
    r2 = rsi(c, 2)
    for th in (5, 10, 25):
        S[f"RSI2<{th} & uptrend, exit >SMA5"] = stateful((r2 < th) & trend, c > sma(c, 5))
        S[f"RSI2<{th}, exit >SMA5"] = stateful(r2 < th, c > sma(c, 5))
    bm, bs = sma(c, 20), c.rolling(20).std()
    S["BB(20,2) low & uptrend, exit mid"] = stateful((c < bm - 2 * bs) & trend, c > bm)
    ibs = (c - l) / (h - l)
    S["IBS<0.2 & uptrend, exit close>prev high"] = stateful((ibs < 0.2) & trend, c > h.shift())
    dn3 = (c < c.shift()) & (c.shift() < c.shift(2)) & (c.shift(2) < c.shift(3))
    S["3 down closes & uptrend, exit up close"] = stateful(dn3 & trend, c > c.shift())
    e20 = ema(c, 20)
    S["EMA20 pullback in uptrend, exit 10-bar high"] = stateful((l <= e20) & (c > e20) & trend, c >= h.rolling(10).max().shift())
    for k in list(S):
        if k in ("buy & hold",) or k.startswith(("EMA", "above", "Donchian", "Supertrend", "TSMOM", "MACD", "near")):
            S[k + " +voltarget"] = voltarget(df, S[k], per=per)
    return S

def table(sym, cost=COST_SIDE):
    d = load(sym); rows = []
    for tf, df in (("1D", d), ("1W", weekly(d))):
        for name, pos in strategies(df, PER_YEAR[tf]).items():
            a, b = split(df, pos, tf, cost)
            if a and b:
                rows.append(dict(tf=tf, rule=name, **{f"IS_{k}": v for k, v in a.items()}, **{f"OOS_{k}": v for k, v in b.items()}))
    return pd.DataFrame(rows)

if __name__ == "__main__":
    sym = sys.argv[1] if len(sys.argv) > 1 else "reliance"
    R = table(sym); R.to_pickle(f"lab_{sym}.pkl")
    pd.set_option("display.width", 250); pd.set_option("display.max_rows", 300)
    cols = ["tf", "rule", "IS_ann", "IS_dd", "IS_sh", "IS_tpy", "IS_win", "IS_avg", "OOS_ann", "OOS_dd", "OOS_sh", "OOS_tpy", "OOS_win", "OOS_avg", "OOS_expo"]
    print(R[cols].round(2).to_string(index=False))
