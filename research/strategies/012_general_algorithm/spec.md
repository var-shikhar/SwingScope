# Strategy 012: does the algorithm work on any instrument? A pre-registered generalization test

Status: **spec, written before any data was downloaded** (11 Dec 2026). User goal: "update ourselves until we can say our algo works and can be used on any instruments".

"Any instruments" can only be shown on the instruments tested. So the claim under test is: **the same frozen rules, applied unchanged, work across many markets and asset classes**. The output is a scoreboard of where each component works and where it fails.

## The general algorithm (GA v1): frozen
It needs nothing market-specific: no index, no fundamentals, no intraday data.

**For a universe of N instruments with daily OHLC:**
1. **Eligibility at the week's last close:**
   - ≥ 260 bars of history;
   - a finite score;
   - **close > the instrument's own SMA200.** This is time-series momentum / absolute trend (Moskowitz, Ooi & Pedersen 2012; Faber 2007), and it replaces 007's NIFTY switch.
2. **Score:** `radj` = mean(126-day and 252-day return, both skipping the last 5 days) / 252-day daily-return volatility. This is the score that held on NSE F&O, the NSE lockbox and U2.
3. **Book:**
   - hold the top **K = clip(round(N/4), 3, 10)** eligible instruments, equal weight 1/K of gross exposure;
   - held names stay while ranked inside 2K;
   - if fewer than K are eligible, the rest stays in cash;
   - weekly review; orders at the next open.
4. **Risk overlay:** gross exposure = min(1, 15% / the book's realised 63-day volatility). There's **no market-index switch.**
5. **Cash** earns 2% a year (USD-like), the same for every universe, for comparability.
6. **Costs per side, by class:**

   | Class | Cost per side |
   |---|---|
   | US, DE, JP, AU, CA, BR equities | 0.10% |
   | UK | 0.30% (stamp duty) |
   | FR | 0.20% (financial transaction tax) |
   | KR, HK | 0.15% |
   | TW | 0.25% |
   | ETFs | 0.05% |
   | Indices (traded via futures or ETFs) | 0.05% |
   | FX | 0.02% |
   | Crypto | 0.15% |

**Variants reported for equity-market universes only.** They don't change GA, and are not part of the general claim:
- **"007-like":** the index-level switch (local index > SMA200) instead of the instrument filter;
- **"009-like":** tug_radj with the index switch. Only run if the market's open prices pass the quality check below.

## Universes (Yahoo daily, auto-adjusted; 2008-01-01 → latest; crypto from 2017-01-01)
| Class | Universes |
|---|---|
| Equity markets (single stocks) | UK, Germany, France, Japan, Hong Kong, Korea, Taiwan, Australia, Canada, Brazil, US (US was spent for 4 other variants in 010; GA is new) |
| Equity indices | about 25 world indices (local currency); NSE sector indices |
| ETFs | US sector ETFs; iShares country ETFs; commodity ETFs; bond ETFs; a multi-asset (GTAA-style) basket |
| FX | about 16 currencies, as USD price of the foreign currency, spot only (no carry) |
| Crypto | about 20 large coins, weekdays only |

**Data rules, fixed now:**
- **Lists are today's constituents** (survivors). Absolute returns are flattered. Only the *comparisons* below are evidence.
- **Spike cleaning:** a close that jumps > +100% and reverses by > 45% the next day (or falls > 50% and recovers by > 90%) is set to missing. The count is reported.
- **Open-price quality:** the share of days with open == previous close. Open-based features (tug) are used only if that share is < 10%. FX and crypto never use them.
- Missing tickers are dropped and listed.

## Measurements per universe (each run once)
- **A. GA.**
- **B. Random picks:** same eligibility, overlay and swap counts as GA, 50 seeds. This gives the **selection value**: p = share of seeds with Sharpe ≥ GA's.
- **C. Trend filter only, no selection:** every eligible instrument at 1/N, plus the vol target (Faber-style). This gives the **filter value** against D.
- **D. Equal-weight buy & hold** of the instruments with data on the first day (point-in-time).
- **E. Per-instrument overlay** (non-single-stock universes): each instrument alone. Long when close > SMA200, sized min(1, 15%/σ63), else cash; compared with that instrument's buy & hold. Reported: the share of instruments with a higher Sharpe, the share with a shallower max DD, and the median changes.

## Pass definitions (fixed now)
- **Selection works in U:** p < 0.10 vs random picks.
- **Overlay works in U:** C's max DD is ≥ 10 points shallower than D's, and C's Sharpe ≥ D's − 0.10.
- **GA works in U:** GA Sharpe > D's Sharpe **and** GA max DD shallower than D's.
- **"Works on any instrument" (the general claim):** GA works in ≥ 75% of universes **and** in ≥ 50% of the universes in every class.
- **Single-instrument use is supported** if E shows a higher Sharpe *and* a shallower DD in ≥ 60% of instruments.

## Predictions, written before the data
| Component | Prediction | Basis |
|---|---|---|
| Overlay / filter | Cuts drawdowns almost everywhere; Sharpe gains mainly in commodities, FX, indices; mixed in single stocks | Hurst, Ooi & Pedersen 2017 |
| Cross-sectional selection | Positive in most equity markets **except Japan**, in country indices, and in commodities; weak in FX and bonds; crypto positive but noisy | Asness, Moskowitz & Pedersen 2013 |
| tug_radj (equity markets) | Helps where institutions dominate; uncertain elsewhere | Lou, Polk & Skouras 2019; our 010 |
| The general claim | Likely **fails the strict 75% bar** on selection; likely **passes** on the overlay | |

## What follows from the result
- Each failure is a finding about *where* the edge lives. **No universe may be re-run with changed rules.**
- A GA v2, if any, is a new spec, judged on universes not used here, or on forward data.

## Status log
- **11 Dec 2026, harness checks (no real universe touched):**
  - **Truncation test:** all 6 GA features pass 25/25 (`general.py --causal`).
  - **Noise test** (scratch script; 6 runs of 40 random-walk instruments, no edge by construction): selection p-values were 0.40, 0.13, 0.57, 0.50, 0.50 and 0.07, so 1 of 6 is below 0.10. That's consistent with no false edge. The harness doesn't invent selection skill on noise.
  - **Not yet run:** all 20 universes in `universes.py` remain **unspent**.
  - **Next:** `general.py uk germany france japan hongkong korea taiwan australia canada brazil us world_indices nse_sectors us_sectors country_etfs commodities bonds gtaa fx crypto` (each runs once), then the scoreboard against the pass definitions above.
