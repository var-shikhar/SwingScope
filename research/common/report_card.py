"""Standard report card for any weekly book run through strategies/008_momentum_improved/strat.py:
simulate() (RETEST_PLAN.md, skillset tool 1). Point the simulator at a panel first (u2.use(P)
or the default F&O panel), then:

    from report_card import card
    c = card("011", "combined_v1", bed="NSE F&O+U2", cfg=strat.Cfg(), score=scores, periods={"2010-26": (a, b)},
             index=nifty_series, cost=0.0015, cash_yield=0.04, out_dir=Path(...))

Sections: per-period metrics vs the index; random picks with the strategy's own swap counts
(p-values); costs x2; one-day delay; 5 random universe halves; rolling 3-year windows vs the
index; 12-month block bootstrap; deflated Sharpe against the PROJECT-WIDE trial ledger.
The main period (first key) is logged to research/TRIALS.csv unless log=False.
"""

import json
import math
import sys
from dataclasses import asdict, replace
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "strategies" / "008_momentum_improved"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import strat  # noqa: E402
import trials  # noqa: E402

N01 = NormalDist()


def series_stats(e: pd.Series) -> dict:
    e = e.dropna()
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    r = e.pct_change().dropna()
    return {"cagr%": ((e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1) * 100, "maxdd%": (e / e.cummax() - 1).min() * 100,
            "sharpe": r.mean() / r.std() * math.sqrt(252) if r.std() > 0 else float("nan")}


def deflated_sharpe(r: np.ndarray, n_trials: int, sr_trials_daily: np.ndarray) -> dict:
    """Bailey & Lopez de Prado (2014): P(true Sharpe > SR0), SR0 = expected max Sharpe of n_trials
    unskilled trials with the observed cross-trial Sharpe variance."""
    r = r[np.isfinite(r)]
    T, sd = len(r), r.std()
    sr = r.mean() / sd
    g3 = ((r - r.mean()) ** 3).mean() / sd ** 3
    g4 = ((r - r.mean()) ** 4).mean() / sd ** 4
    v = float(np.var(sr_trials_daily, ddof=1)) if len(sr_trials_daily) > 1 else 0.0
    gamma = 0.5772156649
    n = max(int(n_trials), 2)
    sr0 = math.sqrt(v) * ((1 - gamma) * N01.inv_cdf(1 - 1 / n) + gamma * N01.inv_cdf(1 - 1 / (n * math.e)))
    z = (sr - sr0) * math.sqrt(T - 1) / math.sqrt(max(1e-12, 1 - g3 * sr + (g4 - 1) / 4 * sr ** 2))
    return {"sharpe_annual": sr * math.sqrt(252), "sr0_annual": sr0 * math.sqrt(252), "p_true_sharpe_gt_sr0": N01.cdf(z),
            "n_trials": n, "days": T}


def _m(x: dict) -> dict:
    return {k: round(float(x[k]), 3) for k in ("cagr%", "maxdd%", "sharpe", "exposure%", "turnover_x_per_yr", "cost_drag%_per_yr")}


def card(strategy: str, name: str, bed: str, cfg, score: dict | None, periods: dict, index: pd.Series, cost: float,
         cash_yield: float, out_dir: Path, n_seeds: int = 50, halves: int = 5, universe: np.ndarray | None = None,
         log: bool = True) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    kw = dict(cost=cost, cash_yield=cash_yield, score_override=score, universe=universe)
    res = {"strategy": strategy, "name": name, "bed": bed, "cfg": asdict(cfg), "cost_per_side": cost, "cash_yield": cash_yield}
    main = next(iter(periods))
    for per, (a, b) in periods.items():
        m = strat.simulate(cfg, a, b, **kw)
        res[per] = {"strategy": _m(m), "index": {k: round(v, 3) for k, v in series_stats(index.loc[a:b]).items()}}
        if per == main:
            base = m
    a, b = periods[main]
    rnd = [strat.simulate(cfg, a, b, seed=s, swaps=base["_swaps"], **kw) for s in range(n_seeds)]
    rc, rs = np.array([x["cagr%"] for x in rnd]), np.array([x["sharpe"] for x in rnd])
    res["random_picks"] = {"cagr_mean": round(float(rc.mean()), 3), "sharpe_mean": round(float(rs.mean()), 3),
                           "cagr_p95": round(float(np.percentile(rc, 95)), 3),
                           "p_cagr": float((rc >= base["cagr%"]).mean()), "p_sharpe": float((rs >= base["sharpe"]).mean())}
    res["costs_x2"] = _m(strat.simulate(cfg, a, b, **{**kw, "cost": 2 * cost}))
    res["delay_1d"] = _m(strat.simulate(replace(cfg, delay=1), a, b, **kw))
    P = strat.book.panel()
    hs = []
    for i in range(halves):
        mask = np.random.default_rng(500 + i).random(len(P["syms"])) < 0.5
        row = {}
        for h, u in (("A", mask), ("B", ~mask)):
            uu = u if universe is None else (u & universe)
            mm = strat.simulate(cfg, a, b, **{**kw, "universe": uu})
            row[h] = {"cagr%": round(float(mm["cagr%"]), 3), "sharpe": round(float(mm["sharpe"]), 3), "maxdd%": round(float(mm["maxdd%"]), 3)}
        hs.append(row)
    res["universe_halves"] = hs
    eq = base["_eq"]
    ix = index.reindex(eq.index).ffill()
    me, mi = eq.resample("ME").last(), ix.resample("ME").last()
    roll = []
    for i in range(36, len(me)):
        s0, s1 = me.index[i - 36], me.index[i]
        seg, iseg = eq.loc[s0:s1], ix.loc[s0:s1]
        roll.append(((me.iloc[i] / me.iloc[i - 36]) ** (1 / 3) - 1, (mi.iloc[i] / mi.iloc[i - 36]) ** (1 / 3) - 1,
                     (seg / seg.cummax() - 1).min(), (iseg / iseg.cummax() - 1).min()))
    roll = np.array(roll) if roll else np.zeros((0, 4))
    res["rolling_3y"] = {"windows": len(roll), "share_cagr_gt_index": float((roll[:, 0] > roll[:, 1]).mean()) if len(roll) else None,
                         "share_dd_shallower": float((roll[:, 2] > roll[:, 3]).mean()) if len(roll) else None,
                         "worst_3y_cagr%": float(roll[:, 0].min() * 100) if len(roll) else None,
                         "index_worst_3y_cagr%": float(roll[:, 1].min() * 100) if len(roll) else None}
    mr, nr = me.pct_change().dropna().to_numpy(), mi.pct_change().dropna().to_numpy()
    rng, L, blk = np.random.default_rng(7), len(mr), 12
    cg, ng = [], []
    for _ in range(2000):
        ix_ = np.concatenate([np.arange(s, s + blk) for s in rng.integers(0, max(1, L - blk), size=L // blk + 1)])[:L]
        cg.append(np.prod(1 + mr[ix_]) ** (12 / L) - 1)
        ng.append(np.prod(1 + nr[ix_]) ** (12 / L) - 1)
    cg, ng = np.array(cg), np.array(ng)
    res["bootstrap"] = {"p_cagr_pos": float((cg > 0).mean()), "p_cagr_gt_index": float((cg > ng).mean()),
                        "cagr_p05%": float(np.percentile(cg, 5) * 100), "cagr_median%": float(np.median(cg) * 100)}
    if log:
        s = res[main]["strategy"]
        trials.log(strategy, name, bed, main, s["sharpe"], s["cagr%"], s["maxdd%"], note="report_card")
    res["deflated_sharpe"] = deflated_sharpe(eq.pct_change().dropna().to_numpy(), trials.n_trials(), trials.daily_sharpes().to_numpy())
    (out_dir / f"card_{name}.json").write_text(json.dumps(res, indent=1, default=float))
    (out_dir / f"card_{name}.md").write_text(to_md(res, main))
    return res


def to_md(res: dict, main: str) -> str:
    s, i = res[main]["strategy"], res[main]["index"]
    rp, ds = res["random_picks"], res["deflated_sharpe"]
    lines = [f"# Report card: {res['strategy']} / {res['name']} ({res['bed']}, {main})", "",
             "| | CAGR | Max DD | Sharpe |", "|---|---|---|---|",
             f"| Strategy | {s['cagr%']:.1f}% | {s['maxdd%']:.1f}% | {s['sharpe']:.2f} |",
             f"| Index | {i['cagr%']:.1f}% | {i['maxdd%']:.1f}% | {i['sharpe']:.2f} |",
             f"| Random picks, same overlay and swaps (mean of seeds) | {rp['cagr_mean']:.1f}% | | {rp['sharpe_mean']:.2f} |",
             f"| Costs ×2 | {res['costs_x2']['cagr%']:.1f}% | {res['costs_x2']['maxdd%']:.1f}% | {res['costs_x2']['sharpe']:.2f} |",
             f"| One-day delay | {res['delay_1d']['cagr%']:.1f}% | {res['delay_1d']['maxdd%']:.1f}% | {res['delay_1d']['sharpe']:.2f} |",
             "", f"- p vs random picks: CAGR {rp['p_cagr']:.2f}, Sharpe {rp['p_sharpe']:.2f}",
             f"- Universe halves (Sharpe A/B): " + ", ".join(f"{h['A']['sharpe']:.2f}/{h['B']['sharpe']:.2f}" for h in res["universe_halves"]),
             f"- Rolling 3y: CAGR > index in {res['rolling_3y']['share_cagr_gt_index']:.0%}, DD shallower in "
             f"{res['rolling_3y']['share_dd_shallower']:.0%} of {res['rolling_3y']['windows']} windows",
             f"- Bootstrap: P(CAGR > 0) {res['bootstrap']['p_cagr_pos']:.0%}, P(CAGR > index) {res['bootstrap']['p_cagr_gt_index']:.0%}, "
             f"5th pct CAGR {res['bootstrap']['cagr_p05%']:.1f}%",
             f"- Deflated Sharpe (project-wide {ds['n_trials']} trials): P(true Sharpe > {ds['sr0_annual']:.2f}) = "
             f"{ds['p_true_sharpe_gt_sr0']:.1%}", ""]
    return "\n".join(lines)
