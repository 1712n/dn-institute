"""Wash trading investigation - reproducible analysis.

Usage:
    python analysis.py --data path/to/xms-challenge-data.csv --out .

Produces findings/*.csv and figures/*.png next to the report.
"""
import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROUND_TRIP_WINDOW_S = 60      # max time between the two legs of a round trip
SIZE_TOL = 0.01               # legs are "matched" if sizes differ by <= 1%
MIN_PAIR_TRADES = 20          # pairs with fewer trades are not scored
CLUSTER_MIN_TRADES = 1000     # accounts considered for profile clustering
CLUSTER_DIST = 0.25           # max standardised distance between profiles
CLUSTER_HOUR_CORR = 0.9       # min correlation of hourly activity profiles


# --------------------------------------------------------------------------- load
def load(path):
    d = pd.read_csv(path)
    d["t"] = pd.to_datetime(d["time_exchange"])
    d = d.sort_values("t", kind="stable").reset_index(drop=True)
    d["trade_id"] = d.index
    buy = d["taker_side"].eq("BUY")
    d["buyer"] = np.where(buy, d["user_taker_id"], d["user_maker_id"])
    d["seller"] = np.where(buy, d["user_maker_id"], d["user_taker_id"])
    d["notional"] = d["price"] * d["base_amount"]
    d["ts"] = d["t"].astype("int64") / 1e9
    # unordered pair key, direction from the point of view of the lower id
    d["a"] = np.minimum(d["buyer"], d["seller"])
    d["b"] = np.maximum(d["buyer"], d["seller"])
    d["a_dir"] = np.where(d["buyer"] == d["a"], 1, -1)
    return d


# ----------------------------------------------------------------- account level
def account_metrics(d):
    last_px = d["price"].iloc[-1]
    legs = pd.concat([
        pd.DataFrame({"acc": d.buyer, "s": 1, "q": d.base_amount, "px": d.price,
                      "taker": d.buyer == d.user_taker_id, "cp": d.seller}),
        pd.DataFrame({"acc": d.seller, "s": -1, "q": d.base_amount, "px": d.price,
                      "taker": d.seller == d.user_taker_id, "cp": d.buyer}),
    ])
    legs["pos"] = legs.s * legs.q
    legs["cash"] = -legs.s * legs.q * legs.px
    legs["taker_q"] = legs.q * legs.taker
    g = legs.groupby("acc")
    a = g.agg(trades=("q", "size"), gross=("q", "sum"), net_pos=("pos", "sum"),
              cash=("cash", "sum"), taker_q=("taker_q", "sum"), median_size=("q", "median"))
    a["taker_share"] = a.taker_q / a.gross
    a["net_ratio"] = a.net_pos.abs() / a.gross
    a["pnl_mark_last"] = a.cash + a.net_pos * last_px
    a["pnl_bps"] = a.pnl_mark_last / (a.gross * d.price.mean()) * 1e4
    a["share_of_volume"] = a.gross / (2 * d.base_amount.sum())
    cp = legs.groupby(["acc", "cp"]).q.sum()
    top = cp.groupby(level=0).idxmax().map(lambda x: x[1])
    a["top_counterparty"] = top
    a["top_cp_share"] = cp.groupby(level=0).max() / a.gross
    a["n_counterparties"] = cp.groupby(level=0).size()
    return a.drop(columns=["taker_q"])


# -------------------------------------------------------------------- pair level
def pair_metrics(d):
    rows = []
    for (a, b), p in d.groupby(["a", "b"], sort=False):
        if len(p) < MIN_PAIR_TRADES:
            continue
        s, dr, ts = p.base_amount.values, p.a_dir.values, p.ts.values
        gap = np.diff(ts)
        matched_opp = ((np.abs(np.diff(s)) <= SIZE_TOL * np.maximum(s[1:], s[:-1]))
                       & (dr[1:] != dr[:-1]))
        inv = np.cumsum(dr * s)
        rows.append(dict(
            account_a=a, account_b=b, trades=len(p), gross=s.sum(),
            net_a=inv[-1], max_abs_inventory=np.abs(inv).max(),
            inventory_ratio=np.abs(inv).max() / s.sum(),
            matched_reversal_share=matched_opp.mean(),
            median_gap_s=np.median(gap),
            gap_cv=gap.std() / gap.mean() if gap.mean() > 0 else np.nan,
            a_taker_share=(p.user_taker_id == a).mean(),
            first=p.t.min(), last=p.t.max()))
    r = pd.DataFrame(rows)
    # composite score: matched reversals x bounded inventory x regular cadence x size
    r["wash_score"] = (r.matched_reversal_share
                       * (1 - r.inventory_ratio.clip(0, 1))
                       * (1 / (1 + r.gap_cv.fillna(10)))
                       * np.log10(r.trades))
    return r.sort_values("wash_score", ascending=False)


def matched_round_trips(d):
    x = d.sort_values(["a", "b", "ts"])
    same = (x.a.values[1:] == x.a.values[:-1]) & (x.b.values[1:] == x.b.values[:-1])
    opp = x.a_dir.values[1:] != x.a_dir.values[:-1]
    dt = np.diff(x.ts.values)
    s = x.base_amount.values
    size_ok = np.abs(np.diff(s)) <= SIZE_TOL * np.maximum(s[1:], s[:-1])
    m = same & opp & (dt <= ROUND_TRIP_WINDOW_S) & (dt >= 0) & size_ok
    i = np.where(m)[0]
    return pd.DataFrame({
        "account_a": x.a.values[i], "account_b": x.b.values[i],
        "trade_id_1": x.trade_id.values[i], "trade_id_2": x.trade_id.values[i + 1],
        "time_1": x.t.values[i], "time_2": x.t.values[i + 1], "dt_s": dt[i],
        "size_1": s[i], "size_2": s[i + 1],
        "price_1": x.price.values[i], "price_2": x.price.values[i + 1]})


# ----------------------------------------------------------- profile clustering
def profile_clusters(d, acc):
    cand = acc[acc.trades >= CLUSTER_MIN_TRADES].copy()
    legs = pd.concat([d[["buyer", "t"]].rename(columns={"buyer": "acc"}),
                      d[["seller", "t"]].rename(columns={"seller": "acc"})])
    legs = legs[legs.acc.isin(cand.index)].reset_index(drop=True)
    hourly = pd.crosstab(legs.acc.values, legs.t.dt.hour.values, normalize="index")
    f = pd.DataFrame({"log_trades": np.log10(cand.trades), "log_gross": np.log10(cand.gross),
                      "taker_share": cand.taker_share, "log_med": np.log10(cand.median_size),
                      "log_ncp": np.log10(cand.n_counterparties)})
    z = (f - f.mean()) / f.std()
    ids = list(z.index)
    zv = z.values
    hc = np.corrcoef(hourly.loc[ids].values)
    parent = {i: i for i in ids}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(ids)):
        dist = np.sqrt(((zv - zv[i]) ** 2).sum(axis=1))
        for j in np.where((dist < CLUSTER_DIST) & (hc[i] > CLUSTER_HOUR_CORR))[0]:
            if j > i:
                parent[find(ids[i])] = find(ids[j])
    groups = pd.Series({i: find(i) for i in ids})
    sizes = groups.value_counts()
    groups = groups[groups.map(sizes) >= 3]
    out = cand.loc[groups.index].assign(cluster=groups.map({g: k + 1 for k, g in enumerate(groups.unique())}))
    return out.sort_values(["cluster", "gross"], ascending=[True, False]), hourly


# ------------------------------------------------- flat taker sessions (day level)
def flat_taker_sessions(d, min_gross=5000, tol=0.05):
    tk = d.assign(acc=d.user_taker_id, day=d.t.dt.date,
                  s=np.where(d.taker_side == "BUY", 1, -1) * d.base_amount,
                  cash=np.where(d.taker_side == "BUY", -1, 1) * d.notional)
    g = tk.groupby(["acc", "day"]).agg(trades=("s", "size"), gross=("base_amount", "sum"),
                                       net=("s", "sum"), cash=("cash", "sum"),
                                       start=("t", "min"), end=("t", "max"),
                                       makers=("user_maker_id", "nunique"))
    flat = g[(g.net.abs() < tol) & (g.gross >= min_gross)].copy()
    flat["round_trip_pnl"] = flat.cash
    flat["pnl_bps"] = flat.cash / (flat.gross / 2 * d.price.mean()) * 1e4
    ts = d.t.values
    vol = d.base_amount.cumsum().values
    i0 = np.searchsorted(ts, flat.start.values, side="left")
    i1 = np.searchsorted(ts, flat.end.values, side="right") - 1
    mkt = vol[i1] - np.where(i0 > 0, vol[i0 - 1], 0)
    flat["share_of_market_in_session"] = flat.gross.values / mkt
    flat["duration_min"] = (flat.end - flat.start).dt.total_seconds() / 60
    return flat.drop(columns=["net", "cash"]).sort_values("share_of_market_in_session", ascending=False), len(g[g.gross >= min_gross])


# ------------------------------------------- synchronized taker groups (same ms, same side)
def synchronized_takers(d, min_orders=500, min_share=0.4):
    t = d[["user_taker_id", "time_exchange", "taker_side"]].drop_duplicates()
    cnt = t.user_taker_id.value_counts()
    t = t[t.user_taker_id.isin(cnt[cnt >= min_orders].index)]
    grp = t.groupby(["time_exchange", "taker_side"]).user_taker_id.apply(lambda x: sorted(set(x)))
    grp = grp[grp.str.len() >= 2]
    co = {}
    for members in grp:
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                co[(members[i], members[j])] = co.get((members[i], members[j]), 0) + 1
    e = pd.DataFrame([(i, j, v) for (i, j), v in co.items()], columns=["account_i", "account_j", "co_orders"])
    e["co_share"] = e.co_orders / np.minimum(cnt[e.account_i].values, cnt[e.account_j].values)
    strong = e[e.co_share >= min_share]
    parent = {}

    def find(i):
        parent.setdefault(i, i)
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in zip(strong.account_i, strong.account_j):
        parent[find(i)] = find(j)
    comp = pd.Series({i: find(i) for i in parent})
    comp = comp[comp.map(comp.value_counts()) >= 3]
    labels = {g: k + 1 for k, g in enumerate(comp.unique())}
    return comp.map(labels).rename("sync_group"), e.sort_values("co_share", ascending=False)


# ---------------------------------------------------------------------- figures
def fig_pair_timeline(d, a, b, path):
    p = d[(d.a == a) & (d.b == b)].copy()
    p["inv"] = (p.a_dir * p.base_amount).cumsum()
    fig, ax = plt.subplots(3, 1, figsize=(11, 8), sharex=True)
    ax[0].step(p.t, p.inv, where="post")
    ax[0].set_ylabel(f"cum. position of {a}\nvs {b} (base)")
    ax[0].axhline(0, color="grey", lw=0.5)
    c = np.where(p.a_dir > 0, "tab:green", "tab:red")
    ax[1].scatter(p.t, p.base_amount, c=c, s=8)
    ax[1].set_ylabel("trade size\n(green: %d buys)" % a)
    w = d[(d.t >= p.t.min()) & (d.t <= p.t.max())]
    ax[2].plot(w.t, w.price, lw=0.4, color="grey", label="market")
    ax[2].scatter(p.t, p.price, s=6, color="tab:blue", label=f"{a}-{b}")
    ax[2].set_ylabel("price")
    ax[2].legend()
    fig.suptitle(f"Pair {a}-{b}: matched round trips")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def fig_gap_hist(d, a, b, path):
    p = d[(d.a == a) & (d.b == b)]
    gap = np.diff(p.ts.values)
    fig, ax = plt.subplots(figsize=(8, 3.5))
    ax.hist(gap[gap < 900], bins=90)
    ax.set_xlabel("seconds between consecutive trades of the pair")
    ax.set_ylabel("count")
    ax.set_title(f"Pair {a}-{b}: trade cadence")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def fig_pair_scatter(pairs, highlight, path):
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.scatter(pairs.trades, pairs.matched_reversal_share, s=6, alpha=0.4)
    h = pairs[(pairs.account_a == highlight[0]) & (pairs.account_b == highlight[1])]
    ax.scatter(h.trades, h.matched_reversal_share, s=60, color="red", label=f"{highlight[0]}-{highlight[1]}")
    ax.set_xscale("log")
    ax.set_xlabel("trades between the pair (log)")
    ax.set_ylabel("share of matched size reversals")
    ax.set_title("All account pairs with >= %d trades" % MIN_PAIR_TRADES)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def fig_cluster_hourly(hourly, clusters, path):
    fig, ax = plt.subplots(figsize=(10, 4))
    for acc in clusters[clusters.cluster == 1].index:
        ax.plot(hourly.columns, hourly.loc[acc], lw=1, label=str(acc))
    others = hourly.drop(index=clusters.index, errors="ignore").sample(min(20, len(hourly)), random_state=0)
    for acc in others.index:
        ax.plot(hourly.columns, hourly.loc[acc], lw=0.5, color="lightgrey")
    ax.set_xlabel("hour (UTC)")
    ax.set_ylabel("share of account's trades")
    ax.set_title("Cluster 1 accounts (colour) vs random active accounts (grey)")
    ax.legend(ncol=4, fontsize=7)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def fig_volume_vs_range(d, path):
    h = d.set_index("t").resample("1h").agg({"base_amount": "sum", "price": ["max", "min"]})
    h.columns = ["vol", "hi", "lo"]
    h["range_bps"] = (h.hi / h.lo - 1) * 1e4
    corr = h[["vol", "range_bps"]].corr().iloc[0, 1]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.scatter(h.range_bps, h.vol, s=10)
    ax.set_xlabel("hourly price range (bps)")
    ax.set_ylabel("hourly volume (base)")
    ax.set_title(f"Volume vs volatility by hour (corr = {corr:.2f})")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return corr, h


# ------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default=".")
    args = ap.parse_args()
    out = Path(args.out)
    (out / "findings").mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(parents=True, exist_ok=True)

    d = load(args.data)
    total = d.base_amount.sum()
    print(f"trades={len(d)} accounts={len(set(d.buyer) | set(d.seller))} volume={total:,.1f}")
    self_trades = d[d.user_taker_id == d.user_maker_id]
    print(f"self-trades (taker == maker): {len(self_trades)}")

    acc = account_metrics(d)
    acc.sort_values("gross", ascending=False).to_csv(out / "findings/account_metrics.csv")

    pairs = pair_metrics(d)
    pairs.to_csv(out / "findings/pair_metrics.csv", index=False)
    print("top pairs by wash_score:")
    print(pairs.head(5)[["account_a", "account_b", "trades", "inventory_ratio",
                         "matched_reversal_share", "median_gap_s", "gap_cv", "wash_score"]])

    rt = matched_round_trips(d)
    rt.to_csv(out / "findings/matched_round_trips.csv", index=False)
    print(f"matched round trips <= {ROUND_TRIP_WINDOW_S}s: {len(rt)}, "
          f"volume {2 * rt.size_1.sum():,.1f} ({2 * rt.size_1.sum() / total:.2%} of total)")

    clusters, hourly = profile_clusters(d, acc)
    clusters.to_csv(out / "findings/profile_clusters.csv")
    for k, g in clusters.groupby("cluster"):
        members = list(g.index)
        intra = d[d.buyer.isin(members) & d.seller.isin(members)]
        print(f"cluster {k}: {members} intra-cluster trades={len(intra)} volume={intra.base_amount.sum():,.1f}")
        intra.to_csv(out / f"findings/cluster_{k}_intra_trades.csv", index=False)

    flat, n_days = flat_taker_sessions(d)
    flat.to_csv(out / "findings/flat_taker_sessions.csv")
    print(f"exactly flat taker account-days: {len(flat)} of {n_days} account-days with >= 5000 taker volume")
    print(flat.head(5)[["trades", "gross", "round_trip_pnl", "pnl_bps", "share_of_market_in_session", "duration_min"]])

    sync, edges = synchronized_takers(d)
    edges.head(200).to_csv(out / "findings/synchronized_taker_edges_top200.csv", index=False)
    sync_tbl = acc.loc[sync.index].assign(sync_group=sync).sort_values(["sync_group", "gross"], ascending=[True, False])
    sync_tbl.to_csv(out / "findings/synchronized_taker_groups.csv")
    for k, g in sync_tbl.groupby("sync_group"):
        members = list(g.index)
        intra = d[d.buyer.isin(members) & d.seller.isin(members)]
        print(f"sync group {k}: {members} pnl_bps median={g.pnl_bps.median():.0f} intra trades={len(intra)}")

    # ---- flagged trades for the primary finding
    top = pairs.iloc[0]
    a, b = int(top.account_a), int(top.account_b)
    flagged = d[(d.a == a) & (d.b == b)]
    flagged[["trade_id", "time_exchange", "price", "base_amount", "taker_side",
             "user_taker_id", "user_maker_id"]].to_csv(out / f"findings/pair_{a}_{b}_trades.csv", index=False)

    corr, _ = fig_volume_vs_range(d, out / "figures/volume_vs_range.png")
    print(f"hourly volume vs range correlation: {corr:.2f}")
    fig_pair_timeline(d, a, b, out / f"figures/pair_{a}_{b}_timeline.png")
    fig_gap_hist(d, a, b, out / f"figures/pair_{a}_{b}_cadence.png")
    fig_pair_scatter(pairs, (a, b), out / "figures/pair_scatter.png")
    if len(clusters):
        fig_cluster_hourly(hourly, clusters, out / "figures/cluster_hourly_profiles.png")


if __name__ == "__main__":
    main()
