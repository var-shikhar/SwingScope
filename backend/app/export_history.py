"""Save a symbol's price history from Fyers to a CSV file, for research.

Log in to Fyers in the app first (the token is valid until midnight), then
from the backend folder:

    python -m app.export_history MCX:COPPER1! 1 2017-01-01 2026-12-12 copper_1m.csv

Arguments: symbol (an app symbol such as MCX:COPPER1!, or a Fyers contract
such as MCX:COPPER26DECFUT), resolution (1, 3, 5, 15, 60 minutes or D),
start date, end date, output file.

Continuous aliases (X1!) are resolved to the current contract and fetched
with Fyers' continuous flag, so the file spans past expiries. Rows are
ts (candle open, IST), open, high, low, close, volume. Fyers serves at most
99 days per intraday request, so a long range takes a while; the request rate
stays under Fyers' limits. Nothing is ordered or changed in your account.
"""

import asyncio
import csv
import sys
from datetime import date

from app.config import get_settings
from app.db import get_conn
from app.providers.base import AuthRequired
from app.providers.fyers import FyersProvider


def resolve(symbol: str) -> str:
    """Fyers symbol for an app symbol (continuous aliases map to a contract)."""
    try:
        row = get_conn().execute("SELECT actual FROM instruments WHERE symbol = ?", [symbol]).fetchone()
    except Exception:  # instruments table not loaded yet
        row = None
    if row and row[0]:
        return row[0]
    if symbol.endswith("1!"):
        raise SystemExit(
            f"{symbol} is not in the instrument list yet. Open the app once (it loads the list), "
            "or pass the current contract, e.g. MCX:COPPER26DECFUT."
        )
    return symbol


async def export(symbol: str, resolution: str, start: date, end: date, path: str) -> int:
    provider = FyersProvider(get_settings())
    if not provider.is_authenticated():
        raise SystemExit("Fyers login required: log in from the app, then run this again.")
    actual = resolve(symbol)
    print(f"Fetching {symbol} ({actual}), resolution {resolution}, {start} to {end} ...")
    try:
        candles = await provider.get_history(actual, resolution, start, end)
    except AuthRequired:
        raise SystemExit("Fyers login expired: log in from the app, then run this again.") from None
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ts", "open", "high", "low", "close", "volume"])
        for c in candles:
            w.writerow([c.ts.isoformat(sep=" "), c.open, c.high, c.low, c.close, c.volume])
    if candles:
        print(f"Saved {len(candles)} bars, {candles[0].ts} to {candles[-1].ts}, to {path}")
    else:
        print("Fyers returned no bars for that range.")
    return len(candles)


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print(__doc__)
        return 2
    symbol, resolution, start, end, path = argv
    asyncio.run(export(symbol, resolution, date.fromisoformat(start), date.fromisoformat(end), path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
