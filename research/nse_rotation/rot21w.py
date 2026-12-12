"""Wider breakout universe (top 1000) breakout book, overlay on the rotation while risk-on."""
import pandas as pd, numpy as np, os
if not os.path.exists("mask1000.pkl"):
    from patlib import build_mask; build_mask(1000).to_pickle("mask1000.pkl")
src = open("swing.py").read().replace("mask500.pkl", "mask1000.pkl")
open("swingw.py", "w").write(src)
import swingw
from swingw import run, signals, c, h
from xs import DATES, stats
from rot8 import mes, row
from rot21 import B, bt_timed
hi252 = (c > h.shift(1).rolling(252, min_periods=200).max()).to_numpy()
any_bo = signals("breakout combo", 0.5) | signals("20-day high", 0.5) | (hi252 & signals("20-day high", 0.5))
rb, _ = bt_timed(None); rot = rb.reindex(DATES).fillna(0)
ON = pd.Series(np.nan, index=DATES)
for t in mes[:-1]: ON.loc[DATES[DATES.get_loc(t) + 1]] = float(B.loc[t] > 0.5)
ON = ON.ffill().fillna(0).astype(bool)
rows = []
for nm, mask, kw in [("C: top-1000 breakout book, rest in rotation (risk-on only)", ON.to_numpy(), {}),
                     ("C: top-1000 breakout book, 0.5% risk, risk-on only", ON.to_numpy(), dict(risk=0.005)),
                     ("C: top-1000 breakout book alone (Nifty>200d)", None, {})]:
    if mask is not None: swingw.NIFTY_ON = mask
    r_sw, T = run(sig=any_bo, stop_mode="structure", skip_wide=True, **kw); ex = run.expo.reindex(DATES).fillna(0)
    ex_l = ex.shift(1).fillna(0)
    ov = (r_sw + (1 - ex_l) * rot - ex.diff().abs().fillna(0) * 0.002) if mask is not None else r_sw
    ov = ov[ov.index >= rb.index[0]]; d = row(nm, ov); a = stats(ov[ov.index >= "2014-01-01"])
    d.update(a14=a["ann"], dd14=a["dd"], in_use=ex.mean() * 100, trades_yr=len(T) / 15.4, win=(T.pnl_eq > 0).mean() * 100); rows.append(d); print(nm, flush=True)
pd.set_option("display.width", 300); T = pd.DataFrame(rows); print(T.round(1).to_string(index=False)); T.to_pickle("rot21w.pkl")
