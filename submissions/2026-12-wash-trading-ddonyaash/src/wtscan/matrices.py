"""Observed and expected pair matrices under random matching inside (5-minute bin, taker side) cells."""
import numpy as np
import pandas as pd
import scipy.sparse as sp


def add_cells(df, minutes):
    b = df["ts"].dt.floor(f"{minutes}min").astype("int64") // (minutes * 60 * 10**9)
    df["cell"] = (b - b.min()) * 2 + (df["taker_side"] == "BUY").astype(int)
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

    @staticmethod
    def _expected(df, ti, mi, okt, okm, w, n, nc):
        cell = df["cell"].values
        T = sp.csr_matrix((w[okt], (ti[okt].astype(int), cell[okt])), shape=(n, nc))
        M = sp.csr_matrix((w[okm], (mi[okm].astype(int), cell[okm])), shape=(n, nc))
        tot = np.bincount(cell, weights=w, minlength=nc)
        E = (T @ (M @ sp.diags(1 / np.where(tot > 0, tot, 1))).T).toarray()
        return E + E.T

    @staticmethod
    def observed(ti, mi, w, n):
        ok = (ti.notna() & mi.notna()).values
        O = sp.csr_matrix((w[ok], (ti[ok].astype(int), mi[ok].astype(int))), shape=(n, n)).toarray()
        return O + O.T
