"""After-tax P&L with tax lots, plus round 18 tax-cutting refinements of the rotation."""
import pandas as pd, numpy as np, itertools, sys
from xs import DATES, R, NIFTY
from rot8 import mes, BREADTH
import rot11
D = "/home/claude/bennythadikaran/eod2_data/daily/"
gold = pd.read_csv(D + "goldbees.csv", parse_dates=["Date"], index_col="Date").Close.reindex(DATES).ffill().bfill()
GX = gold / gold.iloc[0]
B = BREADTH.reindex(DATES); nf = (NIFTY > NIFTY.rolling(200).mean()).astype(float)
SW = {f"b{int(x*100)}": (B > x).astype(float) for x in (0.4, 0.45, 0.5, 0.55, 0.6)}
SW["nifty"] = nf; SW["graded"] = ((B - 0.4) / 0.2).clip(0, 1); SW["half"] = 0.5 * nf + 0.5 * (B > 0.5).astype(float)
SEL = list(itertools.product((0.2, 0.3, 0.4), (300, 500, 750)))
PX = (1 + R.fillna(0)).cumprod()
RANK = {t: rot11.pick(t, {**rot11.BASE, "k": 400}) for t in mes[:-1]}
BL = {}
for t in mes[:-1]:
    ex = np.mean([float(SW[s].fillna(0).loc[t]) for s in SW]); w = pd.Series(dtype=float)
    for q, n in SEL:
        w = w.add(pd.Series(1.0, index=rot11.pick(t, {**rot11.BASE, "q": q, "n": n})), fill_value=0)
    BL[t] = (ex, list(w.sort_values(ascending=False, kind="stable").index))
def plan(kind, t, held, k, keep):
    """returns (invested fraction, list of names to hold)"""
    if kind == "rule":
        ex = 1.0 if B.loc[t] > 0.5 else 0.0; ranked = RANK[t]
    else:
        ex, ranked = BL[t]
    if ex <= 0: return 0.0, []
    keepset = [n for n in held if n in ranked[:keep]]
    names = keepset + [n for n in ranked if n not in keepset][:max(k - len(keepset), 0)]
    return ex, names[:k] if len(keepset) <= k else keepset
CAP = 1_000_000
def tax_due(st, lt, carry_st, carry_lt):
    # Indian listed equity: STCG 20%, LTCG 12.5% above Rs 1.25 lakh; losses carried forward
    st += carry_st; lt += carry_lt; carry_st = carry_lt = 0.0
    if st < 0: lt += st; st = 0.0
    if lt < 0:
        carry_lt = lt; lt = 0.0
    t = 0.2 * st + 0.125 * max(lt - 125000, 0)
    return t, carry_st, carry_lt
def run(kind="rule", k=30, keep=None, cost=0.002, tax=True, trim=True, gold_half=True, cash_y=0.06):
    keep = keep or k
    lots = {}  # name -> list of [shares, basis, date]
    glots = []; cash = float(CAP); daily = []; yr = None
    realised = {"st": 0.0, "lt": 0.0, "nonq": 0.0}; carry = [0.0, 0.0]; taxes = {}; trades = []
    def sell(nm, sh, d, px):
        nonlocal cash
        got = 0.0; L = lots[nm] if nm != "__G__" else glots
        while sh > 1e-12 and L:
            lot = L[0]; take = min(sh, lot[0]); frac = take / lot[0]; proceeds = take * px; basis = lot[1] * frac
            g = proceeds - basis; held_days = (d - lot[2]).days
            if nm == "__G__": realised["nonq"] += g * (0.3 / 0.2 if held_days <= 365 else 0.125 / 0.2) if g > 0 else g
            else: realised["st" if held_days <= 365 else "lt"] += g
            lot[0] -= take; lot[1] -= basis; sh -= take; got += proceeds
            if lot[0] <= 1e-12: L.pop(0)
        c = got * cost; cash += got - c
        return got
    def buy(nm, amt, d, px):
        nonlocal cash
        if amt <= 0: return
        c = amt * cost; cash -= amt + c; (glots if nm == "__G__" else lots.setdefault(nm, [])).append([amt / px, amt, d])
    open_tr = {}
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); d = DATES[i + 1]; span = DATES[i + 2:DATES.get_loc(tn) + 2]
        if not len(span): continue
        if tax and yr is not None and d.year != yr:
            # pay last year's tax; liquid fund interest and gold taxed at slab 30% (gold long-term at 12.5%), via 'nonq' scaled to 20%
            tq, carry[0], carry[1] = tax_due(realised["st"], realised["lt"], carry[0], carry[1])
            tn_ = 0.2 * max(realised["nonq"], 0); tx = tq + tn_; cash -= tx; taxes[yr] = tx; realised.update(st=0.0, lt=0.0, nonq=0.0)
        yr = d.year
        px = PX.loc[d]; held = {nm: sum(l[0] for l in L) for nm, L in lots.items() if L and sum(l[0] for l in L) > 1e-9}
        V = sum(sh * px[nm] for nm, sh in held.items()) + sum(l[0] for l in glots) * GX.loc[d] + cash
        ex, names = plan(kind, t, list(held), k, keep)
        tgt = pd.Series(ex * V / k, index=names) if names else pd.Series(dtype=float)
        # sells first
        for nm, sh in held.items():
            cur = sh * px[nm]; new = tgt.get(nm, 0.0)
            if new == 0:
                got = sell(nm, sh, d, px[nm]); lots[nm] = []; o = open_tr.pop(nm, None)
                if o: o["sold"] += got; o["exit"] = d; trades.append(o)
            elif trim and cur > new * 1.0001:
                got = sell(nm, (cur - new) / px[nm], d, px[nm]); open_tr.setdefault(nm, dict(name=nm, entry=d, bought=0.0, sold=0.0, cap=V))["sold"] += got
        spare = V - (tgt.sum() if trim else sum(max(tgt.get(nm, 0), held.get(nm, 0) * px[nm]) for nm in tgt.index))
        gt = spare * 0.5 if gold_half else 0.0; gcur = sum(l[0] for l in glots) * GX.loc[d]
        if gcur > gt + 1: sell("__G__", (gcur - gt) / GX.loc[d], d, GX.loc[d])
        for nm in tgt.index:
            cur = held.get(nm, 0) * px[nm]; new = tgt[nm]
            if nm not in held or not lots.get(nm):
                open_tr[nm] = dict(name=nm, entry=d, bought=0.0, sold=0.0, cap=V)
            if new > cur * 1.0001 and (trim or nm not in held):
                amt = new - cur if trim else min(new, max(cash - gt, 0)); buy(nm, amt, d, px[nm]); open_tr[nm]["bought"] += amt
        if gcur < gt - 1: buy("__G__", min(gt - gcur, max(cash, 0)), d, GX.loc[d])
        # interest on cash for the month, taxed at 30% (scaled into nonq)
        cg = (1 + cash_y / 248) ** np.arange(1, len(span) + 1)
        held2 = {nm: sum(l[0] for l in L) for nm, L in lots.items() if L}; gsh = sum(l[0] for l in glots)
        sv = (PX.loc[span, list(held2)] * pd.Series(held2)).sum(axis=1) if held2 else pd.Series(0.0, index=span)
        val = sv + gsh * GX.loc[span] + cash * cg; daily.append(val)
        interest = cash * (cg[-1] - 1); realised["nonq"] += interest * 1.5 if interest > 0 else interest; cash += interest
    eq = pd.concat(daily); eq = eq[~eq.index.duplicated()]
    # liquidation value after tax at the end
    dlast = eq.index[-1]; pl = PX.loc[dlast]; st = lt = 0.0
    for nm, L in lots.items():
        for sh, basis, dd in L:
            g = sh * pl[nm] - basis; st += g if (dlast - dd).days <= 365 else 0; lt += g if (dlast - dd).days > 365 else 0
    tq, *_ = tax_due(st + realised["st"], lt + realised["lt"], carry[0], carry[1]) if tax else (0,)
    liq = eq.iloc[-1] - (tq + 0.2 * max(realised["nonq"], 0) if tax else 0) - (eq.iloc[-1] - cash) * cost
    T = pd.DataFrame(trades); T["pnl"] = T.sold - T.bought; T["ret"] = T.pnl / T.bought * 100
    return dict(eq=eq, liq=liq, taxes=pd.Series(taxes), trades=T)
def summ(nm, r):
    eq = r["eq"]; yrs = len(eq) / 248; cagr = (r["liq"] / CAP) ** (1 / yrs) - 1
    def part(a, b):
        s = eq.loc[a:b]; p = eq[eq.index < a]; base = p.iloc[-1] if len(p) else CAP
        return ((s.iloc[-1] / base) ** (248 / len(s)) - 1) * 100
    T = r["trades"]; w = T[T.pnl > 0]; l = T[T.pnl <= 0]
    return dict(rule=nm, end_cr=r["liq"] / 1e7, mult=r["liq"] / CAP, cagr=cagr * 100, IS=part("2011-07-01", "2019-12-31"), OOS=part("2020-01-01", "2026-12-31"),
                dd=(eq / eq.cummax() - 1).min() * 100, tax_lakh=r["taxes"].sum() / 1e5, trades_yr=len(T) / yrs, win=len(w) / len(T) * 100,
                avg_win=w.ret.mean(), avg_loss=l.ret.mean(), hold_days=(T.exit - T.entry).dt.days.median())
if __name__ == "__main__":
    tests = [("rule, before tax, 0.2% cost", dict(tax=False)), ("rule, after tax, 0.2%", dict()), ("rule, after tax, 0.3%", dict(cost=0.003)),
             ("blend40, before tax, 0.2%", dict(kind="blend", k=40, tax=False)), ("blend40, after tax, 0.2%", dict(kind="blend", k=40)),
             ("blend40, after tax, 0.3%", dict(kind="blend", k=40, cost=0.003)),
             ("R18 rule, no trimming of winners", dict(trim=False)), ("R18 rule, keep while in top 45", dict(keep=45)),
             ("R18 rule, keep while in top 60", dict(keep=60)), ("R18 rule, keep top 60, no trim", dict(keep=60, trim=False)),
             ("R18 rule, keep while in top 90", dict(keep=90)), ("R18 blend40, keep while in top 60", dict(kind="blend", k=40, keep=60)),
             ("R18 blend40, keep top 80, no trim", dict(kind="blend", k=40, keep=80, trim=False))]
    rows = []; res = {}
    for nm, kw in tests:
        r = run(**kw); res[nm] = r; rows.append(summ(nm, r)); print(nm, flush=True)
    S = pd.DataFrame(rows); pd.set_option("display.width", 300); print(S.round(1).to_string(index=False))
    pd.to_pickle(res, "pnl15.pkl")
