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
