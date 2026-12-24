"""Pair screen. Clustering needs at least three members, so two-account schemes get their own test."""
import numpy as np
import pandas as pd
from scipy.stats import poisson


def pair_screen(df, pm, vol, cfg):
    a = np.minimum(df["buyer"], df["seller"])
    b = np.maximum(df["buyer"], df["seller"])
    s = np.where(df["buyer"] == a, 1, -1) * df["q"]
    g = pd.DataFrame({"a": a, "b": b, "s": s, "q": df["q"]}).groupby(["a", "b"]).agg(
        trades=("q", "size"), volume=("q", "sum"), net_a=("s", "sum")).reset_index()
    g = g[g["a"].isin(pm.U) & g["b"].isin(pm.U) & (g["trades"] >= cfg["pair_min_trades"])].copy()
    ia, ib = pm.ix[g["a"]].values, pm.ix[g["b"]].values
    g["expected_trades"] = pm.E_n[ia, ib]
    g["lift_trades"] = g["trades"] / g["expected_trades"]
    g["lift_volume"] = g["volume"] / pm.E_q[ia, ib]
    g["share_of_a"] = g["volume"] / vol.loc[g["a"]].values
    g["share_of_b"] = g["volume"] / vol.loc[g["b"]].values
    g["net_ratio"] = g["net_a"].abs() / g["volume"]
    # Bonferroni over every unordered pair of embedded accounts, not only the pairs that passed the
    # trade-count filter, so the family does not depend on the observed counts
    n_tests = len(pm.U) * (len(pm.U) - 1) // 2
    g["p_poisson"] = poisson.sf(g["trades"] - 1, g["expected_trades"])
    g["p_bonferroni"] = np.minimum(g["p_poisson"] * n_tests, 1.0)
    g["flag"] = ((g["lift_trades"] >= cfg["pair_min_lift"]) & (g["p_bonferroni"] < 0.01)
                 & (np.minimum(g["share_of_a"], g["share_of_b"]) >= cfg["pair_min_share"]))
    return g.sort_values("lift_trades", ascending=False)


def pair_mechanics(df, a, b):
    """Timer, mirrored sizes and price for trades between two accounts."""
    P = df[(df["buyer"].isin([a, b])) & (df["seller"].isin([a, b])) & (df["buyer"] != df["seller"])].sort_values("ts")
    gap = P["ts"].diff().dt.total_seconds()
    q = P["q"].values
    flips = P["buyer"].values[1:] != P["buyer"].values[:-1]
    same = q[1:] == q[:-1]
    sizes = P.assign(direction=np.where(P["buyer"] == a, 1, -1)).groupby("q")["direction"].sum()
    per_dir = P.assign(a_buys=P["buyer"] == a).groupby(["q", "a_buys"]).size()
    return {
        "pair": f"{a}-{b}", "trades": len(P), "first": str(P["ts"].min()), "last": str(P["ts"].max()),
        "volume": round(P["q"].sum(), 1), "net_a": round(float(np.where(P["buyer"] == a, 1, -1) @ P["q"].values), 4),
        "median_gap_s": round(gap.median(), 1), "share_gaps_270_330s": round(gap.between(270, 330).mean(), 3),
        "share_seconds_55_to_05": round(P["ts"].dt.second.isin([55, 56, 57, 58, 59, 0, 1, 2, 3, 4, 5]).mean(), 3),
        "share_next_trade_same_size_reversed": round((same & flips).mean(), 3),
        "share_sizes_netting_to_zero": round((sizes == 0).mean(), 3),
        "distinct_sizes": int(P["q"].nunique()), "max_trades_per_size_and_direction": int(per_dir.max()),
        "size_min": q.min(), "size_max": q.max(),
        "median_abs_dev_bps": round(P["dev_bps"].abs().median(), 2),
        "taker_share_a": round((P["user_taker_id"] == a).mean(), 3),
    }, P
