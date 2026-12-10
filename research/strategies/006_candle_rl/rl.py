"""Strategy 006: candle-state RL agents, pre-registered selection and tests (spec.md).

    research/.venv/bin/python research/strategies/006_candle_rl/rl.py grid     # train 2005-14, validate 2015-18 (24 cells)
    research/.venv/bin/python research/strategies/006_candle_rl/rl.py select   # pre-registered rule -> out/chosen.json
    research/.venv/bin/python research/strategies/006_candle_rl/rl.py final    # refit 2005-18, out-of-sample ONCE + baselines
    research/.venv/bin/python research/strategies/006_candle_rl/rl.py sens     # one-at-a-time sensitivity
    research/.venv/bin/python research/strategies/006_candle_rl/rl.py named    # classic named patterns (comparison only)

Agents (tabular, so the learned Q-table is the pattern list):
  E  one-step RL (contextual bandit): Q(s) = shrunk mean trade R under fixed exits.
  M  full MDP, batch Q-learning (fitted Q-iteration) over entry AND exit decisions.
"""

import itertools
import json
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "strategies" / "002_trap_pullback_wholesale"))
import candles  # noqa: E402
import engine  # noqa: E402

OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
C = engine.COST_SIDE
PER = {"train": ("2005-01-01", "2014-12-31"), "val": ("2015-01-01", "2018-12-31"),
       "is": ("2005-01-01", "2018-12-31"), "oos": ("2019-01-01", "2026-12-31")}
N_SEEDS = 50
THETAS = [0.0, 0.05, 0.10, 0.20]
SET_ORDER = ["S1", "S2", "S3"]


@dataclass(frozen=True)
class Cfg:
    agent: str = "E"
    sset: str = "S1"
    theta: float = 0.0
    k: float = 200.0
    min_visits: int = 50


# --- helpers ---------------------------------------------------------------------------------------------

def state_of(rows: pd.DataFrame, sset: str) -> np.ndarray:
    codes = {c: rows[c].to_numpy() for c in ("cl", "b", "r", "p", "pb", "m")}
    codes["t"] = rows["tr"].to_numpy()
    codes["ok"] = np.ones(len(rows), bool)
    return candles.state_ids(codes, sset)


def in_per(rows: pd.DataFrame, per: str, train: bool = False) -> np.ndarray:
    a, b = PER[per]
    ts = rows["entry_ts"]
    hi = pd.Timestamp(b) - (pd.Timedelta(days=35) if train else pd.Timedelta(0)) + pd.Timedelta(days=1)
    return ((ts >= pd.Timestamp(a)) & (ts < hi)).to_numpy()


def e_r(rows: pd.DataFrame, m: str = "cash") -> np.ndarray:
    return (rows["e_r_gross"] - C[m] * rows["e_unit"]).to_numpy()


# --- agent E: one-step (bandit) -------------------------------------------------------------------------

def train_E(ds, cfg: Cfg, per: str) -> dict:
    r_ = ds.rows
    w = in_per(r_, per, train=True) & ~r_["e_flag"].to_numpy() & (r_["e_reason"].to_numpy() != 4)
    s = state_of(r_[w], cfg.sset)
    r = e_r(r_[w])
    S = candles.n_states(cfg.sset)
    n = np.bincount(s, minlength=S)
    tot = np.bincount(s, weights=r, minlength=S)
    qbar = r.mean()
    q = (tot + cfg.k * qbar) / (n + cfg.k)
    return {"q_buy": q, "n": n, "raw": np.where(n > 0, tot / np.maximum(n, 1), np.nan), "qbar": qbar}


def outcomes_E(ds, idx: np.ndarray) -> pd.DataFrame:
    r_ = ds.rows.iloc[idx]
    out = pd.DataFrame({"row": idx, "exit_bar": r_["e_exit_bar"].to_numpy(),
                        "reason": r_["e_reason"].map({1: "stop", 2: "trail", 3: "time", 4: "end-of-data"}).to_numpy()})
    for m in C:
        out[f"r_{m}"] = e_r(r_, m)
    return out


# --- agent M: batch Q-learning over entry and exit --------------------------------------------------------

def _forced(A: dict) -> np.ndarray:
    K = A["alive"].shape[1]
    f = A["eod"].copy()
    f[:, K - 1] = True
    return A["alive"] & f


def train_M(ds, cfg: Cfg, per: str, iters: int = 40) -> dict:
    r_ = ds.rows
    w = in_per(r_, per, train=True) & ~r_["m_flag"].to_numpy() & ~ds.mats["eod"].any(axis=1)
    A = {k: v[w] for k, v in ds.mats.items()}
    c = C["cash"]
    alive, xs, K = A["alive"], A["xs"], A["alive"].shape[1]
    forced = _forced(A)
    choice = alive & ~forced
    sell_r = A["sell_g"] - c * A["sell_u"]
    hold_r = A["hold_g"] - c * A["hold_u"]
    X = engine.N_X
    xc = xs[choice]
    n_x = np.bincount(xc, minlength=X)
    q_sell = np.bincount(xc, weights=sell_r[choice], minlength=X) / np.maximum(n_x, 1)
    q_hold = np.zeros(X)
    nxt_alive = np.c_[alive[:, 1:], np.zeros((len(alive), 1), bool)]
    nxt_forced = np.c_[forced[:, 1:], np.zeros((len(alive), 1), bool)]
    nxt_x = np.c_[xs[:, 1:], np.full((len(alive), 1), -1)]
    nxt_sell = np.c_[sell_r[:, 1:], np.zeros((len(alive), 1))]
    for _ in range(iters):
        V = np.where(n_x >= cfg.min_visits, np.maximum(q_sell, q_hold), q_hold)
        cont = np.where(nxt_forced, nxt_sell, np.where(nxt_alive, V[np.maximum(nxt_x, 0)], 0.0))
        tgt = hold_r + np.where(A["hold_term"], 0.0, cont)
        new = np.bincount(xc, weights=tgt[choice], minlength=X) / np.maximum(n_x, 1)
        if np.max(np.abs(new - q_hold)) < 1e-7:
            q_hold = new
            break
        q_hold = new
    V = np.where(n_x >= cfg.min_visits, np.maximum(q_sell, q_hold), q_hold)
    v0 = np.where(forced[:, 0], sell_r[:, 0], np.where(alive[:, 0], V[np.maximum(xs[:, 0], 0)], 0.0))
    rw = r_[w]
    entry = (rw["m_r0"] - c * (rw["m_u0"] + rw["m_u0_term"])).to_numpy() + v0
    s = state_of(rw, cfg.sset)
    S = candles.n_states(cfg.sset)
    n = np.bincount(s, minlength=S)
    tot = np.bincount(s, weights=entry, minlength=S)
    qbar = entry.mean()
    return {"q_buy": (tot + cfg.k * qbar) / (n + cfg.k), "n": n, "raw": np.where(n > 0, tot / np.maximum(n, 1), np.nan),
            "qbar": qbar, "sell": (n_x >= cfg.min_visits) & (q_sell > q_hold), "q_sell": q_sell, "q_hold": q_hold,
            "n_x": n_x}


def outcomes_M(ds, idx: np.ndarray, pol: dict) -> pd.DataFrame:
    A = {k: v[idx] for k, v in ds.mats.items()}
    r_ = ds.rows.iloc[idx]
    alive, K = A["alive"], A["alive"].shape[1]
    forced = _forced(A)
    act = (alive & ~forced & pol["sell"][np.maximum(A["xs"], 0)]) | forced
    big = K + 1
    k_sell = np.where(act.any(1), act.argmax(1), big)
    term = A["hold_term"] & alive
    k_term = np.where(term.any(1), term.argmax(1), big)
    e = r_["e"].to_numpy()
    out = pd.DataFrame({"row": idx})
    stopped0 = ~alive[:, 0]
    by_stop = (k_term < k_sell) & ~stopped0
    rows_i = np.arange(len(idx))
    ks = np.minimum(k_sell, K - 1)
    kt = np.minimum(k_term, K - 1)
    for m in C:
        c = C[m]
        r0 = (r_["m_r0"] - c * (r_["m_u0"] + r_["m_u0_term"])).to_numpy()
        hold = A["hold_g"] - c * A["hold_u"]
        cum = np.cumsum(hold, axis=1)
        cum_before_sell = np.where(ks > 0, cum[rows_i, np.maximum(ks - 1, 0)], 0.0)
        r_sell = r0 + cum_before_sell + (A["sell_g"][rows_i, ks] - c * A["sell_u"][rows_i, ks])
        r_stop = r0 + cum[rows_i, kt]
        out[f"r_{m}"] = np.where(stopped0, r0, np.where(by_stop, r_stop, r_sell))
    at_close = forced[rows_i, ks]
    exit_bar = np.where(stopped0, e, np.where(by_stop, e + kt + 1, e + ks + np.where(at_close, 0, 1)))
    last_bar = np.array([len(ds.ts[s]) - 1 for s in r_["symbol"].astype(str)])
    out["exit_bar"] = np.minimum(exit_bar, last_bar)
    eodf = A["eod"][rows_i, ks]
    out["reason"] = np.where(stopped0 | by_stop, "stop",
                             np.where(eodf, "end-of-data", np.where(at_close, "time", "agent-sell")))
    return out


# --- policy evaluation -------------------------------------------------------------------------------------

def train(ds, cfg: Cfg, per: str) -> dict:
    return train_E(ds, cfg, per) if cfg.agent == "E" else train_M(ds, cfg, per)


def outcomes(ds, cfg: Cfg, pol: dict, idx: np.ndarray) -> pd.DataFrame:
    return outcomes_E(ds, idx) if cfg.agent == "E" else outcomes_M(ds, idx, pol)


def eval_mask(ds, cfg: Cfg, per: str) -> np.ndarray:
    r_ = ds.rows
    flag = r_["e_flag"] if cfg.agent == "E" else r_["m_flag"]
    return in_per(r_, per) & ~flag.to_numpy()


def to_trades(ds, oc: pd.DataFrame) -> pd.DataFrame:
    r_ = ds.rows.iloc[oc["row"].to_numpy()]
    tr = oc.copy()
    tr["symbol"] = r_["symbol"].astype(str).to_numpy()
    tr["bar"] = r_["bar"].to_numpy()
    tr["entry_ts"] = r_["entry_ts"].to_numpy()
    tr["exit_ts"] = ds.exit_ts(oc["row"].to_numpy(), oc["exit_bar"].to_numpy())
    tr["risk_frac"] = r_["risk_frac"].to_numpy()
    tr["bars"] = oc["exit_bar"].to_numpy() - r_["e"].to_numpy() + 1
    for m in C:
        tr[f"pnl_pct_{m}"] = tr[f"r_{m}"] * tr["risk_frac"] * 100
    for c in ("tr", "m", "year", "cl", "b", "r", "p", "pb"):
        tr[c] = r_[c].to_numpy()
    return tr


def one_per_symbol(tr: pd.DataFrame) -> pd.DataFrame:
    """Take signals in time order; a symbol can't signal again until the bar after its exit."""
    tr = tr.sort_values(["symbol", "bar"])
    keep = np.zeros(len(tr), bool)
    sym, bar, xb = tr["symbol"].to_numpy(), tr["bar"].to_numpy(), tr["exit_bar"].to_numpy()
    free, cur = -1, None
    for i in range(len(tr)):
        if sym[i] != cur:
            cur, free = sym[i], -1
        if bar[i] >= free:
            keep[i] = True
            free = xb[i] + 1
    return tr[keep].sort_values("entry_ts").reset_index(drop=True)


def policy_trades(ds, cfg: Cfg, pol: dict, per: str) -> pd.DataFrame:
    w = eval_mask(ds, cfg, per)
    s = state_of(ds.rows, cfg.sset)
    buy = w & (pol["q_buy"][s] > cfg.theta)
    idx = np.flatnonzero(buy)
    if len(idx) == 0:
        return pd.DataFrame()
    return one_per_symbol(to_trades(ds, outcomes(ds, cfg, pol, idx)))


def bt():
    import backtest  # noqa: PLC0415  (strategy 002: stats, portfolio_sim, benchmarks)

    return backtest


def tstats(tr: pd.DataFrame, m: str = "cash") -> dict:
    return bt().stats(tr, m) if len(tr) else {"n": 0}


# --- baselines ---------------------------------------------------------------------------------------------

def random_baseline(ds, cfg: Cfg, pol: dict, tr: pd.DataFrame, per: str, seed: int, context: bool) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    w = np.flatnonzero(eval_mask(ds, cfg, per))
    pool = ds.rows.iloc[w][["year", "tr", "m"]].assign(row=w)
    keys = ["year", "tr", "m"] if context else ["year"]
    tup = lambda k: k if isinstance(k, tuple) else (k,)  # noqa: E731
    need = {tup(k): v for k, v in tr.groupby(keys).size().items()}
    picks = []
    for key, cand in pool.groupby(keys):
        k = int(need.get(tup(key), 0))
        if k:
            picks.append(rng.choice(cand["row"].to_numpy(), size=k, replace=len(cand) < k))
    if not picks:
        return pd.DataFrame()
    return outcomes(ds, cfg, pol, np.concatenate(picks))


def baselines(ds, cfg: Cfg, pol: dict, tr: pd.DataFrame, per: str) -> dict:
    res = {}
    for kind, ctx in (("random_context", True), ("random_any", False)):
        d = {m: [] for m in C}
        for seed in range(N_SEEDS):
            rb = random_baseline(ds, cfg, pol, tr, per, seed, ctx)
            for m in C:
                d[m].append(rb[f"r_{m}"].mean())
        res[kind] = {m: {"avgR_mean": float(np.mean(d[m])), "p05": float(np.percentile(d[m], 5)),
                         "p95": float(np.percentile(d[m], 95)),
                         "p_value": float(np.mean(np.array(d[m]) >= tr[f"r_{m}"].mean()))} for m in C}
    return res


# --- grid / select / final ---------------------------------------------------------------------------------

def grid(ds=None) -> pd.DataFrame:
    ds = ds or engine.build()
    rows = []
    for agent, sset in itertools.product(["E", "M"], SET_ORDER):
        pol = train(ds, Cfg(agent, sset), "train")
        for th in THETAS:
            cfg = Cfg(agent, sset, th)
            tr = policy_trades(ds, cfg, pol, "val")
            row = {"agent": agent, "sset": sset, "theta": th, "states_buy": int((pol["q_buy"] > th).sum())}
            for m in C:
                row.update({f"{m}_{k}": v for k, v in tstats(tr, m).items()})
            rows.append(row)
            print(f"{agent} {sset} th={th:.2f} buy-states={row['states_buy']:5d} n={row.get('cash_n', 0):6d} "
                  f"avgR cash={row.get('cash_avgR', np.nan):+.3f} fut={row.get('fut_avgR', np.nan):+.3f} "
                  f"t_month={row.get('cash_t_month', np.nan):+.2f}", flush=True)
    g = pd.DataFrame(rows)
    g.to_csv(OUT / "grid.csv", index=False)
    return g


def select() -> Cfg:
    g = pd.read_csv(OUT / "grid.csv")
    ok = g[(g["cash_t_month"] > 0) & (g["cash_n"] >= 300)]
    if ok.empty:
        cfg, note = Cfg("E", "S1", 0.0), "no validation region (rule 4): E, S1, theta 0 for the record"
    else:
        pair = ok.groupby(["agent", "sset"])["cash_t_month"].mean()
        print("mean validation t_month by (agent, set):\n", pair.round(3).to_string())
        best = pair.max()
        top = [ix for ix, v in pair.items() if v == best]
        top.sort(key=lambda ix: (ix[0] != "E", SET_ORDER.index(ix[1])))
        agent, sset = top[0]
        sub = ok[(ok.agent == agent) & (ok.sset == sset)].sort_values(["cash_t_month", "theta"], ascending=[False, False])
        cfg, note = Cfg(agent, sset, float(sub.iloc[0]["theta"])), f"chosen from {len(ok)} qualifying cells"
    (OUT / "chosen.json").write_text(json.dumps({**asdict(cfg), "note": note}, indent=2))
    print("chosen:", asdict(cfg), "|", note)
    return cfg


def load_chosen() -> Cfg:
    d = json.loads((OUT / "chosen.json").read_text())
    d.pop("note", None)
    return Cfg(**d)


def state_persistence(ds, cfg: Cfg, a: str, b: str, min_n: int = 30) -> dict:
    pa, pb = train(ds, cfg, a), train(ds, cfg, b)
    ok = (pa["n"] >= min_n) & (pb["n"] >= min_n)
    ra, rb = pd.Series(pa["raw"][ok]), pd.Series(pb["raw"][ok])
    return {"states": int(ok.sum()), "spearman": float(ra.rank().corr(rb.rank())),
            "top_decile_next": float(rb[ra >= ra.quantile(0.9)].mean()), "bottom_decile_next": float(rb[ra <= ra.quantile(0.1)].mean())}


def pattern_table(ds, cfg: Cfg, pol: dict, oos_tr: pd.DataFrame) -> pd.DataFrame:
    S = candles.n_states(cfg.sset)
    tab = pd.DataFrame({"state": np.arange(S), "n_is": pol["n"], "q_hat": pol["q_buy"], "mean_is": pol["raw"]})
    tab["buy"] = tab["q_hat"] > cfg.theta
    if len(oos_tr):
        s = state_of(oos_tr, cfg.sset)
        g = oos_tr.assign(state=s).groupby("state")["r_cash"].agg(["size", "mean"])
        tab["n_oos_taken"] = tab["state"].map(g["size"]).fillna(0).astype(int)
        tab["avgR_oos_taken"] = tab["state"].map(g["mean"])
    tab["pattern"] = [candles.describe(int(s), cfg.sset) for s in tab["state"]]
    return tab[tab.n_is > 0].sort_values("q_hat", ascending=False)


def final():
    ds = engine.build()
    cfg = load_chosen()
    pol = train(ds, cfg, "is")
    res = {"cfg": asdict(cfg), "mech": asdict(ds.mech), "data_last_entry": str(ds.rows["entry_ts"].max().date())}
    res["persistence_train_vs_val"] = state_persistence(ds, cfg, "train", "val")
    res["persistence_is_vs_oos"] = state_persistence(ds, cfg, "is", "oos")
    oos_tr = None
    for per in ("is", "oos"):
        tr = policy_trades(ds, cfg, pol, per)
        tr.to_csv(OUT / f"trades_{per}.csv", index=False)
        r = {"benchmarks": bt().benchmarks("D", *PER[per])}
        for m in C:
            r[m] = {"trades": tstats(tr, m), "portfolio": bt().portfolio_sim(tr, m)}
        r["baselines"] = baselines(ds, cfg, pol, tr, per)
        r["by_year"] = tr.groupby(tr["entry_ts"].dt.year)["r_cash"].agg(["size", "mean"]).round(3).to_dict("index")
        r["exit_reasons"] = tr["reason"].value_counts().to_dict()
        r["context_mix"] = ({f"trend={candles.T_NAMES[a]},mom={candles.M_NAMES[b]}": int(v)
                             for (a, b), v in tr.groupby(["tr", "m"]).size().items()} if len(tr) else {})
        res[per] = r
        if per == "oos":
            oos_tr = tr
        print(per, json.dumps({m: {k: r[m]["trades"].get(k) for k in ("n", "avgR", "win%", "t_month")} for m in C},
                              default=lambda x: round(float(x), 3)), flush=True)
    tab = pattern_table(ds, cfg, pol, oos_tr)
    tab.to_csv(OUT / "patterns.csv", index=False)
    if cfg.agent == "M":
        pd.DataFrame({"x": np.arange(engine.N_X), "n": pol["n_x"], "q_sell": pol["q_sell"], "q_hold": pol["q_hold"],
                      "sell": pol["sell"]}).to_csv(OUT / "exit_policy.csv", index=False)
    (OUT / "eval.json").write_text(json.dumps(res, indent=2, default=_js))
    print(json.dumps(res, indent=1, default=_js))


def _js(x):
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return round(float(x), 4)
    return str(x)


# --- named patterns (comparison only) ----------------------------------------------------------------------

def named():
    ds = engine.build()
    cfg = Cfg("E", "S1")
    rows = []
    all_r = e_r(ds.rows)
    cell = ds.rows.assign(r=all_r)
    for bit, name in enumerate(engine.PATTERNS + ["all_candidates"]):
        has = np.ones(len(ds.rows), bool) if name == "all_candidates" else ((ds.rows["pat"].to_numpy() >> bit) & 1).astype(bool)
        for per in ("train", "val", "oos"):
            w = eval_mask(ds, cfg, per)
            idx = np.flatnonzero(w & has)
            tr = one_per_symbol(to_trades(ds, outcomes_E(ds, idx))) if len(idx) else pd.DataFrame()
            st = tstats(tr)
            # expected avgR of random_context (same year x trend x momentum mix, same exits), analytically
            if len(tr):
                pool = cell[w].groupby(["year", "tr", "m"])["r"].mean()
                mix = tr.groupby(["year", "tr", "m"]).size()
                exp_ctx = float((pool.reindex(mix.index) * mix).sum() / mix.sum())
            else:
                exp_ctx = np.nan
            rows.append({"pattern": name, "period": per, "n": st.get("n", 0), "avgR_cash": st.get("avgR"),
                         "win%": st.get("win%"), "t_month": st.get("t_month"), "random_context_avgR": exp_ctx,
                         "edge_vs_context": (st.get("avgR", np.nan) - exp_ctx) if len(tr) else np.nan})
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "named_patterns.csv", index=False)
    print(out.round(3).to_string(index=False))


# --- sensitivity -------------------------------------------------------------------------------------------

def sens():
    base = load_chosen()
    i_set = SET_ORDER.index(base.sset)
    i_th = THETAS.index(base.theta) if base.theta in THETAS else 0
    variants = [("base", base, engine.Mech())]
    for j in (i_th - 1, i_th + 1):
        if 0 <= j < len(THETAS):
            variants.append((f"theta={THETAS[j]}", replace(base, theta=THETAS[j]), engine.Mech()))
    for j in (i_set - 1, i_set + 1):
        if 0 <= j < len(SET_ORDER):
            variants.append((f"set={SET_ORDER[j]}", replace(base, sset=SET_ORDER[j]), engine.Mech()))
    variants += [(f"k={k}", replace(base, k=k), engine.Mech()) for k in (50.0, 800.0)]
    variants += [(f"stop_buf={b}", base, engine.Mech(stop_buf=b)) for b in (0.05, 0.2)]
    variants += [("mom_edges=0.2/0.8", base, engine.Mech(mom_edges=(0.2, 0.8)))]
    if base.agent == "E":
        variants += [(f"e_bars={b}", base, engine.Mech(e_bars=b)) for b in (5, 20)]
    else:
        variants += [(f"min_visits={v}", replace(base, min_visits=v), engine.Mech()) for v in (20, 200)]
    rows = []
    for name, cfg, mech in variants:
        ds = engine.build(mech)
        row = {"variant": name}
        for tr_per, ev_per in (("train", "val"), ("is", "oos")):
            pol = train(ds, cfg, tr_per)
            tr = policy_trades(ds, cfg, pol, ev_per)
            for m in C:
                st = tstats(tr, m)
                row[f"{ev_per}_{m}_avgR"], row[f"{ev_per}_{m}_n"] = st.get("avgR"), st.get("n")
            row[f"{ev_per}_t_month"] = tstats(tr).get("t_month")
        rows.append(row)
        print(json.dumps(row, default=_js), flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "sens.csv", index=False)
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    {"grid": grid, "select": select, "final": final, "sens": sens, "named": named}[sys.argv[1]]()
