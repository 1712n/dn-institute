"""View 2: how each account trades, ignoring who it trades with.

Each account gets a behavioural profile (role, balance, sizes, timing, price). Profiles are
standardised, reduced with PCA and clustered with HDBSCAN. Accounts run by one script tend to
share a profile, but so do unrelated accounts running similar software, so this view is
supporting evidence only.
"""
import numpy as np
import pandas as pd
from sklearn.cluster import HDBSCAN
from sklearn.decomposition import PCA
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

FEATURES = ["log_trades", "log_volume", "maker_share", "net_ratio", "log_counterparties", "cp_hhi",
            "top_cp_share", "log_median_size", "log_size_cv", "modal_size_share", "integer_size_share",
            "log_median_gap_s", "log_gap_cv", "hour_entropy", "active_hours_share", "second_max_share",
            "log_median_abs_dev_bps", "at_prevailing_price_share"]


def long_format(df, U):
    a = pd.DataFrame({"acc": df["user_taker_id"], "cp": df["user_maker_id"], "maker": False,
                      "buy": df["buyer"] == df["user_taker_id"], "q": df["q"], "ts": df["ts"], "dev": df["dev_bps"]})
    b = pd.DataFrame({"acc": df["user_maker_id"], "cp": df["user_taker_id"], "maker": True,
                      "buy": df["buyer"] == df["user_maker_id"], "q": df["q"], "ts": df["ts"], "dev": df["dev_bps"]})
    L = pd.concat([a, b], ignore_index=True)
    return L[L["acc"].isin(U)].sort_values(["acc", "ts"])


def profiles(df, U):
    L = long_format(df, U)
    g = L.groupby("acc")
    f = pd.DataFrame({"trades": g.size(), "volume": g["q"].sum()})
    f["log_trades"] = np.log(f["trades"])
    f["log_volume"] = np.log(f["volume"])
    f["maker_share"] = L[L["maker"]].groupby("acc")["q"].sum().reindex(f.index).fillna(0) / f["volume"]
    bought = L[L["buy"]].groupby("acc")["q"].sum().reindex(f.index).fillna(0)
    f["net_ratio"] = (2 * bought - f["volume"]).abs() / f["volume"]
    cpv = L.groupby(["acc", "cp"])["q"].sum()
    w = cpv / cpv.groupby("acc").transform("sum")
    f["log_counterparties"] = np.log(cpv.groupby("acc").size())
    f["cp_hhi"] = (w ** 2).groupby("acc").sum()
    f["top_cp_share"] = w.groupby("acc").max()
    f["log_median_size"] = np.log(g["q"].median())
    f["log_size_cv"] = np.log1p(g["q"].std() / g["q"].mean())
    f["modal_size_share"] = g["q"].agg(lambda s: s.value_counts(normalize=True).iloc[0])
    f["integer_size_share"] = g["q"].agg(lambda s: (s == s.round()).mean())
    L["gap"] = g["ts"].diff().dt.total_seconds()
    gg = L.groupby("acc")["gap"]
    f["log_median_gap_s"] = np.log1p(gg.median())
    f["log_gap_cv"] = np.log1p(gg.std() / gg.mean())
    h = L.groupby(["acc", L["ts"].dt.hour]).size().unstack(fill_value=0)
    p = h.div(h.sum(1), axis=0)
    f["hour_entropy"] = -(p * np.log(p.where(p > 0, 1))).sum(1) / np.log(24)
    f["active_hours_share"] = L.groupby("acc")["ts"].agg(lambda t: t.dt.floor("h").nunique()) / (
        (df["ts"].max().ceil("h") - df["ts"].min().floor("h")) / pd.Timedelta("1h"))
    sc = L.groupby(["acc", L["ts"].dt.second]).size().unstack(fill_value=0)
    f["second_max_share"] = sc.max(1) / sc.sum(1)
    f["log_median_abs_dev_bps"] = np.log1p(L.groupby("acc")["dev"].agg(lambda s: s.abs().median()))
    f["at_prevailing_price_share"] = L.groupby("acc")["dev"].agg(lambda s: (s.abs() < 1e-9).mean())
    return f.fillna(0)


def cluster_profiles(f, cfg):
    X = StandardScaler().fit_transform(f[FEATURES])
    pca = PCA(cfg["fp_pca_var"], random_state=cfg["seed"]).fit(X)
    Z = pca.transform(X)
    lab = HDBSCAN(min_cluster_size=cfg["fp_min_cluster_size"], min_samples=cfg["fp_min_samples"], copy=True).fit_predict(Z)
    return Z, lab, pca


def nearest_to_group(Z, index, group, k):
    pos = index.get_indexer(group)
    nn = NearestNeighbors(n_neighbors=k).fit(Z)
    d, i = nn.kneighbors(Z[pos].mean(0, keepdims=True))
    return pd.DataFrame({"account": index[i[0]], "distance_to_group_centroid": d[0].round(3),
                         "in_group": np.isin(index[i[0]], group)})
