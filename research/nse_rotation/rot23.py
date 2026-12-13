"""Round 23: group momentum (clusters of similar movers, and closest NSE sector index) and a losing-run switch."""
import os, pandas as pd, numpy as np
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform
from xs import DATES, R, stats
from rot8 import mes, row, M5
import rot11
from rot11 import CP
from rot19 import bt
MKT = R.where(M5).mean(axis=1)
D = "/home/claude/bennythadikaran/eod2_data/daily/"
SECT = ["nifty auto", "nifty bank", "nifty fmcg", "nifty it", "nifty media", "nifty metal", "nifty pharma", "nifty realty", "nifty energy",
        "nifty infrastructure", "nifty commodities", "nifty psu bank", "nifty financial services", "nifty india consumption", "nifty services sector", "nifty mnc", "nifty pse"]
IX = pd.DataFrame({s: pd.read_csv(D + s + ".csv", parse_dates=["Date"], index_col="Date").Close for s in SECT}).reindex(DATES).ffill()
IXR = IX.pct_change(fill_method=None)

def group_mom(t, look=126, cut=0.3):
    u = list(CP[t].iloc[:500].index); i = DATES.get_loc(t); X = R.iloc[i - look + 1:i + 1][u]
    m = MKT.iloc[i - look + 1:i + 1]; beta = X.apply(lambda s: s.cov(m) / m.var()); X = (X - np.outer(m, beta)).fillna(0)
    C = np.corrcoef(X.values.T); C = np.nan_to_num(C); Dm = (1 - C).clip(0, 2); np.fill_diagonal(Dm, 0)
    lab = fcluster(linkage(squareform(Dm, checks=False), "average"), t=1 - cut, criterion="distance")
    mom = CP[t].iloc[:500].m121; g = pd.Series(lab, index=u)
    s = mom.groupby(g).transform("sum"); n = g.map(g.value_counts())
    loo = (s - mom) / (n - 1)  # leave-one-out group mean
    return loo.where(n >= 3)
def sector_mom(t, look=252, mlook=126):
    u = list(CP[t].iloc[:500].index); i = DATES.get_loc(t)
    if i - look < 0 or IX.iloc[i - look].isna().all(): return pd.Series(np.nan, index=u)
    X = R.iloc[i - look + 1:i + 1][u]; Y = IXR.iloc[i - look + 1:i + 1]
    m = MKT.iloc[i - look + 1:i + 1]
    rx = X.sub(m, axis=0); ry = Y.sub(m, axis=0)
    cc = pd.DataFrame({s: rx.corrwith(ry[s]) for s in SECT})
    best = cc.idxmax(axis=1)
    smom = IX.iloc[i] / IX.iloc[i - mlook] - 1
    return best.map(smom).where(cc.max(axis=1) > 0.1)
GM = {}; SM = {}
if os.path.exists("rot23_g.pkl"): GM, SM = pd.read_pickle("rot23_g.pkl")
else:
    for t in mes[:-1]: GM[t] = group_mom(t); SM[t] = sector_mom(t)
    pd.to_pickle((GM, SM), "rot23_g.pkl")

def pick_g(t, src, mode, need=4, q=0.3):
    p = rot11.BASE; d = CP[t].iloc[:p["n"]]; top = lambda s: s.rank(pct=True) >= 1 - q
    z = lambda x: (x - x.mean()) / x.std(); ra = (z(d.m6v) + z(d.m12v)) / 2
    V = pd.DataFrame({"ra": top(ra), "m": top(d.m121), "lv": top(-d.vol), "hi": d.hi >= p["hb"],
                      "tr": (d.a > d.s200) & (d.s50 > d.s200), "bo": d.bo55_10.astype(bool)}).fillna(False)
    gm = (GM if src == "group" else SM)[t].reindex(d.index); gv = top(gm).fillna(False) & gm.notna()
    if mode == "vote": V["g"] = gv
    if mode == "replace_m": V["m"] = gv
    v = V.sum(axis=1); ok = v[v >= need]
    tb = ra.rank(pct=True) if mode != "tie" else gm.rank(pct=True).fillna(0.5)
    if mode == "filter": ok = ok[~(gm.rank(pct=True) < 0.3).reindex(ok.index).fillna(False)]
    return list((ok + tb.reindex(ok.index).fillna(0) * 0.5).sort_values(ascending=False).index[:30])

def losing_run(r, look, rule, cost=0.002):
    """Scale the base strategy's next month by its own past: r is the base daily return series."""
    out = []; e_prev = 1.0; eq = (1 + r).cumprod()
    for j in range(len(mes) - 1):
        t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
        past = r.loc[:DATES[i + 1]]
        if len(past) < look: e = 1.0
        elif rule == "ret<0 half": e = 0.5 if (1 + past.iloc[-look:]).prod() < 1 else 1.0
        elif rule == "ret<0 cash": e = 0.0 if (1 + past.iloc[-look:]).prod() < 1 else 1.0
        elif rule == "below avg half":
            q = (1 + past).cumprod(); e = 0.5 if q.iloc[-1] < q.iloc[-look:].mean() else 1.0
        elif rule == "dd>10% half":
            q = (1 + past).cumprod(); e = 0.5 if q.iloc[-1] / q.iloc[-look:].max() < 0.9 else 1.0
        pr = r.reindex(span).fillna(0) * e
        if len(pr): pr.iloc[0] -= abs(e - e_prev) * cost * 2 if e != e_prev else 0
        e_prev = e; out.append(pr)
    return pd.concat(out)

if __name__ == "__main__":
    base = bt(lambda t: rot11.pick(t, rot11.BASE)); tests = {"base": base}
    for src in ("group", "sector"):
        for mode, need in (("vote", 4), ("vote", 5), ("tie", 4), ("replace_m", 4), ("filter", 4)):
            tests[f"{src} {mode} need {need}"] = bt(lambda t, src=src, mode=mode, need=need: pick_g(t, src, mode, need)); print(src, mode, need, flush=True)
    for look in (63, 126):
        for rule in ("ret<0 half", "ret<0 cash", "below avg half", "dd>10% half"):
            tests[f"losing run {rule}, {look}d"] = losing_run(base, look, rule)
    rows = []
    for nm, r in tests.items():
        d = row(nm, r); a = stats(r[r.index >= "2014-01-01"]); d.update(a14=a["ann"], dd14=a["dd"]); rows.append(d)
    T = pd.DataFrame(rows); pd.set_option("display.width", 300); print(T.round(1).to_string(index=False)); T.to_pickle("rot23.pkl"); pd.to_pickle(tests, "rot23_series.pkl")
    # information check: next-month return spread by group/sector momentum tercile in top-500
    for nm, G in (("group", GM), ("sector", SM)):
        sp = []
        for j in range(len(mes) - 1):
            t, tn = mes[j], mes[j + 1]; i = DATES.get_loc(t); span = DATES[i + 2:DATES.get_loc(tn) + 2]
            g = G[t].dropna()
            if len(g) < 60: continue
            fr = (1 + R.loc[span, g.index].fillna(0)).prod() - 1
            own = CP[t].m121.reindex(g.index)
            # residual: group signal after controlling for own momentum
            res = g.rank(pct=True) - own.rank(pct=True) * np.corrcoef(g.rank(), own.rank())[0, 1]
            sp.append((t, fr.corr(g, method="spearman"), fr.corr(res, method="spearman")))
        S = pd.DataFrame(sp, columns=["t", "ic", "ic_resid"]).set_index("t")
        print(nm, "IC IS", S[S.index < "2020"].mean().round(3).to_dict(), "OOS", S[S.index >= "2020"].mean().round(3).to_dict())
