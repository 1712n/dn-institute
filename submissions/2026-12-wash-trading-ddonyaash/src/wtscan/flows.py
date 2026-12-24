"""Pairs of accounts whose position changes move against each other.

Each account's signed flow (bought minus sold, as taker or maker) is summed per minute. Two accounts that
never trade with each other but keep taking opposite sides of the market show a strongly negative
correlation. This is the pair version of the combined-flatness idea used for R1: a set whose joint
position is much steadier than each member's.
"""
import numpy as np
import pandas as pd


def minute_flows(df, min_trades):
    x = pd.concat([df[["ts", "buyer", "q"]].rename(columns={"buyer": "acc"}),
                   df[["ts", "seller", "q"]].rename(columns={"seller": "acc"}).assign(q=lambda d: -d["q"])])
    n = x.groupby("acc").size()
    x = x[x["acc"].isin(n[n >= min_trades].index)]
    x["m"] = x["ts"].dt.floor("1min")
    full = pd.date_range(df["ts"].min().floor("1min"), df["ts"].max().floor("1min"), freq="1min")
    return x.pivot_table(index="m", columns="acc", values="q", aggfunc="sum", fill_value=0).reindex(full, fill_value=0)


def prepare(F, clip, trend_minutes):
    """Put accounts on one scale and remove slow direction trends.

    Flow is divided by the account's median absolute flow in active minutes and clipped at +-clip, so a few huge
    minutes cannot drive a correlation. A centred rolling mean over trend_minutes is subtracted, so a bot that
    buys for hours and one that sells for hours do not look linked just because they are active at the same time.
    Inactive minutes stay at zero.
    """
    V = F.values.astype(float)
    act = V != 0
    scale = np.array([np.median(np.abs(c[c != 0])) for c in V.T])
    X = np.clip(V / scale, -clip, clip)
    trend = pd.DataFrame(X).rolling(trend_minutes, center=True, min_periods=1).mean().values
    return (X - trend) * act, act


def _corr(X, act, mask, min_shared, coactive=False):
    """Pearson correlation of every pair of prepared minute series.

    Default: over the whole week, with zeros in inactive minutes. The products, and so the covariance, come
    only from minutes in which both accounts trade; the zeros set each account's own scale.
    coactive=True: over the minutes in which both accounts are active only, from matrix products
    (n = A'A, sum x = X'A, sum x^2 = (X^2)'A, sum xy = X'X). Reported as a check.
    """
    A = act.astype(float)
    S = A.T @ A
    if coactive:
        sx = X.T @ A
        sxx = (X * X).T @ A
        sxy = X.T @ X
        with np.errstate(invalid="ignore", divide="ignore"):
            C = (S * sxy - sx * sx.T) / np.sqrt((S * sxx - sx ** 2) * (S * sxx.T - sx.T ** 2))
    else:
        C = np.corrcoef(X.T)
    C[(S < min_shared) | mask | ~np.isfinite(C)] = np.nan
    np.fill_diagonal(C, np.nan)
    return C, S


def direct_mask(df, ids):
    pos = {a: i for i, a in enumerate(ids)}
    m = np.zeros((len(ids), len(ids)), bool)
    t = df[df["buyer"].isin(pos) & df["seller"].isin(pos)][["buyer", "seller"]].drop_duplicates()
    m[t["buyer"].map(pos), t["seller"].map(pos)] = True
    return m | m.T


def pair_correlations(X, act, ids, mask, min_shared, top, coactive=False):
    """Most negative correlations among pairs with no direct trades and at least min_shared common active minutes."""
    C, S = _corr(X, act, mask, min_shared, coactive)
    iu = np.triu_indices_from(C, 1)
    c, s = C[iu], S[iu]
    ok = np.isfinite(c)
    order = np.argsort(c[ok])[:top]
    return pd.DataFrame({"a": ids[iu[0][ok][order]].astype(int), "b": ids[iu[1][ok][order]].astype(int),
                         "corr": c[ok][order].round(4), "shared_minutes": s[ok][order].astype(int)}), int(ok.sum())


def shift_null(X, act, min_shared, rng, n_runs, coactive=False, mask=None):
    """Roll every account's prepared series by its own random offset; record the most negative pair correlation.
    mask: the same direct-trade exclusion as the real screen, so both search the same family of pairs."""
    T, n = X.shape
    cols = np.arange(n)[None, :]
    none = np.zeros((n, n), bool) if mask is None else mask
    out = np.empty(n_runs)
    for k in range(n_runs):
        idx = (np.arange(T)[:, None] - rng.integers(0, T, n)[None, :]) % T
        C, _ = _corr(X[idx, cols], act[idx, cols], none, min_shared, coactive)
        out[k] = np.nanmin(C)
    return out


def lag_profile(df, a, b, max_lag):
    """Correlation of a's per-second signed flow at t with b's at t + lag, for lag in -max_lag..max_lag."""
    def sec(acc):
        s = pd.concat([df.loc[df["buyer"] == acc, ["ts", "q"]], df.loc[df["seller"] == acc, ["ts", "q"]].assign(q=lambda d: -d["q"])])
        return s.groupby(s["ts"].dt.floor("1s"))["q"].sum()
    idx = pd.date_range(df["ts"].min().floor("1s"), df["ts"].max().floor("1s"), freq="1s")
    x = sec(a).reindex(idx, fill_value=0).values
    y = sec(b).reindex(idx, fill_value=0).values
    rows = []
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            r = np.corrcoef(x[: len(x) - lag], y[lag:])[0, 1]
        else:
            r = np.corrcoef(x[-lag:], y[: len(y) + lag])[0, 1]
        rows.append({"lag_s": lag, "corr": round(float(r), 4)})
    return pd.DataFrame(rows)
