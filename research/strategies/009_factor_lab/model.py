"""Strategy 009: walk-forward multi-factor model inside 007's risk-managed weekly book.

Every year Y (2010 -> latest) the model is fit ONLY on weeks whose targets were
fully realised before 1 Jan Y, on DEV symbols (lockbox excluded), then used to
score stocks during Y. The traded book (top N, 2N buffer, NIFTY trend x 15% vol
target, 4% on cash, cash costs) is 007's, so any gain comes from the score.

Every evaluated variant is appended to out/trials.csv (for the deflated Sharpe).

    research/.venv/bin/python research/strategies/009_factor_lab/model.py trial <name>
    research/.venv/bin/python research/strategies/009_factor_lab/model.py lockbox <name>   # ONCE, at the end
"""

import json
import pickle
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "strategies" / "008_momentum_improved"))
import factors  # noqa: E402
import labdata  # noqa: E402
import strat  # noqa: E402

OUT = HERE / "out"
WF_START = 2010
ERAS = {"2010-12": ("2010-01-01", "2012-12-31"), "2013-18": ("2013-01-01", "2018-12-31"), "2019-26": ("2019-01-01", "2026-12-31")}


@dataclass
class Model:
    name: str
    method: str = "icw"  # icw (IC-information-ratio weights) | ridge | fixed
    horizon: int = 4  # weeks of the target used for fitting
    t_min: float = 2.0  # icw: keep features whose past IC t-stat exceeds this
    feats: list = field(default_factory=list)  # empty = all
    fixed: dict = field(default_factory=dict)  # method=fixed: feature -> weight
    ridge: float = 10.0
    n: int = 10
    buffer: float = 2.0
    vol_target: float = 0.15


_C = {}


def data():
    if not _C:
        L = labdata.lab()
        F = factors.compute(L)
        sd = factors.signal_days(L)
        _C.update(L=L, F=F, sd=sd, dates=L["dates"][sd])
        for hz in (1, 4):
            cache = labdata.DATA / f"s009_ic_h{hz}.pkl"
            if cache.exists():
                _C[f"ic{hz}"] = pickle.loads(cache.read_bytes())
            else:
                y = factors.targets(L, hz)
                m = factors.eligible(L, dev=True)
                ic = {k: factors.rank_ic(x, y, m) for k, x in F.items()}
                cache.write_bytes(pickle.dumps(ic))
                _C[f"ic{hz}"] = ic
            _C[f"y{hz}"] = factors.targets(L, hz)
    return _C


def ranks(x: np.ndarray, m: np.ndarray) -> np.ndarray:
    """Cross-sectional percentile rank among eligible names, centred (-0.5..0.5); missing -> 0."""
    out = np.zeros_like(x, dtype="float64")
    for i in range(len(x)):
        ok = m[i] & np.isfinite(x[i])
        if ok.sum() > 1:
            out[i, ok] = pd.Series(x[i, ok]).rank(pct=True).to_numpy() - 0.5
    return out


def fit_weights(mod: Model, year: int, R: dict, m_dev: np.ndarray) -> dict:
    C = data()
    dates = C["dates"]
    cutoff = pd.Timestamp(f"{year}-01-01") - pd.Timedelta(weeks=mod.horizon + 1)
    past = dates < cutoff
    names = mod.feats or list(C["F"])
    if mod.method == "fixed":
        return mod.fixed
    if mod.method == "icw":
        w = {}
        for k in names:
            s = C[f"ic{mod.horizon}"][k][past]
            if mod.horizon > 1:
                s = s[::mod.horizon]
            s = s[np.isfinite(s)]
            if len(s) < 26:
                continue
            t = s.mean() / (s.std() / np.sqrt(len(s)))
            if abs(t) >= mod.t_min:
                w[k] = float(s.mean() / s.std())
        return w
    # ridge on centred ranks, pooled over past weeks (every horizon-th week: non-overlapping)
    y = C[f"y{mod.horizon}"]
    idx = np.flatnonzero(past)[::mod.horizon]
    X, Y = [], []
    for i in idx:
        ok = m_dev[i] & np.isfinite(y[i])
        if ok.sum() < 20:
            continue
        yr = pd.Series(y[i, ok]).rank(pct=True).to_numpy() - 0.5
        X.append(np.column_stack([R[k][i, ok] for k in names]))
        Y.append(yr)
    X, Y = np.vstack(X), np.concatenate(Y)
    beta = np.linalg.solve(X.T @ X + mod.ridge * len(names) * np.eye(len(names)) * X.shape[0] / 1000, X.T @ Y)
    return dict(zip(names, beta.tolist()))


def scores(mod: Model, universe: np.ndarray) -> tuple[dict, dict]:
    """Walk-forward scores keyed by the DAILY index of each signal day, for the given universe."""
    C = data()
    L, F, sd, dates = C["L"], C["F"], C["sd"], C["dates"]
    elig = L["tradeable"][sd] & ~L["flagged"][sd] & np.isfinite(L["close"][sd]) & universe[None, :]
    m_dev = L["tradeable"][sd] & ~L["flagged"][sd] & np.isfinite(L["close"][sd]) & ~L["lockbox"][None, :]
    names = mod.feats or list(F)
    if mod.method == "fixed":
        names = list(mod.fixed)
    R_univ = {k: ranks(F[k], elig) for k in names}
    R_dev = R_univ if not universe.any() or np.array_equal(universe, ~L["lockbox"]) else {k: ranks(F[k], m_dev) for k in names}
    out, wlog = {}, {}
    for year in range(WF_START, dates[-1].year + 1):
        w = fit_weights(mod, year, R_dev, m_dev)
        wlog[year] = w
        rows = np.flatnonzero(dates.year == year)
        for i in rows:
            s = np.zeros(elig.shape[1])
            for k, wk in w.items():
                s += wk * R_univ[k][i]
            s[~elig[i]] = np.nan
            if not w:
                s[:] = np.nan
            out[int(sd[i])] = s
    return out, wlog


def evaluate(mod: Model, universe: np.ndarray, tag: str) -> dict:
    sc, wlog = scores(mod, universe)
    cfg = strat.Cfg(n=mod.n, buffer=mod.buffer, vol_target=mod.vol_target)
    res = {"model": asdict(mod), "universe": tag}
    eras = {"wf_all": (f"{WF_START}-01-01", "2026-12-31"), **ERAS}
    for era, (a, b) in eras.items():
        m = strat.simulate(cfg, a, b, score_override=sc, universe=universe)
        base = strat.simulate(cfg, a, b, universe=universe)  # 007 (radj) on the same universe
        res[era] = {"cagr%": m["cagr%"], "maxdd%": m["maxdd%"], "calmar": m["calmar"], "sharpe": m["sharpe"],
                    "turnover": m["turnover_x_per_yr"], "007_cagr%": base["cagr%"], "007_maxdd%": base["maxdd%"],
                    "007_calmar": base["calmar"], "007_sharpe": base["sharpe"]}
        if era == "wf_all":
            res["_eq"], res["_eq007"] = m["_eq"], base["_eq"]
    res["weights_last"] = wlog[max(wlog)]
    res["weights_first"] = wlog[min(wlog)]
    return res


def log_trial(res: dict):
    row = {"name": res["model"]["name"], "universe": res["universe"], "model": json.dumps(res["model"])}
    for era in ("wf_all", *ERAS):
        for k, v in res[era].items():
            row[f"{era}_{k}"] = v
    f = OUT / "trials.csv"
    df = pd.concat([pd.read_csv(f), pd.DataFrame([row])]) if f.exists() else pd.DataFrame([row])
    df.to_csv(f, index=False)


def show(res: dict):
    print(f"== {res['model']['name']} [{res['universe']}]")
    for era in ("wf_all", *ERAS):
        r = res[era]
        print(f"  {era:8s} model CAGR {r['cagr%']:6.1f}% DD {r['maxdd%']:6.1f}% calmar {r['calmar']:.2f} sharpe {r['sharpe']:.2f} "
              f"turnover {r['turnover']:.1f}x | 007 CAGR {r['007_cagr%']:6.1f}% DD {r['007_maxdd%']:6.1f}% calmar {r['007_calmar']:.2f} "
              f"sharpe {r['007_sharpe']:.2f}")
    print("  weights (last fit):", {k: round(v, 3) for k, v in sorted(res["weights_last"].items(), key=lambda x: -abs(x[1]))})


MODELS = {
    "icw_h4": Model("icw_h4", "icw", 4, 2.0),
    "icw_h1": Model("icw_h1", "icw", 1, 2.0),
    "ridge_h4": Model("ridge_h4", "ridge", 4),
    "ridge_h1": Model("ridge_h1", "ridge", 1),
    # round 2: built on the measured mechanism (Lou, Polk & Skouras tug of war) + reversal timing
    "tug": Model("tug", "fixed", fixed={"intraday_252": 1.0, "overnight_252": -1.0}),
    "tug_radj": Model("tug_radj", "fixed", fixed={"intraday_252": 1.0, "overnight_252": -1.0, "radj": 1.0}),
    "tug_radj_rev": Model("tug_radj_rev", "fixed", fixed={"intraday_252": 1.0, "overnight_252": -1.0, "radj": 1.0,
                                                          "rev_1w": 0.5, "week_close_loc": 0.5}),
    "icw_h4_t3": Model("icw_h4_t3", "icw", 4, 3.0),
    # round 3 (selection rule fixed before running: best wf_all Sharpe among models beating 007's calmar in all 3 eras)
    "tug_radj_vt20": Model("tug_radj_vt20", "fixed", fixed={"intraday_252": 1.0, "overnight_252": -1.0, "radj": 1.0}, vol_target=0.20),
    "tug_radj_n15": Model("tug_radj_n15", "fixed", fixed={"intraday_252": 1.0, "overnight_252": -1.0, "radj": 1.0}, n=15),
    "tug_radj_idio": Model("tug_radj_idio", "fixed", fixed={"intraday_252": 1.0, "overnight_252": -1.0, "radj": 1.0,
                                                            "low_idio_63": 1.0}),
}


if __name__ == "__main__":
    cmd, name = sys.argv[1], sys.argv[2]
    mod = MODELS[name]
    L = data()["L"]
    if cmd == "trial":
        res = evaluate(mod, ~L["lockbox"], "dev")
        log_trial(res)
        show(res)
    elif cmd == "lockbox":
        res = evaluate(mod, L["lockbox"], "LOCKBOX")
        log_trial(res)
        show(res)
        (OUT / f"lockbox_{name}.json").write_text(json.dumps({k: v for k, v in res.items() if not k.startswith("_")},
                                                             indent=2, default=float))
