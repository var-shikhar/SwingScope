import pandas as pd, numpy as np
import swing
from swing import run, summary, signals
rows = []
def go(name, **kw):
    r, T = run(**kw); s = summary(r, T, name); rows.append(s); print(name, flush=True); return r, T
any_bo = signals("breakout combo", 0.5) | signals("20-day high", 0.5)
go("any breakout, mom top 50%, low within 5%, 1% risk", sig=any_bo, stop_mode="structure", skip_wide=True)
go("same, 2% risk, 25% max per stock", sig=any_bo, stop_mode="structure", skip_wide=True, risk=0.02, maxw=0.25)
all_bo = signals("breakout combo", 0.0) | signals("20-day high", 0.0)
go("any breakout, any momentum, low within 5%, 1% risk", sig=all_bo, stop_mode="structure", skip_wide=True)
go("any breakout, mom top 50%, low within 5%, 1% risk, 20 pos", sig=any_bo, stop_mode="structure", skip_wide=True, maxpos=20, maxw=0.15)
pd.set_option("display.width", 320); print(pd.DataFrame(rows).round(2).to_string(index=False))
