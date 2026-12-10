# Pitfalls checklist: read before writing new pipeline code

Each item cost us a wrong number at least once.

## Validity
1. **Universe membership lookahead.** Never define a universe by a property known only later: "ever had futures", "is in today's index", "still listed". Decide membership per day with data up to d−1. 002's `benchmarks()` broke this rule (+3–6% CAGR). Use `common/benchmarks.py`.
2. **Straw-man baselines.** A random baseline must match the strategy's turnover (swap counts per review), exposure and overlay. If it doesn't, costs alone separate them.
3. **Spent test beds.** Check `HOLDOUTS.md` before any run on a holdout. Every look is recorded there, and in `TRIALS.csv` through `report_card.card()`.
4. **One bed is not enough.** F&O-only wins failed on mid-caps (R2), and NSE momentum failed in the US. Adopt a change only after ≥ 2 independent beds.
5. **In-sample halves can still lie** (008). Gate on both halves, then still treat the out-of-sample result as the judge.
6. **Today's constituents** (Yahoo lists) are survivors. Only *comparisons* between variants and against random picks are valid there, not absolute returns.
7. **Bad prints and roll gaps.** Yahoo continuous futures (`GC=F` etc.) jump at rolls, so use ETFs or back-adjusted series. Clean single-day spikes that reverse.
8. **Open prices outside auction markets.** FX and crypto "opens" are just the previous close. Overnight/intraday splits are meaningless there. Check `open == previous close` frequency before any open-based feature.

## Code
9. **pandas 3 copy-on-write:** `df.values[...] = x` raises "read-only". Build masks as numpy arrays.
10. **Rounded outputs in asserts:** `clean()` rounds to 4 decimals, so compare with a tolerance of 1e-3, not 1e-6.
11. **groupby key shapes:** grouping by a one-element list yields tuple keys. Normalise both sides before `dict.get`.
12. **Overriding panel state:** `u2.use(P)` copies P into `book._P`. Later edits to `P` don't reach the simulator. Edit `strat.book.panel()` (the dict the simulator reads), or pass arguments.
13. **JSON keys:** tuple keys from groupby can't be serialised. Format them as strings.
14. **Truncation test every new feature** (`common/test_causal.py`), and re-run 002/001 structure tests for any swing code.
