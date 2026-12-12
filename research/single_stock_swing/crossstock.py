"""Same rule set on many stocks: does any rule beat holding the stock, out of sample?"""
import pandas as pd, numpy as np
from stocklab import table
SYMS = "reliance hdfcbank icicibank infy tcs sbin itc lt axisbank kotakbank bhartiartl hindunilvr maruti sunpharma tatasteel bajfinance".split()
if __name__ == "__main__":
    allr = []
    for s in SYMS:
        R = table(s); R["sym"] = s; allr.append(R); print(s, flush=True)
    A = pd.concat(allr); A.to_pickle("cross.pkl")
