# Execution tracker: goal, path, done, pending

**The one file to read first.** We work only on the **Pending** list, top to bottom. When an item is done, move it to **Done** with the date and the evidence (a file or a number). Research detail lives in `README.md`, `ROADMAP.md` and `strategies/*/results.md`; this file only tracks execution.

Last updated: 2 Dec 2026 (P0 done; P1 built; P2 data downloading).

## Goal
A daily list of **N NSE stocks** that are **technically set up and fundamentally sound**, each with:
- a **direction** (long, or short through F&O);
- an **entry, stop and target**;
- a reason.

It is posted automatically to the app's Signals inbox. It is trusted only after it has beaten (a) random picks and (b) simply holding the stocks, first in a backtest on free data and then in live paper trading.

## Path
```
data (free)  ->  scan  ->  filters  ->  backtest gate  ->  paper trade  ->  live list in app
 NSE archive      002     + fundamentals   vs random &      daily job,       signals inbox,
 + NSE MCPs       rules   + shorts         buy & hold       tracked fills    risk controls
```

## Resources (what each one is for)
| Resource | Use it for | Don't use it for |
|---|---|---|
| NSE bhavcopy archive (`common/fetch_nse_bhav.py`, local DuckDB) | **Backtests and the daily scan:** 2005→, every stock including delisted names, F&O, adjusted with `adjust.py` | — |
| **NSE Bhavcopy MCP** (agent tool) | **Daily job:** checking that yesterday's data is present; spot checks of any of 7,092 symbols (5 years); corporate actions per symbol | **Bulk history:** each call returns at most 3 months, and prices are unadjusted |
| **CM-Market MCP** (agent tool) | **Live session:** quotes for paper-trade fills during the day (has a limit been hit?); market breadth, gainers and losers, India VIX for context | **Backtests:** live data only, and stale outside 09:15–15:30 IST |
| Yahoo (yfinance) | Second source and 1h bars | Primary data |
| App `POST /api/signals` (API key) | Publishing the list: long / short / exit / watch, with levels in `payload` | — |
| Fyers (shared login, user runs it) | **Phase 3:** final re-check before real money | — |

The MCPs are reachable from agent sessions (Claude), not from the Python code. So the **engine** (scan, backtest) runs in Python on the local archive. The **daily job** is an agent that refreshes the data, runs the engine, checks the result against the MCPs and posts the signals.

## Done
- [x] **App:** charts, screener, backtester, alerts and a signals inbox with an API (`backend/`).
- [x] **Free data foundation:** NSE bhavcopy 2005–27 Nov 2026, survivorship-free, F&O, corporate-action adjusted (`DATA.md`).
- [x] **Testing harness:**
  - lookahead tests;
  - costs;
  - in-sample / out-of-sample split;
  - random baselines;
  - portfolio simulation.
- [x] **Strategies 001–003 tested.** Only **002 daily** survives, as "revise": it beats random entries (p 0.04–0.08) and loses to buy & hold (+3.7% vs +18.7% CAGR).
- [x] **Live scanner for 002:** `scan/swing_ready.py` (29 Nov 2026).
- [x] **002 re-run on data to 27 Nov 2026,** reproduced on macOS (`strategies/002_trap_pullback_wholesale/results_2026-11.md`, 29 Nov 2026).
- [x] **NSE Bhavcopy and CM-Market MCPs checked** (2 Dec 2026): data to 1 Dec 2026; live feed working.
- [x] **Strategy 006, candle-state RL** (11 Dec 2026, user request): tabular RL agents on YTC-style daily candle states. **DROP**: no validation region, −0.017R cash out-of-sample, p = 0.26 vs context-matched random (`strategies/006_candle_rl/results.md`). Lead: candle close location as a filter on 002, in-sample only.
- [x] **Strategy 007, risk-managed momentum swing book** (11 Dec 2026, user: "build a strategy which works"). Best result so far: out-of-sample 10.8% CAGR / −21.9% max DD (NIFTY 11.8% / −38%; unbiased EW buy & hold 15.4% / −44%). Fails CAGR > NIFTY and p < 0.05 vs random selection, so **paper trade, not live** (`strategies/007_risk_managed_swing/results.md`; `scan/book_007.py`).
- [x] **Benchmark bias found** (11 Dec 2026): 002's `benchmarks()` equal-weight buy & hold includes stocks that joined F&O later (future winners): 15.8% vs an honest 10.0% CAGR in 2006–18, 18.7% vs 15.4% in 2019–26. Use `ew_tradeable_start_*` from 007's `bench()` from now on.
- [x] **Strategy 008, improvements to 007** (11 Dec 2026): 8 refinements from the literature; 2 passed in-sample and failed out-of-sample, so rejected. Robustness battery: **007 (idle cash in a liquid fund) passes every test**; next step is to paper trade it for 3 months (`strategies/008_momentum_improved/results.md`). 2019–26 has now had 7 looks.
- [x] **Strategy 009, factor lab** (11 Dec 2026): `tug_radj` (intraday − overnight momentum + radj, in 007's risk-managed book) passes walk-forward and a 156-stock lockbox (10.4% CAGR / −21.7% DD vs NIFTY 10.0% / −38.4%; random p = 0.00; deflated Sharpe 99.95% over 11 trials). **It replaces 007 as the strategy to trade.** The lockbox is now spent (`strategies/009_factor_lab/results.md`).

## Pending (in order)
Owner: **C** = Claude, **U** = user.

### P0. Housekeeping (blocks commits)
- [x] **Fix git in this folder** (2 Dec 2026): `git worktree repair` from `~/Downloads/indicator`, plus `core.autocrlf=input`. The Windows copy had left 280 files with CRLF line endings that showed as modified.
- [x] **C:** add `research/requirements.txt` and a one-line macOS venv setup to `README.md` (2 Dec 2026; venv at `research/.venv`).

### P1. Daily paper-trading job (starts the clean, live test; no new research needed)
- [x] **C:** `scan/daily_job.py` (2 Dec 2026; paper start 1 Dec 2026; first run found 3 working orders):
  1. fetch the latest bhavcopy days;
  2. rebuild adjustments;
  3. run the scan;
  4. update a **paper ledger**: fills simulated from the next day's bars with the backtest's own rules (`backtest.run_trade`);
  5. write `scan/out/ledger.csv` and a daily report.
- [x] **C:** post new setups (`direction="long"`, levels in `payload`), fills and exits (`direction="exit"`) to `POST /api/signals` with `source="scanner"`. Built; posting is inactive until `research/scan/.env` exists.
- [ ] **U:** create an API key for a scanner user (account menu → API keys). Put it in `research/scan/.env` as two lines, `APP_URL=https://…` and `API_KEY=ik_…`. The file is git-ignored.
- [ ] **U (approve) / C:** schedule it Mon–Fri 19:30 IST: `scan/run_daily.sh` and the launchd file `scan/com.indicator.daily-scan.plist` are ready; install needs your OK. Then **C:** an agent step that checks freshness with the Bhavcopy MCP and adds a market note (breadth, VIX) from CM-Market.
- **Exit criterion:** 3 months of ledger. Live avgR within the backtest's confidence band → go to Phase 3. If not → back to research.

### P2. Fundamentals layer: strategy 004 (the "fundamentally sound" half of the goal)
- [ ] **C:** data source (free): NSE quarterly results filings (XBRL) and the board-meeting / results calendar. Store them point-in-time: only what was public on each date, to avoid lookahead.
- [ ] **C:** `spec.md` before testing. Hypothesis: 002 setups (or momentum stocks) with improving earnings beat 002 alone and buy & hold. Candidate filters:
  - year-on-year sales and profit growth;
  - an earnings surprise proxy (the results-day gap);
  - post-results drift.
- [ ] **C:** backtest with the same protocol. Gate: beats matched random, and portfolio CAGR per unit of drawdown beats equal-weight buy & hold.

### P3. Short side: strategy 005 (the "direction" half of the goal)
- [ ] **C:** the mirror of 002 on F&O stock futures. Modelled with lot sizes, margin, monthly roll and futures costs (`fo_fut` gives eligibility and prices). Lot sizes before Jul 2024 still need a source.
- [ ] **C:** the same test protocol and gate.

### P4. Before real money (`ROADMAP.md` phases 3 and 5)
- [ ] **U + C:** re-check on Fyers data with the full cost model (STT, fees, stamp duty, GST).
- [ ] **C:** engine parity: the app's Strategy Lab and the research backtester produce identical trades.
- [ ] **C:** risk controls in the job: total open risk, a drawdown kill switch, sector caps, F&O margin checks.
- [ ] **C:** monitoring: data freshness, a live-vs-expected report, Fyers token health.

## Decision log
- 11 Dec 2026: 2019–26 has now had 6 looks (001, 002 ×2, 003, 006, 007). No further rule may be chosen from it; new candidates go straight from in-sample to paper trading.
- 29 Nov 2026: backtests use free and open data only, no purchased data (user).
- 2 Dec 2026: the NSE Bhavcopy and CM-Market MCPs join the system (user). Use them as in the Resources table.
- 2 Dec 2026: next work is P1 and P2, in parallel (user: "yes, we can do that").
