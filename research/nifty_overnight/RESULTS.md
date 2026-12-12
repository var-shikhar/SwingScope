# Nifty 50: what survives costs (research, December 2026)

Data: Nifty 50 index, 1-minute bars, April 2017 to December 2026
(public dataset technovusin/nifty50-historical-data, MIT licence; daily
open/high/low checked against NSE bhavcopy).

Method:
- In-sample 2017–2022, out-of-sample 2023–2026. Rules were chosen on
  in-sample only; the out-of-sample years were looked at once.
- Every decision uses only bars up to the decision minute; fills are at the
  next minute's open.
- Cost 0.035% of price per round trip (futures charges plus about one point
  of slippage each side). A 0.06% stress test is included.
- Returns are per trade, unlevered, on one unit of the index.

## Rejected: intraday breakout and reversal ideas

All of these lose money after costs, in-sample and out-of-sample.

| Strategy | IS avg/trade | OOS avg/trade |
|---|---|---|
| Opening range breakout, 15 min, stop at other side | -0.023% | -0.025% |
| Opening range breakout, 30 min | -0.016% | -0.016% |
| ORB 15 min, 2R target | -0.038% | -0.029% |
| First 5-min candle breakout, 10R | -0.015% | -0.031% |
| First 15-min candle breakout | -0.004% | -0.025% |
| Noise-area breakout (Zarattini et al. 2024) | -0.004% | -0.011% |
| First half hour predicts last half hour (Gao et al. 2018) | -0.033% | -0.036% |
| Gap fade, 0.3–1.5% gaps | -0.014% | -0.015% |

Why: the index's open-to-close return is negative on average
(-0.08%/day in-sample, -0.03% out-of-sample) and intraday moves don't
predict later intraday moves reliably. Nearly all of Nifty's gain comes
overnight: close to next open averaged +0.14%/day in-sample (t = 7.1) and
+0.07% out-of-sample (t = 4.1).

## Candidate that survives: overnight hold after an up day

Rule (no tuned parameters):
1. At 15:27, if the index is above today's 09:15 open, buy at 15:28.
2. Sell the next morning at 09:20 (close of the fifth minute).
3. Otherwise stay flat.

| | Trades/yr | Win % | Avg/trade | Profit factor | Max drawdown | Sharpe |
|---|---|---|---|---|---|---|
| In-sample 2017–2022 | 118 | 64% | +0.106% | 1.62 | -18.7% (March 2020) | 1.59 |
| Out-of-sample 2023–2026 | 120 | 58% | +0.061% | 1.48 | -4.8% | 1.39 |

Close relatives behave the same: IBS > 0.7 (close in the top 30% of the
day's range) gives +0.057% out-of-sample, PF 1.47.

### Robustness

- Exit timing matters. Selling at the 09:15 opening print shows +0.104%
  out-of-sample, but much of that is the index's opening auction print,
  which a futures trader may not get. 09:16 and 09:20 exits both give about
  +0.06%, so 09:20 is the number to plan on.
- IBS thresholds from 0.5 to 0.9 are all positive out-of-sample
  (+0.036% to +0.057%), so the effect is not one lucky threshold.
- Adding a 200-day trend filter looked better in-sample (PF 2.1, drawdown
  -4%) but fell to +0.03% out-of-sample, so it was rejected as overfit.
- At 0.06% cost the IBS > 0.6 version drops to +0.023% out-of-sample.
  The edge is thin enough that execution cost decides whether it pays.
- Tail risk: the worst single nights were -9.1% (20 March 2020) and -4.2%.
  One overnight gap can erase months of gains.

## Multi-day swing rules on Nifty (daily bars, `swing.py`)

Decide at the close, trade at the close, 0.035% cost per round trip.

| Rule | OOS a year | OOS max DD | OOS Sharpe | Verdict |
|---|---|---|---|---|
| Buy and hold | 9.5% | -15.7% | 0.79 | Benchmark |
| RSI(2) < 10 and above SMA 200, exit above SMA 5 | 3.5% (in the market 14% of days) | -3.7% | 0.78 | Holds up: +0.35% a trade in-sample, +0.42% out-of-sample, about 8 trades a year |
| Above SMA 50 | 7.4% | -10.6% | 0.84 | Buy and hold with smaller drawdowns, no extra return |
| Donchian 55/27 breakout | 6.6% | -7.4% | 0.82 | Same story |
| Donchian 20/10, IBS < 0.2 dips, turn of month | 1–3% | up to -21% | 0.2–0.45 | Rejected |

None of these beats the overnight rule on risk-adjusted return. The RSI(2)
dip rule is the only one worth keeping, as a second, rarely used signal.

## Caveats

- Tested on the index. Nifty futures carry a basis and their own opening
  prices; options add theta and spreads. Check on real futures data before
  risking money.
- Out-of-sample covers four years, about 470 trades.
- Expect roughly 6–7% a year unlevered before tax if the out-of-sample
  numbers hold. Leverage scales both the return and the gap risk.

## Reproduce

```
git clone https://github.com/technovusin/nifty50-historical-data
NIFTY_1MIN_DIR=nifty50-historical-data/1min python load.py
python run1.py        # intraday strategies (rejected)
python diag2.py       # conditional overnight returns
python overnight.py   # overnight variants, per-year breakdown
python robust.py      # exit timing, thresholds, cost stress
python swing.py       # multi-day swing rules on daily bars
```

## Testing it in SwingScope

The backtester now has a "When to trade" option. "Buy the close, sell the
next open" buys at the signal bar's close and sells at the next bar's open.
The "Overnight after an up day" template sets it up with the new
"Close vs open" condition. On Nifty daily bars it gives the same trades as
the research: about +0.14% a trade in-sample and +0.10% out-of-sample, which
is the sell-at-9:15 figure. To match the more realistic 9:20 exit, add
about 0.02% slippage per side.
