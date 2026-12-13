"""Active swing-trading simulator on daily bars of liquid NSE stocks.
Signal at close t, buy at next open. Initial stop k*ATR below entry; size so a stop-out loses RISK of equity.
Exits: stop (gap fills at the open), chandelier trailing stop, optional target / time stop. Long only, no leverage by default."""
import pandas as pd, numpy as np
from patlib import O, H, L, Cc, IS_END
from xs import DATES, NIFTY
M = pd.read_pickle("mask500.pkl"); COLS = M.columns[M.any()]
o, h, l, c = (x[COLS].astype("float64") for x in (O, H, L, Cc))
S = pd.read_pickle("chartsig.pkl")
tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()]).groupby(level=0).max().reindex(c.index)
ATR = tr.rolling(14, min_periods=10).mean()
SMA50 = c.rolling(50, min_periods=40).mean(); SMA200 = c.rolling(200, min_periods=160).mean()
RET = c.pct_change(fill_method=None)
MOM = (c / c.shift(126) - 1) / (RET.rolling(126, min_periods=100).std() * np.sqrt(248))
NIFTY_ON = (NIFTY > NIFTY.rolling(200).mean()).reindex(DATES).fillna(False).to_numpy()
A = {k: v.to_numpy() for k, v in dict(o=o, h=h, l=l, c=c, atr=ATR, mom=MOM).items()}
MK = M[COLS].to_numpy(); UP = ((c > SMA50) & (SMA50 > SMA200)).to_numpy()
MOMRANK = MOM.where(M[COLS]).rank(axis=1, pct=True).to_numpy()
LOW10 = l.rolling(10, min_periods=8).min().to_numpy()

def signals(kind, mom_q=0.7):
    if kind == "rsi2 pullback":
        d = c.diff(); up = d.clip(lower=0).ewm(alpha=1/2).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1/2).mean()
        base = (100 - 100 / (1 + up / dn)) < 10
    elif kind == "breakout combo":
        base = S["tight base breakout"] | S["52-week high breakout"] | S["bull flag"]
    elif kind == "20-day high":
        base = c > h.shift(1).rolling(20).max()
    else:
        base = S[kind]
    x = base.reindex(columns=COLS).fillna(False).to_numpy() & MK & UP & (np.nan_to_num(MOMRANK) >= mom_q)
    return x

def run(kind="breakout combo", risk=0.01, stop_atr=2.0, trail_atr=3.0, maxpos=15, maxw=0.20, lev=1.0,
        cost=0.002, target_r=None, max_days=None, regime=True, mom_q=0.7, stop_pct=None, sig=None,
        stop_mode=None, floor=0.02, cap=0.05, skip_wide=False, trail_pct=None):
    sig = signals(kind, mom_q) if sig is None else sig
    oo, hh, ll, cc, atr, mom = A["o"], A["h"], A["l"], A["c"], A["atr"], A["mom"]
    eq = 1.0; cash = 1.0; pos = {}  # j -> dict(sh, stop, entry, r0, day, hi)
    curve = np.zeros(len(DATES)); expo = np.zeros(len(DATES)); trades = []
    pending = []
    for i in range(len(DATES)):
        # 1) entries at today's open from yesterday's signals
        for j in pending:
            if j in pos or len(pos) >= maxpos: continue
            px = oo[i, j]
            if not np.isfinite(px) or px <= 0 or not np.isfinite(atr[i - 1, j]): continue
            if stop_pct: stop = px * (1 - stop_pct)
            elif stop_mode in ("atr_capped", "structure"):
                nat = (px - stop_atr * atr[i - 1, j]) if stop_mode == "atr_capped" else LOW10[i - 1, j] * 0.995
                d = (px - nat) / px
                if skip_wide and (d > cap or not np.isfinite(d)): continue
                d = min(max(d if np.isfinite(d) else cap, floor), cap); stop = px * (1 - d)
            else: stop = px - stop_atr * atr[i - 1, j]
            rf = (px - stop) / px
            if rf <= 0.005: continue
            w = min(risk / rf, maxw)
            gross = sum(p["sh"] * (cc[i - 1, k] if np.isfinite(cc[i - 1, k]) else p["entry"]) for k, p in pos.items())
            room = lev * eq - gross
            val = min(w * eq, room)
            if val < 0.02 * eq: continue
            sh = val / px; cash -= val * (1 + cost)
            pos[j] = dict(sh=sh, stop=stop, entry=px, r0=px - stop, day=i, hi=px, eq0=eq)
        pending = []
        # 2) exits during today
        for j in list(pos):
            p = pos[j]; op, hi_, lo, cl = oo[i, j], hh[i, j], ll[i, j], cc[i, j]
            if not np.isfinite(cl): continue
            exitpx = None
            if i > p["day"] or True:
                if op <= p["stop"]: exitpx = op
                elif lo <= p["stop"]: exitpx = p["stop"]
                elif target_r and hi_ >= p["entry"] + target_r * p["r0"]: exitpx = max(op, p["entry"] + target_r * p["r0"])
            if exitpx is None and max_days and i - p["day"] >= max_days: exitpx = cl
            if exitpx is not None:
                cash += p["sh"] * exitpx * (1 - cost)
                pnl = p["sh"] * (exitpx * (1 - cost) - p["entry"] * (1 + cost))
                trades.append((DATES[p["day"]], DATES[i], COLS[j], (exitpx - p["entry"]) / p["r0"], pnl / p["eq0"], i - p["day"]))
                del pos[j]; continue
            p["hi"] = max(p["hi"], cl)
            if trail_atr and np.isfinite(atr[i, j]): p["stop"] = max(p["stop"], p["hi"] - trail_atr * atr[i, j])
            if trail_pct: p["stop"] = max(p["stop"], p["hi"] * (1 - trail_pct))
        # 3) mark to market
        eq = cash + sum(p["sh"] * (cc[i, j] if np.isfinite(cc[i, j]) else p["entry"]) for j, p in pos.items())
        curve[i] = eq
        expo[i] = (eq - cash) / eq if eq > 0 else 0
        # 4) today's signals for tomorrow, strongest momentum first
        if (not regime or NIFTY_ON[i]) and len(pos) < maxpos:
            js = np.flatnonzero(sig[i])
            if len(js): pending = list(js[np.argsort(-np.nan_to_num(mom[i, js]))][: maxpos * 2])
    ser = pd.Series(curve, index=DATES); r = ser.pct_change().fillna(0)
    T = pd.DataFrame(trades, columns=["in", "out", "sym", "R", "pnl_eq", "days"])
    run.expo = pd.Series(expo, index=DATES)
    return r, T

def summary(r, T, name=""):
    out = {"rule": name}
    for per, sel_r, sel_t in (("IS", r.index <= IS_END, T["in"] <= IS_END), ("OOS", r.index > IS_END, T["in"] > IS_END)):
        x = r[sel_r]; x = x[x.index >= pd.Timestamp("2011-07-01")]; t = T[sel_t]
        eq = (1 + x).cumprod(); yrs = len(x) / 248
        out.update({f"{per}_ann": (eq.iloc[-1] ** (1 / yrs) - 1) * 100, f"{per}_dd": (eq / eq.cummax() - 1).min() * 100,
                    f"{per}_sh": x.mean() / x.std() * np.sqrt(248), f"{per}_trades/yr": len(t) / yrs,
                    f"{per}_win%": (t.pnl_eq > 0).mean() * 100, f"{per}_avgR": t.R.mean(),
                    f"{per}_worst_loss%eq": t.pnl_eq.min() * 100})
    return out
