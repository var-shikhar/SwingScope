"""010 Next E: replicate the NSE findings on US large caps (spec amendment 3). Run once."""
import json, pickle, sys
from dataclasses import replace
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import u2  # noqa: E402  (scores(), use(), strat)

TICKERS = ("AAPL MSFT AMZN GOOGL META NVDA BRK-B JPM JNJ V PG UNH HD MA XOM CVX PFE ABBV KO PEP MRK BAC WMT DIS CSCO ORCL "
           "INTC VZ T CMCSA ADBE CRM NFLX AMD QCOM TXN AVGO IBM GE HON MMM CAT DE BA LMT RTX UPS FDX NKE MCD SBUX COST TGT LOW "
           "AMGN GILD BMY LLY TMO ABT DHR MDT ISRG CVS CI ELV GS MS C WFC AXP BLK SCHW USB PNC COP SLB EOG OXY DUK SO NEE D AEP "
           "LIN APD SHW ECL NEM FCX MO PM CL KMB GIS MDLZ ADP INTU AMAT LRC MU ADI KLAC NOW BKNG MAR SPGI MCO ICE CME").split()
DATA = HERE.parents[1] / "data" / "us"

def build():
    DATA.mkdir(parents=True, exist_ok=True)
    cache = DATA / "us_panel.pkl"
    if cache.exists():
        return pickle.loads(cache.read_bytes())
    import yfinance as yf
    raw = yf.download(TICKERS + ["SPY"], start="2004-01-01", auto_adjust=True, progress=False, group_by="column", threads=True)
    O, C = raw["Open"], raw["Close"]
    spy = C.pop("SPY"); O = O.drop(columns="SPY")
    C = C[[t for t in TICKERS if t in C]].dropna(axis=1, how="all"); O = O[C.columns]
    dates = pd.DatetimeIndex(C.index).tz_localize(None).normalize()
    cf = C.ffill(limit=10); r = cf.pct_change(fill_method=None)
    vol = r.rolling(252, min_periods=200).std()
    P = {"dates": dates, "syms": np.array(C.columns), "open": O.to_numpy(float), "close": C.to_numpy(float), "cf": cf.to_numpy(float),
         "tradeable": C.notna().to_numpy() & (np.arange(len(C)) >= 1)[:, None], "flagged": np.zeros(C.shape, bool),
         "radj": (((cf.shift(5) / cf.shift(131) - 1) + (cf.shift(5) / cf.shift(257) - 1)) / 2 / vol).to_numpy(),
         "intraday_252": np.log(cf / O).rolling(252, min_periods=200).sum().to_numpy(),
         "overnight_252": np.log(O / cf.shift(1)).rolling(252, min_periods=200).sum().to_numpy(),
         "nifty": spy.to_numpy(float), "mom_pct": np.full(C.shape, np.nan)}
    sp = spy.ffill()
    for k in (150, 200, 250):
        P[f"nifty_up{k}"] = (sp > sp.rolling(k).mean()).to_numpy()
    iso = dates.isocalendar(); P["week"] = iso.week.to_numpy() + 100 * iso.year.to_numpy()
    cache.write_bytes(pickle.dumps(P))
    return P

def run():
    P = build(); u2.use(P); S = u2.strat
    print("US symbols:", len(P["syms"]), "| dates", P["dates"][0].date(), "->", P["dates"][-1].date(), flush=True)
    sc_r, sc_t = u2.scores(P, "radj"), u2.scores(P, "tug_radj")
    a, b = "2008-01-01", "2026-12-31"
    kw = dict(cost=0.0005, cash_yield=0.02)
    base = S.Cfg()
    f = lambda m: {k: round(float(m[k]), 3) for k in ("cagr%", "maxdd%", "sharpe", "exposure%", "turnover_x_per_yr")}
    res = {}
    m0 = S.simulate(base, a, b, score_override=sc_r, **kw); res["radj weekly (base)"] = f(m0)
    rnd = [S.simulate(base, a, b, score_override=sc_r, seed=s, swaps=m0["_swaps"], **kw) for s in range(50)]
    rs = np.array([x["sharpe"] for x in rnd]); rc = np.array([x["cagr%"] for x in rnd])
    res["random picks"] = {"cagr_mean": round(rc.mean(), 3), "sharpe_mean": round(rs.mean(), 3),
                           "p_cagr": float((rc >= m0["cagr%"]).mean()), "p_sharpe": float((rs >= m0["sharpe"]).mean())}
    res["H-slow: review every 4w"] = f(S.simulate(replace(base, review_weeks=4), a, b, score_override=sc_r, **kw))
    BP = S.book.panel()
    res["H-exposure: trend only"] = f(S.simulate(replace(base, vol_target=10.0), a, b, score_override=sc_r, **kw))
    res["tug_radj weekly"] = f(S.simulate(base, a, b, score_override=sc_t, **kw))
    spy = pd.Series(P["nifty"], index=P["dates"]).loc[a:b]; yrs = (spy.index[-1] - spy.index[0]).days / 365.25; rr = spy.pct_change().dropna()
    res["SPY buy&hold"] = {"cagr%": round(((spy.iloc[-1] / spy.iloc[0]) ** (1 / yrs) - 1) * 100, 3),
                           "maxdd%": round((spy / spy.cummax() - 1).min() * 100, 3), "sharpe": round(rr.mean() / rr.std() * np.sqrt(252), 3)}
    for k, v in res.items(): print(f"{k:28s} {v}")
    (HERE / "out" / "us_replication.json").write_text(json.dumps(res, indent=1))

if __name__ == "__main__":
    run()
