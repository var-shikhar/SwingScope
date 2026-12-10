# Strategy 008: improving 007, results (11 Dec 2026)

**In one line:** two of the eight published refinements passed the in-sample gate: the low-volatility screen and the breadth regime. **They made 008 *worse* out-of-sample, so they're rejected.** The robustness battery, run on both, shows that **plain 007, with idle cash in a liquid fund, passes every test on the pass bar.** 007 stays the strategy and goes to paper trading.

- **How to reproduce:** `strat.py check` (base = 007, exact) → `select` → `final` → `robust 008` / `robust 007`. Raw output in `out/`.
- **Cash:** every result below assumes idle cash earns 4% a year (a liquid fund), unless marked otherwise.

## In-sample gate (2006–18; must beat the base in both halves; `out/gate.csv`)
| | H1 Calmar | H2 Calmar | In-sample Sharpe | Result |
|---|---|---|---|---|
| base (007) | 0.88 | 0.42 | 0.99 | |
| I1 Clenow slope × R² | 0.84 | 0.15 | 0.82 | fail |
| I2 residual momentum | 0.78 | 0.53 | 1.02 | fail (H1) |
| I3 frog-in-the-pan | 0.70 | 0.19 | 0.81 | fail |
| I4 inverse-vol weights | 0.86 | 0.57 | 1.09 | fail (H1, narrowly) |
| I5 stock above SMA100 | 0.86 | 0.28 | 0.95 | fail |
| I6 15% gap filter | 0.90 | 0.39 | 1.01 | fail (H2) |
| **I7 breadth regime** | 1.00 | 0.51 | 0.99 (equal) | pass |
| **I8 low-vol screen** | 0.93 | 0.72 | 1.16 | pass |
| **I7 + I8 combined** | 1.13 | 1.19 | 1.18 | pass → chosen |

## Out-of-sample (2019 → 1 Dec 2026; 7th look at this period)
| | CAGR | Max DD | Calmar | Sharpe | p vs random selection (CAGR) |
|---|---|---|---|---|---|
| **008** (I7 + I8) | 10.8% | −26.1% | 0.41 | 0.89 | 0.00 |
| **007** | **12.7%** | **−20.3%** | **0.62** | 0.92 | 0.08 (in-sample 0.00) |
| 007 with cash at 0% (as in its own results) | 10.8% | −21.9% | 0.49 | 0.80 | 0.10 |
| NIFTY 50 | 11.8% | −38.4% | 0.31 | 0.75 | |
| EW buy & hold, names tradeable on day 1 | 15.4% | −44.1% | 0.35 | 0.87 | |

The in-sample gain from I7 + I8 (Calmar 0.67 → 0.93) **reversed out-of-sample** (0.62 → 0.41). That's in-sample overfitting, even with the two-halves gate. Keeping 007 is the conservative choice: it means not adopting a change.

## Robustness battery (`out/robust_007.json`, `out/robust_008.json`)
| Test (pass bar from `spec.md`) | **007** | 008 |
|---|---|---|
| Out-of-sample Calmar > buy & hold (0.35) and CAGR > NIFTY (11.8%) | **pass:** 0.62, 12.7% | fail: 10.8% |
| Random selection: out-of-sample p < 0.05, or in-sample p < 0.05 with out-of-sample p < 0.20 | **pass:** 0.00 / 0.08 | pass: 0.00 / 0.00 |
| Costs ×2: out-of-sample CAGR > NIFTY − 2% (9.8%) | **pass:** 11.5% | fail: 9.4% |
| One-day execution delay: out-of-sample CAGR > 9.8% | **pass (barely):** 9.9% | fail: 9.3% |
| Random universe halves: both profitable with Calmar > buy & hold, in ≥ 4 of 5 splits | **pass, 5/5:** out-of-sample CAGR 11.8–18.6%, Calmar 0.68–1.19; in-sample Calmar 0.39–0.61 | fail, 2/5 |
| Bootstrap P(CAGR > 0) ≥ 95% (12-month blocks, 2006–26) | **pass:** 100%; 5th percentile 6.1%, median 12.5% | pass: 100% |
| Sensitivity, out-of-sample Calmar range | 0.54–1.12, all above buy & hold | 0.32–0.67 |
| Rolling 3-year windows (216): CAGR > NIFTY / drawdown shallower / CAGR > 0 | 67% / 84% / 89% | 59% / 79% / 96% |
| Worst 3-year CAGR | −7.9% a year (NIFTY's worst: −3.9%) | −3.6% |

## Verdict
**007 is good enough to paper trade, and only then to trade with real money at reduced size.** It passes every pre-set test:
- it makes money in all five random halves of the stock universe;
- it survives double costs and a one-day delay;
- it beats NIFTY on return in two-thirds of 3-year windows, and on drawdown in 84% of them.

**What still isn't proven:**
- **Its edge over random stock picks out-of-sample is p = 0.08.** Much of its value is risk control (exposure about 55%, drawdown about half the market's), not stock picking.
- **It can lag NIFTY for years.** Its worst 3-year stretch was −7.9% a year.
- **The test period 2019–26 has been looked at 7 times.** Only live trading gives a clean answer now.

**The plan:**
1. Paper trade 007 for 3 months (`scan/book_007.py`), with idle cash in a liquid fund.
2. Pass if live returns stay inside the backtest's range.
3. Then trade it with real money at reduced size, re-checked every quarter.
4. Don't tune it on 2019–26. `review=2w`, N = 15 and trend SMA 150/250 all look better out-of-sample, which is exactly why they mustn't be chosen from it.
