"""Strategy 010: the U2 universe (liquid, non-F&O stock-days never used by 001-009) and
replication of 009's tug_radj on it (spec.md step 1).

    research/.venv/bin/python research/strategies/010_refine/u2.py build
    research/.venv/bin/python research/strategies/010_refine/u2.py replicate     # ONCE
"""

import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in ("strategies/008_momentum_improved", "strategies/007_risk_managed_swing", "strategies/002_trap_pullback_wholesale", "common"):
    sys.path.insert(0, str(ROOT / p))
import book  # noqa: E402
import strat  # noqa: E402

DATA = ROOT / "data"
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
MIN_VALUE = 10e7  # Rs 10 crore 20-day median
ERAS = {"2010-26": ("2010-01-01", "2026-12-31"), "2010-12": ("2010-01-01", "2012-12-31"),
        "2013-18": ("2013-01-01", "2018-12-31"), "2019-26": ("2019-01-01", "2026-12-31")}


def build() -> dict:
    cache = DATA / "s010_u2.pkl"
    if cache.exists():
        return pickle.loads(cache.read_bytes())
    import adjust  # noqa: PLC0415
    import data  # noqa: PLC0415
    import features  # noqa: PLC0415

    sc = adjust.symbol_map()
    eq = adjust.load_canon(sc)
    fo = features.fo_symbols(sc)
    pan = adjust.adjusted_panel(eq)
    del eq
    pan["canon"] = pan["canon"].astype(str)
    # keep symbols that are ever liquid enough to matter
    med = pan.groupby("canon")["value"].median()
    keep = set(med[med >= MIN_VALUE / 4].index)
    pan = pan[pan["canon"].isin(keep)]
    wide = {k: pan.pivot_table(index="date", columns="canon", values=k, aggfunc="last") for k in ("open", "high", "low", "close", "value")}
    dates = wide["close"].index
    syms = np.array(wide["close"].columns)
    P = {"dates": dates, "syms": syms}
    for k in ("open", "close"):
        P[k] = wide[k].to_numpy(dtype="float64")
    cf = wide["close"].ffill(limit=10)
    P["cf"] = cf.to_numpy()
    fo_m = np.zeros((len(dates), len(syms)), bool)
    f2 = fo[fo["canon"].isin(set(syms)) & fo["date"].isin(set(dates))]
    fo_m[dates.get_indexer(f2["date"]), pd.Index(syms).get_indexer(f2["canon"])] = True
    medv = wide["value"].rolling(20, min_periods=15).median().shift().to_numpy()
    with np.errstate(invalid="ignore"):
        P["tradeable"] = (medv >= MIN_VALUE) & ~fo_m
    flags = adjust.flagged_dates()
    fl = np.zeros((len(dates), len(syms)), bool)
    f3 = flags[flags["symbol"].isin(set(syms)) & flags["date"].isin(set(dates))]
    fl[dates.get_indexer(f3["date"]), pd.Index(syms).get_indexer(f3["symbol"])] = True
    P["flagged"] = fl
    r = cf.pct_change(fill_method=None)
    vol = r.rolling(252, min_periods=200).std()
    P["radj"] = (((cf.shift(5) / cf.shift(131) - 1) + (cf.shift(5) / cf.shift(257) - 1)) / 2 / vol).to_numpy()
    O = wide["open"]
    P["intraday_252"] = np.log(cf / O).rolling(252, min_periods=200).sum().to_numpy()
    P["overnight_252"] = np.log(O / cf.shift(1)).rolling(252, min_periods=200).sum().to_numpy()
    P["sma200"] = cf.rolling(200).mean().to_numpy()
    nifty = data.bars("NIFTY50")["close"]
    nifty.index = pd.DatetimeIndex(nifty.index).normalize()
    nf = nifty.reindex(dates.union(nifty.index)).ffill()
    for k in (150, 200, 250):
        P[f"nifty_up{k}"] = (nf > nf.rolling(k).mean()).reindex(dates).to_numpy()
    P["nifty"] = nf.reindex(dates).to_numpy()
    iso = dates.isocalendar()
    P["week"] = (iso.week.to_numpy() + 100 * iso.year.to_numpy())
    P["mom_pct"] = np.full(P["close"].shape, np.nan)
    cache.write_bytes(pickle.dumps(P, protocol=pickle.HIGHEST_PROTOCOL))
    return P


def use(P: dict):
    """Point 007/008's simulator at the U2 panel."""
    book._P.clear()
    book._P.update(P)
    strat._F.clear()
    strat._F.update({"breadth_up": np.zeros(len(P["dates"]), bool)})


def ranks(x: np.ndarray, m: np.ndarray) -> np.ndarray:
    out = np.zeros_like(x)
    ok = m & np.isfinite(x)
    if ok.sum() > 1:
        out[ok] = pd.Series(x[ok]).rank(pct=True).to_numpy() - 0.5
    return out


def scores(P: dict, kind: str) -> dict:
    """Weekly scores keyed by daily index: kind = tug_radj | radj."""
    w = P["week"]
    sd = [i for i in range(len(w) - 1) if w[i + 1] != w[i]]
    out = {}
    for d in sd:
        m = P["tradeable"][d] & ~P["flagged"][d] & np.isfinite(P["close"][d])
        if kind == "radj":
            s = P["radj"][d].copy()
        else:
            s = ranks(P["intraday_252"][d], m) - ranks(P["overnight_252"][d], m) + ranks(P["radj"][d], m)
            s[~(np.isfinite(P["intraday_252"][d]) & np.isfinite(P["overnight_252"][d]) & np.isfinite(P["radj"][d]))] = np.nan
        s[~m] = np.nan
        out[d] = s
    return out


def cagr_dd(e: pd.Series) -> tuple:
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    r = e.pct_change().dropna()
    return ((e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1) * 100, (e / e.cummax() - 1).min() * 100, r.mean() / r.std() * np.sqrt(252)


def replicate():
    P = build()
    use(P)
    cfg = strat.Cfg()
    sc_t, sc_r = scores(P, "tug_radj"), scores(P, "radj")
    res = {"u2_symbols_ever_tradeable": int(P["tradeable"].any(0).sum()),
           "median_names_tradeable_per_day_2010+": float(np.median(P["tradeable"][P["dates"] >= "2010-01-01"].sum(1)))}
    print(res, flush=True)
    for era, (a, b) in ERAS.items():
        m = strat.simulate(cfg, a, b, score_override=sc_t)
        o = strat.simulate(cfg, a, b, score_override=sc_r)
        hi = strat.simulate(cfg, a, b, score_override=sc_t, cost=0.0025)
        C = pd.DataFrame(P["cf"], index=P["dates"]).loc[a:b]
        first = np.flatnonzero(P["tradeable"][P["dates"].searchsorted(C.index[0])] & np.isfinite(C.iloc[0].to_numpy()))
        ew = (C.iloc[:, first] / C.iloc[0, first]).ffill().mean(axis=1)
        nf = pd.Series(P["nifty"], index=P["dates"]).loc[a:b]
        row = {"tug_radj": strat.clean(m), "radj_only": strat.clean(o), "tug_radj_cost25": strat.clean(hi),
               "ew_bh_cagr_dd_sharpe": cagr_dd(ew), "ew_bh_n": len(first), "nifty_cagr_dd_sharpe": cagr_dd(nf)}
        if era == "2010-26":
            rnd = [strat.simulate(cfg, a, b, score_override=sc_t, seed=s, swaps=m["_swaps"]) for s in range(50)]
            rc, rs = np.array([x["cagr%"] for x in rnd]), np.array([x["sharpe"] for x in rnd])
            row["random_selection"] = {"cagr_mean": rc.mean(), "cagr_p95": np.percentile(rc, 95),
                                       "p_cagr": float((rc >= m["cagr%"]).mean()), "p_sharpe": float((rs >= m["sharpe"]).mean())}
        res[era] = row
        f = lambda d: f"{d['cagr%']:.1f}% DD {d['maxdd%']:.1f}% Sh {d['sharpe']:.2f}"  # noqa: E731
        print(f"{era}: tug_radj {f(row['tug_radj'])} | radj-only {f(row['radj_only'])} | cost 0.25% {f(row['tug_radj_cost25'])} | "
              f"EW B&H {np.round(row['ew_bh_cagr_dd_sharpe'], 2)} (n={len(first)}) | NIFTY {np.round(row['nifty_cagr_dd_sharpe'], 2)}"
              + (f" | random {row['random_selection']}" if "random_selection" in row else ""), flush=True)
    (OUT / "replication_u2.json").write_text(json.dumps(res, indent=2, default=lambda x: round(float(x), 4)))


if __name__ == "__main__":
    {"build": lambda: print({k: getattr(v, "shape", None) for k, v in build().items()}), "replicate": replicate}[sys.argv[1]]()
