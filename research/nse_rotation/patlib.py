"""Shared data for pattern tests: adjusted OHLC, liquid-universe mask, forward returns."""
import pandas as pd, numpy as np
from xs import DATES, universe, month_ends, NIFTY
O = pd.read_pickle("a_o.pkl"); H = pd.read_pickle("a_h.pkl"); L = pd.read_pickle("a_l.pkl"); Cc = pd.read_pickle("a_c.pkl")
V = pd.read_pickle("w_val.pkl").astype("float32")
IS_END = pd.Timestamp("2019-12-31")
def build_mask(n=500):
    m = pd.DataFrame(False, index=DATES, columns=Cc.columns)
    mes = month_ends()
    for j, t in enumerate(mes):
        u = universe(t, n); i0 = DATES.get_loc(t) + 1
        i1 = DATES.get_loc(mes[j + 1]) + 1 if j + 1 < len(mes) else len(DATES)
        m.iloc[i0:i1, m.columns.get_indexer(u)] = True
    return m
if __name__ == "__main__":
    M = build_mask(500); M.to_pickle("mask500.pkl"); print(M.sum(axis=1).describe())
