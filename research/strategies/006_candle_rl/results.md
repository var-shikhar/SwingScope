# Strategy 006: candle-state RL, results (11 Dec 2026)

**In one line:** the RL agents learned real but weak candle information. It's far too small to pay a 0.1R round-trip cost. **Verdict: DROP as a stand-alone strategy.** There's one lead worth testing: candle close location as a *filter* on 002.

- **How to reproduce** (each step runs in seconds):
  `rl.py grid` → `rl.py select` → `rl.py final` → `rl.py named` → `rl.py sens`.
- **Checks run before any results:**
  - Lookahead: `test_no_lookahead.py` passes 5,120/5,120 truncation checks.
  - The vectorised engine matches an independent bar-by-bar loop on 3,000 E trades and 3,000 M hold paths. M's policy evaluation matches a loop on 4,000 trades with an arbitrary sell policy. All of these show 0 mismatches.
- **Data:** stack D (survivorship-free, adjusted), 463 symbols, 505,867 candidate stock-days, entries to 1 Dec 2026.

## The hurdle
Buying every candidate with E's exits earns **+0.014R gross and −0.099R after cash costs**. The median cost is 0.10R per trade, because the signal-candle stop is tight: the median 1R is 3.0% of price. A candle state has to be worth more than +0.1R to break even.

## Validation grid (train 2005–14, judged on 2015–18; `out/grid.csv`)
- **All 24 cells are negative under cash costs.**
  - E: −0.06 to −0.28R.
  - M: −0.02 to −0.13R.
  - Every `t_month` is below 0.
- **M, the agent that also learns exits, is the less bad of the two:** about −0.04R cash, about 0R futures. So the learned exit helps, but not enough.
- **Under the pre-registered rule (step 4):** no validation region. The out-of-sample test was run for the record with E, S1, θ = 0.
- **Process note:** the first `final` run crashed while writing JSON, after the numbers had printed. The rerun used the same frozen policy and is deterministic, so it's the same single out-of-sample run.

## Out-of-sample, 2019 → 1 Dec 2026 (run once; `out/eval.json`)
| | Cash | Futures |
|---|---|---|
| Trades / avgR | 3,848 / **−0.017R** | 3,848 / +0.050R |
| `t_month` | −0.23 | 0.76 |
| `random_context` avgR (p) | −0.037R (**p = 0.26**) | +0.033R (p = 0.30) |
| `random_any` avgR (p) | −0.087R (p = 0.00) | −0.018R (p = 0.00) |
| Portfolio CAGR / max DD | **−12.7% / −70%** | −6.7% / −56% |
| Equal-weight buy & hold / NIFTY | +18.8% / −42%, +11.8% / −38% | |

- **Every pass criterion fails** except falsifier 3, which doesn't fire (state values persist weakly; see below).
- The policy beats random *any-context* entries but not random entries **in the same context**. Whatever the policy gains, it gets from the context it picks, not from the candle.
- The in-sample row in `eval.json` (+0.114R) is a fit to the training data and isn't evidence.

## What the agent actually learned (`out/patterns.csv`)
- **It mostly buys downtrending, low-momentum stocks:** 2,003 of 3,848 out-of-sample trades are trend down / momentum low, and only 211 are trend up / momentum high. **The RL rediscovered short-term reversal,** which `01_market_analysis` found to be real but fading. It lost.
- **Its top learned states** (n ≥ 200 in-sample) did poorly when traded out-of-sample:
  - close M, bear, FU, trend down, momentum mid: −0.05R (n = 399);
  - close H, bull, inside, trend down, momentum low: −0.08R (n = 1,225).
  - One, close M bear FD (a trap) in a downtrend with high momentum, made +0.40R, but on n = 139, which is noise-sized.
- **The candle does carry information, just too little:**
  - State-value rank correlation between periods (190 states with n ≥ 150 in each): train→validation 0.09, validation→OOS 0.23, train→OOS 0.12.
  - High-close bars beat low-close bars in every period (avgR after cash costs; the third column is out-of-sample):

    | Close location | Train | Validation | Out-of-sample |
    |---|---|---|---|
    | High | −0.07 | −0.10 | −0.06 |
    | Low | −0.17 | −0.21 | −0.11 |

  - Closes below the prior low (DN) are the worst relation, at −0.22 / −0.15 / −0.10. YTC's close-location reading is directionally right.
- **Only 1 of 190 states is ≥ 0R after cash costs in all three periods:** close H, range, UP, trend down, momentum mid, at +0.05 / +0.02 / +0.02R. It's barely positive and one of 190, which is what chance would produce.
- **The robust finding is a pattern to *avoid*:** a **low-close bear bar that closes below the prior low, in an uptrend with high momentum**. It returns −0.33 / −0.26 / −0.25R in all three periods (n ≥ 150 each).
  - Part of this is stop geometry: after a low close, the next open sits near the stop. The random baseline shares the stop *rule* but not this candle's geometry.

## Named patterns (comparison only; `out/named_patterns.csv`)
- **All eight are negative after cash costs out-of-sample:** engulfing −0.07, hammer −0.05, piercing −0.18, morning star −0.05, harami −0.10, inside bar −0.10, NR7 −0.05, doji −0.08R.
- **Against random entries in the same context, the classic bullish reversals have a small, same-sign edge in all three periods:**

  | Pattern | Train | Validation | Out-of-sample |
  |---|---|---|---|
  | Hammer | +0.03 | +0.09 | +0.03R |
  | Engulfing | +0.02 | +0.07 | +0.03R |
  | Morning star | +0.13 | +0.05 | +0.02R |

  This is consistent with the learned table: there's a little information, but about a third of the cost or less. Inside bar, NR7 and doji show nothing.

## Sensitivity (`out/sens.csv`, for the record)
- Out-of-sample cash avgR stays between −0.03 and −0.00 for θ, the state set, k, the stop buffer and the momentum edges. k = 800 shrinks every state below θ, so it takes no trades. E with 5 bars is −0.11R.
- **The one sign flip is E with 20 bars: +0.019R out-of-sample** (validation −0.08R). That's longer holding catching 2019–26 drift, not candles, and it has no in-sample support.

## Verdict and what follows
**DROP 006 as a stand-alone entry strategy.**
- Daily candle states, learned by either a bandit or a full Q-learning agent, don't beat random entries in the same context after costs.
- This agrees with the published record on named patterns, and with YTC's own position (blogs p113): candles matter as a read *inside* a setup, not as the setup.

**The lead, to be tested in-sample only** (2019–26 is used):
- Use candle close location as a **filter or veto on 002's daily trap entries**, for example skipping fills after a low-close bear bar that closed below the prior low.
- It needs its own spec, judged on 002's 2005–18 period, with forward paper trading as the out-of-sample test.
