"""Standard market-health checks applied to the tape.

Recurring clip sizes with their buy/sell balance, the second-of-minute distribution, Kolmogorov-Smirnov
distance from Benford (a comparative distance, not a p-value) and the tail exponent of trade sizes.
"""
import numpy as np
import pandas as pd

BENFORD = np.log10(1 + 1 / np.arange(1, 10))


def _sides(df):
    """One row per (trade, account) with that account's direction."""
    cols = ["trade_id", "ts", "q", "taker_side", "user_taker_id"]
    b = df[cols + ["buyer"]].rename(columns={"buyer": "acc"}).assign(buy=1)
    s = df[cols + ["seller"]].rename(columns={"seller": "acc"}).assign(buy=0)
    x = pd.concat([b, s], ignore_index=True)
    x["taker"] = (x["acc"] == x["user_taker_id"]).astype(int)
    return x


def recurring_sizes(df, top_n):
    """Most frequent exact trade sizes, who carries them, and whether that account trades them both ways."""
    vc = df["q"].value_counts().head(top_n)
    x = _sides(df[df["q"].isin(vc.index)])
    rows = []
    for size, n in vc.items():
        t = x[x["q"] == size]
        top = t["acc"].value_counts()
        a = int(top.index[0])
        ta = t[t["acc"] == a]
        rows.append({"size": size, "trades": int(n), "share_of_all_trades": round(n / len(df), 4),
                     "accounts": int(t["acc"].nunique()), "top_account": a,
                     "top_account_share_of_size": round(top.iloc[0] / n, 3),
                     "top_account_buy_share": round(ta["buy"].mean(), 3),
                     "top_account_taker_share": round(ta["taker"].mean(), 3)})
    return pd.DataFrame(rows)


def clip_accounts(df, min_trades, min_clip_share, one_sided):
    """Accounts whose trades sit mostly on one size. Balanced clips look like self-dealing, one-sided clips like execution bots."""
    x = _sides(df)
    n = x.groupby("acc").size()
    x = x[x["acc"].isin(n[n >= min_trades].index)]
    rows = []
    for a, t in x.groupby("acc"):
        vc = t["q"].value_counts()
        share = vc.iloc[0] / len(t)
        if share < min_clip_share:
            continue
        c = t[t["q"] == vc.index[0]].sort_values("ts")
        buy = c["buy"].mean()
        sec = c["ts"].dt.second.value_counts(normalize=True)
        rows.append({"account": int(a), "trades": len(t), "clip_size": vc.index[0], "clip_share": round(share, 3),
                     "clip_buy_share": round(buy, 3), "clip_taker_share": round(c["taker"].mean(), 3),
                     "median_gap_s": round(c["ts"].diff().dt.total_seconds().median(), 1),
                     "top_second_share": round(sec.iloc[0], 3), "top_second": int(sec.index[0]),
                     "first": str(t["ts"].min()), "last": str(t["ts"].max()),
                     "reading": "one-sided (execution)" if buy <= one_sided or buy >= 1 - one_sided else "two-sided"})
    return pd.DataFrame(rows).sort_values("clip_share", ascending=False)


def second_of_minute(df):
    """Share of trades and taker-buy share on each second of the minute, with the account that adds most to it."""
    sec = df["ts"].dt.second
    g = df.groupby(sec)
    out = pd.DataFrame({"trades": g.size(), "taker_buy_share": g["taker_side"].apply(lambda s: (s == "BUY").mean())})
    out["share"] = out["trades"] / len(df)
    x = _sides(df).assign(sec=lambda d: d["ts"].dt.second)
    tot = x.groupby("acc").size()
    cnt = x.groupby(["sec", "acc"]).size().rename("n").reset_index()
    cnt["excess"] = cnt["n"] - tot.reindex(cnt["acc"]).values / 60
    top = cnt.sort_values("excess").groupby("sec").tail(1).set_index("sec")
    out["top_excess_account"] = top["acc"].astype(int)
    out["top_excess_trades"] = top["excess"].round(0).astype(int)
    out.index.name = "second"
    return out.reset_index()


def benford_ks(parts):
    """Kolmogorov-Smirnov distance of first-digit shares from Benford, per trade set (comparative, no p-value)."""
    rows = []
    for name, t in parts.items():
        q = t["q"].values
        q = q[q > 0]
        d = (q / 10 ** np.floor(np.log10(q))).astype(int)
        o = np.bincount(d, minlength=10)[1:10] / len(d)
        rows.append({"set": name, "trades": len(d), "ks_distance": round(float(np.abs(np.cumsum(o) - np.cumsum(BENFORD)).max()), 3),
                     "share_digit_1": round(float(o[0]), 3)})
    return pd.DataFrame(rows)


def hill(x, k):
    x = np.sort(np.asarray(x))[::-1]
    return float(1 / np.mean(np.log(x[:k] / x[k])))


def tail_by_day(df, k):
    """Hill tail exponent of trade sizes per day: lower means heavier tail, more very large trades."""
    g = df.groupby(df["ts"].dt.date)["q"]
    return pd.DataFrame({"trades": g.size(), "mean_size": g.mean().round(2), "median_size": g.median(),
                         "hill_tail_exponent": g.apply(lambda s: round(hill(s.values, k), 3))}).reset_index(names="day")
