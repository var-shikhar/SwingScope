# Holdout ledger: every test bed and every look at it

Rule: before running anything on a bed marked *limited* or *spent*, add a line here first. "Clean for new information" means a bed can still judge a **new data source** (for example delivery %), but not another re-mix of price features already looked at on it.

| Bed | What it is | Looks so far | Status |
|---|---|---|---|
| F&O 2005–18 | F&O-eligible stock-days, in-sample | development, any number | open for development |
| F&O 2019 → 1 Dec 2026 | out-of-sample period | 002 D/H, 003, 006, 007, 008 (one each), 009 dev walk-forward, 010 R1/R2 development | **spent** for price features; clean for new information |
| F&O lockbox | 156 symbols, md5 % 10 < 3, 2010–26 | 009 tug_radj (once) | **spent** for price features; clean for new information |
| U2 | non-F&O liquid stock-days (≥ ₹10 cr), 2010–26 | 010 replication (tug_radj, radj), R2 sector cap, attribution (descriptive) | **limited:** clean for new information only |
| US large caps (108 Yahoo tickers) | 2008–26, today's survivors | 010 US replication (4 variants) | **spent** for those variants |
| Other markets and asset classes (Yahoo) | see strategy 012 | none yet | **open:** each universe is used once by 012 |
| Forward weeks after 1 Dec 2026 | live/paper | none | **clean:** the only fully clean evidence |
