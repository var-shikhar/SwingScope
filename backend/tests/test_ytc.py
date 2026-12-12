import numpy as np
import pytest

from app.analysis import ytc
from app.backtest import engine
from tests.test_backtest import bars, no_costs, symbol, window
from tests.test_chart_patterns import frame, path


def fired(closes, side="long", **p):
    r = ytc.analyse(frame(closes), p)[side]
    return {k: np.flatnonzero(v).tolist() for k, v in r.items()}


def test_test_of_support_fires_on_the_retest():
    # Low near 90, rally, back down to just above it, rally away.
    hits = fired(path((90, 10), (100, 10), (90.2, 10), (100, 10)))
    assert hits["tst"] and min(hits["tst"]) >= 30
    assert not hits["bof"] and not hits["pb"] and not hits["bpb"]


def test_breakout_failure_needs_a_trade_below_support():
    # Same shape, but the second low trades through the first one and fails.
    hits = fired(path((90, 10), (100, 10), (89.6, 10), (100, 10)))
    assert hits["bof"] and min(hits["bof"]) >= 30
    assert not hits["tst"]  # a level that traded through is a failure, not a test


def test_breakout_pullback_only_after_moving_away_and_holding():
    held = fired(path((100, 10), (95, 5), (106, 8), (100.3, 5), (110, 8), start=90))
    assert held["bpb"] and min(held["bpb"]) >= 28  # on the pullback, not the breakout itself
    lost = fired(path((100, 10), (95, 5), (106, 8), (97, 5), (110, 8), start=90))
    assert not lost["bpb"]  # pulled back through the level: no BPB


def test_pullback_needs_an_uptrend():
    up = path((110, 10), (105, 5), (115, 10), (110, 5), (120, 10), (115, 5), (125, 10), (120, 5), (130, 10))
    assert fired(up)["pb"]
    assert not fired(up, side="short")["pb"]
    down = path((90, 10), (95, 5), (85, 10), (90, 5), (80, 10), (85, 5), (75, 10), (80, 5), (70, 10))
    assert not fired(down)["pb"]
    assert fired(down, side="short")["pb"]


def test_short_side_is_the_mirror_of_long():
    rng = np.random.default_rng(3)
    df = frame(np.maximum(100 + rng.normal(0, 1.5, 600).cumsum(), 5))
    flip = df.copy()
    flip["open"], flip["close"] = 400 - df["open"], 400 - df["close"]
    flip["high"], flip["low"] = 400 - df["low"], 400 - df["high"]
    a, b = ytc.analyse(df, {}), ytc.analyse(flip, {})
    for s in ytc.SETUPS:
        assert (a["long"][s] == b["short"][s]).all(), s
    assert (a["trend"] == -b["trend"]).all()


def test_no_lookahead():
    rng = np.random.default_rng(11)
    df = frame(np.maximum(100 + rng.normal(0, 1.5, 700).cumsum(), 5))
    full = ytc.analyse(df, {})
    for i in range(100, len(df), 29):
        cut = ytc.analyse(df.iloc[: i + 1].copy(), {})
        for side in ("long", "short"):
            for s in ytc.SETUPS:
                assert cut[side][s][i] == full[side][s][i], (side, s, i)


def test_trend_filter_param():
    closes = path((90, 10), (100, 10), (90.2, 10), (100, 10))
    assert fired(closes, trend="any")["tst"]
    assert not fired(closes, trend="with")["tst"]  # no confirmed uptrend yet


def test_swing_stop_sits_under_the_recent_low():
    # Entry signal on bar 3, fill at bar 4's open (104); lows of bars 1-3: 99, 97, 101.
    df = bars([(100, 101, 99, 100), (100, 101, 99, 100), (99, 100, 97, 98), (99, 104, 101, 103),
               (104, 106, 103, 105), (105, 106, 96, 97)])
    rules = no_costs(stop_type="swing", stop_value=3, target_type="r", target_value=2)
    (t,) = engine.run({"A": symbol(df, entry_at=[3])}, rules, *window(df))["trades"]
    assert t.entry_price == 104
    assert t.reason == "stop" and t.exit_price == 97 and t.r == pytest.approx(-1)
