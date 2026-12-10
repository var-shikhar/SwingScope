# Research map: where we are, and how to improve from here

**Read this first when resuming.** It's the state of the search as a graph:
- what was tried, and what each attempt taught us;
- which test beds are spent;
- what to try next, and how.

Detail lives in each `strategies/NNN_*/results.md`; execution status is in `EXECUTION.md`. Update this file at the end of every research session. **The plan for what comes next is `RETEST_PLAN.md`.**

Last updated: **11 Dec 2026** (strategy 010: R1, R2, attribution, and US replication done).

## 0. Resume here (paused 11 Dec 2026, late, mid re-test)
- **Branches:**
  - `dev` has 006–010.
  - `docs/cl/retest-plan` (`RETEST_PLAN.md`) is **waiting for the user's OK to merge**.
  - Current work is on `feat/cl/retest-011`, stacked on the plan branch.
- **Done on `feat/cl/retest-011`:**
  - Process tools: `common/report_card.py`, `common/trials.py` + `TRIALS.csv` (462 trials backfilled from 001–010), `HOLDOUTS.md`, `common/test_causal.py`, `common/benchmarks.py`, `common/pitfalls.md`, `strategies/_template/spec.md`.
  - **Strategy 012** ("does it work on any instrument?"):
    - `spec.md` pre-registers the general algorithm (own-SMA200 filter + radj top K + 15% vol target), 20 universes across equities, indices, ETFs, FX and crypto, pass rules, and predictions.
    - `general.py` (engine) and `universes.py` (ticker lists) are written.
    - Harness checks pass: the truncation test, and the pure-noise test, which found no false edge.
    - **No real universe has been run yet.**
  - **New data:** `common/fetch_nse_mto.py` (NSE delivery %, new information for T5). Fetched 2005 → 8 Jan 2021 (3,977 of 5,437 days, 5.5M rows); **re-run the same command to resume.**
- **Next, in order:**
  1. Run 012 on all 20 universes (command in `012_general_algorithm/spec.md`, Status log), then write the scoreboard.
  2. Finish the delivery fetch, then test the T5 delivery-% filter.
  3. T5 F&O open-interest filter.
  4. T1: freeze 011 (combined book) and its `expect.json`.
  5. T6 bookkeeping.

## 1. The graph
```mermaid
flowchart TD
  subgraph SRC[Sources]
    YTC[YTC / Lance Beggs<br/>price action]
    LIT[Papers: momentum, vol-scaling,<br/>tug of war, low-vol, reversal]
    DATA[Own measurements<br/>01_market_analysis, 009 IC study]
  end

  subgraph DEAD[Dropped: no edge after costs or vs random]
    S001[001 pullback failure<br/>timing +0.07R, portfolio loses]
    S002[002 trap pullback<br/>daily REVISE, 1h DROP]
    S003[003 momentum book + 002 timing<br/>timing did not persist]
    S006[006 candle-state RL<br/>candle info real but < costs]
    S008[008 low-vol + breadth on 007<br/>won in-sample, lost OOS]
    R1[010-R1 NIFTY hedge instead of cash<br/>momentum crash in rebounds]
    R2[010-R2 sector cap 3<br/>helped F&O, not U2]
    CON[Connors RSI2 pullback<br/>costs 4-12%/yr]
  end

  subgraph CORE[What survives every test bed]
    MOM[Momentum, radj score<br/>6+12m return / vol, skip 1w]
    OVL[Crash overlay<br/>NIFTY above SMA200 x 15% vol target<br/>Barroso & Santa-Clara]
    BOOK[Weekly book, top 10, 2N buffer<br/>idle cash in a liquid fund]
  end

  S007[007 = MOM + OVL + BOOK<br/>OOS 12.7% / -20% DD, cash 4%]
  TUG[009 tug_radj<br/>+ intraday minus overnight momentum<br/>F&O lockbox 10.4% / -21.7%]
  U2[010 U2 holdout: non-F&O mid-caps<br/>radj 15.7%/Sh 1.09<br/>tug 11.4%/Sh 0.84]

  YTC --> S001 --> S002 --> S003
  YTC --> S006
  DATA --> S007
  LIT --> S007
  MOM --> S007
  OVL --> S007
  BOOK --> S007
  S007 --> S008
  S007 --> TUG
  LIT --> TUG
  DATA --> TUG
  TUG --> U2
  S007 --> U2
  TUG --> R1
  TUG --> R2
  U2 -. tug did not replicate .-> TUG
  U2 -. radj replicated, stronger .-> S007

  NEXT1[NEXT A: reverse-engineer the return<br/>attribution: overlay vs selection, by regime]
  NEXT2[NEXT B: one combined book<br/>F&O + mid-cap universe, radj]
  NEXT3[NEXT C: fundamentals filter, 004<br/>new information]
  NEXT4[NEXT D: forward data<br/>weekly live book, paper ledger]
  U2 --> NEXT1
  U2 --> NEXT2
  CORE --> NEXT3
  CORE --> NEXT4
```

## 2. Current best and its evidence
| Candidate | Where it's proven | Numbers |
|---|---|---|
| **007 core** (radj + overlay + weekly book) | F&O 2006–18 in-sample; 2019–26 out-of-sample; U2 mid-caps; 5/5 random universe halves; costs ×2; one-day delay | F&O out-of-sample, cash at 4%: 12.7% / −20.3% DD. U2 2010–26: 15.7% / −37.2% DD, Sharpe 1.09 (NIFTY 10.0% / −38.4% / 0.67) |
| **009 tug_radj** (+ intraday − overnight) | F&O dev walk-forward; F&O lockbox; random p = 0.00; deflated Sharpe 99.95% | F&O 2010–26: 11.6% / −26.3%, Sharpe 0.94. **Fails to beat radj on U2.** |

**Working conclusion:**
- The robust edge is **momentum plus risk control**.
- The tug-of-war signal is real in large-cap F&O stocks (stable IC, t > 3 in every era) but doesn't generalise to mid-caps.
- Use `tug_radj` for F&O names and plain `radj` elsewhere, or test that split properly (Next B).

## 3. Test beds and how much is left
| Test bed | Status |
|---|---|
| F&O stock-days 2005–18 (in-sample) | development, used freely |
| F&O 2019–26 | **spent** (7+ looks) |
| F&O lockbox (156 symbols, md5 % 10 < 3) | **spent** (009) |
| U2: non-F&O liquid stock-days (≥ ₹10 cr; `010_refine/u2.py`) | **partly spent:** replication, plus one look for R2 (R1 never touched it) |
| Forward weeks after 1 Dec 2026 | **untouched:** the only fully clean evidence from here on |
| Other markets (US, other EMs via Yahoo) | untouched; good for replicating a *mechanism* |

## 4. Facts that change decisions (keep them)
- **Costs are about 0.3% round trip in cash.** Anything holding for under about 2 weeks must clear that. This killed 001, 002-1h, 006 and Connors.
- **002's `benchmarks()` equal-weight buy & hold has lookahead** (it includes future F&O joiners): +3–6% CAGR. Use `ew_tradeable_start_*` from `007/book.py bench()`.
- **Random-selection baselines must match turnover** (007 amendment 1). Otherwise they're straw men.
- **The market's math** (`009_factor_lab/out/ic.csv`, weekly rank IC; dev F&O stocks):
  - stable: intraday 1-year return (+), overnight 1-year return (−), 12-1 momentum, radj, 1-week reversal, weak weekly close;
  - faded after 2019: low vol, low idio vol, low beta;
  - nothing: size, Amihud illiquidity, skew, breakout proximity.
- **Momentum crashes happen in bear-market rebounds.** Hedging with index shorts makes them worse (R1). Going to cash avoids them.
- **Letting a model weight many features did worse than one clean mechanism** (009 icw/ridge vs tug).

## 4b. Reverse-engineered: where the money comes from (`010_refine/attribution.py`, `out/attribution_*.json`; 2010–26)
| | F&O radj | F&O tug_radj | U2 radj | U2 tug_radj |
|---|---|---|---|---|
| Score + overlay (the strategy) | 10.3% / −31.8% / Sh 0.79 | 11.6% / −26.3% / 0.94 | 15.7% / −37.2% / 1.09 | 11.4% / −37.6% / 0.84 |
| Random picks + overlay | 4.3% / Sh 0.39 | 3.6% / 0.34 | 8.0% / 0.62 | 7.5% / 0.59 |
| Score, trend switch only | 13.1% / −35.4% / 0.78 | 14.1% / −25.8% / 0.95 | 17.2% / −44.8% / 0.89 | 13.1% / −46.4% / 0.78 |
| Score, no overlay | 15.7% / −46.6% / 0.78 | 17.0% / −38.7% / 0.93 | 23.6% / −46.5% / 0.97 | 18.4% / −50.2% / 0.87 |
| Random picks, no overlay | 7.1% / −55.1% / 0.43 | | 12.2% / −59.6% / 0.62 | |

1. **The alpha is stock selection,** +6% to +11% a year over random picks in every bed.
2. **The overlay is a risk dial, not alpha.** It cuts drawdown and CAGR together, and barely moves the Sharpe on F&O (it helps on U2). **Exposure is the main return lever.**
3. **The edge is slow and doesn't decay** (event study, top 10 vs the universe; per 26 weeks):
   - F&O radj: +0.18% at 1 week → +3.9% at 26 weeks; U2 radj: +0.38% → +7.5%. t-stats rise with the horizon.
   - **One week of edge is smaller than a round trip of costs,** so turnover is the enemy. Hold longer: monthly review or a wider buffer.
4. **Selection only earns in uptrends.**
   - NIFTY above its SMA200: F&O +0.30%/week (t 3.7), U2 +0.49% (t 4.5).
   - Below: −0.14% (F&O) and +0.03% (U2).
   - That's why cash (not a hedge, R1) is right in downtrends.

## 4c. US replication (Next E, done; `010_refine/out/us_replication.json`)
- **tug_radj replicates in US large caps:** Sharpe 0.91 vs radj 0.66, max DD −17% vs −22%. SPY: Sharpe 0.61, DD −52%.
- **Plain radj momentum does *not*:** it's worse than random picks (p = 0.90).
- H-slow and H-exposure raised the Sharpe slightly but deepened drawdowns, so neither was adopted.
- **Rule of thumb now:** tug_radj for institution-heavy large caps, radj for NSE mid-caps.

## 5. How to improve from here (ranked)
0. **New hypotheses from 4b** (mechanism-led, not yet tested). They need a fresh judge: forward weeks, or replication in another market (E). Old beds won't do, because 4b looked at all periods.
   - **H-slow:** review monthly, or widen the buffer to 3N, for the same alpha at lower cost.
   - **H-exposure:** when the trend is up, run fully invested (trend switch only); use the vol target only when the trend is down or volatility is extreme.
   - **H-combined:** one book across F&O and U2. U2 holds the bigger selection alpha.
1. **A, reverse-engineer the return (attribution).** Split the strategy's profit into:
   - market exposure timing (the overlay);
   - selection alpha (vs random under the same overlay);
   - sector or factor tilts;
   - the holding-period profile: when, after entry, the money is made;
   - and the loss months.

   This tells us *which* lever to pull. Do it on F&O in-sample and U2 together. It's descriptive, so no holdout is spent.
2. **B, one combined book across F&O and U2,** with radj (and tug for F&O names only). It's the natural trading universe: more names, more diversification. It needs a fresh judge: forward weeks, or replication on another market.
3. **C, fundamentals (004 data).** An earnings-growth or post-results drift filter on the momentum names. This is genuinely new information, so the old holdouts are still valid tests for it.
4. **D, forward evidence:** `scan/book_009.py` / `book_007.py` weekly, with a paper ledger (P1 job pattern). Every week adds clean data.
5. **E, mechanism replication abroad:** the tug-of-war and the overlay on US large caps (Yahoo). It's another market, so it's a fresh holdout for the *idea*.
6. **Parked:** a higher vol target (20%; F&O dev 13.7% / −26% DD), and a sector cap as risk control only (not a return improvement).

## 6. Lab rules (what made results believable)
- Write `spec.md` before the run. Put each rule change in an amendment *before* the run it affects.
- Develop on one bed and judge on another. **Reject at the development stage when the idea hurts there**, so the holdout isn't spent.
- Log every trial and deflate the Sharpe for the number of trials (`009/verify.py`).
- Report failures as plainly as wins. Never pick a parameter because it looked best on a spent period.

## 7. How to resume (commands)
```
research/.venv/bin/python research/strategies/009_factor_lab/model.py trial <name>      # walk-forward trial (F&O dev)
research/.venv/bin/python research/strategies/009_factor_lab/verify.py dev <name>       # stress + deflated Sharpe
research/.venv/bin/python research/strategies/010_refine/u2.py replicate               # U2 holdout (spent for tug/radj)
research/.venv/bin/python research/scan/book_009.py                                     # live book (tug_radj)
research/.venv/bin/python research/scan/book_007.py                                     # live book (007 core)
```
- The shared simulator is `strategies/008_momentum_improved/strat.py: simulate()`. It has switches for score override, universe, sector cap, hedge and delay. Its base reproduces 007 exactly (`strat.py check`).
- Caches live in `research/data/s00{7,8,9}_*.pkl` and `s010_u2.pkl`; delete them to rebuild after a data refresh.
