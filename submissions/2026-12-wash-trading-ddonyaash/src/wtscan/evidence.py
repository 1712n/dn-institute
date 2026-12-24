"""Tests run on a candidate group after it is found. None of them was used to find it."""
import numpy as np
import pandas as pd
from scipy.stats import chisquare

BENFORD = np.log10(1 + 1 / np.arange(1, 10))


def split_trades(df, group):
    g = set(group)
    b, s = df["buyer"].isin(g), df["seller"].isin(g)
    return df[b & s], df[b ^ s], df[~b & ~s]


def member_table(df, group, acc):
    inner, ext, _ = split_trades(df, group)
    rows = []
    for a in group:
        I = inner[(inner["buyer"] == a) | (inner["seller"] == a)]
        X = ext[(ext["buyer"] == a) | (ext["seller"] == a)]
        si = np.where(I["buyer"] == a, 1, -1) * I["q"].values
        pos_in = np.cumsum(si)
        allT = df[(df["buyer"] == a) | (df["seller"] == a)]
        pos_all = np.cumsum(np.where(allT["buyer"] == a, 1, -1) * allT["q"].values)
        rows.append({
            "account": a, "trades": int(acc.loc[a, "trades"]), "volume": round(acc.loc[a, "volume"], 1),
            "internal_trades": len(I), "internal_volume": round(I["q"].sum(), 1),
            "internal_share": round(I["q"].sum() / acc.loc[a, "volume"], 3),
            "internal_partners": int(pd.concat([I["buyer"], I["seller"]]).nunique() - 1),
            "net_total": round(float(acc.loc[a, "net"]), 1), "net_vs_outside": round(float(np.where(X["buyer"] == a, 1, -1) @ X["q"].values), 1),
            "max_abs_internal_position": round(np.abs(pos_in).max(), 1),
            "internal_turnover": round(I["q"].sum() / max(np.abs(pos_in).max(), 1e-9), 1),
            "max_abs_position_all": round(np.abs(pos_all).max(), 1),
        })
    return pd.DataFrame(rows)


def group_flatness_test(acc, group, cfg, rng):
    """Is the group's combined weekly net closer to zero than random groups of similar accounts?"""
    obs = abs(acc.loc[group, "net"].sum())
    v = acc.loc[group, "volume"]
    pool = acc[(acc["volume"] >= v.min() * 0.4) & (acc["volume"] <= v.max() * 1.5) & ~acc["flat"]].index.difference(group)
    sims = np.array([abs(acc.loc[rng.choice(pool, len(group), replace=False), "net"].sum()) for _ in range(cfg["n_flat_sims"])])
    p = (1 + (sims <= obs + 0.05).sum()) / (1 + len(sims))
    return {"group_net": round(float(acc.loc[group, "net"].sum()), 2) + 0.0, "group_net_raw": float(acc.loc[group, "net"].sum()),
            "members_flat": int(acc.loc[group, "flat"].sum()),
            "pool_size": len(pool), "sim_median_abs_net": round(np.median(sims), 1),
            "sim_share_within_0.05": float((sims <= 0.05).mean()), "p_value": p}, sims


def size_digit_table(parts):
    """Last decimal digit of trade sizes. People favour .0; generated sizes do not."""
    rows = []
    for name, S in parts.items():
        d = ((S["q"] * 10).round() % 10).astype(int)
        cnt = np.bincount(d, minlength=10)
        fd = S["q"].astype(str).str.lstrip("0.").str[0].astype(int)
        fd_cnt = np.bincount(fd, minlength=10)[1:]
        rows.append({"set": name, "trades": len(S), "median_size": S["q"].median(),
                     "share_last_digit_0": round(cnt[0] / cnt.sum(), 4),
                     "share_multiple_of_5": round((S["q"] % 5 == 0).mean(), 4),
                     "chi2_p_last_digit_uniform": chisquare(cnt).pvalue,
                     "benford_mad": round(np.abs(fd_cnt / fd_cnt.sum() - BENFORD).mean(), 4),
                     **{f"last_digit_{i}": int(cnt[i]) for i in range(10)}})
    return pd.DataFrame(rows)


def behaviour_table(parts):
    rows = []
    for name, S in parts.items():
        sec = np.bincount(S["ts"].dt.second, minlength=60)
        rows.append({"set": name, "trades": len(S),
                     "median_abs_dev_bps": round(S["dev_bps"].abs().median(), 3),
                     "share_at_prevailing_price": round((S["dev_bps"].abs() < 1e-9).mean(), 3),
                     "taker_buy_share": round((S["taker_side"] == "BUY").mean(), 3),
                     "chi2_p_second_of_minute_uniform": chisquare(sec).pvalue,
                     "median_gap_between_trades_s": round(S["ts"].sort_values().diff().dt.total_seconds().median(), 2)})
    return pd.DataFrame(rows)
