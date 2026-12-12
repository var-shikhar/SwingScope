"""Adjusted OHLC: adjusted close from adjusted returns; O/H/L keep the day's own ratios to the close."""
import pandas as pd, numpy as np
P = pd.read_pickle("panel.pkl")[["date", "sym", "h", "l"]]
C = pd.read_pickle("w_c.pkl"); O = pd.read_pickle("w_o.pkl"); R = pd.read_pickle("w_radj.pkl")
P = P[P.date.isin(C.index)]
H = P.pivot(index="date", columns="sym", values="h").reindex(index=C.index, columns=C.columns)
L = P.pivot(index="date", columns="sym", values="l").reindex(index=C.index, columns=C.columns)
A = (1 + R.fillna(0)).cumprod().where(C.notna())
k = A / C
AO, AH, AL = (O * k), (H * k), (L * k)
# sanity: clamp so L <= min(O,C) <= max(O,C) <= H
AH = np.maximum(AH, np.maximum(AO, A)); AL = np.minimum(AL, np.minimum(AO, A))
for n, v in dict(a_o=AO, a_h=AH, a_l=AL, a_c=A).items(): v.astype("float32").to_pickle(f"{n}.pkl")
print(A.shape, float(AH.notna().mean().mean()))
