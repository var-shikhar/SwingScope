"""Daily paper-trading job for strategy 002 daily (EXECUTION.md P1). Run after ~18:30 IST.

    research/.venv/bin/python research/scan/daily_job.py            # full: update data, scan, ledger, post
    research/.venv/bin/python research/scan/daily_job.py --no-fetch # reuse local data (testing)
    research/.venv/bin/python research/scan/daily_job.py --dry-run  # don't post to the app

Same data and engine as the backtest (no Yahoo): NSE bhavcopy -> adjust.py ->
002 features -> backtest.run. The paper ledger is simply backtest.run() from
PAPER_START to the latest bar, so it can't drift from the tested rules; open
trades show as 'end-of-data' and are marked at the last close.

Writes research/scan/out/:
  ledger.csv            every paper trade since PAPER_START (closed and open)
  state.json            what was already posted (setups, fills, exits), for diffs
  daily_<date>.md       the day's report: new orders for tomorrow, fills, exits, ledger stats
Posts to the app (POST /api/signals, source="scanner") when research/scan/.env has
APP_URL and API_KEY (git-ignored):
  new setup  -> direction "long", price = limit L1, payload with L2 / stop / target / expiry
  fill       -> direction "long", reason "filled"
  exit       -> direction "exit"
"""

import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
S002 = RESEARCH / "strategies" / "002_trap_pullback_wholesale"
sys.path.insert(0, str(S002))
sys.path.insert(0, str(RESEARCH / "common"))
import backtest  # noqa: E402
import features  # noqa: E402

PAPER_START = "2026-12-01"  # first session of paper trading (fixed; never move it)
OUT = HERE / "out"
PY = sys.executable
DRY = "--dry-run" in sys.argv


def run(cmd: list[str]):
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=RESEARCH.parent)


def update_data():
    import duckdb  # noqa: PLC0415

    con = duckdb.connect(str(RESEARCH / "data" / "nse_bhav.duckdb"), read_only=True)
    last = con.execute("SELECT max(date) FROM cm_bhav").fetchone()[0]
    con.close()
    start, end = last + timedelta(days=1), date.today()
    if start <= end:
        run([PY, "research/common/fetch_nse_bhav.py", str(start), str(end), "--workers=3"])
    run([PY, "research/common/fetch_nse_ref.py"])
    run([PY, "research/common/adjust.py"])
    features.build("D", refresh=True)


def pending_orders(arrs: dict, p, asof) -> pd.DataFrame:
    """Setups whose limit order is still working at the last bar (entry window open, not filled).
    Only stocks that traded on the latest session (delisted names end earlier)."""
    rows = []
    for sym, a in arrs.items():
        n = len(a["ts"])
        if a["ts"][-1].date() != asof:
            continue
        m = backtest.setup_mask(a, p)
        for t in range(max(0, n - p.entry_window), n):
            if not m[t]:
                continue
            L1, stop, sh = a["mid"][t], a["pl"][t] - p.stop_buf * a["atr"][t], a["sh"][t]
            if not (stop < L1 < sh) or (L1 - stop) / L1 > p.max_risk or (L1 - stop) < p.min_risk_atr * a["atr"][t]:
                continue
            tr, why = backtest.run_trade(a, t, p)
            if tr is None and why == "not filled":
                L2 = a["mid"][t] - 2 * a["u"][t]
                rows.append(dict(symbol=sym, setup_date=str(a["ts"][t].date()), limit_L1=round(L1, 2),
                                 limit_L2=round(L2, 2) if L2 > stop else None, stop=round(stop, 2),
                                 target_SH=round(sh, 2), risk_pct=round((L1 - stop) / L1 * 100, 2),
                                 bars_left=t + p.entry_window - (n - 1), last_close=round(a["close"][-1], 2)))
    return pd.DataFrame(rows)


def post(sig: dict, cfg: dict) -> bool:
    import requests  # noqa: PLC0415

    if DRY or not cfg.get("APP_URL") or not cfg.get("API_KEY"):
        return False
    r = requests.post(cfg["APP_URL"].rstrip("/") + "/api/signals", json=sig, timeout=30,
                      headers={"Authorization": f"Bearer {cfg['API_KEY']}"})
    r.raise_for_status()
    return True


def load_cfg() -> dict:
    f = HERE / ".env"
    if not f.exists():
        return {}
    return dict(line.split("=", 1) for line in f.read_text().split() if "=" in line)


def main():
    OUT.mkdir(exist_ok=True)
    if "--no-fetch" not in sys.argv:
        update_data()
    p = backtest.load_chosen("D")
    arrs = backtest.get_arrays("D")
    asof = max(a["ts"][-1] for a in arrs.values()).date()

    ledger = backtest.run("D", p, PAPER_START, str(asof))
    if len(ledger):
        ledger["status"] = np.where(ledger["reason"] == "end-of-data", "open", "closed")
        last_close = {s: a["close"][-1] for s, a in arrs.items()}
        ledger["last_close"] = ledger["symbol"].map(last_close)
    ledger.to_csv(OUT / "ledger.csv", index=False)
    orders = pending_orders(arrs, p, asof)

    state_f = OUT / "state.json"
    state = json.loads(state_f.read_text()) if state_f.exists() else {"orders": [], "fills": [], "exits": []}
    cfg = load_cfg()
    posted = {"orders": [], "fills": [], "exits": []}

    for o in orders.itertuples():
        key = f"{o.symbol}|{o.setup_date}"
        if key in state["orders"]:
            continue
        ok = post(dict(symbol=o.symbol, direction="long", source="scanner", tf="1D", price=o.limit_L1,
                       reason=f"002 trap pullback set up {o.setup_date}: limit {o.limit_L1}, stop {o.stop}, "
                              f"target {o.target_SH}, {o.bars_left} session(s) left",
                       payload=o._asdict()), cfg)
        if ok:
            state["orders"].append(key)
        posted["orders"].append((key, ok))
    for t in ledger.itertuples() if len(ledger) else []:
        key = f"{t.symbol}|{pd.Timestamp(t.entry_ts).date()}"
        if key not in state["fills"]:
            ok = post(dict(symbol=t.symbol, direction="long", source="scanner", tf="1D", price=round(t.p1, 2),
                           reason=f"002 paper fill {pd.Timestamp(t.entry_ts).date()} at {t.p1:.2f}, stop {t.stop:.2f}",
                           payload={"stop": t.stop, "entry_ts": str(t.entry_ts)}), cfg)
            if ok:
                state["fills"].append(key)
            posted["fills"].append((key, ok))
        if t.status == "closed" and key not in state["exits"]:
            ok = post(dict(symbol=t.symbol, direction="exit", source="scanner", tf="1D",
                           reason=f"002 paper exit {pd.Timestamp(t.exit_ts).date()} ({t.reason}), {t.r_cash:+.2f}R after costs",
                           payload={"r_cash": t.r_cash, "exit_ts": str(t.exit_ts), "reason": t.reason}), cfg)
            if ok:
                state["exits"].append(key)
            posted["exits"].append((key, ok))
    state_f.write_text(json.dumps(state, indent=1))

    closed = ledger[ledger["status"] == "closed"] if len(ledger) else ledger
    lines = [f"# 002 paper trading: {asof}", "",
             f"Paper start {PAPER_START}. Ledger: {len(ledger)} trades, {len(closed)} closed"
             + (f", closed avg {closed['r_cash'].mean():+.3f}R (cash), win {100 * (closed['r_cash'] > 0).mean():.0f}%"
                if len(closed) else "") + ".",
             "Backtest reference (2019-26, cash): +0.046R per trade, win 25%.", "",
             f"## Orders working for the next session ({len(orders)})",
             orders.to_markdown(index=False) if len(orders) else "None.", "",
             "## Open paper trades",
             (ledger[ledger.status == "open"][["symbol", "entry_ts", "p1", "stop", "last_close", "r_cash"]]
              .round(2).to_markdown(index=False) if len(ledger) and (ledger.status == "open").any() else "None."), "",
             "## Posted to the app today",
             ("Not posted (dry run or research/scan/.env missing). Pending events will be posted once configured: "
              + json.dumps({k: [x for x, _ in v] for k, v in posted.items() if v})) if any(posted.values()) and not any(
                 ok for v in posted.values() for _, ok in v) else
             (json.dumps({k: [x for x, ok in v if ok] for k, v in posted.items() if v}) if any(posted.values()) else "Nothing new.")]
    (OUT / f"daily_{asof}.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
