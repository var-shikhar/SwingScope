"""Combine the consensus rotation with tight-stop breakout trades."""
import pandas as pd, numpy as np
import swing
from swing import run, signals
from xs import split
rot = pd.read_pickle("base_series.pkl"); rot = rot if isinstance(rot, pd.Series) else rot.iloc[:, 0]
any_bo = signals("breakout combo", 0.5) | signals("20-day high", 0.5)
books = {
  "breakouts, 1% risk": dict(sig=any_bo, stop_mode="structure", skip_wide=True),
  "breakouts, 2% risk, 25% cap": dict(sig=any_bo, stop_mode="structure", skip_wide=True, risk=0.02, maxw=0.25),
}
rows = []
def rec(name, r, extra=None):
    r = r.reindex(rot.index).fillna(0); a, b = split(r)
    rows.append(dict(rule=name, IS_ann=a["ann"], IS_dd=a["dd"], IS_sh=a["sh"], OOS_ann=b["ann"], OOS_dd=b["dd"], OOS_sh=b["sh"], **(extra or {})))
rec("rotation alone", rot)
for bn, kw in books.items():
    r_sw, T = run(**kw); ex = run.expo.reindex(rot.index).fillna(0); r_sw = r_sw.reindex(rot.index).fillna(0)
    rec(f"{bn} alone", r_sw, dict(avg_in_use=ex.mean() * 100))
    for x in (0.5, 0.7):
        rec(f"{x:.0%} rotation / {1-x:.0%} {bn}", x * rot + (1 - x) * r_sw)
    # overlay: breakout book sized on total capital; unused money sits in the rotation.
    # extra 0.2% cost when money moves between the two books
    ex_l = ex.shift(1).fillna(0)
    ov = r_sw + (1 - ex_l) * rot - ex.diff().abs().fillna(0) * 0.002
    rec(f"overlay: {bn}, rest in rotation", ov, dict(avg_in_use=ex.mean() * 100))
    print(bn, flush=True)
T = pd.DataFrame(rows); T.to_pickle("split.pkl"); pd.set_option("display.width", 250)
print(T.round(2).to_string(index=False))
# yearly for the best overlay
