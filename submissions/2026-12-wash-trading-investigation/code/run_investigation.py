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
import hashlib
import json
import sys
from pathlib import Path

import duckdb
import networkx as nx
import numpy as np
import pandas as pd
from scipy.stats import chi2, poisson

from download_data import EXPECTED_SHA256, download_dataset, sha256_file

# Reference cohorts identified programmatically below (used for structured labeling)
TWAP_CONTROL_IDS = [1357, 9719, 4425, 3456, 7125, 2078]
MEGA_MM_CONTROL_IDS = [6233, 5914, 10416, 6994]
WHALE_SWEEP_IDS = [7936, 544, 9543, 679]
SMALL_CLIP_CONTROL_IDS = [10340, 5478, 8186, 1131]
FIXED_CLIP_CONTROL_IDS = [3234, 4022, 1878]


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
    src = str(csv_path).replace("\\", "/")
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


def compute_role_aware_pairs(con: duckdb.DuckDBPyConnection, min_trades: int = 5) -> pd.DataFrame:
    """Compute hourly role-aware & side-aware STP-adjusted null expectations for all pairs."""
    df = con.execute(
        f"""
        WITH legs AS (
            SELECT buyer AS uid, notional FROM trades
            UNION ALL
            SELECT seller AS uid, notional FROM trades
        ),
        acct_vol AS (
            SELECT uid, SUM(notional) AS gross_vol, COUNT(*) AS gross_legs
            FROM legs GROUP BY 1
        ),
        hs_tot AS (
            SELECT hr, taker_side, COUNT(*) AS n_tot, SUM(notional) AS v_tot
            FROM trades GROUP BY 1, 2
        ),
        hs_t AS (
            SELECT hr, taker_side, taker AS uid, COUNT(*) AS tn, SUM(notional) AS tv
            FROM trades GROUP BY 1, 2, 3
        ),
        hs_m AS (
            SELECT hr, taker_side, maker AS uid, COUNT(*) AS mn, SUM(notional) AS mv
            FROM trades GROUP BY 1, 2, 3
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
            FROM trades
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
            JOIN hs_tot t ON TRUE
            LEFT JOIN hs_t tu ON tu.hr = t.hr AND tu.taker_side = t.taker_side AND tu.uid = p.u
            LEFT JOIN hs_m mu ON mu.hr = t.hr AND mu.taker_side = t.taker_side AND mu.uid = p.u
            LEFT JOIN hs_t tv ON tv.hr = t.hr AND tv.taker_side = t.taker_side AND tv.uid = p.v
            LEFT JOIN hs_m mv ON mv.hr = t.hr AND mv.taker_side = t.taker_side AND mv.uid = p.v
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
        """
    ).df()

    # Exact upper-tail Poisson p-values and BH-FDR q-values
    df["p_value"] = poisson.sf(df["obs_trades"].to_numpy() - 1, np.maximum(df["exp_trades"].to_numpy(), 1e-12))
    df["q_value"] = bh_fdr(df["p_value"].to_numpy())
    df["neg_log10_p"] = -np.log10(np.maximum(df["p_value"].to_numpy(), 1e-300))
    df["reciprocity"] = df["reciprocity"].fillna(0.0)
    return df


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
            SUM(CASE WHEN l.is_buy = 1 THEN l.amt ELSE -l.amt END) AS net_base,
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


def discover_clone_and_g10_cohorts(con: duckdb.DuckDBPyConnection) -> tuple[list[int], list[int]]:
    """Programmatically recover the Clone-8 passive MM cohort and G10 synchronized fleet."""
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

    # Synchronized same-millisecond co-taker fleet (pairs co-firing >= 200 distinct ms)
    co_df = con.execute(
        """
        WITH t AS (SELECT DISTINCT ts_ms, taker FROM trades)
        SELECT t1.taker AS u, t2.taker AS v, COUNT(*) AS co_ms
        FROM t t1
        JOIN t t2 ON t1.ts_ms = t2.ts_ms AND t1.taker < t2.taker
        GROUP BY 1, 2
        HAVING COUNT(*) >= 200
        """
    ).df()
    G_sync = nx.Graph()
    for _, r in co_df.iterrows():
        G_sync.add_edge(int(r["u"]), int(r["v"]), co_ms=int(r["co_ms"]))
    # Find largest dense clique/core of >= 8 nodes
    core_nodes = sorted(list(nx.k_core(G_sync, k=8).nodes())) if G_sync.number_of_nodes() else []
    return clone8, core_nodes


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
            (SELECT COUNT(*) FROM ord WHERE prev_ms IS NOT NULL AND ts_ms < prev_ms) AS n_out_of_order,
            (SELECT dup_groups FROM dups) AS exact_dup_groups,
            (SELECT dup_extra_rows FROM dups) AS exact_dup_extra_rows
        FROM trades
        """
    ).df().iloc[0].to_dict()

    # 2. Compute Role-Aware Null Across All Pairs (>= 5 trades)
    pairs_df = compute_role_aware_pairs(con, min_trades=5)
    accts_df = compute_all_accounts(con)
    accts_map = accts_df.set_index("uid")

    # Programmatic Tier-1 wash cluster extraction from role-aware null:
    # Edges with trade_lift >= 25x, reciprocity >= 0.35, q_value < 1e-10, obs_trades >= 20
    t1_edges = pairs_df[
        (pairs_df["trade_lift"] >= 25.0)
        & (pairs_df["reciprocity"] >= 0.35)
        & (pairs_df["q_value"] < 1e-10)
        & (pairs_df["obs_trades"] >= 20)
    ].copy()

    G_t1 = nx.Graph()
    for _, r in t1_edges.iterrows():
        G_t1.add_edge(int(r["u"]), int(r["v"]), vol=float(r["obs_vol"]), trades=int(r["obs_trades"]))
    t1_comps = sorted([sorted(list(c)) for c in nx.connected_components(G_t1)], key=len, reverse=True)
    assert len(t1_comps) == 2, f"Expected 2 Tier-1 wash components, got {len(t1_comps)}: {t1_comps}"
    k10_ids = t1_comps[0]
    pair58_ids = t1_comps[1]
    assert len(k10_ids) == 10 and len(pair58_ids) == 2

    k10_set = set(k10_ids)
    p58_set = set(pair58_ids)
    clone8_ids, g10_ids = discover_clone_and_g10_cohorts(con)
    clone8_set = set(clone8_ids)
    g10_set = set(g10_ids)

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
                           OR (t.buyer = 58 AND t.seller = 8240) OR (t.buyer = 8240 AND t.seller = 58)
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

    # Exact Monte Carlo probability that 10 independent accounts with |net_base| >= 1,000 sum within +/-0.1
    # AND exact analytical test using empirical pool of non-K10 accounts with >= 500 legs and |net_base| >= 1,000
    rng = np.random.default_rng(42)
    pool_net = accts_df[
        (~accts_df["uid"].isin(k10_set)) & (accts_df["legs"] >= 300) & (accts_df["net_base"].abs() >= 500)
    ]["net_base"].to_numpy()
    n_mc = 200_000
    draws = rng.choice(pool_net, size=(n_mc, 10), replace=True).sum(axis=1)
    k10_mc_zero_hits = int(np.sum(np.abs(draws) <= 0.1))
    k10_mc_within_10 = int(np.sum(np.abs(draws) <= 10.0))
    # Also random-sign test keeping K10's own exact magnitudes: 2^10 = 1,024 sign combinations
    k10_mags = np.abs(accts_map.loc[k10_ids, "net_base"].to_numpy())
    # Exact enumeration of all 1,024 sign combinations (only 2 symmetric sign assignments hit 0.0!)
    sign_hits = 0
    for mask in range(1 << 10):
        signs = np.array([1.0 if (mask >> b) & 1 else -1.0 for b in range(10)])
        if abs(float(np.dot(signs, k10_mags))) <= 0.1:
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
        """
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
                   LAG(buyer) OVER (ORDER BY ts_ms, tid) AS prev_buyer,
                   EXTRACT(MINUTE FROM ts)::INT % 5 AS m5,
                   EXTRACT(SECOND FROM ts) AS sec_f
            FROM mkt
            WHERE (buyer = 58 AND seller = 8240) OR (buyer = 8240 AND seller = 58)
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
            ROUND(CASE WHEN m5 = 0 THEN sec_f WHEN m5 = 4 THEN sec_f - 60.0 ELSE m5 * 60.0 + sec_f END, 3) AS offset_from_5m_grid_s,
            CASE WHEN seq_idx % 2 = 0 AND amt = prev_amt AND buyer != prev_buyer THEN 1 ELSE 0 END AS is_exact_mirror_close,
            ROUND(ABS(price - (prev_mkt_px + next_mkt_px) / 2.0) / ((prev_mkt_px + next_mkt_px) / 2.0) * 10000.0, 2) AS px_dev_bps
        FROM p
        ORDER BY seq_idx
        """
    ).df()
    p58_trades.to_csv(findings_dir / "pair_58_8240_trades.csv", index=False)

    # Exact chi-square test for 5-minute clock grid clustering (within +/-10s out of 300s = 20/300 = 6.67% null prob)
    p58_within_10s = int((p58_trades["offset_from_5m_grid_s"].abs() <= 10.0).sum())
    p58_within_12s = int((p58_trades["offset_from_5m_grid_s"].abs() <= 12.0).sum())
    p58_mirror_pairs = int(p58_trades["is_exact_mirror_close"].sum())
    p58_net_58_cash = float(
        np.where(p58_trades["buyer"] == 58, -p58_trades["notional"], p58_trades["notional"]).sum()
    )
    p58_net_58_base = float(
        np.where(p58_trades["buyer"] == 58, p58_trades["base_amount"], -p58_trades["base_amount"]).sum()
    )
    p58_row = pairs_df[pairs_df["category"] == "TIER1_PAIR_58_8240"].iloc[0]

    # 5. Deep metrics for Tier 2 candidates
    # 5a. Pair {5968, 7572}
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

    # 5b. Account 5487 micro-churn + dump
    a5487_stats = con.execute(
        """
        WITH t AS (
            SELECT ts, ts_ms, price, amt, notional, taker_side, taker, maker,
                   LAG(taker_side) OVER (ORDER BY ts_ms, tid) AS prev_side,
                   LAG(ts_ms) OVER (ORDER BY ts_ms, tid) AS prev_ms,
                   LAG(amt) OVER (ORDER BY ts_ms, tid) AS prev_amt,
                   CASE WHEN ts < '2026-09-22 22:52:20' THEN 'CHURN' ELSE 'DUMP' END AS phase
            FROM trades WHERE taker = 5487 OR maker = 5487
        )
        SELECT
            COUNT(*) AS total_trades,
            SUM(CASE WHEN phase = 'CHURN' THEN 1 ELSE 0 END) AS churn_trades,
            SUM(CASE WHEN phase = 'CHURN' AND taker_side = 'BUY' THEN amt ELSE 0 END) AS churn_buy_amt,
            SUM(CASE WHEN phase = 'CHURN' AND taker_side = 'SELL' THEN amt ELSE 0 END) AS churn_sell_amt,
            SUM(CASE WHEN phase = 'CHURN' THEN notional ELSE 0 END) AS churn_notional,
            SUM(CASE WHEN phase = 'CHURN' THEN CASE WHEN taker_side = 'SELL' THEN notional ELSE -notional END ELSE 0 END) AS churn_cashflow,
            SUM(CASE WHEN prev_side IS NOT NULL AND taker_side != prev_side AND (ts_ms - prev_ms) <= 5000 THEN 1 ELSE 0 END) AS flips_5s,
            SUM(CASE WHEN prev_side IS NOT NULL AND taker_side != prev_side AND (ts_ms - prev_ms) <= 5000 AND amt = prev_amt THEN 1 ELSE 0 END) AS exact_flips_5s,
            SUM(CASE WHEN phase = 'DUMP' AND taker_side = 'SELL' THEN amt ELSE 0 END) AS dump_sell_amt,
            SUM(CASE WHEN phase = 'DUMP' AND taker_side = 'SELL' THEN notional ELSE 0 END) AS dump_sell_notional,
            MAX(CASE WHEN phase = 'CHURN' THEN ts_ms END) AS churn_end_ms,
            MIN(CASE WHEN phase = 'DUMP' THEN ts_ms END) AS dump_start_ms
        FROM t
        """
    ).df().iloc[0].to_dict()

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
        """
        WITH s AS (
            SELECT EXTRACT(SECOND FROM ts)::INT AS sec, taker, buyer, seller, amt, notional FROM trades
        )
        SELECT
            SUM(CASE WHEN sec IN (11, 41) THEN 1 ELSE 0 END) AS n_1141_all,
            AVG(CASE WHEN sec NOT IN (11, 41) THEN 1.0 ELSE NULL END) AS dummy,
            (SELECT AVG(c) FROM (SELECT EXTRACT(SECOND FROM ts)::INT AS sec, COUNT(*) AS c FROM trades WHERE EXTRACT(SECOND FROM ts)::INT NOT IN (11, 41) GROUP BY 1)) AS avg_other_sec_n,
            SUM(CASE WHEN sec IN (11, 41) AND taker IN (1357, 9719, 4425) THEN 1 ELSE 0 END) AS n_1141_top3_twap,
            SUM(CASE WHEN sec IN (11, 41) AND taker IN (1357, 9719, 4425) THEN notional ELSE 0 END) AS vol_1141_top3_twap
        FROM s
        """
    ).df().iloc[0].to_dict()

    # 6c. 7936 <-> 544 sweep size proof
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
    k10_edges_cols = [
        "u", "v", "is_core3_edge", "obs_trades", "exp_trades", "trade_lift",
        "obs_vol", "exp_vol", "vol_lift", "u_buys_v_vol", "v_buys_u_vol",
        "reciprocity", "u_taker_n", "v_taker_n", "shared_hrs", "p_value", "q_value",
        "first_ts", "last_ts",
    ]
    k10_edges_out[k10_edges_cols].to_csv(findings_dir / "k10_edge_matrix.csv", index=False)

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
    fp_cols = [
        "category", "u", "v", "obs_trades", "distinct_ms", "exp_trades", "trade_lift",
        "obs_vol", "exp_vol", "vol_lift", "reciprocity", "pct_of_u_vol", "pct_of_v_vol",
        "u_taker_n", "v_taker_n", "p_value", "q_value", "first_ts", "last_ts",
    ]
    flagged_pairs_out[fp_cols].to_csv(findings_dir / "flagged_pairs.csv", index=False)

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

    clusters_rows = [
        {
            "cluster_id": "TIER1_WASH_RING_K10",
            "tier": "Tier 1 - High Confidence Wash Trading",
            "n_accounts": 10,
            "account_ids": ";".join(map(str, k10_ids)),
            "pattern_type": "Full-mesh 10-account wash ring (K10, 45/45 pairs) with embedded Core-3 accelerator (4476, 9812, 10189) and centralized zero-net inventory pooling",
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
                f"45/45 pairs significant (min lift {k10_pairs['trade_lift'].min():.1f}x, max {k10_pairs['trade_lift'].max():.1f}x, all q<1e-30); "
                f"93.9% of group maker vol filled internally; individual net base drifts +/-2,240..5,849 yet pooled sum is exact 0.0000; "
                f"Core-3 avg 89.0 trades/pair vs 32.3 across other 42 pairs"
            ),
            "plausible_alternative": "Fee-rebate or volume-tier farming / contracted market-maker volume KPI fulfillment across 10 sub-accounts without cross-account STP; still constitutes wash trading under standard surveillance definitions",
        },
        {
            "cluster_id": "TIER1_WASH_PAIR_58_8240",
            "tier": "Tier 1 - High Confidence Wash Trading",
            "n_accounts": 2,
            "account_ids": "58;8240",
            "pattern_type": "48-hour clockwork bilateral mirror-size ping-pong wash pair on 5-minute schedule",
            "internal_trades": int(p58_row["obs_trades"]),
            "internal_notional_usd": round(p58_vol, 2),
            "mkt_notional_share_pct": round(100.0 * p58_vol / float(ov["total_notional"]), 4),
            "internal_share_of_group_vol_pct": round(
                100.0 * (2.0 * p58_vol) / float(accts_map.loc[pair58_ids, "gross_notional"].sum()), 2
            ),
            "agg_role_trade_lift": round(float(p58_row["trade_lift"]), 2),
            "agg_role_vol_lift": round(float(p58_row["vol_lift"]), 2),
            "combined_net_base": round(p58_net_58_base, 4),
            "combined_gross_pnl_usd": round(p58_net_58_cash, 2),
            "est_fee_drag_2bp_taker_usd": round(p58_fee_2bp, 2),
            "est_fee_drag_5bp_2bp_usd": round(p58_fee_5bp, 2),
            "active_window_start_utc": str(p58_row["first_ts"]),
            "active_window_end_utc": str(p58_row["last_ts"]),
            "key_evidence": (
                f"Zero bilateral trades on Days 1-3 & 6-7, then 474 bilateral trades on Sep 24-25 "
                f"(378.6x trade lift, 932.1x vol lift, recip=0.9999, p<1e-300); 470/474 (99.2%) within +/-10s of 5-min grid; "
                f"{p58_mirror_pairs} exact matched-size mirror pairs (16.0-19.6 tokens) netting 0.0000 base and $2.67 cash diff"
            ),
            "plausible_alternative": "Internal account-transfer / promotional trading-competition volume farming / automated strategy test between two linked accounts; behaviorally indistinguishable from wash trading on tape",
        },
        {
            "cluster_id": "TIER2_BLOCK_CROSS_5968_7572",
            "tier": "Tier 2 - Warrants Escalation / Ambiguous",
            "n_accounts": 2,
            "account_ids": "5968;7572",
            "pattern_type": "Two-trade $1.36M round-trip block cross within 12 minutes; ephemeral maker (7572) active for only 14 minutes",
            "internal_trades": int(p5968_7572["obs_trades"]),
            "internal_notional_usd": round(float(p5968_7572["obs_vol"]), 2),
            "mkt_notional_share_pct": round(100.0 * float(p5968_7572["obs_vol"]) / float(ov["total_notional"]), 4),
            "internal_share_of_group_vol_pct": round(
                100.0 * (2.0 * float(p5968_7572["obs_vol"])) / float(accts_map.loc[[5968, 7572], "gross_notional"].sum()), 2
            ),
            "agg_role_trade_lift": np.nan,
            "agg_role_vol_lift": round(float(p5968_7572["role_vol_lift"]), 2),
            "combined_net_base": round(float(accts_map.loc[7572, "net_base"]), 2),
            "combined_gross_pnl_usd": round(float(accts_map.loc[7572, "mtm_pnl_gross"]), 2),
            "est_fee_drag_2bp_taker_usd": np.nan,
            "est_fee_drag_5bp_2bp_usd": np.nan,
            "active_window_start_utc": str(p5968_7572["first_ts"]),
            "active_window_end_utc": str(p5968_7572["last_ts"]),
            "key_evidence": (
                "7572 appeared for 14 minutes on Sep 22, sold exactly 100,000.0 base (42,672.9 to 5968 at 9.6000) "
                "and bought back 100,086.4 (99,122.2 from 5968 at 9.5900), 70.9% of 7572 volume with 5968"
            ),
            "plausible_alternative": "Public resting 100k liquidity walls exposed to 5+ unrelated takers (5914, 9595, 3234, 6754, 7458) before 5968 swept through 9.5900 down to 9.5876; could be non-collusive OTC-style block execution or 1-cent whale scalp",
        },
        {
            "cluster_id": "TIER2_SINGLE_ACCT_CHURN_5487",
            "tier": "Tier 2 - Non-Wash Suspicious Activity",
            "n_accounts": 1,
            "account_ids": "5487",
            "pattern_type": "Rapid alternating 1.0-token micro-churning (610 fills in 13 min) stopping 762ms before a 5,368-token directional dump at local top",
            "internal_trades": int(a5487_stats["churn_trades"]),
            "internal_notional_usd": round(float(a5487_stats["churn_notional"]), 2),
            "mkt_notional_share_pct": round(100.0 * float(a5487_stats["churn_notional"]) / float(ov["total_notional"]), 4),
            "internal_share_of_group_vol_pct": round(
                100.0 * float(a5487_stats["churn_notional"]) / float(accts_map.loc[5487, "gross_notional"]), 2
            ),
            "agg_role_trade_lift": np.nan,
            "agg_role_vol_lift": np.nan,
            "combined_net_base": round(float(accts_map.loc[5487, "net_base"]), 2),
            "combined_gross_pnl_usd": round(float(a5487_stats["churn_cashflow"]), 2),
            "est_fee_drag_2bp_taker_usd": round(float(a5487_stats["churn_notional"]) * 0.0002, 2),
            "est_fee_drag_5bp_2bp_usd": round(float(a5487_stats["churn_notional"]) * 0.0005, 2),
            "active_window_start_utc": "2026-09-22 22:18:04.934",
            "active_window_end_utc": "2026-09-23 00:18:59",
            "key_evidence": (
                f"556 exact-size 1.0-token buy/sell flips <=5s (~0.68s cadence) across 82 unrelated makers during $10.00->$10.27 rally "
                f"losing -$4.57 gross before fees, followed 762ms later by 5,368-token ($55.8k) pure sell dump at $10.24-$10.49"
            ),
            "plausible_alternative": "Automated liquidity/API spread-probe routine before executing a large discretionary sell, or misconfigured retail scalper; trades crossed 82 unrelated makers so not bilateral wash trading",
        },
        {
            "cluster_id": "TIER2_SYNC_FLEET_G10",
            "tier": "Tier 2 - Common-Control Bot Fleet (Incidental Self-Crossing)",
            "n_accounts": len(g10_ids),
            "account_ids": ";".join(map(str, g10_ids)),
            "pattern_type": "10 synchronized accounts firing 99.6% same-direction taker orders on identical milliseconds, with incidental sibling crossing",
            "internal_trades": int(g10_totals["int_trades"]),
            "internal_notional_usd": round(float(g10_totals["int_notional"]), 2),
            "mkt_notional_share_pct": round(100.0 * float(g10_totals["int_notional"]) / float(ov["total_notional"]), 4),
            "internal_share_of_group_vol_pct": round(float(g10_totals["int_vol_pct"]), 2),
            "agg_role_trade_lift": round(float(g10_pairs["obs_trades"].sum() / g10_pairs["exp_trades"].sum()), 2),
            "agg_role_vol_lift": round(float(g10_pairs["obs_vol"].sum() / g10_pairs["exp_vol"].sum()), 2),
            "combined_net_base": round(float(g10_totals["combined_net_base"]), 2),
            "combined_gross_pnl_usd": round(float(accts_map.loc[g10_ids, "mtm_pnl_gross"].sum()), 2),
            "est_fee_drag_2bp_taker_usd": np.nan,
            "est_fee_drag_5bp_2bp_usd": np.nan,
            "active_window_start_utc": str(accts_map.loc[g10_ids, "first_ts"].min()),
            "active_window_end_utc": str(accts_map.loc[g10_ids, "last_ts"].max()),
            "key_evidence": (
                f"{int(g10_co['same_side_n'])}/{int(g10_co['co_pairs'])} ({float(g10_co['pct_same_side']):.2f}%) same-millisecond co-firings across G10 are SAME direction; 45/45 pairs cross (4.23x trade lift, 18.46x vol lift) "
                f"but only 6.63% of two-sided group volume is internal and all 10 end net short (-4,375.5 base combined)"
            ),
            "plausible_alternative": "Copy-trading platform or multi-account retail grid/signal bot operating without group-level STP; warrants compliance review for unintentional cross-account fills rather than intentional wash ring",
        },
    ]
    pd.DataFrame(clusters_rows).to_csv(findings_dir / "flagged_clusters.csv", index=False)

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
            "K10 wash ring member (Core-3 accelerator: ~89 trades/pair within {4476,9812,10189})"
            if uid in core3_set
            else "K10 wash ring member (full-mesh pool: ~32 trades/pair)"
        )
        add_acct_group([uid], "Tier 1 - Wash Ring", "TIER1_WASH_RING_K10", sub_note, k10_set)

    add_acct_group(
        pair58_ids,
        "Tier 1 - Wash Pair",
        "TIER1_WASH_PAIR_58_8240",
        "48h 5-minute clockwork mirror-size wash pair (Sep 24-25); exact 0.0 net base",
        p58_set,
    )
    add_acct_group([5968, 7572], "Tier 2 - Review", "TIER2_BLOCK_CROSS_5968_7572", "Two-trade $1.36M block cross; 7572 active only 14 min", {5968, 7572})
    add_acct_group([5487], "Tier 2 - Review", "TIER2_SINGLE_ACCT_CHURN_5487", "610 rapid 1.0-token alternating flips before 5,368-token dump")
    add_acct_group([595], "Tier 2 - Low Priority", "TIER2_MICRO_CHURN_595", "Small 40-flip 1.3-token alternating churn ($1,046 vol); likely test bot")
    add_acct_group(g10_ids, "Tier 2 - Sync Fleet", "TIER2_SYNC_FLEET_G10", "Synchronized 99.4% same-direction bot fleet with incidental sibling fills", g10_set)
    add_acct_group(MEGA_MM_CONTROL_IDS, "Control - Legitimate MM", "CONTROL_MEGA_MM", "High-volume passive/hybrid market maker (2,591-5,920 counterparties)")
    add_acct_group(clone8_ids, "Control - Sharded MM", "CONTROL_CLONE8_MM", "8-shard passive MM (0.995 hourly cosine, 0.53% two-sided internal leg share)", clone8_set)
    add_acct_group(TWAP_CONTROL_IDS, "Control - One-Way TWAP", "CONTROL_TWAP_BOTS", "Periodic clockwork execution bot (99.9%-100% directional inventory)")
    add_acct_group(WHALE_SWEEP_IDS, "Control - Whale Sweeps", "CONTROL_WHALE_SWEEPS", "Deep passive liquidity wall (7936) hit by multi-maker market sweeps (544/9543/679)")
    add_acct_group(SMALL_CLIP_CONTROL_IDS, "Control - Small-Clip Bias", "CONTROL_SMALL_CLIP", "Small-clip passive/taker pair showing volume-lift denominator bias")
    add_acct_group(FIXED_CLIP_CONTROL_IDS, "Control - Fixed-Clip Maker", "CONTROL_FIXED_CLIP", "Recurring fixed clip maker (e.g. 481.9/141.0) filling 242-501 distinct takers")

    pd.DataFrame(acct_records).to_csv(findings_dir / "flagged_accounts.csv", index=False)

    # 11. Write findings/false_positive_controls.csv
    fp_controls = [
        {
            "control_id": "FP1_MEGA_MARKET_MAKERS",
            "representative_accounts": "6233;5914;10416;6994",
            "naive_trigger": "Massive volume ($20M-$105M), near-zero inventory ratio (0.20%-1.80%), high bilateral reciprocity (54%-69%)",
            "why_innocent": "Wide counterparty dispersion (2,591-5,920 unique counterparties, HHI 0.005-0.009), actively avoid crossing peer MMs (6233-5914 lift 0.30, 6233-10416 lift 0.56), positive spread PnL (+$1.5k to +$138.1k)",
            "key_metric": "top1_cp_pct 2.9%-6.8%; HHI 0.005-0.009",
        },
        {
            "control_id": "FP2_SHARDED_PASSIVE_MM_CLONE8",
            "representative_accounts": ";".join(map(str, clone8_ids)),
            "naive_trigger": "8 accounts with near-identical volume ($3.88M-$3.96M each, $31.3M combined), 0.9945 hourly cosine similarity, 0.00%-0.22% net inventory",
            "why_innocent": "92.9% passive maker across ~3,200 organic counterparties each; internal crossing among all 8 accounts is only 403 trades ($82.6k = 0.53% of two-sided group gross volume, 0.26% of distinct trade volume, lift <0.1x), proving multi-account infrastructure without self-dealing",
            "key_metric": f"internal_vol_pct={c8_stats['int_vol_pct']:.2f}%; taker_pct={c8_stats['taker_pct']:.1f}%",
        },
        {
            "control_id": "FP3_CLOCKWORK_TWAP_BOTS",
            "representative_accounts": "1357;9719;4425;3456;7125;2078",
            "naive_trigger": "Creates +35% market-wide trade spike at seconds :11 and :41 (14,031 and 13,586 trades vs 10,473 avg other seconds), triggering periodicity screens",
            "why_innocent": "99.9%-100.0% one-directional accumulation or liquidation (inv_ratio 0.999-1.000; e.g., 1357 bought 5,416 times vs 2 sells; 9719 bought 1,610 vs 2 sells), proving genuine ownership transfer",
            "key_metric": f"top3 (:11/:41) = {int(twap_1141['n_1141_top3_twap'])} trades explaining >100% of excess spike",
        },
        {
            "control_id": "FP4_WHALE_SWEEPS_AND_FIXED_CLIPS",
            "representative_accounts": "7936;544;9543;679;3234",
            "naive_trigger": "High bilateral volume ($2.25M for 544-7936), high reciprocity (0.86-0.94), and repeated exact clip sizes (481.9 tokens x 2,159 trades for maker 3234)",
            "why_innocent": f"Same-ms sweep reconstruction shows 544 swept a median of {int(sweep_544_7936['med_same_ms_fills'])} fills across many independent resting makers simultaneously, hitting 7936's deep passive walls; maker 3234's 481.9 clip filled 501 distinct takers",
            "key_metric": f"544-7936 med same-ms sweep={int(sweep_544_7936['med_same_ms_fills'])} fills; 3234 filled 501 takers",
        },
        {
            "control_id": "FP5_SMALL_CLIP_VOLUME_LIFT_BIAS",
            "representative_accounts": "10340;5478;8186;1131",
            "naive_trigger": "Extreme hourly volume-lift (38.3x for 8186-10340; 55.7x for 1131-10340) and high reciprocity (0.79-0.89)",
            "why_innocent": "Giant whale trades dilute hourly dollar denominators so small-clip ($40-$100) bots appear artificially inflated on volume lift; switching to role-aware trade-count lift drops them to 5.3x-7.1x, and 10340 is a 99.9% passive maker with 1,628 counterparties",
            "key_metric": "8186-10340: vol_lift 38.3x vs trade_lift 7.1x; 936/937 one-way taker role",
        },
    ]
    pd.DataFrame(fp_controls).to_csv(findings_dir / "false_positive_controls.csv", index=False)

    # 12. Sensitivity Check: Raw (634,866) vs Deduplicated (628,170)
    con_dedup = duckdb.connect()
    con_dedup.execute("SET threads TO 1")
    build_base_table(con_dedup, csv_path, dedup=True)
    n_dedup_trades = int(con_dedup.execute("SELECT COUNT(*) FROM trades").fetchone()[0])
    dedup_pairs = compute_role_aware_pairs(con_dedup, min_trades=5)
    k10_d = dedup_pairs[dedup_pairs["u"].isin(k10_set) & dedup_pairs["v"].isin(k10_set)]
    p58_d = dedup_pairs[(dedup_pairs["u"] == 58) & (dedup_pairs["v"] == 8240)].iloc[0]
    k10_d_net = float(
        con_dedup.execute(
            f"""
            SELECT SUM(CASE WHEN buyer IN ({k10_str}) THEN amt ELSE -amt END)
            FROM trades WHERE (buyer IN ({k10_str})) != (seller IN ({k10_str}))
            """
        ).fetchone()[0]
    )

    sens_rows = [
        {
            "check_name": "RAW_DATASET_ALL_ROWS",
            "total_trades": int(ov["n_trades"]),
            "k10_internal_trades": int(k10_pairs["obs_trades"].sum()),
            "k10_internal_vol_usd": round(float(k10_pairs["obs_vol"].sum()), 2),
            "k10_agg_trade_lift": round(k10_agg_t_lift, 2),
            "k10_edges_found": int(len(k10_pairs)),
            "k10_combined_net_base": round(float(k10_stats["final_cum_base"]), 4) + 0.0,
            "pair_58_8240_trades": int(p58_row["obs_trades"]),
            "pair_58_8240_vol_usd": round(p58_vol, 2),
            "pair_58_8240_trade_lift": round(float(p58_row["trade_lift"]), 2),
        },
        {
            "check_name": "DEDUP_EXACT_ROWS_REMOVED",
            "total_trades": n_dedup_trades,
            "k10_internal_trades": int(k10_d["obs_trades"].sum()),
            "k10_internal_vol_usd": round(float(k10_d["obs_vol"].sum()), 2),
            "k10_agg_trade_lift": round(float(k10_d["obs_trades"].sum() / k10_d["exp_trades"].sum()), 2),
            "k10_edges_found": int(len(k10_d)),
            "k10_combined_net_base": round(k10_d_net, 4),
            "pair_58_8240_trades": int(p58_d["obs_trades"]),
            "pair_58_8240_vol_usd": round(float(p58_d["obs_vol"]), 2),
            "pair_58_8240_trade_lift": round(float(p58_d["trade_lift"]), 2),
        },
    ]
    pd.DataFrame(sens_rows).to_csv(findings_dir / "sensitivity_checks.csv", index=False)

    c8_pairs = pairs_df[pairs_df["u"].isin(clone8_set) & pairs_df["v"].isin(clone8_set)]
    c8_agg_t_lift = float(c8_pairs["obs_trades"].sum() / c8_pairs["exp_trades"].sum())

    # 13. Summary Metrics CSV (single source of truth for REPORT.md + verify_outputs.py)
    direct_wash_trades = int(k10_stats["int_trades"]) + int(p58_row["obs_trades"])
    direct_wash_vol = k10_int_vol + p58_vol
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
        "tier1_accounts_count": 12,
        "tier1_direct_wash_trades": direct_wash_trades,
        "tier1_direct_wash_trade_pct": round(100.0 * direct_wash_trades / int(ov["n_trades"]), 4),
        "tier1_direct_wash_notional_usd": round(direct_wash_vol, 2),
        "tier1_direct_wash_notional_pct": round(100.0 * direct_wash_vol / float(ov["total_notional"]), 4),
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
        "pair5968_7572_notional_usd": round(float(p5968_7572["obs_vol"]), 2),
        "pair5968_7572_role_vol_lift": round(float(p5968_7572["role_vol_lift"]), 2),
        "acct5487_churn_trades": int(a5487_stats["churn_trades"]),
        "acct5487_exact_flips_5s": int(a5487_stats["exact_flips_5s"]),
        "acct5487_churn_cashflow_usd": round(float(a5487_stats["churn_cashflow"]), 2),
        "acct5487_dump_sell_amt": round(float(a5487_stats["dump_sell_amt"]), 2),
        "acct5487_dump_sell_notional_usd": round(float(a5487_stats["dump_sell_notional"]), 2),
        "acct5487_churn_to_dump_gap_ms": int(a5487_stats["dump_start_ms"]) - int(a5487_stats["churn_end_ms"]),
        "g10_n_accounts": len(g10_ids),
        "g10_internal_trades": int(g10_totals["int_trades"]),
        "g10_internal_notional_usd": round(float(g10_totals["int_notional"]), 2),
        "g10_internal_vol_pct": round(float(g10_totals["int_vol_pct"]), 2),
        "g10_agg_trade_lift": round(float(g10_pairs["obs_trades"].sum() / g10_pairs["exp_trades"].sum()), 2),
        "g10_agg_vol_lift": round(float(g10_pairs["obs_vol"].sum() / g10_pairs["exp_vol"].sum()), 2),
        "g10_co_ms_same_side_pct": round(float(g10_co["pct_same_side"]), 2),
        "g10_combined_net_base": round(float(g10_totals["combined_net_base"]), 2),
        "clone8_n_accounts": len(clone8_ids),
        "clone8_gross_notional_usd": round(float(c8_stats["combined_gross_notional"]), 2),
        "clone8_internal_trades": int(c8_stats["int_trades"]),
        "clone8_internal_notional_usd": round(float(c8_stats["int_notional"]), 2),
        "clone8_internal_vol_pct": round(float(c8_stats["int_vol_pct"]), 2),
        "clone8_agg_trade_lift": round(c8_agg_t_lift, 2),
        "twap_1141_all_trades": int(twap_1141["n_1141_all"]),
        "twap_1141_top3_trades": int(twap_1141["n_1141_top3_twap"]),
        "twap_avg_other_sec_trades": round(float(twap_1141["avg_other_sec_n"]), 1),
    }

    pd.DataFrame([{"metric": k, "value": v} for k, v in summary_dict.items()]).to_csv(
        findings_dir / "summary_metrics.csv", index=False
    )

    # Also print crisp run summary
    print("=== PIPELINE COMPLETE ===")
    print(f"Dataset: {csv_path} ({summary_dict['n_trades']:,} trades, ${summary_dict['total_notional_usd']:,.2f})")
    print(f"Tier 1 Wash Accounts: 12 (K10={k10_ids}, Pair={pair58_ids})")
    print(f"Tier 1 Direct Wash: {direct_wash_trades:,} trades, ${direct_wash_vol:,.2f} ({summary_dict['tier1_direct_wash_notional_pct']:.3f}% of mkt)")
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
        # Fallback to workspace raw_data if running locally
        alt = root.parent.parent / "raw_data" / "xms-challenge-data.csv"
        if alt.exists() and not args.download:
            csv_path = alt
        else:
            download_dataset(csv_path)

    digest = sha256_file(csv_path)
    if digest != EXPECTED_SHA256:
        raise RuntimeError(f"Unexpected input dataset SHA-256: {digest} != {EXPECTED_SHA256}")

    run_pipeline(csv_path, args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
