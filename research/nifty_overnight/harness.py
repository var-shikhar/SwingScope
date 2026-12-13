"""Intraday research harness for Nifty 1-min data.

Each strategy walks one day at a time and returns trades. Every decision
uses only bars up to the decision minute; fills are at the NEXT minute's
open (or at the stop price when a stop is hit inside a bar).
Returns are in % of price, after a round-trip cost.
"""
from dataclasses import dataclass
import numpy as np
import pandas as pd

COST_PCT = 0.035  # round trip, % of price: futures charges + ~1 pt slippage per side

IS_END = pd.Timestamp("2022-12-31")


@dataclass
class Trade:
    day: pd.Timestamp
    side: int
    entry: float
    exit: float
    reason: str
    minutes: int

    @property
    def ret(self) -> float:
        return self.side * (self.exit / self.entry - 1) * 100 - COST_PCT


class Days:
    """1-min bars split by day, with arrays for speed."""

    def __init__(self, m: pd.DataFrame):
        self.dates = []
        self.bars = []
        for d, g in m.groupby(m.index.date):
            if len(g) < 300:  # skip half / special sessions
                continue
            self.dates.append(pd.Timestamp(d))
            self.bars.append(
                {
                    "t": g.index.time,
                    "min": ((g.index.hour - 9) * 60 + g.index.minute - 15).to_numpy(),
                    "o": g["open"].to_numpy(float),
                    "h": g["high"].to_numpy(float),
                    "l": g["low"].to_numpy(float),
                    "c": g["close"].to_numpy(float),
                }
            )


def manage(b, i0, side, stop=None, target=None, last=373, trail=None):
    """Enter at open of bar i0; exit at stop/target inside a bar, else at the
    close of bar `last`. trail(i) -> new stop level known at bar i close."""
    entry = b["o"][i0]
    for i in range(i0, min(last, len(b["c"]) - 1) + 1):
        o, h, l = b["o"][i], b["h"][i], b["l"][i]
        if stop is not None and ((side > 0 and l <= stop) or (side < 0 and h >= stop)):
            px = (min(o, stop) if side > 0 else max(o, stop)) if i > i0 else stop
            return entry, px, "stop", i - i0
        if target is not None and ((side > 0 and h >= target) or (side < 0 and l <= target)):
            px = max(o, target) if side > 0 else min(o, target)
            return entry, px, "target", i - i0
        if trail is not None:
            s = trail(i)
            if s is not None and (stop is None or (side > 0 and s > stop) or (side < 0 and s < stop)):
                stop = s
    i = min(last, len(b["c"]) - 1)
    return entry, b["c"][i], "eod", i - i0


def stats(trades: list[Trade], label="") -> dict:
    if not trades:
        return {"label": label, "trades": 0}
    r = np.array([t.ret for t in trades])
    days = pd.Series(r, index=[t.day for t in trades]).groupby(level=0).sum()
    eq = days.cumsum()
    dd = (eq - eq.cummax()).min()
    years = max((days.index[-1] - days.index[0]).days / 365.25, 0.5)
    wins, losses = r[r > 0], r[r <= 0]
    return {
        "label": label,
        "trades": len(r),
        "per_yr": round(len(r) / years, 1),
        "win%": round(100 * len(wins) / len(r), 1),
        "avg%": round(r.mean(), 3),
        "pf": round(wins.sum() / -losses.sum(), 2) if losses.sum() < 0 else np.inf,
        "tot%": round(r.sum(), 1),
        "cagr~%": round(r.sum() / years, 1),
        "maxdd%": round(dd, 1),
        "sharpe": round(days.mean() / days.std() * np.sqrt(252) * np.sqrt(len(days) / (years * 252)), 2) if days.std() > 0 else 0,
    }


def split(trades):
    ins = [t for t in trades if t.day <= IS_END]
    oos = [t for t in trades if t.day > IS_END]
    return ins, oos


def report(name, trades):
    ins, oos = split(trades)
    a, b = stats(ins, "IS"), stats(oos, "OOS")
    keys = ["trades", "per_yr", "win%", "avg%", "pf", "tot%", "cagr~%", "maxdd%", "sharpe"]
    fmt = lambda s: " ".join(f"{k}={s.get(k, '-')}" for k in keys)
    print(f"{name:42s} IS : {fmt(a)}")
    print(f"{'':42s} OOS: {fmt(b)}")
    return a, b
