"""Strategy 006 engine: turns the stack-D panel into an experience dataset.

For every candidate bar t (tradeable, candle state defined, entry next open
feasible under the stop rules), it precomputes:
  * E: the fixed-exit trade (signal-candle stop, trail to newly confirmed swing
    lows, time exit at the close of bar e + e_bars - 1);
  * M: the hold/sell transition path for up to m_bars bars (protective stop only),
    as per-step gross rewards (in R) and unit costs (price / risk), so any cost
    model is applied as r = gross - cost_side * unit.

Everything is known at the close of t except the entry open, which is the fill.

    build(mech) -> Dataset (cached in research/data/s006_ds_<key>.pkl)
"""

import hashlib
import pickle
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "strategies" / "002_trap_pullback_wholesale"))
sys.path.insert(0, str(ROOT / "common"))
import candles  # noqa: E402

DATA = ROOT / "data"
COST_SIDE = {"cash": 0.0015, "fut": 0.00065}
HELD_EDGES = np.array([1, 2, 5, 10])  # bars held at the close: 1 | 2 | 3-5 | 6-10 | 11-20
UR_EDGES = np.array([-0.5, 0.0, 1.0, 2.0])  # unrealised R: <-0.5 | -0.5-0 | 0-1 | 1-2 | >2
N_X = 15 * 5 * 5 * 3  # long states: (CL x P) x held x unrealised R x T


@dataclass(frozen=True)
class Mech:
    stop_buf: float = 0.1
    e_bars: int = 10
    m_bars: int = 20
    min_risk_atr: float = 0.5
    max_risk: float = 0.08
    mom_edges: tuple = (0.3, 0.7)

    def key(self) -> str:
        return hashlib.md5(repr(sorted(asdict(self).items())).encode()).hexdigest()[:10]


def x_state(cl, p, held, ur, t):
    hb = np.searchsorted(HELD_EDGES, held, side="left")  # 1->0, 2->1, 3-5->2, 6-10->3, 11+->4
    ub = np.searchsorted(UR_EDGES, ur, side="right")
    return (((cl.astype(np.int64) * 5 + p) * 5 + hb) * 5 + ub) * 3 + t


def symbol_block(f: pd.DataFrame, mech: Mech) -> dict | None:
    o, h, l, c = (f[k].to_numpy(dtype="float64") for k in ("open", "high", "low", "close"))
    atr = f["atr"].to_numpy(dtype="float64")
    trail = f["trail_sl"].to_numpy(dtype="float64")
    flagged = f["flagged"].to_numpy(dtype=bool)
    n = len(c)
    codes = candles.encode(f, mech.mom_edges)
    pats = candles.named_patterns(f)
    tr_ok = f["tradeable"].to_numpy(dtype=bool)

    t = np.flatnonzero(codes["ok"] & tr_ok & np.isfinite(atr) & (np.arange(n) + 1 < n))
    if len(t) == 0:
        return None
    e = t + 1
    stop0 = np.minimum(l[t], l[t - 1]) - mech.stop_buf * atr[t]
    risk = o[e] - stop0
    feas = (risk > 0) & (risk >= mech.min_risk_atr * atr[t]) & (risk <= mech.max_risk * o[e])
    t, e, stop0, risk = t[feas], e[feas], stop0[feas], risk[feas]
    N = len(t)
    if N == 0:
        return None
    last = n - 1

    # ---- E: fixed exit -------------------------------------------------------------------------------
    stop = stop0.copy()
    alive = np.ones(N, bool)
    ex_px, ex_bar = np.full(N, np.nan), np.full(N, -1)
    reason = np.zeros(N, np.int8)  # 1 stop, 2 trail stop, 3 time, 4 end-of-data
    trailed = np.zeros(N, bool)
    base = trail[t]
    for k in range(mech.e_bars):
        i = e + k
        eod = alive & (i > last)
        ex_px[eod], ex_bar[eod], reason[eod] = c[last], last, 4
        alive &= ~eod
        ii = np.minimum(i, last)
        if k > 0:
            j = ii - 1
            new_low = np.isfinite(trail[j]) & (trail[j] != base)
            cand = trail[j] - mech.stop_buf * atr[j]
            up = alive & new_low & (cand > stop)
            stop[up], trailed[up] = cand[up], True
            gap = alive & (o[ii] <= stop)
            ex_px[gap], ex_bar[gap], reason[gap] = o[ii][gap], ii[gap], np.where(trailed[gap], 2, 1)
            alive &= ~gap
        hit = alive & (l[ii] <= stop)
        ex_px[hit], ex_bar[hit], reason[hit] = stop[hit], ii[hit], np.where(trailed[hit], 2, 1)
        alive &= ~hit
        if k == mech.e_bars - 1:
            ex_px[alive], ex_bar[alive], reason[alive] = c[ii][alive], ii[alive], 3
    e_r_gross = (ex_px - o[e]) / risk
    e_unit = (o[e] + ex_px) / risk
    cflag = np.cumsum(flagged)
    e_flag = (cflag[ex_bar] - np.r_[0, cflag][t]) > 0

    # ---- M: transition paths (protective stop only) ---------------------------------------------------
    K = mech.m_bars
    stopped0 = l[e] <= stop0
    r0 = np.where(stopped0, (stop0 - o[e]) / risk, (c[e] - o[e]) / risk)
    u0 = o[e] / risk  # entry cost unit
    u0_term = np.where(stopped0, stop0 / risk, 0.0)  # exit cost unit if stopped on the entry bar
    alive_k = np.zeros((N, K), bool)  # alive at the close of bar e+k
    xs = np.full((N, K), -1, np.int32)
    sell_g = np.zeros((N, K), np.float32)
    sell_u = np.zeros((N, K), np.float32)
    hold_g = np.zeros((N, K), np.float32)
    hold_u = np.zeros((N, K), np.float32)  # exit cost unit when holding ends in a stop
    hold_term = np.zeros((N, K), bool)
    eod_k = np.zeros((N, K), bool)  # bar e+k is the last bar of data: only "sell at close" is available
    al = ~stopped0 & (e <= last)
    for k in range(K):
        i = e + k
        ii = np.minimum(i, last)
        al &= i <= last
        alive_k[:, k] = al
        ur = (c[ii] - o[e]) / risk
        xs[:, k] = np.where(al, x_state(codes["cl"][ii], codes["p"][ii], k + 1, ur, codes["t"][ii]), -1)
        nxt = i + 1
        end = al & ((k == K - 1) | (nxt > last))
        eod_k[:, k] = al & (nxt > last) & (k < K - 1)
        # sell: next open, or the close if this is the forced/last bar
        nn = np.minimum(nxt, last)
        sg = np.where(end, 0.0, (o[nn] - c[ii]) / risk)
        su = np.where(end, c[ii] / risk, o[nn] / risk)
        sell_g[:, k], sell_u[:, k] = np.where(al, sg, 0), np.where(al, su, 0)
        if k == K - 1:
            break
        go = al & ~end
        gap = go & (o[nn] <= stop0)
        hit = go & ~gap & (l[nn] <= stop0)
        px = np.where(gap, o[nn], np.where(hit, stop0, c[nn]))
        hold_g[:, k] = np.where(go, (px - c[ii]) / risk, 0)
        hold_u[:, k] = np.where(gap | hit, px / risk, 0)
        hold_term[:, k] = gap | hit
        al = go & ~(gap | hit)
    m_last = np.minimum(e + K, last)
    m_flag = (cflag[m_last] - np.r_[0, cflag][t]) > 0

    pat_bits = np.zeros(N, np.int16)
    for bit, name in enumerate(PATTERNS):
        pat_bits |= (pats[name][t].astype(np.int16) << bit)
    ts = pd.DatetimeIndex(f.index)
    return {
        "bar": t, "e": e, "entry_ts": ts[e].to_numpy(), "risk_frac": risk / o[e],
        **{k: codes[k][t] for k in ("cl", "b", "r", "p", "pb", "m")}, "tr": codes["t"][t],
        "e_r_gross": e_r_gross, "e_unit": e_unit, "e_exit_bar": ex_bar, "e_reason": reason, "e_flag": e_flag,
        "m_r0": r0, "m_u0": u0, "m_u0_term": u0_term, "m_flag": m_flag,
        "alive": alive_k, "xs": xs, "sell_g": sell_g, "sell_u": sell_u, "hold_g": hold_g, "hold_u": hold_u,
        "hold_term": hold_term, "eod": eod_k, "pat": pat_bits, "ts": ts.to_numpy(),
    }


PATTERNS = ["bullish_engulfing", "hammer", "piercing_line", "morning_star", "bullish_harami", "inside_bar", "nr7", "doji"]
ROW_KEYS = ["bar", "e", "entry_ts", "risk_frac", "cl", "b", "r", "p", "pb", "tr", "m", "e_r_gross", "e_unit",
            "e_exit_bar", "e_reason", "e_flag", "m_r0", "m_u0", "m_u0_term", "m_flag", "pat"]
MAT_KEYS = ["alive", "xs", "sell_g", "sell_u", "hold_g", "hold_u", "hold_term", "eod"]


class Dataset:
    """rows: DataFrame, one per candidate; mats: dict of (N, K) arrays aligned with rows;
    ts: dict symbol -> bar timestamps (for exit dates)."""

    def __init__(self, rows: pd.DataFrame, mats: dict, ts: dict, mech: Mech):
        self.rows, self.mats, self.ts, self.mech = rows, mats, ts, mech

    def exit_ts(self, idx: np.ndarray, bar: np.ndarray) -> np.ndarray:
        out = np.empty(len(idx), dtype="datetime64[ns]")
        sym = self.rows["symbol"].to_numpy()[idx]
        for s in np.unique(sym):
            w = sym == s
            out[w] = self.ts[s][bar[w]]
        return out


def build(mech: Mech = Mech(), refresh: bool = False, fe: dict | None = None) -> Dataset:
    cache = DATA / f"s006_ds_{mech.key()}.pkl"
    if cache.exists() and not refresh and fe is None:
        return pickle.loads(cache.read_bytes())
    save = fe is None
    if fe is None:
        import features  # noqa: PLC0415  (strategy 002's stack-D feature cache)

        fe = features.build("D")
    blocks, mats, tss = [], {k: [] for k in MAT_KEYS}, {}
    for sym, f in fe.items():
        bl = symbol_block(f, mech)
        if bl is None:
            continue
        blocks.append(pd.DataFrame({"symbol": sym, **{k: bl[k] for k in ROW_KEYS}}))
        for k in MAT_KEYS:
            mats[k].append(bl[k])
        tss[sym] = bl["ts"]
    rows = pd.concat(blocks, ignore_index=True)
    rows["symbol"] = rows["symbol"].astype("category")
    rows["year"] = pd.DatetimeIndex(rows["entry_ts"]).year
    ds = Dataset(rows, {k: np.concatenate(v) for k, v in mats.items()}, tss, mech)
    if save:
        cache.write_bytes(pickle.dumps(ds, protocol=pickle.HIGHEST_PROTOCOL))
    return ds

