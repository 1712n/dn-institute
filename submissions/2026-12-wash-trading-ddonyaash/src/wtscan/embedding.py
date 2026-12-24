"""View 1: who trades with whom.

The account x account matrix of log-lifts (observed vs expected volume) is compressed with
TruncatedSVD, the same way a basket x product matrix is compressed into product embeddings.
Accounts that over-trade with the same set of partners end up close in the embedding, and
HDBSCAN picks out dense groups without fixing the number of clusters in advance.
"""
import numpy as np
import pandas as pd
from sklearn.cluster import HDBSCAN
from sklearn.decomposition import TruncatedSVD


def lift_weights(O_q, E_q):
    lift = (O_q + 1) / (E_q + 1)
    W = np.where(O_q > 0, np.log(lift), 0.0)
    W[W < 0] = 0.0  # keep only over-represented links (positive PMI)
    return W


def embed(W, k, seed):
    Z = TruncatedSVD(k, random_state=seed).fit_transform(W)
    return Z / np.clip(np.linalg.norm(Z, axis=1, keepdims=True), 1e-9, None)


def cluster(Z, min_cluster_size, method="eom"):
    return HDBSCAN(min_cluster_size=min_cluster_size, cluster_selection_method=method, copy=True).fit_predict(Z)


def group_stats(members, O_q, E_q, outside=None):
    """outside: each account's volume with counterparties outside the embedded universe. O_q only holds
    in-universe pairs, so shares are taken over O_q row sums plus this, i.e. over the account's whole volume."""
    m = np.asarray(members)
    inner = O_q[np.ix_(m, m)]
    vol = O_q[m].sum(1) + (outside[m] if outside is not None else 0.0)
    inner_by_member = inner.sum(1)
    return {
        "size": len(m),
        "internal_volume": inner.sum() / 2,
        "internal_share_total": inner.sum() / vol.sum(),
        "internal_share_median_member": float(np.median(inner_by_member / np.clip(vol, 1e-9, None))),
        "internal_lift": inner.sum() / max(E_q[np.ix_(m, m)].sum(), 1e-9),
        "pair_density": float((inner[np.triu_indices(len(m), 1)] > 0).mean()) if len(m) > 1 else np.nan,
    }


def describe_clusters(labels, U, O_q, E_q, max_size, outside=None):
    rows = []
    for c in np.unique(labels):
        if c < 0:
            continue
        mem = np.where(labels == c)[0]
        st = {"cluster": int(c)}
        st.update(group_stats(mem, O_q, E_q, outside))
        st["members"] = " ".join(map(str, U[mem])) if len(mem) <= max_size else f"{len(mem)} accounts"
        rows.append(st)
    return pd.DataFrame(rows)


def flag(cl, cfg):
    return cl[(cl["size"] >= 3) & (cl["size"] <= cfg["max_cluster_size"])
              & (cl["internal_share_median_member"] >= cfg["min_internal_share"])
              & (cl["internal_lift"] >= cfg["min_internal_lift"])]


def run_view(O_q, E_q, U, cfg, k=None, mcs=None, method="eom", seed=0, outside=None):
    W = lift_weights(O_q, E_q)
    Z = embed(W, k or cfg["svd_k"], seed)
    lab = cluster(Z, mcs or cfg["hdbscan_min_cluster_size"], method)
    cl = describe_clusters(lab, U, O_q, E_q, cfg["max_cluster_size"], outside)
    return Z, lab, cl


def stability_grid(O_q, E_q, U, cfg, target, outside=None):
    """Re-run the view on a grid of settings and record whether the target group comes back."""
    target = set(target)
    rows = []
    for k in cfg["grid_svd_k"]:
        for mcs in cfg["grid_min_cluster_size"]:
            for method in ["eom", "leaf"]:
                for seed in cfg["grid_seeds"]:
                    _, lab, cl = run_view(O_q, E_q, U, cfg, k, mcs, method, seed, outside)
                    fl = flag(cl, cfg)
                    best = 0.0
                    for mem in fl["members"]:
                        s = set(map(int, mem.split())) if "accounts" not in mem else set()
                        best = max(best, len(s & target) / len(s | target)) if s else best
                    rows.append({"svd_k": k, "min_cluster_size": mcs, "selection": method, "seed": seed,
                                 "flagged_clusters": len(fl), "best_jaccard_with_ring": round(best, 3)})
    return pd.DataFrame(rows)


def _repair_self_matches(maker, taker, order, bounds, rng, rounds=50):
    """The venue has no self-trades, so a shuffle must not create any. Each position where the shuffled
    maker equals the taker swaps its maker with a random position of the same cell, when the swap creates
    no new self-match. Positions that cannot be repaired are left out of the matrix by the caller."""
    seg_id = np.empty(len(maker), dtype=np.int64)
    seg_start = np.r_[0, bounds]
    seg_len = np.diff(np.r_[seg_start, len(order)])
    seg_of_rank = np.repeat(np.arange(len(seg_start)), seg_len)
    seg_id[order] = seg_of_rank
    rank = np.empty(len(maker), dtype=np.int64)
    rank[order] = np.arange(len(order))
    for _ in range(rounds):
        bad = np.flatnonzero(maker == taker)
        if not len(bad):
            break
        s = seg_id[bad]
        cand = order[seg_start[s] + (rng.random(len(bad)) * seg_len[s]).astype(np.int64)]
        ok = (maker[cand] != taker[bad]) & (maker[bad] != taker[cand]) & (cand != bad)
        p, q = bad[ok], cand[ok]
        _, first = np.unique(q, return_index=True)
        p, q = p[first], q[first]
        keep = ~np.isin(q, p)
        p, q = p[keep], q[keep]
        maker[p], maker[q] = maker[q], maker[p].copy()
    return maker


def shuffled_O(df, ix, n, rng):
    """Random matching null: permute maker ids inside each (5-minute bin, taker side) cell."""
    maker = df["user_maker_id"].values.copy()
    order = np.argsort(df["cell"].values, kind="stable")
    cells = df["cell"].values[order]
    bounds = np.flatnonzero(np.diff(cells)) + 1
    for seg in np.split(order, bounds):
        if len(seg) > 1:
            maker[seg] = maker[rng.permutation(seg)]
    maker = _repair_self_matches(maker, df["user_taker_id"].values, order, bounds, rng)
    ti = df["user_taker_id"].map(ix)
    mi = pd.Series(maker).map(ix)
    ok = (ti.notna() & mi.notna()).values & (maker != df["user_taker_id"].values)
    from .matrices import PairMatrices
    return PairMatrices.observed(ti.where(ok), mi.where(ok), df["q"].values, n), maker


def null_runs(df, pm, cfg, ring_idx):
    rng = np.random.default_rng(cfg["seed"])
    n = len(pm.U)
    rows, ring_internal = [], []
    for r in range(cfg["n_null_runs"]):
        O0, _ = shuffled_O(df, pm.ix, n, rng)
        ring_internal.append(O0[np.ix_(ring_idx, ring_idx)].sum() / 2)
        if r < cfg["n_null_full_pipeline"]:
            _, _, cl = run_view(O0, pm.E_q, pm.U, cfg, outside=pm.outside)
            fl = flag(cl, cfg)
            small = cl[cl["size"] <= cfg["max_cluster_size"]]
            rows.append({"run": r, "clusters": len(cl), "flagged_clusters": len(fl),
                         "max_internal_lift_small_clusters": small["internal_lift"].max() if len(small) else 0.0,
                         "max_median_internal_share": small["internal_share_median_member"].max() if len(small) else 0.0})
    return pd.DataFrame(rows), np.array(ring_internal)
