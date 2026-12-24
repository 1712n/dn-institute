"""Observed and expected pair matrices under random matching inside (5-minute bin, taker side) cells."""
import numpy as np
import pandas as pd
import scipy.sparse as sp


def add_cells(df, minutes):
    # bin index from timedeltas, so it does not depend on whether pandas parses ns or us timestamps
    step = pd.Timedelta(minutes=minutes)
    start = df["ts"].min().floor(step)
    b = ((df["ts"].dt.floor(step) - start) // step).astype("int64")
    df["cell"] = b * 2 + (df["taker_side"] == "BUY").astype(int)
    return df


def universe(df, min_trades):
    n = pd.concat([df["user_taker_id"], df["user_maker_id"]]).value_counts()
    U = np.sort(n[n >= min_trades].index.values)
    return U, pd.Series(np.arange(len(U)), index=U)


class PairMatrices:
    """O = observed, E = expected; *_q for base volume, *_n for trade counts. Symmetric (undirected)."""

    def __init__(self, df, U, ix):
        self.U, self.ix = U, ix
        n, nc = len(U), int(df["cell"].max()) + 1
        ti, mi = df["user_taker_id"].map(ix), df["user_maker_id"].map(ix)
        okt, okm = ti.notna().values, mi.notna().values
        self.E_q = self._expected(df, ti, mi, okt, okm, df["q"].values, n, nc)
        self.E_n = self._expected(df, ti, mi, okt, okm, np.ones(len(df)), n, nc)
        self.O_q = self.observed(ti, mi, df["q"].values, n)
        self.O_n = self.observed(ti, mi, np.ones(len(df)), n)
        # volume each embedded account trades with accounts outside the universe (not in O_q)
        q = df["q"].values
        out_t = np.bincount(ti[okt & ~okm].astype(int), q[okt & ~okm], n)
        out_m = np.bincount(mi[okm & ~okt].astype(int), q[okm & ~okt], n)
        self.outside = out_t + out_m

    @staticmethod
    def _expected(df, ti, mi, okt, okm, w, n, nc):
        """Expected taker-maker volume when a taker's flow in a cell is split over that cell's makers in
        proportion to their maker volume. The venue has no self-trades, so a taker is never matched to
        itself: its own maker volume is removed from the cell total before splitting, and the diagonal is 0."""
        cell = df["cell"].values
        T = sp.csr_matrix((w[okt], (ti[okt].astype(int), cell[okt])), shape=(n, nc)).tocoo()
        M = sp.csr_matrix((w[okm], (mi[okm].astype(int), cell[okm])), shape=(n, nc))
        tot = np.bincount(cell, weights=w, minlength=nc)
        own = np.asarray(M[T.row, T.col]).ravel()
        avail = tot[T.col] - own
        share = np.where(avail > 0, T.data / np.where(avail > 0, avail, 1), 0.0)
        Tn = sp.csr_matrix((share, (T.row, T.col)), shape=(n, nc))
        E = (Tn @ M.T).toarray()
        np.fill_diagonal(E, 0.0)
        return E + E.T

    @staticmethod
    def observed(ti, mi, w, n):
        ok = (ti.notna() & mi.notna()).values
        O = sp.csr_matrix((w[ok], (ti[ok].astype(int), mi[ok].astype(int))), shape=(n, n)).toarray()
        return O + O.T
