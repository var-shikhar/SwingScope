"""Rounds 14-17: continuous scores, walk-forward ML ranker, momentum-crash guard, correlation-aware weights."""
import pandas as pd, numpy as np
from xs import DATES, R, NIFTY, stats
from rot8 import mes, BREADTH, row, M5
import rot11
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
B = BREADTH.reindex(DATES); ON = (B > 0.5).astype(float); GRADED = ((B - 0.4) / 0.2).clip(0, 1)
SPAN = {mes[j]: DATES[DATES.get_loc(mes[j]) + 2:DATES.get_loc(mes[j + 1]) + 2] for j in range(len(mes) - 1)}
def feats(t, n=500):
    d = rot11.CP[t].iloc[:n]; z = lambda x: (x - x.mean()) / x.std(); pr = lambda x: x.rank(pct=True)
    return pd.DataFrame({"ra": pr((z(d.m6v) + z(d.m12v)) / 2), "m121": pr(d.m121), "lowvol": pr(-d.vol), "hi": pr(d.hi),
        "px_s200": pr(d.a / d.s200), "s50_s200": pr(d.s50 / d.s200), "px_s50": pr(d.a / d.s50), "px_s20": pr(d.a / d.s20),
        "bo55": d.bo55_10.astype(float), "bo20": d.bo20_5.astype(float), "bo100": d.bo100_10.astype(float)}).fillna(0.5)
F = {t: feats(t) for t in SPAN}
FWD = {t: (1 + R.loc[s, F[t].index].fillna(0)).prod() - 1 for t, s in SPAN.items()}
def sim(wfun, expo=ON, cost=0.002):
    out = []; w_prev = pd.Series(dtype=float)
    for t, span in SPAN.items():
        e = float(expo.fillna(0).loc[t]); w = wfun(t) * e if e > 0 else pd.Series(dtype=float)
        w = w[w > 0]; turn = w.subtract(w_prev, fill_value=0).abs().sum(); pr = pd.Series(0.0, index=span)
        if len(w):
            g = (1 + R.loc[span, w.index].fillna(0)).cumprod(); val = (g * w).sum(axis=1) + (1 - w.sum())
            pr = val / val.shift(1, fill_value=1.0) - 1; w_prev = g.iloc[-1] * w / val.iloc[-1]
        else: w_prev = pd.Series(dtype=float)
        pr.iloc[0] -= turn * cost; out.append(pr)
    return pd.concat(out)
eq = lambda names: pd.Series(1 / 30, index=list(names)[:30])
base_pick = lambda t: eq(rot11.pick(t, rot11.BASE))
def cont(cols): return lambda t: eq(F[t][cols].mean(axis=1).sort_values(ascending=False).index)
SIX = ["ra", "m121", "lowvol", "hi", "px_s200", "bo55"]
# ---- ML ranker, retrained each January on earlier months only (target known before t)
TS = list(SPAN); PRED = {}
def train_upto(t):
    rows = [k for k in TS if SPAN[k][-1] < t]
    X = pd.concat([F[k] for k in rows]); y = pd.concat([FWD[k].rank(pct=True) for k in rows]); return X, y
models = {"ridge": lambda: Ridge(alpha=10.0), "boosted trees": lambda: HistGradientBoostingRegressor(max_depth=3, max_iter=150, learning_rate=0.05, min_samples_leaf=200)}
for name, mk in models.items():
    cur = None; PRED[name] = {}
    for t in TS:
        if t < pd.Timestamp("2013-01-01"): continue
        if cur is None or t.month == 1 and cur[0] != t.year:
            X, y = train_upto(t); m = mk().fit(X.values, y.values); cur = (t.year, m)
        PRED[name][t] = pd.Series(cur[1].predict(F[t].values), index=F[t].index)
def ml(name): return lambda t: eq(PRED[name][t].sort_values(ascending=False).index) if t in PRED[name] else base_pick(t)
# ---- crash guards
base = sim(base_pick)
ew = R.where(M5).mean(axis=1).fillna(0); EWI = (1 + ew).cumprod()
vol63 = base.rolling(63).std(); med = vol63.expanding(252).median()
g_own = pd.Series(np.where(vol63 > 1.5 * med, 0.5, 1.0), index=base.index).reindex(DATES).ffill().fillna(1)
bear = EWI < EWI.shift(500); mvol = ew.rolling(126).std(); hiv = mvol > mvol.expanding(252).median()
g_dm = pd.Series(np.where(bear & hiv, 0.5, 1.0), index=DATES)
mom_vol = None
# ---- correlation-aware weights
def erc(t, look=126):
    names = list(base_pick(t).index); i = DATES.get_loc(t); X = R.iloc[i - look + 1:i + 1][names].fillna(0)
    S = X.cov().values; S = 0.7 * S + 0.3 * np.diag(np.diag(S)); w = np.ones(len(names)) / len(names)
    for _ in range(200):
        mrc = S @ w; w = w / np.maximum(mrc * w, 1e-12) ** 0.5 * w.mean(); w = w / w.sum()
    w = np.clip(w, 0.5 / 30, 2 / 30); return pd.Series(w / w.sum(), index=names)
def minvar(t, look=126):
    names = list(base_pick(t).index); i = DATES.get_loc(t); X = R.iloc[i - look + 1:i + 1][names].fillna(0)
    S = X.cov().values; S = 0.5 * S + 0.5 * np.diag(np.diag(S))
    w = np.linalg.solve(S + 1e-9 * np.eye(len(S)), np.ones(len(S))); w = np.clip(w, 0, None)
    w = np.clip(w / w.sum(), 0.5 / 30, 2 / 30); return pd.Series(w / w.sum(), index=names)
tests = [("base: six votes, breadth>50%", base_pick, ON), ("base with graded switch", base_pick, GRADED),
  ("R14 continuous: 6 signals averaged", cont(SIX), ON), ("R14 continuous: all 11 signals", cont(list(F[TS[0]].columns)), ON),
  ("R14 continuous 6, graded switch", cont(SIX), GRADED),
  ("R15 ML ridge (walk-forward)", ml("ridge"), ON), ("R15 ML boosted trees (walk-forward)", ml("boosted trees"), ON),
  ("R15 ML boosted trees, graded switch", ml("boosted trees"), GRADED),
  ("R16 guard: halve when strategy vol >1.5x normal", base_pick, ON * g_own), ("R16 guard: halve in bear + high market vol", base_pick, ON * g_dm),
  ("R17 equal risk contribution weights", erc, ON), ("R17 min-variance weights (capped)", minvar, ON)]
rows = []; ser = {}
for nm, f, ex in tests:
    r = sim(f, ex); ser[nm] = r; d = row(nm, r); a = stats(r[r.index >= "2014-01-01"]); d.update(a14=a["ann"], dd14=a["dd"]); rows.append(d); print(nm, flush=True)
T = pd.DataFrame(rows); T.to_pickle("q14.pkl"); pd.to_pickle(ser, "q14_series.pkl"); pd.set_option("display.width", 300)
print(T.round(1).to_string(index=False))
imp = pd.Series(models["ridge"]().fit(*[v.values for v in train_upto(TS[-1])]).coef_, index=F[TS[0]].columns)
print("\nridge weights (last fit):\n", imp.round(3).sort_values().to_string())
