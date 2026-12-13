"""YTC price-action setups (Lance Beggs, "Your Trading Coach") as exact rules.

YTC is discretionary: the trader reads structure and judges each setup.
To backtest it, every judgement below is replaced by a fixed rule with a
parameter. The defaults are a starting point, not Beggs' own numbers; tune
them against your own charts.

Everything is computed bar by bar from data known at that bar's close, so
the result for bar i never changes when later bars arrive (no lookahead).

Building blocks
---------------
Swing points
    A bar is a swing high when its high is above the highs of the
    `strength` bars before it and not below the `strength` bars after it
    (swing lows mirrored). It is only known `strength` bars later, so it
    is used from that bar on.

Trend (YTC's higher-timeframe structure)
    From swings of `trend_strength` (bigger swings, standing in for the
    higher timeframe): up = last swing high above the one before AND last
    swing low above the one before; down mirrored; anything else is
    sideways. An uptrend ends when a close breaks below the last swing low
    (downtrend: above the last swing high).

Levels and zones
    Support = confirmed swing lows, resistance = confirmed swing highs
    (the latest `max_levels` of each). A level is a zone of
    +/- `zone_atr` x ATR(14) around its price.
    A support is broken when a close stays below it for `within` bars;
    it then becomes resistance ("broken support"), and the reverse for
    resistance.

Trigger
    YTC enters on a break of the signal bar. Here a long triggers when the
    bar closes above the previous bar's high (short: below its low). The
    backtest engine fills at the next bar's open.

Setups (long side; short side is the mirror image)
--------------------------------------------------
PB  (pullback)          Trend is up. The highest high of the last
                        `pb_lookback` bars is at least `min_pb_bars` bars
                        back, the pullback since then is at least
                        `away_atr` ATR deep and stays above the last swing
                        low, and the trigger fires before a new high.
BPB (breakout pullback) A resistance broke and turned support within the
                        last `bpb_bars` bars, price moved at least
                        `away_atr` ATR above it, then pulled back into its
                        zone in the last `within` bars without closing
                        below the zone, and the trigger fires above it.
TST (test)              Price dipped into an unbroken support zone in the
                        last `within` bars without trading below the level
                        itself, and the trigger fires above the level.
BOF (breakout failure)  Price traded below a support in the last `within`
                        bars but did not stay below it (no `within`-bar
                        close below), and the trigger fires back above it.

Trend filter (`trend` param): "with" (trend must be up for a long),
"not_against" (up or sideways) or "any". PB always needs the trend.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.analysis.studies import atr

SETUPS = ("pb", "bpb", "tst", "bof")

DEFAULTS: dict = {
    "strength": 2,  # bars each side for a swing point (levels)
    "trend_strength": 5,  # bars each side for trend swings (higher-timeframe proxy)
    "zone_atr": 0.25,  # zone half-width around a level, in ATR(14)
    "within": 3,  # bars a test / failure / pullback may take
    "bpb_bars": 20,  # how recent the breakout must be for a BPB
    "away_atr": 0.5,  # how far price must move away (BPB) or pull back (PB), in ATR
    "min_pb_bars": 2,  # bars of pullback before a PB trigger counts
    "pb_lookback": 20,  # bars searched for the trend leg's high
    "max_levels": 6,  # most recent swing levels kept per side
    "trend": "not_against",  # with | not_against | any
}


def params(p: dict) -> dict:
    out = {**DEFAULTS, **{k: v for k, v in p.items() if k in DEFAULTS}}
    for k in ("strength", "trend_strength", "within", "bpb_bars", "min_pb_bars", "pb_lookback", "max_levels"):
        out[k] = max(1, int(out[k]))
    for k in ("zone_atr", "away_atr"):
        out[k] = float(out[k])
    return out


def pivots(high: np.ndarray, low: np.ndarray, strength: int) -> tuple[np.ndarray, np.ndarray]:
    """Swing high / low flags at the pivot bar (known `strength` bars later)."""
    n = len(high)
    sh = np.zeros(n, bool)
    sl = np.zeros(n, bool)
    for i in range(strength, n - strength):
        left_h, right_h = high[i - strength:i], high[i + 1:i + strength + 1]
        left_l, right_l = low[i - strength:i], low[i + 1:i + strength + 1]
        sh[i] = high[i] > left_h.max() and high[i] >= right_h.max()
        sl[i] = low[i] < left_l.min() and low[i] <= right_l.min()
    return sh, sl


def trend(high: np.ndarray, low: np.ndarray, close: np.ndarray, strength: int) -> np.ndarray:
    """+1 up, -1 down, 0 sideways on each bar, from swings of `strength`."""
    n = len(close)
    sh, sl = pivots(high, low, strength)
    highs: list[float] = []
    lows: list[float] = []
    out = np.zeros(n, dtype=int)
    for i in range(n):
        j = i - strength  # pivot confirmed on this bar
        if j >= 0:
            if sh[j]:
                highs.append(float(high[j]))
            if sl[j]:
                lows.append(float(low[j]))
        if len(highs) < 2 or len(lows) < 2:
            continue
        up = highs[-1] > highs[-2] and lows[-1] > lows[-2]
        down = highs[-1] < highs[-2] and lows[-1] < lows[-2]
        if up and close[i] >= lows[-1]:
            out[i] = 1
        elif down and close[i] <= highs[-1]:
            out[i] = -1
    return out


@dataclass
class _Level:
    price: float
    born: int
    pierced: int | None = None  # last bar that traded beyond the level
    broken: int | None = None  # first close beyond, while still unconfirmed
    flipped: int | None = None  # bar the break was confirmed (role reversed)
    extreme: float = 0.0  # furthest price away since the flip (for BPB)
    moved: int | None = None  # bar price first got `away_atr` ATR beyond (for BPB)


def _long_setups(h, l, c, a, tr, p) -> dict[str, np.ndarray]:
    """All four long setups. Short setups run this on mirrored prices."""
    n = len(c)
    out = {s: np.zeros(n, bool) for s in SETUPS}
    strength, within, k = p["strength"], p["within"], p["max_levels"]
    sh, sl = pivots(h, l, strength)
    supports: list[_Level] = []  # swing lows, still support
    resistances: list[_Level] = []  # swing highs, still resistance
    flipped: list[_Level] = []  # broken resistance, now support (BPB)
    last_low: float | None = None  # latest trend-sized swing low (PB structure)
    ts = p["trend_strength"]
    _, tsl = pivots(h, l, ts)

    for i in range(n):
        j = i - strength
        if j >= 0:
            if sl[j]:
                supports.append(_Level(float(l[j]), i))
                supports = supports[-k:]
            if sh[j]:
                resistances.append(_Level(float(h[j]), i))
                resistances = resistances[-k:]
        jt = i - ts
        if jt >= 0 and tsl[jt]:
            last_low = float(l[jt])

        # Level states at this close.
        for s in list(supports):
            if l[i] < s.price:
                s.pierced = i
            if c[i] < s.price:
                if s.broken is None:
                    s.broken = i
                elif i - s.broken >= within:
                    supports.remove(s)  # held below: no longer support
            elif s.broken is not None:
                s.broken = None  # recovered within the window
        for r in list(resistances):
            if c[i] > r.price:
                if r.broken is None:
                    r.broken = i
                elif i - r.broken >= within:
                    resistances.remove(r)
                    r.flipped, r.extreme = i, float(h[i])
                    flipped.append(r)
                    flipped[:] = flipped[-k:]
            elif r.broken is not None:
                r.broken = None
        for f in list(flipped):
            f.extreme = max(f.extreme, float(h[i]))
            if f.moved is None and np.isfinite(a[i]) and f.extreme >= f.price + p["away_atr"] * a[i]:
                f.moved = i
            if i - f.flipped > p["bpb_bars"]:
                flipped.remove(f)

        if i == 0 or not np.isfinite(a[i]):
            continue
        trigger = c[i] > h[i - 1]
        if not trigger:
            continue
        zone = p["zone_atr"] * a[i]
        start = max(0, i - within + 1)

        def low_since(first: int) -> float:
            """Lowest low from `first` (no earlier than the window) to now."""
            first = max(start, first)
            return float(l[first:i + 1].min()) if first <= i else np.inf
        allowed = (
            p["trend"] == "any"
            or (p["trend"] == "with" and tr[i] == 1)
            or (p["trend"] == "not_against" and tr[i] >= 0)
        )

        if allowed:
            for s in supports:
                if c[i] <= s.price:
                    continue
                # Only bars after the swing was confirmed count as a test.
                touched = low_since(s.born) <= s.price + zone
                pierced = s.pierced is not None and s.pierced >= start
                if touched and not pierced:
                    out["tst"][i] = True
                if pierced and s.broken is None:
                    out["bof"][i] = True
            for f in flipped:
                if c[i] <= f.price:
                    continue
                if f.moved is None:
                    continue  # never moved away: no pullback yet
                held = float(c[f.flipped:i + 1].min()) >= f.price - zone
                # The pullback must come after the move away.
                if held and low_since(f.moved + 1) <= f.price + zone:
                    out["bpb"][i] = True

        if tr[i] == 1:
            lb = p["pb_lookback"]
            lo = max(0, i - lb)
            if i - lo >= 2:
                window = h[lo:i]
                jh = lo + int(np.argmax(window))
                leg_high = float(h[jh])
                bars_back = i - 1 - jh
                pb_low = float(l[jh + 1:i + 1].min()) if jh + 1 <= i else leg_high
                deep = leg_high - pb_low >= p["away_atr"] * a[i]
                intact = last_low is None or pb_low > last_low
                if bars_back >= p["min_pb_bars"] and deep and intact and c[i] < leg_high:
                    out["pb"][i] = True
    return out


def analyse(df: pd.DataFrame, p: dict) -> dict[str, dict[str, np.ndarray]]:
    """{"long": {setup: bool[]}, "short": {...}, "trend": int[]} for `df`."""
    p = params(p)
    df = df.reset_index(drop=True)
    h, l, c = (df[x].to_numpy(dtype=float) for x in ("high", "low", "close"))
    a = atr(df, 14).to_numpy()
    tr = trend(h, l, c, p["trend_strength"])
    long_ = _long_setups(h, l, c, a, tr, p)
    # Short = long rules on the price chart turned upside down.
    short = _long_setups(-l, -h, -c, a, -tr, p)
    return {"long": long_, "short": short, "trend": tr}


def setup_signal(df: pd.DataFrame, p: dict, setup: str) -> pd.Series:
    side = "short" if p.get("direction", "long") == "short" else "long"
    q = dict(p)
    if setup == "pb":
        q["trend"] = "with"
    return pd.Series(analyse(df, q)[side][setup], index=df.index)


def trend_signal(df: pd.DataFrame, p: dict) -> pd.Series:
    q = params(p)
    want = {"up": 1, "down": -1, "sideways": 0}[p.get("direction", "up")]
    h, l, c = (df[x].to_numpy(dtype=float) for x in ("high", "low", "close"))
    return pd.Series(trend(h, l, c, q["trend_strength"]) == want, index=df.index)


NAMES = {
    "pb": "YTC pullback (PB)",
    "bpb": "YTC breakout pullback (BPB)",
    "tst": "YTC test of S/R (TST)",
    "bof": "YTC breakout failure (BOF)",
}
