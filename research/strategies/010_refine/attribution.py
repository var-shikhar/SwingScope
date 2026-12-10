"""Strategy 010, Next A: reverse-engineer where the momentum book's return comes from.
Descriptive only (no selection), so no holdout is spent.

    research/.venv/bin/python research/strategies/010_refine/attribution.py fo|u2

1. Decomposition (2010-26): strategy vs random selection under the same overlay
   (=> selection alpha) vs the same score with no overlay (=> overlay value).
2. Event study: excess return (vs the eligible-universe mean) of the weekly top-10
   by score, k weeks after the signal (open-to-open), k = 1..26; also for names
   NEWLY entering the top 10.
3. Regimes: weekly top-10 excess return by NIFTY trend (above/below SMA200), by
   market volatility tercile, and by the market's own 4-week return tercile.
"""

import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "009_factor_lab"))
OUT = HERE / "out"
HZ = [1, 2, 4, 8, 13, 26]


def setup(which: str):
    if which == "u2":
        import u2  # noqa: PLC0415

        P = u2.build()
        u2.use(P)
        return P, {"radj": u2.scores(P, "radj"), "tug_radj": u2.scores(P, "tug_radj")}, u2.strat
    import model as M  # noqa: PLC0415

    L = M.data()["L"]
    U = np.ones(len(L["syms"]), bool)
    sc_t, _ = M.scores(M.MODELS["tug_radj"], U)
    P = M.strat.book.panel()
    P["nifty"] = L["nifty"]
    sd = [d for d in sc_t]
    sc_r = {}
    for d in sd:
        s = P["radj"][d].copy()
        s[~(P["tradeable"][d] & ~P["flagged"][d] & np.isfinite(P["close"][d]))] = np.nan
        sc_r[d] = s
    return P, {"radj": sc_r, "tug_radj": sc_t}, M.strat


def decomposition(P, S, strat) -> dict:
    a, b = "2010-01-01", "2026-12-31"
    out = {}
    for name, sc in S.items():
        cfg = strat.Cfg()
        m = strat.simulate(cfg, a, b, score_override=sc)
        nov = strat.simulate(replace(cfg, vol_target=10.0), a, b, score_override=sc, cash_yield=0.04)
        # no overlay at all: trend switch forced on via a huge vol target and nifty_up all True
        BP = strat.book.panel()  # the dict the simulator actually reads
        up = BP["nifty_up200"].copy()
        BP["nifty_up200"] = np.ones_like(up)
        raw = strat.simulate(replace(cfg, vol_target=10.0), a, b, score_override=sc)
        rnd_raw = [strat.simulate(replace(cfg, vol_target=10.0), a, b, score_override=sc, seed=s, swaps=raw["_swaps"]) for s in range(20)]
        BP["nifty_up200"] = up
        rnd = [strat.simulate(cfg, a, b, score_override=sc, seed=s, swaps=m["_swaps"]) for s in range(20)]
        f = lambda x: {k: round(float(x[k]), 3) for k in ("cagr%", "maxdd%", "sharpe", "exposure%")}  # noqa: E731
        avg = lambda xs: {k: round(float(np.mean([x[k] for x in xs])), 3) for k in ("cagr%", "maxdd%", "sharpe", "exposure%")}  # noqa: E731
        out[name] = {"strategy (score + overlay)": f(m), "random picks + overlay": avg(rnd),
                     "score, trend only (no vol target)": f(nov), "score, no overlay": f(raw), "random picks, no overlay": avg(rnd_raw)}
    return out


def event_study(P, S) -> dict:
    C = P["cf"]
    O = P["open"]
    sd = sorted(next(iter(S.values())))
    pos = {d: i for i, d in enumerate(sd)}
    n = len(P["dates"])
    res = {}
    for name, sc in S.items():
        rows = {"top10": {k: [] for k in HZ}, "new_entry": {k: [] for k in HZ}}
        prev_top = set()
        for d in sd:
            s = sc[d]
            ok = np.isfinite(s)
            if ok.sum() < 30 or P["dates"][d] < pd.Timestamp("2010-01-01"):
                prev_top = set()
                continue
            idx = np.flatnonzero(ok)
            top = set(idx[np.argsort(-s[idx])[:10]])
            new = top - prev_top
            for k in HZ:
                j = pos[d] + k
                if j >= len(sd) or sd[j] + 1 >= n:
                    continue
                a, b = d + 1, sd[j] + 1
                r = O[b] / O[a] - 1
                base = np.nanmean(r[idx])
                for grp, names in (("top10", top), ("new_entry", new)):
                    v = r[list(names)] if names else np.array([])
                    v = v[np.isfinite(v)]
                    if len(v):
                        rows[grp][k].append(float(v.mean() - base))
            prev_top = top
        res[name] = {grp: {f"{k}w": {"excess%": round(np.mean(v) * 100, 3), "t": round(np.mean(v) / (np.std(v) / np.sqrt(len(v))), 2) if len(v) > 2 else None,
                                     "per_week%": round(np.mean(v) * 100 / k, 3)} for k, v in g.items()} for grp, g in rows.items()}
    return res


def regimes(P, S) -> dict:
    O = P["open"]
    sd = sorted(next(iter(S.values())))
    nf = pd.Series(P["nifty"])
    vol = nf.pct_change().rolling(63).std().to_numpy()
    r4 = (nf / nf.shift(20) - 1).to_numpy()
    res = {}
    for name, sc in S.items():
        recs = []
        for i, d in enumerate(sd[:-1]):
            if P["dates"][d] < pd.Timestamp("2010-01-01"):
                continue
            s = sc[d]
            ok = np.isfinite(s)
            if ok.sum() < 30:
                continue
            idx = np.flatnonzero(ok)
            top = idx[np.argsort(-s[idx])[:10]]
            a, b = d + 1, sd[i + 1] + 1
            if b >= len(P["dates"]):
                continue
            r = O[b] / O[a] - 1
            recs.append({"ex": np.nanmean(r[top]) - np.nanmean(r[idx]), "up": bool(P["nifty_up200"][d]), "vol": vol[d], "r4": r4[d]})
        df = pd.DataFrame(recs).dropna()
        df["vol_t"] = pd.qcut(df["vol"], 3, labels=["low", "mid", "high"])
        df["r4_t"] = pd.qcut(df["r4"], 3, labels=["down", "flat", "up"])
        g = lambda col: {str(k): {"excess%/wk": round(v.mean() * 100, 3), "t": round(v.mean() / (v.std() / np.sqrt(len(v))), 2), "weeks": len(v)}  # noqa: E731
                         for k, v in df.groupby(col, observed=True)["ex"]}
        res[name] = {"nifty_above_sma200": g("up"), "market_vol_tercile": g("vol_t"), "market_4w_return_tercile": g("r4_t")}
    return res


if __name__ == "__main__":
    which = sys.argv[1]
    P, S, strat = setup(which)
    out = {"decomposition": decomposition(P, S, strat), "event_study": event_study(P, S), "regimes": regimes(P, S)}
    (OUT / f"attribution_{which}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
