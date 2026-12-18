"""Stage 1 (plan §4–§5): focus universe, counterparty map, over-represented partners,
excess share and the elimination funnel."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import poisson

from .config import Config


def focus_universe(acc: pd.DataFrame, cut: float) -> pd.Index:
    """Smallest set of accounts making up `cut` of account volume (§4)."""
    v = acc["qty"].sort_values(ascending=False)
    c = v.cumsum() / v.sum()
    n = int(np.searchsorted(c.to_numpy(), cut) + 1)
    return v.index[:n]


def pair_key(a: np.ndarray, b: np.ndarray, n: int) -> np.ndarray:
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    return lo.astype(np.int64) * n + hi.astype(np.int64)


def expected_directed(df: pd.DataFrame) -> pd.DataFrame:
    """Expected volume/trades of (taker -> maker) under random matching (§2).

    In each (5-minute bin, taker side) a taker's volume (fills) is split across the makers
    active in that cell in proportion to their maker volume (maker fills)."""
    t = df.groupby(["bin", "side_i", "taker"], sort=False).agg(tv=("qty", "sum"), tn=("qty", "size")).reset_index()
    m = df.groupby(["bin", "side_i", "maker"], sort=False).agg(mv=("qty", "sum"), mn=("qty", "size")).reset_index()
    tot = m.groupby(["bin", "side_i"])[["mv", "mn"]].transform("sum")
    m["sv"] = m.mv / tot.mv
    m["sn"] = m.mn / tot.mn
    out = []
    # chunk by day to bound memory
    for _, bins in pd.Series(t["bin"].unique()).groupby(pd.Series(t["bin"].unique()).dt.floor("D")):
        tb = t[t["bin"].isin(bins)]
        mb = m[m["bin"].isin(bins)][["bin", "side_i", "maker", "sv", "sn"]]
        j = tb.merge(mb, on=["bin", "side_i"])
        j["ev"] = j.tv * j.sv
        j["en"] = j.tn * j.sn
        out.append(j.groupby(["taker", "maker"])[["ev", "en"]].sum())
    return pd.concat(out).groupby(level=[0, 1]).sum().reset_index()


def expected_pairs(df: pd.DataFrame, n_acc: int) -> pd.DataFrame:
    """Undirected expected volume (ev) and trades (en) by pair key, for every pair random matching
    could produce, including pairs that never actually traded."""
    e = expected_directed(df)
    e = e[e.taker != e.maker]
    e["key"] = pair_key(e.taker.to_numpy(), e.maker.to_numpy(), n_acc)
    return e.groupby("key")[["ev", "en"]].sum()


def counterparty_map(df: pd.DataFrame, acc: pd.DataFrame, n_acc: int,
                     expected: pd.DataFrame | None = None) -> pd.DataFrame:
    """Undirected pair table of pairs that traded: trades, volume, expected, lift, shares, net (§5.1)."""
    d = df[df.taker != df.maker]
    key = pair_key(d.taker.to_numpy(), d.maker.to_numpy(), n_acc)
    a_lo = np.minimum(d.taker, d.maker).to_numpy()
    # signed qty from the point of view of the lower id: + when it buys
    signed = np.where(d.buyer.to_numpy() == a_lo, d.qty.to_numpy(), -d.qty.to_numpy())
    obs = pd.DataFrame({"key": key, "qty": d.qty.to_numpy(), "quote": d.quote.to_numpy(), "signed": signed,
                        "order_id": d.order_id.to_numpy()})
    p = obs.groupby("key").agg(trades=("qty", "size"), qty=("qty", "sum"), quote=("quote", "sum"),
                              signed=("signed", "sum"), orders=("order_id", "nunique"))

    e = expected_pairs(df, n_acc) if expected is None else expected

    p = p.join(e, how="left").fillna({"ev": 0.0, "en": 0.0})
    p["a"] = (p.index // n_acc).astype(int)
    p["b"] = (p.index % n_acc).astype(int)
    p["exp_qty"] = p.pop("ev")
    p["exp_trades"] = p.pop("en")
    p["lift"] = p.qty / p.exp_qty.where(p.exp_qty > 0)
    p["lift_trades"] = p.trades / p.exp_trades.where(p.exp_trades > 0)
    p["net_ratio"] = p.signed.abs() / p.qty
    p["share_a"] = p.qty / acc.qty.reindex(p.a).to_numpy()
    p["share_b"] = p.qty / acc.qty.reindex(p.b).to_numpy()
    p.index.name = "key"
    return p


def over_represented(cmap: pd.DataFrame, universe: pd.Index, cfg: Config, min_lift: float | None = None) -> pd.DataFrame:
    """§5.2: significant (Poisson, Bonferroni), large effect (lift), repeated (>= n trades)."""
    min_lift = cfg.min_lift if min_lift is None else min_lift
    uni = set(universe)
    touch = cmap.a.isin(uni) | cmap.b.isin(uni)
    tested = cmap[touch & (cmap.trades >= cfg.min_pair_trades)].copy()
    lam = tested.exp_trades.clip(lower=1e-9)
    tested["p_poisson"] = poisson.sf(tested.trades - 1, lam)
    tested["p_bonf"] = np.minimum(1.0, tested.p_poisson * len(tested))
    tested["n_tested"] = len(tested)
    tested["over_rep"] = (tested.p_bonf < cfg.alpha) & (tested.lift >= min_lift)
    return tested


def excess_share(tested: pd.DataFrame, acc: pd.DataFrame) -> pd.DataFrame:
    """§5.3: Σ over over-represented partners of (observed − expected volume) / account volume."""
    o = tested[tested.over_rep]
    ex = (o.qty - o.exp_qty).clip(lower=0)
    both = pd.concat([
        pd.DataFrame({"acc": o.a, "partner": o.b, "excess": ex}),
        pd.DataFrame({"acc": o.b, "partner": o.a, "excess": ex}),
    ])
    g = both.groupby("acc").agg(excess_qty=("excess", "sum"), n_partners=("partner", "size"),
                                partners=("partner", lambda s: list(s)))
    g["excess_share"] = g.excess_qty / acc.qty.reindex(g.index)
    return g


def funnel(acc: pd.DataFrame, universe: pd.Index, tested: pd.DataFrame, cfg: Config,
           min_excess: float | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    min_excess = cfg.min_excess_share if min_excess is None else min_excess
    ex = excess_share(tested, acc)
    rows = [("all accounts", len(acc), "")]
    s0 = acc.loc[universe]
    s0 = s0[s0.trades >= cfg.min_account_trades]
    rows.append(("0. scope: focus universe & >= %d trades" % cfg.min_account_trades, len(s0),
                 "outside universe or too few trades"))
    s1 = s0[s0.index.isin(ex.index)]
    rows.append(("1. has >= 1 over-represented partner", len(s1), "trades evenly with the book"))
    s2 = s1[ex.reindex(s1.index).excess_share >= min_excess]
    rows.append(("2. excess share >= %.0f%%" % (100 * min_excess), len(s2), "immaterial skew"))
    f = pd.DataFrame(rows, columns=["step", "accounts_left", "removed_because"])
    sus = acc.loc[s2.index].join(ex)
    return f, sus.sort_values("excess_qty", ascending=False)
