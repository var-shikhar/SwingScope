"""P&L backtest in rupees: original 30-stock rule and blended top-40 list, half gold + half liquid fund when not in stocks."""
import pandas as pd, numpy as np, itertools
from xs import DATES, R, NIFTY
from rot8 import mes, BREADTH
import rot11
D = "/home/claude/bennythadikaran/eod2_data/daily/"
gold = pd.read_csv(D + "goldbees.csv", parse_dates=["Date"], index_col="Date").Close.reindex(DATES).ffill(); GR = gold.pct_change().fillna(0)
B = BREADTH.reindex(DATES); nf = (NIFTY > NIFTY.rolling(200).mean()).astype(float)
SW = {f"b{int(x*100)}": (B > x).astype(float) for x in (0.4, 0.45, 0.5, 0.55, 0.6)}
SW["nifty"] = nf; SW["graded"] = ((B - 0.4) / 0.2).clip(0, 1); SW["half"] = 0.5 * nf + 0.5 * (B > 0.5).astype(float)
SEL = list(itertools.product((0.2, 0.3, 0.4), (300, 500, 750)))
def w_base(t):
    if not B.loc[t] > 0.5: return pd.Series(dtype=float)
    pk = list(rot11.pick(t, rot11.BASE))[:30]; return pd.Series(1 / 30, index=pk)
def w_blend(t, top=40):
    ex = np.mean([float(SW[s].fillna(0).loc[t]) for s in SW]); w = pd.Series(dtype=float)
    for q, n in SEL:
        pk = rot11.pick(t, {**rot11.BASE, "q": q, "n": n}); w = w.add(pd.Series(1.0 / 30 / len(SEL), index=pk), fill_value=0)
    if ex <= 0 or not len(w): return pd.Series(dtype=float)
    return pd.Series(ex / top, index=w.nlargest(top).index)
CAP = 1_000_000; COST = 0.002; CASHY = 0.06
def run(wfun, gold_half=True):
    hold = pd.Series(dtype=float); V = CAP; daily = []; open_t = {}; closed = []; gold_v = 0.0; cash_v = CAP
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        if not len(span): continue
        V = hold.sum() + gold_v + cash_v; w = wfun(t); w = w[w > 0]
        tgt = w * V; spare = V - tgt.sum(); g_t = spare * 0.5 if gold_half else 0.0; c_t = spare - g_t
        costs = 0.0
        for nm in set(hold.index) | set(tgt.index):
            cur = hold.get(nm, 0.0); new = tgt.get(nm, 0.0); d = new - cur
            if abs(d) < 1e-6: continue
            c = abs(d) * COST; costs += c
            if nm not in open_t: open_t[nm] = dict(name=nm, entry=span[0], buys=0.0, sells=0.0, cost=0.0, cap=V)
            o = open_t[nm]; o["cost"] += c
            if d > 0: o["buys"] += d
            else: o["sells"] += -d
            if new == 0:
                o["exit"] = span[0]; o["pnl"] = o["sells"] - o["buys"] - o["cost"]; closed.append(o); del open_t[nm]
        costs += abs(g_t - gold_v) * COST
        hold = tgt.copy(); gold_v, cash_v = g_t, c_t - costs
        RR = R.loc[span, hold.index].fillna(0); gp = (1 + RR).cumprod(); gg = (1 + GR.loc[span]).cumprod()
        cg = (1 + CASHY / 248) ** np.arange(1, len(span) + 1)
        val = (gp * hold).sum(axis=1) + gold_v * gg + pd.Series(cash_v * cg, index=span); daily.append(val)
        endv = gp.iloc[-1] * hold if len(hold) else hold
        for nm in hold.index:  # holding growth counts toward the trade when it is finally sold
            open_t[nm]["sells"] += 0; open_t[nm].setdefault("drift", 0.0); open_t[nm]["drift"] += endv[nm] - hold[nm]
        hold = endv; gold_v = gold_v * gg.iloc[-1]; cash_v = cash_v * cg[-1]
    # drift: value change while held. Trade P&L = sells - buys - cost, where sells include grown value; adjust: buys/sells were at the then-current value
    eq = pd.concat(daily); eq = eq[~eq.index.duplicated()]
    for o in closed: pass
    return eq, closed, open_t, hold
def trade_pnl(closed):
    # each rebalance sale is recorded at the grown value, so sells - buys - cost is the realised P&L of the round trip
    T = pd.DataFrame(closed); T["ret"] = T.pnl / T.buys * 100; T["pct_cap"] = T.pnl / T.cap * 100; return T
res = {}
for nm, f in [("30-stock rule, half gold when risk-off", w_base), ("blended top-40, half gold on the uninvested part", w_blend)]:
    eq, closed, op, hold = run(f); res[nm] = (eq, trade_pnl(closed), op); print(nm, "done", flush=True)
pd.to_pickle(res, "pnl14.pkl")
