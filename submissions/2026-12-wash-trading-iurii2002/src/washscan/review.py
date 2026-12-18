"""Trade-level review of a case (plan §8 'manual trade-level review').

Writes every trade among the member accounts with the running position of each member,
the gap to the previous case trade, the prevailing price (last trade by anyone else) and
whether the same size comes back on the opposite leg. The analyst reads this file."""
from __future__ import annotations

import numpy as np
import pandas as pd


def review_table(df: pd.DataFrame, members, oid) -> pd.DataFrame:
    members = [int(m) for m in members]
    mask = (df.taker.isin(members) & df.maker.isin(members) & (df.taker != df.maker)).to_numpy()
    d = df[mask].copy()
    other = df[~mask]
    prev = np.full(len(d), np.nan)
    if len(other):                                   # a tape with only the case's own trades has no reference
        i = np.searchsorted(other.time.to_numpy(), d.time.to_numpy(), side="left") - 1
        prev = np.where(i >= 0, other.price.to_numpy()[np.maximum(i, 0)], np.nan)
    out = pd.DataFrame({
        "trade_id": d.trade_id.to_numpy(),
        "time": d.time.to_numpy(),
        "price": d.price.to_numpy(),
        "prevailing_price": prev,
        "dev_bps": (d.price.to_numpy() / prev - 1) * 1e4,
        "qty": d.qty.to_numpy(),
        "quote": d.quote.to_numpy(),
        "taker_side": d.side.to_numpy(),
        "seller": oid(d.seller),
        "buyer": oid(d.buyer),
        "taker": oid(d.taker),
        "gap_s": d.time.diff().dt.total_seconds().to_numpy(),
    })
    # same size reversed later (B sells X back to A)
    key = list(zip(np.round(out.qty, 8), out.seller, out.buyer))
    open_legs: dict = {}
    reversed_by = np.full(len(out), -1)
    for n, (q, s, b) in enumerate(key):
        lst = open_legs.get((q, b, s))
        if lst:
            j = lst.pop(0)
            reversed_by[j] = out.trade_id.iat[n]
        else:
            open_legs.setdefault((q, s, b), []).append(n)
    out["reversed_by_trade_id"] = np.where(reversed_by >= 0, reversed_by, pd.NA)
    for m in members:
        o = oid([m])[0]
        sg = np.where(out.buyer == o, out.qty, np.where(out.seller == o, -out.qty, 0.0))
        out[f"pos_{o}"] = np.cumsum(sg)
    return out


def review_summary(t: pd.DataFrame) -> dict:
    pos_cols = [c for c in t.columns if c.startswith("pos_")]
    return {
        "trades": len(t),
        "first": str(t.time.min()), "last": str(t.time.max()),
        "median_gap_s": float(t.gap_s.median()),
        "share_reversed_same_size": float(t.reversed_by_trade_id.notna().mean() * 2) if len(t) else np.nan,
        "median_abs_dev_bps": float(t.dev_bps.abs().median()),
        "final_positions": {c[4:]: round(float(t[c].iloc[-1]), 6) if len(t) else 0.0 for c in pos_cols},
        "max_abs_position": {c[4:]: round(float(t[c].abs().max()), 6) if len(t) else 0.0 for c in pos_cols},
    }
