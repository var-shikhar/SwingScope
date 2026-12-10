# Re-test plan: confirm the strategy on fresh evidence, and sharpen the research process

Written 11 Dec 2026, after strategy 010. Read it together with `RESEARCH_MAP.md`.

**Where we stand.** The candidate is the combined momentum book:
- tug_radj for large F&O names, plain radj for non-F&O mid-caps;
- NIFTY > SMA200 × 15% vol-target overlay;
- weekly top 10, 2N buffer.

All historical test beds are spent: F&O 2019–26, the F&O lockbox, U2 (partly) and the US. **A re-test only counts if it uses evidence the strategy hasn't been shaped by.** This plan lists where that evidence can still come from, in order of cost.

## Part 1: re-test tracks

### T1. Freeze the final design (strategy 011): do this first, about 1 hour
- **What to write:** `strategies/011_combined_book/spec.md`, containing:
  - the exact rules above;
  - how the two rankings merge: each name's score is its percentile rank within its own universe, then all names are ranked together;
  - costs, cash yield, and the liquidity floor.
- **No tuning.** Its backtest on 2010–26 is reported only as the *expected range* for T2, never as evidence.
- **Deliverables:**
  - `scan/book_011.py`, the live book;
  - `strategies/011_combined_book/expect.json`, the weekly-return distribution from a 12-week block bootstrap of the 2010–26 backtest. It holds the 5/50/95% bands for cumulative return, drawdown and alpha vs random picks at 13, 26 and 52 weeks.

### T2. Forward test: the only fully clean evidence (starts the week after T1; runs 52 weeks)
- **Weekly run** (P1 job pattern, `scan/daily_job.py`):
  - refresh the bhavcopy;
  - compute the book;
  - post orders to the Signals inbox;
  - simulate fills at Monday's open;
  - append to `scan/out/ledger_011.csv`.
- **Shadow ledgers in the same job,** at no extra cost:
  - 007 core, tug_radj and radj alone;
  - **random picks under the same overlay** (10 fixed seeds), so selection alpha is measured live;
  - NIFTY, and equal-weight buy & hold of the universe.
- **Checkpoints, pre-set:**

  | Week | What happens |
  |---|---|
  | 13 | Sanity only: fills, costs and data issues. No performance decision. |
  | 26 | **Keep** if cumulative return is inside `expect.json`'s 5–95% band and selection alpha vs random is ≥ its 5th percentile. **Investigate** if outside the band. **Stop** if max DD is beyond the backtest's worst 26-week DD. |
  | 52 | **Decision:** real money at reduced size (e.g. 25%), or back to research. Use the same band test, plus alpha vs random at one-sided p < 0.20. A year can't prove a slow edge, so the bar is "not contradicted". |

- **Needs from the user:** the scanner API key in `research/scan/.env`, and approval to schedule the job (launchd file already in `scan/`).

### T3. More fresh markets: mechanism replication, cheap, 1–2 hours each
- **How:** run the frozen rules, unchanged, on Yahoo large caps of other markets. Each market is a new holdout for the *mechanism*, used once.
  - Candidates: UK (FTSE 100), Japan (Nikkei 225), Germany (DAX + MDAX), Korea (KOSPI 50), Taiwan (Taiwan 50), Brazil (Ibovespa).
  - Each uses its local index for the trend switch, local costs, and 2008 → latest.
- **Scoreboard:** for each market, whether tug_radj beats radj, whether either beats random picks, and the overlay's drawdown cut.
- **Prediction, written now:**
  - tug_radj beats radj in markets dominated by institutions;
  - the overlay cuts drawdowns everywhere;
  - plain momentum is weak in large caps.
- **What a fail means:** if tug_radj loses in most markets, our NSE large-cap result is likely luck and the combined book drops back to 007's radj.
- **Caveat:** these are today's survivors, so only comparisons *between* variants and *against random picks* count.

### T4. Better data and real costs (ROADMAP phase 3; needs the user's Fyers login)
- Re-run 011 on Fyers daily data. It should match the bhavcopy within tolerance.
- **Full cash cost model:** brokerage, STT 0.1% on buy and sell for delivery, exchange fees, stamp duty, GST, and slippage scaled to each order's share of 20-day traded value.
- **Capacity:** the largest account size at which no order exceeds 1% of a stock's 20-day median traded value.

### T5. New information: candidates that still have clean old holdouts
The old holdouts (F&O 2019–26, the lockbox, U2) only fail to judge *re-mixes of the same price information*. A genuinely new data source can still be tested on them.
1. **Earnings filter (004 data):** e.g. skip momentum names with falling YoY profit, or require a positive post-results drift.
2. **NSE delivery percentage** (security-wise deliverable data, public archive): a "real buying" filter on momentum names. Not downloaded yet.
3. **F&O open interest** (`fo_fut.oi`, already local): rising OI with rising price as a large-cap confirmation.

Each gets its own spec. It's developed on F&O 2005–18 only and judged once on F&O 2019–26 + the lockbox + U2, all of which are clean for new information.

### T6. Bookkeeping re-test
- **Re-judge 001–003 against the unbiased benchmark** (`ew_tradeable_start_*`) for the record. Verdicts shouldn't change (they lost to buy & hold either way), but the record should be right.

## Part 2: sharpen the research process (the "skillset")

### What went wrong or nearly wrong, and the fix to make permanent
| Lesson (where it happened) | Permanent fix |
|---|---|
| Benchmark lookahead: "ever-F&O" equal-weight buy & hold inflated by 3–6% CAGR (found in 007) | One benchmark module, `common/benchmarks.py`, with only point-in-time universes. Delete the biased call from 002's code path. |
| Straw-man random baseline: random re-draws churned the book (007) | The random baseline always matches the strategy's swap counts. Build it into the report card. |
| In-sample winners lost out-of-sample (008 low-vol + breadth) | Gate on *both* in-sample halves, and still treat the out-of-sample result as the judge. Already the rule; keep it. |
| F&O wins didn't transfer to mid-caps (R2) or the US (radj) | Every adopted change needs **≥ 2 independent beds**: universe, market or period. |
| Simulator overrides edited a copy of the panel (attribution bug) | One panel accessor; overrides go through function arguments, not dict mutation. |
| pandas 3 copy-on-write, rounding asserts, groupby key shapes | A `common/pitfalls.md` checklist, read before writing new pipeline code. |

### Tools to build (about half a day, before T3/T5)
1. **`common/report_card.py`:** one call produces the standard card for any book:
   - CAGR, max DD, Calmar, Sharpe, exposure, turnover and cost drag;
   - random picks with matched swaps (p-values);
   - costs ×2 and a one-day delay;
   - 5 random universe halves;
   - rolling 3-year windows vs the index;
   - bootstrap, and deflated Sharpe.

   It writes JSON plus a markdown table. Every strategy uses it, so results stay comparable.
2. **`research/TRIALS.csv`, a global trial ledger:** every evaluated variant across all strategies, with the bed it touched. The deflated Sharpe uses the *project-wide* trial count, not the per-strategy one.
3. **`research/HOLDOUTS.md`:** a ledger of each test bed and every look at it. `RESEARCH_MAP.md` §3 moves there and is updated by the report card automatically.
4. **A generic truncation test,** `common/test_causal.py`: given any feature function and panel, it checks values at random t with and without later bars. Run it for every new feature.
5. **A pre-registration template,** `strategies/_template/spec.md`: hypothesis, falsifiers, beds (development vs judge), selection rule and pass bar, filled in before code.

## Order of work
1. **Skillset tools 1–5,** about half a day. They make every later test cheaper and comparable.
2. **T1, freeze 011,** then **T2, start the forward ledger.** The clock starts once the API key is in place.
3. **T3, foreign replications,** one market per session. The scoreboard goes into `RESEARCH_MAP.md`.
4. **T5, new information:** delivery %, then earnings, then OI.
5. **T4** when the user runs the Fyers download; **T6** any time (bookkeeping).

## What would change the plan
- **T3 shows tug_radj failing in most markets:** drop it, and run 011 with radj everywhere.
- **T2 week-26 stop rule fires:** pause the forward test and run a post-mortem. Don't re-tune on the forward data.
- **A T5 filter passes on all three clean beds:** add it to 011 as version 2, with its own forward ledger next to v1.
