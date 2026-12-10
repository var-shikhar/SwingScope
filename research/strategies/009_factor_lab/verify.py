"""Strategy 009 verification of the selected model: dev-universe stress tests, deflated
Sharpe over all logged trials, and (separately, once) the lockbox.

    research/.venv/bin/python research/strategies/009_factor_lab/verify.py dev tug_radj
    research/.venv/bin/python research/strategies/009_factor_lab/verify.py lockbox tug_radj
"""

import json
import math
import sys
from dataclasses import replace
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import model as M  # noqa: E402

OUT = HERE / "out"
N01 = NormalDist()
WF = ("2010-01-01", "2026-12-31")


def deflated_sharpe(r: np.ndarray, n_trials: int, sr_trials: np.ndarray) -> dict:
    """Bailey & Lopez de Prado (2014). r: daily returns of the selected strategy;
    sr_trials: daily Sharpe ratios of all trials (for the variance across trials)."""
    r = r[np.isfinite(r)]
    T = len(r)
    sr = r.mean() / r.std()
    g3 = ((r - r.mean()) ** 3).mean() / r.std() ** 3
    g4 = ((r - r.mean()) ** 4).mean() / r.std() ** 4
    v = np.var(sr_trials, ddof=1) if len(sr_trials) > 1 else 0.0
    gamma = 0.5772156649
    sr0 = math.sqrt(v) * ((1 - gamma) * N01.inv_cdf(1 - 1 / n_trials) + gamma * N01.inv_cdf(1 - 1 / (n_trials * math.e)))
    z = (sr - sr0) * math.sqrt(T - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
    return {"sr_annual": sr * math.sqrt(252), "sr0_annual": sr0 * math.sqrt(252), "dsr_prob": N01.cdf(z), "T_days": T}


def sim(mod, universe, sc, **kw):
    cfg = M.strat.Cfg(n=mod.n, buffer=mod.buffer, vol_target=mod.vol_target, delay=kw.pop("delay", 0))
    return M.strat.simulate(cfg, *WF, score_override=sc, universe=universe, **kw)


def trial_daily_sharpes() -> np.ndarray:
    """Re-simulate every logged dev trial to get its daily Sharpe (needed for SR0)."""
    t = pd.read_csv(OUT / "trials.csv")
    t = t[t.universe == "dev"]
    return np.array([s / math.sqrt(252) for s in t["wf_all_sharpe"]]), len(t)


def dev(name: str):
    mod = M.MODELS[name]
    L = M.data()["L"]
    U = ~L["lockbox"]
    sc, _ = M.scores(mod, U)
    base = sim(mod, U, sc)
    b007 = M.strat.simulate(M.strat.Cfg(n=mod.n, buffer=mod.buffer, vol_target=mod.vol_target), *WF, universe=U)
    res = {"model": name, "base": M.strat.clean(base), "007": M.strat.clean(b007)}
    res["costs_x2"] = M.strat.clean(sim(mod, U, sc, cost=0.003))
    res["delay_1d"] = M.strat.clean(sim(mod, U, sc, delay=1))
    rnd = [sim(mod, U, sc, seed=s, swaps=base["_swaps"]) for s in range(50)]
    rc, rs = np.array([x["cagr%"] for x in rnd]), np.array([x["sharpe"] for x in rnd])
    res["random_selection"] = {"cagr_mean": rc.mean(), "cagr_p95": np.percentile(rc, 95), "p_cagr": float((rc >= base["cagr%"]).mean()),
                               "p_sharpe": float((rs >= base["sharpe"]).mean())}
    srs, n = trial_daily_sharpes()
    r = base["_eq"].pct_change().dropna().to_numpy()
    res["deflated_sharpe"] = deflated_sharpe(r, n, srs)
    diff = (base["_eq"].pct_change() - b007["_eq"].pct_change()).dropna().to_numpy()
    res["deflated_sharpe_of_improvement_vs_007"] = deflated_sharpe(diff, n, srs - srs.mean())
    # yearly table
    y = lambda e: (e.groupby(e.index.year).last() / e.groupby(e.index.year).first() - 1) * 100  # noqa: E731
    res["by_year"] = pd.DataFrame({"model": y(base["_eq"]), "007": y(b007["_eq"])}).round(1).to_dict("index")
    (OUT / f"verify_dev_{name}.json").write_text(json.dumps(res, indent=2, default=lambda x: round(float(x), 4)))
    print(json.dumps(res, indent=1, default=lambda x: round(float(x), 3)))


def lockbox(name: str):
    import book  # noqa: PLC0415

    mod = M.MODELS[name]
    L = M.data()["L"]
    U = L["lockbox"]
    sc, _ = M.scores(mod, U)
    res = {"model": name, "symbols": int(U.sum())}
    eras = {"wf_all": WF, **M.ERAS}
    for era, (a, b) in eras.items():
        cfg = M.strat.Cfg(n=mod.n, buffer=mod.buffer, vol_target=mod.vol_target)
        m = M.strat.simulate(cfg, a, b, score_override=sc, universe=U)
        o = M.strat.simulate(cfg, a, b, universe=U)
        # equal-weight buy & hold of lockbox names tradeable on day 1, and NIFTY
        P = book.panel()
        C = pd.DataFrame(P["cf"], index=P["dates"]).loc[a:b]
        first = np.flatnonzero(P["tradeable"][P["dates"].searchsorted(C.index[0])] & np.isfinite(C.iloc[0].to_numpy()) & U)
        ew = (C.iloc[:, first] / C.iloc[0, first]).ffill().mean(axis=1)
        nf = pd.Series(L["nifty"], index=L["dates"]).loc[a:b]
        def cg(e):
            yrs = (e.index[-1] - e.index[0]).days / 365.25
            return ((e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1) * 100, (e / e.cummax() - 1).min() * 100
        res[era] = {"model": M.strat.clean(m), "007": M.strat.clean(o), "ew_bh_cagr_dd": cg(ew), "nifty_cagr_dd": cg(nf)}
        if era == "wf_all":
            rnd = [M.strat.simulate(cfg, a, b, score_override=sc, universe=U, seed=s, swaps=m["_swaps"]) for s in range(50)]
            rc = np.array([x["cagr%"] for x in rnd])
            res[era]["random_selection"] = {"cagr_mean": rc.mean(), "p_cagr": float((rc >= m["cagr%"]).mean())}
        print(era, "model", {k: res[era]["model"][k] for k in ("cagr%", "maxdd%", "calmar", "sharpe")},
              "| 007", {k: res[era]["007"][k] for k in ("cagr%", "maxdd%", "calmar", "sharpe")},
              "| EW B&H", np.round(res[era]["ew_bh_cagr_dd"], 1), "| NIFTY", np.round(res[era]["nifty_cagr_dd"], 1), flush=True)
    print("random selection (lockbox, 2010-26):", res["wf_all"]["random_selection"])
    (OUT / f"LOCKBOX_{name}.json").write_text(json.dumps(res, indent=2, default=lambda x: round(float(x), 4)))


if __name__ == "__main__":
    {"dev": dev, "lockbox": lockbox}[sys.argv[1]](sys.argv[2])
