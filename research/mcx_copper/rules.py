"""Candidate intraday entry rules for MCX copper. Each rule maps one
session's bars to (bar index, side) signals; culab.simulate handles fills."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _idx_at(day: pd.DataFrame, hhmm: str) -> int:
    t = pd.Timestamp(hhmm).time()
    return int(np.searchsorted(day["ts"].dt.time.to_numpy(), t))


def orb(day, start="09:00", minutes=30, until="23:00", both=True):
    """Break of the first `minutes` range after `start`: long above, short below."""
    s = _idx_at(day, start)
    e = s + minutes
    u = _idx_at(day, until)
    if e >= len(day) - 1:
        return []
    hi, lo = day.high.iloc[s:e].max(), day.low.iloc[s:e].min()
    c = day.close.to_numpy()
    for i in range(e, min(u, len(day) - 1)):
        if c[i] > hi:
            return [(i, 1)]
        if both and c[i] < lo:
            return [(i, -1)]
    return []


def window_momentum(day, frm="09:00", to="18:00"):
    """Sign of the move from `frm` to `to` decides the trade from `to` to the close."""
    a, b = _idx_at(day, frm), _idx_at(day, to)
    if b >= len(day) - 1 or a >= b:
        return []
    r = day.close.iat[b - 1] / day.open.iat[a] - 1
    return [(b - 1, 1 if r > 0 else -1)] if r != 0 else []


def vwap_pullback(day, after="10:00", until="22:30", slope_bars=30):
    """Trend side of VWAP with VWAP sloping that way; a bar dips to VWAP and closes back on the trend side."""
    a, u = _idx_at(day, after), _idx_at(day, until)
    v, c, h, l = (day[k].to_numpy() for k in ("vwap", "close", "high", "low"))
    out = []
    for i in range(max(a, slope_bars), min(u, len(day) - 1)):
        up = v[i] > v[i - slope_bars]
        if up and c[i] > v[i] and l[i] <= v[i]:
            out.append((i, 1))
        elif not up and c[i] < v[i] and h[i] >= v[i]:
            out.append((i, -1))
    return out


def volume_breakout(day, k=3.0, lookback=30, after="09:15", until="22:30", fade=False):
    """Volume spike (k x 60-bar average) closing beyond the prior `lookback`-bar range."""
    a, u = _idx_at(day, after), _idx_at(day, until)
    c, h, l, vol, va = (day[k_].to_numpy() for k_ in ("close", "high", "low", "volume", "vol_avg"))
    out = []
    for i in range(max(a, lookback), min(u, len(day) - 1)):
        if not np.isfinite(va[i]) or va[i] <= 0 or vol[i] < k * va[i]:
            continue
        side = 1 if c[i] > h[i - lookback:i].max() else (-1 if c[i] < l[i - lookback:i].min() else 0)
        if side:
            out.append((i, -side if fade else side))
    return out


def vwap_reversion(day, z=2.5, win=60, after="09:30", until="22:30"):
    """Fade stretches from VWAP: z-score of (close - VWAP) over a rolling window."""
    a, u = _idx_at(day, after), _idx_at(day, until)
    dev = day.close - day.vwap
    zs = (dev / dev.rolling(win, min_periods=20).std()).to_numpy()
    out = []
    for i in range(a, min(u, len(day) - 1)):
        if zs[i] > z:
            out.append((i, -1))
        elif zs[i] < -z:
            out.append((i, 1))
    return out
