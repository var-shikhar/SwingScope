"""Corporate-action fix: NSE bhavcopy PREV_CLOSE is not adjusted for splits/bonuses.
For symbols in eod2_data (adjusted), take eod2's return on days where it differs from the raw return by >5%.
For others (mostly delisted), treat a day with open and close both >30% below previous close as a split/bonus
and keep only the open-to-close move."""
import os, pandas as pd, numpy as np
R = pd.read_pickle("w_r.pkl"); O = pd.read_pickle("w_o.pkl"); C = pd.read_pickle("w_c.pkl")
E = os.environ.get("EOD2_DIR", "eod2_data") + "/daily/{}.csv"
Radj = R.copy(); fixed_e = fixed_h = 0; have = 0
for s in R.columns:
    f = E.format(s.lower())
    r = R[s]
    if os.path.exists(f):
        have += 1
        e = pd.read_csv(f, usecols=["Date", "Close"], parse_dates=["Date"], index_col="Date").Close
        e = e[~e.index.duplicated()]
        er = (e / e.shift() - 1).reindex(R.index)
        bad = r.notna() & er.notna() & ((r - er).abs() > 0.05)
        Radj.loc[bad, s] = er[bad]; fixed_e += int(bad.sum())
        # days where eod2 has no row but raw shows a CA-like fall
        rest = r.notna() & er.isna() & (r < -0.30)
    else:
        rest = r.notna() & (r < -0.30)
    pc_gap = O[s] / (C[s] / (1 + r)) - 1
    ca = rest & (pc_gap < -0.30)
    Radj.loc[ca, s] = (C[s] / O[s] - 1)[ca]; fixed_h += int(ca.sum())
Radj.to_pickle("w_radj.pkl")
print("symbols", R.shape[1], "in eod2", have, "fixed via eod2", fixed_e, "fixed by rule", fixed_h)
