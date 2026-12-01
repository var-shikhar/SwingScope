# Strategy 002 daily: re-run on data to 27 Nov 2026 (2 Dec 2026)

**In one line:** the October results reproduce exactly on macOS with the updated free NSE data. The verdict is unchanged: **REVISE**. The trap timing still beats random entries, but the portfolio is far behind buy & hold.

- **How to reproduce:** `rerun.py out_2026-11`. Output in `out_2026-11/`; the log is `out_2026-11.log`.
- **Rules:** the pre-registered `out/chosen_D.json`, unchanged. Nothing was re-tuned.
- **Data:** NSE bhavcopy cash + F&O, 17 Oct–27 Nov 2026 added (28 sessions). NSE corporate actions refreshed (1,550 adjustment factors). 492 symbols.

## Reproduction check (vs `out/trades_D_out_of_sample.csv`, entries before 17 Oct)
- **In-sample 2005–18:** identical (2,510 trades, +0.064R cash, the same portfolio).
- **Out-of-sample trades:** 2,245 of 2,256 match.
  - The other 11 are the same trades under a new symbol: NSE's symbol-change list now maps ICICIPRULI → ICICILIFE.
  - 19 matched trades changed result, all of them still open on 16 Oct (`end-of-data`). They now run to their real exits.

## Out-of-sample 2019 → 27 Nov 2026
| | Cash | Futures |
|---|---|---|
| Trades / avgR | 2,285 / +0.046R | 2,285 / +0.109R |
| `t_month` | 2.39 | 2.93 |
| p vs matched random (50 seeds) | **0.08** (was 0.04) | 0.04 |
| Portfolio CAGR / max drawdown | +3.7% / −39.1% | +8.2% / −31.1% |
| Equal-weight buy & hold | **+18.7% / −41.6%** | |
| NIFTY 50 | +10.0% / −38.4% | |

## Unseen period (entries 17 Oct – 27 Nov 2026)
- 29 trades, averaging **+1.07R**. Not meaningful:
  - **The 21 closed trades average −0.12R.** The gain sits in 8 trades still open, valued at the 27 Nov close (PRESTIGE alone is +13R).
  - NIFTY rose ~13% in the window. 002's profits have always come from strong rallies.
- **2026 as a whole:** −0.30R per trade (396 trades).

## What follows
Nothing new can be learned from free daily history: all of it since 2005 is used. The next clean evidence comes from forward paper trading (`EXECUTION.md` P1). Improvement has to come from new information (P2 fundamentals, P3 shorts), not from re-tuning 002.
