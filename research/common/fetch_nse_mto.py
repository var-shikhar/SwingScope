"""Download NSE's security-wise delivery position files (MTO_DDMMYYYY.DAT; open, no login)
into research/data/nse_mto.duckdb, for every trading day present in nse_bhav.duckdb.

    research/.venv/bin/python research/common/fetch_nse_mto.py [--workers=3]

Table mto(date, symbol, series, qty, deliv_qty): quantity traded and deliverable
quantity (gross across client level) per security per day. Only record type 20 rows.
fetched(date, status): resume log; 404s are recorded and not retried, anything else
(403/429/5xx/timeouts) is not recorded, so a re-run retries it.

The files are untrusted downloaded data: they are only parsed as CSV text.
Throttled like fetch_nse_bhav.py (10 workers once got the IP blocked; stay at 3).
"""

import io
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "nse_mto.duckdb"
BHAV = ROOT / "data" / "nse_bhav.duckdb"
BASE = "https://nsearchives.nseindia.com/archives/equities/mto"
H = {"User-Agent": "Mozilla/5.0 (research script; daily bhavcopy archive)", "Accept": "*/*"}
SLEEP = 0.35
_local = threading.local()


def parse(raw: bytes, d) -> pd.DataFrame:
    rows = []
    for line in raw.decode("latin-1").splitlines():
        p = line.split(",")
        if len(p) >= 7 and p[0].strip() == "20":
            try:
                rows.append((d, p[2].strip(), p[3].strip(), float(p[4]), float(p[5])))
            except ValueError:
                continue
    return pd.DataFrame(rows, columns=["date", "symbol", "series", "qty", "deliv_qty"])


def fetch_one(d):
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
        _local.s.headers.update(H)
    time.sleep(SLEEP)
    try:
        r = _local.s.get(f"{BASE}/MTO_{d:%d%m%Y}.DAT", timeout=60)
    except requests.RequestException as e:
        return d, None, f"err {type(e).__name__}"
    if r.status_code == 404:
        return d, None, "404"
    if r.status_code != 200 or b"Delivery" not in r.content[:200]:
        return d, None, f"http {r.status_code}"
    return d, parse(r.content, d), "ok"


def main():
    workers = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--workers=")), 3)
    b = duckdb.connect(str(BHAV), read_only=True)
    days = [x[0] for x in b.execute("SELECT DISTINCT date FROM cm_bhav WHERE date >= DATE '2005-01-01' ORDER BY date").fetchall()]
    b.close()
    con = duckdb.connect(str(DB))
    con.execute("CREATE TABLE IF NOT EXISTS mto(date DATE, symbol VARCHAR, series VARCHAR, qty DOUBLE, deliv_qty DOUBLE)")
    con.execute("CREATE TABLE IF NOT EXISTS fetched(date DATE PRIMARY KEY, status VARCHAR, rows INTEGER)")
    done = {x[0] for x in con.execute("SELECT date FROM fetched").fetchall()}
    todo = [d for d in days if d not in done]
    print(f"{len(days)} trading days, {len(todo)} to fetch, {workers} workers", flush=True)
    n_ok = n_fail = 0
    t0 = time.time()
    with ThreadPoolExecutor(workers) as ex:
        for i, (d, df, status) in enumerate(ex.map(fetch_one, todo), 1):
            if status == "ok":
                con.execute("INSERT INTO mto SELECT * FROM df")
                con.execute("INSERT INTO fetched VALUES (?, 'ok', ?)", [d, len(df)])
                n_ok += 1
            elif status == "404":
                con.execute("INSERT INTO fetched VALUES (?, '404', 0)", [d])
            else:
                n_fail += 1
                if n_fail <= 20 or n_fail % 100 == 0:
                    print(d, status, flush=True)
                if n_fail >= 200 and n_ok == 0:
                    print("too many failures with no success; stopping (blocked?)", flush=True)
                    break
            if i % 250 == 0:
                print(f"{i}/{len(todo)} ok={n_ok} fail={n_fail} {time.time() - t0:.0f}s", flush=True)
    print(f"done: ok={n_ok} fail={n_fail} in {time.time() - t0:.0f}s; rows={con.execute('SELECT count(*) FROM mto').fetchone()[0]}",
          flush=True)
    con.close()


if __name__ == "__main__":
    main()
