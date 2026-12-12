"""Run every rule/parameter set on two samples and print a table.
usage: python run_grid.py BARS.csv [cost]"""
import sys
from functools import partial

import pandas as pd

import culab as L
import rules as R

path = sys.argv[1]
cost = float(sys.argv[2]) if len(sys.argv) > 2 else L.COST
d = L.add_features(L.load(path))
samples = {
    "thin Sep8-Oct30": d[(d.ts >= "2026-09-08") & (d.ts < "2026-10-31")],
    "liquid Nov2-24": d[d.ts >= "2026-11-02"],
}
grid = []
for st in ("09:00", "13:30", "18:30", "19:00"):
    for m in (15, 30, 60):
        for stop in (None, 1.5, 3.0):
            grid.append((f"ORB {st} {m}m stop{stop}", partial(R.orb, start=st, minutes=m), stop, None, 1))
for frm, to in (("09:00", "13:30"), ("09:00", "18:00"), ("13:30", "18:30"), ("09:00", "19:00")):
    grid.append((f"MOM {frm}->{to} then hold", partial(R.window_momentum, frm=frm, to=to), None, None, 1))
for stop, tgt, mx in ((1.5, 2, 3), (1.5, None, 1), (3, 2, 2)):
    grid.append((f"VWAP pullback s{stop} t{tgt} x{mx}", R.vwap_pullback, stop, tgt, mx))
for k in (3, 5):
    for fade in (False, True):
        grid.append((f"VOL k{k} {'fade' if fade else 'follow'} s1.5 t2", partial(R.volume_breakout, k=k, fade=fade), 1.5, 2, 3))
for z in (2.0, 2.5, 3.0):
    grid.append((f"VWAP revert z{z} s2 t1", partial(R.vwap_reversion, z=z), 2.0, 1, 3))

for st in ("09:00", "19:00"):
    for sp in (0.005, 0.01):
        grid.append((f"ORB {st} 30m stop{sp:.1%}", partial(R.orb, start=st, minutes=30), ("pct", sp), None, 1))
for sp in (0.005, 0.01):
    grid.append((f"MOM 09:00->19:00 stop{sp:.1%}", partial(R.window_momentum, frm="09:00", to="19:00"), ("pct", sp), None, 1))
    grid.append((f"VOL k3 follow stop{sp:.1%} t2", partial(R.volume_breakout, k=3), ("pct", sp), 2, 3))

rows = []
for name, fn, stop, tgt, mx in grid:
    row = {"rule": name}
    for sname, s in samples.items():
        tr = []
        for _, day in s.groupby("date", sort=True):
            if len(day) < 300:
                continue
            day = day.reset_index(drop=True)
            if isinstance(stop, tuple):
                tr += L.simulate(day, fn(day), None, tgt, max_trades=mx, stop_pct=stop[1])
            else:
                tr += L.simulate(day, fn(day), stop, tgt, max_trades=mx)
        st_ = L.stats(tr, cost)
        row[f"{sname} n"] = st_.get("n", 0)
        row[f"{sname} avg%"] = round(st_.get("avg%", float("nan")), 3)
        row[f"{sname} tot%"] = round(st_.get("tot%", float("nan")), 2)
        row[f"{sname} t"] = round(st_.get("t", float("nan")), 2)
    rows.append(row)
out = pd.DataFrame(rows)
pd.set_option("display.width", 250, "display.max_rows", 200)
print(out.to_string(index=False))
