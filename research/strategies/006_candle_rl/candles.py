"""Strategy 006 candle vocabulary (spec.md "Candle state"). Everything at bar t
uses bars up to t's close (mom_pct is 002's value known at d-1).

    encode(f, mom_edges) -> dict of int8 code arrays + 'ok' mask
    state_ids(codes, "S1"|"S2"|"S3") -> int array (-1 where undefined)
    named_patterns(f) -> dict name -> bool array (comparison set, no selection)
"""

import numpy as np
import pandas as pd

CL_NAMES = ["L", "M", "H"]
B_NAMES = ["bear", "range", "bull"]
R_NAMES = ["narrow", "normal", "wide"]
P_NAMES = ["UP", "DN", "FD", "FU", "IN"]
T_NAMES = ["down", "side", "up"]
M_NAMES = ["lo", "mid", "hi"]

SETS = {  # component order defines the mixed-radix id
    "S1": ["cl", "b", "p", "t", "m"],
    "S2": ["cl", "b", "r", "p", "t", "m"],
    "S3": ["cl", "b", "r", "p", "pb", "t", "m"],
}
RADIX = {"cl": 3, "b": 3, "r": 3, "p": 5, "pb": 9, "t": 3, "m": 3}


def _prev(x: np.ndarray) -> np.ndarray:
    return np.r_[np.nan, x[:-1]]


def encode(f: pd.DataFrame, mom_edges: tuple[float, float] = (0.3, 0.7)) -> dict:
    o, h, l, c = (f[k].to_numpy(dtype="float64") for k in ("open", "high", "low", "close"))
    n = len(c)
    rng = h - l
    with np.errstate(invalid="ignore", divide="ignore"):
        loc = np.where(rng > 0, (c - l) / rng, 0.5)
        body = np.where(rng > 0, (c - o) / rng, 0.0)
        atr_prev = _prev(f["atr"].to_numpy(dtype="float64"))
        rr = rng / atr_prev
    cl = np.where(loc < 1 / 3, 0, np.where(loc > 2 / 3, 2, 1))
    b = np.where(body >= 0.25, 2, np.where(body <= -0.25, 0, 1))
    r = np.where(rr < 0.75, 0, np.where(rr > 1.5, 2, 1))
    ph, pl = _prev(h), _prev(l)
    p = np.select([c > ph, c < pl, l < pl, h > ph], [0, 1, 2, 3], default=4)
    pb = np.r_[0, (cl * 3 + b)[:-1]]

    sma = pd.Series(c).rolling(50).mean().to_numpy()
    sma_lag = _prev_k(sma, 20)
    t = np.where((c > sma) & (sma > sma_lag), 2, np.where((c < sma) & (sma < sma_lag), 0, 1))
    mp = f["mom_pct"].to_numpy(dtype="float64")
    m = np.where(mp < mom_edges[0], 0, np.where(mp >= mom_edges[1], 2, 1))

    ok = (np.isfinite(atr_prev) & np.isfinite(rr) & np.isfinite(sma_lag) & np.isfinite(mp)
          & np.isfinite(ph) & (np.arange(n) >= 1))
    i8 = lambda x: x.astype(np.int8)  # noqa: E731
    return {"cl": i8(cl), "b": i8(b), "r": i8(r), "p": i8(p), "pb": i8(pb), "t": i8(t), "m": i8(m), "ok": ok}


def _prev_k(x: np.ndarray, k: int) -> np.ndarray:
    out = np.full_like(x, np.nan)
    out[k:] = x[:-k]
    return out


def state_ids(codes: dict, which: str) -> np.ndarray:
    sid = np.zeros(len(codes["ok"]), dtype=np.int64)
    for comp in SETS[which]:
        sid = sid * RADIX[comp] + codes[comp].astype(np.int64)
    return np.where(codes["ok"], sid, -1)


def n_states(which: str) -> int:
    return int(np.prod([RADIX[c] for c in SETS[which]]))


def describe(sid: int, which: str) -> str:
    """Human-readable label for a state id, e.g. 'close H | bull | FD | trend up | mom hi'."""
    parts = {}
    for comp in reversed(SETS[which]):
        parts[comp] = sid % RADIX[comp]
        sid //= RADIX[comp]
    lab = [f"close {CL_NAMES[parts['cl']]}", B_NAMES[parts["b"]]]
    if "r" in parts:
        lab.append(R_NAMES[parts["r"]])
    lab.append(P_NAMES[parts["p"]])
    if "pb" in parts:
        lab.append(f"prev[{CL_NAMES[parts['pb'] // 3]} {B_NAMES[parts['pb'] % 3]}]")
    lab += [f"trend {T_NAMES[parts['t']]}", f"mom {M_NAMES[parts['m']]}"]
    return " | ".join(lab)


def named_patterns(f: pd.DataFrame) -> dict[str, np.ndarray]:
    """Classic bullish candle patterns, our own definitions (TA-Lib isn't installed on
    the research venv). Comparison only: these are not selected or tuned."""
    o, h, l, c = (f[k].to_numpy(dtype="float64") for k in ("open", "high", "low", "close"))
    rng = h - l
    body = np.abs(c - o)
    o1, h1, l1, c1, rng1, body1 = (_prev(x) for x in (o, h, l, c, rng, body))
    o2, c2, rng2, body2 = (_prev_k(x, 2) for x in (o, c, rng, body))
    lower = np.minimum(o, c) - l
    upper = h - np.maximum(o, c)
    decline = c < _prev_k(c, 5)  # a prior decline, as the books require for reversal patterns
    with np.errstate(invalid="ignore"):
        bull, bear1, bear2 = c > o, c1 < o1, c2 < o2
        long1 = body1 >= 0.6 * rng1
        pats = {
            "bullish_engulfing": decline & bear1 & bull & (o <= c1) & (c >= o1) & (body > body1),
            "hammer": decline & (body <= 0.33 * rng) & (lower >= 2 * body) & (lower >= 0.6 * rng) & (upper <= 0.15 * rng),
            "piercing_line": decline & bear1 & long1 & bull & (o < c1) & (c > (o1 + c1) / 2) & (c < o1),
            "morning_star": decline & bear2 & (body2 >= 0.6 * rng2) & (body1 <= 0.3 * rng1) & bull & (c > (o2 + c2) / 2),
            "bullish_harami": decline & bear1 & long1 & bull & (o > c1) & (c < o1),
            "inside_bar": (h < h1) & (l > l1),
            "nr7": rng < pd.Series(rng).shift(1).rolling(6).min().to_numpy(),
            "doji": (rng > 0) & (body <= 0.1 * rng),
        }
    return {k: np.nan_to_num(v, nan=0).astype(bool) for k, v in pats.items()}
