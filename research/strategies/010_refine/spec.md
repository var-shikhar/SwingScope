# Strategy 010: refining tug_radj on a fresh test bed

Status: **spec, written before any test** (11 Dec 2026). Base: 009's `tug_radj`, unchanged:
- score = rank(intraday 1-year return) − rank(overnight 1-year return) + rank(radj);
- top 10, 2N buffer, weekly review at the next open;
- NIFTY > SMA200 × 15% vol target;
- 4% on idle cash; cash costs 0.15% per side.

## The new holdout: "U2", stock-days never used by 001–009
- **Tradeable on day d in U2:** the stock is **not** F&O-eligible on d, and its 20-day median traded value up to d−1 is ≥ ₹10 crore.
  - This is decided day by day. A mid-cap that later joins F&O counts in U2 only *before* it joins, which avoids the membership lookahead found in 007.
- **Data:** adjusted NSE bhavcopy (`adjust.adjusted_panel`), delisted names included, 2005 → latest. Trades spanning a flagged corporate-action day are skipped, as before (flagged names aren't traded that day).
- **Why it's fresh:** every earlier test (001–009) used only F&O-eligible stock-days. U2's cells are disjoint from all of them. The calendar is shared, so market-wide shocks are not independent. That's disclosed.

## Step 1: replication (run once, before any refinement)
- `tug_radj` on U2, exactly as frozen, 2010 → latest, plus the eras 2010–12, 2013–18 and 2019–26.
- **Compared with:**
  - 007's `radj`-only score on U2;
  - random selection (same overlay and swap counts, 50 seeds);
  - equal-weight buy & hold of the U2 names tradeable on day 1;
  - NIFTY.
- **Cost stress:** 0.25% per side, because mid-caps are less liquid.
- **Replication passes if, over 2010–26:**
  - p < 0.05 vs random selection;
  - Sharpe > NIFTY's;
  - max drawdown shallower than NIFTY's.

## Step 2: refinements (developed on the F&O universe, judged on U2)
Each refinement is developed on the F&O universe (where 009 was built), with its rule fixed beforehand. It is then run **once** on U2. It's adopted only if it improves the U2 Sharpe **and** doesn't worsen the U2 max drawdown by more than 2 points.

Candidates, in order:
1. **Hedge instead of cash:** when the trend switch is off, keep the book and short NIFTY futures for its beta.
2. **Sector cap:** at most 3 names per sector.
3. **Vol target 20%.**

Each gets its own amendment, written before its run. Every run is logged in `out/trials.csv`.

## Results log and amendments
- **Step 1 replication (run once, `out/replication_u2.json`).** On U2, 2010–26:
  - tug_radj: 11.4% CAGR, −37.6% max DD, Sharpe 0.84; p vs random 0.04 (CAGR) and 0.02 (Sharpe). NIFTY: 10.0%, −38.4%, 0.67. **PASS by the rule.**
  - **But radj-only did better:** 15.7%, −37.2%, Sharpe 1.09, and better in every era. The tug add-on did not replicate on non-F&O mid-caps.
  - Because of that, every refinement below is reported for **both** scores. Adoption is still judged on tug_radj, as specified.
- **Amendment 1, refinement R1 "hedge", fixed before running.**
  - When NIFTY ≤ its SMA200 at a review, the book is **not** sold. Exposure follows the vol target only, and the book is hedged with a short NIFTY future of notional = −1.0 × the book's value. β = 1, fixed, not estimated.
  - The hedge is reset at each review's execution, costs 0.065% per side on the change in notional, and earns −notional × the NIFTY daily return (basis and roll ignored).
  - When NIFTY > SMA200: no hedge, exactly as the base.
  - Developed and sanity-checked on the F&O universe, then run **once** on U2.
  - Adopted if the U2 Sharpe improves and the U2 max drawdown is not worse by more than 2 points.
- **R1 result: REJECTED at development, U2 not used.** On F&O, 2010–26, the hedge lowered tug_radj's Sharpe from 0.94 to 0.79 and deepened max DD from −26.3% to −36.7%. It lost in 2013–18 and 2019–26, and radj was worse too. The mechanism is the Daniel & Moskowitz momentum crash: in bear-market rebounds the short-index leg loses more than the winners gain.
- **Amendment 2, refinement R2 "sector cap", fixed before running.**
  - Sectors come from NSE's current index lists (`data/sectors/`: NIFTY 500, Total Market and Microcap 250), using the broad "Industry" field. Symbols not listed get *unknown* and are not capped.
  - **The cap: at most 3 names per industry, applied when adding names.** Names already held are not force-sold.
  - Limits: membership is current, so sectors are applied backwards in time (industries rarely change), and coverage of delisted names is partial.
  - Developed on F&O; run once on U2 only if it doesn't hurt on F&O. Same adoption rule as R1.
- **R2 result: REJECTED on U2** (`out/r2_sector_cap_u2.json`).
  - F&O development looked good: tug_radj Sharpe 0.94 → 1.06, max DD −26.3% → −22.1%.
  - U2: Sharpe 0.84 → 0.80, max DD −37.6% → −38.2%. radj: 1.09 → 1.08.
  - Only 609 of 1,126 U2 names have a sector, so the U2 test is weaker.
  - **Not adopted as a return improvement.** A sector cap may still be used live purely as concentration risk control.
- **Pattern after R1 and R2:** gains found on F&O large caps don't transfer to non-F&O mid-caps. Only momentum plus the trend/vol overlay has held in every test bed.
