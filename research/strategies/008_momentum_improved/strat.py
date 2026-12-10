"""Strategy 008 (spec.md): 007's momentum swing book plus published refinements.

    research/.venv/bin/python research/strategies/008_momentum_improved/strat.py check     # base == 007
    research/.venv/bin/python research/strategies/008_momentum_improved/strat.py select    # in-sample gate, I1..I8
    research/.venv/bin/python research/strategies/008_momentum_improved/strat.py final     # out-of-sample ONCE
    research/.venv/bin/python research/strategies/008_momentum_improved/strat.py robust    # robustness battery
"""

import json
import pickle
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "strategies" / "007_risk_managed_swing"))
sys.path.insert(0, str(ROOT / "strategies" / "002_trap_pullback_wholesale"))
sys.path.insert(0, str(ROOT / "common"))
import book  # noqa: E402  (007: panel, metrics, benchmarks)

OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
COST = book.COST
HALVES = {"h1": ("2006-01-01", "2012-12-31"), "h2": ("2013-01-01", "2018-12-31")}
PER = {**book.PER, **HALVES, "all": ("2006-01-01", "2026-12-31")}
CASH = 0.04
N_SEEDS = 50


@dataclass(frozen=True)
class Cfg:
    score: str = "radj"  # radj | clenow | resid | fip
    n: int = 10
    buffer: float = 2.0
    weight: str = "eq"  # eq | invvol
    stock_trend: bool = False  # I5
    gap_filter: bool = False  # I6
    regime: str = "nifty"  # nifty | breadth  (I7)
    lowvol: bool = False  # I8
    vol_target: float = 0.15
    vol_win: int = 63
    trend_sma: int = 200
    review_weeks: int = 1
    delay: int = 0  # robustness: extra days between signal and execution
    sector_cap: int = 0  # 010 R2: max names per industry when adding (0 = off); needs P["sector"]
    hedge: bool = False  # 010 R1: when the trend switch is off, keep the book and short NIFTY futures (beta 1)


CANDIDATES = {"I1": dict(score="clenow"), "I2": dict(score="resid"), "I3": dict(score="fip"), "I4": dict(weight="invvol"),
              "I5": dict(stock_trend=True), "I6": dict(gap_filter=True), "I7": dict(regime="breadth"), "I8": dict(lowvol=True)}


# --- extra features --------------------------------------------------------------------------------------------------

_F = {}


def feats() -> dict:
    if _F:
        return _F
    cache = book.DATA / "s008_feats.pkl"
    if cache.exists():
        _F.update(pickle.loads(cache.read_bytes()))
        return _F
    import data  # noqa: PLC0415

    P = book.panel()
    cf = pd.DataFrame(P["cf"], index=P["dates"])
    r = cf.pct_change(fill_method=None)
    F = {}
    # I1 Clenow: 90-day regression of log price on time; slope annualised x R^2
    y = np.log(cf)
    t = pd.Series(np.arange(len(cf), dtype=float), index=cf.index)
    w = 90
    my = y.rolling(w, min_periods=w).mean()
    mty = y.mul(t, axis=0).rolling(w, min_periods=w).mean()
    mt = t.rolling(w).mean()
    cov = mty.sub(my.mul(mt, axis=0))
    vt = (w * w - 1) / 12.0
    vy = y.rolling(w, min_periods=w).var(ddof=0)
    slope = cov / vt
    r2 = (cov ** 2) / (vt * vy)
    F["clenow"] = ((np.exp(slope * 252) - 1) * r2).to_numpy()
    # I2 residual momentum vs NIFTY
    nifty = data.bars("NIFTY50")["close"]
    nifty.index = pd.DatetimeIndex(nifty.index).normalize()
    rm = nifty.reindex(cf.index.union(nifty.index)).ffill().pct_change().reindex(cf.index)
    var_m = rm.rolling(252, min_periods=200).var()
    cov_im = r.apply(lambda c: c.rolling(252, min_periods=200).cov(rm))
    beta = cov_im.div(var_m, axis=0)
    e = r.sub(beta.mul(rm, axis=0))
    es = e.shift(21)
    F["resid"] = (es.rolling(231, min_periods=180).sum() / es.rolling(231, min_periods=180).std()).to_numpy()
    # I3 information discreteness (frog in the pan), 252 days skipping 5
    rs = r.shift(5)
    pos = (rs > 0).astype(float).where(rs.notna()).rolling(247, min_periods=200).mean()
    neg = (rs < 0).astype(float).where(rs.notna()).rolling(247, min_periods=200).mean()
    ret = cf.shift(5) / cf.shift(252) - 1
    F["id"] = (np.sign(ret) * (neg - pos)).to_numpy()
    # I4 / I8 volatility
    F["vol63"] = (r.rolling(63, min_periods=50).std() * np.sqrt(252)).to_numpy()
    F["vol252"] = (r.rolling(252, min_periods=200).std() * np.sqrt(252)).to_numpy()
    # I5 SMA100, I6 gaps
    F["sma100"] = cf.rolling(100).mean().to_numpy()
    F["gap90"] = (r.abs().rolling(90, min_periods=60).max() > 0.15).to_numpy()
    # I7 breadth among tradeable names
    above = (cf.to_numpy() > P["sma200"]) & P["tradeable"]
    F["breadth_up"] = above.sum(1) / np.maximum(P["tradeable"].sum(1), 1) > 0.5
    cache.write_bytes(pickle.dumps(F, protocol=pickle.HIGHEST_PROTOCOL))
    _F.update(F)
    return _F


def pct_rank(x: np.ndarray, idx: np.ndarray) -> np.ndarray:
    out = np.full(len(x), np.nan)
    v = x[idx]
    out[idx] = pd.Series(v).rank(pct=True).to_numpy()
    return out


# --- simulation (007's sim_A, generalised) -----------------------------------------------------------------------------

def simulate(cfg: Cfg, start: str, end: str, cost: float = COST["cash"], cash_yield: float = CASH,
             seed: int | None = None, swaps: dict | None = None, universe: np.ndarray | None = None,
             score_override: dict | None = None) -> dict:
    P, F = book.panel(), feats()
    dates = P["dates"]
    i0, i1 = dates.searchsorted(pd.Timestamp(start)), dates.searchsorted(pd.Timestamp(end), side="right")
    O, C, cf = P["open"], P["close"], P["cf"]
    S = len(P["syms"])
    rng = np.random.default_rng(seed) if seed is not None else None
    week = P["week"]
    up = P[f"nifty_up{cfg.trend_sma}"] if cfg.regime == "nifty" else F["breadth_up"]
    val = np.zeros(S)
    cash = 1.0
    names: list[int] = []
    weights: dict[int, float] = {}
    g_last = 0.0
    shadow, eq_curve, expo = [], [], []
    traded = costs = 0.0
    queue = []  # (exec_day, names, g, weights, hedge_on)
    hedge_n, hedge_on = 0.0, False
    if cfg.hedge:
        if "nifty" not in P:
            import data  # noqa: PLC0415

            nf = data.bars("NIFTY50")["close"]
            nf.index = pd.DatetimeIndex(nf.index).normalize()
            P["nifty"] = nf.reindex(dates.union(nf.index)).ffill().reindex(dates).to_numpy()
        rn = np.r_[0.0, P["nifty"][1:] / P["nifty"][:-1] - 1]
    review_count = 0
    swap_log = {}
    for d in range(i0, i1):
        po = O[d]
        prev_c = cf[d - 1]
        pending = None
        if queue and queue[0][0] == d:
            pending = queue.pop(0)[1:]
        if pending is not None:
            val *= np.where(np.isfinite(po) & np.isfinite(prev_c) & (prev_c > 0), po / prev_c, 1.0)
            new_names, g, wts, hedge_on = pending
            eq = cash + val.sum()
            before = val.copy()
            keep = set(new_names)
            for s in np.flatnonzero(val > 0):
                if s not in keep:
                    cash += val[s]
                    val[s] = 0.0
            if abs(g - g_last) > 0.1 or (g > 0 and g_last == 0):
                for s in new_names:
                    tgt = g * eq * wts[s]
                    cash -= tgt - val[s]
                    val[s] = tgt
                g_last = g
            elif g_last > 0:
                for s in new_names:
                    if val[s] == 0 and cash > 1e-9:
                        amt = min(g_last * eq * wts[s], cash)
                        val[s] = amt
                        cash -= amt
            tv = np.abs(val - before).sum()
            cash -= tv * cost
            traded += tv
            costs += tv * cost
            names = list(new_names)
            if cfg.hedge:
                tgt_h = -val.sum() if hedge_on else 0.0
                hc = abs(tgt_h - hedge_n) * COST["fut"]
                cash -= hc
                costs += hc
                hedge_n = tgt_h
            ratio = np.where(np.isfinite(C[d]) & np.isfinite(po) & (po > 0), C[d] / po, 1.0)
        else:
            ratio = np.where(np.isfinite(cf[d]) & np.isfinite(prev_c) & (prev_c > 0) & np.isfinite(C[d]), cf[d] / prev_c, 1.0)
        val *= ratio
        cash *= 1 + cash_yield / 252
        if cfg.hedge and hedge_n:
            cash += hedge_n * rn[d]
            hedge_n *= 1 + rn[d]
        if names:
            rr = cf[d, names] / cf[d - 1, names] - 1
            shadow.append(float(np.nanmean(rr)) if np.isfinite(rr).any() else 0.0)
        else:
            shadow.append(0.0)
        eq = cash + val.sum()
        eq_curve.append(eq)
        expo.append(val.sum() / eq if eq > 0 else 0)
        last_of_week = d + 1 >= len(dates) or week[d + 1] != week[d]
        if not (last_of_week and d + 1 + cfg.delay < i1):
            continue
        review_count += 1
        if (review_count - 1) % cfg.review_weeks:
            continue
        with np.errstate(invalid="ignore"):
            elig = P["tradeable"][d] & ~P["flagged"][d] & np.isfinite(C[d])
            if universe is not None:
                elig &= universe
            if cfg.stock_trend:
                elig &= cf[d] > F["sma100"][d]
            if cfg.gap_filter:
                elig &= ~F["gap90"][d]
            if cfg.lowvol:
                v = F["vol252"][d]
                ok = elig & np.isfinite(v)
                if ok.any():
                    elig &= ~(v > np.nanpercentile(v[ok], 80))
        if swaps is not None:
            idx = np.flatnonzero(elig)
            still = [s for s in names if elig[s]]
            k = swaps.get(review_count, 0)
            drop = max(0, k - (len(names) - len(still)))
            if drop and still:
                out_ = set(rng.choice(still, size=min(drop, len(still)), replace=False))
                still = [s for s in still if s not in out_]
            pool = np.setdiff1d(idx, still)
            add = list(rng.choice(pool, size=min(cfg.n - len(still), len(pool)), replace=False)) if len(pool) else []
            new = still + add
        else:
            if score_override is not None:  # 009: externally supplied score for day d (NaN = not rankable)
                sc = score_override.get(d, np.full(S, np.nan))
            elif cfg.score == "fip":
                base_idx = np.flatnonzero(elig & np.isfinite(P["radj"][d]) & np.isfinite(F["id"][d]))
                sc = (pct_rank(P["radj"][d], base_idx) + pct_rank(-F["id"][d], base_idx)) / 2
            else:
                sc = P["radj"][d] if cfg.score == "radj" else F[cfg.score][d]
            elig2 = elig & np.isfinite(sc)
            idx = np.flatnonzero(elig2)
            order = idx[np.argsort(-sc[idx], kind="stable")]
            rank = {s: r for r, s in enumerate(order)}
            kept = [s for s in names if rank.get(s, 10 ** 9) < cfg.buffer * cfg.n]
            if cfg.sector_cap:
                sec = P["sector"]
                cnt = {}
                for s in kept:
                    if sec[s] >= 0:
                        cnt[sec[s]] = cnt.get(sec[s], 0) + 1
                new = list(kept)
                for s in order:
                    if len(new) >= cfg.n:
                        break
                    if s in kept:
                        continue
                    if sec[s] >= 0 and cnt.get(sec[s], 0) >= cfg.sector_cap:
                        continue
                    new.append(s)
                    if sec[s] >= 0:
                        cnt[sec[s]] = cnt.get(sec[s], 0) + 1
            else:
                new = kept + [s for s in order if s not in kept][: cfg.n - len(kept)]
        swap_log[review_count] = len(set(new) - set(names))
        if cfg.weight == "invvol":
            iv = np.array([1 / F["vol63"][d, s] if np.isfinite(F["vol63"][d, s]) and F["vol63"][d, s] > 0 else np.nan
                           for s in new])
            iv = np.where(np.isfinite(iv), iv, np.nanmean(iv) if np.isfinite(iv).any() else 1.0)
            wts = {s: float(w) * len(new) / cfg.n for s, w in zip(new, iv / iv.sum())} if len(new) else {}
        else:
            wts = {s: 1.0 / cfg.n for s in new}
        g = 1.0 if (up[d] or cfg.hedge) else 0.0
        h_on = bool(cfg.hedge and not up[d])
        hist = np.array(shadow[-cfg.vol_win:])
        sig = hist.std() * np.sqrt(252) if len(hist) >= 20 else np.nan
        g *= min(1.0, cfg.vol_target / sig) if np.isfinite(sig) and sig > 0 else 1.0
        queue.append((d + 1 + cfg.delay, new, g, wts, h_on))
    eqs = pd.Series(eq_curve, index=dates[i0:i1])
    out = book.metrics(eqs, float(np.mean(expo)), traded, costs)
    out["_swaps"] = swap_log
    eq = cash + val.sum()
    out["_book"] = {"asof": dates[i1 - 1], "weights": {P["syms"][s]: val[s] / eq for s in np.flatnonzero(val > 0)},
                    "pending": [{"exec_in_days": q[0] - (i1 - 1), "names": [P["syms"][s] for s in q[1]], "g": q[2]}
                                for q in queue]}
    return out


def run(cfg: Cfg, per: str, **kw) -> dict:
    return simulate(cfg, *PER[per], **kw)


def clean(d: dict) -> dict:
    return {k: (round(float(v), 4) if isinstance(v, (float, np.floating)) else v) for k, v in d.items() if not k.startswith("_")}


# --- commands -----------------------------------------------------------------------------------------------------------

def check():
    """The base config with cash at 0% must reproduce 007 exactly."""
    c7 = book.load_chosen()
    for per in ("is", "oos"):
        a = book.clean(book.sim(c7, per))
        b = clean(run(Cfg(), per, cash_yield=0.0))
        print(per, "007:", round(a["cagr%"], 4), round(a["maxdd%"], 4), "| 008 base:", round(b["cagr%"], 4), round(b["maxdd%"], 4))
        assert abs(a["cagr%"] - b["cagr%"]) < 1e-3 and abs(a["maxdd%"] - b["maxdd%"]) < 1e-3


def gate_row(cfg: Cfg) -> dict:
    r = {}
    for per in ("h1", "h2", "is"):
        m = run(cfg, per)
        r.update({f"{per}_calmar": m["calmar"], f"{per}_cagr%": m["cagr%"], f"{per}_maxdd%": m["maxdd%"], f"{per}_sharpe": m["sharpe"]})
    return r


def passes(r: dict, base: dict) -> bool:
    return r["h1_calmar"] > base["h1_calmar"] and r["h2_calmar"] > base["h2_calmar"] and r["is_sharpe"] > base["is_sharpe"]


def select():
    base_cfg = Cfg()
    base = gate_row(base_cfg)
    rows = [{"id": "base", **base, "pass": None}]
    print("base", {k: round(v, 3) for k, v in base.items()}, flush=True)
    res = {}
    for cid, ch in CANDIDATES.items():
        r = gate_row(replace(base_cfg, **ch))
        res[cid] = r
        ok = passes(r, base)
        rows.append({"id": cid, **r, "pass": ok})
        print(cid, ch, {k: round(v, 3) for k, v in r.items()}, "PASS" if ok else "fail", flush=True)
    kept = [c for c in CANDIDATES if rows[[x["id"] for x in rows].index(c)]["pass"]]
    scores = [c for c in kept if "score" in CANDIDATES[c]]
    if len(scores) > 1:
        best = max(scores, key=lambda c: res[c]["is_calmar"])
        kept = [c for c in kept if c not in scores or c == best]
    trail = []
    while kept:
        cfg = replace(base_cfg, **{k: v for c in kept for k, v in CANDIDATES[c].items()})
        r = gate_row(cfg)
        ok = passes(r, base)
        trail.append({"kept": list(kept), **r, "pass": ok})
        print("combined", kept, {k: round(v, 3) for k, v in r.items()}, "PASS" if ok else "fail", flush=True)
        if ok:
            break
        kept.remove(min(kept, key=lambda c: res[c]["is_calmar"] - base["is_calmar"]))
    final_cfg = replace(base_cfg, **{k: v for c in kept for k, v in CANDIDATES[c].items()})
    pd.DataFrame(rows).to_csv(OUT / "gate.csv", index=False)
    (OUT / "chosen.json").write_text(json.dumps({**asdict(final_cfg), "kept": kept, "combine_trail": trail}, indent=2,
                                                default=float))
    print("CHOSEN:", kept, asdict(final_cfg))


def load_chosen() -> Cfg:
    d = json.loads((OUT / "chosen.json").read_text())
    return Cfg(**{k: v for k, v in d.items() if k in Cfg.__dataclass_fields__})


def bench(per: str) -> dict:
    return {k: float(v) for k, v in book.bench(per).items()}


def final():
    cfg = load_chosen()
    res = {"cfg": asdict(cfg)}
    for per in ("is", "oos"):
        r = {"benchmarks": bench(per)}
        m = run(cfg, per)
        r["008"] = clean(m)
        r["008_cash0"] = clean(run(cfg, per, cash_yield=0.0))
        r["008_fut_costs"] = clean(run(cfg, per, cost=COST["fut"]))
        r["007_cash4"] = clean(run(Cfg(), per))
        r["by_year"] = book.by_year(m["_eq"])
        m["_eq"].to_csv(OUT / f"equity_{per}.csv")
        rnd = [run(cfg, per, seed=s, swaps=m["_swaps"]) for s in range(N_SEEDS)]
        rc = np.array([x["cagr%"] for x in rnd])
        rk = np.array([x["calmar"] for x in rnd])
        r["random_selection"] = {"cagr_mean": rc.mean(), "cagr_p05": np.percentile(rc, 5), "cagr_p95": np.percentile(rc, 95),
                                 "calmar_mean": rk.mean(), "p_cagr": float(np.mean(rc >= m["cagr%"])),
                                 "p_calmar": float(np.mean(rk >= m["calmar"]))}
        res[per] = r
        print(per, "008", r["008"], "\n   007", r["007_cash4"], "\n   random", {k: round(float(v), 3) for k, v in r["random_selection"].items()},
              "\n   bench", {k: round(v, 2) for k, v in r["benchmarks"].items()}, flush=True)
    (OUT / "eval.json").write_text(json.dumps(res, indent=2, default=lambda x: round(float(x), 4)))


def robust():
    import data  # noqa: PLC0415

    which = sys.argv[2] if len(sys.argv) > 2 else "008"
    cfg = Cfg() if which == "007" else load_chosen()
    P = book.panel()
    out = {}
    # 1-2 costs x2, delay
    for name, kw, c in (("costs_x2", {"cost": 0.003}, cfg), ("delay_1d", {}, replace(cfg, delay=1))):
        out[name] = {per: clean(run(c, per, **kw)) for per in ("is", "oos")}
        print(name, {p: (v["cagr%"], v["maxdd%"], v["calmar"]) for p, v in out[name].items()}, flush=True)
    # 3 universe halves
    halves = []
    for split in range(5):
        rng = np.random.default_rng(100 + split)
        mask = rng.random(len(P["syms"])) < 0.5
        row = {"split": split}
        for h, u in (("A", mask), ("B", ~mask)):
            for per in ("is", "oos"):
                m = run(cfg, per, universe=u)
                row[f"{h}_{per}_cagr%"], row[f"{h}_{per}_calmar"] = m["cagr%"], m["calmar"]
        halves.append(row)
        print("universe split", {k: round(v, 3) for k, v in row.items()}, flush=True)
    out["universe_halves"] = halves
    # 4 rolling 3-year windows and 5 bootstrap, on the whole history
    m = run(cfg, "all")
    eq = m["_eq"]
    nifty = data.bars("NIFTY50")["close"]
    nifty.index = pd.DatetimeIndex(nifty.index).normalize()
    nifty = nifty.reindex(eq.index).ffill()
    me, mn = eq.resample("ME").last(), nifty.resample("ME").last()
    win = 36
    roll = []
    for i in range(win, len(me)):
        a, b = me.iloc[i - win], me.iloc[i]
        na, nb = mn.iloc[i - win], mn.iloc[i]
        seg = eq.loc[me.index[i - win]:me.index[i]]
        nseg = nifty.loc[me.index[i - win]:me.index[i]]
        roll.append({"end": str(me.index[i].date()), "cagr": (b / a) ** (1 / 3) - 1, "nifty_cagr": (nb / na) ** (1 / 3) - 1,
                     "dd": (seg / seg.cummax() - 1).min(), "nifty_dd": (nseg / nseg.cummax() - 1).min()})
    roll = pd.DataFrame(roll)
    out["rolling_3y"] = {"windows": len(roll), "share_cagr_gt_nifty": float((roll.cagr > roll.nifty_cagr).mean()),
                         "share_dd_shallower": float((roll.dd > roll.nifty_dd).mean()),
                         "share_cagr_positive": float((roll.cagr > 0).mean()), "worst_3y_cagr": float(roll.cagr.min()),
                         "nifty_worst_3y_cagr": float(roll.nifty_cagr.min())}
    print("rolling 3y", out["rolling_3y"], flush=True)
    mr = me.pct_change().dropna().to_numpy()
    nr = mn.pct_change().dropna().to_numpy()
    rng = np.random.default_rng(7)
    B, blk, L = 2000, 12, len(mr)
    cg, ng = [], []
    for _ in range(B):
        starts = rng.integers(0, L - blk, size=L // blk + 1)
        ix = np.concatenate([np.arange(s, s + blk) for s in starts])[:L]
        cg.append(np.prod(1 + mr[ix]) ** (12 / L) - 1)
        ng.append(np.prod(1 + nr[ix]) ** (12 / L) - 1)
    cg, ng = np.array(cg), np.array(ng)
    out["bootstrap"] = {"p_cagr_pos": float((cg > 0).mean()), "p_cagr_gt_nifty_same_draw": float((cg > ng).mean()),
                        "cagr_p05": float(np.percentile(cg, 5)), "cagr_median": float(np.median(cg))}
    print("bootstrap", out["bootstrap"], flush=True)
    # 6 one-step sensitivity
    sens = []
    for name, c in [("base", cfg), ("n=15", replace(cfg, n=15)), ("n=7", replace(cfg, n=7)), ("buffer=1.5", replace(cfg, buffer=1.5)),
                    ("buffer=3", replace(cfg, buffer=3.0)), ("vol_target=0.12", replace(cfg, vol_target=0.12)),
                    ("vol_target=0.20", replace(cfg, vol_target=0.20)), ("vol_win=42", replace(cfg, vol_win=42)),
                    ("vol_win=126", replace(cfg, vol_win=126)), ("trend_sma=150", replace(cfg, trend_sma=150)),
                    ("trend_sma=250", replace(cfg, trend_sma=250)), ("review=2w", replace(cfg, review_weeks=2))]:
        row = {"variant": name}
        for per in ("is", "oos"):
            m = run(c, per)
            row.update({f"{per}_cagr%": m["cagr%"], f"{per}_maxdd%": m["maxdd%"], f"{per}_calmar": m["calmar"]})
        sens.append(row)
        print("sens", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()}, flush=True)
    out["sensitivity"] = sens
    (OUT / f"robust_{which}.json").write_text(json.dumps(out, indent=2, default=lambda x: round(float(x), 4)))


if __name__ == "__main__":
    {"check": check, "select": select, "final": final, "robust": robust}[sys.argv[1]]()
