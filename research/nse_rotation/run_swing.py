import pandas as pd, sys
from swing import run, summary
rows = []
def go(name, **kw):
    r, T = run(**kw); rows.append(summary(r, T, name)); print(name, flush=True); return r, T
go("combo breakout, 2ATR stop, 3ATR trail", kind="breakout combo")
go("tight base only", kind="tight base breakout")
go("52w high only", kind="52-week high breakout")
go("20-day high", kind="20-day high")
go("RSI2 pullback, 10-day time stop", kind="rsi2 pullback", trail_atr=None, max_days=10)
go("combo, target 3R", kind="breakout combo", target_r=3)
go("combo, 1% price stop", kind="breakout combo", stop_pct=0.01, trail_atr=None, target_r=3)
go("combo, 10 positions", kind="breakout combo", maxpos=10)
go("combo, 2% risk", kind="breakout combo", risk=0.02)
go("combo, no Nifty filter", kind="breakout combo", regime=False)
T = pd.DataFrame(rows); T.to_pickle("swing1.pkl"); pd.set_option("display.width", 300)
print(T.round(2).to_string(index=False))
