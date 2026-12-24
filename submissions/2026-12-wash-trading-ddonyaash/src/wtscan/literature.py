"""Two published wash-trading detectors, re-implemented and run on this tape as cross checks.

1. Victor and Weintraud (2021), Detecting and Quantifying Wash Trading on Decentralized Cryptocurrency
   Exchanges, WWW '21, https://doi.org/10.1145/3442381.3449824 (arXiv:2102.07001): iterative strongly connected component counting on the seller -> buyer trade graph, then
   volume matching inside 1 hour, 1 day and 1 week windows.
2. Sirolly, Ma, Kanoria and Sethi (2025), Network-Based Detection of Wash Trading, working paper, 6 November 2025: an account's score starts from
   whether it closes its positions and is then averaged with the volume-weighted scores of its counterparties,
   x = rho * x0 + (1 - rho) * B x. Wash traders keep a high score because they trade mostly with each other;
   market makers close positions too but trade with everyone, so their score is pulled down.
"""
import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components


# ---------- 1. SCC counting and volume matching ----------

def scc_counts(df):
    """Count how often each vertex set appears as an SCC while every edge weight (trade count) is lowered by 1 per pass."""
    ids = np.unique(np.r_[df["buyer"].values, df["seller"].values])
    pos = {a: i for i, a in enumerate(ids)}
    n = len(ids)
    w = pd.DataFrame({"s": df["seller"].map(pos).values, "b": df["buyer"].map(pos).values}).value_counts().reset_index(name="w")
    counts, passes = {}, 0
    while len(w):
        g = sp.csr_matrix((np.ones(len(w)), (w["s"], w["b"])), shape=(n, n))
        _, lab = connected_components(g, directed=True, connection="strong")
        size = np.bincount(lab)
        for c in np.where(size >= 2)[0]:
            key = tuple(int(x) for x in ids[lab == c])
            counts[key] = counts.get(key, 0) + 1
        w = w.assign(w=w["w"] - 1)
        w = w[w["w"] > 0]
        passes += 1
    out = pd.DataFrame({"members": list(counts), "count": list(counts.values())})
    out["size"] = out["members"].map(len)
    return out.sort_values("count", ascending=False).reset_index(drop=True), passes


def _match(t, margin):
    """Drop trades from the end until every account's net position is within margin * mean trade size.

    Same result as removing the last trade one at a time; done with cumulative sums.
    """
    t = t.sort_values("ts")
    acc = np.unique(np.r_[t["buyer"].values, t["seller"].values])
    col = {a: i for i, a in enumerate(acc)}
    q = t["q"].values
    d = np.zeros((len(t), len(acc)))
    d[np.arange(len(t)), t["buyer"].map(col).values] += q
    d[np.arange(len(t)), t["seller"].map(col).values] -= q
    pos = np.abs(np.cumsum(d, axis=0)).max(axis=1)
    mean = np.cumsum(q) / np.arange(1, len(t) + 1)
    ok = np.where(pos <= margin * mean)[0]
    ok = ok[ok >= 1]
    return t.iloc[: ok.max() + 1] if len(ok) else t.iloc[:0]


def volume_matching(df, candidates, windows, margin):
    """Volume matching inside time windows for each candidate set; a trade is labelled once, at the smallest window."""
    done = set()
    rows = []
    for r in candidates.itertuples():
        m = set(r.members)
        t = df[df["buyer"].isin(m) & df["seller"].isin(m)]
        for w in windows:
            t_left = t[~t["trade_id"].isin(done)]
            for _, tw in t_left.groupby(t_left["ts"].dt.floor(w)):
                hit = _match(tw, margin)
                if len(hit):
                    done.update(hit["trade_id"])
                    rows.append(hit.assign(candidate=r.Index, window=w))
    cols = list(df.columns) + ["candidate", "window"]
    return pd.concat(rows) if rows else pd.DataFrame(columns=cols)


# ---------- 2. iterative network score ----------

def closure_score(df, c):
    """x0: share of an account's volume on days on which it closes a position (|position| falls to <= c of its running max).

    The paper uses markets; this tape has one market, so days play that role.
    """
    x = pd.concat([df[["ts", "buyer", "q"]].rename(columns={"buyer": "acc"}).assign(s=lambda d: d["q"]),
                   df[["ts", "seller", "q"]].rename(columns={"seller": "acc"}).assign(s=lambda d: -d["q"])])
    x = x.sort_values(["acc", "ts"])
    x["day"] = x["ts"].dt.date
    x["pos"] = x.groupby(["acc", "day"])["s"].cumsum()
    x["runmax"] = x.assign(a=x["pos"].abs()).groupby(["acc", "day"])["a"].cummax()
    x["closed"] = (x["runmax"] > 0) & (x["pos"].abs() <= c * x["runmax"])
    d = x.groupby(["acc", "day"]).agg(vol=("q", "sum"), closed=("closed", "any")).reset_index()
    tot = d.groupby("acc")["vol"].sum()
    return (d[d["closed"]].groupby("acc")["vol"].sum() / tot).reindex(tot.index).fillna(0.0)


def network_score(df, x0, rho, tol, max_iter=500):
    """Iterate x = rho * x0 + (1 - rho) * B x with B[i, j] = share of i's volume traded with j."""
    ids = x0.index.values
    pos = pd.Series(np.arange(len(ids)), index=ids)
    i = pos[df["buyer"]].values
    j = pos[df["seller"]].values
    q = df["q"].values
    B = sp.csr_matrix((np.r_[q, q], (np.r_[i, j], np.r_[j, i])), shape=(len(ids), len(ids)))
    B = sp.diags(1 / np.asarray(B.sum(axis=1)).ravel()) @ B
    a = x0.values.astype(float)
    x = a.copy()
    for k in range(max_iter):
        new = rho * a + (1 - rho) * (B @ x)
        if np.linalg.norm(new - x) <= tol * np.linalg.norm(x):
            x = new
            break
        x = new
    return pd.Series(x, index=ids), k + 1


def score_flags(df, x, thetas):
    """Trades where both sides score >= theta, for a range of theta."""
    m = np.minimum(x.reindex(df["buyer"]).values, x.reindex(df["seller"]).values)
    rows = []
    for th in thetas:
        f = m >= th
        acc = set(df.loc[f, "buyer"]) | set(df.loc[f, "seller"])
        rows.append({"theta": th, "trades": int(f.sum()), "base": round(float(df.loc[f, "q"].sum()), 1), "accounts": len(acc),
                     "account_list": " ".join(map(str, sorted(acc))) if len(acc) <= 40 else ""})
    return pd.DataFrame(rows), m


def internal_netting(df, members):
    """Each member's net position from trades inside the set, relative to its internal volume."""
    t = df[df["buyer"].isin(members) & df["seller"].isin(members)]
    b = t.groupby("buyer")["q"].sum().reindex(members, fill_value=0)
    s_ = t.groupby("seller")["q"].sum().reindex(members, fill_value=0)
    # statistics from raw sums; rounding only for the exported columns
    net = b.values - s_.values
    ratio = np.abs(net) / (b.values + s_.values)
    out = pd.DataFrame({"account": members, "internal_bought": b.values.round(1), "internal_sold": s_.values.round(1),
                        "internal_net": net.round(1), "net_over_internal_volume": ratio.round(4), "ratio_raw": ratio})
    out["mean_trade_size"] = round(float(t["q"].mean()), 2)
    return out


def netting_null(df, members, rng, n_sims):
    """Flip the direction of each internal trade at random; record the largest |net| / internal volume over members."""
    t = df[df["buyer"].isin(members) & df["seller"].isin(members)]
    col = {a: i for i, a in enumerate(members)}
    b = t["buyer"].map(col).values
    s_ = t["seller"].map(col).values
    q = t["q"].values
    vol = np.bincount(b, q, len(members)) + np.bincount(s_, q, len(members))
    out = np.empty(n_sims)
    for k in range(n_sims):
        f = rng.random(len(q)) < 0.5
        bb, ss = np.where(f, s_, b), np.where(f, b, s_)
        net = np.bincount(bb, q, len(members)) - np.bincount(ss, q, len(members))
        out[k] = (np.abs(net) / vol).max()
    return out
