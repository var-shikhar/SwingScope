"""Round 20: rebalance tranches. Each sleeve runs the same 30-stock rule on its own monthly date; the portfolio holds sleeves side by side."""
import pandas as pd, numpy as np, os
from xs import DATES, NIFTY
import rot11, pnl15
from rot8 import mes
OFFS = (0, 10)
cpf = "comps_offsets.pkl"
EXTRA = pd.read_pickle(cpf) if os.path.exists(cpf) else {}
DL = {}
for k in OFFS:
    ds = []
    for m in mes:
        i = DATES.get_loc(m) + k
        if i < len(DATES) - 2: ds.append(DATES[i])
    DL[k] = ds
    for t in ds:
        if t not in rot11.CP:
            if t not in EXTRA:
                EXTRA[t] = rot11.comps(t)
                if len(EXTRA) % 25 == 0: pd.to_pickle(EXTRA, cpf)
            rot11.CP[t] = EXTRA[t]
    print("offset", k, len(ds), flush=True)
pd.to_pickle(EXTRA, cpf)
RES = {}
for k in OFFS:
    ds = DL[k] + [DATES[-1]] if DL[k][-1] != DATES[-1] else DL[k]
    pnl15.mes = ds
    pnl15.RANK = {t: rot11.pick(t, {**rot11.BASE, "k": 400}) for t in ds[:-1]}
    for tax in (False, True):
        RES[(k, tax)] = pnl15.run(tax=tax); print("ran", k, tax, flush=True)
pd.to_pickle(RES, "rot20.pkl")
CAP = pnl15.CAP
def combo(ks, tax):
    idx = sorted(set().union(*[RES[(k, tax)]["eq"].index for k in ks]))
    eqs = [RES[(k, tax)]["eq"].reindex(idx).ffill().fillna(CAP) for k in ks]
    eq = sum(eqs) / len(ks); liq = np.mean([RES[(k, tax)]["liq"] for k in ks]); return eq, liq
def line(nm, eq, liq):
    eq = eq[eq.index >= "2011-07-01"]; yrs = len(eq) / 248
    def part(a, b):
        s = eq.loc[a:b]; p = eq[eq.index < a]; base = p.iloc[-1] if len(p) else CAP
        return ((s.iloc[-1] / base) ** (248 / len(s)) - 1) * 100
    yr = eq.groupby(eq.index.year).last(); prev = yr.shift(1); prev.iloc[0] = CAP; yy = (yr / prev - 1) * 100
    return dict(rule=nm, mult=liq / CAP, cagr=((liq / CAP) ** (1 / yrs) - 1) * 100, IS=part("2011-07-01", "2019-12-31"), OOS=part("2020-01-01", "2026-12-31"),
                dd=(eq / eq.cummax() - 1).min() * 100, worst_yr=yy.min(), y2018=yy.get(2018), y2022=yy.get(2022), y2026=yy.get(2026))
rows = []
for tax in (False, True):
    tg = "after tax" if tax else "before tax"
    for k in OFFS:
        rows.append(line(f"{tg}: one sleeve, day {k} after month-end", RES[(k, tax)]["eq"], RES[(k, tax)]["liq"]))
    for ks in ((0, 10),):
        eq, liq = combo(ks, tax); rows.append(line(f"{tg}: {len(ks)} sleeves {ks}", eq, liq))
T = pd.DataFrame(rows); pd.set_option("display.width", 300); print(T.round(1).to_string(index=False)); T.to_pickle("rot20_table.pkl")
