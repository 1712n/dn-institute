"""Permutation check of the event-level, 1-minute role-aware null.

Each draw shuffles the maker labels among the events of every (1-minute bucket, taker_side) stratum, while the
takers, the strata and every account's taker and maker event counts per stratum stay fixed, so the expected counts
E(u, v) are the same in every draw. Self-matches created by the shuffle are removed by swapping makers inside the
stratum; this repair makes the sampler approximately, not exactly, uniform over the valid assignments.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import sparse

from download_data import EXPECTED_SHA256, sha256_file
from run_investigation import BUCKET_SQL, T1_MIN_TRADES, build_base_table, compute_role_aware_pairs, sig6, tier1_screen

PERM_SEED = 1236
PERM_DRAWS = 1000
MAX_REPAIR_PASSES = 100


def shuffle_makers(stratum: np.ndarray, taker: np.ndarray, maker: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, int, int]:
    """Return (new_maker, n_swaps, n_strata_reverted). stratum, taker, maker are equal-length int64 arrays, one entry per event.
    For every stratum the multiset of new_maker equals the multiset of maker; new_maker[i] != taker[i] for all i;
    inputs are not modified. Input precondition: maker[i] != taker[i] for all i."""
    n = len(maker)
    if n == 0:
        return maker.copy(), 0, 0
    order = np.argsort(stratum, kind="stable")
    s, t, m0 = stratum[order], taker[order], maker[order]
    m = maker[np.lexsort((rng.random(n), stratum))]  # same stratum blocks as order, random order inside each
    first = np.r_[True, s[1:] != s[:-1]]
    start = np.flatnonzero(first)
    blk = np.cumsum(first) - 1
    size = np.diff(np.r_[start, n])
    n_swaps = 0
    for _ in range(MAX_REPAIR_PASSES):
        bad = np.flatnonzero(m == t)
        if len(bad) == 0:
            break
        j = start[blk[bad]] + (rng.random(len(bad)) * size[blk[bad]]).astype(np.int64)
        ok = (m[j] != t[bad]) & (m[bad] != t[j])
        i, j = bad[ok], j[ok]
        # a position may take part in one swap per pass, otherwise the stratum multiset would change
        _, inv, cnt = np.unique(np.r_[i, j], return_inverse=True, return_counts=True)
        keep = (cnt[inv[: len(i)]] == 1) & (cnt[inv[len(i):]] == 1)
        i, j = i[keep], j[keep]
        m[i], m[j] = m[j], m[i].copy()
        n_swaps += len(i)
    # a stratum the swaps could not repair keeps its observed makers, which have no self-match
    stuck = np.unique(blk[m == t])
    reset = np.isin(blk, stuck)
    m[reset] = m0[reset]
    new_maker = np.empty_like(maker)
    new_maker[order] = m
    return new_maker, int(n_swaps), len(stuck)


def pair_counts(taker: np.ndarray, maker: np.ndarray, n_acct: int) -> tuple[np.ndarray, np.ndarray]:
    """Sorted unordered pair keys (lo * n_acct + hi) and their event counts."""
    return np.unique(np.minimum(taker, maker) * n_acct + np.maximum(taker, maker), return_counts=True)


def run(csv_path: Path, out_dir: Path) -> None:
    con = duckdb.connect()
    con.execute("SET threads TO 1")
    build_base_table(con, csv_path)
    # one event per (taker, maker, ts_ms, taker_side), as unit="event" in compute_role_aware_pairs
    ev = con.execute(
        f"""
        WITH ev AS (
            SELECT {BUCKET_SQL['1min']} AS b, ts_ms, taker_side, taker, maker
            FROM trades GROUP BY ts, ts_ms, hr, taker_side, taker, maker, buyer, seller
        )
        SELECT DENSE_RANK() OVER (ORDER BY b, taker_side) - 1 AS s, taker, maker
        FROM ev ORDER BY s, ts_ms, taker, maker
        """
    ).df()
    stratum = ev["s"].to_numpy(np.int64)
    ids, idx = np.unique(np.r_[ev["taker"].to_numpy(np.int64), ev["maker"].to_numpy(np.int64)], return_inverse=True)
    n, n_acct, n_strata = len(ev), len(ids), int(stratum.max()) + 1
    taker, maker = idx[:n].astype(np.int64), idx[n:].astype(np.int64)

    # E(u, v) = C[u, v] + C[v, u] with C = X'M, X[s, u] = T_s(u) / (N_s - M_s(u)), zero where that denominator is not positive
    ones = np.ones(n)
    T = sparse.csr_matrix((ones, (stratum, taker)), shape=(n_strata, n_acct))
    M = sparse.csr_matrix((ones, (stratum, maker)), shape=(n_strata, n_acct))
    T.sum_duplicates()
    rows = np.repeat(np.arange(n_strata), np.diff(T.indptr))
    den = np.bincount(stratum, minlength=n_strata)[rows] - np.asarray(M[rows, T.indices]).ravel()
    X = sparse.csr_matrix((np.where(den > 0, T.data / np.where(den > 0, den, 1), 0.0), T.indices, T.indptr), shape=T.shape)
    C = (X.T @ M).tocsr()

    def expected(keys: np.ndarray) -> np.ndarray:
        u, v = np.divmod(keys, n_acct)
        return np.asarray(C[u, v]).ravel() + np.asarray(C[v, u]).ravel()

    def acct_key(u, v) -> np.ndarray:
        a, b = np.searchsorted(ids, np.asarray(u, dtype=np.int64)), np.searchsorted(ids, np.asarray(v, dtype=np.int64))
        return np.minimum(a, b) * n_acct + np.maximum(a, b)

    def pair_name(key) -> str:
        u, v = divmod(int(key), n_acct)
        return f"{ids[u]}-{ids[v]}"

    obs_keys, obs_cnt = pair_counts(taker, maker, n_acct)
    obs_e = expected(obs_keys)
    ref = compute_role_aware_pairs(con, min_trades=T1_MIN_TRADES, unit="event", bucket="1min")
    pos = np.searchsorted(obs_keys, acct_key(ref["u"], ref["v"]))
    assert np.array_equal(obs_cnt[pos], ref["obs_trades"].to_numpy()), "event counts differ from compute_role_aware_pairs"
    assert np.allclose(obs_e[pos], ref["exp_trades"].to_numpy(), rtol=1e-9, atol=0.0), "E differs from compute_role_aware_pairs"
    assert int((obs_cnt >= T1_MIN_TRADES).sum()) == len(ref)

    t1_edges, _ = tier1_screen(compute_role_aware_pairs(con, min_trades=5))
    t1_keys = np.sort(acct_key(t1_edges["u"], t1_edges["v"]))
    t1_pos = np.searchsorted(obs_keys, t1_keys)
    t1_obs = obs_cnt[t1_pos]
    t1_lift = t1_obs / obs_e[t1_pos]

    rng = np.random.default_rng(PERM_SEED)
    stats, stat_keys, swaps, reverted = [], [], [], []
    t1_max = np.zeros(len(t1_keys), dtype=np.int64)
    for d in range(PERM_DRAWS):
        new_maker, n_sw, n_rv = shuffle_makers(stratum, taker, maker, rng)
        if d == 0:
            assert not (new_maker == taker).any()
            assert np.array_equal(np.sort(stratum * n_acct + new_maker), np.sort(stratum * n_acct + maker))
        keys, cnt = pair_counts(taker, new_maker, n_acct)
        big = cnt >= T1_MIN_TRADES
        lift = cnt[big] / expected(keys[big])
        k = int(np.argmax(lift))
        stats.append(lift[k])
        stat_keys.append(keys[big][k])
        p = np.minimum(np.searchsorted(keys, t1_keys), len(keys) - 1)
        t1_max = np.maximum(t1_max, np.where(keys[p] == t1_keys, cnt[p], 0))
        swaps.append(n_sw)
        reverted.append(n_rv)

    stats = np.array(stats)
    null_max = float(stats.max())
    t1_min = int(np.argmin(t1_lift))
    reach = int((stats >= t1_lift[t1_min]).sum())
    obs_big = obs_cnt >= T1_MIN_TRADES
    obs_lift = obs_cnt[obs_big] / obs_e[obs_big]
    above = obs_lift > null_max
    non_t1 = ~np.isin(obs_keys[obs_big], t1_keys)
    top = int(np.argmax(np.where(non_t1, obs_lift, -np.inf)))
    rows_out = {
        "perm_unit": "event",
        "perm_bucket": "1min",
        "perm_seed": PERM_SEED,
        "perm_draws": PERM_DRAWS,
        "perm_events": n,
        "perm_strata": n_strata,
        "perm_pairs_ge20_events_observed": int(obs_big.sum()),
        "perm_null_max_lift": round(null_max, 2),
        "perm_null_max_lift_median": round(float(np.median(stats)), 2),
        "perm_null_max_lift_pair": pair_name(stat_keys[int(np.argmax(stats))]),
        "perm_tier1_min_lift_observed": round(float(t1_lift[t1_min]), 2),
        "perm_tier1_min_lift_observed_pair": pair_name(t1_keys[t1_min]),
        "perm_draws_reaching_tier1_min": reach,
        "perm_familywise_p_upper": sig6((1 + reach) / (PERM_DRAWS + 1)),
        "perm_tier1_edges_count_matched_in_any_draw": int((t1_max >= t1_obs).sum()),
        "perm_observed_pairs_above_null_max": int(above.sum()),
        "perm_observed_non_tier1_pairs_above_null_max": int((above & non_t1).sum()),
        "perm_observed_non_tier1_top_pair": pair_name(obs_keys[obs_big][top]),
        "perm_observed_non_tier1_top_lift": round(float(obs_lift[top]), 2),
        "perm_mean_swaps_per_draw": round(float(np.mean(swaps)), 1),
        "perm_max_strata_reverted_per_draw": int(max(reverted)),
    }
    findings_dir = out_dir / "findings"
    findings_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"metric": k, "value": v} for k, v in rows_out.items()]).to_csv(
        findings_dir / "permutation_null.csv", index=False, lineterminator="\n"
    )


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Permutation check of the event-level, 1-minute null")
    parser.add_argument("--input", type=Path, default=root / "raw_data" / "xms-challenge-data.csv", help="Path to xms-challenge-data.csv")
    parser.add_argument("--out-dir", type=Path, default=root, help="Submission root directory")
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f"Dataset not found at {args.input}; pass --input")
    digest = sha256_file(args.input)
    if digest != EXPECTED_SHA256:
        raise RuntimeError(f"Unexpected input dataset SHA-256: {digest} != {EXPECTED_SHA256}")
    t0 = time.perf_counter()
    run(args.input, args.out_dir)
    print(f"permutation_null.csv written: {PERM_DRAWS} draws in {time.perf_counter() - t0:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
