"""MCX copper intraday research lab.

Load 1-minute bars (CSV with ts in IST + open/high/low/close/volume, or the
Fyers dump format time/open/.../oi where the epoch is IST written as UTC),
split into sessions (09:00 to 23:30/23:55 IST), and backtest intraday rules
that are always flat by the session end.

Fills: signal on a bar's close, entry at the next bar's open. Stops and
targets are checked on later bars' high/low; if both are touched in one bar
the stop counts (conservative). Unfilled trades exit at the last bar's close.
Costs: round-trip fraction of price (default 0.03%: CTT 0.01% on the sell
side, exchange + stamp + GST + brokerage ~0.01%, one tick slippage each side).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

import numpy as np
import pandas as pd

COST = 0.0003


def load(path: str, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    d = pd.read_csv(path)
    if "ts" in d.columns:
        d["ts"] = pd.to_datetime(d["ts"])
    else:  # Fyers dump: epoch seconds that are IST clock time
        d["ts"] = pd.to_datetime(d["time"], unit="s")
    d = d[["ts", "open", "high", "low", "close", "volume"]].sort_values("ts").drop_duplicates("ts")
    # Session date: bars after midnight (MCX ends 23:30/23:55) never occur here,
    # but guard: anything before 09:00 belongs to the previous session.
    t = d["ts"].dt.time
    d = d[(t >= pd.Timestamp("09:00").time())].copy()
    d["date"] = d["ts"].dt.date
    if start:
        d = d[d["ts"] >= pd.Timestamp(start)]
    if end:
        d = d[d["ts"] < pd.Timestamp(end)]
    return d.reset_index(drop=True)


def add_features(d: pd.DataFrame) -> pd.DataFrame:
    g = d.groupby("date", sort=False)
    tp = (d.high + d.low + d.close) / 3
    d["cum_v"] = g["volume"].cumsum()
    d["vwap"] = (tp * d.volume).groupby(d["date"]).cumsum() / d["cum_v"].replace(0, np.nan)
    d["vwap"] = d["vwap"].fillna(d.close)
    d["bar"] = g.cumcount()
    tr = np.maximum(d.high - d.low, np.maximum((d.high - d.close.shift()).abs(), (d.low - d.close.shift()).abs()))
    d["atr"] = tr.rolling(30, min_periods=10).mean()
    d["vol_avg"] = d.volume.rolling(60, min_periods=20).mean()
    d["day_open"] = g["open"].transform("first")
    return d


@dataclass
class Trade:
    date: object
    side: int
    entry_ts: object
    entry: float
    exit_ts: object
    exit: float
    reason: str

    @property
    def ret(self) -> float:
        return self.side * (self.exit / self.entry - 1)


def simulate(day: pd.DataFrame, signals, stop_atr: float | None, target_r: float | None,
             max_trades: int = 1, exit_time: str | None = None, stop_pct: float | None = None) -> list[Trade]:
    """signals: list of (bar_index_in_day, side). One position at a time."""
    o, h, l, c, a, ts = (day[k].to_numpy() for k in ("open", "high", "low", "close", "atr", "ts"))
    n = len(day)
    last = n - 1
    if exit_time:
        cut = np.searchsorted(day["ts"].dt.time.to_numpy(), pd.Timestamp(exit_time).time())
        last = min(last, max(cut - 1, 0))
    trades, busy_until, taken = [], -1, 0
    for i, side in signals:
        if taken >= max_trades or i <= busy_until or i + 1 > last:
            continue
        e = o[i + 1]
        risk = stop_atr * a[i] if stop_atr and np.isfinite(a[i]) else None
        if stop_pct:
            risk = stop_pct * e
        stop = e - side * risk if risk else None
        tgt = e + side * target_r * risk if (risk and target_r) else None
        j, px, why = last, c[last], "eod"
        for k in range(i + 1, last + 1):
            if stop is not None and ((side > 0 and l[k] <= stop) or (side < 0 and h[k] >= stop)):
                j, px, why = k, (min(o[k], stop) if side > 0 else max(o[k], stop)), "stop"
                break
            if tgt is not None and ((side > 0 and h[k] >= tgt) or (side < 0 and l[k] <= tgt)):
                j, px, why = k, (max(o[k], tgt) if side > 0 else min(o[k], tgt)), "target"
                break
        trades.append(Trade(day["date"].iat[0], side, ts[i + 1], e, ts[j], px, why))
        busy_until, taken = j, taken + 1
    return trades


def stats(trades: list[Trade], cost: float = COST) -> dict:
    if not trades:
        return {"n": 0}
    r = np.array([t.ret for t in trades]) - cost
    days = len({t.date for t in trades})
    wins, losses = r[r > 0], r[r <= 0]
    eq = np.cumprod(1 + r)
    dd = (eq / np.maximum.accumulate(eq) - 1).min()
    return {
        "n": len(r), "days": days, "avg%": 100 * r.mean(), "win%": 100 * (r > 0).mean(),
        "pf": wins.sum() / -losses.sum() if losses.sum() < 0 else np.inf,
        "tot%": 100 * (eq[-1] - 1), "maxdd%": 100 * dd,
        "t": r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 2 and r.std() > 0 else np.nan,
    }


if __name__ == "__main__":
    d = add_features(load(sys.argv[1]))
    print(d.groupby("date").agg(bars=("close", "size"), vol=("volume", "sum")).tail())
