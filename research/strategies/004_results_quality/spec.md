# Strategy 004: results-based screen ("fundamentally sound"), alone and as a filter on 002 (daily, long)

Status: **spec, written before any test** (2 Dec 2026). The data collector (`common/fetch_nse_results.py`) has been run, but no fundamental variable has been looked at against returns. It covers `EXECUTION.md` P2.

## Why
- 001–003 used price only, and none beat buy & hold. Results are **new information** that the price studies never used.
- Two well-documented effects to test on NSE:
  1. **Post-earnings drift:** stocks that react strongly to good results keep drifting the same way for weeks.
  2. **Quality / growth filter:** technical setups in companies with growing sales and profit should work better than setups in shrinking ones.
- This is the "fundamentally sound" half of the project goal.

**H4a (filter):** 002 daily setups in stocks whose latest reported quarter shows year-on-year growth in both sales and profit (`sound`) earn more per trade than 002 setups in the other stocks.

**H4b (stand-alone screen):** after a results announcement with a strong positive market reaction and positive profit growth, buying at the next open and holding for `hold` sessions beats random entries into the same stocks (with the same holding period), and the portfolio beats equal-weight buy & hold on return per unit of drawdown.

**Falsified if:**
- **H4a:** out-of-sample, `sound` 002 trades don't beat the other 002 trades by > 0.05R, or don't beat the matched random baseline at p < 0.05.
- **H4b:**
  - it doesn't beat the random same-stock entries at p < 0.05 out-of-sample; or
  - its portfolio return per unit of drawdown doesn't beat equal-weight buy & hold out-of-sample; or
  - it flips sign under one-step parameter changes.

## Data
- **Results:** `nse_results.duckdb` from NSE's free filings.
  - One basis per company-quarter: consolidated if filed, else standalone. The **original** filing, not revisions.
  - XBRL starts with the Mar 2018 quarter (banks Jun 2018), so YoY growth is first available for the Mar 2019 quarter.
- **Prices:** the adjusted bhavcopy panel (`adjust.py`), 002's stack-D universe (F&O on the day, ≥ ₹10 cr median value), including delisted names.
  - **Survivorship:** NSE's results lists can be empty for delisted or renamed symbols. The share of 002 setups without results data is reported per year.
- **Variables** (rupee values as filed; EPS isn't used because it isn't adjusted for bonuses or splits):
  - `sales`: `RevenueFromOperations` (non-banks); `InterestEarned` + `OtherIncome` (banks).
  - `pat`: `ProfitLossForPeriod` (non-banks); `ProfitLossForThePeriod` (banks).
  - `g_sales = sales_q / sales_{q-4} − 1` and `g_pat = pat_q / pat_{q-4} − 1`. Both quarters must be on the same basis. `g_pat` is undefined (not `sound`) when `pat_{q-4} ≤ 0`.
  - `sound`: `g_sales > 0` and `g_pat > 0`.

## Point-in-time rules (no lookahead)
- **Known at:** a quarter's numbers are known from the **broadcast timestamp** of its original filing.
- **Reaction session R:**
  - if the broadcast is before 09:15 IST, R is that day's session;
  - otherwise R is the first session after the broadcast day. A broadcast during market hours therefore spans two sessions; that's covered by measuring from the close before the broadcast day.
- **Reaction:** `EAR = close[R] / close[day before the broadcast day] − 1`, minus NIFTY 50's return over the same window.
- **Entry:** the open of the session after R (H4b). For H4a, a setup on bar t uses the latest quarter broadcast before t's session opened.
- **EAR threshold (causal):** "top X%" means EAR at or above the X-th upper percentile of **all events in the previous 250 sessions**.

## Rules
### H4a: 002 with a fundamental tag
- 002 daily, exactly as chosen (`002_trap_pullback_wholesale/out/chosen_D.json`); trades from `backtest.run`.
- Each trade is tagged `sound`, `not_sound` or `no_data` from its setup bar. Compare avgR, `t_month` and win% by tag, both cost models.
- Matched random baseline (as in 002), drawn only from `sound` stock-days. Then a portfolio of `sound` trades only.

### H4b: post-results drift
- **Event:** a results announcement where `EAR` ≥ the top-`X` threshold, plus (if `need_growth`) `g_pat > 0`.
- **Trade:** buy at the entry open. Hold `hold` sessions and exit at that close. No stop in the main test; a variant adds a 2 × ATR(14) stop.
- **Grid** (in-sample): X ∈ {10%, 20%} × hold ∈ {20, 40, 60} × need_growth ∈ {on, off}, 12 cells.
- **Selection rule** (fixed now):
  1. Keep cells with n ≥ 200 and `t_month` > 0 (cash costs).
  2. Pick `hold` by the highest mean `t_month` across its 4 (X, need_growth) cells.
  3. Within it, pick (X, need_growth) by the highest `t_month`. Ties go to the simpler option (X 20%, need_growth off).
  4. If nothing qualifies, record that and run X 10%, hold 40, need_growth on, for the record.
- **Baselines** (50 seeds):
  - `random_same`: same stocks, entry at a random session within ±60 sessions of the event (excluding the 5 sessions around it), same hold;
  - `random_any`: any tradeable stock-day, same hold.
- **Portfolio:** equal weight 5% per position, at most 20 positions, cash otherwise, entries in event order (largest EAR first on ties). Compare with equal-weight buy & hold of the universe and with NIFTY 50.

### Costs
Cash 0.1% + 0.05% slippage per side (~0.32% round trip), and futures ~0.13% for F&O names, as in 002.

## Periods (honest about what has been seen)
- **In-sample:** events from 1 Apr 2019 to 31 Dec 2022. All selection happens here.
- **Out-of-sample:** events from 1 Jan 2023 to the latest data, **run once**.
- **Caveat:** prices in 2019–26 were already used by 001–003, but no fundamental variable was. The fundamental signal is untested there; the 002 parameters were not chosen there either, though they were evaluated there.
- **True out-of-sample:** forward paper trading (`EXECUTION.md` P1).

## Pass criteria (both stages, before any use in the scanner)
- Out-of-sample avgR > 0 under cash costs, with `t_month` > 2.
- Beats its random baseline at p < 0.05 out-of-sample.
- Portfolio return per unit of drawdown beats equal-weight buy & hold out-of-sample.
- No sign flips under one-step changes:
  - H4b: X ±1 step, hold ±1 step, need_growth flipped;
  - H4a: the `sound` definition with `g_sales` or `g_pat` > 10% instead of > 0.
