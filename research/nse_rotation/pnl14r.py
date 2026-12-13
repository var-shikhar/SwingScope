import pandas as pd, numpy as np
from xs import DATES, NIFTY
res = pd.read_pickle("pnl14.pkl"); CAP = 1_000_000
nif = NIFTY.reindex(DATES).ffill()
for nm, (eq, T, op) in res.items():
    print("\n=====", nm); eq = eq.copy(); start = eq.index[0]
    full = pd.concat([pd.Series([CAP], index=[start - pd.Timedelta(days=1)]), eq])
    yrs = len(eq) / 248; cagr = (eq.iloc[-1] / CAP) ** (1 / yrs) - 1; dd = (eq / eq.cummax() - 1).min()
    print(f"start {start.date()} end {eq.index[-1].date()}  10 lakh -> Rs {eq.iloc[-1]:,.0f} ({eq.iloc[-1]/CAP:.1f}x)  CAGR {cagr*100:.1f}%  worst fall {dd*100:.1f}%")
    rows = []; prev = CAP; n0 = nif.loc[:start].iloc[-2]
    for y, g in eq.groupby(eq.index.year):
        e = g.iloc[-1]; ny = nif.loc[g.index].iloc[-1]
        sub = full[full.index.year <= y]; sub = sub[sub.index >= (pd.Timestamp(f"{y}-01-01") - pd.Timedelta(days=10))]
        seg = pd.concat([pd.Series([prev]), g]); ddy = (seg / seg.cummax() - 1).min()
        Ty = T[T.exit.dt.year == y]; win = Ty[Ty.pnl > 0]; los = Ty[Ty.pnl <= 0]
        rows.append(dict(year=y, start_val=prev, end_val=e, pnl=e - prev, ret=(e / prev - 1) * 100, nifty=(ny / n0 - 1) * 100, worst_fall=ddy * 100,
                         trades=len(Ty), win_rate=len(win) / max(len(Ty), 1) * 100, avg_win=win.ret.mean(), avg_loss=los.ret.mean(),
                         avg_win_rs=win.pnl.mean(), avg_loss_rs=los.pnl.mean()))
        prev = e; n0 = ny
    Y = pd.DataFrame(rows); pd.set_option("display.width", 300)
    print(Y.round(1).to_string(index=False, formatters={"start_val": "{:,.0f}".format, "end_val": "{:,.0f}".format, "pnl": "{:,.0f}".format, "avg_win_rs": "{:,.0f}".format, "avg_loss_rs": "{:,.0f}".format}))
    w = T[T.pnl > 0]; l = T[T.pnl <= 0]
    print(f"closed trades {len(T)} ({len(T)/yrs:.0f}/yr), open now {len(op)}; win rate {len(w)/len(T)*100:.1f}%; avg win {w.ret.mean():.1f}% (Rs {w.pnl.mean():,.0f}, {w.pct_cap.mean():.2f}% of capital); avg loss {l.ret.mean():.1f}% (Rs {l.pnl.mean():,.0f}, {l.pct_cap.mean():.2f}% of capital)")
    print(f"profit factor {w.pnl.sum()/-l.pnl.sum():.2f}; expectancy per trade Rs {T.pnl.mean():,.0f} ({T.ret.mean():.2f}%); median hold {(T.exit-T.entry).dt.days.median():.0f} days; worst trade {T.ret.min():.1f}% ({T.pct_cap.min():.2f}% of capital); best {T.ret.max():.1f}%")
    e14 = eq[eq.index >= "2014-01-01"]; b = eq[eq.index < "2014-01-01"].iloc[-1]
    print(f"2014-26: {((e14.iloc[-1]/b)**(248/len(e14))-1)*100:.1f}%/yr, 10 lakh on 1 Jan 2014 -> Rs {CAP*e14.iloc[-1]/b:,.0f}")
    for a, bb in [("2011-07-01", "2019-12-31"), ("2020-01-01", "2026-12-31")]:
        s = eq.loc[a:bb]; p = eq[eq.index < a]; base = p.iloc[-1] if len(p) else CAP
        print(f"  {a[:4]}-{bb[:4]}: {((s.iloc[-1]/base)**(248/len(s))-1)*100:.1f}%/yr, worst fall {((s/s.cummax())-1).min()*100:.1f}%")
nn = nif.loc[res[list(res)[0]][0].index]; print("\nNifty same span: %.1f%%/yr, worst fall %.1f%%" % (((nn.iloc[-1]/nn.iloc[0])**(248/len(nn))-1)*100, (nn/nn.cummax()-1).min()*100), "10 lakh ->", f"{CAP*nn.iloc[-1]/nn.iloc[0]:,.0f}")
