"""Strategy 007 (spec.md): family A, a weekly momentum swing book with a risk overlay;
family B, a Connors pullback swing. Portfolio-level daily simulation.

    research/.venv/bin/python research/strategies/007_risk_managed_swing/book.py grid
    research/.venv/bin/python research/strategies/007_risk_managed_swing/book.py select
    research/.venv/bin/python research/strategies/007_risk_managed_swing/book.py final     # out-of-sample ONCE
    research/.venv/bin/python research/strategies/007_risk_managed_swing/book.py sens

Execution: signals at a close, trades at the next open; positions are marked
open->close on trade days and close->close otherwise. Costs are charged on traded
value. Cash earns 0 unless cash_yield is set.
"""

import itertools
import json
import pickle
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "strategies" / "002_trap_pullback_wholesale"))
sys.path.insert(0, str(ROOT / "common"))
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
DATA = ROOT / "data"
COST = {"cash": 0.0015, "fut": 0.00065}
PER = {"is": ("2006-01-01", "2018-12-31"), "oos": ("2019-01-01", "2026-12-31")}
N_SEEDS = 50


@dataclass(frozen=True)
class Cfg:
    family: str = "A"
    # A
    score: str = "m12"
    n: int = 10
    overlay: str = "none"  # none | trend | vol | both
    buffer: float = 2.0
    vol_target: float = 0.15
    vol_win: int = 63
    trend_sma: int = 200
    review_weeks: int = 1
    # B
    rsi_x: float = 5.0
    mom: bool = False
    mom_edge: float = 0.7
    exit_sma: int = 5
    max_bars: int = 10
    slots: int = 10


# --- panel ---------------------------------------------------------------------------------------------------

_P = {}


def panel() -> dict:
    if _P:
        return _P
    cache = DATA / "s007_panel.pkl"
    if cache.exists():
        _P.update(pickle.loads(cache.read_bytes()))
        return _P
    import data  # noqa: PLC0415
    import features  # noqa: PLC0415

    fe = features.build("D")
    wide = {k: pd.DataFrame({s: f[k] for s, f in fe.items()}) for k in ("open", "close", "tradeable", "mom_pct", "flagged")}
    dates = wide["close"].index
    P = {"dates": dates, "syms": np.array(wide["close"].columns)}
    for k in ("open", "close", "mom_pct"):
        P[k] = wide[k].to_numpy(dtype="float64")
    P["tradeable"] = wide["tradeable"].fillna(False).to_numpy(dtype=bool)
    P["flagged"] = wide["flagged"].fillna(False).to_numpy(dtype=bool)
    cf = wide["close"].ffill(limit=10)
    P["cf"] = cf.to_numpy()
    rets = cf.pct_change(fill_method=None)
    P["m6"] = (cf.shift(5) / cf.shift(131) - 1).to_numpy()
    P["m12"] = (cf.shift(5) / cf.shift(257) - 1).to_numpy()
    vol = rets.rolling(252, min_periods=200).std()
    P["radj"] = (((cf.shift(5) / cf.shift(131) - 1) + (cf.shift(5) / cf.shift(257) - 1)) / 2 / vol).to_numpy()
    P["sma200"] = cf.rolling(200).mean().to_numpy()
    for k in (3, 5, 10):
        P[f"sma{k}"] = cf.rolling(k).mean().to_numpy()
    d = cf.diff()
    up = d.clip(lower=0).ewm(alpha=0.5, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    P["rsi2"] = (100 - 100 / (1 + up / dn.replace(0, np.nan))).fillna(100).where(cf.notna()).to_numpy()
    nifty = data.bars("NIFTY50")["close"]
    nifty.index = pd.DatetimeIndex(nifty.index).normalize()
    nf = nifty.reindex(dates.union(nifty.index)).ffill()
    for k in (150, 200, 250):
        P[f"nifty_up{k}"] = (nf > nf.rolling(k).mean()).reindex(dates).to_numpy()
    wk = pd.Series(dates.isocalendar().week.to_numpy() + 100 * dates.isocalendar().year.to_numpy(), index=dates)
    P["week"] = wk.to_numpy()
    cache.write_bytes(pickle.dumps(P, protocol=pickle.HIGHEST_PROTOCOL))
    _P.update(P)
    return _P


# --- family A ----------------------------------------------------------------------------------------------------

def sim_A(cfg: Cfg, start: str, end: str, cost: float, seed: int | None = None, cash_yield: float = 0.0,
          swaps: dict | None = None) -> dict:
    P = panel()
    dates = P["dates"]
    i0, i1 = dates.searchsorted(pd.Timestamp(start)), dates.searchsorted(pd.Timestamp(end), side="right")
    O, C, cf = P["open"], P["close"], P["cf"]
    score = P[cfg.score]
    rng = np.random.default_rng(seed) if seed is not None else None
    week = P["week"]
    S = len(P["syms"])
    val = np.zeros(S)
    cash = 1.0
    names: list[int] = []
    g_last = 0.0
    shadow = []  # unscaled book daily returns
    eq_curve, expo, traded, costs = [], [], 0.0, 0.0
    pending = None  # (names, g) to execute at the next open
    review_count = 0
    swap_log = {}
    up_key = f"nifty_up{cfg.trend_sma}"
    for d in range(i0, i1):
        # ---- open: mark close->open, execute pending
        po = O[d]
        prev_c = cf[d - 1]
        if pending is not None:
            gap = np.where(np.isfinite(po) & np.isfinite(prev_c) & (prev_c > 0), po / prev_c, 1.0)
            val *= gap
            new_names, g = pending
            eq = cash + val.sum()
            before = val.copy()
            keep = set(new_names)
            for s in np.flatnonzero(val > 0):
                if s not in keep:
                    cash += val[s]
                    val[s] = 0.0
            if abs(g - g_last) > 0.1 or (g > 0 and g_last == 0):
                tgt = g * eq / cfg.n
                for s in new_names:
                    cash -= tgt - val[s]
                    val[s] = tgt
                g_last = g
            elif g_last > 0:
                tgt = g_last * eq / cfg.n
                for s in new_names:
                    if val[s] == 0 and cash > 1e-9:
                        amt = min(tgt, cash)
                        val[s] = amt
                        cash -= amt
            tv = np.abs(val - before).sum()
            c = tv * cost
            cash -= c
            traded += tv
            costs += c
            names = list(new_names)
            pending = None
            ratio = np.where(np.isfinite(C[d]) & np.isfinite(po) & (po > 0), C[d] / po, 1.0)
        else:
            ratio = np.where(np.isfinite(cf[d]) & np.isfinite(prev_c) & (prev_c > 0), cf[d] / prev_c, 1.0)
            ratio = np.where(np.isfinite(C[d]), ratio, 1.0)
        val *= ratio
        cash *= 1 + cash_yield / 252
        # shadow (unscaled, equal-weight) book return, for the vol overlay
        if names:
            rr = cf[d, names] / cf[d - 1, names] - 1
            shadow.append(float(np.nanmean(rr)) if np.isfinite(rr).any() else 0.0)
        else:
            shadow.append(0.0)
        eq = cash + val.sum()
        eq_curve.append(eq)
        expo.append(val.sum() / eq if eq > 0 else 0)
        # ---- review at the week's last close
        last_of_week = d + 1 >= len(dates) or week[d + 1] != week[d]
        if last_of_week and d + 1 < i1:
            review_count += 1
            if (review_count - 1) % cfg.review_weeks:
                continue
            elig = P["tradeable"][d] & ~P["flagged"][d] & np.isfinite(C[d])
            if swaps is not None:  # random baseline (amendment 1): same number of name swaps per review
                idx = np.flatnonzero(elig)
                still = [s for s in names if elig[s]]
                k = swaps.get(review_count, 0)
                drop = max(0, k - (len(names) - len(still)))
                if drop and still:
                    out_ = set(rng.choice(still, size=min(drop, len(still)), replace=False))
                    still = [s for s in still if s not in out_]
                pool = np.setdiff1d(idx, still)
                add = rng.choice(pool, size=min(cfg.n - len(still), len(pool)), replace=False) if len(pool) else []
                new = still + list(add)
            else:
                sc = score[d]
                elig &= np.isfinite(sc)
                idx = np.flatnonzero(elig)
                order = idx[np.argsort(-sc[idx], kind="stable")]
                rank = {s: r for r, s in enumerate(order)}
                kept = [s for s in names if rank.get(s, 10 ** 9) < cfg.buffer * cfg.n]
                new = kept + [s for s in order if s not in kept][: cfg.n - len(kept)]
            swap_log[review_count] = len(set(new) - set(names))
            g = 1.0
            if cfg.overlay in ("trend", "both"):
                g *= 1.0 if P[up_key][d] else 0.0
            if cfg.overlay in ("vol", "both"):
                hist = np.array(shadow[-cfg.vol_win:])
                sig = hist.std() * np.sqrt(252) if len(hist) >= 20 else np.nan
                g *= min(1.0, cfg.vol_target / sig) if np.isfinite(sig) and sig > 0 else 1.0
            pending = (new, g)
    eqs = pd.Series(eq_curve, index=dates[i0:i1])
    out = metrics(eqs, np.mean(expo), traded, costs)
    out["_swaps"] = swap_log
    eq = cash + val.sum()
    out["_book"] = {"asof": dates[i1 - 1], "names": [P["syms"][s] for s in names], "g_applied": g_last,
                    "weights": {P["syms"][s]: val[s] / eq for s in np.flatnonzero(val > 0)},
                    "pending": None if pending is None else {"names": [P["syms"][s] for s in pending[0]], "g": pending[1]}}
    return out


# --- family B ----------------------------------------------------------------------------------------------------

def sim_B(cfg: Cfg, start: str, end: str, cost: float, seed: int | None = None, schedule: dict | None = None,
          cash_yield: float = 0.0) -> dict:
    P = panel()
    dates = P["dates"]
    i0, i1 = dates.searchsorted(pd.Timestamp(start)), dates.searchsorted(pd.Timestamp(end), side="right")
    O, C, cf = P["open"], P["close"], P["cf"]
    rng = np.random.default_rng(seed) if seed is not None else None
    sma_x = P[f"sma{cfg.exit_sma}"]
    with np.errstate(invalid="ignore"):
        base = P["tradeable"] & ~P["flagged"] & np.isfinite(C) & (cf > P["sma200"])
        if cfg.mom:
            base &= P["mom_pct"] >= cfg.mom_edge
        sig = base & (P["rsi2"] < cfg.rsi_x)
    val = {}  # sym -> [value, bars]
    cash = 1.0
    eq_curve, expo, traded, costs = [], [], 0.0, 0.0
    to_exit: list[int] = []
    to_enter: list[int] = []
    entries_per_day = {}
    for d in range(i0, i1):
        po = O[d]
        if to_exit or to_enter:
            for s in list(val):  # close -> open for everything
                if np.isfinite(po[s]) and np.isfinite(cf[d - 1, s]):
                    val[s][0] *= po[s] / cf[d - 1, s]
            for s in to_exit:
                v = val.pop(s)[0]
                cash += v * (1 - cost)
                traded += v
                costs += v * cost
            eq = cash + sum(v[0] for v in val.values())
            got = 0
            for s in to_enter:
                if len(val) >= cfg.slots or not np.isfinite(po[s]):
                    continue
                amt = min(eq / cfg.slots, cash / (1 + cost))
                if amt <= 1e-6:
                    break
                cash -= amt * (1 + cost)
                traded += amt
                costs += amt * cost
                val[s] = [amt, 0]
                got += 1
            entries_per_day[d] = got
            for s in val:
                if np.isfinite(C[d, s]) and np.isfinite(po[s]):
                    val[s][0] *= C[d, s] / po[s]
        else:
            for s in val:
                if np.isfinite(C[d, s]) and np.isfinite(cf[d - 1, s]):
                    val[s][0] *= C[d, s] / cf[d - 1, s]
        cash *= 1 + cash_yield / 252
        to_exit, to_enter = [], []
        for s in val:
            val[s][1] += 1
            if (np.isfinite(C[d, s]) and C[d, s] > sma_x[d, s]) or val[s][1] >= cfg.max_bars:
                to_exit.append(s)
        eq = cash + sum(v[0] for v in val.values())
        eq_curve.append(eq)
        expo.append((eq - cash) / eq)
        if d + 1 >= i1:
            continue
        if cfg.overlay == "trend" and not P["nifty_up200"][d]:
            continue
        free = cfg.slots - len(val) + len(to_exit)
        if free <= 0:
            continue
        if schedule is not None:  # random baseline: same entry count per day, random names above SMA200
            k = schedule.get(d + 1, 0)
            cand = np.flatnonzero(base[d])
            cand = [s for s in cand if s not in val]
            if k and cand:
                to_enter = list(rng.choice(cand, size=min(k, len(cand)), replace=False))
        else:
            cand = np.flatnonzero(sig[d])
            cand = [s for s in cand[np.argsort(P["rsi2"][d, cand], kind="stable")] if s not in val]
            to_enter = cand[:free]
    eqs = pd.Series(eq_curve, index=dates[i0:i1])
    out = metrics(eqs, np.mean(expo), traded, costs)
    out["_entries"] = entries_per_day
    return out


# --- metrics, grid, selection ----------------------------------------------------------------------------------------

def metrics(eq: pd.Series, expo: float, traded: float, costs: float) -> dict:
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    r = eq.pct_change().dropna()
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1
    dd = (eq / eq.cummax() - 1).min()
    return {"cagr%": cagr * 100, "maxdd%": dd * 100, "calmar": cagr / abs(dd) if dd < 0 else np.nan,
            "vol%": r.std() * np.sqrt(252) * 100, "sharpe": r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else np.nan,
            "exposure%": expo * 100, "turnover_x_per_yr": traded / eq.mean() / yrs, "cost_drag%_per_yr": costs / eq.mean() / yrs * 100,
            "_eq": eq}


def sim(cfg: Cfg, per: str, m: str = "cash", **kw) -> dict:
    a, b = PER[per]
    return (sim_A if cfg.family == "A" else sim_B)(cfg, a, b, COST[m], **kw)


def cells() -> list[Cfg]:
    A = [Cfg("A", score=s, n=n, overlay=o) for s, n, o in itertools.product(["m6", "m12", "radj"], [10, 20],
                                                                              ["none", "trend", "vol", "both"])]
    B = [Cfg("B", rsi_x=x, mom=mo, overlay=o) for x, mo, o in itertools.product([5.0, 10.0], [False, True], ["none", "trend"])]
    return A + B


def bench(per: str) -> dict:
    import backtest  # noqa: PLC0415

    b = backtest.benchmarks("D", *PER[per])
    b["equal_weight_calmar"] = b["equal_weight_buy_hold_cagr%"] / abs(b["equal_weight_buy_hold_maxdd%"])
    # amendment 2: unbiased equal-weight buy & hold = names tradeable on the first day only
    P = panel()
    C = pd.DataFrame(P["cf"], index=P["dates"]).loc[PER[per][0]:PER[per][1]]
    first = np.flatnonzero(P["tradeable"][P["dates"].searchsorted(C.index[0])] & np.isfinite(C.iloc[0].to_numpy()))
    px = C.iloc[:, first]
    ew = (px / px.iloc[0]).ffill().mean(axis=1)
    yrs = (ew.index[-1] - ew.index[0]).days / 365.25
    b["ew_tradeable_start_cagr%"] = ((ew.iloc[-1]) ** (1 / yrs) - 1) * 100
    b["ew_tradeable_start_maxdd%"] = (ew / ew.cummax() - 1).min() * 100
    b["ew_tradeable_start_calmar"] = b["ew_tradeable_start_cagr%"] / abs(b["ew_tradeable_start_maxdd%"])
    b["ew_tradeable_start_n"] = len(first)
    b["nifty_calmar"] = b["nifty50_cagr%"] / abs(b["nifty50_maxdd%"])
    return b


def clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def grid():
    rows = []
    for cfg in cells():
        r = clean(sim(cfg, "is"))
        rows.append({**asdict(cfg), **r})
        print(f"{cfg.family} {cfg.score if cfg.family == 'A' else f'rsi<{cfg.rsi_x:g} mom={cfg.mom}':16s} "
              f"n={cfg.n:2d} {cfg.overlay:5s} CAGR {r['cagr%']:6.1f}% DD {r['maxdd%']:6.1f}% calmar {r['calmar']:.2f} "
              f"expo {r['exposure%']:5.1f}% cost {r['cost_drag%_per_yr']:.1f}%/yr", flush=True)
    g = pd.DataFrame(rows)
    g.to_csv(OUT / "grid.csv", index=False)
    b = bench("is")
    (OUT / "bench_is.json").write_text(json.dumps(b, indent=2))
    print("benchmarks in-sample:", json.dumps({k: round(v, 3) for k, v in b.items()}))


def select() -> Cfg:
    g = pd.read_csv(OUT / "grid.csv")
    b = json.loads((OUT / "bench_is.json").read_text())
    fam = g.groupby("family")["calmar"].mean()
    print("mean in-sample calmar by family:", fam.round(3).to_dict())
    f = fam.idxmax()
    sub = g[g.family == f]
    ov = sub.groupby("overlay")["calmar"].mean()
    print("by overlay:", ov.round(3).to_dict())
    o = ov.idxmax()
    sub = sub[sub.overlay == o].copy()
    sub["simp"] = sub["n"] + sub["score"].map({"m12": 0, "m6": 1, "radj": 2}) + sub["mom"].astype(int)
    best = sub.sort_values(["calmar", "simp"], ascending=[False, True]).iloc[0]
    keys = Cfg.__dataclass_fields__
    cfg = Cfg(**{k: (best[k].item() if hasattr(best[k], "item") else best[k]) for k in keys})
    beats = bool(g["calmar"].max() > b["equal_weight_calmar"])
    note = ("in-sample region exists" if beats else "NO in-sample region (no cell beats equal-weight calmar)") + \
           f"; equal-weight calmar {b['equal_weight_calmar']:.3f}; chosen calmar {best['calmar']:.3f}"
    (OUT / "chosen.json").write_text(json.dumps({**asdict(cfg), "note": note}, indent=2))
    print("chosen:", asdict(cfg), "|", note)
    return cfg


def load_chosen() -> Cfg:
    d = json.loads((OUT / "chosen.json").read_text())
    d.pop("note", None)
    return Cfg(**d)


def by_year(eq: pd.Series) -> dict:
    y = eq.groupby(eq.index.year).last()
    first = eq.iloc[0]
    prev = pd.concat([pd.Series([first], index=[y.index[0] - 1]), y]).shift().dropna()
    return ((y / prev - 1) * 100).round(1).to_dict()


def final():
    cfg = load_chosen()
    res = {"cfg": asdict(cfg)}
    for per in ("is", "oos"):
        r = {"benchmarks": bench(per)}
        for m in COST:
            out = sim(cfg, per, m)
            r[m] = clean(out)
            if m == "cash":
                r["by_year_cash"] = by_year(out["_eq"])
                out["_eq"].to_csv(OUT / f"equity_{per}.csv")
                entries = out.get("_entries")
                swaps = out.get("_swaps")
        r["cash_with_5pct_cash_yield"] = clean(sim(cfg, per, "cash", cash_yield=0.05))
        rnd = []
        for seed in range(N_SEEDS):
            if cfg.family == "A":
                rnd.append(clean(sim(cfg, per, "cash", seed=seed, swaps=swaps)))
            else:
                rnd.append(clean(sim(cfg, per, "cash", seed=seed, schedule=entries)))
        rc = np.array([x["cagr%"] for x in rnd])
        rk = np.array([x["calmar"] for x in rnd])
        r["random_selection"] = {"cagr_mean": rc.mean(), "cagr_p05": np.percentile(rc, 5), "cagr_p95": np.percentile(rc, 95),
                                 "calmar_mean": rk.mean(), "p_cagr": float(np.mean(rc >= r["cash"]["cagr%"])),
                                 "p_calmar": float(np.mean(rk >= r["cash"]["calmar"]))}
        res[per] = r
        print(per, json.dumps({k: round(v, 3) for k, v in r["cash"].items()}), "| random",
              json.dumps({k: round(float(v), 3) for k, v in r["random_selection"].items()}), flush=True)
    (OUT / "eval.json").write_text(json.dumps(res, indent=2, default=lambda x: round(float(x), 4)))
    print(json.dumps(res, indent=1, default=lambda x: round(float(x), 3)))


def sens():
    base = load_chosen()
    if base.family == "A":
        vs = [("n=15", replace(base, n=15)), ("n=30", replace(base, n=30)), ("buffer=1.5", replace(base, buffer=1.5)),
              ("buffer=3", replace(base, buffer=3.0)), ("vol_target=0.12", replace(base, vol_target=0.12)),
              ("vol_target=0.20", replace(base, vol_target=0.20)), ("vol_win=42", replace(base, vol_win=42)),
              ("vol_win=126", replace(base, vol_win=126)), ("trend_sma=150", replace(base, trend_sma=150)),
              ("trend_sma=250", replace(base, trend_sma=250)), ("review=2w", replace(base, review_weeks=2))]
    else:
        vs = [("rsi=5", replace(base, rsi_x=5.0)), ("rsi=10", replace(base, rsi_x=10.0)), ("exit_sma=3", replace(base, exit_sma=3)),
              ("exit_sma=10", replace(base, exit_sma=10)), ("max_bars=5", replace(base, max_bars=5)),
              ("max_bars=20", replace(base, max_bars=20)), ("mom_edge=0.6", replace(base, mom_edge=0.6)),
              ("mom_edge=0.8", replace(base, mom_edge=0.8))]
    rows = []
    for name, cfg in [("base", base)] + vs:
        row = {"variant": name}
        for per in ("is", "oos"):
            r = clean(sim(cfg, per))
            row.update({f"{per}_cagr%": r["cagr%"], f"{per}_maxdd%": r["maxdd%"], f"{per}_calmar": r["calmar"]})
        rows.append(row)
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()}, flush=True)
    pd.DataFrame(rows).to_csv(OUT / "sens.csv", index=False)


if __name__ == "__main__":
    {"grid": grid, "select": select, "final": final, "sens": sens}[sys.argv[1]]()
