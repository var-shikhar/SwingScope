"""Wide daily matrices from the panel: adjusted returns, close, traded value."""
import os, pandas as pd, numpy as np
P = pd.read_pickle("panel.pkl")
cnt = P.groupby("date").size(); bad = cnt.index[cnt < 1000]; P = P[~P.date.isin(bad)]
ref = pd.read_csv(os.environ.get("EOD2_DIR", "eod2_data") + "/daily/reliance.csv", parse_dates=["Date"]).Date
cal = pd.DatetimeIndex(ref[(ref >= P.date.min()) & (ref <= P.date.max())]).sort_values()
prev_ref = pd.Series(cal[:-1], index=cal[1:])
P = P.sort_values(["sym", "date"])
g = P.groupby("sym")
P["c_last"] = g.c.shift(); P["d_last"] = g.date.shift()
consec = P.d_last == P.date.map(prev_ref)
r_pc = P.c / P.pc - 1
r_gap = P.c / P.c_last - 1
ca_in_gap = (P.pc / P.c_last - 1).abs() > 0.25
P["r"] = np.where(consec | ca_in_gap | P.c_last.isna(), r_pc, r_gap)
P.loc[P.c_last.isna(), "r"] = np.nan  # first day of a listing
P.loc[P.r.abs() > 0.6, "r"] = np.nan  # obvious data errors
W = {k: P.pivot(index="date", columns="sym", values=k) for k in ("r", "c", "val", "o")}
for k, v in W.items(): v.to_pickle(f"w_{k}.pkl")
print(W["r"].shape, W["r"].notna().sum(axis=1).describe().round(0).to_dict())
print("days with any r", (W["r"].notna().sum(axis=1) > 0).sum())
