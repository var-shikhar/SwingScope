"""Strategy 009 feature library and cross-sectional IC study (dev symbols only).

Every feature is known at the close of the weekly signal day d (the week's last
session). Targets: return from the open of d+1 to the open after the next 1 / 4
weekly signal days (what a weekly book actually earns).

    research/.venv/bin/python research/strategies/009_factor_lab/factors.py      # IC table -> out/ic.csv
"""

import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import labdata  # noqa: E402

OUT = HERE / "out"
ERAS = {"2006-12": ("2006-01-01", "2012-12-31"), "2013-18": ("2013-01-01", "2018-12-31"), "2019-26": ("2019-01-01", "2026-12-31")}

# sign convention: higher feature value = expected higher return (by the source's claim)
SOURCES = {
    "mom_12_1": "Jegadeesh & Titman 1993", "mom_6_1": "Jegadeesh & Titman 1993", "mom_3_skip1w": "short momentum",
    "radj": "NSE momentum index / 007", "rev_1w": "Lehmann 1990, Jegadeesh 1990 (reversal)", "rev_1m": "Jegadeesh 1990",
    "high52": "George & Hwang 2004", "lowvol_63": "Blitz & van Vliet 2007", "lowbeta_252": "Frazzini & Pedersen 2014 (BAB)",
    "low_idio_63": "Ang et al. 2006 (idio vol puzzle)", "low_max_21": "Bali, Cakici & Whitelaw 2011 (MAX)",
    "low_skew_63": "Boyer et al. 2010 (skewness)", "small_size": "Banz 1981 (size, traded value proxy)",
    "vol_shock": "Gervais, Kaniel & Mingelgrin 2001 (high-volume return premium)", "dist_sma200": "trend / Faber",
    "r2_90": "Clenow (smoothness)", "overnight_252": "Lou, Polk & Skouras 2019 (overnight momentum)",
    "intraday_252": "Lou, Polk & Skouras 2019 (intraday)", "seasonal": "Heston & Sadka 2008", "frog": "Da, Gurun & Warachka 2014",
    "week_close_loc": "weekly IBS (reversal)", "range_compress": "volatility contraction (practitioner)",
    "near_20d_high": "breakout proximity (practitioner)", "low_amihud": "Amihud 2002 (illiquidity, sign: liquid)",
    "amihud": "Amihud 2002 (illiquidity premium)",
}


def signal_days(L: dict) -> np.ndarray:
    w = L["week"]
    n = len(w)
    return np.array([i for i in range(n - 1) if w[i + 1] != w[i]])


def compute(L: dict) -> dict:
    """Weekly-sampled features: dict name -> (n_signal_days, n_symbols) float32."""
    cache = labdata.DATA / "s009_feats.pkl"
    if cache.exists():
        return pickle.loads(cache.read_bytes())
    sd = signal_days(L)
    cf = pd.DataFrame(L["cf"])
    O, H, Lo = pd.DataFrame(L["open"]), pd.DataFrame(L["high"]), pd.DataFrame(L["low"])
    V = pd.DataFrame(L["value"])
    r = cf.pct_change(fill_method=None)
    rm = pd.Series(L["nifty"]).pct_change()
    F = {}

    def put(name, df):
        F[name] = np.asarray(df)[sd].astype("float32")

    put("mom_12_1", cf.shift(21) / cf.shift(252) - 1)
    put("mom_6_1", cf.shift(21) / cf.shift(126) - 1)
    put("mom_3_skip1w", cf.shift(5) / cf.shift(63) - 1)
    from book import panel  # noqa: PLC0415
    put("radj", panel()["radj"])
    put("rev_1w", -(cf / cf.shift(5) - 1))
    put("rev_1m", -(cf / cf.shift(21) - 1))
    put("high52", cf / H.rolling(252, min_periods=200).max())
    put("lowvol_63", -r.rolling(63, min_periods=50).std())
    var_m = rm.rolling(252, min_periods=200).var()
    cov = r.apply(lambda c: c.rolling(252, min_periods=200).cov(rm))
    beta = cov.div(var_m, axis=0)
    put("lowbeta_252", -beta)
    e = r.sub(beta.mul(rm, axis=0))
    put("low_idio_63", -e.rolling(63, min_periods=50).std())
    put("low_max_21", -r.rolling(21, min_periods=15).max())
    put("low_skew_63", -r.rolling(63, min_periods=50).skew())
    put("small_size", -np.log(V.rolling(63, min_periods=40).median()))
    put("vol_shock", np.log(V.rolling(5, min_periods=3).mean() / V.rolling(63, min_periods=40).mean()))
    put("dist_sma200", cf / cf.rolling(200).mean() - 1)
    y = np.log(cf)
    t = pd.Series(np.arange(len(cf), dtype=float))
    w = 90
    my, mt = y.rolling(w).mean(), t.rolling(w).mean()
    cv = y.mul(t, axis=0).rolling(w).mean().sub(my.mul(mt, axis=0))
    vt = (w * w - 1) / 12.0
    put("r2_90", cv ** 2 / (vt * y.rolling(w).var(ddof=0)))
    on = np.log(O / cf.shift(1))
    intra = np.log(cf / O)
    put("overnight_252", on.rolling(252, min_periods=200).sum())
    put("intraday_252", intra.rolling(252, min_periods=200).sum())
    seas = sum((cf.shift(252 * k - 21) / cf.shift(252 * k) - 1) for k in range(1, 6)) / 5
    put("seasonal", seas)
    rs = r.shift(5)
    pos = (rs > 0).astype(float).where(rs.notna()).rolling(247, min_periods=200).mean()
    neg = (rs < 0).astype(float).where(rs.notna()).rolling(247, min_periods=200).mean()
    put("frog", -(np.sign(cf.shift(5) / cf.shift(252) - 1) * (neg - pos)))
    h5, l5 = H.rolling(5).max(), Lo.rolling(5).min()
    put("week_close_loc", -((cf - l5) / (h5 - l5)))
    tr = np.maximum(H - Lo, np.maximum((H - cf.shift()).abs(), (Lo - cf.shift()).abs()))
    put("range_compress", -(tr.rolling(20).mean() / tr.rolling(100).mean()))
    put("near_20d_high", cf / H.rolling(20).max())
    ami = (r.abs() / V).rolling(63, min_periods=40).mean()
    put("amihud", np.log(ami))
    put("low_amihud", -np.log(ami))
    cache.write_bytes(pickle.dumps(F, protocol=pickle.HIGHEST_PROTOCOL))
    return F


def targets(L: dict, horizon: int) -> np.ndarray:
    """Return from open(sd[i]+1) to open(sd[i+horizon]+1)."""
    sd = signal_days(L)
    O = L["open"]
    n = len(L["dates"])
    out = np.full((len(sd), O.shape[1]), np.nan, dtype="float32")
    for i in range(len(sd) - horizon):
        a, b = sd[i] + 1, sd[i + horizon] + 1
        if b < n:
            out[i] = O[b] / O[a] - 1
    return out


def eligible(L: dict, dev: bool = True) -> np.ndarray:
    sd = signal_days(L)
    m = L["tradeable"][sd] & ~L["flagged"][sd] & np.isfinite(L["close"][sd])
    return m & (~L["lockbox"] if dev else L["lockbox"])[None, :]


def rank_ic(x: np.ndarray, y: np.ndarray, m: np.ndarray) -> np.ndarray:
    ic = np.full(len(x), np.nan)
    for i in range(len(x)):
        ok = m[i] & np.isfinite(x[i]) & np.isfinite(y[i])
        if ok.sum() >= 20:
            ic[i] = pd.Series(x[i][ok]).rank().corr(pd.Series(y[i][ok]).rank())
    return ic


def study():
    L = labdata.lab()
    F = compute(L)
    sd = signal_days(L)
    d = L["dates"][sd]
    m = eligible(L)
    rows = []
    for hz in (1, 4):
        y = targets(L, hz)
        for name, x in F.items():
            ic = rank_ic(x, y, m)
            row = {"feature": name, "horizon_w": hz, "source": SOURCES.get(name, "")}
            for era, (a, b) in ERAS.items():
                sel = (d >= pd.Timestamp(a)) & (d <= pd.Timestamp(b))
                s = ic[sel]
                if hz > 1:
                    s = s[::hz]  # non-overlapping
                s = s[np.isfinite(s)]
                row[f"ic_{era}"] = s.mean()
                row[f"t_{era}"] = s.mean() / (s.std() / np.sqrt(len(s)))
            rows.append(row)
            print(hz, f"{name:16s}", " ".join(f"{e}: {row['ic_' + e]:+.3f} (t {row['t_' + e]:+.1f})" for e in ERAS), flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "ic.csv", index=False)


if __name__ == "__main__":
    study()
