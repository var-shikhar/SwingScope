"""Round 10: stress-test the gold sleeve."""
import pandas as pd, numpy as np
from xs import DATES, split, R, NIFTY
from rot8 import ON, mes, FULL, row
from rot9 import GR, GON, gold, weights
def bt(gfrac=1.0, cash_yield=0.0, need_trend=False, cost=0.002, k=30):
    out = []; w_prev = pd.Series(dtype=float)
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        w = weights(t, k, "equal") if ON.loc[t] else pd.Series(dtype=float)
        spare = 1 - w.sum(); ww = w.copy()
        if spare > 0.5 and gfrac > 0 and (GON.loc[t] or not need_trend):
            ww["__G__"] = spare * gfrac; spare -= spare * gfrac
        turn = ww.subtract(w_prev, fill_value=0).abs().sum()
        RR = R.loc[span, [c for c in ww.index if c != "__G__"]].fillna(0)
        if "__G__" in ww: RR["__G__"] = GR.loc[span]
        g = (1 + RR).cumprod(); cg = (1 + cash_yield / 248) ** np.arange(1, len(span) + 1)
        val = (g * ww).sum(axis=1) + spare * cg; pr = val / val.shift(1, fill_value=1.0) - 1
        w_prev = (g.iloc[-1] * ww) / val.iloc[-1] if len(ww) else pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out)
base = bt(gfrac=0); gold_all = bt(gfrac=1.0)
rows = [row("cash (base)", base), row("cash at 6%", bt(gfrac=0, cash_yield=0.06)), row("100% gold", gold_all),
        row("50% gold, 50% cash", bt(gfrac=0.5)), row("50% gold, 50% cash at 6%", bt(gfrac=0.5, cash_yield=0.06)),
        row("33% gold, rest cash at 6%", bt(gfrac=1/3, cash_yield=0.06))]
# static blend: rotation (cash 0%) 75% + gold 25% always, rebalanced daily (approximation)
gr = GR.reindex(base.index).fillna(0)
rows.append(row("static 75% rotation + 25% gold", 0.75 * base + 0.25 * gr))
pd.set_option("display.width", 260); print(pd.DataFrame(rows).round(1).to_string(index=False))
# conditional gold returns: risk-off vs risk-on days
st = {}
for j in range(len(mes) - 1):
    t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t)
    for d in DATES[i + 2:DATES.get_loc(tn) + 2]: st[d] = bool(ON.loc[t])
on = pd.Series(st).astype(bool)
g = GR.loc["2011-07":]; g = g.loc[g.index.isin(on.index)]; o = on.loc[g.index].astype(bool)
ann = lambda x: ((1 + x).prod() ** (248 / max(len(x), 1)) - 1) * 100
print("\ngold a year on risk-off days %.1f%%, risk-on days %.1f%%" % (ann(g[~o]), ann(g[o])))
for a, b in [("2011", "2015"), ("2016", "2019"), ("2020", "2022"), ("2023", "2026")]:
    gg = g.loc[a:b]; oo = o.loc[gg.index].astype(bool); print(f"  {a}-{b}: risk-off {ann(gg[~oo]):.1f}%  risk-on {ann(gg[oo]):.1f}%  off-share {(~oo).mean():.2f}")
# Nifty vs gold before the stock data: 2007-2011, Nifty<200d
n = NIFTY.loc["2007-06":"2011-06"]; gg = gold.reindex(n.index).pct_change().fillna(0)
nr = n.pct_change().fillna(0); off = (n < n.rolling(200, min_periods=120).mean()).shift(1).fillna(False).astype(bool)
print("2007-11 (Nifty<200d as switch): gold on off-days %.1f%%, on-days %.1f%%; Nifty on off-days %.1f%%" % (ann(gg[off]), ann(gg[~off]), ann(nr[off])))
# year-by-year and leave-one-year-out
y = pd.DataFrame({"cash": (1 + base).groupby(base.index.year).prod() - 1, "gold": (1 + gold_all).groupby(gold_all.index.year).prod() - 1}) * 100
y["gain"] = y.gold - y.cash; print("\n", y.round(1).T.to_string())
for drop in [(2025,), (2020, 2025), (2019, 2020, 2025)]:
    m = ~base.index.year.isin(drop); a1, b1 = split(base[m]); a2, b2 = split(gold_all[m])
    print(f"drop {drop}: cash {a1['ann']:.1f}/{b1['ann']:.1f}  gold {a2['ann']:.1f}/{b2['ann']:.1f}")
