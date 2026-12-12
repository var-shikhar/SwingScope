import pandas as pd, numpy as np
import swing
from swing import run, summary, COLS, DATES, signals
from xs import split, stats
hold = pd.read_pickle("base_holdings.pkl")
# membership in the consensus top-30 list, valid from the day after each month-end decision
mem = pd.DataFrame(False, index=DATES, columns=COLS); ts = list(hold)
for k, t in enumerate(ts):
    i0 = DATES.get_loc(t) + 1; i1 = DATES.get_loc(ts[k + 1]) + 1 if k + 1 < len(ts) else len(DATES)
    cols = [x for x in hold[t] if x in mem.columns]; mem.iloc[i0:i1, mem.columns.get_indexer(cols)] = True
MEM = mem.to_numpy()
rows = []
for name, kind in (("combo breakout in consensus list", "breakout combo"), ("20-day high in consensus list", "20-day high"),
                   ("RSI2 pullback in consensus list", "rsi2 pullback")):
    sig = signals(kind, mom_q=0) & MEM
    kw = dict(trail_atr=None, max_days=10) if "RSI2" in name else {}
    r, T = run(kind, sig=sig, **kw); rows.append(summary(r, T, name)); print(name, flush=True)
pd.set_option("display.width", 300); print(pd.DataFrame(rows).round(2).to_string(index=False))
# leverage on the consensus rotation: borrow at 12%/yr on the extra exposure
base = pd.read_pickle("base_series.pkl")
base = base if isinstance(base, pd.Series) else base.iloc[:, 0]
for lev in (1.0, 1.5, 2.0):
    r = lev * base - (lev - 1) * 0.12 / 248
    a, b = split(r); print(f"rotation x{lev}: IS ann {a['ann']:.1f} dd {a['dd']:.1f} | OOS ann {b['ann']:.1f} dd {b['dd']:.1f} sh {b['sh']:.2f}")
