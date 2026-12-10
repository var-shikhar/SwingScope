# Strategy 008: improving 007 with published momentum refinements

Status: **spec, written before any test** (11 Dec 2026). Base: 007 as chosen (`../007_risk_managed_swing/out/chosen.json`):
- `radj` score, N = 10, buffer 2N;
- NIFTY 200-day trend filter × 15% volatility target;
- weekly review, trades at the next open, cash costs.

## Candidate improvements (each one switch against the base)
| ID | Change | Source |
|---|---|---|
| I1 | Score = 90-day log-price regression slope (annualised) × R² | Clenow, *Stocks on the Move* (2015) |
| I2 | Score = residual momentum: daily returns net of β × NIFTY (252-day β), summed over t−251…t−21, divided by their std | Blitz, Huij & Martens (2011, JEF) |
| I3 | Score = mean of the percentile ranks of `radj` and of −ID (information discreteness over 252 days, skipping 5: sign(r) × (%negative days − %positive days)) | Da, Gurun & Warachka (2014, RFS), "frog in the pan" |
| I4 | Inverse-volatility weights (1/σ63) inside the book, at the same gross exposure | risk-parity practice; Wright Research; NSE momentum-index vol adjustment |
| I5 | Stock trend rule: a candidate must close above its SMA100, and a held name below its SMA100 is sold at the review | Clenow |
| I6 | Gap filter: exclude names with any \|daily return\| > 15% in the last 90 days | Clenow |
| I7 | Breadth regime: the trend switch is "> 50% of tradeable stocks above their SMA200" instead of NIFTY > SMA200 | market-breadth / time-series momentum practice |
| I8 | Low-vol screen: exclude the top 20% of tradeable names by 252-day volatility | Blitz & van Vliet (2007); Joshipura (2020, NSE momentum + low-vol) |

**Cash.** Idle cash is assumed to sit in a liquid fund earning **4% a year** for *all* variants, including the base. That's conservative: Indian liquid funds paid about 4–8% over 2006–26. Results with cash at 0% are reported too.

## Selection (pre-registered; in-sample only, 2006–2018)
1. A candidate **passes** if, against the base:
   - Calmar is higher in **both** in-sample halves (H1 2006–2012, H2 2013–2018); **and**
   - the full in-sample Sharpe is higher.
2. **Scores are mutually exclusive** (I1, I2, I3): keep the passing score with the best full in-sample Calmar.
3. **Combine** all kept changes. The combination must also pass step 1 against the base.
   - If it doesn't, drop the kept change with the smallest individual full in-sample Calmar gain, and repeat.
   - If nothing survives, 008 = 007 (no improvement).
4. The combination is frozen in `out/chosen.json`.

## Out-of-sample (2019 → latest; 7th look at this period, disclosed)
Run once, reporting:
- 008 against 007 (both with 4% cash);
- equal-weight buy & hold of the names tradeable on day 1 (007 amendment 2);
- NIFTY 50;
- random selection with the same overlay and swap counts (50 seeds).

## Robustness battery on the frozen 008 (reported; nothing is chosen from it)
1. **Costs ×2:** 0.30% per side.
2. **Execution delay:** trade at the open one day later than the signal allows.
3. **Universe halves:** the symbols split at random into A and B (5 different splits). It must make money, with Calmar above buy & hold's, in both halves, in both periods.
4. **Rolling 3-year windows,** 2006 → latest: the share of windows where 008's CAGR > NIFTY's, and where its max drawdown is shallower.
5. **Block bootstrap of monthly returns** (12-month blocks, 2,000 draws), across the whole history: P(CAGR > 0), P(CAGR > NIFTY), and the 5th-percentile CAGR.
6. **One-step sensitivity** of each kept parameter.

## "Good enough to trade" (pass bar)
All of these must hold:
- out-of-sample Calmar > buy & hold's, **and** CAGR > NIFTY (with 4% cash);
- out-of-sample p < 0.05 vs random selection, **or** in-sample p < 0.05 with out-of-sample p < 0.20;
- costs ×2 and the one-day delay each keep out-of-sample CAGR > NIFTY − 2%;
- both universe halves are profitable, with Calmar > buy & hold, in at least 4 of 5 splits;
- bootstrap P(CAGR > 0) ≥ 95%.

**If it passes:** paper trade for at least 3 months, then real money at reduced size. **If it doesn't:** state which test failed.
