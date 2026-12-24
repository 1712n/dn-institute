"""Other suspicious activity: accounts that place large one-sided taker orders at the same time, more than once.

Not wash trading. The question here is whether several accounts look like one operator: they do not trade
with each other, but they send big market orders in the same direction within minutes, repeatedly.
"""
import numpy as np
import pandas as pd


def taker_blocks(df, gap_s):
    """Merge each account's taker fills into blocks: same side, no pause longer than gap_s seconds."""
    t = df[["ts", "user_taker_id", "taker_side", "q", "usd"]].sort_values(["user_taker_id", "taker_side", "ts"])
    pause = t.groupby(["user_taker_id", "taker_side"])["ts"].diff().dt.total_seconds()
    t["blk"] = (pause.isna() | (pause > gap_s)).cumsum()
    b = t.groupby("blk").agg(acc=("user_taker_id", "first"), side=("taker_side", "first"),
                             t0=("ts", "min"), t1=("ts", "max"), q=("q", "sum"), usd=("usd", "sum"), fills=("q", "size"))
    # round the sums: summation order differs between pandas versions, and a block of exactly 20,000 must not
    # fall to 19,999.999999 on one machine and stay at 20,000 on another
    b[["q", "usd"]] = b[["q", "usd"]].round(6)
    return b.reset_index(drop=True)


def _pair_hits(b, window_s):
    """All (acc_a, acc_b, side, time) where two accounts start same-side blocks within window_s."""
    b = b.sort_values("t0").reset_index(drop=True)
    t = b["t0"].values.astype("datetime64[ns]").astype(np.int64) / 1e9
    acc, side = b["acc"].values, b["side"].values
    hits = []
    for i in range(len(b)):
        j = i + 1
        while j < len(b) and t[j] - t[i] <= window_s:
            if side[i] == side[j] and acc[i] != acc[j]:
                a1, a2 = sorted((int(acc[i]), int(acc[j])))
                hits.append((a1, a2, side[i], t[i]))
            j += 1
    return pd.DataFrame(hits, columns=["a", "b", "side", "t"])


def _occasions(times, sep_s):
    """Number of separate occasions: hits closer than sep_s to the previous one count once."""
    times = np.sort(times)
    return int(1 + (np.diff(times) > sep_s).sum()) if len(times) else 0


def co_block_screen(b, cfg):
    """Pairs of accounts with simultaneous large same-side blocks on at least cfg['sync_min_occasions'] occasions.

    Hubs (accounts that coincide with many others, i.e. big liquidity takers present in every busy minute)
    are listed separately and not used to form groups.
    """
    big = b[b["q"] >= cfg["sync_min_block"]]
    h = _pair_hits(big, cfg["sync_window_s"])
    cols = ["a", "b", "occasions", "sides", "first_hit", "hub_involved", "flag"]
    if h.empty:
        return pd.DataFrame(columns=cols).astype({"occasions": int, "flag": bool}), [], len(big)
    partners = pd.concat([h[["a", "b"]], h[["b", "a"]].set_axis(["a", "b"], axis=1)]).drop_duplicates()
    deg = partners.groupby("a").size()
    hubs = set(deg[deg >= cfg["sync_hub_partners"]].index)
    rows = []
    for (a, c), g in h.groupby(["a", "b"]):
        occ = _occasions(g["t"].values, cfg["sync_occasion_sep_s"])
        rows.append({"a": a, "b": c, "occasions": occ, "sides": " ".join(sorted(set(g["side"]))),
                     "first_hit": str(pd.to_datetime(g["t"].min(), unit="s")), "hub_involved": a in hubs or c in hubs})
    pr = pd.DataFrame(rows)
    pr["flag"] = (pr["occasions"] >= cfg["sync_min_occasions"]) & ~pr["hub_involved"]
    return pr.sort_values(["flag", "occasions"], ascending=False), sorted(hubs), len(big)


def components(pr):
    """Connected components of flagged pairs."""
    par = {}

    def find(x):
        while par.setdefault(x, x) != x:
            x = par[x]
        return x
    for r in pr[pr["flag"]].itertuples():
        par[find(r.a)] = find(r.b)
    comp = {}
    for x in list(par):
        comp.setdefault(find(x), []).append(int(x))
    return sorted((sorted(v) for v in comp.values()), key=lambda v: (-len(v), v[0]))


def shift_null(b, cfg, rng, n_runs):
    """Circularly shift each account's block times by its own random offset; count flagged pairs.

    Keeps every account's own rhythm and sizes, breaks any alignment between accounts.
    """
    big = b[b["q"] >= cfg["sync_min_block"]].copy()
    t0, t1 = b["t0"].min(), b["t1"].max()
    span = (t1 - t0).total_seconds()
    out = []
    for _ in range(n_runs):
        off = {a: rng.uniform(0, span) for a in big["acc"].unique()}
        s = big["acc"].map(off).values
        sec = ((big["t0"] - t0).dt.total_seconds().values + s) % span
        sh = big.assign(t0=t0 + pd.to_timedelta(sec, unit="s"))
        pr, _, _ = co_block_screen(sh, cfg)
        out.append(int(pr["flag"].sum()))
    return np.array(out)


def group_card(df, acc, grp, b, cfg):
    """Facts per account of a synchronised group, plus group-level timing."""
    rows = []
    for a in grp:
        T = df[(df["buyer"] == a) | (df["seller"] == a)]
        bb = b[(b["acc"] == a) & (b["q"] >= cfg["sync_min_block"])]
        rows.append({"account": a, "trades": len(T), "volume": round(acc.loc[a, "volume"], 1),
                     "net_week": round(float(acc.loc[a, "net"]), 1), "first_trade": str(T["ts"].min()), "last_trade": str(T["ts"].max()),
                     "taker_share": round((T["user_taker_id"] == a).mean(), 3),
                     "cash_week_quote": round(T.loc[T["seller"] == a, "usd"].sum() - T.loc[T["buyer"] == a, "usd"].sum(), 0),
                     "big_blocks": " | ".join(f"{r.side} {r.t0:%m-%d %H:%M:%S} {r.q:.1f} base {r.usd:,.0f} quote" for r in bb.itertuples())})
    card = pd.DataFrame(rows)
    inside = df[df["buyer"].isin(grp) & df["seller"].isin(grp)]
    first = pd.to_datetime(card["first_trade"])
    last = pd.to_datetime(card["last_trade"])
    summary = {"members": grp, "mutual_trades": len(inside),
               "first_trade_spread_min": round((first.max() - first.min()).total_seconds() / 60, 1),
               "last_trade_spread_min": round((last.max() - last.min()).total_seconds() / 60, 1)}
    return card, summary


def joint_blocks(df, b, grp, cfg):
    """Large blocks of a group, clustered into joint episodes (starts within sync_window_s of each other)."""
    x = b[b["acc"].isin(grp) & (b["q"] >= cfg["sync_min_block"])].sort_values("t0").reset_index(drop=True)
    gap = x["t0"].diff().dt.total_seconds()
    x["episode"] = (gap.isna() | (gap > cfg["sync_window_s"])).cumsum()
    ep = x.groupby("episode").agg(side=("side", lambda s: " ".join(sorted(set(s)))), start=("t0", "min"), end=("t1", "max"),
                                  accounts=("acc", lambda s: " ".join(map(str, sorted(set(s))))), n_accounts=("acc", "nunique"),
                                  base=("q", "sum"), quote=("usd", "sum"),
                                  quote_cv=("usd", lambda s: s.std() / s.mean() if len(s) > 1 else np.nan))
    ep = ep.reset_index()
    ts, px = df["ts"].values, df["price"].values
    at = lambda t: px[max(np.searchsorted(ts, np.datetime64(t), side="left") - 1, 0)]
    ep["px_before"] = [at(t) for t in ep["start"]]
    ep["px_end"] = [at(t + pd.Timedelta(seconds=1)) for t in ep["end"]]
    ep["px_end_plus_60m"] = [at(t + pd.Timedelta(minutes=60)) for t in ep["end"]]
    return x, ep


def sensitivity(b, cfg, groups, blocks, hubs):
    """Re-run the screen over block-size and hub thresholds; record how much of each group comes back."""
    rows = []
    for mb in blocks:
        for hp in hubs:
            c = {**cfg, "sync_min_block": mb, "sync_hub_partners": hp}
            pr, hb, nb = co_block_screen(b, c)
            comps = components(pr)
            row = {"min_block": mb, "hub_partners": hp, "blocks": nb, "hubs": len(hb), "flagged_pairs": int(pr["flag"].sum()),
                   "groups": " ; ".join(" ".join(map(str, g)) for g in comps)}
            for k, g in groups.items():
                row[f"{k}_members_recovered"] = max([len(set(g) & set(x)) for x in comps] or [0])
            rows.append(row)
    return pd.DataFrame(rows)


# ---------- mechanics of a pair found by the flow correlation: which orders mirror which ----------

def taker_events(df, min_q):
    """Fills with the same time, taker and side form one taker order; keep orders of at least min_q base."""
    ev = df.groupby(["ts", "user_taker_id", "taker_side"], as_index=False).agg(q=("q", "sum"), usd=("usd", "sum"))
    ev[["q", "usd"]] = ev[["q", "usd"]].round(6)
    return ev[ev["q"] >= min_q].sort_values("ts").reset_index(drop=True)


def mirror_pairs(ev, df, a, b, lo, hi, tol):
    """One-to-one matches of a's orders with b's later opposite orders, with the fills behind each leg."""
    A = ev[ev["user_taker_id"] == a]
    B = ev[ev["user_taker_id"] == b].reset_index(drop=True)
    tb = B["ts"].values.astype("datetime64[ns]").astype(np.int64) / 1e9
    used, rows = set(), []
    for r in A.itertuples():
        ta = np.datetime64(r.ts, "ns").astype(np.int64) / 1e9
        for j in range(np.searchsorted(tb, ta + lo, side="right"), np.searchsorted(tb, ta + hi, side="right")):
            s = B.iloc[j]
            if j not in used and s["taker_side"] != r.taker_side and abs(s["q"] - r.q) <= tol * max(s["q"], r.q):
                used.add(j)
                fa = df[(df["ts"] == r.ts) & (df["user_taker_id"] == a) & (df["taker_side"] == r.taker_side)]
                fb = df[(df["ts"] == s["ts"]) & (df["user_taker_id"] == b) & (df["taker_side"] == s["taker_side"])]
                sign = 1 if r.taker_side == "BUY" else -1
                pa, pb = r.usd / r.q, s["usd"] / s["q"]
                rows.append({"ts_a": r.ts, "side_a": r.taker_side, "q_a": round(r.q, 1), "px_a": round(pa, 5),
                             "ts_b": s["ts"], "q_b": round(s["q"], 1), "px_b": round(pb, 5),
                             "lag_s": round(tb[j] - ta, 3),
                             "second_leg_bps": round(sign * (pb - pa) / pa * 1e4, 2),
                             "pair_cash_quote": round(sign * (s["usd"] - r.usd), 2),
                             "makers_a": " ".join(map(str, sorted(set(fa["user_maker_id"])))),
                             "makers_b": " ".join(map(str, sorted(set(fb["user_maker_id"])))),
                             "shared_maker": bool(set(fa["user_maker_id"]) & set(fb["user_maker_id"]))})
                break
    cols = ["ts_a", "side_a", "q_a", "px_a", "ts_b", "q_b", "px_b", "lag_s", "second_leg_bps", "pair_cash_quote",
            "makers_a", "makers_b", "shared_maker"]
    return pd.DataFrame(rows, columns=cols)
