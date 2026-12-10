# Strategy 009: factor lab, walk-forward and lockbox (11 Dec 2026)

**In one line:** measuring what actually predicts NSE stock returns showed a stable mechanism, the **intraday-vs-overnight "tug of war"** (Lou, Polk & Skouras 2019). Adding it to 007's momentum score gives **`tug_radj`**, which beats 007, random picks and NIFTY's risk profile in the walk-forward and **in a lockbox of 156 stocks never touched during development**.

## Protocol
- **Lockbox:** md5(symbol) % 10 < 3, fixed before any feature was computed. That's 156 of 492 symbols (`out/lockbox.json`). All development used the other 336.
- **Walk-forward 2010–26:** learned weights (icw, ridge) are refit each year on past weeks only.
- **Book:** 007's weekly book (top 10, 2N buffer, NIFTY trend × 15% vol target, cash costs, 4% on idle cash). Any gain therefore comes from the score.
- **Trials:** all 11 dev trials are logged in `out/trials.csv`, and the selected model's Sharpe is deflated for that count.
- **Leak disclosed:** the feature study (`out/ic.csv`) includes 2019–26, and the round-2 idea came from it. The lockbox is the clean test, because the stocks are disjoint. The time period is shared, though, so market-wide effects are not independent.

## The market's "math": what predicts returns (dev stocks, weekly rank IC; `out/ic.csv`)
- **Stable in all three eras** (2006–12, 2013–18, 2019–26):
  - **intraday 1-year return:** +0.037 / +0.039 / +0.030 (1 week ahead), t > 3 each;
  - **overnight 1-year return:** −0.033 / −0.019 / −0.016;
  - 12-1 momentum: +0.031 / +0.034 / +0.026;
  - radj: +0.039 / +0.039 / +0.022;
  - 1-week reversal: +0.041 / +0.028 / +0.025;
  - weak weekly close (low close location in the week): +0.031 / +0.027 / +0.020.
- **Strong before 2019, faded after:** low volatility, low idiosyncratic volatility, low beta and the MAX effect.
- **Nothing:** size, Amihud illiquidity, skewness, nearness to the 20-day high, range compression, 1-month reversal.
- **The mechanism:** momentum built during trading hours, where institutions trade, persists. Momentum built in overnight gaps reverses. 007's total-return momentum mixes the two.

## Trials (dev, walk-forward 2010–26; 007 on the same stocks: 10.4% CAGR, −31.2% DD, Sharpe 0.80)
| Trial | CAGR | Max DD | Calmar | Sharpe | Beats 007 in all 3 eras |
|---|---|---|---|---|---|
| icw_h4 (all features, IC weights, 4-week target) | 9.7% | −25.5% | 0.38 | 0.87 | no |
| icw_h1 | 7.9% | −26.0% | 0.30 | 0.71 | no |
| ridge_h4 | 9.6% | −30.5% | 0.31 | 0.86 | no |
| ridge_h1 (turnover 20×) | 10.7% | −26.8% | 0.40 | 0.93 | no |
| tug (intraday − overnight) | 10.8% | −24.0% | 0.45 | 0.91 | yes |
| **tug_radj (tug + radj)** | **12.4%** | **−23.2%** | **0.53** | **1.00** | **yes → selected** |
| tug_radj + reversal timing (turnover 17×) | 11.3% | −28.7% | 0.39 | 0.91 | no |
| icw_h4, t > 3 | 6.9% | −28.0% | 0.25 | 0.69 | no |
| tug_radj, vol target 20% | 13.7% | −26.1% | 0.52 | 1.00 | yes (Sharpe 0.995 < 0.999) |
| tug_radj, N = 15 | 11.5% | −22.2% | 0.52 | 0.95 | no |
| tug_radj + low idio vol | 11.4% | −24.4% | 0.47 | 1.00 | no |

The selection rule (best Sharpe among models beating 007 in all eras) was fixed before round 3 ran.

**Lesson:** letting a model weight 25 features did *worse* than one clean mechanism. Short-term reversal is real, but turnover costs eat it in a weekly book.

## Verification of tug_radj
**Dev stocks, 2010–26** (`out/verify_dev_tug_radj.json`):
- **Random selection** under the same overlay and turnover: 4.0% mean, 95th percentile 7.3%; tug_radj p = 0.00.
- **Deflated Sharpe** over 11 trials: **P(true Sharpe > 0) = 99.95%** (Sharpe 1.00 against a 0.17 bar).
- **Improvement over 007 alone:** Sharpe of the difference 0.20, deflated probability 55%. **Better, but not proven better.**
- **Costs ×2:** 11.4% CAGR, Sharpe 0.93. **One-day delay:** 10.9%, Sharpe 0.89.

**Lockbox, 156 untouched stocks, 2010–26, run once** (`out/LOCKBOX_tug_radj.json`):

| | CAGR | Max DD | Calmar | Sharpe |
|---|---|---|---|---|
| **tug_radj** | **10.4%** | **−21.7%** | **0.48** | **0.85** |
| 007 | 9.7% | −22.3% | 0.44 | 0.77 |
| Random selection (50 seeds) | 5.1% (p = 0.00) | | | |
| Equal-weight buy & hold (lockbox names tradeable on day 1) | 9.2% | −43.8% | | |
| NIFTY 50 | 10.0% | −38.4% | | |

By era, tug_radj vs 007 (Calmar): 2010–12 0.29 vs 0.49 (lost); 2013–18 0.33 vs 0.19; 2019–26 0.88 vs 0.74.

**Full universe, the one actually traded (2010–26):**

| | CAGR | Max DD | Sharpe | Average exposure |
|---|---|---|---|---|
| **tug_radj** | **11.6%** | **−26.3%** | **0.94** | 64% |
| 007 | 10.3% | −31.8% | 0.79 | |
| NIFTY | 10.0% | −38.4% | | |

By era (tug_radj / NIFTY):

| | 2010–12 | 2013–18 | 2019–26 |
|---|---|---|---|
| tug_radj | 9.9% | 8.5% | 14.7% |
| NIFTY | 4.1% | 10.7% | 11.7% |

## Verdict
**tug_radj replaces 007 as the strategy to trade.**
- **The stock-selection edge is established:** it beats random selection at p = 0.00 in dev *and* in the untouched lockbox, and the deflated Sharpe is 99.95%.
- **As a whole system:** NIFTY-like or better returns (11.6% vs 10.0% a year) with about two-thirds of the drawdown.
- **Not established:** that it's much better than 007. The improvement isn't significant on its own, and in the lockbox it lost to 007 in 2010–12.

**Known risks:**
- **Sector concentration.** The current book has 5 banks out of 10. There's no sector data yet; a sector cap is the next experiment.
- **It can trail NIFTY for years** (2013–18).

**Live book:** `scan/book_009.py`.
