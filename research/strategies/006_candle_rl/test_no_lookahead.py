"""Truncation test for strategy 006's candle codes and named patterns: the value
at bar t must be identical whether or not bars after t exist. (mom_pct, ATR and
trail_sl come from strategy 002's features, truncation-tested there.)

    research/.venv/bin/python research/strategies/006_candle_rl/test_no_lookahead.py
"""

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "strategies" / "002_trap_pullback_wholesale"))
import candles  # noqa: E402
import features  # noqa: E402

fe = features.build("D")
rng = np.random.default_rng(6)
syms = rng.choice(sorted(fe), size=40, replace=False)
checks = fails = 0
for s in syms:
    f = fe[s]
    full_c, full_p = candles.encode(f), candles.named_patterns(f)
    for T in rng.integers(80, len(f), size=8):
        g = f.iloc[: T + 1]
        tc, tp = candles.encode(g), candles.named_patterns(g)
        for k in full_c:
            checks += 1
            if full_c[k][T] != tc[k][T]:
                fails += 1
                print("FAIL code", s, T, k, full_c[k][T], tc[k][T])
        for k in full_p:
            checks += 1
            if full_p[k][T] != tp[k][T]:
                fails += 1
                print("FAIL pattern", s, T, k)
print(f"{checks - fails}/{checks} truncation checks pass")
sys.exit(1 if fails else 0)
