"""Consensus: buy a stock only if several independent methods recommend it."""
import pandas as pd, numpy as np
import xs
from xs import ffA, VOL, DATES, score, lag, universe, R, NIFTY, split, month_ends, COST

def methods(t, u, q=0.3):
    i = DATES.get_loc(t)
    top = lambda s: s.rank(pct=True, ascending=True) >= 1 - q
    M = {}
    M["riskadj mom"] = top(score(t, u, "riskadj"))
    M["12-1 mom"] = top(score(t, u, "mom12_1"))
    M["low vol"] = top(-VOL.loc[t, u])
    win = ffA.iloc[max(0, i - 252):i + 1][u]
    a = ffA.loc[t, u]
    M["near 52w high"] = a >= 0.90 * win.max()
    s50, s200 = ffA.iloc[max(0, i - 50):i + 1][u].mean(), win.tail(200).mean()
    M["uptrend 50>200, px>200"] = (a > s200) & (s50 > s200)
    hi55 = ffA.iloc[max(0, i - 65):i + 1][u].rolling(55, min_periods=40).max()
    M["55-day breakout in last 10d"] = (ffA.iloc[max(0, i - 9):i + 1][u] >= hi55.iloc[-10:] * 0.999).any()
    return pd.DataFrame(M).fillna(False)

def backtest_vote(need, n=200, k=20, use=None, cost=COST, q=0.3, regime=None, fill_cash=True):
    mes = month_ends(); w_prev = pd.Series(dtype=float); out = []; counts = []
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t)
        if i + 1 >= len(DATES): break
        u = universe(t, n); M = methods(t, u, q)
        if use: M = M[use]
        votes = M.sum(axis=1); need_ = need if need > 0 else M.shape[1]
        ok = votes[votes >= need_]
        tie = score(t, ok.index, "riskadj") if len(ok) > 1 else pd.Series(0.0, index=ok.index)
        rank = (ok + tie.rank(pct=True).reindex(ok.index).fillna(0) * 0.5).sort_values(ascending=False)
        pick = rank.index[:k]; counts.append(len(ok))
        risk_on = True
        if regime == "sma200": risk_on = NIFTY.loc[t] > NIFTY.loc[:t].tail(200).mean()
        if not risk_on or len(pick) == 0: w = pd.Series(dtype=float)
        else: w = pd.Series((1.0 / k) if fill_cash else 1.0 / len(pick), index=pick)
        turn = w.subtract(w_prev, fill_value=0).abs().sum()
        span = DATES[i + 2: DATES.get_loc(tn) + 2]
        if len(w):
            rr = R.loc[span, w.index].fillna(0); growth = (1 + rr).cumprod()
            cash = 1 - w.sum()
            val = (growth * w).sum(axis=1) + cash
            pr = val / val.shift(1, fill_value=1.0) - 1
            w_end = growth.iloc[-1] * w; tot = w_end.sum() + cash; w_prev = w_end / tot
        else:
            pr = pd.Series(0.0, index=span); w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out), np.array(counts)

if __name__ == "__main__":
    rows = []; series = {}
    def rec(name, rc):
        r, cnt = rc; series[name] = r; a, b = split(r)
        rows.append(dict(rule=name, avg_names=cnt.mean(), min_names=cnt.min(), **{f"IS_{x}": v for x, v in a.items()}, **{f"OOS_{x}": v for x, v in b.items()})); print(name, flush=True)
    for need in (6, 5, 4, 3):
        rec(f"vote>={need} of 6, N200 K20", backtest_vote(need))
    rec("vote>=5 of 6, N300 K20", backtest_vote(5, n=300))
    rec("vote>=5 of 6, N500 K30", backtest_vote(5, n=500, k=30))
    rec("vote 6/6, N500 K30", backtest_vote(6, n=500, k=30))
    rec("vote>=4 of 6, N300 K20", backtest_vote(4, n=300))
    rec("vote>=5 of 6, N200 K20 +sma200", backtest_vote(5, regime="sma200"))
    rec("chart only 3/3, N200 K20", backtest_vote(3, use=["near 52w high", "uptrend 50>200, px>200", "55-day breakout in last 10d"]))
    T = pd.DataFrame(rows); T.to_pickle("vote1.pkl"); pd.to_pickle(series, "vote1_series.pkl")
    pd.set_option("display.width", 220); print(T.round(2).to_string(index=False))
