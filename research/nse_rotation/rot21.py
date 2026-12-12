"""Round 21: breakouts on top of the rotation. Before tax first."""
import pandas as pd, numpy as np, os, sys
from xs import DATES, R, stats, split
from rot8 import mes, BREADTH, row
import rot11
ffA = rot11.ffA if hasattr(rot11, "ffA") else __import__("xs").ffA
B = BREADTH.reindex(DATES)
def base_month(t): return rot11.pick(t, rot11.BASE) if B.loc[t] > 0.5 else []
# ---------- B: breakout timing for new rotation entries
def bt_timed(n=None, cost=0.002, mode="high"):
    if n: HI = ffA.rolling(n, min_periods=int(n * .8)).max().shift(1); LO = ffA.rolling(n, min_periods=int(n * .8)).min().shift(1)
    out = []; held = set(); w_prev = pd.Series(dtype=float); fills = []
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); i_end = DATES.get_loc(tn); span = DATES[i + 2:i_end + 2]
        pk = base_month(t); pr = pd.Series(0.0, index=span)
        if not pk: out.append(pr - 0); w_prev = pd.Series(dtype=float); held = set(); 
        if not pk:
            pr.iloc[0] -= w_prev.abs().sum() * cost if len(w_prev) else 0; continue
        RR = R.loc[span, pk].fillna(0).copy(); entered = set()
        for nm in pk:
            if nm in held or not n: entered.add(nm); continue
            closes = DATES[i + 1:i_end + 1]
            trig = (ffA.loc[closes, nm] > HI.loc[closes, nm]) if mode == "high" else (ffA.loc[closes, nm] < LO.loc[closes, nm] * 1.0)
            fd = trig[trig].index
            if len(fd) == 0: RR[nm] = 0.0; continue
            k = DATES.get_loc(fd[0]); RR.loc[DATES[i + 2:k + 1], nm] = 0.0; entered.add(nm)
        fills.append(len([x for x in pk if x not in held and x in entered]) / max(len([x for x in pk if x not in held]), 1))
        w = pd.Series(1 / 30, index=pk); turn = w.subtract(w_prev, fill_value=0).abs().sum()
        g = (1 + RR).cumprod(); val = (g * w).sum(axis=1) + (1 - w.sum()); r = val / val.shift(1, fill_value=1.0) - 1
        r.iloc[0] -= turn * cost; out.append(r)
        held = entered; wp = g.iloc[-1] * w / val.iloc[-1]; w_prev = wp[[x for x in wp.index if x in entered]]
    res = pd.concat(out); res = res[~res.index.duplicated()]
    return res, np.mean(fills) if fills else 1
if __name__ == "__main__":
    rows = []
    def rec(nm, r, extra=None):
        d = row(nm, r); a = stats(r[r.index >= "2014-01-01"]); d.update(a14=a["ann"], dd14=a["dd"], **(extra or {})); rows.append(d); print(nm, flush=True)
    rb, _ = bt_timed(None); rec("base rotation (cash when off)", rb)
    for n in (5, 10, 20):
        r, f = bt_timed(n); rec(f"B: new picks wait for a close above the {n}-day high", r, dict(filled=f * 100))
    r, f = bt_timed(5, mode="low"); rec("B: new picks wait for a dip below the 5-day low", r, dict(filled=f * 100))
    pd.DataFrame(rows).to_pickle("rot21b.pkl")
    # ---------- A and C: breakout book overlays
    import swing
    from swing import run, signals
    any_bo = signals("breakout combo", 0.5) | signals("20-day high", 0.5)
    rot = rb.reindex(DATES).fillna(0)
    ON = pd.Series(np.nan, index=DATES)
    for t in mes[:-1]: ON.loc[DATES[DATES.get_loc(t) + 1]] = float(B.loc[t] > 0.5)
    ON = ON.ffill().fillna(0).astype(bool)
    def overlay(nm, regime_mask):
        old = swing.NIFTY_ON; swing.NIFTY_ON = regime_mask
        r_sw, T = run(sig=any_bo, stop_mode="structure", skip_wide=True); ex = run.expo.reindex(DATES).fillna(0)
        swing.NIFTY_ON = old; ex_l = ex.shift(1).fillna(0)
        ov = r_sw + (1 - ex_l) * rot - ex.diff().abs().fillna(0) * 0.002
        ov = ov[ov.index >= rb.index[0]]
        rec(nm, ov, dict(book_in_use=ex.mean() * 100, book_trades_yr=len(T) / 15.4, book_win=(T.pnl_eq > 0).mean() * 100))
        return ov, T
    overlay("A: breakout book (Nifty>200d), rest in rotation [round 4]", swing.NIFTY_ON)
    overlay("A: breakout book only while rotation is risk-off", (~ON).to_numpy())
    overlay("A: breakout book only while rotation is risk-on", ON.to_numpy())
    T = pd.DataFrame(rows); pd.set_option("display.width", 300); print(T.round(1).to_string(index=False)); T.to_pickle("rot21.pkl")
