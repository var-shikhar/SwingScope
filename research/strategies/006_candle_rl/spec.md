# Strategy 006: candle-state reinforcement learning (daily, long)

Status: **spec, written before any test** (11 Dec 2026). Nothing here has been backtested yet. User request: "use reinforcement learning to build an algorithm that reads the candlesticks and finds a pattern", using the Lance Beggs (YTC) material and other sources.

## Why this shape (sources)
- **YTC reads candles, not named patterns.** Each bar is graded by where it closes in its range (high / mid / low close) and its body (bull / range / bear), and is read in context: trend, S/R, and its relation to the prior bar (blogs p93–94, p167–168, p306; PAT p554). A rejection shows as a tail through a level or a fast two-bar reversal (blogs, `notes/ytc_blogs.md` §acceptance/rejection). A reversal candle at the end of a pullback is a **with-trend** setup (blogs p113). A candle pattern's influence lasts about **1–6 bars** (blogs p184–185, p279).
- **Named patterns (hammer, engulfing, morning star…) have a weak record.** Published tests on US large caps found no value after costs (Marshall, Young & Rose 2006). They are measured here only as a comparison, not as the hypothesis.
- **Our own base rates** (`01_market_analysis/report.md`): 5-day reversal is real but fading; gap-ups fade intraday; momentum is the robust effect. A candle agent could simply rediscover momentum or reversal. The **context-matched random baseline** below is built to stop that from counting as a candle edge.
- **Why RL, and why tabular.** The agent learns a value for each candle state from experience, and a policy from those values. The state space is small and discrete, so the learned Q-table **is** the list of patterns, and it can be read and audited. Deep RL (neural policy, PPO) is deliberately not used: about 1.4 M in-sample stock-days with a weak signal would let a network fit noise. It can come later if the tabular agent finds something.

## Hypothesis
**H6:** the last daily candle, read the YTC way and placed in its trend and momentum context, carries information about the next 1–10 days. A policy learned by RL on 2005–2018 picks long entries that beat **random entries in the same context with the same exits**, out-of-sample and after costs.

**Falsified if** any of these holds:
1. Out-of-sample avgR ≤ 0 under the cash cost model.
2. It doesn't beat `random_context` out-of-sample at p < 0.05 over 50 seeds (the binding test for "the candle adds something").
3. The state values don't persist: the rank correlation of state values between train (2005–14) and validation (2015–18) is ≤ 0. In that case there's no stable pattern to learn, whatever the backtest says.
4. One-step parameter changes flip the sign of out-of-sample avgR.

## Data and universe (stack D of strategy 002)
- `strategies/002_*/features.build("D")`: adjusted NSE bhavcopy, survivorship-free, symbols that ever had stock futures, 2005 → latest bar.
- **Tradeable on day d:** F&O-eligible on d and 20-day median traded value ≥ ₹10 crore up to d−1 (002's rule). Trades spanning a flagged corporate-action date are skipped.
- **Periods:**
  - Train: 2005–2014.
  - Validation: 2015–2018. Used only to choose the agent, the state set and the threshold.
  - Out-of-sample: 2019 → latest. **Run once.** 001–003 have used this period, but no candle-state rule has been tested on it.
  - Forward: paper trading, if it passes.

## Candle state (known at the close of bar t)
Let rng = high − low, and ATR = 14-bar ATR at t−1.
- **CL, close location:** (close − low)/rng: **L** < 1/3, **M**, **H** > 2/3 (rng = 0 → M).
- **B, body:** (close − open)/rng ≥ 0.25 → **bull**; ≤ −0.25 → **bear**; else **range**.
- **R, range size:** rng/ATR < 0.75 → **narrow**; > 1.5 → **wide**; else **normal**.
- **P, relation to the prior bar**, checked in this order:
  1. **UP:** close > prior high.
  2. **DN:** close < prior low.
  3. **FD (failed down, a trap):** low < prior low, close back inside.
  4. **FU (failed up, a rejection):** high > prior high, close back inside.
  5. **IN:** otherwise.
- **PB, prior candle:** the CL × B of bar t−1 (9 values).
- **Context:**
  - **T, trend:** **up** if close > SMA50 and SMA50 > SMA50 20 bars ago; **down** if both are below; else **side**.
  - **M, momentum:** 002's `mom_pct` (126-day return percentile, known at d−1): < 0.3, 0.3–0.7, ≥ 0.7.

**State sets** (the "pattern complexity" choice, made on validation):
| Set | Components | States |
|---|---|---|
| S1 | CL, B, P, T, M | 405 |
| S2 | S1 + R | 1,215 |
| S3 | S2 + PB | 10,935 |

## Trade mechanics (both agents)
- **Entry:** decided at the close of t, market order at the next open, e = t+1.
- **Stop:** min(low[t], low[t−1]) − 0.1 ATR, the signal-candle stop. 1R = open[e] − stop.
  - Skip the trade if open[e] ≤ stop, if 1R < 0.5 ATR (002 amendment 1), or if 1R > 8% of the entry.
- **Fills:** stops fill at the stop, or at the open on a gap through it; the OHLC path rule as in 002. One position per symbol at a time.
- **Costs:** cash, 0.15% per side (judged); futures, 0.065% per side (reported). Both are charged in R.

## The two agents
**E, entry agent (one-step RL, a contextual bandit).**
- Action at the close of t, in state s: **buy** or **wait**.
- The exit is fixed:
  - the stop;
  - trailing the stop up to 0.1 ATR below each newly confirmed swing low (`trail_sl`, truncation-tested in 001/002);
  - a time exit at the close of bar e + 9 (10 bars; YTC's 1–6 bar influence plus room to trail).
- **Value:** Q(s) = shrunk mean of the trade's R after cash costs, over every training bar in state s (overlapping trades allowed for learning).
  - Shrinkage toward the global mean: Q̂ = (n·Q + k·Q̄)/(n + k), with **k = 200**.
- **Policy:** buy if Q̂(s) > θ.

**M, entry + exit agent (full MDP, batch tabular Q-learning / fitted Q-iteration).**
- **Flat:** the state is s, as for E. Actions: **buy** or **wait** (wait is worth 0).
- **Long, at the close of bar j:**
  - The state is x = (CL × P of bar j, bars held {1, 2, 3–5, 6–10, 11–20}, unrealised R {< −0.5, −0.5–0, 0–1, 1–2, > 2}, T).
  - Actions: **hold** or **sell** (at the open of j+1).
  - The protective stop is always active, and the trade is forced out at the close of bar e + 19.
- **Rewards** in R; they sum to the trade's R:
  - each hold step pays close-to-close (or close-to-stop);
  - sell pays close[j] → open[j+1], less the exit cost;
  - the entry pays open[e] → close[e], less the entry cost.
- **Learning:**
  - Transitions come from holding every training candidate to its stop or 20 bars, so every reachable long state is covered with both actions observed.
  - Q is iterated to convergence: Q(x, hold) = mean[r + V(x′)] and Q(x, sell) = mean[r_sell], with V = max over the actions.
  - A long state with fewer than 50 visits defaults to hold.
  - Q(s, buy) = mean[r_entry + V(x_e)], shrunk as for E.
- **Policy:** buy if Q̂(s, buy) > θ; while long, sell when Q(x, sell) > Q(x, hold).

## Selection (pre-registered; applied mechanically by `rl.py select`)
- **Grid:**
  - agent {E, M} × state set {S1, S2, S3} × θ {0, 0.05, 0.10, 0.20} R = 24 cells.
  - Each cell is trained on 2005–14 and evaluated on 2015–18 (one position per symbol, cash costs).
- **Rule:**
  1. Keep cells with validation `t_month` > 0 and n ≥ 300.
  2. Choose the (agent, state set) with the highest mean `t_month` over its qualifying θ cells.
  3. Then choose θ by the highest `t_month`. Ties go to the simpler option: E over M, the smaller state set, the larger θ.
  4. If nothing qualifies: there's no in-sample region. Record it, and run the out-of-sample test with E, S1, θ = 0 for the record.
- **Refit and test:** the chosen cell is retrained on 2005–2018, frozen, and run once on 2019 → latest.

## Baselines and statistics
- **`random_context`, 50 seeds, binding:** random tradeable bars with the same count per (year × T × M) cell as the policy's trades, the same stop rule and the same exits (for M, its learned exit policy). Whatever the policy gains from choosing trend or momentum context, the baseline gains too. Only the candle is tested.
- **`random_any`:** the same without the context match.
- **Named patterns (comparison only, no selection):** our own implementations of bullish engulfing, hammer, piercing line, morning star, bullish harami, inside bar, NR7 and doji. Each is taken as an entry with E's mechanics, in all three periods.
- **Benchmarks:** NIFTY 50, and equal-weight buy & hold.
- **Statistics:**
  - n, avgR, win%, PF, `t_month` (month-clustered);
  - the portfolio from 002's `portfolio_sim` (0.5% risk, 10 positions, 3% open risk);
  - results by year, and exit reasons.
- **The learned pattern table:**
  - the top and bottom states with n and Q̂ (the "patterns found");
  - the rank correlation of state values between train and validation (falsifier 3).

## Sensitivity (one step at a time, both periods)
- θ ± one grid step; the state set ± one;
- k = 50 / 800;
- E's time exit at 5 / 20 bars;
- the stop buffer 0.05 / 0.2 ATR;
- momentum bucket edges 0.2/0.8;
- M's minimum visits 20 / 200.

## Pass criteria (`ROADMAP.md` Phase 2)
- Out-of-sample avgR > 0 (cash).
- It beats `random_context` at p < 0.05.
- `t_month` > 2.
- Portfolio return per unit of drawdown beats equal-weight buy & hold.
- No sign flips under sensitivity.
- Falsifier 3 does not fire.

## Known limits
- **Daily bars only:** YTC reads candles on the trading timeframe in real time; we grade a finished daily bar. 1h failed for 002 and has only about 3 years of history.
- **Long only.** Bearish candle states are learned as "wait", not as shorts. Shorts belong to P3 (F&O).
- **Survivorship-free universe,** but costs exclude STT detail (Phase 3).
- **The greedy max in M's values is optimistically biased.** That's why every reported number comes from a separate period, never from the Q-values themselves.
