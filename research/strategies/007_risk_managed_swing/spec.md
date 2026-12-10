# Strategy 007: risk-managed momentum swing book, vs. Connors pullback swing (daily, long)

Status: **spec, written before any test** (11 Dec 2026). The user's goal is "make money with a swing/daily algorithm (not scalping), built from published research".

## Why (sources, and what our own failures tell us)
- **Momentum works in India, but it crashes.**
  - Momentum profits on Indian stocks come mainly from winners (Maheshwari & Dhankar 2017, BSE 1997–2013). Our `01_market_analysis` found +0.4%/month top vs bottom in both halves.
  - 003's momentum book lost to equal-weight buy & hold mainly through crashes: −72% in 2008, −27% in 2011.
- **The literature's fix is risk management, not a better signal.**
  - **Barroso & Santa-Clara (2015), "Momentum has its moments":** scaling momentum exposure to a constant volatility, using its own recent realised volatility, nearly removes the crashes and roughly doubles the Sharpe ratio.
  - **Daniel & Moskowitz (2016), "Momentum crashes":** crashes come in high-volatility rebounds after bear markets.
  - **Moskowitz, Ooi & Pedersen (2012), time-series momentum; Faber (2007), the 10-month / 200-day trend rule:** an index trend filter mainly cuts drawdowns.
- **Swing cadence.** The book is reviewed **weekly** (signal at the week's last close, trades at the next open), not monthly. A rank buffer keeps turnover, and so costs, down; 003 noted that wider buffers helped (observation only).
- **A shorter-horizon swing alternative.** Connors & Alvarez (2008), practitioner rules: buy a pullback (2-period RSI very low) in a long-term uptrend (close > 200-day SMA), and exit on a close above the 5-day SMA, with no stop.
  - Our data: 5-day losers above the 200-day SMA earned +0.31% per 5 days in 2005–18. That's about the cost, and the effect is fading.
  - So it's tested here as the competing family. Selection decides between the families, not us.

## Hypothesis
**H7:** a weekly-reviewed long book of the strongest NSE stocks, with crash protection (volatility targeting and/or an index trend filter), earns more return per unit of drawdown than equal-weight buy & hold, after cash costs, in both periods. The stock selection beats random selection run under the same risk overlay.

**Falsified if**, out-of-sample:
1. CAGR/maxDD ≤ equal-weight buy & hold's; or
2. CAGR ≤ NIFTY 50's; or
3. it doesn't beat the same book with **random stock selection** (same N, buffer, overlay; 50 seeds) on CAGR at p < 0.05.

## Data and universe
- Stack D panel (002's `features.build("D")`): adjusted bhavcopy, delisted names included.
- Tradeable on day d: F&O-eligible and 20-day median value ≥ ₹10 crore, both known at d−1.
- NIFTY 50 from `data.bars("NIFTY50")`.
- **Periods:**
  - In-sample: 2006-01-01 → 2018-12-31. This lets the 252-day features warm up.
  - Out-of-sample: 2019-01-01 → latest. **Run once.**
- **Multiple-testing disclosure:** 2019–26 has already been looked at by 001, 002 (×2), 003 and 006. This is the **6th look**. Forward paper trading remains the clean test.

## Family A: momentum swing book (weekly)
- **Score**, known at the close of the signal day; returns skip the last 5 days to avoid short-term reversal:
  - `m6`: 126-day return;
  - `m12`: 252-day return;
  - `radj`: the mean of the 126-day and 252-day returns, divided by the 252-day daily-return volatility. This is NSE's momentum-index style.
- **Book:**
  - Hold the top **N ∈ {10, 20}** tradeable names by score.
  - A held name stays until its rank drops below 2N, or it stops being tradeable.
  - Freed slots are filled from the top ranks.
  - New names get equal weight in the gross exposure. Existing positions drift between reviews and are not re-sized unless the overlay changes exposure.
- **Overlay** (gross exposure g ∈ [0, 1]; the rest is cash, earning 0 for judging; a 5% cash yield is reported for information):
  - `none`: g = 1.
  - `trend`: g = 1 if NIFTY's close > its 200-day SMA at the signal close, else 0 (sell everything).
  - `vol`: g = min(1, 15% / σ). σ is the annualised realised volatility of the **unscaled** book's daily returns over the last 63 days (Barroso & Santa-Clara).
  - `both`: g = the trend value × the vol value.
  - g is updated at each weekly review. Trades are made only when |Δg| > 0.1, or names change.
- **Grid:** score {m6, m12, radj} × N {10, 20} × overlay {none, trend, vol, both} = **24 cells**.

## Family B: Connors pullback swing (daily)
- **Setup at the close of t:**
  - tradeable;
  - close > SMA200;
  - RSI(2) < **x ∈ {5, 10}**;
  - optional momentum filter **mom_pct ≥ 0.7** (on/off).
- **Entry:** next open, at 10% of equity each, at most 10 positions. Same-day signals are taken lowest RSI(2) first.
- **Exit:** at the next open after a close > SMA5, or after 10 bars. No stop (Connors).
- **Overlay:** {none, trend}. With `trend`, there are no new entries while NIFTY < its 200-day SMA.
- **Grid:** x × mom × overlay = **8 cells**.

## Common mechanics
- **Costs:** 0.15% per side on traded value (cash model). The futures model is reported for family B.
- **Fills** are at the open. A missing price carries the last value.
- **Flagged corporate-action days:** a name with a flag on the day is not traded that day. Prices are already adjusted.

## Selection (pre-registered; `book.py select`)
1. Metric: in-sample **CAGR / |maxDD|** (Calmar), cash costs.
2. Pick the family with the higher **mean** Calmar over its cells.
3. Within that family, pick the overlay with the highest mean Calmar.
4. Within that overlay, pick the cell with the highest Calmar. Ties go to the simpler cell: N = 10 < 20; m12 < m6 < radj; mom off.
5. If no cell beats equal-weight buy & hold's in-sample Calmar, record "no in-sample region", and still run the chosen cell out-of-sample for the record.

## Out-of-sample and baselines (run once)
- The chosen cell, in both cost models.
- **Random selection, 50 seeds:**
  - Family A: the score is replaced by a random number, redrawn at every review, under the same N, buffer and overlay.
  - Family B: random tradeable names above SMA200 replace the RSI signals, with the same entry count per day, the same exits and the same overlay.
- **Benchmarks:** NIFTY 50; equal-weight buy & hold (002's `benchmarks`).
- **Report:**
  - CAGR, max drawdown, Calmar, volatility and Sharpe (rf = 0);
  - turnover and cost drag;
  - exposure;
  - returns by year.

## Sensitivity (out-of-sample and in-sample, one at a time)
- **Family A:** N ± (15 / 30); buffer 1.5N / 3N; vol target 12% / 20%; vol window 42 / 126; trend SMA 150 / 250; review every 2 weeks.
- **Family B:** RSI x ± one step; exit SMA 3 / 10; max bars 5 / 20; mom edge 0.6 / 0.8.

## Pass criteria
- Falsifiers 1–3 don't fire.
- In-sample Calmar > equal-weight buy & hold's.
- No sensitivity variant takes out-of-sample Calmar below equal-weight buy & hold's by more than 25%.

**If it passes:**
- paper trading (the `scan/daily_job.py` pattern);
- then the full cost model on Fyers.

**If it fails:** the next iteration needs new information, not re-tuning on 2019–26.

## Amendments (before the out-of-sample run)
1. **Random-selection baseline for family A, 11 Dec 2026.** The spec's baseline re-draws a random score at every review. With a 2N buffer, that replaces nearly the whole book every week. A sanity check (in-sample, radj N = 20, 8 seeds) gave random selection **−3.3% CAGR, about 15%/yr of costs, against +15.8% for equal-weight buy & hold**. That's a straw man, not a test of selection.
   - **New baseline:** at each review, the random book makes **the same number of name swaps as the strategy did at that review**. It drops random held names (plus any that became untradeable) and adds random tradeable names, under the same overlay and N. Turnover and costs match, so only *which* stocks are held differs.
   - Found from the in-sample check only. Nothing out-of-sample had been run.
2. **Benchmark bias, 11 Dec 2026.** 002's `benchmarks()` equal-weight buy & hold holds every symbol that *ever* had stock futures, from the period start. That includes stocks that joined F&O later *because* they rose, which is lookahead in universe membership.
   - Measured: in-sample, future joiners returned 17.2% CAGR against 10.0% for names tradeable on day 1. The biased benchmark shows 15.8% against an honest 10.0%. Out-of-sample: 18.7% against 15.4%.
   - **Falsifier 1 and the in-sample pass criterion now use equal-weight buy & hold of the names tradeable on the first day** (`ew_tradeable_start_*`). The old benchmark is still reported, and the results say whether the strategy also beats it.
   - Found before any out-of-sample run.
