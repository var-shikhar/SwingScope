# MCX copper intraday: data check and first look (Dec 12 2026)

## Data
- Free long-history MCX copper intraday data is not reachable from the research sandbox
  (Yahoo, Investing, Dukascopy, Hugging Face blocked; Twelve Data has no copper).
- Sample used here: Fyers 1-minute bars for COPPER26DECFUT, Aug 17 to Nov 24 2026, from the
  public GitHub repo deep776-max/FYERS_MCX_COPPER (not copied here; no licence). The epoch in
  that file is IST clock time written as UTC.
- That contract was the far month until November: Sep 8 to Oct 30 ("thin") traded 20-800 lots a
  day, so its 1-minute bars are often stale. Nov 2 to Nov 24 ("liquid") is 16 sessions, during
  which copper fell about 14%.
- **Long history:** `python -m app.export_history MCX:COPPER1! 1 2017-01-01 2026-12-12 copper_1m.csv`
  from `backend/` after logging in to Fyers in the app. Then
  `python research/mcx_copper/run_grid.py copper_1m.csv` (edit the sample dates at the top).

## Lab
- `culab.py`: loader, session features (VWAP, 30-bar ATR, 60-bar volume average), simulator.
  Signal on bar close, entry next bar open, stop beats target in the same bar, flat at session end.
- Cost 0.03% of price per round trip (CTT 0.01% sell side, exchange, stamp, GST, brokerage,
  one tick slippage each side); stress run at 0.05%. One lot = 2,500 kg, ~Rs 29 lakh at Rs 1,160.
- `rules.py`: opening-range breakout at 09:00 / 13:30 (London) / 18:30 / 19:00 (US),
  window momentum (morning direction held to the close), VWAP pullback, volume-spike breakout
  (follow and fade), VWAP z-score reversion.

## First look (smoke test only: 16 liquid sessions prove nothing)
| rule | thin avg/trade | liquid avg/trade | liquid trades |
|---|---|---|---|
| Momentum: 09:00-19:00 direction, hold 19:00 to close | +0.03% | +0.51% (13 of 16 right) | 16 |
| same, 1% stop | +0.03% | +0.45% | 16 |
| Always short at 19:00 (baseline for the falling month) | | -0.08% | 16 |
| ORB 09:00 30m, no stop | -0.24% | +0.48% | 16 |
| ORB 18:30/19:00 15m | -0.03 to -0.08% | -0.33 to -0.49% | 16 |
| Volume spike follow / fade (1.5 ATR stop) | -0.03% / -0.02% | -0.03% / -0.02% | 48 |
| VWAP reversion z 2-3 | -0.02 to -0.03% | -0.02 to -0.05% | 48 |
| VWAP pullback | -0.03% | -0.06 to +0.04% | 15-39 |

- Stops of 1.5 x 1-minute ATR are inside the noise and lose on almost every trade; percentage
  stops (0.5-1%) or wider ATR multiples are the sensible range for intraday copper.
- Only the window-momentum rule beat its own short-only baseline. It is the first candidate to
  test on years of data, with an in-sample / held-out split by year.
