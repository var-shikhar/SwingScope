"""Strategy 012 engine (spec.md): Yahoo panels, the frozen general algorithm (GA v1), and the
per-universe scoreboard (A GA, B random picks, C trend filter only, D equal-weight buy & hold,
E per-instrument overlay, plus 007-like / 009-like variants for equity markets).

    research/.venv/bin/python research/strategies/012_general_algorithm/general.py <universe> [...]   # each universe ONCE
    research/.venv/bin/python research/strategies/012_general_algorithm/general.py --causal            # truncation test
"""

import json
import math
import pickle
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "strategies" / "010_refine"))
sys.path.insert(0, str(ROOT / "common"))
import benchmarks  # noqa: E402
import report_card  # noqa: E402
import trials  # noqa: E402
import u2  # noqa: E402  (use(): point the shared simulator at a panel)
import universes  # noqa: E402

strat = u2.strat
DATA = ROOT / "data" / "general"
OUT = HERE / "out"
CASH = 0.02
VOL_TARGET = 0.15


# --- data -------------------------------------------------------------------------------------------------------------

def download(tickers: list[str], start: str) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    import yfinance as yf  # noqa: PLC0415

    frames_o, frames_c = [], []
    for i in range(0, len(tickers), 40):  # batches, to be gentle with Yahoo
        chunk = tickers[i:i + 40]
        raw = yf.download(chunk, start=start, auto_adjust=True, progress=False, group_by="column", threads=True)
        if raw is None or raw.empty:
            continue
        o, c = raw["Open"], raw["Close"]
        if isinstance(o, pd.Series):
            o, c = o.to_frame(chunk[0]), c.to_frame(chunk[0])
        frames_o.append(o)
        frames_c.append(c)
        time.sleep(1.0)
    O = pd.concat(frames_o, axis=1) if frames_o else pd.DataFrame()
    C = pd.concat(frames_c, axis=1) if frames_c else pd.DataFrame()
    C = C.loc[:, C.notna().sum() > 0]
    O = O.reindex(columns=C.columns)
    missing = [t for t in tickers if t not in C.columns]
    idx = pd.DatetimeIndex(C.index).tz_localize(None).normalize() if len(C) else pd.DatetimeIndex([])
    C.index, O.index = idx, idx
    C = C[~C.index.duplicated(keep="last")]
    O = O[~O.index.duplicated(keep="last")]
    return O, C, missing


def clean_spikes(C: pd.DataFrame, O: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Spec rule: a close jumping > +100% then reversing > 45% next day (or < -50% then > +90%) is a bad print."""
    C, O = C.copy(), O.copy()
    C[C <= 0] = np.nan
    O[O <= 0] = np.nan
    r = C / C.ffill().shift() - 1
    rn = C.shift(-1) / C - 1
    bad = ((r > 1.0) & (rn < -0.45)) | ((r < -0.5) & (rn > 0.9))
    n = int(bad.to_numpy().sum())
    C[bad] = np.nan
    O[bad] = np.nan
    return C, O, n


def features(A: dict) -> dict:
    """Pure, causal features from wide arrays {'close': ..., 'open': ...} (rows = time)."""
    cf = pd.DataFrame(A["close"]).ffill(limit=10)
    O = pd.DataFrame(A["open"])
    r = cf.pct_change(fill_method=None)
    vol = r.rolling(252, min_periods=200).std()
    radj = ((cf.shift(5) / cf.shift(131) - 1) + (cf.shift(5) / cf.shift(257) - 1)) / 2 / vol
    sma = cf.rolling(200, min_periods=200).mean()
    bars = cf.notna().cumsum()
    return {"cf": cf.to_numpy(), "radj": radj.to_numpy(), "sma200": sma.to_numpy(), "bars": bars.to_numpy(),
            "vol63": (r.rolling(63, min_periods=50).std() * math.sqrt(252)).to_numpy(),
            "intraday_252": np.log(cf / O).rolling(252, min_periods=200).sum().to_numpy(),
            "overnight_252": np.log(O / cf.shift(1)).rolling(252, min_periods=200).sum().to_numpy()}


def build(name: str) -> dict:
    spec = universes.U[name]
    DATA.mkdir(parents=True, exist_ok=True)
    cache = DATA / f"{name}.pkl"
    if cache.exists():
        return pickle.loads(cache.read_bytes())
    start = spec.get("start", "2008-01-01")
    fetch_from = str(pd.Timestamp(start) - pd.Timedelta(days=500))[:10]
    tick = list(dict.fromkeys(spec["tickers"]))
    O, C, missing = download(tick + ([spec["index"]] if spec.get("index") else []), fetch_from)
    idx_series = None
    if spec.get("index"):
        if spec["index"] in C.columns:
            idx_series = C.pop(spec["index"]).ffill()
            O = O.drop(columns=spec["index"])
        else:
            missing.append(spec["index"] + " (index)")
    for t in spec.get("invert", []):
        if t in C.columns:
            C[t], O[t] = 1.0 / C[t], 1.0 / O[t]
    if spec.get("weekdays_only"):
        keep = C.index.dayofweek < 5
        C, O = C[keep], O[keep]
        if idx_series is not None:
            idx_series = idx_series[idx_series.index.dayofweek < 5]
    C = C.sort_index()
    O = O.reindex(C.index)
    C, O, n_spikes = clean_spikes(C, O)
    raw_close = C.to_numpy(dtype="float64")
    o_arr = O.to_numpy(dtype="float64")
    F = features({"close": raw_close, "open": o_arr})
    dates = C.index
    with np.errstate(invalid="ignore"):
        prev = np.vstack([np.full((1, raw_close.shape[1]), np.nan), F["cf"][:-1]])
        both = np.isfinite(o_arr) & np.isfinite(prev)
        same_open = float((np.abs(o_arr - prev) <= 1e-9 * np.abs(prev))[both].mean()) if both.any() else float("nan")
        listed = (F["bars"] >= 260) & np.isfinite(F["cf"])
        ga_elig = listed & np.isfinite(F["radj"]) & (F["cf"] > F["sma200"])
    iso = dates.isocalendar()
    P = {"dates": dates, "syms": np.array(C.columns), "open": o_arr, "close": F["cf"], "cf": F["cf"],
         "raw_close": raw_close, "flagged": np.zeros(raw_close.shape, bool), "mom_pct": np.full(raw_close.shape, np.nan),
         "radj": F["radj"], "intraday_252": F["intraday_252"], "overnight_252": F["overnight_252"], "sma200": F["sma200"],
         "vol63": F["vol63"], "listed": listed, "ga_elig": ga_elig, "tradeable": ga_elig,
         "week": iso.week.to_numpy() + 100 * iso.year.to_numpy(),
         "nifty_up150": np.ones(len(dates), bool), "nifty_up200": np.ones(len(dates), bool), "nifty_up250": np.ones(len(dates), bool),
         "quality": {"requested": len(tick), "downloaded": int(C.shape[1]), "missing": missing, "spikes_cleaned": n_spikes,
                     "open_eq_prev_close_share": same_open}}
    if idx_series is not None:
        ix = idx_series.reindex(dates.union(idx_series.index)).ffill().reindex(dates)
        P["index"] = ix.to_numpy()
        P["index_up200"] = (ix > ix.rolling(200).mean()).to_numpy()
    cache.write_bytes(pickle.dumps(P, protocol=pickle.HIGHEST_PROTOCOL))
    return P


# --- algorithm and scoreboard ------------------------------------------------------------------------------------------

def k_for(n: int) -> int:
    return int(min(10, max(3, round(n / 4))))


def signal_days(P: dict) -> list[int]:
    w = P["week"]
    return [i for i in range(len(w) - 1) if w[i + 1] != w[i]]


def score_dict(P: dict, kind: str, elig_key: str) -> dict:
    out = {}
    for d in signal_days(P):
        m = P[elig_key][d]
        if kind == "radj":
            s = P["radj"][d].copy()
        elif kind == "flat":
            s = np.zeros(len(P["syms"]))
        else:  # tug_radj
            s = (u2.ranks(P["intraday_252"][d], m) - u2.ranks(P["overnight_252"][d], m) + u2.ranks(P["radj"][d], m))
            s[~(np.isfinite(P["intraday_252"][d]) & np.isfinite(P["overnight_252"][d]) & np.isfinite(P["radj"][d]))] = np.nan
        s = s.astype(float)
        s[~m] = np.nan
        out[d] = s
    return out


def per_instrument(P: dict, cost: float, start: str) -> dict:
    """E: each instrument alone; weekly decision at the last close; exposure from the next open."""
    dates = P["dates"]
    cf, O = P["cf"], P["open"]
    sd = set(signal_days(P))
    i0 = dates.searchsorted(pd.Timestamp(start))
    rows = []
    for j, sym in enumerate(P["syms"]):
        first = np.flatnonzero(P["listed"][:, j])
        if not len(first):
            continue
        a = max(i0, first[0])
        if len(dates) - a < 520:
            continue
        w, pend, eq, bh = 0.0, None, [1.0], [1.0]
        for d in range(a + 1, len(dates)):
            c0, c1, o1 = cf[d - 1, j], cf[d, j], O[d, j]
            if not (np.isfinite(c0) and np.isfinite(c1)):
                eq.append(eq[-1] * (1 + CASH / 252))
                bh.append(bh[-1])
                continue
            o1 = o1 if np.isfinite(o1) and o1 > 0 else c0
            if pend is not None:
                r = w * (o1 / c0 - 1) + pend * (c1 / o1 - 1) - abs(pend - w) * cost
                w, pend = pend, None
            else:
                r = w * (c1 / c0 - 1)
            r += (1 - w) * CASH / 252
            eq.append(eq[-1] * (1 + r))
            bh.append(bh[-1] * (c1 / c0))
            if d in sd:
                up = np.isfinite(P["sma200"][d, j]) and c1 > P["sma200"][d, j]
                v = P["vol63"][d, j]
                pend = (min(1.0, VOL_TARGET / v) if np.isfinite(v) and v > 0 else 1.0) if up else 0.0
        e = pd.Series(eq, index=dates[a:])
        b = pd.Series(bh, index=dates[a:])
        so, sb = benchmarks.stats(e), benchmarks.stats(b)
        rows.append({"symbol": sym, "years": round((dates[-1] - dates[a]).days / 365.25, 1),
                     **{f"ovl_{k}": v for k, v in so.items()}, **{f"bh_{k}": v for k, v in sb.items()}})
    df = pd.DataFrame(rows)
    if df.empty:
        return {"instruments": 0}
    return {"instruments": len(df),
            "share_sharpe_higher": float((df.ovl_sharpe > df.bh_sharpe).mean()),
            "share_dd_shallower": float((df["ovl_maxdd%"] > df["bh_maxdd%"]).mean()),
            "share_both": float(((df.ovl_sharpe > df.bh_sharpe) & (df["ovl_maxdd%"] > df["bh_maxdd%"])).mean()),
            "median_d_sharpe": float((df.ovl_sharpe - df.bh_sharpe).median()),
            "median_d_maxdd_pts": float((df["ovl_maxdd%"] - df["bh_maxdd%"]).median()),
            "median_d_cagr_pts": float((df["ovl_cagr%"] - df["bh_cagr%"]).median()),
            "table": df.round(3).to_dict("records")}


def m3(m: dict) -> dict:
    return {k: round(float(m[k]), 3) for k in ("cagr%", "maxdd%", "sharpe", "exposure%", "turnover_x_per_yr")}


def run(name: str) -> dict:
    spec = universes.U[name]
    P = build(name)
    start, end = spec.get("start", "2008-01-01"), "2026-12-31"
    cost = spec["cost"]
    N = len(P["syms"])
    K = k_for(N)
    res = {"universe": name, "class": spec["class"], "N": N, "K": K, "start": start, "cost_per_side": cost, "quality": P["quality"]}
    print(f"== {name} [{spec['class']}] N={N} K={K} quality={P['quality']}", flush=True)
    u2.use(P)
    strat.book.panel()["tradeable"] = P["ga_elig"]
    for k in ("nifty_up150", "nifty_up200", "nifty_up250"):
        strat.book.panel()[k] = np.ones(len(P["dates"]), bool)
    cfg = strat.Cfg(n=K, buffer=2.0, vol_target=VOL_TARGET)
    sc = score_dict(P, "radj", "ga_elig")
    index = pd.Series(P["index"], index=P["dates"]) if "index" in P else \
        benchmarks.ew_buy_hold(P["cf"], P["listed"] | np.isfinite(P["raw_close"]), P["dates"], start, end).reindex(P["dates"]).ffill()
    # A + B (+ costs x2, delay, halves, rolling, bootstrap, deflated Sharpe) via the standard card
    c = report_card.card("012", f"GA:{name}", bed=f"{name} ({spec['class']})", cfg=cfg, score=sc,
                         periods={"main": (start, end)}, index=index, cost=cost, cash_yield=CASH, out_dir=OUT / "cards",
                         n_seeds=50, halves=5)
    res["A_GA"] = c["main"]["strategy"]
    res["B_random"] = c["random_picks"]
    res["card"] = {k: c[k] for k in ("costs_x2", "delay_1d", "universe_halves", "rolling_3y", "bootstrap", "deflated_sharpe")}
    # C: trend filter only (every eligible at 1/N, vol target)
    cC = strat.Cfg(n=N, buffer=2.0, vol_target=VOL_TARGET)
    res["C_filter_only"] = m3(strat.simulate(cC, start, end, cost=cost, cash_yield=CASH, score_override=score_dict(P, "flat", "ga_elig")))
    # D: equal-weight buy & hold, point-in-time
    first_ok = np.isfinite(P["raw_close"])
    ew = benchmarks.ew_buy_hold(P["cf"], first_ok, P["dates"], start, end)
    res["D_ew_buy_hold"] = {k: round(v, 3) for k, v in benchmarks.stats(ew).items()}
    res["D_n_at_start"] = int(first_ok[P["dates"].searchsorted(pd.Timestamp(start))].sum())
    if "index" in P:
        res["index"] = {k: round(v, 3) for k, v in benchmarks.stats(pd.Series(P["index"], index=P["dates"]).loc[start:end]).items()}
    # E: per-instrument overlay (not for single-stock universes)
    if spec["class"] != "equity market":
        res["E_per_instrument"] = per_instrument(P, cost, start)
    # equity-market variants (not part of the general claim)
    if spec["class"] == "equity market" and "index_up200" in P:
        bp = strat.book.panel()
        bp["tradeable"] = P["listed"] & np.isfinite(P["radj"])
        bp["nifty_up200"] = P["index_up200"]
        cfg7 = strat.Cfg(n=10, buffer=2.0, vol_target=VOL_TARGET)
        m7 = strat.simulate(cfg7, start, end, cost=cost, cash_yield=CASH, score_override=score_dict(P, "radj", "listed"))
        res["V_007like"] = m3(m7)
        trials.log("012", f"007like:{name}", f"{name} ({spec['class']})", "main", m7["sharpe"], m7["cagr%"], m7["maxdd%"])
        if P["quality"]["open_eq_prev_close_share"] < 0.10:
            m9 = strat.simulate(cfg7, start, end, cost=cost, cash_yield=CASH, score_override=score_dict(P, "tug_radj", "listed"))
            res["V_009like"] = m3(m9)
            trials.log("012", f"009like:{name}", f"{name} ({spec['class']})", "main", m9["sharpe"], m9["cagr%"], m9["maxdd%"])
        else:
            res["V_009like"] = "skipped: open-price quality"
    # verdicts (spec pass definitions)
    A, C, D = res["A_GA"], res["C_filter_only"], res["D_ew_buy_hold"]
    res["verdict"] = {"selection_works": res["B_random"]["p_sharpe"] < 0.10,
                      "overlay_works": (C["maxdd%"] - D["maxdd%"] >= 10) and (C["sharpe"] >= D["sharpe"] - 0.10),
                      "GA_works": (A["sharpe"] > D["sharpe"]) and (A["maxdd%"] > D["maxdd%"])}
    if "E_per_instrument" in res and res["E_per_instrument"].get("instruments"):
        res["verdict"]["single_instrument_supported"] = res["E_per_instrument"]["share_both"] >= 0.60
    (OUT / f"{name}.json").write_text(json.dumps(res, indent=1, default=float))
    brief = {k: v for k, v in res.items() if k not in ("card", "E_per_instrument", "quality")}
    if "E_per_instrument" in res:
        brief["E"] = {k: v for k, v in res["E_per_instrument"].items() if k != "table"}
    print(json.dumps(brief, default=float), flush=True)
    return res


def causal():
    rng = np.random.default_rng(1)
    C = np.cumprod(1 + rng.normal(0, 0.02, (900, 6)), axis=0)
    O = C * (1 + rng.normal(0, 0.005, C.shape))
    C[100:130, 2] = np.nan
    import test_causal  # noqa: PLC0415

    fails = 0
    for k in ("radj", "sma200", "vol63", "intraday_252", "overnight_252", "bars"):
        print(k, end=": ")
        fails += test_causal.check(lambda A, k=k: features(A)[k], {"close": C, "open": O}, n=25)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "--causal":
        causal()
    for name in sys.argv[1:]:
        run(name)
