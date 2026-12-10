# Strategy NNN: <name>

Status: **spec, written before any test** (<date>).

## Hypothesis and source
- **Mechanism:** why it should work (paper or our own measurement, with a reference).
- **H:** one sentence that can be false.

## Falsifiers
1. …
2. …

## Beds (check `HOLDOUTS.md` first)
- **Development:** … (any number of runs)
- **Judge:** … (run once, logged in `HOLDOUTS.md` and `TRIALS.csv`)

## Rules
- Universe (point-in-time, `common/pitfalls.md` #1), signal timing, execution, costs, cash.

## Selection rule (mechanical, fixed now)
- …

## Report
- `common/report_card.py`: random picks with matched swaps, costs ×2, delay, universe halves, rolling windows, bootstrap, project-wide deflated Sharpe.

## Pass bar
- …

## Amendments
- (dated, each written before the run it affects)
