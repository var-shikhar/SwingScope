"""Load Nifty 1-min bars from the technovusin dataset into one frame (IST)."""
import glob, sys
import pandas as pd

import os
DATA = os.environ.get("NIFTY_1MIN_DIR", "nifty50-historical-data/1min")  # clone of technovusin/nifty50-historical-data

def load_1min() -> pd.DataFrame:
    parts = []
    for f in sorted(glob.glob(f"{DATA}/*/*.csv")):
        d = pd.read_csv(f, usecols=["Timestamp", "Open", "High", "Low", "Close"])
        parts.append(d)
    df = pd.concat(parts, ignore_index=True)
    df["ts"] = pd.to_datetime(df["Timestamp"])
    df = df.drop(columns="Timestamp").rename(columns=str.lower)
    df = df.drop_duplicates("ts").sort_values("ts").set_index("ts")
    t = df.index.time
    df = df[(t >= pd.Timestamp("09:15").time()) & (t <= pd.Timestamp("15:29").time())]
    return df

def daily(m: pd.DataFrame) -> pd.DataFrame:
    g = m.groupby(m.index.date)
    d = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last(), "bars": g.size()})
    d.index = pd.to_datetime(d.index)
    return d

if __name__ == "__main__":
    m = load_1min()
    m.to_pickle("nifty_1min.pkl")
    d = daily(m)
    d.to_pickle("nifty_daily.pkl")
    print(len(m), m.index[0], m.index[-1]); print(d.tail(8)); print(d["bars"].describe())
