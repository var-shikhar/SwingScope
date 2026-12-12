# NSE stock rotation research (Dec 2026)

## Why rotation, not timing one stock

`../single_stock_swing/` tests ~45 timing rules (moving-average crosses, Donchian, Supertrend, time-series momentum,
RSI(2), Bollinger, IBS, pullbacks, volatility targeting, Nifty regime and relative-strength filters) on daily and weekly
bars of RELIANCE and 15 other large caps, 2000–2026. Cost 0.15% per side. In-sample 2000–2014, out-of-sample 2015–2026.

- RELIANCE: holding it made 17.2% a year out of sample (Sharpe 0.73, worst drop -45%). The best timing rule (EMA 50/200)
  made 9.8%. Every mean-reversion rule lost money after costs.
- Across all 16 stocks, no rule beat holding the stock on median Sharpe, in-sample or out-of-sample.

## Data

- Full NSE bhavcopy files (`sec_bhavdata_full_*.csv`), Jun 2010 to Dec 2026, from the public GitHub archive
  tilak999/NSE-Data-bank. Includes stocks later delisted, so the universe is free of survivorship bias.
  About 99 trading days are missing (38 of them in 2025); returns across a gap are taken over the gap.
- Bhavcopy PREV_CLOSE is **not** adjusted for bonuses and splits. `adjust.py` takes the adjusted return from
  BennyThadikaran/eod2_data (split/bonus adjusted) where it differs from the raw return by more than 5%, and for
  symbols not in eod2 treats a day that opens and closes more than 30% below the previous close as a split.
- Dividends, demergers and special dividends are not adjusted (makes results slightly worse than reality).
- ETFs and fund units are excluded (`exclude_funds.csv`: INF ISINs plus name patterns).
- A held stock that stops trading earns 0% until the next rebalance (optimistic if it later went to zero).

## Method

Month-end close t: rank the universe, decide. Trade at the close of t+1. Hold until the next month. Equal weight.
Universe: top N stocks by 63-day median traded value, price at least Rs 20, at least a year of history.
Cost 0.20% per side on traded weight (0.1% STT plus charges and slippage). In-sample Jul 2011–2019, out-of-sample 2020–Dec 2026.

Signals: 12-1 and 6-month momentum, risk-adjusted momentum (6m and 12m return over 1-year volatility, z-scored,
as in NSE's momentum indices), low 1-year volatility, distance from 52-week high, momentum + low volatility.

Consensus rule (`vote.py`): six methods each "recommend" a stock: risk-adjusted momentum in top 30%, 12-1 momentum in
top 30%, volatility in the lowest 30%, within 10% of the 52-week high, price above 200-day average with 50-day above
200-day, and a 55-day high in the last 10 days. Buy only stocks recommended by at least 4 of 6, best 30 by votes then
risk-adjusted momentum. Move to cash at month-end when the Nifty ETF is below its 200-day average.

## Results (annual return %, worst drop %, Sharpe)

| Rule | In-sample 2011–19 | Out-of-sample 2020–26 |
|---|---|---|
| Nifty ETF | 10.2, -21.6, 0.76 | 13.3, -36.3, 0.87 |
| Equal weight top 500 | 5.1, -42.6, 0.37 | 21.4, -42.4, 1.07 |
| Risk-adjusted momentum, top 30 of 500 | 25.0, -31.6, 1.16 | 32.8, -35.7, 1.27 |
| Low volatility, top 30 of 500 | 11.4, -15.5, 1.18 | 14.3, -24.7, 1.11 |
| Consensus 4 of 6, top 30 of 500 | 24.1, -25.4, 1.36 | 31.9, -34.8, 1.37 |
| **Consensus 4 of 6, top 30 of 500, Nifty filter** | **18.3, -25.4, 1.20** | **29.0, -18.4, 1.49** |
| All 6 must agree | 4.8, -17.6, 0.93 | 3.4, -9.8, 0.69 (too few stocks, mostly cash) |

Robustness of the leading rule (out-of-sample Sharpe): cost 0.4%/side 1.36, 0.6%/side 1.22; universe 300/400/700:
1.45/1.34/1.36; 15/20/40 stocks: 1.16/1.32/1.47; top 20%/40% per method: 1.32/1.28; dropping one method: 1.35–1.45.
Random 30 stocks from the same universe with the same Nifty filter, 40 draws: in-sample Sharpe median -0.10
(max 0.13) against 1.20; out-of-sample median 0.94 (max 1.26) against 1.49.

Year by year (%): 2011 0.0, 2012 18.9, 2013 12.2, 2014 89.9, 2015 -6.7, 2016 6.4, 2017 81.1, 2018 -7.2, 2019 -2.6,
2020 48.1, 2021 82.0, 2022 2.7, 2023 39.5, 2024 36.8, 2025 16.6, 2026 (to Dec 4) -12.7. Nifty 2026: -0.5.
It lagged Nifty in 2015, 2018, 2019, 2022 and 2026. Beats Nifty in 54% of months.

## Caveats

- About 50 variants were tried; the leading rule was picked partly with out-of-sample results in view. Its neighbours
  and the in-sample-best rules also beat Nifty out of sample, which is the main protection against overfitting.
- 2020–2026 was a strong period for mid and small caps, so random picks also did well then.
- Liquidity: the 500th stock traded a median of about Rs 0.2–1.2 crore a day in 2012–2020 and Rs 21 crore in 2026.
  Fine for a personal account, not for large money.
- Not investment advice. No trades are placed by this code.

## Reproduce

```
git clone --depth 1 https://github.com/tilak999/NSE-Data-bank nse-data-bank
git clone --depth 1 https://github.com/BennyThadikaran/eod2_data
export BHAV_DIR=$PWD/nse-data-bank/data EOD2_DIR=$PWD/eod2_data
python build.py && python wide.py && python adjust.py && python final_run.py && python robust2.py
```

## Round 2 (Dec 12): trade counts, candlesticks, chart patterns, active swing trading

**How often the consensus rule trades.** About 180 new positions a year (15 a month), 2,553 trades from 2012 to 2026.
The median holding is about one month. A stock is bought 1.4 times a year on average, and 92 to 171 different stocks
are held in a year. (`tradecount.py`)

**Candlestick patterns** (`candles.py`, all 61 TA-Lib patterns, top-500 liquid stocks, buy next open, excess over the
average liquid stock over 5/10/20 days). 45 of 234 pattern-direction-horizon cases were significant in 2011–19,
14 stayed significant in 2020–26, and only 2 moved more than a 0.4% round trip: the bearish marubozu and closing
marubozu (a big red candle), after which the stock lags by about 0.4–0.6% over 20 days. No bullish candlestick beat costs.
This matches published work (e.g. Duvinage, Mazza and Petitjean 2013: no candlestick rule beats buy-and-hold after costs
and data-snooping checks).

**Chart patterns** (`chartpat.py`, breakout-day signals, excess return over the next 60 days, 2011–19 / 2020–26):

| Pattern | 20 days | 60 days | Verdict |
|---|---|---|---|
| Tight base (volatility contraction) breakout | +0.85% / +1.00% | +2.4% / +2.2% | works in both periods |
| 52-week high breakout | +1.0% / +0.6% | +3.7% / +2.1% | works in both periods |
| Bull flag | +0.5% / -0.1% | +2.2% / +1.5% | 60 days only |
| Cup and handle | +0.8% / -0.4% | +2.9% / +0.1% | failed out of sample |
| Ascending triangle | +0.1% / -0.9% | +1.2% / -1.0% | failed out of sample |
| Double bottom | 0.0% / -0.6% | +0.9% / -0.6% | failed out of sample |
| Head and shoulders top (bearish) | -1.7% / -0.9% | -2.8% / -2.0% | warning sign works |

**Patterns as a seventh vote** (`vote7.py`): adding tight-base or 52-week-high breakouts, or a head-and-shoulders veto,
did not improve the consensus rule (out-of-sample Sharpe 1.38–1.48 against 1.49). Momentum and the 52-week-high vote
already pick the same stocks.

**Active swing trading** (`swing.py`): breakout or pullback entries, stop 2 ATR below entry, position sized so a stop-out
loses 1% of capital, 3-ATR trailing stop, at most 15 positions, no leverage, 0.2% per side.

| Rule | 2011–19 ann / worst drop | 2020–26 ann / worst drop | Trades a year | Win rate |
|---|---|---|---|---|
| Pattern breakouts (tight base, 52w high, flag) | 5.7% / -44% | 19.6% / -22% | 56–70 | 35% |
| 20-day high | 7.8% / -37% | 14.3% / -15% | 51–68 | 36% |
| RSI(2) pullback, 10-day exit | 6.9% / -47% | 8.4% / -24% | 165–185 | 48% |
| Breakouts only in consensus stocks | 1.5% / -29% | 25.4% / -30% | 57 | 35% |
| 1% price stop (instead of 1% of capital) | -13.8% / -71% | wiped out | 214 | 23% |

Gaps below the stop made the worst single loss 1.4–2.8% of capital despite the 1% risk rule.
Leverage on the rotation (borrowing at 12% a year): 1.5x gave 36% / -30% out of sample, 2x gave 43% / -41%,
and only 20–21% a year in 2011–19 with drops of 38–50%. No tested rule reached 50% a year in both periods.

## Round 3 (Dec 12): stop loss between 2% and 5% below entry

**Rotation with a stop on each stock** (`rotstop.py`; sell to cash when the price falls X% below the month's entry,
buy back at the next rebalance):

| Stop | Holdings stopped out | 2011–19 ann / drop / Sharpe | 2020–26 ann / drop / Sharpe |
|---|---|---|---|
| None | 0% | 18.3% / -25% / 1.20 | 29.1% / -18% / 1.49 |
| 2% | 80% | -0.1% / -21% / 0.00 | 10.2% / -10% / 1.30 |
| 3% | 72% | 0.7% / -24% / 0.14 | 13.8% / -10% / 1.43 |
| 4% | 64% | 3.7% / -24% / 0.50 | 14.7% / -12% / 1.34 |
| 5% | 56% | 5.4% / -25% / 0.63 | 16.7% / -16% / 1.39 |
| 5% trailing | 85% | 1.8% / -25% / 0.29 | 13.5% / -13% / 1.53 |

Most momentum stocks dip 2–5% inside a month before moving on, so tight stops sell them too early.

**Swing trades with 2–5% stops** (`run_swing3.py`, `run_swing4.py`, 1% of capital at risk per trade):
- Fixed 2/3/4/5% stops on all breakouts: 2–4% a year in 2011–19 and 2–14% in 2020–26. Win rate 14–28%.
- Taking a breakout only when a natural stop just under the 10-day low is within 5% of the entry: average trade
  +0.6R in 2011–19 and +2 to +3.8R in 2020–26, Sharpe 1.8–1.9 out of sample, worst drop 13–22%, worst single
  loss about 1.1–1.3% of capital. But only 10–25 trades a year, so 4–8% a year in 2011–19 and 12–19% in 2020–26.
- With 1% risk and a 5% stop each position is 20% of capital, so only five fit at once. That cap, not the
  entries, limits the return.

## Round 4 (Dec 12): splitting capital between the rotation and tight-stop breakouts (`split_run.py`, `split_yearly.py`)

Breakout book: breakouts (tight base, 52-week high, flag, 20-day high) in stocks in the top half by momentum, taken only
when a stop just under the 10-day low is within 5%, 1% of capital at risk. About 19 trades a year, 32% winners, median hold 13 days.

| Mix | 2011–19 ann / drop / Sharpe | 2020–26 ann / drop / Sharpe |
|---|---|---|
| Rotation alone | 18.3% / -25% / 1.20 | 29.0% / -18% / 1.49 |
| Breakouts alone | 6.6% / -17% / 0.88 | 13.5% / -22% / 1.40 |
| 50% / 50% | 12.6% / -18% / 1.31 | 21.5% / -15% / 1.79 |
| 70% rotation / 30% breakouts | 14.9% / -20% / 1.28 | 24.6% / -16% / 1.67 |
| Breakouts first, unused money in rotation | 11.1% / -22% / 1.01 | 31.8% / -17% / 1.84 |

The overlay's 2020–26 gain comes almost entirely from 2021 (+238% that year); breakouts lost money in 2019, 2022, 2025
and 2026. Mixing smooths the ride (higher Sharpe, smaller drops) but lowers the return. Rotation alone keeps the best return.

## Round 5 (Dec 12): the losing years and cutting losers (`rot2.py`, `rot3.py`)

**Market filter.** Replacing "Nifty above its 200-day average" with "more than half of the top-500 stocks above their own
200-day average" (breadth) kept the overall result (18.4% / 28.6% a year, same worst drop) and fixed two losing years:
2015 went from -6.7% to +9.4% and 2026 (to Dec 4) from -12.7% to +1.4%. 2018 (-6.8%) and 2019 (-1.8%) barely changed.
Checking the filter weekly instead of monthly made every version worse (whipsaw). Other filters (an equal-weight
index above its 100 or 200-day average, combinations) were worse in at least one period.

**Weekly loser review.** Selling holdings down 5%, 8%, 10% or 15% at a Friday close and replacing them with the next-ranked
stock did not help: 2011–19 fell to 15–18% a year and 2020–26 stayed at 27–29%. Losers inside a month often recover.

**Risk per holding, as it stands** (breadth version, 3,540 stock-months): each stock is 1/30 of capital. 57% of holdings
gain; the average gain is 0.36% of capital and the average loss 0.25% (reward to risk about 1.5). The worst single
holding cost 2.35% of capital in a month, and only 0.6% of holdings lost more than 1% of capital. Spreading money over
30 stocks already caps the loss from any one stock.

## Round 6 (Dec 12): risk-based sizing (`rot4.py`, breadth version)

| Sizing | 2011–19 ann / drop / Sharpe | 2020–26 ann / drop / Sharpe | Worst year |
|---|---|---|---|
| Equal weight (1/30 each) | 18.4% / -25% / 1.2 | 28.6% / -18% / 1.5 | -6.8% |
| Inverse-volatility weight (max 6%) | 16.7% / -23% / 1.3 | 27.5% / -18% / 1.5 | -7.8% |
| Equal, scaled to 20% portfolio volatility | 17.2% / -24% / 1.2 | 26.9% / -15% / 1.5 | -6.8% |
| Equal, scaled to 15% portfolio volatility | 15.7% / -20% / 1.3 | 22.1% / -13% / 1.5 | -5.8% |

Sizing by volatility trades return for smaller drops roughly one for one; it does not add edge. It is a risk dial.
Sector caps were not tested: the free data has no sector labels.

## Round 7 (Dec 12): momentum refinements from quant research and a Nifty hedge (`rot5.py`, breadth version)

| Change | 2011–19 ann / drop / Sharpe | 2020–26 ann / drop / Sharpe |
|---|---|---|
| Base (6 votes, need 4) | 18.4% / -25% / 1.24 | 28.6% / -18% / 1.48 |
| + residual momentum (market effect removed), need 5 of 7 | 18.9% / -25% / 1.28 | 29.8% / -18% / 1.55 |
| + smooth momentum (many small up days), need 4 of 7 | 18.5% / -25% / 1.25 | 29.8% / -21% / 1.54 |
| Smooth momentum replacing 12-1 momentum | 15.8% / -23% / 1.18 | 28.1% / -18% / 1.54 |
| Residual momentum replacing 12-1 momentum | 15.8% / -25% / 1.19 | 23.0% / -18% / 1.34 |

Residual momentum as a seventh vote gives a small gain in both periods (about +0.5 to +1.2 points a year), within noise.
Shorting Nifty futures while the rotation sits in cash (36% of days) lowered returns: half hedge 14.6% / 25.5% a year,
full hedge 10.6% / 22.1%. Cash is the better choice when breadth is weak.

## Round 8: hold count, turnover buffer, trend exits, stretched entries, short-term reversal

All on the breadth-filter rotation (base: 18.4% IS / 28.6% OOS a year, drops -25% / -18%). Costs 0.2% per side.

| Rule | IS a year | IS drop | OOS a year | OOS drop |
|---|---|---|---|---|
| Base, 30 stocks | 18.4% | -25% | 28.6% | -18% |
| 15 stocks | 14.8% | -28% | 23.8% | -27% |
| 20 stocks | 15.2% | -26% | 26.8% | -23% |
| 40 stocks | 18.3% | -26% | 27.7% | -18% |
| Keep holdings while in top 60 | 16.9% | -24% | 27.5% | -18% |
| Sell on Friday close below 50-day avg | 13.8% | -23% | 25.1% | -19% |
| Sell on Friday close below 10-day low | 10.6% | -22% | 24.0% | -17% |
| Sell on any close below 10-day low | 4.0% | -19% | 15.5% | -25% |
| Skip picks >12% above 20-day avg | 16.5% | -24% | 28.3% | -19% |

- Fewer stocks raise risk and lower returns. 30-40 is the right range.
- Turnover buffers keep weaker names and slightly lower returns.
- Trend exits cut returns and barely change drops: sold stocks often recover within the month.
- Skipping stretched stocks does not help: strong stocks keep running.
- Weekly short-term reversal (buy last week's 10 worst losers in an uptrend, hold a week): 16% / 23% a year before costs, but about 21% a year of costs leaves -3% / +1%. Rejected.

## Round 9: vote sizing, gold in risk-off months, slower rebalancing

Breadth-filter rotation, 30 stocks, 0.2% per side. The rotation is in cash about 40% of days.

| Rule | IS a year | IS drop | OOS a year | OOS drop | Worst year |
|---|---|---|---|---|---|
| Base, cash earns 0% | 18.4% | -25% | 28.6% | -18% | -6.8% |
| Base, cash earns 6% (liquid ETF) | 21.4% | -25% | 30.8% | -18% | -3.1% |
| More money in 6-vote stocks (x1.5, x2, votes-3) | 17.9-18.1% | -23/-24% | 27.3-27.9% | -18% | -7 to -8% |
| Risk-off: GOLDBEES if gold > its 200-day avg | 24.0% | -27% | 43.8% | -20% | -14.2% (2018) |
| Risk-off: always GOLDBEES | 26.5% | -28% | 41.9% | -20% | -5.3% |
| Risk-off: long gilt ETF (from 2016) | 20.4% | -25% | 31.5% | -23% | -1.4% |
| Quarterly picks, monthly cash check | 16.2% | -25% | 24.1% | -19% | -8.2% |
| Everything quarterly | 17.8% | -29% | 16.9% | -39% | -12.1% |

- Vote-weighted sizing does not help: 4- and 5-vote stocks do as well as 6-vote ones.
- Gold in risk-off months is the first change that clearly lifts both periods. Without 2025 (gold +72%) it still adds about 6 points IS and 7 points OOS (24.0% / 39.8%).
- Caveat: gold had an unusually strong decade in rupees; gold lost money in 2013-15 and 2018, which is where this version lags.
- Slower rebalancing lowers returns; monthly stays.

## Round 10: stress test of the gold sleeve

| Risk-off months hold | IS a year | IS drop | OOS a year | OOS drop | Worst year |
|---|---|---|---|---|---|
| Cash at 0% (base) | 18.4% | -25% | 28.6% | -18% | -6.8% |
| Cash at 6% | 21.4% | -25% | 30.8% | -18% | -3.1% |
| 100% gold | 26.5% | -28% | 41.9% | -20% | -5.3% |
| 50% gold, 50% cash at 6% | 24.2% | -26% | 36.5% | -18% | -4.2% |
| 33% gold, rest cash at 6% | 23.3% | -25% | 34.6% | -18% | -3.8% |
| Static 75% rotation + 25% gold, always | 15.6% | -20% | 26.6% | -15% | -3.4% |

- Gold earned 26.6% a year on risk-off days and 3.3% on risk-on days (2011-26). The gap holds in all four sub-periods (2011-15: 15.6% vs -7.2%; 2016-19: 21.0% vs 4.0%; 2020-22: 38.5% vs 4.0%; 2023-26: 49.3% vs 13.8%). 2007-11, using Nifty < 200-day avg as the switch: 17.4% vs 13.5%, a smaller gap.
- Gold beat cash in 10 of the 12 years with risk-off months; it lost in 2015 (-6.5 points) and 2026 (-5.8 points).
- The OOS gain is concentrated: without 2020 and 2025, OOS is 31.6% with gold vs 31.0% with cash. The IS gain (+8 points) is spread over 2011, 2012, 2016 and 2019.
- Holding gold all the time is worse than switching into it: the rotation pays for gold's flat risk-on years.
- Conclusion: the link between weak breadth and strong gold looks real, but its size is uncertain. 50% gold plus 50% liquid fund keeps most of the gain with no extra drawdown.

## Round 11: are the settings tuned to the past?

One setting changed at a time; breadth filter, cash at 0%. Base here: 18.1% IS / 28.9% OOS.

Robust (within about 2 points either way):
- Votes needed 3, 4 or 5; 52-week-high band 5-15%; trend averages 20/100, 50/200, 100/200; breakout windows 20/55/100 days; top cut 20%.

Sensitive:
- Top 40% cut: 14.7% / 21.8% (too many average stocks get in).
- Universe size: top 200 10.4% / 22.2%, top 300 14.0% / 28.6%, top 750 18.7% / 24.9%. The edge is strongest in mid-caps.
- Breadth threshold is the most fragile setting: 40% 19.6% / 20.8% (drop -35%), 45% 19.8% / 26.2%, 55% 12.3% / 26.3%, 60% 12.2% / 23.2%.
- Costs: 0.3% per side 17.1% / 27.4%; 0.5% per side 15.0% / 24.4%.

Smoother market switches (rot11b.py):
| Switch | IS a year | OOS a year | OOS drop | Worst year |
|---|---|---|---|---|
| Breadth > 50% (current) | 18.1% | 28.9% | -18% | -6.4% |
| Graded: 0% invested at 40% breadth to 100% at 60% | 17.0% | 25.5% | -19% | -6.1% |
| Average of 5 thresholds (40-60%) | 16.5% | 25.4% | -20% | -7.5% |
| Nifty > 200-day avg only | 18.2% | 29.3% | -18% | -12.9% |
| Half Nifty switch + half breadth > 50% | 18.3% | 29.2% | -18% | -6.2% |

Conclusion: stock selection is robust. The exact breadth cut-off of 50% looks partly lucky; a graded switch that does not depend on one number gives about 17% / 25%, which is a more honest expectation.

## Round 12: walk-forward test

Grid of 72 settings: top cut 20/30/40%, universe top 300/500/750, eight market switches (breadth 40-60%, Nifty > 200-day, graded breadth, half Nifty + half breadth). Each year from 2014, the setting with the best record on all earlier years is used for that year only. Cash at 0%, costs 0.2% per side.

| 2014-2026 | A year | Worst drop | Sharpe | Worst year | 2020-26 a year |
|---|---|---|---|---|---|
| Walk-forward, choose by Sharpe | 21.6% | -30% | 1.22 | -14.3% | 24.9% |
| Walk-forward, choose by return | 25.6% | -35% | 1.29 | -17.7% | 27.5% |
| Fixed rule (30%, top 500, breadth > 50%) | 26.7% | -26% | 1.45 | -6.4% | 28.9% |
| Average of all 72 settings, no choosing | 21.7% | -23% | 1.31 | -10.8% | 23.8% |
| Nifty ETF, buy and hold | 13.0% | -36% | 0.92 | -4.3% | 13.3% |

- Choosing settings with hindsight adds about 4-5 points a year. The honest expectation is about 22% a year, roughly 9 points above Nifty.
- The walk-forward mostly settled on the top-750 universe and a 45% breadth cut-off.
- Running all settings together (average) gives the smallest drop and needs no choice of setting.

## Round 13: one blended stock list from all 72 settings

Each month, every setting's picks get its share of money (1/30 per pick, times that setting's market exposure, averaged over the 72 settings). Costs 0.2% per side; spare money in cash at 0%.

| Version | IS a year | OOS a year | 2014-26 a year | 2014-26 drop | Names | Turnover (one way, a year) |
|---|---|---|---|---|---|---|
| Full blend, blended weights | 15.6% | 24.1% | 22.0% | -22% | ~69 | ~450% |
| Top 30 of blend, equal weight | 14.7% | 26.3% | 22.3% | -25% | 30 | ~480% |
| Top 40 of blend, equal weight | 16.2% | 24.3% | 22.3% | -23% | 40 | ~475% |
| Top 50 of blend, equal weight | 17.0% | 23.3% | 22.4% | -23% | 50 | ~465% |
| Fixed rule (reference, uses hindsight) | 18.1% | 28.9% | 26.7% | -26% | 30 | - |

- All blended versions land at about 22% a year for 2014-26, matching the walk-forward. Top 40, equal weight, is the simplest one to follow with almost no loss.
- Market exposure is the average of the eight switches, so it moves in steps rather than all-in or all-out.
- Dec 4 2026: breadth 58%, Nifty above its 200-day average, blended exposure 86%. The top 40 overlap heavily with the current 30-stock list (blend13.py prints the list).

## Rupee P&L backtest (pnl14.py, pnl14r.py)
Start Rs 10 lakh on 4 Jul 2011, end 4 Dec 2026. Costs 0.2% per side on every buy and sell, money not in stocks earns: half GOLDBEES, half liquid fund at 6%/yr. No taxes, no slippage beyond the 0.2%.

| | 30-stock rule (breadth > 50%) | blended top 40 |
|---|---|---|
| End value | Rs 4.82 cr (48.2x) | Rs 3.02 cr (30.2x) |
| Return a year | 29.5% | 25.5% |
| 2011-19 / 2020-26 | 23.9% / 36.8% | 21.3% / 31.1% |
| Worst fall | -25.7% (2016) | -22.7% (2016) |
| Closed trades | 2,272 (151/yr) | 3,713 (247/yr) |
| Win rate | 51.2% | 47.5% |
| Avg win / avg loss (stock move) | +15.6% / -7.4% | +14.0% / -7.7% |
| Avg win / avg loss (share of capital) | +0.53% / -0.25% | +0.32% / -0.14% |
| Profit factor | 1.85 | 1.68 |
| Losing years | 2018 -3.7%, 2026 -0.6% | 2018 -8.2%, 2022 -9.5%, 2026 -4.6% |
Nifty same span: 11.5%/yr, worst fall -36.3%, Rs 10 lakh -> Rs 51 lakh.
Trades losing more than 1% of capital: 11 (rule) and 2 (blend). Median hold 32 days.

## Rounds 14-17 (q14.py), all with breadth > 50% unless noted. IS / OOS a year, worst fall
- Base: 18.1 / 28.9, -25.5. Graded switch: 17.0 / 25.5.
- R14 continuous scores (6 signals averaged): 14.6 / 29.0, -23.0. All 11 signals: 15.8 / 27.0.
- R15 walk-forward ML: ridge 11.2 / 15.1 (dd -12.7); boosted trees 14.7 / 24.3. Neither beats votes.
- R16 crash guard: halve when strategy vol > 1.5x normal 12.8 / 18.0; bear + high market vol 17.4 / 27.0.
- R17 equal-risk weights 16.4 / 28.3, dd -23; capped min-variance 16.0 / 26.5, dd -22. Small drop cut, lower return.
None beats the six-vote rule.

## After-tax P&L and round 18 (pnl15.py, tax lots, FIFO)
Tax: listed equity STCG 20% (held up to 1 year), LTCG 12.5% above Rs 1.25 lakh a year, losses carried forward; gold and liquid-fund income at 30% slab (gold held over a year 12.5%). Tax paid at the first rebalance of the next year. End value = sell everything on 4 Dec 2026 and pay the tax. Current tax rates applied to all years.
Rs 10 lakh, Jul 2011 to Dec 2026:
- 30-stock rule: before tax 48.1x (29.4%/yr). After tax, 0.2% cost: Rs 2.26 cr, 22.6x, 23.1%/yr (IS 19.2, OOS 28.6), worst fall -28%, total tax Rs 68 lakh. 0.3% cost: 19.0x, 21.7%/yr.
- Blended top 40: after tax 15.3x, 19.9%/yr (16.9 / 24.2), fall -27%. 0.3% cost: 12.9x, 18.6%.
- Nifty buy and hold after 12.5% LTCG at the end: about 10.4%/yr.
Round 18 (tax-cutting): no trimming of winners 23.7%/yr but fall -30%; keep holdings while in top 45/60/90: 22.2-22.4%; keep top 60 no trim 23.3%, fall -31%; blend keep top 60: 20.3%. None is a clear gain, so the rule stays as is.

## Round 19: volume as a seventh vote (rot19.py), before tax, IS / OOS a year, 2014-26
- Base six votes: 18.1 / 28.9, 26.7.
- Volume surge (20d vs 1y avg) vote: 16.7 / 25.2. Up/down volume ratio vote: 20.9 / 24.5. OBV slope vote: 18.7 / 26.9. Big-volume up days vote: 18.4 / 25.8. As tie-breakers: 23.0-25.2 OOS. Breakout must come on 1.5x volume: 18.6 / 26.7.
- Rank correlation of each volume signal with next-month return: -0.02 to +0.01, and the sign flips between 2011-19 and 2020-26. Volume adds no information beyond price here. Rule unchanged.

## Round 20: two rebalance sleeves (rot20.py), Rs 10 lakh, Jul 2011 to Dec 2026, half gold when risk-off
| | before tax | after tax | worst fall (after tax) |
|---|---|---|---|
| Month-end only | 48.1x, 29.4%/yr | 22.6x, 23.1%/yr | -28.3% |
| 10 trading days after month-end only | 43.6x, 28.7% | 20.8x, 22.5% | -27.4% |
| Two half sleeves (day 0 + day 10) | 45.8x, 29.0% | 21.7x, 22.8% | -23.8% |
2026 to date: -0.6% (day 0) vs +20.5% (day 10) before tax, so the rebalance day alone moves a single year a lot. Two sleeves keep the return and cut the worst fall by about 4 points.

## Round 21: breakouts on top of the rotation (rot21*.py), before tax, IS / OOS a year
- Base 18.4 / 29.1 (cash when off).
- New picks wait for a close above the 5/10/20-day high: 18.0/25.4, 16.1/23.1, 14.9/22.9. Wait for a dip below the 5-day low: 17.4/20.1.
- Breakout book (top 500, 1% risk, stop under 10-day low within 5%) with the rest in the rotation: 11.2 / 31.0. Book only while rotation is risk-off: 8.6 / 9.8. Only while risk-on: 13.8 / 30.3.
- Top-1000 breakout book, risk-on only: 12.7 / 35.1, falls -14% / -16%; but 2021 alone was +238% and other years are flat or worse; whole period 19.8x vs 22.3x base, after tax about 18.2% vs 18.9%/yr (approx 20% yearly tax).
- Pattern breakouts (tight base or 52w high in last 20 days) as the breakout vote, a 7th vote or tie-breaker: 17.2-17.5 / 27.8-28.1.
No breakout version adds return over the whole period.

## Round 22: cap picks that move together (rot22.py, rot22b.py)
Groups from 126-day return correlations (after removing the market move, and raw). The base picks are already spread out: the biggest group with correlation above 0.5 is usually 2 stocks (max 5), so caps of 3-8 per group barely change anything (IS/OOS within 0.3 pts).
Greedy skip of a candidate too correlated with 2 picks already chosen: corr>0.2 18.1/30.2, corr>0.3 18.5/30.8, corr>0.4 18.1/29.3 (base 18.1/28.9); corr>0.3 with 1 pick 17.9/28.6. After tax (corr>0.3, 2 picks): 25.2x, 24.0%/yr (IS 19.5, OOS 30.3) vs 22.6x, 23.1%; worst fall unchanged at -28%. Ahead in 7 years, behind in 6. Gain of about 1 pt a year, not clearly beyond noise; rule unchanged.

## Round 23: group momentum and a losing-run switch (rot23.py)
Groups: clusters of the top 500 by 126-day correlation after removing the market move (corr>0.3), scored by the other members' 12-1 momentum; and each stock's closest NSE sector index (16 indices, from 2013), scored by the index's 6-month return.
IS/OOS %/yr before tax (base 18.1/28.9, 2014-26 26.7): group as 7th vote 16.8/24.2; group tie-breaker 14.2/22.1; group replacing 12-1 momentum 11.4/19.9; drop bottom-30% groups 18.0/29.3 (no change). Sector vote 15.2/23.5; sector tie-breaker 15.8/23.0; sector filter 17.8/26.6. Next-month IC of group momentum after controlling for own momentum: 0.013 IS, -0.005 OOS; sector 0.009 / 0.001. Stock momentum already holds the group effect.
Losing-run switch on the strategy's own returns (half or cash next month after a losing 3 or 6 months, below its average, or >10% off its high): every version lowers return (OOS 21.0-29.0) and none cuts the worst fall, because the big drops come suddenly. Rule unchanged; no after-tax run since nothing beat the base.
