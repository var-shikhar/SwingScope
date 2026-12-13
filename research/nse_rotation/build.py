"""Build a survivorship-free daily panel of NSE EQ/BE stocks from full bhavcopy files."""
import glob, os, re, pandas as pd, numpy as np
SRC = os.environ.get("BHAV_DIR", "nse-data-bank/data") + "/sec_bhavdata_full_*.csv"
rows = []
for f in sorted(glob.glob(SRC)):
    m = re.search(r"_(\d{2})(\d{2})(\d{4})\.csv$", f); dt = pd.Timestamp(f"{m[3]}-{m[2]}-{m[1]}")
    d = pd.read_csv(f, skipinitialspace=True)
    d.columns = [c.strip() for c in d.columns]
    d["SERIES"] = d["SERIES"].astype(str).str.strip()
    d = d[d.SERIES.isin(["EQ", "BE", "BZ"])]
    d["date"] = pd.to_datetime(d["DATE1"].astype(str).str.strip(), format="%d-%b-%Y")
    d = d[["date", "SYMBOL", "SERIES", "PREV_CLOSE", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE", "TTL_TRD_QNTY"]]
    rows.append(d)
P = pd.concat(rows, ignore_index=True)
P.columns = ["date", "sym", "series", "pc", "o", "h", "l", "c", "qty"]
P["sym"] = P.sym.astype(str).str.strip()
for k in ["pc", "o", "h", "l", "c", "qty"]: P[k] = pd.to_numeric(P[k], errors="coerce")
P["val"] = P.c * P.qty
# one row per sym/date: prefer EQ
P["pri"] = P.series.map({"EQ": 0, "BE": 1, "BZ": 2})
P = P.sort_values(["date", "sym", "pri"]).drop_duplicates(["date", "sym"]).drop(columns="pri")
P.to_pickle("panel.pkl")
print(P.shape, P.date.min(), P.date.max(), P.sym.nunique())
