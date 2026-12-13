import numpy as np, pandas as pd, harness
from harness import Days, Trade, report
m = pd.read_pickle("nifty_1min.pkl"); D = Days(m)
closes = pd.Series([b["c"][-1] for b in D.bars], index=D.dates)
rows=[]
for k in range(len(D.dates)-1):
    b,nb=D.bars[k],D.bars[k+1]; i=len(b["c"])-2
    h,l,c=b["h"][:i].max(),b["l"][:i].min(),b["c"][i-1]
    hist=closes.iloc[max(0,k-200):k]
    rows.append(dict(day=D.dates[k],ibs=(c-l)/(h-l) if h>l else .5,intra=c/b["o"][0]-1,c=c,
      sma200=hist.mean() if len(hist)>=200 else np.nan,e=b["o"][i],
      x0=nb["o"][0],x1=nb["c"][0],x5=nb["c"][4]))
R=pd.DataFrame(rows).set_index("day")
def go(mask,xcol,lab,cost=0.035):
    harness.COST_PCT=cost
    t=[Trade(d,1,r.e,r[xcol],"open",0) for d,r in R[mask].iterrows()]
    report(lab,t)
for x in ("x0","x1","x5"):
    go(R.intra>0,x,f"up day, exit {x}")
for th in (0.5,0.6,0.7,0.75,0.8,0.9):
    go(R.ibs>th,"x5",f"IBS>{th} exit x5")
go((R.ibs>0.6)&(R.c>R.sma200),"x5","IBS>0.6 & >SMA200 x5")
go((R.intra>0)&(R.c>R.sma200),"x5","up & >SMA200 x5")
go(R.ibs>0.6,"x5","IBS>0.6 x5, cost 0.06%",0.06)
