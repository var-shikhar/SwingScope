"""Round 8: hold count, turnover buffer, trend exits, skip-stretched entries. Breadth>50% filter throughout."""
import os, pandas as pd, numpy as np
from xs import DATES, split, R, month_ends, score, universe
from vote import methods
M5 = pd.read_pickle("mask500.pkl"); Cc = pd.read_pickle("a_c.pkl").reindex(DATES)
sma200 = Cc.rolling(200, min_periods=160).mean(); sma50 = Cc.rolling(50, min_periods=40).mean(); sma20 = Cc.rolling(20, min_periods=15).mean()
BREADTH = ((Cc > sma200) & M5).sum(axis=1) / M5.sum(axis=1).replace(0, np.nan)
ON = (BREADTH > 0.5).reindex(DATES).fillna(False)
mes = month_ends()
if os.path.exists("rank_full.pkl"): FULL = pd.read_pickle("rank_full.pkl")
else:
    FULL = {}
    for t in mes[:-1]:
        u = universe(t, 500); Mx = methods(t, u); v = Mx.sum(axis=1); ok = v[v >= 4]
        tie = score(t, ok.index, "riskadj")
        FULL[t] = list((ok + tie.rank(pct=True).reindex(ok.index).fillna(0) * 0.5).sort_values(ascending=False).index)
    pd.to_pickle(FULL, "rank_full.pkl")
EXT = Cc / sma20 - 1
low10 = Cc.rolling(10).min().shift(1)
EXITS = {"close<50d avg": Cc < sma50, "close<20d avg": Cc < sma20, "close<10d low": Cc < low10}

def bt(k=30, buf=None, exit_sig=None, stretch=None, cost=0.002, weekly_only=True):
    out = []; w_prev = pd.Series(dtype=float); held = []; trades = []
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        pick = []
        if ON.loc[t]:
            cand = FULL[t]
            if stretch is not None:
                e = EXT.loc[t, cand]; cand = [s for s in cand if not (e.get(s, 0) > stretch)]
            if buf:
                keep = [s for s in held if s in cand[:buf]]
                pick = keep + [s for s in cand if s not in keep][:max(0, k - len(keep))]
                pick = pick[:k]
            else: pick = cand[:k]
        held = pick
        w = pd.Series(1.0 / k, index=pick); turn = w.subtract(w_prev, fill_value=0).abs().sum(); pr = pd.Series(0.0, index=span)
        extra = pd.Series(0.0, index=span)
        if len(w):
            rr = R.loc[span, pick].fillna(0).copy(); exited = set()
            if exit_sig is not None:
                sig = exit_sig.reindex(index=span, columns=pick).fillna(False)
                for s in pick:
                    days = [d for d in span[:-2] if sig.at[d, s] and (d.weekday() == 4 or not weekly_only)]
                    if days:
                        cut = span.get_loc(days[0]) + 2   # decide at close, trade next close
                        rr.iloc[cut:, rr.columns.get_loc(s)] = 0; exited.add((s, cut))
            g = (1 + rr).cumprod(); val = (g * w).sum(axis=1) + (1 - w.sum())
            for s, cut in exited: extra.iloc[cut - 1] -= g[s].iloc[cut - 1] * w[s] / val.iloc[cut - 1] * cost  # sell cost
            pr = val / val.shift(1, fill_value=1.0) - 1 + extra
            w_end = g.iloc[-1] * w
            for s, _ in exited: w_end[s] = 0   # in cash now
            w_prev = w_end / val.iloc[-1]
            trades.append(len(set(pick) - set(out_prev)) if j and 'out_prev' in dir() else len(pick))
        else: w_prev = pd.Series(dtype=float)
        out_prev = list(w_prev[w_prev > 0].index)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out)

def row(name, r):
    a, b = split(r); y = (1 + r).groupby(r.index.year).prod() - 1
    return dict(rule=name, IS_ann=a["ann"], IS_dd=a["dd"], IS_sh=a["sh"], OOS_ann=b["ann"], OOS_dd=b["dd"], OOS_sh=b["sh"],
                worst_yr=y.min() * 100, y2026=y[2026] * 100)
if __name__ == "__main__":
    rows = []; ser = {}
    tests = [("base k30", dict())]
    tests += [(f"k{k}", dict(k=k)) for k in (15, 20, 40)]
    tests += [(f"k30 buffer top{b}", dict(buf=b)) for b in (45, 60, 90)]
    tests += [(f"k20 buffer top{b}", dict(k=20, buf=b)) for b in (40, 60)]
    tests += [(f"exit weekly {n}", dict(exit_sig=s)) for n, s in EXITS.items()]
    tests += [(f"exit daily {n}", dict(exit_sig=s, weekly_only=False)) for n, s in EXITS.items() if n != "close<20d avg"]
    tests += [(f"skip if >{int(x*100)}% above 20d avg", dict(stretch=x)) for x in (0.08, 0.12, 0.2)]
    for n, kw in tests:
        r = bt(**kw); ser[n] = r; rows.append(row(n, r)); print(n, flush=True)
    T = pd.DataFrame(rows); T.to_pickle("rot8.pkl"); pd.to_pickle(ser, "rot8_series.pkl"); pd.set_option("display.width", 260)
    print(T.round(1).to_string(index=False))
