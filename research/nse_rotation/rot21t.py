import pandas as pd, numpy as np
import swingw
from swingw import run, signals, c, h
from xs import DATES
from rot8 import mes
from rot21 import B, bt_timed
hi252 = (c > h.shift(1).rolling(252, min_periods=200).max()).to_numpy()
any_bo = signals("breakout combo", 0.5) | signals("20-day high", 0.5) | (hi252 & signals("20-day high", 0.5))
rb, _ = bt_timed(None); rot = rb.reindex(DATES).fillna(0)
ON = pd.Series(np.nan, index=DATES)
for t in mes[:-1]: ON.loc[DATES[DATES.get_loc(t) + 1]] = float(B.loc[t] > 0.5)
ON = ON.ffill().fillna(0).astype(bool); swingw.NIFTY_ON = ON.to_numpy()
r_sw, T = run(sig=any_bo, stop_mode="structure", skip_wide=True); ex = run.expo.reindex(DATES).fillna(0)
ov = r_sw + (1 - ex.shift(1).fillna(0)) * rot - ex.diff().abs().fillna(0) * 0.002
ov = ov[ov.index >= rb.index[0]]
def taxed(r):
    eq = 1e6; out = []; carry = 0; start = eq
    for y, g in r.groupby(r.index.year):
        e = eq * (1 + g).prod(); gain = e - eq + carry
        tax = 0.2 * gain if gain > 0 else 0; carry = min(gain, 0); e -= tax; out.append((y, (e / eq - 1) * 100)); eq = e
    yrs = len(r) / 248; return eq, ((eq / 1e6) ** (1 / yrs) - 1) * 100, out
for nm, r in [("base", rb), ("overlay top-1000 breakouts", ov)]:
    eq, cg, out = taxed(r); pre = (1 + r).prod()
    print(nm, f"before tax {pre:.1f}x, approx after tax {eq/1e6:.1f}x {cg:.1f}%/yr")
    print("  yearly before tax:", {y: round(((1 + g).prod() - 1) * 100, 1) for y, g in r.groupby(r.index.year)})
print("book trades", len(T), "win", (T.pnl_eq > 0).mean(), "avg R", T.R.mean(), "by period:", T.groupby(T["in"].dt.year < 2020).pnl_eq.sum().to_dict())
pd.to_pickle({"base": rb, "ov": ov, "T": T}, "rot21t.pkl")
