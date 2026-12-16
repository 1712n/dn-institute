"""Deterministic wash trading surveillance pipeline for Issue #1236.

Reads xms-challenge-data.csv, runs dataset hygiene checks, fits an hourly
role-aware and side-aware (taker x maker x taker_side, STP-adjusted)
configuration null model across all 18,416 counterparty pairs with >= 5 trades,
identifies statistically anomalous clusters and behavioral flags, tests explicit
false-positive controls, runs sensitivity checks, and writes structured CSVs to
findings/.
"""

from __future__ import annotations

import argparse
import sys
from math import comb
from pathlib import Path

import duckdb
import networkx as nx
import numpy as np
import pandas as pd
from scipy.stats import poisson

from download_data import EXPECTED_SHA256, download_dataset, sha256_file

# Tier 1 screen gates
T1_MIN_LIFT = 25.0
T1_MIN_RECIPROCITY = 0.35
T1_MAX_Q = 1e-10
T1_MIN_TRADES = 20

# Control cohorts: chosen by inspection during exploration and fixed here (not discovered by this script).
TWAP_CONTROL_IDS = [1357, 9719, 4425, 3456, 7125, 2078]
MEGA_MM_CONTROL_IDS = [6233, 5914, 10416, 6994]
WHALE_SWEEP_IDS = [7936, 544, 9543, 679]
SMALL_CLIP_CONTROL_IDS = [10340, 5478, 8186, 1131]
FIXED_CLIP_CONTROL_IDS = [3234, 4022, 1878]

# Phase split for the top churn account, read off its tape during exploration and fixed here: its large sells begin
# right after this time, while a few one-token alternations continue past it. Everything else is computed.
CHURN_SPLIT_UTC = "2026-09-22 22:52:20"
CHURN_MAX_GAP_S = 5.0  # longest gap between two taker fills that still counts as a flip
GRID_S = 300  # clock grid tested for the 58/8240 pair
GRID_NEAR_S = 10.0  # "near the grid" band, +/- seconds
TIER1_LABEL = "Tier 1 - strongest wash-trading indicators"


def sig6(x: float) -> float:
    """x kept to 6 significant digits."""
    return float(f"{x:.5e}")


def bh_fdr(p_values: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg FDR adjusted q-values."""
    n = len(p_values)
    if n == 0:
        return np.array([], dtype=float)
    order = np.argsort(p_values)
    ranked = p_values[order]
    q_ranked = ranked * n / np.arange(1, n + 1)
    q_ranked = np.minimum.accumulate(q_ranked[::-1])[::-1]
    q_ranked = np.clip(q_ranked, 0.0, 1.0)
    q = np.empty(n, dtype=float)
    q[order] = q_ranked
    return q


def build_base_table(con: duckdb.DuckDBPyConnection, csv_path: Path, dedup: bool = False) -> None:
    src = str(csv_path).replace("\\", "/").replace("'", "''")
    if dedup:
        con.execute(
            f"""
            CREATE OR REPLACE TABLE trades AS
            WITH deduped AS (
                SELECT DISTINCT
                    time_exchange, price, base_amount, taker_side, user_taker_id, user_maker_id
                FROM read_csv_auto('{src}')
            )
            SELECT
                ROW_NUMBER() OVER (ORDER BY CAST(time_exchange AS TIMESTAMP), user_taker_id, user_maker_id, price, base_amount) AS tid,
                CAST(time_exchange AS TIMESTAMP) AS ts,
                EPOCH_MS(CAST(time_exchange AS TIMESTAMP)) AS ts_ms,
                DATE_TRUNC('hour', CAST(time_exchange AS TIMESTAMP)) AS hr,
                DATE_TRUNC('day', CAST(time_exchange AS TIMESTAMP)) AS day,
                CAST(price AS DOUBLE) AS price,
                CAST(base_amount AS DOUBLE) AS amt,
                CAST(price AS DOUBLE) * CAST(base_amount AS DOUBLE) AS notional,
                taker_side,
                CAST(user_taker_id AS BIGINT) AS taker,
                CAST(user_maker_id AS BIGINT) AS maker,
                CASE WHEN taker_side = 'BUY' THEN CAST(user_taker_id AS BIGINT) ELSE CAST(user_maker_id AS BIGINT) END AS buyer,
                CASE WHEN taker_side = 'BUY' THEN CAST(user_maker_id AS BIGINT) ELSE CAST(user_taker_id AS BIGINT) END AS seller
            FROM deduped
            """
        )
    else:
        con.execute(
            f"""
            CREATE OR REPLACE TABLE trades AS
            SELECT
                ROW_NUMBER() OVER () AS tid,
                CAST(time_exchange AS TIMESTAMP) AS ts,
                EPOCH_MS(CAST(time_exchange AS TIMESTAMP)) AS ts_ms,
                DATE_TRUNC('hour', CAST(time_exchange AS TIMESTAMP)) AS hr,
                DATE_TRUNC('day', CAST(time_exchange AS TIMESTAMP)) AS day,
                CAST(price AS DOUBLE) AS price,
                CAST(base_amount AS DOUBLE) AS amt,
                CAST(price AS DOUBLE) * CAST(base_amount AS DOUBLE) AS notional,
                taker_side,
                CAST(user_taker_id AS BIGINT) AS taker,
                CAST(user_maker_id AS BIGINT) AS maker,
                CASE WHEN taker_side = 'BUY' THEN CAST(user_taker_id AS BIGINT) ELSE CAST(user_maker_id AS BIGINT) END AS buyer,
                CASE WHEN taker_side = 'BUY' THEN CAST(user_maker_id AS BIGINT) ELSE CAST(user_taker_id AS BIGINT) END AS seller
            FROM read_csv_auto('{src}')
            """
        )


BUCKET_SQL = {
    "hour": "hr",
    "5min": "TIME_BUCKET(INTERVAL 5 MINUTE, ts)",
    "1min": "DATE_TRUNC('minute', ts)",
}


def compute_role_aware_pairs(
    con: duckdb.DuckDBPyConnection, min_trades: int = 5, unit: str = "fill", bucket: str = "hour"
) -> pd.DataFrame:
    """Compute role-aware & side-aware STP-adjusted null expectations for all pairs.

    unit "fill" counts one observation per tape row; "event" counts one per (taker, maker, ts_ms, taker_side)
    with notional and amt summed. bucket sets the time stratum of the null margins.
    """
    if bucket not in BUCKET_SQL:
        raise ValueError(f"unknown bucket {bucket!r}")
    if unit == "fill":
        src = f"SELECT ts, ts_ms, hr, {BUCKET_SQL[bucket]} AS b, taker_side, taker, maker, buyer, seller, amt, notional FROM trades"
    elif unit == "event":
        src = f"""SELECT ts, ts_ms, hr, {BUCKET_SQL[bucket]} AS b, taker_side, taker, maker, buyer, seller,
                         SUM(amt) AS amt, SUM(notional) AS notional
                  FROM trades GROUP BY ts, ts_ms, hr, taker_side, taker, maker, buyer, seller"""
    else:
        raise ValueError(f"unknown unit {unit!r}")
    # Both joins give the same sums; the full cross join keeps the hourly values bit-identical to earlier runs,
    # the active-strata join keeps the finer buckets fast (only strata where u trades can add a non-zero term).
    if bucket == "hour":
        strata_join = "JOIN hs_tot t ON TRUE"
    else:
        strata_join = "JOIN act a ON a.uid = p.u JOIN hs_tot t ON t.b = a.b AND t.taker_side = a.taker_side"
    df = con.execute(
        f"""
        WITH src AS ({src}),
        legs AS (
            SELECT buyer AS uid, notional FROM src
            UNION ALL
            SELECT seller AS uid, notional FROM src
        ),
        acct_vol AS (
            SELECT uid, SUM(notional) AS gross_vol, COUNT(*) AS gross_legs
            FROM legs GROUP BY 1
        ),
        hs_tot AS (
            SELECT b, taker_side, COUNT(*) AS n_tot, SUM(notional) AS v_tot
            FROM src GROUP BY 1, 2
        ),
        hs_t AS (
            SELECT b, taker_side, taker AS uid, COUNT(*) AS tn, SUM(notional) AS tv
            FROM src GROUP BY 1, 2, 3
        ),
        hs_m AS (
            SELECT b, taker_side, maker AS uid, COUNT(*) AS mn, SUM(notional) AS mv
            FROM src GROUP BY 1, 2, 3
        ),
        -- strata where an account is active in either role; only these can contribute to its pairs
        act AS (
            SELECT b, taker_side, uid FROM hs_t
            UNION
            SELECT b, taker_side, uid FROM hs_m
        ),
        pair_obs AS (
            SELECT
                LEAST(taker, maker) AS u,
                GREATEST(taker, maker) AS v,
                COUNT(*) AS obs_trades,
                COUNT(DISTINCT ts_ms) AS distinct_ms,
                COUNT(DISTINCT hr) AS shared_hrs,
                SUM(notional) AS obs_vol,
                SUM(amt) AS obs_base,
                SUM(CASE WHEN buyer < seller THEN notional ELSE 0 END) AS u_buys_v_vol,
                SUM(CASE WHEN buyer > seller THEN notional ELSE 0 END) AS v_buys_u_vol,
                SUM(CASE WHEN buyer < seller THEN 1 ELSE 0 END) AS u_buys_v_n,
                SUM(CASE WHEN buyer > seller THEN 1 ELSE 0 END) AS v_buys_u_n,
                SUM(CASE WHEN taker < maker THEN 1 ELSE 0 END) AS u_taker_n,
                SUM(CASE WHEN taker > maker THEN 1 ELSE 0 END) AS v_taker_n,
                MIN(ts) AS first_ts,
                MAX(ts) AS last_ts
            FROM src
            GROUP BY 1, 2
            HAVING COUNT(*) >= {min_trades}
        ),
        pair_exp AS (
            SELECT
                p.u,
                p.v,
                SUM(
                    CASE WHEN t.n_tot > COALESCE(mu.mn, 0)
                         THEN COALESCE(tu.tn, 0) * COALESCE(mv.mn, 0) / CAST(t.n_tot - COALESCE(mu.mn, 0) AS DOUBLE)
                         ELSE 0.0 END
                  + CASE WHEN t.n_tot > COALESCE(mv.mn, 0)
                         THEN COALESCE(tv.tn, 0) * COALESCE(mu.mn, 0) / CAST(t.n_tot - COALESCE(mv.mn, 0) AS DOUBLE)
                         ELSE 0.0 END
                ) AS exp_trades,
                SUM(
                    CASE WHEN t.v_tot > COALESCE(mu.mv, 0)
                         THEN COALESCE(tu.tv, 0) * COALESCE(mv.mv, 0) / (t.v_tot - COALESCE(mu.mv, 0))
                         ELSE 0.0 END
                  + CASE WHEN t.v_tot > COALESCE(mv.mv, 0)
                         THEN COALESCE(tv.tv, 0) * COALESCE(mu.mv, 0) / (t.v_tot - COALESCE(mv.mv, 0))
                         ELSE 0.0 END
                ) AS exp_vol
            FROM pair_obs p
            {strata_join}
            LEFT JOIN hs_t tu ON tu.b = t.b AND tu.taker_side = t.taker_side AND tu.uid = p.u
            LEFT JOIN hs_m mu ON mu.b = t.b AND mu.taker_side = t.taker_side AND mu.uid = p.u
            LEFT JOIN hs_t tv ON tv.b = t.b AND tv.taker_side = t.taker_side AND tv.uid = p.v
            LEFT JOIN hs_m mv ON mv.b = t.b AND mv.taker_side = t.taker_side AND mv.uid = p.v
            WHERE (COALESCE(tu.tn, 0) > 0 AND COALESCE(mv.mn, 0) > 0)
               OR (COALESCE(tv.tn, 0) > 0 AND COALESCE(mu.mn, 0) > 0)
            GROUP BY 1, 2
        )
        SELECT
            p.u,
            p.v,
            p.obs_trades,
            p.distinct_ms,
            p.shared_hrs,
            p.obs_vol,
            p.obs_base,
            p.u_buys_v_vol,
            p.v_buys_u_vol,
            p.u_buys_v_n,
            p.v_buys_u_n,
            p.u_taker_n,
            p.v_taker_n,
            LEAST(p.u_buys_v_vol, p.v_buys_u_vol) / NULLIF(GREATEST(p.u_buys_v_vol, p.v_buys_u_vol), 0.0) AS reciprocity,
            100.0 * p.obs_vol / au.gross_vol AS pct_of_u_vol,
            100.0 * p.obs_vol / av.gross_vol AS pct_of_v_vol,
            e.exp_trades,
            p.obs_trades / NULLIF(e.exp_trades, 0.0) AS trade_lift,
            e.exp_vol,
            p.obs_vol / NULLIF(e.exp_vol, 0.0) AS vol_lift,
            p.first_ts,
            p.last_ts
        FROM pair_obs p
        JOIN pair_exp e ON e.u = p.u AND e.v = p.v
        JOIN acct_vol au ON au.uid = p.u
        JOIN acct_vol av ON av.uid = p.v
        ORDER BY p.u, p.v
        """
    ).df()

    # Exact upper-tail Poisson p-values and BH-FDR q-values
    mu = np.maximum(df["exp_trades"].to_numpy(), 1e-12)
    df["p_value"] = poisson.sf(df["obs_trades"].to_numpy() - 1, mu)
    df["q_value"] = bh_fdr(df["p_value"].to_numpy())
    k = df["obs_trades"].to_numpy()
    log_p = poisson.logsf(k - 1, mu)
    deep = ~np.isfinite(log_p)
    if deep.any():
        # logsf underflows to -inf far in the tail (mu << k); there P(X >= k) = pmf(k) * (1 + mu/(k+1) + mu^2/((k+1)(k+2)) + ...)
        kd, md = k[deep], mu[deep]
        terms = np.cumprod(md[:, None] / (kd[:, None] + np.arange(1, 201)), axis=1)
        log_p[deep] = poisson.logpmf(kd, md) + np.log1p(terms.sum(axis=1))
    df["log10_p"] = log_p / np.log(10.0)
    df["reciprocity"] = df["reciprocity"].fillna(0.0)
    return df


def tier1_screen(
    pairs: pd.DataFrame,
    min_lift: float = T1_MIN_LIFT,
    min_reciprocity: float = T1_MIN_RECIPROCITY,
    max_q: float = T1_MAX_Q,
    min_trades: int = T1_MIN_TRADES,
) -> tuple[pd.DataFrame, list[list[int]]]:
    """Tier 1 edges (all four gates) and their connected components, largest first then smallest id."""
    edges = pairs[
        (pairs["trade_lift"] >= min_lift)
        & (pairs["reciprocity"] >= min_reciprocity)
        & (pairs["q_value"] < max_q)
        & (pairs["obs_trades"] >= min_trades)
    ].copy()
    G = nx.Graph()
    G.add_edges_from(zip(edges["u"].astype(int), edges["v"].astype(int)))
    comps = sorted((sorted(c) for c in nx.connected_components(G)), key=lambda c: (-len(c), c[0]))
    return edges, comps


def grid_offset_seconds(ts_ms, grid_s: int = 300) -> np.ndarray:
    """Signed seconds from the nearest grid mark, in [-grid_s/2, grid_s/2), millisecond precision."""
    half_ms = grid_s * 500
    return np.asarray(((np.asarray(ts_ms, dtype=np.int64) + half_ms) % (grid_s * 1000) - half_ms) / 1000.0)


def pair_net_position(con: duckdb.DuckDBPyConnection, a: int, b: int) -> tuple[float, float]:
    """(net cash of a, net base of a) over trades between a and b, from unrounded notional and amt."""
    cash, base = con.execute(
        """
        SELECT COALESCE(SUM(CASE WHEN buyer = $a THEN -notional ELSE 0.0 END
                          + CASE WHEN seller = $a THEN notional ELSE 0.0 END), 0.0),
               COALESCE(SUM(CASE WHEN buyer = $a THEN amt ELSE 0.0 END
                          - CASE WHEN seller = $a THEN amt ELSE 0.0 END), 0.0)
        FROM trades
        WHERE (buyer = $a AND seller = $b) OR (buyer = $b AND seller = $a)
        """,
        {"a": int(a), "b": int(b)},
    ).fetchone()
    return float(cash), float(base)


def find_churn_accounts(con: duckdb.DuckDBPyConnection, max_gap_s: float = 5.0) -> pd.DataFrame:
    """Per taker: fills whose previous taker fill (by ts_ms, tid) had the same amt, the opposite side, gap <= max_gap_s."""
    return con.execute(
        """
        WITH t AS (
            SELECT taker AS uid, ts_ms, amt, notional, taker_side,
                   LAG(taker_side) OVER w AS prev_side,
                   LAG(amt) OVER w AS prev_amt,
                   LAG(ts_ms) OVER w AS prev_ms
            FROM trades
            WINDOW w AS (PARTITION BY taker ORDER BY ts_ms, tid)
        ),
        f AS (
            SELECT *, (prev_side IS NOT NULL AND taker_side != prev_side AND amt = prev_amt
                       AND ts_ms - prev_ms <= $gap_ms) AS is_flip
            FROM t
        )
        SELECT uid, COUNT(*) AS taker_trades, SUM(is_flip::INT)::BIGINT AS flips,
               COALESCE(SUM(CASE WHEN is_flip THEN notional END), 0.0) AS flip_notional
        FROM f GROUP BY uid
        ORDER BY flips DESC, uid
        """,
        {"gap_ms": float(max_gap_s) * 1000.0},
    ).df()


def compute_all_accounts(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Compute full per-account surveillance profile across all 10,631 accounts."""
    return con.execute(
        """
        WITH end_px AS (
            SELECT price AS last_px FROM trades ORDER BY ts_ms DESC, tid DESC LIMIT 1
        ),
        legs AS (
            SELECT buyer AS uid, seller AS cp, 1 AS is_buy, CASE WHEN buyer = taker THEN 1 ELSE 0 END AS is_taker,
                   amt, notional, ts, ts_ms, hr
            FROM trades
            UNION ALL
            SELECT seller AS uid, buyer AS cp, 0 AS is_buy, CASE WHEN seller = taker THEN 1 ELSE 0 END AS is_taker,
                   amt, notional, ts, ts_ms, hr
            FROM trades
        ),
        cp_agg AS (
            SELECT uid, cp, SUM(notional) AS cp_vol,
                   SUM(CASE WHEN is_buy = 1 THEN notional ELSE 0 END) AS buy_from_cp,
                   SUM(CASE WHEN is_buy = 0 THEN notional ELSE 0 END) AS sell_to_cp
            FROM legs GROUP BY 1, 2
        ),
        cp_rank AS (
            SELECT uid, cp, cp_vol, buy_from_cp, sell_to_cp,
                   ROW_NUMBER() OVER (PARTITION BY uid ORDER BY cp_vol DESC) AS rn
            FROM cp_agg
        ),
        cp_sum AS (
            SELECT
                uid,
                COUNT(*) AS n_counterparties,
                MAX(CASE WHEN rn = 1 THEN cp END) AS top1_cp,
                MAX(CASE WHEN rn = 1 THEN cp_vol END) AS top1_cp_vol,
                SUM(CASE WHEN rn <= 3 THEN cp_vol ELSE 0 END) AS top3_cp_vol,
                SUM(cp_vol * cp_vol) / NULLIF(SUM(cp_vol) * SUM(cp_vol), 0.0) AS cp_hhi,
                SUM(LEAST(buy_from_cp, sell_to_cp) * 2.0) AS bilateral_recip_vol
            FROM cp_rank GROUP BY 1
        ),
        mkt_tot AS (
            SELECT SUM(notional) * 2.0 AS mkt_2side_vol FROM trades
        )
        SELECT
            l.uid,
            COUNT(*) AS legs,
            SUM(l.is_buy) AS buy_legs,
            COUNT(*) - SUM(l.is_buy) AS sell_legs,
            SUM(l.amt) AS gross_base,
            SUM(l.notional) AS gross_notional,
            100.0 * SUM(l.notional) / (SELECT mkt_2side_vol FROM mkt_tot) AS mkt_share_pct,
            -- every amt on the tape is a whole number of tenths, so net in integer tenths is exact
            SUM(CASE WHEN l.is_buy = 1 THEN 1 ELSE -1 END * CAST(ROUND(l.amt * 10) AS BIGINT)) / 10.0 AS net_base,
            ABS(SUM(CASE WHEN l.is_buy = 1 THEN l.amt ELSE -l.amt END)) / NULLIF(SUM(l.amt), 0.0) AS inv_ratio,
            SUM(CASE WHEN l.is_taker = 1 THEN l.notional ELSE 0.0 END) AS taker_notional,
            SUM(CASE WHEN l.is_taker = 0 THEN l.notional ELSE 0.0 END) AS maker_notional,
            100.0 * SUM(CASE WHEN l.is_taker = 1 THEN l.notional ELSE 0.0 END) / NULLIF(SUM(l.notional), 0.0) AS taker_vol_pct,
            c.n_counterparties,
            c.top1_cp,
            100.0 * c.top1_cp_vol / NULLIF(SUM(l.notional), 0.0) AS top1_cp_pct,
            100.0 * c.top3_cp_vol / NULLIF(SUM(l.notional), 0.0) AS top3_cp_pct,
            c.cp_hhi,
            100.0 * c.bilateral_recip_vol / NULLIF(SUM(l.notional), 0.0) AS bilateral_recip_pct,
            SUM(CASE WHEN l.is_buy = 0 THEN l.notional ELSE -l.notional END)
                + SUM(CASE WHEN l.is_buy = 1 THEN l.amt ELSE -l.amt END) * (SELECT last_px FROM end_px) AS mtm_pnl_gross,
            MEDIAN(l.amt) AS med_amt,
            AVG(l.amt) AS avg_amt,
            COUNT(DISTINCT l.hr) AS active_hrs,
            MIN(l.ts) AS first_ts,
            MAX(l.ts) AS last_ts
        FROM legs l
        JOIN cp_sum c ON c.uid = l.uid
        GROUP BY l.uid, c.n_counterparties, c.top1_cp, c.top1_cp_vol, c.top3_cp_vol, c.cp_hhi, c.bilateral_recip_vol
        ORDER BY l.uid
        """
    ).df()


def discover_clone_and_g10_cohorts(con: duckdb.DuckDBPyConnection) -> tuple[list[int], list[int], float]:
    """Programmatically recover the Clone-8 passive MM cohort, its mean pairwise hourly cosine, and the G10 synchronized fleet."""
    hr_mat = con.execute(
        """
        WITH legs AS (
            SELECT buyer AS uid, hr, notional FROM trades
            UNION ALL
            SELECT seller AS uid, hr, notional FROM trades
        ),
        big AS (
            SELECT uid FROM legs GROUP BY 1 HAVING COUNT(*) >= 300 AND SUM(notional) >= 50000
        )
        SELECT l.uid, CAST(EPOCH(l.hr) AS BIGINT) AS h_ep, SUM(l.notional) AS v
        FROM legs l JOIN big b USING (uid)
        GROUP BY 1, 2
        """
    ).df()
    piv = hr_mat.pivot(index="uid", columns="h_ep", values="v").fillna(0.0)
    uids = piv.index.to_numpy()
    X = piv.to_numpy()
    Xn = X / np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-12)
    sim = Xn @ Xn.T

    G_clone = nx.Graph()
    for i in range(len(uids)):
        for j in range(i + 1, len(uids)):
            if sim[i, j] >= 0.99:
                G_clone.add_edge(int(uids[i]), int(uids[j]), sim=float(sim[i, j]))
    clone_comps = sorted(nx.connected_components(G_clone), key=len, reverse=True)
    clone8 = sorted(list(clone_comps[0])) if clone_comps else []
    idx = np.flatnonzero(np.isin(uids, clone8))
    clone8_mean_cos = float(sim[np.ix_(idx, idx)][np.triu_indices(len(idx), 1)].mean()) if len(idx) > 1 else float("nan")

    core_nodes = sorted(sync_fleet_core(con).nodes())
    return clone8, core_nodes, clone8_mean_cos


def sync_fleet_core(con: duckdb.DuckDBPyConnection, min_co_ms: int = 200) -> nx.Graph:
    """8-core of the graph of takers that co-fire on >= min_co_ms distinct milliseconds."""
    co_df = con.execute(
        """
        WITH t AS (SELECT DISTINCT ts_ms, taker FROM trades)
        SELECT t1.taker AS u, t2.taker AS v, COUNT(*) AS co_ms
        FROM t t1
        JOIN t t2 ON t1.ts_ms = t2.ts_ms AND t1.taker < t2.taker
        GROUP BY 1, 2
        HAVING COUNT(*) >= $min_co_ms
        """,
        {"min_co_ms": int(min_co_ms)},
    ).df()
    G_sync = nx.Graph()
    G_sync.add_edges_from(zip(co_df["u"].astype(int), co_df["v"].astype(int)))
    return nx.k_core(G_sync, k=8)


def run_pipeline(csv_path: Path, out_dir: Path) -> dict:
    findings_dir = out_dir / "findings"
    findings_dir.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.execute("SET threads TO 1")
    build_base_table(con, csv_path, dedup=False)

    # 1. Dataset Overview & Hygiene
    ov = con.execute(
        """
        WITH users AS (
            SELECT taker AS u FROM trades UNION SELECT maker AS u FROM trades
        ),
        ord AS (
            SELECT ts_ms, LAG(ts_ms) OVER (ORDER BY tid) AS prev_ms FROM trades
        ),
        dups AS (
            SELECT COUNT(*) AS dup_groups, COALESCE(SUM(c - 1), 0) AS dup_extra_rows
            FROM (
                SELECT ts, price, amt, taker_side, taker, maker, COUNT(*) AS c
                FROM trades GROUP BY ALL HAVING COUNT(*) > 1
            )
        )
        SELECT
            COUNT(*) AS n_trades,
            MIN(ts) AS min_ts,
            MAX(ts) AS max_ts,
            COUNT(DISTINCT ts_ms) AS n_distinct_ts,
            MIN(price) AS min_price,
            MAX(price) AS max_price,
            AVG(price) AS mean_price,
            SUM(amt) AS total_base,
            SUM(notional) AS total_notional,
            SUM(CASE WHEN taker_side = 'BUY' THEN 1 ELSE 0 END) AS n_taker_buy,
            SUM(CASE WHEN taker_side = 'SELL' THEN 1 ELSE 0 END) AS n_taker_sell,
            SUM(CASE WHEN taker = maker THEN 1 ELSE 0 END) AS n_self_trades,
            COUNT(DISTINCT taker) AS n_unique_takers,
            COUNT(DISTINCT maker) AS n_unique_makers,
            (SELECT COUNT(*) FROM users) AS n_unique_accounts,
            (SELECT MIN(u) FROM users) AS min_account_id,
            (SELECT MAX(u) FROM users) AS max_account_id,
            SUM(CASE WHEN ts IS NULL OR price IS NULL OR amt IS NULL OR taker IS NULL OR maker IS NULL THEN 1 ELSE 0 END) AS n_nulls,
            SUM(CASE WHEN price <= 0 OR amt <= 0 THEN 1 ELSE 0 END) AS n_nonpositive,
            SUM(CASE WHEN ABS(amt * 10 - ROUND(amt * 10)) > 1e-6 THEN 1 ELSE 0 END) AS n_amt_not_tenths,
            (SELECT COUNT(*) FROM ord WHERE prev_ms IS NOT NULL AND ts_ms < prev_ms) AS n_out_of_order,
            (SELECT dup_groups FROM dups) AS exact_dup_groups,
            (SELECT dup_extra_rows FROM dups) AS exact_dup_extra_rows
        FROM trades
        """
    ).df().iloc[0].to_dict()
    assert int(ov["n_amt_not_tenths"]) == 0, "net_base in integer tenths needs every amt to be a multiple of 0.1"

    # 2. Compute Role-Aware Null Across All Pairs (>= 5 trades)
    pairs_df = compute_role_aware_pairs(con, min_trades=5)
    accts_df = compute_all_accounts(con)
    accts_map = accts_df.set_index("uid")

    # Tier 1 screen on the role-aware null (gates T1_*)
    t1_edges, t1_comps = tier1_screen(pairs_df)
    assert len(t1_comps) == 2, f"Expected 2 Tier 1 components, got {len(t1_comps)}: {t1_comps}"
    k10_ids = t1_comps[0]
    pair58_ids = t1_comps[1]
    assert len(k10_ids) == 10 and len(pair58_ids) == 2

    k10_set = set(k10_ids)
    p58_set = set(pair58_ids)
    p58_str = ",".join(map(str, pair58_ids))
    clone8_ids, g10_ids, clone8_mean_cos = discover_clone_and_g10_cohorts(con)
    clone8_set = set(clone8_ids)
    g10_set = set(g10_ids)

    # Tier 1 screen with one gate changed at a time, on the same headline pairs
    t1_keys = set(zip(t1_edges["u"], t1_edges["v"]))
    base_gates = {"min_lift": T1_MIN_LIFT, "min_reciprocity": T1_MIN_RECIPROCITY, "min_trades": T1_MIN_TRADES, "max_q": T1_MAX_Q}
    gate_rows = []
    for varied, gate, values in [
        ("base", "min_lift", [T1_MIN_LIFT]),
        ("min_trade_lift", "min_lift", [10.0, 15.0, 40.0]),
        ("min_reciprocity", "min_reciprocity", [0.0, 0.1, 0.2, 0.5]),
        ("min_trades", "min_trades", [5, 10, 30]),
        ("max_q", "max_q", [1e-5, 1e-20]),
    ]:
        for value in values:
            gates = {**base_gates, gate: value}
            g_edges, g_comps = tier1_screen(pairs_df, **gates)
            others = sorted(k for k in zip(g_edges["u"], g_edges["v"]) if k not in t1_keys)
            gate_rows.append({
                "gate_varied": varied,
                "min_trade_lift": gates["min_lift"],
                "min_reciprocity": gates["min_reciprocity"],
                "min_trades": gates["min_trades"],
                "max_q": gates["max_q"],
                "edges_passing": len(g_edges),
                "tier1_edges_kept": len(g_edges) - len(others),
                "other_pairs_admitted": len(others),
                "other_pairs": ";".join(f"{u}-{v}" for u, v in others),
                "component_sizes": ";".join(str(len(c)) for c in g_comps),
            })
    pd.DataFrame(gate_rows).to_csv(findings_dir / "gate_sensitivity.csv", index=False, lineterminator="\n")

    # Verify Core-3 inside K10 programmatically (edges with >= 2x median K10 pair trades)
    k10_pairs = pairs_df[pairs_df["u"].isin(k10_set) & pairs_df["v"].isin(k10_set)].copy()
    med_k10_n = float(k10_pairs["obs_trades"].median())
    core3_edges = k10_pairs[k10_pairs["obs_trades"] >= 2.0 * med_k10_n]
    core3_ids = sorted(list(set(core3_edges["u"]).union(set(core3_edges["v"]))))
    core3_set = set(core3_ids)

    # Label all pairs in pairs_df
    def label_pair(row: pd.Series) -> str:
        u, v = int(row["u"]), int(row["v"])
        if u in k10_set and v in k10_set:
            return "TIER1_K10_CORE3" if (u in core3_set and v in core3_set) else "TIER1_K10_MESH"
        if {u, v} == p58_set:
            return "TIER1_PAIR_58_8240"
        if u in g10_set and v in g10_set:
            return "TIER2_G10_SYNC_FLEET"
        if u in clone8_set and v in clone8_set:
            return "CONTROL_CLONE8_MM"
        if {u, v} & set(WHALE_SWEEP_IDS) and 7936 in {u, v}:
            return "CONTROL_WHALE_SWEEP_7936"
        if u in SMALL_CLIP_CONTROL_IDS and v in SMALL_CLIP_CONTROL_IDS:
            return "CONTROL_SMALL_CLIP_BIAS"
        if u in MEGA_MM_CONTROL_IDS or v in MEGA_MM_CONTROL_IDS:
            return "CONTROL_MEGA_MM_PAIR"
        return "BACKGROUND"

    pairs_df["category"] = pairs_df.apply(label_pair, axis=1)

    # 3. Deep metrics for K10
    k10_str = ",".join(map(str, k10_ids))
    k10_stats = con.execute(
        f"""
        WITH k_all AS (
            SELECT tid, ts, ts_ms, hr, day, price, amt, notional, taker_side, taker, maker, buyer, seller,
                   CASE WHEN taker IN ({k10_str}) AND maker IN ({k10_str}) THEN 'INTERNAL'
                        WHEN taker IN ({k10_str}) THEN 'K10_TAKER_EXT'
                        ELSE 'K10_MAKER_EXT' END AS role_type,
                   MAX(CASE WHEN taker IN ({k10_str}) AND maker IN ({k10_str}) THEN 1 ELSE 0 END)
                       OVER (PARTITION BY ts_ms, taker) AS same_ms_int
            FROM trades
            WHERE taker IN ({k10_str}) OR maker IN ({k10_str})
        ),
        ext_cum AS (
            SELECT
                ts_ms,
                tid,
                SUM(CASE WHEN buyer IN ({k10_str}) THEN amt ELSE -amt END) OVER (ORDER BY ts_ms, tid) AS cum_base,
                SUM(CASE WHEN buyer IN ({k10_str}) THEN -notional ELSE notional END) OVER (ORDER BY ts_ms, tid) AS cum_cash
            FROM trades
            WHERE (buyer IN ({k10_str})) != (seller IN ({k10_str}))
        ),
        hr_share AS (
            SELECT
                t.hr,
                SUM(CASE WHEN t.buyer IN ({k10_str}) AND t.seller IN ({k10_str}) THEN t.notional ELSE 0.0 END) / SUM(t.notional) AS int_share,
                SUM(CASE WHEN (t.buyer IN ({k10_str}) AND t.seller IN ({k10_str}))
                           OR (t.buyer IN ({p58_str}) AND t.seller IN ({p58_str}))
                         THEN t.notional ELSE 0.0 END) / SUM(t.notional) AS tier1_share
            FROM trades t GROUP BY 1
        )
        SELECT
            (SELECT COUNT(*) FROM k_all WHERE role_type = 'INTERNAL') AS int_trades,
            (SELECT SUM(notional) FROM k_all WHERE role_type = 'INTERNAL') AS int_notional,
            (SELECT SUM(amt) FROM k_all WHERE role_type = 'INTERNAL') AS int_base,
            (SELECT COUNT(*) FROM k_all WHERE role_type = 'K10_TAKER_EXT') AS taker_ext_trades,
            (SELECT SUM(notional) FROM k_all WHERE role_type = 'K10_TAKER_EXT') AS taker_ext_notional,
            (SELECT SUM(same_ms_int) FROM k_all WHERE role_type = 'K10_TAKER_EXT') AS taker_ext_same_ms_as_int,
            (SELECT COUNT(*) FROM k_all WHERE role_type = 'K10_MAKER_EXT') AS maker_ext_trades,
            (SELECT SUM(notional) FROM k_all WHERE role_type = 'K10_MAKER_EXT') AS maker_ext_notional,
            (SELECT MIN(cum_base) FROM ext_cum) AS min_cum_base,
            (SELECT MAX(cum_base) FROM ext_cum) AS max_cum_base,
            (SELECT AVG(ABS(cum_base)) FROM ext_cum) AS avg_abs_cum_base,
            (SELECT SUM(CASE WHEN buyer IN ({k10_str}) THEN amt ELSE -amt END) FROM trades WHERE (buyer IN ({k10_str})) != (seller IN ({k10_str}))) AS final_cum_base,
            (SELECT SUM(CASE WHEN buyer IN ({k10_str}) THEN -notional ELSE notional END) FROM trades WHERE (buyer IN ({k10_str})) != (seller IN ({k10_str}))) AS final_cash_pnl,
            (SELECT MAX(int_share) * 100.0 FROM hr_share) AS peak_hr_int_pct,
            (SELECT ARG_MAX(hr, int_share) FROM hr_share) AS peak_hr_ts,
            (SELECT MAX(tier1_share) * 100.0 FROM hr_share) AS peak_hr_tier1_pct,
            (SELECT ARG_MAX(hr, tier1_share) FROM hr_share) AS peak_hr_tier1_ts
        """
    ).df().iloc[0].to_dict()

    # Monte Carlo: how often do 10 accounts drawn with replacement from the pool of non-K10 accounts with
    # legs >= 300 and |net_base| >= 500 sum to within +/-0.1 token? Sums are taken in integer tenths.
    rng = np.random.default_rng(42)
    pool_net = accts_df[
        (~accts_df["uid"].isin(k10_set)) & (accts_df["legs"] >= 300) & (accts_df["net_base"].abs() >= 500)
    ]["net_base"].to_numpy()
    pool_tenths = np.rint(pool_net * 10).astype(np.int64)
    n_mc = 200_000
    draws = rng.choice(pool_tenths, size=(n_mc, 10), replace=True).sum(axis=1)
    k10_mc_zero_hits = int(np.sum(np.abs(draws) <= 1))
    k10_mc_within_10 = int(np.sum(np.abs(draws) <= 100))
    # Random-sign test keeping K10's own magnitudes: all 2^10 = 1,024 sign combinations, in integer tenths
    k10_mags = np.rint(np.abs(accts_map.loc[k10_ids, "net_base"].to_numpy()) * 10).astype(np.int64)
    sign_hits = 0
    for mask in range(1 << 10):
        signs = np.array([1 if (mask >> b) & 1 else -1 for b in range(10)])
        if abs(int(np.dot(signs, k10_mags))) <= 1:
            sign_hits += 1

    # Check K10 spillover sweep stats
    k10_spill = con.execute(
        f"""
        WITH sweep AS (
            SELECT ts_ms, taker, taker_side,
                   AVG(CASE WHEN maker IN ({k10_str}) THEN price END) AS int_px,
                   AVG(CASE WHEN maker NOT IN ({k10_str}) THEN price END) AS ext_px
            FROM trades
            WHERE taker IN ({k10_str})
            GROUP BY 1, 2, 3
            HAVING int_px IS NOT NULL AND ext_px IS NOT NULL
        )
        SELECT
            COUNT(*) AS n_spillover_sweeps,
            SUM(CASE WHEN (taker_side='BUY' AND int_px < ext_px) OR (taker_side='SELL' AND int_px > ext_px) THEN 1 ELSE 0 END) AS int_inside_ext,
            SUM(CASE WHEN int_px = ext_px THEN 1 ELSE 0 END) AS int_equal_ext,
            SUM(CASE WHEN (taker_side='BUY' AND int_px > ext_px) OR (taker_side='SELL' AND int_px < ext_px) THEN 1 ELSE 0 END) AS int_worse_ext
        FROM sweep
        """
    ).df().iloc[0].to_dict()

    # 4. Deep metrics for Pair {58, 8240}
    p58_trades = con.execute(
        f"""
        WITH mkt AS (
            SELECT tid, ts, ts_ms, day, price, amt, notional, taker_side, taker, maker, buyer, seller,
                   LAG(price) OVER (ORDER BY tid) AS prev_mkt_px,
                   LEAD(price) OVER (ORDER BY tid) AS next_mkt_px
            FROM trades
        ),
        p AS (
            SELECT *,
                   ROW_NUMBER() OVER (ORDER BY ts_ms, tid) AS seq_idx,
                   ts_ms - LAG(ts_ms) OVER (ORDER BY ts_ms, tid) AS dt_prev_ms,
                   LAG(amt) OVER (ORDER BY ts_ms, tid) AS prev_amt,
                   LAG(buyer) OVER (ORDER BY ts_ms, tid) AS prev_buyer
            FROM mkt
            WHERE buyer IN ({p58_str}) AND seller IN ({p58_str})
        )
        SELECT
            seq_idx,
            ts,
            day,
            price,
            amt AS base_amount,
            ROUND(notional, 4) AS notional,
            taker_side,
            taker AS user_taker_id,
            maker AS user_maker_id,
            buyer,
            seller,
            ROUND(dt_prev_ms / 1000.0, 3) AS dt_prev_s,
            ts_ms AS offset_from_5m_grid_s,
            CASE WHEN seq_idx % 2 = 0 AND amt = prev_amt AND buyer != prev_buyer THEN 1 ELSE 0 END AS is_exact_mirror_close,
            ROUND(ABS(price - (prev_mkt_px + next_mkt_px) / 2.0) / ((prev_mkt_px + next_mkt_px) / 2.0) * 10000.0, 2) AS px_dev_bps
        FROM p
        ORDER BY seq_idx
        """
    ).df()
    # the column was filled with ts_ms above; replace it with the signed offset from the nearest grid mark
    p58_trades["offset_from_5m_grid_s"] = grid_offset_seconds(p58_trades["offset_from_5m_grid_s"].to_numpy(), GRID_S)
    p58_trades.to_csv(findings_dir / "pair_58_8240_trades.csv", index=False, lineterminator="\n")

    p58_offsets = p58_trades["offset_from_5m_grid_s"]
    p58_within_10s = int((p58_offsets.abs() <= GRID_NEAR_S).sum())
    p58_within_12s = int((p58_offsets.abs() <= 12.0).sum())
    p58_mirror_pairs = int(p58_trades["is_exact_mirror_close"].sum())
    p58_net_58_cash, p58_net_58_base = pair_net_position(con, pair58_ids[0], pair58_ids[1])
    p58_row = pairs_df[pairs_df["category"] == "TIER1_PAIR_58_8240"].iloc[0]

    # 5. Deep metrics for Tier 2 candidates
    # 5a. Pair {5968, 7572}: chosen by inspection during exploration and fixed here (not discovered by this script)
    p5968_7572 = con.execute(
        """
        WITH legs AS (
            SELECT buyer AS uid, notional FROM trades WHERE buyer IN (5968, 7572)
            UNION ALL
            SELECT seller AS uid, notional FROM trades WHERE seller IN (5968, 7572)
        ),
        av AS (SELECT uid, SUM(notional) AS gv FROM legs GROUP BY 1),
        hs_tot AS (SELECT hr, taker_side, SUM(notional) AS hv FROM trades GROUP BY 1, 2),
        hs_t AS (SELECT hr, taker_side, taker AS uid, SUM(notional) AS tv FROM trades WHERE taker IN (5968,7572) GROUP BY 1, 2, 3),
        hs_m AS (SELECT hr, taker_side, maker AS uid, SUM(notional) AS mv FROM trades WHERE maker IN (5968,7572) GROUP BY 1, 2, 3),
        exp_v AS (
            SELECT SUM(
                COALESCE(tu.tv, 0) * COALESCE(mv.mv, 0) / (t.hv - COALESCE(mu.mv, 0))
              + COALESCE(tv.tv, 0) * COALESCE(mu.mv, 0) / (t.hv - COALESCE(mv.mv, 0))
            ) AS exp_vol
            FROM hs_tot t
            LEFT JOIN hs_t tu ON tu.hr=t.hr AND tu.taker_side=t.taker_side AND tu.uid=5968
            LEFT JOIN hs_m mu ON mu.hr=t.hr AND mu.taker_side=t.taker_side AND mu.uid=5968
            LEFT JOIN hs_t tv ON tv.hr=t.hr AND tv.taker_side=t.taker_side AND tv.uid=7572
            LEFT JOIN hs_m mv ON mv.hr=t.hr AND mv.taker_side=t.taker_side AND mv.uid=7572
            WHERE (COALESCE(tu.tv,0) > 0 AND COALESCE(mv.mv,0) > 0) OR (COALESCE(tv.tv,0) > 0 AND COALESCE(mu.mv,0) > 0)
        )
        SELECT
            COUNT(*) AS obs_trades,
            SUM(notional) AS obs_vol,
            SUM(CASE WHEN buyer = 5968 THEN notional ELSE 0 END) AS buy_5968_vol,
            SUM(CASE WHEN buyer = 7572 THEN notional ELSE 0 END) AS buy_7572_vol,
            (SELECT exp_vol FROM exp_v) AS exp_vol,
            SUM(notional) / (SELECT exp_vol FROM exp_v) AS role_vol_lift,
            100.0 * SUM(notional) / (SELECT gv FROM av WHERE uid = 5968) AS pct_of_5968,
            100.0 * SUM(notional) / (SELECT gv FROM av WHERE uid = 7572) AS pct_of_7572,
            MIN(ts) AS first_ts,
            MAX(ts) AS last_ts
        FROM trades
        WHERE (buyer = 5968 AND seller = 7572) OR (buyer = 7572 AND seller = 5968)
        """
    ).df().iloc[0].to_dict()
    # The pair's two largest fills (earlier first): other takers hitting the same maker at the same price in the
    # preceding 1,000 ms, and the far end of the taker's own sweep in that millisecond
    block_fills = con.execute(
        """
        WITH f AS (
            SELECT ts_ms, ts, price, amt, taker, maker, taker_side FROM trades
            WHERE (taker = 5968 AND maker = 7572) OR (taker = 7572 AND maker = 5968)
            ORDER BY amt DESC, ts_ms LIMIT 2
        )
        SELECT f.ts, f.price, f.amt, f.taker, f.maker,
               (SELECT COUNT(DISTINCT o.taker) FROM trades o
                 WHERE o.maker = f.maker AND o.taker != f.taker AND o.price = f.price
                   AND o.ts_ms >= f.ts_ms - 1000 AND o.ts_ms < f.ts_ms) AS other_takers_1s,
               (SELECT COALESCE(SUM(o.amt), 0.0) FROM trades o
                 WHERE o.maker = f.maker AND o.taker != f.taker AND o.price = f.price
                   AND o.ts_ms >= f.ts_ms - 1000 AND o.ts_ms < f.ts_ms) AS other_tokens_1s,
               (SELECT CASE WHEN f.taker_side = 'SELL' THEN MIN(s.price) ELSE MAX(s.price) END FROM trades s
                 WHERE s.taker = f.taker AND s.ts_ms = f.ts_ms) AS sweep_far_px
        FROM f ORDER BY f.ts_ms
        """
    ).df()

    # 5b. Single-account churn, found by find_churn_accounts (top two accounts by exact-size taker flips)
    churn_df = find_churn_accounts(con, CHURN_MAX_GAP_S)
    churn_uid, micro_uid = (int(x) for x in churn_df["uid"].iloc[:2])
    a5487_stats = con.execute(
        f"""
        WITH t AS (
            SELECT ts, ts_ms, price, amt, notional, taker_side, taker, maker,
                   LAG(taker_side) OVER (ORDER BY ts_ms, tid) AS prev_side,
                   LAG(ts_ms) OVER (ORDER BY ts_ms, tid) AS prev_ms,
                   LAG(amt) OVER (ORDER BY ts_ms, tid) AS prev_amt,
                   CASE WHEN ts < '{CHURN_SPLIT_UTC}' THEN 'CHURN' ELSE 'DUMP' END AS phase
            FROM trades WHERE taker = {churn_uid} OR maker = {churn_uid}
        )
        SELECT
            COUNT(*) AS total_trades,
            SUM(CASE WHEN phase = 'CHURN' THEN 1 ELSE 0 END) AS churn_trades,
            SUM(CASE WHEN phase = 'CHURN' AND taker_side = 'BUY' THEN amt ELSE 0 END) AS churn_buy_amt,
            SUM(CASE WHEN phase = 'CHURN' AND taker_side = 'SELL' THEN amt ELSE 0 END) AS churn_sell_amt,
            SUM(CASE WHEN phase = 'CHURN' THEN notional ELSE 0 END) AS churn_notional,
            SUM(CASE WHEN phase = 'CHURN' THEN CASE WHEN taker_side = 'SELL' THEN notional ELSE -notional END ELSE 0 END) AS churn_cashflow,
            SUM(CASE WHEN prev_side IS NOT NULL AND taker_side != prev_side AND (ts_ms - prev_ms) <= {CHURN_MAX_GAP_S * 1000} THEN 1 ELSE 0 END) AS flips_5s,
            SUM(CASE WHEN prev_side IS NOT NULL AND taker_side != prev_side AND (ts_ms - prev_ms) <= {CHURN_MAX_GAP_S * 1000} AND amt = prev_amt THEN 1 ELSE 0 END) AS exact_flips_5s,
            SUM(CASE WHEN phase = 'DUMP' AND taker_side = 'SELL' THEN amt ELSE 0 END) AS dump_sell_amt,
            SUM(CASE WHEN phase = 'DUMP' AND taker_side = 'SELL' THEN notional ELSE 0 END) AS dump_sell_notional,
            MAX(CASE WHEN phase = 'CHURN' THEN ts_ms END) AS churn_end_ms,
            MIN(CASE WHEN phase = 'DUMP' THEN ts_ms END) AS dump_start_ms
        FROM t
        """
    ).df().iloc[0].to_dict()

    def split_at_largest_gap(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        cut = int(np.argmax(df["ts_ms"].diff().fillna(-1).to_numpy()))
        return df.iloc[:cut], df.iloc[cut:]

    c_tr = con.execute(
        f"""
        SELECT ts, ts_ms, price, amt, taker_side, maker,
               (LAG(taker_side) OVER w != taker_side AND LAG(amt) OVER w = amt AND ts_ms - LAG(ts_ms) OVER w <= {CHURN_MAX_GAP_S * 1000}) AS is_flip,
               ts_ms - LAG(ts_ms) OVER w AS gap_ms
        FROM trades WHERE taker = {churn_uid}
        WINDOW w AS (ORDER BY ts_ms, tid)
        ORDER BY ts_ms, tid
        """
    ).df()
    c_tr["is_flip"] = c_tr["is_flip"].fillna(False).astype(bool)
    c_churn = c_tr[c_tr["ts"] < pd.Timestamp(CHURN_SPLIT_UTC)]
    c_after = c_tr[c_tr["ts"] >= pd.Timestamp(CHURN_SPLIT_UTC)]
    c_burst = split_at_largest_gap(c_churn)[1]
    c_sells = c_after[c_after["taker_side"] == "SELL"]
    c_sells1, c_sells2 = split_at_largest_gap(c_sells)
    c_buys = c_after[c_after["taker_side"] == "BUY"]
    churn_detail = {
        "start": c_churn["ts"].min(),
        "end": c_churn["ts"].max(),
        "span_min": (c_churn["ts_ms"].max() - c_churn["ts_ms"].min()) / 60000.0,
        "burst_trades": len(c_burst),
        "burst_start": c_burst["ts"].min(),
        "makers_churn": int(c_churn["maker"].nunique()),
        "makers_week": int(c_tr["maker"].nunique()),
        "flips_week": int(c_tr["is_flip"].sum()),
        "flips_churn": int(c_churn["is_flip"].sum()),
        "median_flip_gap_s": float(c_churn.loc[c_churn["is_flip"], "gap_ms"].median()) / 1000.0,
        "med_amt": float(c_churn["amt"].median()),
        "churn_px_lo": float(c_churn["price"].min()),
        "churn_px_hi": float(c_churn["price"].max()),
        "dump_px_lo": float(c_sells["price"].min()),
        "dump_px_hi": float(c_sells["price"].max()),
        "sells1_amt": float(c_sells1["amt"].sum()),
        "sells1_start": c_sells1["ts"].min(),
        "sells1_end": c_sells1["ts"].max(),
        "sells2_amt": float(c_sells2["amt"].sum()),
        "sells2_start": c_sells2["ts"].min(),
        "sells2_end": c_sells2["ts"].max(),
        "buys_after_n": len(c_buys),
        "buys_after_amt": float(c_buys["amt"].sum()),
        "last_ts": c_tr["ts"].max(),
    }

    # 5b'. Second churn account: its busiest day and its week
    micro_day = con.execute(
        f"""
        SELECT CAST(ts AS DATE) AS d, COUNT(*) AS n, SUM(notional) AS v,
               (MAX(ts_ms) - MIN(ts_ms)) / 60000.0 AS span_min, MEDIAN(amt) AS med_amt
        FROM trades WHERE taker = {micro_uid} OR maker = {micro_uid}
        GROUP BY 1 ORDER BY n DESC, d LIMIT 1
        """
    ).df().iloc[0].to_dict()
    micro_flips = int(churn_df["flips"].iloc[1])

    # 5c. G10 synchronized bot fleet stats
    g10_str = ",".join(map(str, g10_ids))
    g10_pairs = pairs_df[pairs_df["u"].isin(g10_set) & pairs_df["v"].isin(g10_set)]
    g10_co = con.execute(
        f"""
        WITH t AS (SELECT DISTINCT ts_ms, taker, taker_side FROM trades WHERE taker IN ({g10_str})),
        p AS (
            SELECT t1.taker AS u, t2.taker AS v, CASE WHEN t1.taker_side = t2.taker_side THEN 1 ELSE 0 END AS same_side
            FROM t t1 JOIN t t2 ON t1.ts_ms = t2.ts_ms AND t1.taker < t2.taker
        )
        SELECT COUNT(*) AS co_pairs, SUM(same_side) AS same_side_n,
               100.0 * SUM(same_side) / COUNT(*) AS pct_same_side
        FROM p
        """
    ).df().iloc[0].to_dict()
    g10_totals = con.execute(
        f"""
        WITH legs AS (
            SELECT buyer AS uid, seller AS cp, 1 AS is_buy, amt, notional FROM trades WHERE buyer IN ({g10_str}) OR seller IN ({g10_str})
            UNION ALL
            SELECT seller AS uid, buyer AS cp, 0 AS is_buy, amt, notional FROM trades WHERE buyer IN ({g10_str}) OR seller IN ({g10_str})
        )
        SELECT
            SUM(CASE WHEN cp IN ({g10_str}) THEN 1 ELSE 0 END) / 2 AS int_trades,
            SUM(CASE WHEN cp IN ({g10_str}) THEN notional ELSE 0 END) / 2.0 AS int_notional,
            100.0 * SUM(CASE WHEN cp IN ({g10_str}) THEN notional ELSE 0 END) / SUM(notional) AS int_vol_pct,
            SUM(notional) AS combined_gross_notional,
            SUM(CASE WHEN is_buy = 1 THEN amt ELSE -amt END) AS combined_net_base,
            ABS(SUM(CASE WHEN is_buy = 1 THEN amt ELSE -amt END)) / SUM(amt) AS combined_inv_ratio
        FROM legs WHERE uid IN ({g10_str})
        """
    ).df().iloc[0].to_dict()

    # 6. Control Metrics
    # 6a. Clone-8 passive MM shards
    c8_str = ",".join(map(str, clone8_ids))
    c8_stats = con.execute(
        f"""
        WITH legs AS (
            SELECT buyer AS uid, seller AS cp, 1 AS is_buy, CASE WHEN buyer=taker THEN 1 ELSE 0 END AS is_taker, amt, notional
            FROM trades WHERE buyer IN ({c8_str}) OR seller IN ({c8_str})
            UNION ALL
            SELECT seller AS uid, buyer AS cp, 0 AS is_buy, CASE WHEN seller=taker THEN 1 ELSE 0 END AS is_taker, amt, notional
            FROM trades WHERE buyer IN ({c8_str}) OR seller IN ({c8_str})
        )
        SELECT
            COUNT(*) AS total_legs,
            SUM(notional) AS combined_gross_notional,
            SUM(CASE WHEN cp IN ({c8_str}) THEN 1 ELSE 0 END) / 2 AS int_trades,
            SUM(CASE WHEN cp IN ({c8_str}) THEN notional ELSE 0 END) / 2.0 AS int_notional,
            100.0 * SUM(CASE WHEN cp IN ({c8_str}) THEN notional ELSE 0 END) / SUM(notional) AS int_vol_pct,
            100.0 * SUM(CASE WHEN is_taker = 1 THEN notional ELSE 0 END) / SUM(notional) AS taker_pct,
            SUM(CASE WHEN is_buy = 1 THEN amt ELSE -amt END) AS combined_net_base,
            ABS(SUM(CASE WHEN is_buy = 1 THEN amt ELSE -amt END)) / SUM(amt) AS combined_inv_ratio
        FROM legs WHERE uid IN ({c8_str})
        """
    ).df().iloc[0].to_dict()

    # 6b. :11/:41 TWAP spike attribution
    twap_1141 = con.execute(
        f"""
        WITH s AS (
            SELECT EXTRACT(SECOND FROM ts)::INT AS sec, taker, buyer, seller, amt, notional FROM trades
        )
        SELECT
            SUM(CASE WHEN sec IN (11, 41) THEN 1 ELSE 0 END) AS n_1141_all,
            SUM(CASE WHEN sec = 11 THEN 1 ELSE 0 END) AS n_11,
            SUM(CASE WHEN sec = 41 THEN 1 ELSE 0 END) AS n_41,
            AVG(CASE WHEN sec NOT IN (11, 41) THEN 1.0 ELSE NULL END) AS dummy,
            (SELECT AVG(c) FROM (SELECT EXTRACT(SECOND FROM ts)::INT AS sec, COUNT(*) AS c FROM trades WHERE EXTRACT(SECOND FROM ts)::INT NOT IN (11, 41) GROUP BY 1)) AS avg_other_sec_n,
            SUM(CASE WHEN sec IN (11, 41) AND taker IN ({','.join(map(str, TWAP_CONTROL_IDS))}) THEN 1 ELSE 0 END) AS n_1141_twap
        FROM s
        """
    ).df().iloc[0].to_dict()

    # 6c. 7936 <-> 544 sweep size check
    sweep_544_7936 = con.execute(
        """
        WITH t AS (
            SELECT ts_ms, taker, maker, notional,
                   COUNT(*) OVER (PARTITION BY ts_ms, taker) AS same_ms_fills,
                   COUNT(DISTINCT maker) OVER (PARTITION BY ts_ms, taker) AS same_ms_makers
            FROM trades
        )
        SELECT COUNT(*) AS n_trades, SUM(notional) AS pair_vol,
               MEDIAN(same_ms_fills) AS med_same_ms_fills,
               MEDIAN(same_ms_makers) AS med_same_ms_makers,
               MAX(same_ms_makers) AS max_same_ms_makers
        FROM t WHERE taker = 544 AND maker = 7936
        """
    ).df().iloc[0].to_dict()

    # 7. Write findings/k10_edge_matrix.csv (all 45 edges)
    k10_edges_out = k10_pairs.sort_values(["trade_lift", "u", "v"], ascending=[False, True, True]).copy()
    k10_edges_out["is_core3_edge"] = k10_edges_out.apply(
        lambda r: int(int(r["u"]) in core3_set and int(r["v"]) in core3_set), axis=1
    )
    for col in ["exp_trades", "trade_lift", "vol_lift", "reciprocity"]:
        k10_edges_out[col] = k10_edges_out[col].round(4)
    for col in ["obs_vol", "exp_vol", "u_buys_v_vol", "v_buys_u_vol"]:
        k10_edges_out[col] = k10_edges_out[col].round(2)
    for col in ["p_value", "q_value"]:
        k10_edges_out[col] = k10_edges_out[col].map(sig6)
    k10_edges_cols = [
        "u", "v", "is_core3_edge", "obs_trades", "exp_trades", "trade_lift",
        "obs_vol", "exp_vol", "vol_lift", "u_buys_v_vol", "v_buys_u_vol",
        "reciprocity", "u_taker_n", "v_taker_n", "shared_hrs", "p_value", "q_value",
        "first_ts", "last_ts",
    ]
    k10_edges_out[k10_edges_cols].to_csv(findings_dir / "k10_edge_matrix.csv", index=False, lineterminator="\n")

    # 8. Write findings/flagged_pairs.csv (top significant & notable pairs across all tiers + controls)
    notable_mask = (
        pairs_df["category"].isin([
            "TIER1_K10_CORE3", "TIER1_K10_MESH", "TIER1_PAIR_58_8240",
            "TIER2_G10_SYNC_FLEET", "CONTROL_WHALE_SWEEP_7936", "CONTROL_SMALL_CLIP_BIAS",
        ])
        | ((pairs_df["trade_lift"] >= 10.0) & (pairs_df["reciprocity"] >= 0.3) & (pairs_df["q_value"] < 1e-6))
    )
    flagged_pairs_out = pairs_df[notable_mask].sort_values(
        ["trade_lift", "obs_vol", "u", "v"], ascending=[False, False, True, True]
    ).copy()
    for col in ["exp_trades", "trade_lift", "vol_lift", "reciprocity", "pct_of_u_vol", "pct_of_v_vol"]:
        flagged_pairs_out[col] = flagged_pairs_out[col].round(4)
    for col in ["obs_vol", "exp_vol"]:
        flagged_pairs_out[col] = flagged_pairs_out[col].round(2)
    for col in ["p_value", "q_value"]:
        flagged_pairs_out[col] = flagged_pairs_out[col].map(sig6)
    fp_cols = [
        "category", "u", "v", "obs_trades", "distinct_ms", "exp_trades", "trade_lift",
        "obs_vol", "exp_vol", "vol_lift", "reciprocity", "pct_of_u_vol", "pct_of_v_vol",
        "u_taker_n", "v_taker_n", "p_value", "q_value", "first_ts", "last_ts",
    ]
    flagged_pairs_out[fp_cols].to_csv(findings_dir / "flagged_pairs.csv", index=False, lineterminator="\n")

    # 9. Write findings/flagged_clusters.csv
    k10_int_vol = float(k10_stats["int_notional"])
    k10_gross_vol = float(accts_map.loc[k10_ids, "gross_notional"].sum())
    k10_taker_vol = float(accts_map.loc[k10_ids, "taker_notional"].sum())
    k10_maker_vol = float(accts_map.loc[k10_ids, "maker_notional"].sum())
    k10_int_pct_of_gross = 100.0 * (2.0 * k10_int_vol) / k10_gross_vol
    k10_int_pct_of_maker = 100.0 * k10_int_vol / (k10_int_vol + float(k10_stats["maker_ext_notional"]))
    k10_agg_t_lift = float(k10_pairs["obs_trades"].sum() / k10_pairs["exp_trades"].sum())
    k10_agg_v_lift = float(k10_pairs["obs_vol"].sum() / k10_pairs["exp_vol"].sum())
    k10_fee_2bp = k10_taker_vol * 0.0002
    k10_fee_5bp = k10_taker_vol * 0.0005 + k10_maker_vol * 0.0002

    p58_vol = float(p58_row["obs_vol"])
    p58_fee_2bp = p58_vol * 0.0002
    p58_fee_5bp = p58_vol * 0.0007

    k10_abs_net = accts_map.loc[k10_ids, "net_base"].abs()
    core3_avg_n = float(core3_edges["obs_trades"].mean())
    other_k10_edges = k10_pairs[~k10_pairs.index.isin(core3_edges.index)]
    p58_days = sorted({str(d)[:10] for d in p58_trades["day"]})
    p58_pct_10s = 100.0 * p58_within_10s / len(p58_trades)
    g10_n_short = int((accts_map.loc[g10_ids, "net_base"] < 0).sum())
    churn_n = int(a5487_stats["churn_trades"])
    cd = churn_detail
    mm = accts_map.loc[MEGA_MM_CONTROL_IDS]
    twap = accts_map.loc[TWAP_CONTROL_IDS]
    p58_span_h = (pd.Timestamp(p58_row["last_ts"]) - pd.Timestamp(p58_row["first_ts"])).total_seconds() / 3600.0
    blk_span_min = (pd.Timestamp(p5968_7572["last_ts"]) - pd.Timestamp(p5968_7572["first_ts"])).total_seconds() / 60.0
    a7572 = con.execute(
        """
        SELECT MIN(ts) AS first_ts, (MAX(ts_ms) - MIN(ts_ms)) / 60000.0 AS span_min,
               SUM(CASE WHEN seller = 7572 THEN amt ELSE 0 END) AS sold,
               SUM(CASE WHEN buyer = 7572 THEN amt ELSE 0 END) AS bought
        FROM trades WHERE buyer = 7572 OR seller = 7572
        """
    ).df().iloc[0]

    def top_clip(uid: int) -> pd.Series:
        """A maker's most frequent fill size, its fill count and distinct takers."""
        return con.execute(
            "SELECT amt, COUNT(*) AS n, COUNT(DISTINCT taker) AS takers FROM trades WHERE maker = $u "
            "GROUP BY amt ORDER BY n DESC, amt LIMIT 1",
            {"u": int(uid)},
        ).df().iloc[0]

    def hms(t: pd.Timestamp) -> str:
        return f"{t:%H:%M:%S.%f}"[:-3]
    bf1, bf2 = block_fills.iloc[0], block_fills.iloc[1]
    g10_agg_t_lift = float(g10_pairs["obs_trades"].sum() / g10_pairs["exp_trades"].sum())
    g10_agg_v_lift = float(g10_pairs["obs_vol"].sum() / g10_pairs["exp_vol"].sum())

    clusters_rows = [
        {
            "cluster_id": "TIER1_RING_K10",
            "tier": TIER1_LABEL,
            "n_accounts": len(k10_ids),
            "account_ids": ";".join(map(str, k10_ids)),
            "pattern_type": (
                f"Full-mesh {len(k10_ids)}-account ring (K10, {len(k10_pairs)}/{comb(len(k10_ids), 2)} pairs) with a denser Core-3 subgroup "
                f"({', '.join(map(str, core3_ids))}) and a pooled net base of {round(float(k10_stats['final_cum_base']), 4) + 0.0:.4f}"
            ),
            "internal_trades": int(k10_stats["int_trades"]),
            "internal_notional_usd": round(k10_int_vol, 2),
            "mkt_notional_share_pct": round(100.0 * k10_int_vol / float(ov["total_notional"]), 4),
            "internal_share_of_group_vol_pct": round(k10_int_pct_of_gross, 2),
            "agg_role_trade_lift": round(k10_agg_t_lift, 2),
            "agg_role_vol_lift": round(k10_agg_v_lift, 2),
            "combined_net_base": round(float(k10_stats["final_cum_base"]), 4) + 0.0,
            "combined_gross_pnl_usd": round(float(k10_stats["final_cash_pnl"]), 2),
            "est_fee_drag_2bp_taker_usd": round(k10_fee_2bp, 2),
            "est_fee_drag_5bp_2bp_usd": round(k10_fee_5bp, 2),
            "active_window_start_utc": str(accts_map.loc[k10_ids, "first_ts"].min()),
            "active_window_end_utc": str(accts_map.loc[k10_ids, "last_ts"].max()),
            "key_evidence": (
                f"{len(k10_pairs)}/{comb(len(k10_ids), 2)} pairs significant (min lift {k10_pairs['trade_lift'].min():.1f}x, "
                f"max {k10_pairs['trade_lift'].max():.1f}x, all q<={k10_pairs['q_value'].max():.1e}); "
                f"{k10_int_pct_of_maker:.1f}% of group maker vol filled internally; individual net base drifts "
                f"+/-{k10_abs_net.min():,.1f}..{k10_abs_net.max():,.1f} yet pooled sum is {round(float(k10_stats['final_cum_base']), 4) + 0.0:.4f}; "
                f"Core-3 avg {core3_avg_n:.1f} trades/pair vs {other_k10_edges['obs_trades'].mean():.1f} across other {len(other_k10_edges)} pairs"
            ),
            "plausible_alternative": (
                f"Fee-rebate or volume-tier farming / contracted market-maker volume KPI fulfillment across {len(k10_ids)} sub-accounts "
                "without cross-account STP; the volume would be non-bona-fide if the accounts share a beneficial owner, which trade data alone cannot show"
            ),
        },
        {
            "cluster_id": "TIER1_PAIR_58_8240",
            "tier": TIER1_LABEL,
            "n_accounts": len(pair58_ids),
            "account_ids": ";".join(map(str, pair58_ids)),
            "pattern_type": (
                f"{p58_span_h:.0f}-hour run of alternating mirror-size bilateral trades on a {GRID_S // 60}-minute schedule"
            ),
            "internal_trades": int(p58_row["obs_trades"]),
            "internal_notional_usd": round(p58_vol, 2),
            "mkt_notional_share_pct": round(100.0 * p58_vol / float(ov["total_notional"]), 4),
            "internal_share_of_group_vol_pct": round(
                100.0 * (2.0 * p58_vol) / float(accts_map.loc[pair58_ids, "gross_notional"].sum()), 2
            ),
            "agg_role_trade_lift": round(float(p58_row["trade_lift"]), 2),
            "agg_role_vol_lift": round(float(p58_row["vol_lift"]), 2),
            "combined_net_base": round(float(accts_map.loc[pair58_ids, "net_base"].sum()), 4) + 0.0,
            "combined_gross_pnl_usd": round(float(accts_map.loc[pair58_ids, "mtm_pnl_gross"].sum()), 2),
            "est_fee_drag_2bp_taker_usd": round(p58_fee_2bp, 2),
            "est_fee_drag_5bp_2bp_usd": round(p58_fee_5bp, 2),
            "active_window_start_utc": str(p58_row["first_ts"]),
            "active_window_end_utc": str(p58_row["last_ts"]),
            "key_evidence": (
                f"All {len(p58_trades)} bilateral trades fall on {' and '.join(p58_days)} "
                f"({p58_row['trade_lift']:.1f}x trade lift, {p58_row['vol_lift']:.1f}x vol lift, recip={p58_row['reciprocity']:.4f}, "
                f"log10 p={p58_row['log10_p']:.1f}); {p58_within_10s}/{len(p58_trades)} ({p58_pct_10s:.1f}%) within +/-{GRID_NEAR_S:.0f}s of the {GRID_S // 60}-min grid; "
                f"{p58_mirror_pairs} matched-size mirror pairs ({p58_trades['base_amount'].min():.1f}-{p58_trades['base_amount'].max():.1f} tokens) "
                f"netting {round(p58_net_58_base, 4) + 0.0:.4f} base and ${abs(p58_net_58_cash):.2f} cash diff"
            ),
            "plausible_alternative": "Internal account-transfer / promotional trading-competition volume farming / automated strategy test between two linked accounts; the volume would be non-bona-fide if the accounts share a beneficial owner, which trade data alone cannot show",
        },
        {
            "cluster_id": "TIER2_BLOCK_CROSS_5968_7572",
            "tier": "Tier 2 - Warrants Escalation / Ambiguous",
            "n_accounts": 2,
            "account_ids": "5968;7572",
            "pattern_type": (
                f"{int(p5968_7572['obs_trades'])}-trade ${float(p5968_7572['obs_vol']) / 1e6:.2f}M round-trip block cross within "
                f"{blk_span_min:.0f} minutes; short-lived maker (7572) active for only {a7572['span_min']:.0f} minutes"
            ),
            "internal_trades": int(p5968_7572["obs_trades"]),
            "internal_notional_usd": round(float(p5968_7572["obs_vol"]), 2),
            "mkt_notional_share_pct": round(100.0 * float(p5968_7572["obs_vol"]) / float(ov["total_notional"]), 4),
            "internal_share_of_group_vol_pct": round(
                100.0 * (2.0 * float(p5968_7572["obs_vol"])) / float(accts_map.loc[[5968, 7572], "gross_notional"].sum()), 2
            ),
            "agg_role_trade_lift": np.nan,
            "agg_role_vol_lift": round(float(p5968_7572["role_vol_lift"]), 2),
            "combined_net_base": round(float(accts_map.loc[[5968, 7572], "net_base"].sum()), 2),
            "combined_gross_pnl_usd": round(float(accts_map.loc[[5968, 7572], "mtm_pnl_gross"].sum()), 2),
            "est_fee_drag_2bp_taker_usd": np.nan,
            "est_fee_drag_5bp_2bp_usd": np.nan,
            "active_window_start_utc": str(p5968_7572["first_ts"]),
            "active_window_end_utc": str(p5968_7572["last_ts"]),
            "key_evidence": (
                f"7572 appeared for {a7572['span_min']:.0f} minutes on {a7572['first_ts']:%Y-%m-%d}, sold {a7572['sold']:,.1f} base "
                f"({bf1['amt']:,.1f} to 5968 at {bf1['price']:.4f}) and bought back {a7572['bought']:,.1f} "
                f"({bf2['amt']:,.1f} from 5968 at {bf2['price']:.4f}), {float(p5968_7572['pct_of_7572']):.1f}% of 7572 volume with 5968"
            ),
            "plausible_alternative": (
                f"Public resting 7572 liquidity was also hit at the same price by {int(bf1['other_takers_1s'])} other takers "
                f"({bf1['other_tokens_1s']:,.1f} tokens) in the second before the {bf1['price']:.4f} fill and by {int(bf2['other_takers_1s'])} "
                f"({bf2['other_tokens_1s']:,.1f} tokens) before the {bf2['price']:.4f} fill, and 5968's order swept from {bf2['price']:.4f} "
                f"to {bf2['sweep_far_px']:.4f}; could be non-collusive OTC-style block execution or a {abs(bf1['price'] - bf2['price']) * 100:.0f}-cent whale scalp"
            ),
        },
        {
            "cluster_id": f"TIER2_SINGLE_ACCT_CHURN_{churn_uid}",
            "tier": "Tier 2 - Non-Wash Suspicious Activity",
            "n_accounts": 1,
            "account_ids": str(churn_uid),
            "pattern_type": (
                f"Rapid alternating micro-churning (median fill {cd['med_amt']:.1f} token; {churn_n} fills over {cd['span_min']:.1f} min, "
                f"{cd['burst_trades']} of them from {hms(cd['burst_start'])}), then "
                f"{float(a5487_stats['dump_sell_amt']):,.1f} tokens of selling after a fixed split time"
            ),
            "internal_trades": int(a5487_stats["churn_trades"]),
            "internal_notional_usd": round(float(a5487_stats["churn_notional"]), 2),
            "mkt_notional_share_pct": round(100.0 * float(a5487_stats["churn_notional"]) / float(ov["total_notional"]), 4),
            "internal_share_of_group_vol_pct": round(
                100.0 * float(a5487_stats["churn_notional"]) / float(accts_map.loc[churn_uid, "gross_notional"]), 2
            ),
            "agg_role_trade_lift": np.nan,
            "agg_role_vol_lift": np.nan,
            "combined_net_base": round(float(accts_map.loc[churn_uid, "net_base"]), 2),
            "combined_gross_pnl_usd": round(float(a5487_stats["churn_cashflow"]), 2),
            "est_fee_drag_2bp_taker_usd": round(float(a5487_stats["churn_notional"]) * 0.0002, 2),
            "est_fee_drag_5bp_2bp_usd": round(float(a5487_stats["churn_notional"]) * 0.0005, 2),
            "active_window_start_utc": str(cd["start"]),
            "active_window_end_utc": str(cd["last_ts"]),
            "key_evidence": (
                f"{cd['flips_churn']} same-size buy/sell flips <={CHURN_MAX_GAP_S:.0f}s in the churn phase ({cd['flips_week']} in the week; median gap "
                f"{cd['median_flip_gap_s']:.2f}s) across {cd['makers_churn']} makers ({cd['makers_week']} in the week), fills at "
                f"${cd['churn_px_lo']:.4f}-${cd['churn_px_hi']:.4f}, net cash flow {float(a5487_stats['churn_cashflow']):,.2f} USD before fees; "
                f"after the fixed split it sold {cd['sells1_amt']:,.1f} tokens to {hms(cd['sells1_end'])} and "
                f"{cd['sells2_amt']:,.1f} more from {cd['sells2_start']:%Y-%m-%d} {hms(cd['sells2_start'])} to {hms(cd['sells2_end'])} "
                f"(${float(a5487_stats['dump_sell_notional']):,.2f}, fills ${cd['dump_px_lo']:.4f}-${cd['dump_px_hi']:.4f}); "
                f"after the split it also bought {cd['buys_after_n']} times ({cd['buys_after_amt']:,.1f} tokens), last trade {cd['last_ts']:%Y-%m-%d} {hms(cd['last_ts'])}"
            ),
            "plausible_alternative": (
                "Automated liquidity/API spread-probe routine before executing a large discretionary sell, or misconfigured retail scalper; "
                f"trades crossed {cd['makers_churn']} different makers so not bilateral trading between two accounts"
            ),
        },
        {
            "cluster_id": "TIER2_SYNC_FLEET_G10",
            "tier": "Tier 2 - Common-Control Bot Fleet (Incidental Self-Crossing)",
            "n_accounts": len(g10_ids),
            "account_ids": ";".join(map(str, g10_ids)),
            "pattern_type": (
                f"{len(g10_ids)} synchronized accounts firing {float(g10_co['pct_same_side']):.2f}% same-direction taker orders "
                "on identical milliseconds, with incidental sibling crossing"
            ),
            "internal_trades": int(g10_totals["int_trades"]),
            "internal_notional_usd": round(float(g10_totals["int_notional"]), 2),
            "mkt_notional_share_pct": round(100.0 * float(g10_totals["int_notional"]) / float(ov["total_notional"]), 4),
            "internal_share_of_group_vol_pct": round(float(g10_totals["int_vol_pct"]), 2),
            "agg_role_trade_lift": round(g10_agg_t_lift, 2),
            "agg_role_vol_lift": round(g10_agg_v_lift, 2),
            "combined_net_base": round(float(g10_totals["combined_net_base"]), 2),
            "combined_gross_pnl_usd": round(float(accts_map.loc[g10_ids, "mtm_pnl_gross"].sum()), 2),
            "est_fee_drag_2bp_taker_usd": np.nan,
            "est_fee_drag_5bp_2bp_usd": np.nan,
            "active_window_start_utc": str(accts_map.loc[g10_ids, "first_ts"].min()),
            "active_window_end_utc": str(accts_map.loc[g10_ids, "last_ts"].max()),
            "key_evidence": (
                f"{int(g10_co['same_side_n'])}/{int(g10_co['co_pairs'])} ({float(g10_co['pct_same_side']):.2f}%) same-millisecond co-firings across G10 are SAME direction; "
                f"{len(g10_pairs)}/{comb(len(g10_ids), 2)} pairs cross 5+ times ({g10_agg_t_lift:.2f}x trade lift, {g10_agg_v_lift:.2f}x vol lift) "
                f"but only {float(g10_totals['int_vol_pct']):.2f}% of two-sided group volume is internal and {g10_n_short} of "
                f"{len(g10_ids)} end net short ({float(g10_totals['combined_net_base']):,.1f} base combined)"
            ),
            "plausible_alternative": "Copy-trading platform or multi-account retail grid/signal bot operating without group-level STP; warrants compliance review for unintentional cross-account fills rather than a deliberately coordinated ring",
        },
    ]
    pd.DataFrame(clusters_rows).to_csv(findings_dir / "flagged_clusters.csv", index=False, lineterminator="\n")

    # 10. Write findings/flagged_accounts.csv (all Tier 1, Tier 2, and named False-Positive Control accounts)
    acct_records = []

    def add_acct_group(uids: list[int], tier: str, cluster_id: str, note: str, internal_set: set[int] | None = None):
        for uid in uids:
            row = accts_map.loc[uid]
            int_vol = 0.0
            int_pct = 0.0
            if internal_set is not None:
                iset_str = ",".join(map(str, sorted(internal_set)))
                iv = con.execute(
                    f"""
                    SELECT COALESCE(SUM(notional), 0.0)
                    FROM trades
                    WHERE (buyer = {uid} AND seller IN ({iset_str}))
                       OR (seller = {uid} AND buyer IN ({iset_str}))
                    """
                ).fetchone()[0]
                int_vol = float(iv)
                int_pct = 100.0 * int_vol / float(row["gross_notional"])
            acct_records.append(
                {
                    "user_id": int(uid),
                    "tier": tier,
                    "cluster_id": cluster_id,
                    "legs": int(row["legs"]),
                    "gross_notional_usd": round(float(row["gross_notional"]), 2),
                    "mkt_share_pct": round(float(row["mkt_share_pct"]), 4),
                    "internal_cluster_vol_usd": round(int_vol, 2),
                    "internal_cluster_pct": round(int_pct, 2),
                    "net_base": round(float(row["net_base"]), 2) + 0.0,
                    "inv_ratio": round(float(row["inv_ratio"]), 4),
                    "taker_vol_pct": round(float(row["taker_vol_pct"]), 2),
                    "n_counterparties": int(row["n_counterparties"]),
                    "top1_cp_pct": round(float(row["top1_cp_pct"]), 2),
                    "cp_hhi": round(float(row["cp_hhi"]), 4),
                    "bilateral_recip_pct": round(float(row["bilateral_recip_pct"]), 2),
                    "mtm_pnl_gross_usd": round(float(row["mtm_pnl_gross"]), 2),
                    "med_amt": round(float(row["med_amt"]), 2),
                    "active_hrs": int(row["active_hrs"]),
                    "first_ts": str(row["first_ts"]),
                    "last_ts": str(row["last_ts"]),
                    "role_note": note,
                }
            )

    for uid in k10_ids:
        sub_note = (
            f"K10 ring member (Core-3 subgroup: ~{core3_avg_n:.0f} trades/pair within {{{','.join(map(str, core3_ids))}}})"
            if uid in core3_set
            else f"K10 ring member (full-mesh pool: ~{other_k10_edges['obs_trades'].mean():.0f} trades/pair)"
        )
        add_acct_group([uid], TIER1_LABEL, "TIER1_RING_K10", sub_note, k10_set)

    add_acct_group(
        pair58_ids,
        TIER1_LABEL,
        "TIER1_PAIR_58_8240",
        f"{p58_span_h:.0f}h {GRID_S // 60}-minute clockwork mirror-size pair ({' and '.join(p58_days)}); "
        f"bilateral net base {round(p58_net_58_base, 4) + 0.0:.1f}",
        p58_set,
    )
    add_acct_group([5968, 7572], "Tier 2 - Review", "TIER2_BLOCK_CROSS_5968_7572", f"{int(p5968_7572['obs_trades'])}-trade ${float(p5968_7572['obs_vol']) / 1e6:.2f}M block cross; 7572 active only {a7572['span_min']:.0f} min", {5968, 7572})
    add_acct_group(
        [churn_uid], "Tier 2 - Review", f"TIER2_SINGLE_ACCT_CHURN_{churn_uid}",
        f"{churn_n} churn fills with {cd['flips_churn']} same-size alternating flips before a "
        f"{float(a5487_stats['dump_sell_amt']):,.1f}-token sell",
    )
    add_acct_group(
        [micro_uid], "Tier 2 - Low Priority", f"TIER2_MICRO_CHURN_{micro_uid}",
        f"Small {micro_flips}-flip {micro_day['med_amt']:.1f}-token alternating churn; busiest day {str(micro_day['d'])[:10]}: "
        f"{int(micro_day['n'])} trades over {micro_day['span_min']:.1f} min, ${micro_day['v']:,.2f}; week: "
        f"{int(accts_map.loc[micro_uid, 'legs'])} trades, ${float(accts_map.loc[micro_uid, 'gross_notional']):,.2f} gross; possibly a test bot",
    )
    add_acct_group(g10_ids, "Tier 2 - Sync Fleet", "TIER2_SYNC_FLEET_G10", f"Synchronized {float(g10_co['pct_same_side']):.1f}% same-direction bot fleet with incidental sibling fills", g10_set)
    add_acct_group(MEGA_MM_CONTROL_IDS, "Control - Legitimate MM", "CONTROL_MEGA_MM", f"High-volume passive/hybrid market maker ({int(mm['n_counterparties'].min()):,}-{int(mm['n_counterparties'].max()):,} counterparties)")
    add_acct_group(clone8_ids, "Control - Sharded MM", "CONTROL_CLONE8_MM", f"{len(clone8_ids)}-shard passive MM ({clone8_mean_cos:.4f} mean hourly cosine, {float(c8_stats['int_vol_pct']):.2f}% two-sided internal leg share)", clone8_set)
    add_acct_group(TWAP_CONTROL_IDS, "Control - One-Way TWAP", "CONTROL_TWAP_BOTS", f"Periodic clockwork execution bot ({100.0 * twap['inv_ratio'].min():.1f}%-{100.0 * twap['inv_ratio'].max():.1f}% directional inventory)")
    add_acct_group(WHALE_SWEEP_IDS, "Control - Whale Sweeps", "CONTROL_WHALE_SWEEPS", "Deep passive liquidity wall (7936) hit by multi-maker market sweeps (544/9543/679)")
    add_acct_group(SMALL_CLIP_CONTROL_IDS, "Control - Small-Clip Bias", "CONTROL_SMALL_CLIP", "Small-clip passive/taker pair showing volume-lift denominator bias")
    for uid in FIXED_CLIP_CONTROL_IDS:
        clip = top_clip(uid)
        add_acct_group(
            [uid], "Control - Fixed-Clip Maker", "CONTROL_FIXED_CLIP",
            f"Recurring fixed clip maker ({clip['amt']:.1f} tokens x {int(clip['n']):,} fills to {int(clip['takers']):,} distinct takers)",
        )

    pd.DataFrame(acct_records).to_csv(findings_dir / "flagged_accounts.csv", index=False, lineterminator="\n")

    # 11. Write findings/false_positive_controls.csv
    def pair_row(a: int, b: int) -> pd.Series:
        return pairs_df[(pairs_df["u"] == min(a, b)) & (pairs_df["v"] == max(a, b))].iloc[0]

    c8 = accts_map.loc[clone8_ids]
    c8_pairs = pairs_df[pairs_df["u"].isin(clone8_set) & pairs_df["v"].isin(clone8_set)]
    c8_agg_t_lift = float(c8_pairs["obs_trades"].sum() / c8_pairs["exp_trades"].sum())
    c8_int = float(c8_stats["int_notional"])
    twap_avg = float(twap_1141["avg_other_sec_n"])
    sc_pairs = [pair_row(8186, 10340), pair_row(1131, 10340)]
    sc_med_notional = [
        float(con.execute(
            "SELECT MEDIAN(notional) FROM trades WHERE (taker = $a AND maker = $b) OR (taker = $b AND maker = $a)",
            {"a": int(r["u"]), "b": int(r["v"])},
        ).fetchone()[0])
        for r in sc_pairs
    ]
    ws_recips = [float(pair_row(t, 7936)["reciprocity"]) for t in (544, 9543, 679)]
    clip3234 = top_clip(3234)
    sc_trade_lifts = [float(r["trade_lift"]) for r in sc_pairs]
    sc_recips = [float(r["reciprocity"]) for r in sc_pairs]
    fp_controls = [
        {
            "control_id": "FP1_MEGA_MARKET_MAKERS",
            "representative_accounts": ";".join(map(str, MEGA_MM_CONTROL_IDS)),
            "naive_trigger": (
                f"Massive volume (${mm['gross_notional'].min() / 1e6:.0f}M-${mm['gross_notional'].max() / 1e6:.0f}M), near-zero inventory ratio "
                f"({100.0 * mm['inv_ratio'].min():.2f}%-{100.0 * mm['inv_ratio'].max():.2f}%), high bilateral reciprocity "
                f"({mm['bilateral_recip_pct'].min():.0f}%-{mm['bilateral_recip_pct'].max():.0f}%)"
            ),
            "benign_explanation": (
                f"Wide counterparty dispersion ({int(mm['n_counterparties'].min()):,}-{int(mm['n_counterparties'].max()):,} unique counterparties, "
                f"HHI {mm['cp_hhi'].min():.3f}-{mm['cp_hhi'].max():.3f}), rarely cross peer MMs "
                f"(6233-5914 trade lift {pair_row(6233, 5914)['trade_lift']:.2f}, 6233-10416 trade lift {pair_row(6233, 10416)['trade_lift']:.2f}), "
                f"spread PnL {mm['mtm_pnl_gross'].min() / 1000:+,.1f}k to {mm['mtm_pnl_gross'].max() / 1000:+,.1f}k USD"
            ),
            "key_metric": (
                f"top1_cp_pct {mm['top1_cp_pct'].min():.1f}%-{mm['top1_cp_pct'].max():.1f}%; "
                f"HHI {mm['cp_hhi'].min():.3f}-{mm['cp_hhi'].max():.3f}"
            ),
        },
        {
            "control_id": "FP2_SHARDED_PASSIVE_MM_CLONE8",
            "representative_accounts": ";".join(map(str, clone8_ids)),
            "naive_trigger": (
                f"{len(clone8_ids)} accounts with near-identical volume (${c8['gross_notional'].min() / 1e6:.2f}M-${c8['gross_notional'].max() / 1e6:.2f}M each, "
                f"${float(c8_stats['combined_gross_notional']) / 1e6:.1f}M combined), {clone8_mean_cos:.4f} mean hourly cosine similarity, "
                f"{100.0 * c8['inv_ratio'].min():.2f}%-{100.0 * c8['inv_ratio'].max():.2f}% net inventory"
            ),
            "benign_explanation": (
                f"{100.0 - float(c8_stats['taker_pct']):.1f}% passive maker across ~{c8['n_counterparties'].mean():,.0f} counterparties each; "
                f"internal crossing among all {len(clone8_ids)} accounts is only {int(c8_stats['int_trades'])} trades "
                f"(${c8_int / 1000:,.1f}k = {float(c8_stats['int_vol_pct']):.2f}% of two-sided group gross volume, "
                f"{100.0 * c8_int / (float(c8_stats['combined_gross_notional']) - c8_int):.2f}% of distinct trade volume, "
                f"aggregate trade lift {c8_agg_t_lift:.2f}x), consistent with multi-account infrastructure without self-dealing"
            ),
            "key_metric": f"internal_vol_pct={c8_stats['int_vol_pct']:.2f}%; taker_pct={c8_stats['taker_pct']:.1f}%",
        },
        {
            "control_id": "FP3_CLOCKWORK_TWAP_BOTS",
            "representative_accounts": "1357;9719;4425;3456;7125;2078",
            "naive_trigger": (
                f"Creates market-wide trade spikes at seconds :11 and :41 ({int(twap_1141['n_11']):,} and {int(twap_1141['n_41']):,} trades, "
                f"{100.0 * (int(twap_1141['n_11']) / twap_avg - 1):+.1f}% and {100.0 * (int(twap_1141['n_41']) / twap_avg - 1):+.1f}% vs "
                f"{twap_avg:,.1f} avg other seconds), triggering periodicity screens"
            ),
            "benign_explanation": (
                f"{100.0 * twap['inv_ratio'].min():.1f}%-{100.0 * twap['inv_ratio'].max():.1f}% one-directional accumulation or liquidation "
                f"(inv_ratio {twap['inv_ratio'].min():.3f}-{twap['inv_ratio'].max():.3f}; e.g., "
                + "; ".join(
                    f"{u} bought {int(twap.loc[u, 'buy_legs']):,} times vs {int(twap.loc[u, 'sell_legs']):,} sells"
                    for u in TWAP_CONTROL_IDS[:2]
                )
                + "), consistent with genuine ownership transfer"
            ),
            "key_metric": (
                f"listed TWAP accounts (:11/:41) = {int(twap_1141['n_1141_twap'])} trades, "
                f"{100.0 * int(twap_1141['n_1141_twap']) / (int(twap_1141['n_1141_all']) - 2 * twap_avg):.0f}% of the excess over two average seconds"
            ),
        },
        {
            "control_id": "FP4_WHALE_SWEEPS_AND_FIXED_CLIPS",
            "representative_accounts": "7936;544;9543;679;3234",
            "naive_trigger": (
                f"High bilateral volume (${pair_row(544, 7936)['obs_vol'] / 1e6:.2f}M for 544-7936), high reciprocity "
                f"({min(ws_recips):.2f}-{max(ws_recips):.2f}), and repeated clip sizes "
                f"({clip3234['amt']:.1f} tokens x {int(clip3234['n']):,} trades for maker 3234)"
            ),
            "benign_explanation": (
                f"Same-ms sweep reconstruction: the median 544-7936 fill is part of a sweep of {int(sweep_544_7936['med_same_ms_fills'])} fills "
                f"across many resting makers, reaching 7936's deep passive walls; maker 3234's {clip3234['amt']:.1f} clip "
                f"filled {int(clip3234['takers']):,} distinct takers"
            ),
            "key_metric": (
                f"544-7936 med same-ms sweep={int(sweep_544_7936['med_same_ms_fills'])} fills; "
                f"3234 filled {int(clip3234['takers']):,} takers"
            ),
        },
        {
            "control_id": "FP5_SMALL_CLIP_VOLUME_LIFT_BIAS",
            "representative_accounts": "10340;5478;8186;1131",
            "naive_trigger": (
                "Extreme hourly volume-lift ("
                + "; ".join(f"{r['vol_lift']:.1f}x for {int(r['u'])}-{int(r['v'])}" for r in sc_pairs)
                + f") and high reciprocity ({min(sc_recips):.2f}-{max(sc_recips):.2f})"
            ),
            "benign_explanation": (
                f"Giant whale trades dilute hourly dollar denominators so small-clip (median fill ${min(sc_med_notional):.1f}-${max(sc_med_notional):.1f}) "
                f"bots appear artificially inflated on volume lift; switching to role-aware trade-count lift drops them to "
                f"{min(sc_trade_lifts):.1f}x-{max(sc_trade_lifts):.1f}x, and 10340 is a "
                f"{100.0 - float(accts_map.loc[10340, 'taker_vol_pct']):.1f}% passive maker with "
                f"{int(accts_map.loc[10340, 'n_counterparties']):,} counterparties"
            ),
            "key_metric": (
                f"{int(sc_pairs[0]['u'])}-{int(sc_pairs[0]['v'])}: vol_lift {sc_pairs[0]['vol_lift']:.1f}x vs trade_lift "
                f"{sc_pairs[0]['trade_lift']:.1f}x; {max(int(sc_pairs[0]['u_taker_n']), int(sc_pairs[0]['v_taker_n']))}/"
                f"{int(sc_pairs[0]['obs_trades'])} trades with the same account as taker"
            ),
        },
    ]
    pd.DataFrame(fp_controls).to_csv(findings_dir / "false_positive_controls.csv", index=False, lineterminator="\n")

    # 12. Sensitivity Check: raw vs deduplicated tape
    con_dedup = duckdb.connect()
    con_dedup.execute("SET threads TO 1")
    build_base_table(con_dedup, csv_path, dedup=True)
    n_dedup_trades = int(con_dedup.execute("SELECT COUNT(*) FROM trades").fetchone()[0])
    dedup_pairs = compute_role_aware_pairs(con_dedup, min_trades=5)
    k10_d_net = float(
        con_dedup.execute(
            f"""
            SELECT SUM(CASE WHEN buyer IN ({k10_str}) THEN amt ELSE -amt END)
            FROM trades WHERE (buyer IN ({k10_str})) != (seller IN ({k10_str}))
            """
        ).fetchone()[0]
    )

    dedup_t1_edges, dedup_t1_comps = tier1_screen(dedup_pairs)

    # Flat accounts touched by duplicate rows, against the flat rate of untouched accounts in the same leg bucket
    dedup_accts = compute_all_accounts(con_dedup).set_index("uid")
    dj = accts_map[["legs", "net_base"]].join(dedup_accts[["legs", "net_base"]], rsuffix="_dd")
    dj = dj[~dj.index.isin(k10_set)]
    dj["touched"] = dj["legs"] != dj["legs_dd"]
    dj["bucket"] = pd.cut(dj["legs"], [0, 10, 30, 100, 300, 1000, np.inf])
    dj_t = dj[dj["touched"]]
    untouched_flat_rate = dj[~dj["touched"]].groupby("bucket", observed=True)["net_base"].apply(lambda x: (x == 0).mean())
    dup_expected_flat = float((dj_t.groupby("bucket", observed=True).size() * untouched_flat_rate).fillna(0.0).sum())

    def k10_p58_metrics(pairs: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
        k = pairs[pairs["u"].isin(k10_set) & pairs["v"].isin(k10_set)]
        p = pairs[(pairs["u"] == pair58_ids[0]) & (pairs["v"] == pair58_ids[1])].iloc[0]
        return k, p

    def sens_row(name: str, total: int, pairs: pd.DataFrame, net: float) -> dict:
        k, p = k10_p58_metrics(pairs)
        return {
            "check_name": name,
            "total_trades": total,
            "k10_internal_trades": int(k["obs_trades"].sum()),
            "k10_internal_vol_usd": round(float(k["obs_vol"].sum()), 2),
            "k10_agg_trade_lift": round(float(k["obs_trades"].sum() / k["exp_trades"].sum()), 2),
            "k10_pairs_ge5_trades": int(len(k)),
            "tier1_edges_passing_screen": len(tier1_screen(pairs)[0]),
            "k10_combined_net_base": round(net, 4) + 0.0,
            "pair_58_8240_trades": int(p["obs_trades"]),
            "pair_58_8240_vol_usd": round(float(p["obs_vol"]), 2),
            "pair_58_8240_trade_lift": round(float(p["trade_lift"]), 2),
        }

    # Finer null strata (fill unit), over the same pair family as the headline screen so the q gate is comparable
    bucket_pairs = {b: compute_role_aware_pairs(con, bucket=b) for b in ("5min", "1min")}
    raw_net = float(k10_stats["final_cum_base"])
    sens_rows = [
        sens_row("RAW_DATASET_ALL_ROWS", int(ov["n_trades"]), pairs_df, raw_net),
        sens_row("DEDUP_EXACT_ROWS_REMOVED", n_dedup_trades, dedup_pairs, k10_d_net),
        sens_row("NULL_BUCKET_5MIN", int(ov["n_trades"]), bucket_pairs["5min"], raw_net),
        sens_row("NULL_BUCKET_1MIN", int(ov["n_trades"]), bucket_pairs["1min"], raw_net),
    ]
    pd.DataFrame(sens_rows).to_csv(findings_dir / "sensitivity_checks.csv", index=False, lineterminator="\n")

    # Event level: one observation per (taker, maker, ts_ms, taker_side)
    ev_pairs = compute_role_aware_pairs(con, unit="event")
    ev_t1_edges, ev_t1_comps = tier1_screen(ev_pairs)
    ev_k10, ev_p58 = k10_p58_metrics(ev_pairs)

    # Co-fire rule at a looser cut (G10 itself stays defined at 200 shared ms)
    cofire100_comps = sorted(
        (sorted(c) for c in nx.connected_components(sync_fleet_core(con, min_co_ms=100))), key=lambda c: (-len(c), c[0])
    )

    # Strongest non-Tier-1 pair that passes the reciprocity and trade-count gates, at each strata width
    def top_other_gated(pairs: pd.DataFrame) -> pd.Series:
        g = pairs[(pairs["reciprocity"] >= T1_MIN_RECIPROCITY) & (pairs["obs_trades"] >= T1_MIN_TRADES)]
        g = g[[k not in t1_keys for k in zip(g["u"], g["v"])]]
        return g.sort_values(["trade_lift", "u", "v"], ascending=[False, True, True]).iloc[0]

    top_non_t1 = top_other_gated(pairs_df)
    bucket_top_other = {b: top_other_gated(p) for b, p in bucket_pairs.items()}
    bucket_screen = {b: tier1_screen(p) for b, p in bucket_pairs.items()}

    # K10 completeness: outside accounts with >= 3 legs against K10, by share of own notional traded against K10
    k10_reach = con.execute(
        f"""
        WITH legs AS (SELECT buyer AS uid, seller AS cp, notional FROM trades UNION ALL SELECT seller, buyer, notional FROM trades)
        SELECT uid, 100.0 * SUM(CASE WHEN cp IN ({k10_str}) THEN notional ELSE 0 END) / SUM(notional) AS pct_vs_k10
        FROM legs WHERE uid NOT IN ({k10_str}) GROUP BY 1
        HAVING SUM(CASE WHEN cp IN ({k10_str}) THEN 1 ELSE 0 END) >= 3
        ORDER BY 2 DESC, 1 LIMIT 1
        """
    ).df().iloc[0]

    # {58, 8240} trades with anyone else on the days the pair did not trade with each other
    p58_days_sql = ",".join(f"DATE '{d}'" for d in p58_days)
    p58_ext = con.execute(
        f"""
        WITH legs AS (SELECT buyer AS uid, seller AS cp, day, notional FROM trades UNION ALL SELECT seller, buyer, day, notional FROM trades)
        SELECT uid, COUNT(*) AS n, SUM(notional) AS v FROM legs
        WHERE uid IN ({p58_str}) AND cp NOT IN ({p58_str}) AND CAST(day AS DATE) NOT IN ({p58_days_sql})
        GROUP BY 1 ORDER BY 1
        """
    ).df().set_index("uid")

    c8_taker = con.execute(
        f"""SELECT COUNT(*) AS n, SUM(notional) AS v, MIN(ts) AS first_ts,
                   SUM(CASE WHEN ts < '2026-09-25' THEN 1 ELSE 0 END) AS n_sep21_24,
                   SUM(CASE WHEN ts >= '2026-09-25' THEN 1 ELSE 0 END) AS n_sep25_27
            FROM trades WHERE taker IN ({c8_str})"""
    ).df().iloc[0]
    daily = con.execute("SELECT CAST(day AS DATE) AS d, SUM(notional) AS v FROM trades GROUP BY 1 ORDER BY 2, 1").df()

    # 13. Summary Metrics CSV (single source of truth for REPORT.md + verify_outputs.py)
    tier1_flagged_trades = int(k10_stats["int_trades"]) + int(p58_row["obs_trades"])
    tier1_flagged_vol = k10_int_vol + p58_vol
    summary_dict = {
        "dataset_sha256": sha256_file(csv_path),
        "n_trades": int(ov["n_trades"]),
        "n_dedup_trades": n_dedup_trades,
        "exact_dup_groups": int(ov["exact_dup_groups"]),
        "exact_dup_extra_rows": int(ov["exact_dup_extra_rows"]),
        "min_ts_utc": str(ov["min_ts"]),
        "max_ts_utc": str(ov["max_ts"]),
        "n_unique_accounts": int(ov["n_unique_accounts"]),
        "n_unique_takers": int(ov["n_unique_takers"]),
        "n_unique_makers": int(ov["n_unique_makers"]),
        "n_direct_self_trades": int(ov["n_self_trades"]),
        "min_price": round(float(ov["min_price"]), 4),
        "max_price": round(float(ov["max_price"]), 4),
        "mean_price": round(float(ov["mean_price"]), 4),
        "total_base_vol": round(float(ov["total_base"]), 2),
        "total_notional_usd": round(float(ov["total_notional"]), 2),
        "pairs_tested_ge5": int(len(pairs_df)),
        "tier1_accounts_count": sum(len(c) for c in t1_comps),
        "tier1_edges": len(t1_edges),
        "tier1_component_sizes": ";".join(str(len(c)) for c in t1_comps),
        "tier1_worst_log10_p_bonferroni": round(
            float(t1_edges["log10_p"].max()) + float(np.log10(comb(int(ov["n_unique_accounts"]), 2))), 2
        ),
        "non_tier1_gated_max_trade_lift": round(float(top_non_t1["trade_lift"]), 2),
        "non_tier1_gated_max_trade_lift_pair": f"{int(top_non_t1['u'])}-{int(top_non_t1['v'])}",
        "event_level_pairs_ge5": len(ev_pairs),
        "event_level_k10_agg_trade_lift": round(float(ev_k10["obs_trades"].sum() / ev_k10["exp_trades"].sum()), 2),
        "event_level_k10_min_edge_trade_lift": round(float(ev_k10["trade_lift"].min()), 2),
        "event_level_pair58_trade_lift": round(float(ev_p58["trade_lift"]), 2),
        "event_level_tier1_edges": len(ev_t1_edges),
        "event_level_tier1_component_sizes": ";".join(str(len(c)) for c in ev_t1_comps),
        "bucket_5min_k10_min_edge_trade_lift": round(float(k10_p58_metrics(bucket_pairs["5min"])[0]["trade_lift"].min()), 2),
        "bucket_1min_k10_min_edge_trade_lift": round(float(k10_p58_metrics(bucket_pairs["1min"])[0]["trade_lift"].min()), 2),
        "bucket_5min_tier1_edges": len(bucket_screen["5min"][0]),
        "bucket_5min_tier1_component_sizes": ";".join(str(len(c)) for c in bucket_screen["5min"][1]),
        "bucket_1min_tier1_edges": len(bucket_screen["1min"][0]),
        "bucket_5min_non_tier1_gated_max_trade_lift": round(float(bucket_top_other["5min"]["trade_lift"]), 2),
        "bucket_5min_non_tier1_gated_max_trade_lift_pair": f"{int(bucket_top_other['5min']['u'])}-{int(bucket_top_other['5min']['v'])}",
        "bucket_1min_non_tier1_gated_max_trade_lift": round(float(bucket_top_other["1min"]["trade_lift"]), 2),
        "bucket_1min_non_tier1_gated_max_trade_lift_pair": f"{int(bucket_top_other['1min']['u'])}-{int(bucket_top_other['1min']['v'])}",
        "dedup_pairs_ge5": len(dedup_pairs),
        "dedup_tier1_edges": len(dedup_t1_edges),
        "dedup_tier1_component_sizes": ";".join(str(len(c)) for c in dedup_t1_comps),
        "dedup_tier1_same_edges_and_components": bool(
            dedup_t1_comps == t1_comps
            and set(zip(dedup_t1_edges["u"], dedup_t1_edges["v"])) == set(zip(t1_edges["u"], t1_edges["v"]))
        ),
        "dup_rows_non_k10_accounts_touched": len(dj_t),
        "dup_rows_touched_flat_raw": int((dj_t["net_base"] == 0).sum()),
        "dup_rows_touched_flat_dedup": int((dj_t["net_base_dd"] == 0).sum()),
        "dup_rows_touched_expected_flat": round(dup_expected_flat, 1),
        "accounts_flat_count": int((accts_df["net_base"] == 0).sum()),
        "accounts_flat_pct": round(100.0 * float((accts_df["net_base"] == 0).mean()), 1),
        "accounts_ge300_legs_flat_pct": round(
            100.0 * float((accts_df.loc[accts_df["legs"] >= 300, "net_base"] == 0).mean()), 1
        ),
        "k10_max_outside_share_pct": round(float(k10_reach["pct_vs_k10"]), 2),
        "k10_max_outside_share_uid": int(k10_reach["uid"]),
        "daily_notional_min_usd": round(float(daily["v"].iloc[0]), 2),
        "daily_notional_min_date": str(daily["d"].iloc[0])[:10],
        "daily_notional_max_usd": round(float(daily["v"].iloc[-1]), 2),
        "daily_notional_max_date": str(daily["d"].iloc[-1])[:10],
        "tier1_flagged_trades": tier1_flagged_trades,
        "tier1_flagged_trade_pct": round(100.0 * tier1_flagged_trades / int(ov["n_trades"]), 4),
        "tier1_flagged_notional_usd": round(tier1_flagged_vol, 2),
        "tier1_flagged_notional_pct": round(100.0 * tier1_flagged_vol / float(ov["total_notional"]), 4),
        "k10_internal_trades": int(k10_stats["int_trades"]),
        "k10_internal_notional_usd": round(k10_int_vol, 2),
        "k10_internal_mkt_pct": round(100.0 * k10_int_vol / float(ov["total_notional"]), 4),
        "k10_gross_notional_usd": round(k10_gross_vol, 2),
        "k10_internal_share_of_gross_pct": round(k10_int_pct_of_gross, 2),
        "k10_internal_share_of_maker_pct": round(k10_int_pct_of_maker, 2),
        "k10_ext_trades": int(k10_stats["taker_ext_trades"]) + int(k10_stats["maker_ext_trades"]),
        "k10_taker_ext_trades": int(k10_stats["taker_ext_trades"]),
        "k10_taker_ext_same_ms_as_int": int(k10_stats["taker_ext_same_ms_as_int"]),
        "k10_taker_ext_same_ms_pct": round(
            100.0 * int(k10_stats["taker_ext_same_ms_as_int"]) / int(k10_stats["taker_ext_trades"]), 2
        ),
        "k10_spillover_sweeps": int(k10_spill["n_spillover_sweeps"]),
        "k10_spillover_int_inside_ext": int(k10_spill["int_inside_ext"]),
        "k10_spillover_int_equal_ext": int(k10_spill["int_equal_ext"]),
        "k10_spillover_int_worse_ext": int(k10_spill["int_worse_ext"]),
        "k10_agg_trade_lift": round(k10_agg_t_lift, 2),
        "k10_agg_vol_lift": round(k10_agg_v_lift, 2),
        "k10_min_edge_trade_lift": round(float(k10_pairs["trade_lift"].min()), 2),
        "k10_max_edge_trade_lift": round(float(k10_pairs["trade_lift"].max()), 2),
        "k10_core3_avg_trades_per_pair": round(float(core3_edges["obs_trades"].mean()), 1),
        "k10_other42_avg_trades_per_pair": round(
            float(k10_pairs[~k10_pairs.index.isin(core3_edges.index)]["obs_trades"].mean()), 1
        ),
        "k10_combined_net_base": round(float(k10_stats["final_cum_base"]), 4) + 0.0,
        "k10_min_cum_base": round(float(k10_stats["min_cum_base"]), 2),
        "k10_max_cum_base": round(float(k10_stats["max_cum_base"]), 2),
        "k10_combined_gross_pnl_usd": round(float(k10_stats["final_cash_pnl"]), 2),
        "k10_fee_drag_2bp_usd": round(k10_fee_2bp, 2),
        "k10_fee_drag_5bp_2bp_usd": round(k10_fee_5bp, 2),
        "k10_peak_hr_int_pct": round(float(k10_stats["peak_hr_int_pct"]), 2),
        "k10_peak_hr_utc": str(k10_stats["peak_hr_ts"]),
        "tier1_peak_hr_pct": round(float(k10_stats["peak_hr_tier1_pct"]), 2),
        "tier1_peak_hr_utc": str(k10_stats["peak_hr_tier1_ts"]),
        "k10_mc_200k_zero_hits": k10_mc_zero_hits,
        "k10_mc_200k_within_10_hits": k10_mc_within_10,
        "k10_exact_sign_hits_of_1024": sign_hits,
        "k10_mc_pool_size": len(pool_tenths),
        "k10_mc_zero_hits_95pct_upper_bound": float(f"{3.0 / n_mc:.2g}") if k10_mc_zero_hits == 0 else np.nan,
        "pair58_trades": int(p58_row["obs_trades"]),
        "pair58_notional_usd": round(p58_vol, 2),
        "pair58_mkt_pct": round(100.0 * p58_vol / float(ov["total_notional"]), 4),
        "pair58_trade_lift": round(float(p58_row["trade_lift"]), 2),
        "pair58_vol_lift": round(float(p58_row["vol_lift"]), 2),
        "pair58_reciprocity": round(float(p58_row["reciprocity"]), 5),
        "pair58_within_10s_grid": p58_within_10s,
        "pair58_within_12s_grid": p58_within_12s,
        "pair58_exact_mirror_pairs": p58_mirror_pairs,
        "pair58_net_base": round(p58_net_58_base, 4),
        "pair58_net_cash_usd": round(p58_net_58_cash, 2),
        "pair58_grid_offset_min_s": float(p58_offsets.min()),
        "pair58_grid_offset_max_s": float(p58_offsets.max()),
        "pair58_grid_offset_median_s": round(float(p58_offsets.median()), 4),
        "pair58_bilateral_days": ";".join(p58_days),
        **{
            f"pair58_{uid}_ext_noncampaign_{k}": (int(p58_ext.loc[uid, "n"]) if k == "trades" else round(float(p58_ext.loc[uid, "v"]), 2))
            for uid in pair58_ids for k in ("trades", "notional_usd")
        },
        **{
            f"block_5968_7572_fill{i}_{k}": v
            for i, r in ((1, bf1), (2, bf2))
            for k, v in (
                ("utc", str(r["ts"])), ("price", float(r["price"])), ("amt", float(r["amt"])),
                ("other_takers_1s", int(r["other_takers_1s"])), ("other_tokens_1s", round(float(r["other_tokens_1s"]), 1)),
                ("sweep_far_px", float(r["sweep_far_px"])),
            )
        },
        "pair5968_7572_notional_usd": round(float(p5968_7572["obs_vol"]), 2),
        "pair5968_7572_role_vol_lift": round(float(p5968_7572["role_vol_lift"]), 2),
        "acct5487_churn_trades": int(a5487_stats["churn_trades"]),
        "acct5487_exact_flips_5s": int(a5487_stats["exact_flips_5s"]),
        "acct5487_churn_cashflow_usd": round(float(a5487_stats["churn_cashflow"]), 2),
        "acct5487_dump_sell_amt": round(float(a5487_stats["dump_sell_amt"]), 2),
        "acct5487_dump_sell_notional_usd": round(float(a5487_stats["dump_sell_notional"]), 2),
        "churn_top1_uid": churn_uid,
        "churn_top1_flips": int(churn_df["flips"].iloc[0]),
        "churn_top2_uid": micro_uid,
        "churn_top2_flips": micro_flips,
        "churn_next_max_flips": int(churn_df["flips"].iloc[2]),
        "acct5487_churn_start_utc": str(cd["start"]),
        "acct5487_churn_end_utc": str(cd["end"]),
        "acct5487_churn_span_min": round(cd["span_min"], 1),
        "acct5487_burst_trades": cd["burst_trades"],
        "acct5487_burst_start_utc": str(cd["burst_start"]),
        "acct5487_churn_makers": cd["makers_churn"],
        "acct5487_week_makers": cd["makers_week"],
        "acct5487_flips_in_churn": cd["flips_churn"],
        "acct5487_median_flip_gap_s": round(cd["median_flip_gap_s"], 3),
        "acct5487_sell_burst1_amt": round(cd["sells1_amt"], 1),
        "acct5487_sell_burst1_end_utc": str(cd["sells1_end"]),
        "acct5487_sell_burst2_amt": round(cd["sells2_amt"], 1),
        "acct5487_sell_burst2_start_utc": str(cd["sells2_start"]),
        "acct5487_sell_burst2_end_utc": str(cd["sells2_end"]),
        "acct5487_buys_after_split": cd["buys_after_n"],
        "acct5487_buys_after_split_amt": round(cd["buys_after_amt"], 1),
        "acct5487_last_trade_utc": str(cd["last_ts"]),
        "acct595_busiest_day": str(micro_day["d"])[:10],
        "acct595_busiest_day_trades": int(micro_day["n"]),
        "acct595_busiest_day_span_min": round(float(micro_day["span_min"]), 1),
        "acct595_busiest_day_notional_usd": round(float(micro_day["v"]), 2),
        "acct595_week_trades": int(accts_map.loc[micro_uid, "legs"]),
        "acct595_week_gross_notional_usd": round(float(accts_map.loc[micro_uid, "gross_notional"]), 2),
        "g10_n_accounts": len(g10_ids),
        "g10_internal_trades": int(g10_totals["int_trades"]),
        "g10_internal_notional_usd": round(float(g10_totals["int_notional"]), 2),
        "g10_internal_vol_pct": round(float(g10_totals["int_vol_pct"]), 2),
        "g10_agg_trade_lift": round(g10_agg_t_lift, 2),
        "g10_agg_vol_lift": round(g10_agg_v_lift, 2),
        "g10_co_ms_same_side_pct": round(float(g10_co["pct_same_side"]), 2),
        "g10_combined_net_base": round(float(g10_totals["combined_net_base"]), 2),
        "cofire100_component_sizes": ";".join(str(len(c)) for c in cofire100_comps),
        "cofire100_component_members": "|".join(";".join(map(str, c)) for c in cofire100_comps),
        "clone8_n_accounts": len(clone8_ids),
        "clone8_gross_notional_usd": round(float(c8_stats["combined_gross_notional"]), 2),
        "clone8_internal_trades": int(c8_stats["int_trades"]),
        "clone8_internal_notional_usd": round(float(c8_stats["int_notional"]), 2),
        "clone8_internal_vol_pct": round(float(c8_stats["int_vol_pct"]), 2),
        "clone8_agg_trade_lift": round(c8_agg_t_lift, 2),
        "clone8_mean_hourly_cosine": round(clone8_mean_cos, 4),
        "clone8_taker_fills": int(c8_taker["n"]),
        "clone8_taker_fills_sep21_24": int(c8_taker["n_sep21_24"]),
        "clone8_taker_fills_sep25_27": int(c8_taker["n_sep25_27"]),
        "clone8_taker_notional_usd": round(float(c8_taker["v"]), 2),
        "clone8_first_taker_fill_utc": str(c8_taker["first_ts"]),
        "twap_1141_all_trades": int(twap_1141["n_1141_all"]),
        "twap_1141_listed_twap_trades": int(twap_1141["n_1141_twap"]),
        "twap_avg_other_sec_trades": round(float(twap_1141["avg_other_sec_n"]), 1),
    }

    pd.DataFrame([{"metric": k, "value": v} for k, v in summary_dict.items()]).to_csv(
        findings_dir / "summary_metrics.csv", index=False, lineterminator="\n"
    )

    # Also print crisp run summary
    print("=== PIPELINE COMPLETE ===")
    print(f"Dataset: {csv_path} ({summary_dict['n_trades']:,} trades, ${summary_dict['total_notional_usd']:,.2f})")
    print(f"Tier 1 accounts: {summary_dict['tier1_accounts_count']} (K10={k10_ids}, Pair={pair58_ids})")
    print(f"Tier 1 flagged: {tier1_flagged_trades:,} trades, ${tier1_flagged_vol:,.2f} ({summary_dict['tier1_flagged_notional_pct']:.3f}% of mkt)")
    print(f"K10: {summary_dict['k10_internal_trades']:,} int trades, ${summary_dict['k10_internal_notional_usd']:,.2f}, "
          f"agg_t_lift={summary_dict['k10_agg_trade_lift']}x, pooled_net_base={summary_dict['k10_combined_net_base']}, "
          f"mc_zero_hits={k10_mc_zero_hits}/{n_mc}, sign_hits={sign_hits}/1024")
    print(f"Pair 58-8240: {summary_dict['pair58_trades']} trades, ${summary_dict['pair58_notional_usd']:,.2f}, "
          f"t_lift={summary_dict['pair58_trade_lift']}x, v_lift={summary_dict['pair58_vol_lift']}x, "
          f"mirror_pairs={p58_mirror_pairs}, grid_10s={p58_within_10s}/{summary_dict['pair58_trades']}")
    print(f"G10 Sync Fleet: {len(g10_ids)} accts ({g10_ids}), int_pct={summary_dict['g10_internal_vol_pct']}%, "
          f"same_side={summary_dict['g10_co_ms_same_side_pct']}%")
    print(f"Clone-8 MM: {len(clone8_ids)} accts ({clone8_ids}), gross=${summary_dict['clone8_gross_notional_usd']:,.1f}, "
          f"int_pct={summary_dict['clone8_internal_vol_pct']}%")
    return summary_dict


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    default_csv = root / "raw_data" / "xms-challenge-data.csv"
    parser = argparse.ArgumentParser(description="Run Issue #1236 wash trading investigation pipeline")
    parser.add_argument("--input", type=Path, default=default_csv, help="Path to xms-challenge-data.csv")
    parser.add_argument("--out-dir", type=Path, default=root, help="Submission root directory")
    parser.add_argument("--download", action="store_true", help="Download dataset if missing")
    args = parser.parse_args()

    csv_path = args.input
    if not csv_path.exists():
        if not args.download:
            raise SystemExit(f"Dataset not found at {csv_path}; pass --input or --download")
        download_dataset(csv_path)

    digest = sha256_file(csv_path)
    if digest != EXPECTED_SHA256:
        raise RuntimeError(f"Unexpected input dataset SHA-256: {digest} != {EXPECTED_SHA256}")

    run_pipeline(csv_path, args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
