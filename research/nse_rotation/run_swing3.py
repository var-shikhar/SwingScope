import pandas as pd
from swing import run, summary
rows = []
def go(name, **kw):
    r, T = run(**kw); rows.append(summary(r, T, name)); print(name, flush=True)
for x in (0.02, 0.03, 0.04, 0.05):
    go(f"breakouts, {x:.0%} stop, 3ATR trail", kind="breakout combo", stop_pct=x)
go("breakouts, 2ATR stop kept within 2-5%", kind="breakout combo", stop_mode="atr_capped")
go("breakouts, stop under 10-day low, 2-5%", kind="breakout combo", stop_mode="structure")
go("breakouts, only if 10-day low within 5%", kind="breakout combo", stop_mode="structure", skip_wide=True)
go("tight base, only if 10-day low within 5%", kind="tight base breakout", stop_mode="structure", skip_wide=True)
go("20-day high, only if 10-day low within 5%", kind="20-day high", stop_mode="structure", skip_wide=True)
go("breakouts, 5% stop, 5% trailing", kind="breakout combo", stop_pct=0.05, trail_atr=None, trail_pct=0.05)
go("breakouts, 5% stop, target 3R", kind="breakout combo", stop_pct=0.05, target_r=3)
go("breakouts, 10-day low within 5%, 0.5% risk", kind="breakout combo", stop_mode="structure", skip_wide=True, risk=0.005)
go("breakouts, 10-day low within 5%, 2% risk, 10 pos", kind="breakout combo", stop_mode="structure", skip_wide=True, risk=0.02, maxpos=10, maxw=0.25)
T = pd.DataFrame(rows); T.to_pickle("swing3.pkl"); pd.set_option("display.width", 320)
print(T.round(2).to_string(index=False))
