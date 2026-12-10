"""Live 'ready to swing' scan: strategy 002 daily rules, applied to today's bars.

Reuses the research code unchanged (features.bar_features, backtest.setup_mask,
backtest.try_entry, out/chosen_D.json), so a name flagged here is exactly what
the 002 daily backtest would have traded. Data: Yahoo daily (adjusted), last
~2 years, for the F&O list in nse_bhav.duckdb's latest fo_fut date.

Tiers (long only):
  ACTIVE  trap setup armed in the last `entry_window` bars and the limit order
          is still working (not filled, not voided). Order for the next session.
  FILLED  limit filled in the last few bars: a live trade under 002's rules.
  FORMING momentum >= 0.7, in a pullback that has undercut the prior swing low
          (PL < L0) but hasn't closed back above it yet. Watch: a close > L0 arms it.

Caveats: 002 daily beat random entries OOS (p = 0.04) but did NOT beat
equal-weight buy & hold as a portfolio, and 2025-26 avgR was negative.
This is a candidate list, not a validated return engine.

    python research/scan/swing_ready.py [--cache path.pkl] [--out dir]
"""

import argparse
import json
import pickle
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
S002 = RESEARCH / "strategies" / "002_trap_pullback_wholesale"
sys.path.insert(0, str(S002))
sys.path.insert(0, str(RESEARCH / "common"))
import backtest  # noqa: E402
import features  # noqa: E402

INDEX_NAMES = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50", "NIFTYFPI"}
MIN_VALUE = 10e7  # Rs 10 cr, 20-day median traded value (stack D)


def fo_universe() -> list[str]:
    con = duckdb.connect(str(RESEARCH / "data" / "nse_bhav.duckdb"), read_only=True)
    rows = con.sql("select distinct symbol from fo_fut where date = (select max(date) from fo_fut)").fetchall()
    return sorted(s for (s,) in rows if s not in INDEX_NAMES)


def fetch(symbols: list[str], cache: Path | None) -> dict[str, pd.DataFrame]:
    if cache and cache.exists():
        return pickle.loads(cache.read_bytes())
    import yfinance as yf  # noqa: PLC0415

    tick = {s: s + ".NS" for s in symbols}
    raw = yf.download(list(tick.values()) + ["^NSEI"], period="2y", interval="1d", auto_adjust=True,
                      group_by="ticker", progress=False, threads=True)
    out = {}
    for s, t in list(tick.items()) + [("NIFTY50", "^NSEI")]:
        if t not in raw.columns.get_level_values(0):
            continue
        df = raw[t].dropna(subset=["Close"]).rename(columns=str.lower)
        if len(df) < 200:
            continue
        df.index = pd.DatetimeIndex(df.index).tz_localize(None).normalize()
        out[s] = df[["open", "high", "low", "close", "volume"]].astype("float64")
    if cache:
        cache.write_bytes(pickle.dumps(out))
    return out


def context(bars: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """tradeable and mom_pct per (symbol, date), known at the previous close (as features.daily_context)."""
    rows = []
    for s, df in bars.items():
        if s == "NIFTY50":
            continue
        d = pd.DataFrame({"canon": s, "date": df.index, "close": df["close"].to_numpy(),
                          "value": (df["close"] * df["volume"]).to_numpy()})
        d["med_prev"] = d["value"].rolling(20, min_periods=15).median().shift()
        d["ret126_prev"] = (d["close"] / d["close"].shift(126) - 1).shift()
        rows.append(d)
    p = pd.concat(rows, ignore_index=True)
    p["tradeable"] = p["med_prev"] >= MIN_VALUE
    p["mom_pct"] = np.nan
    t = p["tradeable"] & p["ret126_prev"].notna()
    p.loc[t, "mom_pct"] = p[t].groupby("date")["ret126_prev"].rank(pct=True)
    return p


def scan(bars: dict[str, pd.DataFrame]):
    prm = backtest.load_chosen("D")
    ctx = context(bars)
    res = []
    for s, df in bars.items():
        if s == "NIFTY50":
            continue
        f = features.bar_features(df)
        c = ctx[ctx.canon == s].set_index("date").reindex(f.index)
        f["tradeable"] = c["tradeable"].fillna(False).astype(bool).to_numpy()
        f["mom_pct"] = c["mom_pct"].to_numpy()
        f["datr"], f["dclose_prev"], f["flagged"] = np.nan, np.nan, False
        a = backtest.arrays(f)
        mask = backtest.setup_mask(a, prm)
        n = len(df)
        last = n - 1
        base = dict(symbol=s, close=a["close"][last], mom_pct=a["mom_pct"][last],
                    med_value_cr=c["med_prev"].iloc[last] / 1e7, atr_pct=a["atr"][last] / a["close"][last] * 100)
        # ACTIVE / FILLED: setups in the last entry_window(+5 for fills) bars
        for t in range(max(0, n - prm.entry_window - 6), n):
            if not mask[t]:
                continue
            L1, stop, sh = a["mid"][t], a["pl"][t] - prm.stop_buf * a["atr"][t], a["sh"][t]
            risk = (L1 - stop) / L1
            if not (stop < L1 < sh) or risk > prm.max_risk or (L1 - stop) < prm.min_risk_atr * a["atr"][t]:
                continue
            tr, why = backtest.run_trade(a, t, prm, None)  # the backtest's own fill/risk/exit rules
            age = last - t
            row = dict(base, setup_date=df.index[t].date(), age_bars=age, limit_L1=L1,
                       limit_L2=(a["mid"][t] - 2 * a["u"][t]), stop=stop, target_SH=sh, risk_pct=risk * 100,
                       reward_R=(sh - L1) / (L1 - stop), l0=a["l0"][t], pl=a["pl"][t])
            if tr is not None:
                if tr["reason"] != "end-of-data":
                    continue  # already exited (stop / trail / time)
                k, cur = tr["e"], stop
                for j in range(k, last + 1):  # same trail update as run_trade
                    ts = a["trail_sl"][j]
                    if np.isfinite(ts) and cur < ts - prm.stop_buf * a["atr"][j] < a["close"][j]:
                        cur = ts - prm.stop_buf * a["atr"][j]
                res.append(dict(row, tier="FILLED", fill=tr["p1"], fill_date=df.index[k].date(),
                                open_R=(a["close"][last] - tr["p1"]) / (tr["p1"] - stop), trail_stop=cur,
                                bars_held=last - k + 1))
            elif why == "not filled" and t + prm.entry_window > last:
                res.append(dict(row, tier="ACTIVE", bars_left=t + prm.entry_window - last,
                                dist_to_L1_pct=(a["close"][last] / L1 - 1) * 100))
        # FORMING: undercut L0, not reclaimed, still a valid pullback
        with np.errstate(invalid="ignore"):
            forming = (a["tradeable"][last] and a["mom_pct"][last] >= prm.mom_min and np.isfinite(a["pl"][last])
                       and a["high"][last] < a["sh"][last] and 1 <= a["bars_since"][last] <= prm.max_pb_bars
                       and a["pl"][last] < a["l0"][last] and a["close"][last] <= a["l0"][last]
                       and a["close"][last] >= a["pl"][last] - a["atr"][last])
        if forming:
            # levels if it arms on the next close (mid/ATR will drift a little by then)
            L1, stop = a["mid"][last], a["pl"][last] - prm.stop_buf * a["atr"][last]
            res.append(dict(base, tier="FORMING", l0=a["l0"][last], pl=a["pl"][last], target_SH=a["sh"][last],
                            proj_limit_L1=L1, proj_stop=stop, proj_risk_pct=(L1 - stop) / L1 * 100,
                            proj_reward_R=(a["sh"][last] - L1) / (L1 - stop),
                            reclaim_needed_pct=(a["l0"][last] / a["close"][last] - 1) * 100,
                            bars_in_pb=int(a["bars_since"][last])))
    return pd.DataFrame(res)


def market(bars: dict[str, pd.DataFrame]) -> dict:
    nf = bars["NIFTY50"]["close"]
    above50 = np.mean([df["close"].iloc[-1] > df["close"].rolling(50).mean().iloc[-1]
                       for s, df in bars.items() if s != "NIFTY50" and len(df) > 60])
    return dict(asof=str(nf.index[-1].date()), nifty=float(nf.iloc[-1]),
                nifty_vs_200dma_pct=float((nf.iloc[-1] / nf.rolling(200).mean().iloc[-1] - 1) * 100),
                nifty_ret_20d_pct=float((nf.iloc[-1] / nf.iloc[-21] - 1) * 100),
                breadth_above_50dma_pct=float(above50 * 100), n_symbols=len(bars) - 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--out", type=Path, default=HERE / "out")
    args = ap.parse_args()
    bars = fetch(fo_universe(), args.cache)
    m = market(bars)
    r = scan(bars)
    args.out.mkdir(parents=True, exist_ok=True)
    r.to_csv(args.out / f"scan_{m['asof']}.csv", index=False)
    (args.out / f"market_{m['asof']}.json").write_text(json.dumps(m, indent=2))
    pd.set_option("display.width", 250, "display.max_columns", 30)
    print(json.dumps(m, indent=2))
    for tier in ("FILLED", "ACTIVE", "FORMING"):
        sub = r[r.tier == tier] if len(r) else r
        print(f"\n== {tier} ({len(sub)})")
        if len(sub):
            print(sub.dropna(axis=1, how="all").round(2).sort_values("mom_pct", ascending=False).to_string(index=False))
