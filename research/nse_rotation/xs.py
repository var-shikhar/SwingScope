"""Cross-sectional stock rotation on NSE (survivorship-free bhavcopy panel).
Decide at month-end close t, trade at close of t+1, hold until next rebalance.
Cost per side COST on traded weight. IS 2011-07..2019-12, OOS 2020-01..2026-12."""
import os, pandas as pd, numpy as np
R = pd.read_pickle("w_radj.pkl"); C = pd.read_pickle("w_c.pkl"); V = pd.read_pickle("w_val.pkl")
DATES = R.index
COST = 0.20 / 100          # 0.1% STT + charges + slippage, per side
IS_END = pd.Timestamp("2019-12-31")
A = (1 + R.fillna(0)).cumprod().where(C.notna())  # adjusted price, NaN when not traded
ffA = A.ffill(limit=5)
VOL = R.rolling(252, min_periods=200).std() * np.sqrt(248)
VOL63 = R.rolling(63, min_periods=50).std() * np.sqrt(248)
LIQ = V.rolling(63, min_periods=40).median()
FUNDS = set(pd.read_csv("exclude_funds.csv", header=None)[0])
STOCK = ~C.columns.isin(list(FUNDS))
NIFTY = pd.read_csv(os.environ.get("EOD2_DIR", "eod2_data") + "/daily/niftybees.csv", parse_dates=["Date"], index_col="Date").Close.reindex(DATES).ffill()

def month_ends():
    s = pd.Series(DATES, index=DATES)
    me = s.groupby([DATES.year, DATES.month]).max().to_numpy()
    return [pd.Timestamp(x) for x in me if x >= pd.Timestamp("2011-06-01")]

def universe(t, n, minpx=20):
    i = DATES.get_loc(t)
    ok = C.loc[t].notna() & (C.loc[t] >= minpx) & STOCK & ffA.iloc[max(0, i - 252)].notna() & LIQ.loc[t].notna()
    liq = LIQ.loc[t][ok]
    return liq.nlargest(n).index

def lag(t, k):
    i = DATES.get_loc(t); return DATES[max(0, i - k)]

def score(t, u, kind):
    a = ffA.loc[t, u]
    if kind == "mom12_1": return ffA.loc[lag(t, 21), u] / ffA.loc[lag(t, 252), u] - 1
    if kind == "mom6_1": return ffA.loc[lag(t, 21), u] / ffA.loc[lag(t, 126), u] - 1
    if kind == "mom12": return a / ffA.loc[lag(t, 252), u] - 1
    if kind == "mom6": return a / ffA.loc[lag(t, 126), u] - 1
    if kind == "mom3": return a / ffA.loc[lag(t, 63), u] - 1
    if kind == "rev1": return -(a / ffA.loc[lag(t, 21), u] - 1)
    if kind == "lowvol": return -VOL.loc[t, u]
    if kind == "hi52":
        i = DATES.get_loc(t); hi = ffA.iloc[max(0, i - 252):i + 1][u].max(); return a / hi
    if kind == "riskadj":  # NSE momentum-index style: 6m and 12m return over vol, z-scored, averaged
        v = VOL.loc[t, u]
        m6 = (a / ffA.loc[lag(t, 126), u] - 1) / v; m12 = (a / ffA.loc[lag(t, 252), u] - 1) / v
        z = lambda x: (x - x.mean()) / x.std()
        return (z(m6) + z(m12)) / 2
    if kind == "mom_lowvol":
        m = ffA.loc[lag(t, 21), u] / ffA.loc[lag(t, 252), u] - 1
        return m.rank(pct=True) + (-VOL.loc[t, u]).rank(pct=True)
    raise KeyError(kind)

def backtest(kind, n=200, k=20, regime=None, every=1, cost=COST):
    mes = month_ends(); w_prev = pd.Series(dtype=float); daily = []
    for j in range(0, len(mes) - 1, every):
        t = mes[j]; t_next = mes[min(j + every, len(mes) - 1)]
        i = DATES.get_loc(t)
        if i + 1 >= len(DATES): break
        trade_day = DATES[i + 1]
        if kind == "ew":
            pick = universe(t, n)
        else:
            u = universe(t, n); s = score(t, u, kind).dropna(); pick = s.nlargest(k).index
        risk_on = True
        if regime == "sma200": risk_on = NIFTY.loc[t] > NIFTY.loc[:t].tail(200).mean()
        w = pd.Series(1.0 / len(pick), index=pick) if (risk_on and len(pick)) else pd.Series(dtype=float)
        turn = w.subtract(w_prev, fill_value=0).abs().sum()
        j2 = DATES.get_loc(t_next)
        span = DATES[i + 2: j2 + 2]  # returns earned after the trade-day close, through next trade day
        if len(w):
            rr = R.loc[span, w.index].fillna(0)
            growth = (1 + rr).cumprod()
            val = (growth * w).sum(axis=1)
            pr = val / val.shift(1, fill_value=1.0) - 1
            # drifted weights at the end, for the next turnover
            w_end = growth.iloc[-1] * w; w_prev = w_end / w_end.sum()
        else:
            pr = pd.Series(0.0, index=span); w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost
        daily.append(pr)
    return pd.concat(daily)

def stats(r):
    if len(r) < 50: return {}
    eq = (1 + r).cumprod(); yrs = len(r) / 248
    return dict(ann=(eq.iloc[-1] ** (1 / yrs) - 1) * 100, dd=(eq / eq.cummax() - 1).min() * 100,
                sh=r.mean() / r.std() * np.sqrt(248), vol=r.std() * np.sqrt(248) * 100)

def split(r):
    return stats(r[r.index <= IS_END]), stats(r[r.index > IS_END])
