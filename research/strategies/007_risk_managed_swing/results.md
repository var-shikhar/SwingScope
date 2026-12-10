# Strategy 007: risk-managed momentum swing book, results (11 Dec 2026)

**In one line:** the best result in this project so far. Out-of-sample it made **+10.8% a year with a −21.9% max drawdown**, against −38% for NIFTY and −44% for buy & hold. But it **fails 2 of the 3 pre-registered falsifiers**: its CAGR is below NIFTY's, and the stock selection beats random selection only at p = 0.10. **Verdict: REVISE → forward paper trading**, not real money.

- **How to reproduce:** `book.py grid` → `select` → `final` → `sens`. Raw output is in `out/`.
- **Spec amendments, both made before the out-of-sample run** (`spec.md`):
  1. The random baseline now matches the strategy's turnover. The original one was a straw man.
  2. **The equal-weight buy & hold benchmark used by 001–003 has lookahead bias.** It holds every symbol that *ever* had futures, including future winners. In-sample it shows 15.8% CAGR against an honest 10.0%; out-of-sample 18.7% against 15.4%.

## Chosen by the pre-registered rule (in-sample 2006–18)
- **The choice:** family A (momentum swing book), `radj` score, N = 10, overlay `both` (NIFTY above its 200-day SMA × a 15% volatility target).
- **The radj score:** the mean of the 6- and 12-month returns, skipping the last week, divided by 1-year volatility.
- **The book:** reviewed every week; trades at the next open; held names stay while they rank in the top 20.
- **How the families compared** (mean in-sample Calmar): family A 0.30, family B (Connors RSI(2) pullback) 0.16. Family B pays 4–12% a year in costs.
- **By overlay** (family A): none 0.19, trend 0.24, vol 0.33, **both 0.42**. As Barroso & Santa-Clara (2015) predict, the volatility overlay turns momentum's −70% to −79% drawdowns into −22% to −36%.

## Results (cash costs, cash earns 0)
| | In-sample 2006–18 | Out-of-sample 2019 → 1 Dec 2026 |
|---|---|---|
| **007** CAGR / max DD / Calmar | **12.0% / −21.8% / 0.55** | **10.8% / −21.9% / 0.49** |
| Sharpe / volatility / average exposure | 0.86 / 14.7% / 54% | 0.80 / 14.3% / 57% |
| Turnover / cost drag | 6.5× / 1.0% a year | 6.5× / 1.0% a year |
| With futures costs | 12.6% / 0.58 | 11.4% / 0.54 |
| With 5% on idle cash (information only) | 14.6% / 0.70 | 13.1% / 0.66 |
| Random selection, same overlay and turnover (50 seeds) | 2.8%, p = 0.00 | 7.8% (5–95%: 3.8–11.6%), **p = 0.10** |
| EW buy & hold, names tradeable on day 1 (unbiased) | 10.0% / −62.6% / 0.16 (Sharpe 0.56) | 15.4% / −44.1% / 0.35 (Sharpe 0.87) |
| EW buy & hold, old benchmark (biased) | 15.8% / −72.9% / 0.22 | 18.8% / −41.6% / 0.45 |
| NIFTY 50 | 10.9% / −59.9% / 0.18 (Sharpe 0.58) | 11.8% / −38.4% / 0.31 (Sharpe 0.75) |

**By year (cash):**

| | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|
| Return | −11.6% | 22.5% | 37.1% | −2.9% | 38.7% | 8.7% | −2.0% | 5.8% |

In-sample, 2008 was −17% against about −60% for the market.

## Against the pre-registered tests
| Test | Result |
|---|---|
| 1. Out-of-sample Calmar > equal-weight buy & hold | **PASS:** 0.49 vs 0.35 unbiased, and 0.45 biased |
| 2. Out-of-sample CAGR > NIFTY | **FAIL:** 10.8% vs 11.8%. It passes with the 5% cash yield, but that was pre-registered as information only |
| 3. Beats random selection at p < 0.05 | **FAIL:** p = 0.10 for CAGR, 0.08 for Calmar. In-sample p = 0.00 |
| In-sample Calmar > equal-weight buy & hold | PASS: 0.55 vs 0.16 |
| Sensitivity (`out/sens.csv`) | **PASS:** all 11 variants have out-of-sample Calmar 0.42–0.94 and in-sample Calmar 0.40–0.63, all above buy & hold. N = 15/30, review every 2 weeks and trend SMA 150 are all *better* out-of-sample, but they mustn't be picked from it |

## What this means
- **The risk overlay is real and robust.** It halves the drawdown in every period and every variant. Its cost is giving up some return in strong bull years. Exposure averages about 55%, so the idle cash matters: in a liquid fund it would add about 2.3% a year.
- **The momentum selection added about +3% a year over random picks out-of-sample, but that isn't significant over 8 years** (p = 0.10). In-sample it was clear (+9% a year, p = 0.00). Momentum's out-of-sample edge is smaller, as `01_market_analysis` found (+0.4%/month, both periods).
- **On Sharpe, it ties buy & hold out-of-sample:** 0.80 against 0.87 and 0.75. Its advantage is the drawdown profile, −22% against −38% to −44%. That's real for a trader who has to survive drawdowns, but it isn't a higher return.
- **Process count:** this was the 6th look at 2019–26. The period can't be used to choose anything further.

**Next:**
1. **Paper trade 007 exactly as chosen**, with idle cash in a liquid fund. Weekly review, signals posted to the app. This is the clean out-of-sample test.
2. **Re-judge 001–003 against the unbiased benchmark** for the record. They still lose: 002 made 3.7% against 15.4%.
3. Improvements must come from **new information** (004 fundamentals, F&O hedging), judged in-sample first.
