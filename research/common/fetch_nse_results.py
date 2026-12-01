"""Download NSE quarterly financial results (open, no login) into research/data/nse_results.duckdb.

    research/.venv/bin/python research/common/fetch_nse_results.py list      # step 1: filing lists
    research/.venv/bin/python research/common/fetch_nse_results.py xbrl      # step 2: numbers from XBRL
    research/.venv/bin/python research/common/fetch_nse_results.py status
    options: --symbols=INFY,TCS  --workers=3

Sources (both free, same cookie session as fetch_nse_ref.py):
- /api/corporates-financial-results: quarterly results 2005 -> Dec 2024. XBRL from
  about 2012 (banks from 2018); older rows are HTML only and are skipped.
- /api/integrated-filing-results (type "Integrated Filing- Financials"): from the
  Mar 2025 quarter, after SEBI's switch to integrated filings.

Tables:
- filings: one row per (symbol, period_end, basis) as listed by NSE, with the
  broadcast timestamp (when the market learned the numbers: the point-in-time
  key; use the next session after it) and the XBRL url.
- facts: every numeric fact in the filing's current-quarter context
  (startDate..endDate = that quarter, no segment). Long format: url, tag, value.
  Rupee values are in rupees (the XBRL stores units, not crores).
- xbrl_done(url, status, n_facts): resume log. Network errors aren't recorded,
  so a re-run retries them.

Per period, only one basis is downloaded: Consolidated if NSE lists it, else
Standalone. Growth must be computed within one basis (column `basis`).
Universe: every symbol that ever had stock futures (fo_fut), plus the new names
of renamed ones. Delisted companies may be missing from NSE's lists
(survivorship: flag it in any study).
"""

import io
import sys
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
import requests

DATA = Path(__file__).resolve().parents[1] / "data"
DB = DATA / "nse_results.duckdb"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "application/json, text/plain, */*",
     "Accept-Language": "en-US,en;q=0.9",
     "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-financial-results"}
SLEEP = 0.4
WORKERS = 3
INDEX_NAMES = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50", "NIFTYFPI", "NIFTYIT", "NIFTYINFRA",
               "NIFTYCPSE", "NIFTYPSE", "CNXIT", "CNXINFRA", "CNXPSE", "MINIFTY", "NFTYMCAP50", "BANKEX"}
_local = threading.local()


def session() -> requests.Session:
    s = getattr(_local, "s", None)
    if s is None or time.time() - _local.t > 600:  # refresh cookies every 10 minutes
        s = requests.Session()
        s.headers.update(H)
        s.get("https://www.nseindia.com/", timeout=30)
        _local.s, _local.t = s, time.time()
    return s


def get_json(url: str, params: dict):
    for attempt in range(4):
        time.sleep(SLEEP)
        try:
            r = session().get(url, params=params, timeout=90)
            if r.ok and r.text.lstrip()[:1] in "[{":
                return r.json()
        except requests.RequestException:
            pass
        _local.s = None  # new cookies
        time.sleep(3 * (attempt + 1))
    return None


def universe() -> list[str]:
    con = duckdb.connect(str(DATA / "nse_bhav.duckdb"), read_only=True)
    syms = {s for (s,) in con.execute("SELECT DISTINCT symbol FROM fo_fut WHERE instrument LIKE 'FUTSTK%' "
                                      "OR instrument = 'STF'").fetchall()}
    if not syms:  # instrument codes differ between formats: fall back to everything but indices
        syms = {s for (s,) in con.execute("SELECT DISTINCT symbol FROM fo_fut").fetchall()}
    con.close()
    ref = duckdb.connect(str(DATA / "nse_ref.duckdb"), read_only=True)
    ch = ref.execute("SELECT old_symbol, new_symbol FROM symbol_changes").fetchall()
    ref.close()
    new = {n for o, n in ch if o in syms}
    return sorted((syms | new) - INDEX_NAMES)


# --- step 1: filing lists ----------------------------------------------------------------------------

def _dt(s, fmt):
    return pd.to_datetime(s, format=fmt, errors="coerce")


def list_symbol(sym: str) -> pd.DataFrame | None:
    old = get_json("https://www.nseindia.com/api/corporates-financial-results",
                   {"index": "equities", "symbol": sym, "period": "Quarterly"})
    new = get_json("https://www.nseindia.com/api/integrated-filing-results",
                   {"index": "equities", "symbol": sym, "type": "Integrated Filing- Financials"})
    if old is None or new is None:
        return None
    frames = []
    if old:
        o = pd.DataFrame(old)
        frames.append(pd.DataFrame({
            "symbol": sym, "source": "old", "period_end": _dt(o["toDate"], "%d-%b-%Y"),
            "period_start": _dt(o["fromDate"], "%d-%b-%Y"),
            "basis": o["consolidated"].map({"Consolidated": "C", "Non-Consolidated": "S"}),
            "broadcast": _dt(o["broadCastDate"], "%d-%b-%Y %H:%M:%S"), "audited": o["audited"],
            "bank": o.get("bank"), "xbrl": o["xbrl"].where(~o["xbrl"].fillna("-").str.endswith("-")),
            "seq": o["seqNumber"].astype(str)}))
    rows = new.get("data", []) if isinstance(new, dict) else new
    if rows:
        n = pd.DataFrame(rows)
        frames.append(pd.DataFrame({
            "symbol": sym, "source": "integrated", "period_end": _dt(n["qe_Date"].str.title(), "%d-%b-%Y"),
            "period_start": pd.NaT, "basis": n["consolidated"].map({"Consolidated": "C", "Standalone": "S"}),
            "broadcast": _dt(n["broadcast_Date"], "%d-%b-%Y %H:%M:%S"), "audited": n["audited"],
            "bank": None, "xbrl": n["xbrl"].where(n["xbrl"].fillna("").str.endswith(".xml")),
            "seq": n["seq_Id"].astype(str)}))
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def step_list(symbols: list[str], workers: int):
    con = duckdb.connect(str(DB))
    con.execute("""CREATE TABLE IF NOT EXISTS filings (symbol VARCHAR, source VARCHAR, period_end DATE,
                   period_start DATE, basis VARCHAR, broadcast TIMESTAMP, audited VARCHAR, bank VARCHAR,
                   xbrl VARCHAR, seq VARCHAR)""")
    con.execute("CREATE TABLE IF NOT EXISTS listed (symbol VARCHAR, n INTEGER, listed_at TIMESTAMP)")
    done = {s for (s,) in con.execute("SELECT symbol FROM listed").fetchall()}
    todo = [s for s in symbols if s not in done]
    print(f"{len(todo)} symbols to list ({len(done)} done) with {workers} workers", flush=True)
    lock = threading.Lock()
    k = 0

    def one(sym):
        nonlocal k
        df = list_symbol(sym)
        with lock:
            k += 1
            if df is None:
                print(f"  {sym}: failed, retry later", flush=True)
                return
            if len(df):
                con.register("df", df)
                con.execute("DELETE FROM filings WHERE symbol = ?", [sym])
                con.execute("INSERT INTO filings SELECT * FROM df")
                con.unregister("df")
            con.execute("INSERT INTO listed VALUES (?, ?, now())", [sym, len(df)])
            if k % 25 == 0:
                print(f"  {k}/{len(todo)} listed", flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    con.close()


# --- step 2: XBRL numbers ---------------------------------------------------------------------------

def parse_xbrl(content: bytes, period_end: date) -> list[tuple[str, float]]:
    """Numeric facts in the context covering exactly the quarter ending period_end (no segment)."""
    root = ET.parse(io.BytesIO(content)).getroot()
    ctx_ok = set()
    for c in root.iter():
        if not c.tag.endswith("}context"):
            continue
        if any(e.tag.endswith("}segment") or e.tag.endswith("}scenario") for e in c.iter()):
            continue
        sd = next((e.text for e in c.iter() if e.tag.endswith("}startDate")), None)
        ed = next((e.text for e in c.iter() if e.tag.endswith("}endDate")), None)
        if not sd or not ed:
            continue
        sd, ed = date.fromisoformat(sd.strip()[:10]), date.fromisoformat(ed.strip()[:10])
        if ed == period_end and 80 <= (ed - sd).days <= 95:
            ctx_ok.add(c.get("id"))
    if not ctx_ok:
        # Some 2018-2021 filings use NSE's template context "OneD" (current quarter, duration)
        # without declaring it. Accept it unless the filing's own period-end field disagrees.
        pe_fact = next((e.text for e in root.iter() if e.get("contextRef") == "OneD"
                        and e.tag.endswith("}DateOfEndOfReportingPeriod") and e.text), None)
        if pe_fact is None or date.fromisoformat(pe_fact.strip()[:10]) == period_end:
            ctx_ok.add("OneD")
    out = {}
    for e in root.iter():
        cref = e.get("contextRef")
        if cref not in ctx_ok or e.text is None:
            continue
        try:
            v = float(e.text.strip())
        except ValueError:
            continue
        tag = e.tag.split("}")[-1]
        out.setdefault(tag, v)
    return list(out.items())


def step_xbrl(symbols: list[str] | None, workers: int):
    con = duckdb.connect(str(DB))
    con.execute("CREATE TABLE IF NOT EXISTS facts (url VARCHAR, tag VARCHAR, value DOUBLE)")
    con.execute("CREATE TABLE IF NOT EXISTS xbrl_done (url VARCHAR, status VARCHAR, n_facts INTEGER)")
    # one basis per (symbol, period): consolidated if listed, else standalone; the ORIGINAL filing
    # (earliest broadcast) wins, since that is what the market saw on the day (point-in-time)
    q = """
        WITH f AS (
          SELECT *, row_number() OVER (PARTITION BY symbol, period_end
                                       ORDER BY (basis = 'C') DESC, broadcast ASC NULLS LAST) AS rk
          FROM filings WHERE xbrl IS NOT NULL AND period_end IS NOT NULL)
        SELECT symbol, period_end, xbrl FROM f WHERE rk = 1
          AND xbrl NOT IN (SELECT url FROM xbrl_done)"""
    todo = con.execute(q).fetchall()
    if symbols:
        todo = [t for t in todo if t[0] in set(symbols)]
    print(f"{len(todo)} XBRL files to fetch with {workers} workers", flush=True)
    lock = threading.Lock()
    k = 0
    t0 = time.time()

    def one(item):
        nonlocal k
        sym, pe, url = item
        content = None
        for attempt in range(3):
            time.sleep(SLEEP)
            try:
                r = session().get(url, timeout=120)
                if r.status_code == 404:
                    content = b""
                    break
                if r.ok and r.content.lstrip()[:5] in (b"<?xml", b"<xbrl") or (r.ok and b"<xbrli:xbrl" in r.content[:2000]):
                    content = r.content
                    break
            except requests.RequestException:
                pass
            _local.s = None
            time.sleep(3 * (attempt + 1))
        if content is None:
            return  # retry next run
        status, facts = "ok", []
        if not content:
            status = "404"
        else:
            try:
                facts = parse_xbrl(content, pe if isinstance(pe, date) else pe.date())
                if not facts:
                    status = "no-quarter-context"
            except ET.ParseError:
                status = "parse-error"
        with lock:
            k += 1
            if facts:
                con.executemany("INSERT INTO facts VALUES (?, ?, ?)", [(url, t, v) for t, v in facts])
            con.execute("INSERT INTO xbrl_done VALUES (?, ?, ?)", [url, status, len(facts)])
            if k % 100 == 0:
                rate = k / (time.time() - t0)
                print(f"  {k}/{len(todo)} files, {rate:.1f}/s, ~{(len(todo) - k) / rate / 60:.0f} min left", flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    con.close()


def status():
    con = duckdb.connect(str(DB), read_only=True)
    print(con.sql("SELECT count(DISTINCT symbol) symbols, count(*) filings, count(xbrl) with_xbrl, "
                  "min(period_end), max(period_end) FROM filings"))
    print(con.sql("SELECT source, basis, count(*) n, min(period_end) first, max(period_end) last FROM filings "
                  "WHERE xbrl IS NOT NULL GROUP BY ALL ORDER BY ALL"))
    if "xbrl_done" in {t for (t,) in con.execute("SHOW TABLES").fetchall()}:
        print(con.sql("SELECT status, count(*), sum(n_facts) FROM xbrl_done GROUP BY ALL"))
    print(con.sql("SELECT symbol, n FROM listed WHERE n = 0 ORDER BY symbol").fetchall()[:80])


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opts = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
    workers = int(opts.get("workers", WORKERS))
    syms = opts["symbols"].split(",") if "symbols" in opts else None
    cmd = args[0] if args else "status"
    if cmd == "list":
        step_list(syms or universe(), workers)
    elif cmd == "xbrl":
        step_xbrl(syms, workers)
    status()
