"""Candidate intraday strategies on Nifty 1-min bars. No lookahead."""
import numpy as np
import pandas as pd

from harness import Days, Trade, manage


def orb(D: Days, or_min=15, stop_mode="opposite", target_r=None, last_entry=60, direction="both"):
    """Opening-range breakout: first `or_min` minutes set the range; first
    1-min close beyond it (before `last_entry` min) enters next bar open.
    Stop at the opposite side (or mid); exit at target or 15:28."""
    out = []
    for day, b in zip(D.dates, D.bars):
        n = or_min
        hi, lo = b["h"][:n].max(), b["l"][:n].min()
        for i in range(n, min(last_entry, len(b["c"]) - 2)):
            side = 1 if b["c"][i] > hi else -1 if b["c"][i] < lo else 0
            if side == 0 or (direction == "long" and side < 0) or (direction == "short" and side > 0):
                continue
            stop = (lo if side > 0 else hi) if stop_mode == "opposite" else (hi + lo) / 2
            entry_px = b["o"][i + 1]
            risk = abs(entry_px - stop)
            tgt = entry_px + side * target_r * risk if target_r else None
            e, x, why, mins = manage(b, i + 1, side, stop, tgt)
            out.append(Trade(day, side, e, x, why, mins))
            break
    return out


def first_candle(D: Days, n=5, target_r=10):
    """Zarattini-style 5-min ORB: trade in the direction of the first n-minute
    candle at the open of minute n, stop at that candle's far end."""
    out = []
    for day, b in zip(D.dates, D.bars):
        o, c = b["o"][0], b["c"][n - 1]
        if c == o:
            continue
        side = 1 if c > o else -1
        hi, lo = b["h"][:n].max(), b["l"][:n].min()
        stop = lo if side > 0 else hi
        e = b["o"][n]
        tgt = e + side * target_r * abs(e - stop)
        e, x, why, mins = manage(b, n, side, stop, tgt)
        out.append(Trade(day, side, e, x, why, mins))
    return out


def noise_area(D: Days, lookback=14, k=1.0, check_every=30, start_min=30, vwap_trail=True, direction="both"):
    """Intraday momentum (Zarattini, Aziz & Barbon 2024, 'Beat the Market').
    sigma(t) = mean over the last `lookback` days of |close(t)/open - 1|.
    Upper band = max(open, prev close) * (1 + k*sigma(t)); lower mirrored.
    At each check time, long above the upper band, short below the lower.
    Stop: the band, trailed with VWAP-free version (band or entry-side band).
    Exit at 15:28 or when price crosses back through the trailing level."""
    out = []
    moves = []  # per past day: |c(t)/open - 1| array (len 375)
    prev_close = None
    for day, b in zip(D.dates, D.bars):
        L = len(b["c"])
        mv = np.abs(b["c"] / b["o"][0] - 1)
        if prev_close is not None and len(moves) >= lookback:
            hist = np.vstack([x[:L] if len(x) >= L else np.pad(x, (0, L - len(x)), mode="edge") for x in moves[-lookback:]])
            sigma = hist.mean(axis=0) * k
            up_ref, dn_ref = max(b["o"][0], prev_close), min(b["o"][0], prev_close)
            upper, lower = up_ref * (1 + sigma), dn_ref * (1 - sigma)
            # cumulative typical-price average as a VWAP stand-in (index has no volume)
            tp = (b["h"] + b["l"] + b["c"]) / 3
            avgp = np.cumsum(tp) / np.arange(1, L + 1)
            pos = 0
            i = start_min
            while i < L - 2:
                if pos == 0 and (i - start_min) % check_every == 0 and i <= 345:
                    side = 1 if b["c"][i] > upper[i] else -1 if b["c"][i] < lower[i] else 0
                    if side and not ((direction == "long" and side < 0) or (direction == "short" and side > 0)):
                        def trail(j, side=side):
                            band = upper[j] if side > 0 else lower[j]
                            if vwap_trail:
                                return max(band, avgp[j]) if side > 0 else min(band, avgp[j])
                            return band
                        stop0 = trail(i)
                        e, x, why, mins = manage(b, i + 1, side, stop0, None, trail=trail)
                        out.append(Trade(day, side, e, x, why, mins))
                        i = i + 1 + mins
                        # one re-entry allowed later in the day at the next check
                        i = start_min + ((i - start_min) // check_every + 1) * check_every
                        continue
                i += 1
        moves.append(mv)
        prev_close = b["c"][-1]
    return out


def first_half_hour(D: Days, entry_min=345, signal_min=30, threshold=0.0):
    """Gao, Han, Li & Zhou (2018): return from previous close to 09:45
    predicts the last half hour. Enter 14:59, exit 15:28."""
    out = []
    prev_close = None
    for day, b in zip(D.dates, D.bars):
        if prev_close is not None and len(b["c"]) > entry_min + 2:
            r = b["c"][signal_min - 1] / prev_close - 1
            if abs(r) * 100 > threshold:
                side = 1 if r > 0 else -1
                e, x, why, mins = manage(b, entry_min, side)
                out.append(Trade(day, side, e, x, why, mins))
        prev_close = b["c"][-1]
    return out


def gap_fade(D: Days, min_gap=0.3, max_gap=1.5, target="prev_close", stop_mult=1.0):
    """Fade an opening gap of min..max % toward the previous close; stop at
    the same distance beyond the open; exit EOD."""
    out = []
    prev_close = None
    for day, b in zip(D.dates, D.bars):
        if prev_close is not None:
            g = (b["o"][0] / prev_close - 1) * 100
            if min_gap <= abs(g) <= max_gap:
                side = -1 if g > 0 else 1
                e = b["o"][1]
                dist = abs(e - prev_close)
                stop = e - side * stop_mult * dist
                e, x, why, mins = manage(b, 1, side, stop, prev_close)
                out.append(Trade(day, side, e, x, why, mins))
        prev_close = b["c"][-1]
    return out
