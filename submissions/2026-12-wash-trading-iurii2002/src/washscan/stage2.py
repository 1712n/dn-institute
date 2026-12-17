"""Stage 2 (plan §6): A1 self-trading, A2 pair wash, A3 ring/group wash, permutation null."""
from __future__ import annotations

import itertools

import networkx as nx
import numpy as np
import pandas as pd

from .config import Config
from .indicators import (Tape, cycles3, group_vs_market, member_nets, mirror_share, price_check,
                         round_trips, standard_sizes, timing)
from .stage1 import pair_key


# ------------------------------------------------------------------------------ A1
def self_trades(df: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    st = df[df.taker == df.maker]
    summ = {"self_trades": len(st), "self_qty": float(st.qty.sum()), "self_quote": float(st.quote.sum()),
            "self_share_of_volume": float(st.qty.sum() / df.qty.sum()) if len(df) else 0.0,
            "self_accounts": int(st.taker.nunique())}
    by = st.groupby("taker").agg(trades=("qty", "size"), qty=("qty", "sum"), quote=("quote", "sum"),
                                 first=("time", "min"), last=("time", "max")).reset_index()
    return summ, by


# ----------------------------------------------------------------- permutation null
class PermutationNull:
    """Makers shuffled within the same (5-minute bin, taker side) cell; takers fixed."""

    def __init__(self, df: pd.DataFrame, n_acc: int, seed: int):
        self.n_acc = n_acc
        self.taker = df.taker.to_numpy()
        self.maker = df.maker.to_numpy()
        self.qty = df.qty.to_numpy()
        cell = df.groupby(["bin", "side_i"], sort=False).ngroup().to_numpy()
        self.cell = cell
        self.sorted_idx = np.argsort(cell, kind="stable")
        self.rng = np.random.default_rng(seed)

    def pair_volumes(self, keys: np.ndarray, n_perm: int) -> np.ndarray:
        """Matrix (n_perm, len(keys)) of permuted volumes for the (sorted, unique) pair keys."""
        keys = np.asarray(keys, dtype=np.int64)
        out = np.zeros((n_perm, len(keys)))
        if len(keys) == 0:
            return out
        n = len(self.maker)
        for i in range(n_perm):
            perm = np.lexsort((self.rng.random(n), self.cell))
            mk = np.empty_like(self.maker)
            mk[self.sorted_idx] = self.maker[perm]
            k = pair_key(self.taker, mk, self.n_acc)
            pos = np.searchsorted(keys, k)
            pos_c = np.minimum(pos, len(keys) - 1)
            ok = (keys[pos_c] == k) & (self.taker != mk)
            out[i] = np.bincount(pos_c[ok], weights=self.qty[ok], minlength=len(keys))
        return out


def perm_p(observed: float, null: np.ndarray) -> float:
    return float((1 + np.sum(null >= observed - 1e-9)) / (1 + len(null)))


def within_keys(members, n_acc: int) -> np.ndarray:
    m = sorted(int(x) for x in members)
    if len(m) < 2:
        return np.array([], dtype=np.int64)
    a, b = zip(*itertools.combinations(m, 2))
    return pair_key(np.array(a), np.array(b), n_acc)


# ------------------------------------------------------------------------------ A2
def strong_lift(lift_vol, lift_trades, cfg: Config):
    if cfg.strong_lift_measure == "volume":
        return lift_vol
    if cfg.strong_lift_measure == "trades":
        return lift_trades
    if cfg.strong_lift_measure == "max":
        return np.maximum(lift_vol, lift_trades)
    raise ValueError(f"strong_lift_measure must be volume|trades|max, got {cfg.strong_lift_measure}")


def a2_candidates(tested: pd.DataFrame, suspects: pd.Index, cfg: Config) -> pd.DataFrame:
    """Over-represented pairs touching a suspect; A2 tests only mutually dependent ones."""
    s = set(suspects)
    c = tested[tested.over_rep & (tested.a.isin(s) | tested.b.isin(s))].copy()
    c["mutual"] = (c.share_a >= cfg.pair_min_share) & (c.share_b >= cfg.pair_min_share)
    c["lift_strong"] = strong_lift(c.lift, c.lift_trades, cfg)
    c["strong_edge"] = (c.lift_strong >= cfg.strong_lift) & (c.trades >= cfg.min_pair_trades)
    return c.sort_values("qty", ascending=False)


# ------------------------------------------------------------------------------ A3
def a3_groups(cands: pd.DataFrame, cfg: Config) -> tuple[list[list[int]], nx.Graph]:
    e = cands[cands.strong_edge]
    G = nx.Graph()
    for r in e.itertuples():
        G.add_edge(int(r.a), int(r.b), weight=float(max(r.qty - r.exp_qty, 0)) + 1e-9, trades=int(r.trades))
    groups = []
    for comp in nx.connected_components(G):
        sub = G.subgraph(comp)
        if len(comp) < cfg.group_min_size:
            continue
        if nx.density(sub) >= cfg.dense_component:      # tight clique: keep whole, do not split
            groups.append(sorted(comp))
            continue
        comms = nx.community.louvain_communities(sub, weight="weight", resolution=cfg.louvain_resolution,
                                                 seed=cfg.seed)
        groups += [sorted(c) for c in comms if len(c) >= cfg.group_min_size]
    groups.sort(key=lambda g: -sum(G[u][v]["weight"] for u, v in G.subgraph(g).edges))
    return groups, G


# ----------------------------------------------------------------- case description
def describe_case(tp: Tape, members, acc: pd.DataFrame, cfg: Config, kind: str) -> tuple[dict, np.ndarray]:
    """All Stage-2 measurements for one case (pair or group). Returns (metrics, trade mask)."""
    members = [int(m) for m in members]
    mem = np.array(members)
    it, im = tp.member_mask(members)
    mask = it & im & (tp.taker != tp.maker)
    vol = tp.qty[mask].sum()
    inside = {}
    for m in members:
        inside[m] = float(tp.qty[mask & ((tp.taker == m) | (tp.maker == m))].sum() / acc.qty.get(m, np.nan))
    nets = member_nets(tp, mask, members)
    r = {
        "kind": kind, "members": members, "size": len(members),
        "trades": int(mask.sum()), "qty": float(vol), "quote": float(tp.quote[mask].sum()),
        "inside_share_by_member": inside,
        "inside_share_median": float(np.median(list(inside.values()))),
        "inside_share_min": float(min(inside.values())),
        "net_by_member": nets,
        "net_max": float(max(nets.values())) if nets else np.nan,
    }
    if kind == "pair":
        r["mirror_share"] = mirror_share(tp, mask, members[0], members[1])
    else:
        r.update(group_vs_market(tp, it, im, mem))
        r["cycles3"] = cycles3(tp, mask, cfg.cycle_window_s, cfg.cycle_size_tol)
    r.update(standard_sizes(tp, mask, members, it, im))
    r.update(round_trips(tp, mask, members))
    r.update(timing(tp, mask))
    r.update(price_check(tp, mask))
    return r, mask
