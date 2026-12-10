"""Generic truncation (lookahead) test for panel features (RETEST_PLAN.md, skillset tool 4).

A feature function takes a dict of wide arrays (rows = time, columns = instruments) and returns
a wide array. Its row t must be identical whether or not rows after t exist.

    from test_causal import check
    check(lambda A: my_feature(A["close"], A["open"]), {"close": C, "open": O}, n=25)

Run for every new feature before it is used in a backtest.
"""

import numpy as np


def check(fn, arrays: dict, n: int = 25, min_t: int = 300, seed: int = 0, atol: float = 1e-9) -> int:
    full = np.asarray(fn(arrays), dtype="float64")
    T = full.shape[0]
    rng = np.random.default_rng(seed)
    fails = 0
    for t in rng.integers(min_t, T, size=n):
        trunc = np.asarray(fn({k: v[: t + 1] for k, v in arrays.items()}), dtype="float64")
        a, b = full[t], trunc[t]
        same = (np.isnan(a) & np.isnan(b)) | (np.abs(a - b) <= atol * np.maximum(1, np.abs(a)))
        if not same.all():
            fails += 1
            bad = np.flatnonzero(~same)[:3]
            print(f"FAIL at t={t}: cols {bad.tolist()} full={a[bad]} truncated={b[bad]}")
    print(f"{n - fails}/{n} truncation checks pass")
    return fails
