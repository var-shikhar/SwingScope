"""Round 9: vote-weighted sizing, gold/cash-yield in risk-off months, quarterly rotation. Breadth>50% filter."""
import os, pandas as pd, numpy as np
from xs import DATES, split, R, score, universe
from vote import methods
from rot8 import ON, mes, FULL, row
D = "/home/claude/bennythadikaran/eod2_data/daily/"
gold = pd.read_csv(D + "goldbees.csv", parse_dates=["Date"], index_col="Date").Close.reindex(DATES).ffill()
GR = gold.pct_change().fillna(0); GON = gold > gold.rolling(200).mean()
gilt = pd.read_csv(D + "ltgiltbees.csv", parse_dates=["Date"], index_col="Date").Close.reindex(DATES).ffill()
BR = gilt.pct_change().fillna(0)
CASH_D = 0.06 / 248
if os.path.exists("votes_full.pkl"): VOTES = pd.read_pickle("votes_full.pkl")
else:
    VOTES = {}
    for t in mes[:-1]:
        u = universe(t, 500); v = methods(t, u).sum(axis=1); VOTES[t] = v[v >= 4]
    pd.to_pickle(VOTES, "votes_full.pkl")

def weights(t, k, scheme):
    pick = FULL[t][:k]
    if scheme == "equal": w = pd.Series(1.0, index=pick)
    else:
        v = VOTES[t].reindex(pick).fillna(4)
        w = {"votes-3": v - 3, "6 votes x1.5": np.where(v >= 6, 1.5, 1.0), "6 votes x2": np.where(v >= 6, 2.0, 1.0),
             "votes^2": v ** 2}[scheme]
        w = pd.Series(np.asarray(w, float), index=pick)
    w = w / w.sum() * min(1.0, len(pick) / k)          # fewer than k picks leaves cash, as in the base
    return w.clip(upper=2.5 / k) if scheme != "equal" else w   # cap any one stock at 2.5x the equal slot

def bt(k=30, scheme="equal", off="cash", every=1, check_monthly=True, cash_yield=0.0, cost=0.002):
    out = []; w_prev = pd.Series(dtype=float); last_pick = None
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        rebal = (t.month % every == 0) if every > 1 else True
        on = ON.loc[t]
        if rebal or last_pick is None: last_pick = weights(t, k, scheme) if on else None; base_on = on
        w = last_pick if (on if check_monthly else base_on) and last_pick is not None else pd.Series(dtype=float)
        if not rebal and len(w) and len(w_prev):    # keep drifted weights between rebalances
            w = w_prev.reindex(w.index).fillna(0) if set(w.index) <= set(w_prev.index) else w
        sleeve = None; spare = 1 - w.sum()
        if off == "gold" and spare > 0.5 and GON.loc[t]: sleeve = GR
        if off == "gold always" and spare > 0.5: sleeve = GR
        if off == "gilt" and spare > 0.5 and t >= pd.Timestamp("2016-08-01"): sleeve = BR
        ww = w.copy()
        if sleeve is not None: ww["__SLEEVE__"] = spare; spare = 0
        turn = ww.subtract(w_prev, fill_value=0).abs().sum()
        RR = R.loc[span, [c for c in ww.index if c != "__SLEEVE__"]].fillna(0)
        if sleeve is not None: RR["__SLEEVE__"] = sleeve.loc[span]
        g = (1 + RR).cumprod(); cashg = (1 + cash_yield / 248) ** np.arange(1, len(span) + 1)
        val = (g * ww).sum(axis=1) + spare * cashg
        pr = val / val.shift(1, fill_value=1.0) - 1
        w_prev = (g.iloc[-1] * ww) / val.iloc[-1] if len(ww) else pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out)

if __name__ == "__main__":
    tests = [("base (cash earns 0%)", dict()), ("base, cash earns 6%", dict(cash_yield=0.06))]
    tests += [(f"size {s}", dict(scheme=s)) for s in ("votes-3", "6 votes x1.5", "6 votes x2", "votes^2")]
    tests += [("risk-off: gold if gold>200d", dict(off="gold")), ("risk-off: always gold", dict(off="gold always")),
              ("risk-off: long gilt ETF", dict(off="gilt")), ("risk-off: gold if trending, cash 6%", dict(off="gold", cash_yield=0.06))]
    tests += [("quarterly picks, monthly cash check", dict(every=3)), ("quarterly everything", dict(every=3, check_monthly=False)),
              ("2-monthly picks", dict(every=2))]
    rows = []; ser = {}
    for n, kw in tests:
        r = bt(**kw); ser[n] = r; rows.append(row(n, r)); print(n, flush=True)
    T = pd.DataFrame(rows); T.to_pickle("rot9.pkl"); pd.to_pickle(ser, "rot9_series.pkl"); pd.set_option("display.width", 260)
    print(T.round(1).to_string(index=False))
