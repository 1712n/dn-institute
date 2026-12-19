"""Per-case measurements shared by Stage 2 (A2/A3) and Stage 3 (false-positive checks).

A *case* is a set of member accounts plus the trades among them (a boolean mask over the
tape). Everything here is purely descriptive; thresholds are applied in stage4.py.
"""
from __future__ import annotations

from collections import Counter, deque

import numpy as np
import pandas as pd

from .stage1 import pair_key


class Tape:
    """Numpy views of the trade tape for fast repeated case lookups."""

    def __init__(self, df: pd.DataFrame, n_acc: int):
        self.df = df
        self.n_acc = n_acc
        self.taker = df.taker.to_numpy()
        self.maker = df.maker.to_numpy()
        self.buyer = df.buyer.to_numpy()
        self.seller = df.seller.to_numpy()
        self.qty = df.qty.to_numpy()
        self.quote = df.quote.to_numpy()
        self.price = df.price.to_numpy()
        self.t = df.time.to_numpy().astype("datetime64[ns]").astype(np.int64) / 1e9   # seconds
        self.order = df.order_id.to_numpy()
        self.key = pair_key(self.taker, self.maker, n_acc)
        # market hourly volume profile (hour of day)
        hod = df.time.dt.hour.to_numpy()
        self.hod = hod
        prof = np.bincount(hod, weights=self.qty, minlength=24)
        self.market_hod = prof / prof.sum()
        self._baselines()

    def _baselines(self):
        """Market baseline: |price − last price at an earlier timestamp| and the move across a timestamp."""
        ts, first = np.unique(self.t, return_index=True)
        last = np.r_[first[1:] - 1, len(self.t) - 1]
        idx = np.searchsorted(ts, self.t, side="left") - 1
        ok = idx >= 0
        prev = np.full(len(self.t), np.nan)
        prev[ok] = self.price[last[idx[ok]]]
        dev = np.abs(self.price / prev - 1) * 1e4
        self.base_dev_bps = float(np.nanmedian(dev))
        # move: first price of next timestamp vs last price of previous timestamp
        nxt = np.searchsorted(ts, self.t, side="right")
        ok2 = ok & (nxt < len(ts))
        mv = np.full(len(self.t), np.nan)
        mv[ok2] = np.abs(self.price[first[nxt[ok2]]] / prev[ok2] - 1) * 1e4
        self.base_move_bps = float(np.nanmedian(mv))

    def member_mask(self, members) -> tuple[np.ndarray, np.ndarray]:
        mem = np.fromiter(members, dtype=np.int64)
        it = np.isin(self.taker, mem)
        im = np.isin(self.maker, mem)
        return it, im


# --------------------------------------------------------------------------- sizes
def standard_sizes(tp: Tape, mask: np.ndarray, members, it, im) -> dict:
    q = tp.qty[mask]
    if len(q) == 0:
        return {}
    cnt = Counter(np.round(q, 8))
    size, n = cnt.most_common(1)[0]
    share = n / len(q)
    habits = []
    for m in members:
        other = ((tp.taker == m) | (tp.maker == m)) & ~mask
        habits.append(float(np.mean(np.isclose(tp.qty[other], size))) if other.any() else 0.0)
    habit = max(habits) if habits else 0.0
    return {"modal_size": size, "modal_size_share": share, "modal_size_habit_elsewhere": habit,
            "modal_size_ratio": share / max(habit, 1.0 / max(len(q), 1))}


def mirror_share(tp: Tape, mask: np.ndarray, a: int, b: int) -> float:
    """Share of pair trades whose size reappears on the opposite leg (A sells X to B / B sells X to A)."""
    q = np.round(tp.qty[mask], 8)
    s = tp.seller[mask]
    ab, ba = Counter(q[s == a]), Counter(q[s == b])
    matched = sum(min(c, ba.get(k, 0)) for k, c in ab.items())
    return 2 * matched / len(q) if len(q) else np.nan


# --------------------------------------------------------------------- round trips
def fifo_round_trips(t: np.ndarray, signed: np.ndarray, price: np.ndarray) -> pd.DataFrame:
    """FIFO matching of one account's buys (+) and sells (−). Returns closed lots."""
    book: deque = deque()   # [time, qty(signed), price]
    out = []
    for ti, qi, pi in zip(t, signed, price):
        rem = qi
        while abs(rem) > 1e-12 and book and np.sign(book[0][1]) != np.sign(rem):
            lot = book[0]
            m = min(abs(rem), abs(lot[1]))
            long_lot = lot[1] > 0
            pnl = m * ((pi - lot[2]) if long_lot else (lot[2] - pi))
            out.append((lot[0], ti, m, lot[2], pi, pnl))
            lot[1] -= np.sign(lot[1]) * m
            rem -= np.sign(rem) * m
            if abs(lot[1]) < 1e-12:
                book.popleft()
        if abs(rem) > 1e-12:
            book.append([ti, rem, pi])
    return pd.DataFrame(out, columns=["t_open", "t_close", "qty", "p_open", "p_close", "pnl"])


def round_trips(tp: Tape, mask: np.ndarray, members) -> dict:
    """Round trips of every member against the rest of the case, aggregated."""
    lots, vol = [], 0.0
    for m in members:
        sel = mask & ((tp.buyer == m) | (tp.seller == m))
        if not sel.any():
            continue
        sg = np.where(tp.buyer[sel] == m, tp.qty[sel], -tp.qty[sel])
        vol += tp.qty[sel].sum()
        r = fifo_round_trips(tp.t[sel], sg, tp.price[sel])
        r["acc"] = m
        lots.append(r)
    if not lots or vol == 0:
        return {}
    r = pd.concat(lots)
    if r.empty:
        return {"rt_matched_share": 0.0}
    hold = r.t_close - r.t_open
    bps = (r.p_close / r.p_open - 1) * 1e4
    w = r.qty
    pnl = {int(k): float(v) for k, v in r.groupby("acc").pnl.sum().items()}
    # realised P&L of each member relative to its traded quote volume in the case (bps)
    pnl_bps = {}
    for k, v in pnl.items():
        sel = mask & ((tp.buyer == k) | (tp.seller == k))
        qv = tp.quote[sel].sum()
        pnl_bps[k] = float(v / qv * 1e4) if qv else np.nan
    return {
        "rt_matched_share": float(2 * r.qty.sum() / vol),   # each lot uses an open and a close
        "rt_n": len(r),
        "rt_median_hold_s": float(np.median(hold)),
        "rt_median_abs_bps": float(np.median(np.abs(bps))),
        "rt_wavg_bps": float(np.average(bps, weights=w)),
        "rt_pnl_quote_by_member": pnl,
        "rt_pnl_bps_by_member": pnl_bps,
        "rt_median_abs_member_pnl_bps": float(np.median(np.abs(list(pnl_bps.values())))) if pnl_bps else np.nan,
    }


# -------------------------------------------------------------------------- timing
def timing(tp: Tape, mask: np.ndarray) -> dict:
    o, first = np.unique(tp.order[mask], return_index=True)
    ts = np.sort(tp.t[mask][first])
    out = {"orders": len(o)}
    if len(ts) >= 3:
        d = np.diff(ts)
        d = d[d > 0]
        out["interval_median_s"] = float(np.median(d)) if len(d) else np.nan
        out["interval_cv"] = float(np.std(d) / np.mean(d)) if len(d) else np.nan
    sec = np.floor(ts % 60).astype(int)
    out["modal_second_ratio"] = float(np.bincount(sec, minlength=60).max() / len(sec) * 60) if len(sec) else np.nan
    hod = np.bincount(tp.hod[mask], weights=tp.qty[mask], minlength=24)
    if hod.sum() > 0 and len(ts) >= 10:
        out["hod_corr_market"] = float(np.corrcoef(hod / hod.sum(), tp.market_hod)[0, 1])
    out["active_hours"] = int(len(np.unique(np.floor(ts / 3600))))
    out["first_trade"] = str(pd.to_datetime(ts.min(), unit="s")) if len(ts) else ""
    out["last_trade"] = str(pd.to_datetime(ts.max(), unit="s")) if len(ts) else ""
    return out


# --------------------------------------------------------------------------- price
def price_check(tp: Tape, mask: np.ndarray) -> dict:
    nc_t, nc_p = tp.t[~mask], tp.price[~mask]
    ct, cp = tp.t[mask], tp.price[mask]
    i = np.searchsorted(nc_t, ct, side="left") - 1
    j = np.searchsorted(nc_t, ct, side="right")
    ok = i >= 0
    dev = np.abs(cp[ok] / nc_p[i[ok]] - 1) * 1e4
    ok2 = ok & (j < len(nc_t))
    move = np.abs(nc_p[j[ok2]] / nc_p[i[ok2]] - 1) * 1e4
    return {
        "price_median_abs_dev_bps": float(np.median(dev)) if len(dev) else np.nan,
        "price_offmarket_share_50bps": float(np.mean(dev > 50)) if len(dev) else np.nan,
        "price_median_move_bps": float(np.median(move)) if len(move) else np.nan,
        "market_baseline_dev_bps": tp.base_dev_bps,
        "market_baseline_move_bps": tp.base_move_bps,
    }


# -------------------------------------------------------------------- flatness etc.
def member_nets(tp: Tape, mask: np.ndarray, members) -> dict:
    out = {}
    for m in members:
        sel = mask & ((tp.buyer == m) | (tp.seller == m))
        if sel.any():
            sg = np.where(tp.buyer[sel] == m, tp.qty[sel], -tp.qty[sel])
            out[int(m)] = abs(sg.sum()) / tp.qty[sel].sum()
    return out


def group_vs_market(tp: Tape, it: np.ndarray, im: np.ndarray, mem: np.ndarray) -> dict:
    """Net of the group as a whole against everyone outside it."""
    cross = it ^ im
    ib = np.isin(tp.buyer, mem)
    sg = np.where(ib[cross], tp.qty[cross], -tp.qty[cross])
    vol = tp.qty[cross].sum()
    return {"outside_qty": float(vol), "outside_net_ratio": float(abs(sg.sum()) / vol) if vol else np.nan}


def cycles3(tp: Tape, mask: np.ndarray, window: float, size_tol: float = 0.10) -> int:
    """Count A->B->C->A transfers (seller -> buyer) of similar size (within ±size_tol) within
    `window` seconds. Each starting trade is counted at most once.

    Second legs are looked up by seller and closing legs by (seller, buyer), so only trades that
    could continue the cycle are visited, instead of rescanning the whole window per first leg."""
    idx = np.flatnonzero(mask)
    if len(idx) < 3:
        return 0
    o = np.argsort(tp.t[idx], kind="stable")
    t, s, b, q = tp.t[idx][o], tp.seller[idx][o], tp.buyer[idx][o], tp.qty[idx][o]
    end = np.searchsorted(t, t + window, side="right")
    by_seller: dict = {}
    by_leg: dict = {}
    for n in range(len(t)):
        by_seller.setdefault(s[n], []).append(n)
        by_leg.setdefault((s[n], b[n]), []).append(n)
    by_seller = {k: np.asarray(v) for k, v in by_seller.items()}
    by_leg = {k: np.asarray(v) for k, v in by_leg.items()}

    n_hit = 0
    for k in range(len(t)):
        a, bb, qk, e = s[k], b[k], q[k], end[k]
        second = by_seller.get(bb)
        if second is None:
            continue
        lo, hi = np.searchsorted(second, k, side="right"), np.searchsorted(second, e, side="left")
        hit = False
        for l in second[lo:hi]:
            c = b[l]
            if c == a or c == bb or abs(q[l] / qk - 1) > size_tol:
                continue
            closing = by_leg.get((c, a))
            if closing is None:
                continue
            m0, m1 = np.searchsorted(closing, l, side="right"), np.searchsorted(closing, e, side="left")
            qm = q[closing[m0:m1]]
            if np.any(np.abs(qm / qk - 1) <= size_tol):
                hit = True
                break
        n_hit += hit
    return n_hit
