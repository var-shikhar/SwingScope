"""Point-in-time benchmarks only (RETEST_PLAN.md, lesson 1).

DO NOT use strategies/002_trap_pullback_wholesale/backtest.py: benchmarks() for equal-weight
buy & hold: it holds every symbol that EVER had futures, including later joiners (lookahead,
+3-6% CAGR; found in 007).

    ew_buy_hold(cf, tradeable, dates, start, end, universe=None) -> pd.Series (equity curve)
    stats(series) -> {cagr%, maxdd%, sharpe}
"""

import math

import numpy as np
import pandas as pd


def ew_buy_hold(cf: np.ndarray, tradeable: np.ndarray, dates: pd.DatetimeIndex, start: str, end: str,
                universe: np.ndarray | None = None) -> pd.Series:
    """Equal-weight buy & hold of the names tradeable on the FIRST day of the window (no rebalancing;
    a name that stops trading keeps its last price)."""
    C = pd.DataFrame(cf, index=dates).loc[start:end]
    i0 = dates.searchsorted(C.index[0])
    ok = tradeable[i0] & np.isfinite(C.iloc[0].to_numpy())
    if universe is not None:
        ok &= universe
    first = np.flatnonzero(ok)
    return (C.iloc[:, first] / C.iloc[0, first]).ffill().mean(axis=1)


def stats(e: pd.Series) -> dict:
    e = e.dropna()
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    r = e.pct_change().dropna()
    return {"cagr%": ((e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1) * 100, "maxdd%": (e / e.cummax() - 1).min() * 100,
            "sharpe": r.mean() / r.std() * math.sqrt(252) if r.std() > 0 else float("nan")}
