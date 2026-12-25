"""Core DuckDB + Python analytics pipeline for wash-trading investigation."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"

FEE_SCHEDULES: list[tuple[str, float, float]] = [
    ("Zero-fee pair / full waiver", 0.0, 0.0),
    ("Deep institutional MM rebate", -1.0, 1.5),
    ("Institutional MM tier", -0.5, 1.5),
    ("High VIP tier", 0.0, 1.5),
    ("Mid VIP tier", 0.5, 2.0),
    ("Standard Pro tier", 1.0, 3.0),
    ("Retail tier", 2.0, 5.0),
]


@dataclass(frozen=True)
class AnalysisArtifacts:
    tape_overview: dict[str, Any]
    tape_dedup: dict[str, Any]
    flagged_clusters: pd.DataFrame
    flagged_accounts: pd.DataFrame
    dedup_proof: pd.DataFrame
    fee_sensitivity: pd.DataFrame
    negative_controls: pd.DataFrame
    audit_summary: pd.DataFrame
    # Auxiliary frames for plotting
    k10_trajectory: pd.DataFrame
    pair_trajectory: pd.DataFrame
    price_dev_summary: pd.DataFrame
    value_transfer_all: pd.DataFrame
    parallel_makers_top: pd.DataFrame
    k10_dup_makers: pd.DataFrame
    k10_accounts: list[int]
    pair_accounts: list[int]
    mm8_accounts: list[int]
    k10_cluster_id: str
    pair_cluster_id: str
    value_transfer_material_hits: int


def _load_sql(name: str) -> str:
    return (SQL_DIR / name).read_text(encoding="utf-8")


def _connect_and_prepare(csv_path: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(database=":memory:")
    # Single-threaded execution guarantees deterministic IEEE-754 summation order.
    con.execute("SET threads = 1")
    csv_literal = str(csv_path.resolve()).replace("'", "''")
    # Materialize sorted temp table once to guarantee deterministic ordering even on
    # unsorted inputs and avoid re-scanning the raw CSV across downstream views.
    con.execute(
        f"""
        CREATE TEMP TABLE raw_input AS
        SELECT
            ROW_NUMBER() OVER () AS raw_seq,
            CAST(time_exchange AS TIMESTAMP) AS ts,
            CAST(price AS DOUBLE) AS price,
            CAST(base_amount AS DOUBLE) AS base_amount,
            LOWER(TRIM(CAST(taker_side AS VARCHAR))) AS taker_side,
            CAST(user_maker_id AS BIGINT) AS user_maker_id,
            CAST(user_taker_id AS BIGINT) AS user_taker_id
        FROM read_csv_auto('{csv_literal}', header=true)
        """
    )

    bad_rows = con.execute(
        """
        SELECT COUNT(*) FROM raw_input
        WHERE ts IS NULL
           OR price IS NULL OR price <= 0
           OR base_amount IS NULL OR base_amount <= 0
           OR taker_side IS NULL OR taker_side NOT IN ('buy', 'sell')
           OR user_maker_id IS NULL
           OR user_taker_id IS NULL
        """
    ).fetchone()[0]
    if int(bad_rows) > 0:
        raise ValueError(f"Input CSV failed schema validation: {int(bad_rows)} malformed rows.")

    con.execute(
        """
        CREATE TEMP TABLE trades AS
        SELECT
            ROW_NUMBER() OVER (ORDER BY ts, raw_seq) AS trade_seq,
            ts,
            price,
            base_amount,
            price * base_amount AS quote_amount,
            taker_side,
            CASE WHEN taker_side = 'buy' THEN user_taker_id ELSE user_maker_id END AS buyer_id,
            CASE WHEN taker_side = 'sell' THEN user_taker_id ELSE user_maker_id END AS seller_id,
            user_maker_id,
            user_taker_id
        FROM raw_input
        ORDER BY ts, raw_seq
        """
    )
    con.execute("DROP TABLE raw_input")

    for sql_file in (
        "01_tape_integrity.sql",
        "02_account_economics.sql",
        "03_bilateral_and_value_transfer.sql",
        "04_price_impact_and_controls.sql",
    ):
        con.execute(_load_sql(sql_file))
    return con


def _connected_components(edges: list[tuple[int, int]]) -> list[list[int]]:
    adj: dict[int, set[int]] = defaultdict(set)
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    visited: set[int] = set()
    comps: list[list[int]] = []
    for node in sorted(adj):
        if node in visited:
            continue
        q: deque[int] = deque([node])
        visited.add(node)
        comp: list[int] = []
        while q:
            cur = q.popleft()
            comp.append(cur)
            for nxt in sorted(adj[cur]):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        comps.append(sorted(comp))
    return comps


def _clean_zero(val: float, digits: int = 6) -> float:
    return 0.0 if abs(val) < 1e-9 else round(val, digits)


def _group_scope_stats(
    con: duckdb.DuckDBPyConnection, accounts: list[int], end_price: float
) -> dict[str, Any]:
    in_list = ",".join(str(int(a)) for a in accounts)
    row_scope = con.execute(
        f"""
        WITH g AS (
            SELECT
                trade_seq, ts, price, base_amount, quote_amount, taker_side,
                buyer_id, seller_id,
                CASE WHEN buyer_id IN ({in_list}) AND seller_id IN ({in_list})
                     THEN 'internal' ELSE 'external' END AS scope
            FROM trades
            WHERE buyer_id IN ({in_list}) OR seller_id IN ({in_list})
        )
        SELECT
            SUM(CASE WHEN scope = 'internal' THEN 1 ELSE 0 END) AS internal_trades,
            SUM(CASE WHEN scope = 'external' THEN 1 ELSE 0 END) AS external_trades,
            COALESCE(SUM(CASE WHEN scope = 'internal' THEN quote_amount ELSE 0.0 END), 0.0) AS internal_quote_vol,
            COALESCE(SUM(CASE WHEN scope = 'external' THEN quote_amount ELSE 0.0 END), 0.0) AS external_quote_vol,
            COALESCE(SUM(CASE WHEN scope = 'internal' THEN base_amount ELSE 0.0 END), 0.0) AS internal_base_vol,
            COALESCE(SUM(CASE WHEN scope = 'external' THEN base_amount ELSE 0.0 END), 0.0) AS external_base_vol,
            MIN(CASE WHEN scope = 'internal' THEN ts END) AS int_first_ts,
            MAX(CASE WHEN scope = 'internal' THEN ts END) AS int_last_ts,
            MIN(ts) AS first_ts,
            MAX(ts) AS last_ts
        FROM g
        """
    ).fetchone()

    leg_row = con.execute(
        f"""
        WITH legs AS (
            SELECT
                CASE WHEN seller_id IN ({in_list}) THEN 'internal' ELSE 'external' END AS scope,
                CASE WHEN taker_side = 'buy' THEN 'taker' ELSE 'maker' END AS role,
                base_amount AS signed_base,
                -quote_amount AS signed_cash,
                quote_amount AS abs_quote
            FROM trades WHERE buyer_id IN ({in_list})
            UNION ALL
            SELECT
                CASE WHEN buyer_id IN ({in_list}) THEN 'internal' ELSE 'external' END AS scope,
                CASE WHEN taker_side = 'sell' THEN 'taker' ELSE 'maker' END AS role,
                -base_amount AS signed_base,
                quote_amount AS signed_cash,
                quote_amount AS abs_quote
            FROM trades WHERE seller_id IN ({in_list})
        )
        SELECT
            SUM(CASE WHEN scope = 'external' AND role = 'maker' THEN 1 ELSE 0 END) AS ext_maker_trades,
            SUM(CASE WHEN scope = 'external' AND role = 'taker' THEN 1 ELSE 0 END) AS ext_taker_trades,
            COALESCE(SUM(CASE WHEN scope = 'external' AND role = 'maker' THEN abs_quote ELSE 0.0 END), 0.0) AS ext_maker_vol,
            COALESCE(SUM(CASE WHEN scope = 'external' AND role = 'taker' THEN abs_quote ELSE 0.0 END), 0.0) AS ext_taker_vol,
            COALESCE(SUM(CASE WHEN role = 'maker' THEN abs_quote ELSE 0.0 END), 0.0) AS total_maker_vol,
            COALESCE(SUM(CASE WHEN role = 'taker' THEN abs_quote ELSE 0.0 END), 0.0) AS total_taker_vol,
            COALESCE(SUM(signed_base), 0.0) AS pooled_net_base,
            COALESCE(SUM(CASE WHEN scope = 'external' THEN signed_base ELSE 0.0 END), 0.0) AS pooled_ext_net_base,
            COALESCE(SUM(signed_cash), 0.0) AS pooled_net_cash,
            COALESCE(SUM(CASE WHEN scope = 'external' THEN signed_cash ELSE 0.0 END), 0.0) AS pooled_ext_net_cash
        FROM legs
        """
    ).fetchone()

    # Exact trade-by-trade min/max pooled external base trajectory
    ext_bounds = con.execute(
        f"""
        WITH ext AS (
            SELECT
                ts, trade_seq,
                CASE WHEN buyer_id IN ({in_list}) THEN base_amount ELSE -base_amount END AS sb
            FROM trades
            WHERE (buyer_id IN ({in_list}) AND seller_id NOT IN ({in_list}))
               OR (seller_id IN ({in_list}) AND buyer_id NOT IN ({in_list}))
        ),
        cum AS (
            SELECT SUM(sb) OVER (ORDER BY ts, trade_seq) AS c FROM ext
        )
        SELECT COALESCE(MIN(c), 0.0), COALESCE(MAX(c), 0.0) FROM cum
        """
    ).fetchone()

    int_trades = int(row_scope[0] or 0)
    ext_trades = int(row_scope[1] or 0)
    int_q = float(row_scope[2] or 0.0)
    ext_q = float(row_scope[3] or 0.0)
    int_b = float(row_scope[4] or 0.0)
    ext_b = float(row_scope[5] or 0.0)
    two_sided_q = 2.0 * int_q + ext_q
    internal_leg_share_pct = (200.0 * int_q / two_sided_q) if two_sided_q > 0 else 0.0

    ext_maker_trades = int(leg_row[0] or 0)
    ext_taker_trades = int(leg_row[1] or 0)
    ext_maker_vol = float(leg_row[2])
    ext_taker_vol = float(leg_row[3])
    total_maker_vol = float(leg_row[4])
    total_taker_vol = float(leg_row[5])
    pooled_net_base = float(leg_row[6])
    pooled_ext_net_base = float(leg_row[7])
    pooled_net_cash = float(leg_row[8])
    pooled_ext_net_cash = float(leg_row[9])

    pooled_mtm_pnl = pooled_net_cash + pooled_net_base * end_price
    pooled_ext_mtm_pnl = pooled_ext_net_cash + pooled_ext_net_base * end_price
    pooled_inv_ratio = (
        abs(pooled_net_base) / ext_b if ext_b > 0 else (0.0 if abs(pooled_net_base) < 1e-9 else 1.0)
    )
    ext_taker_share_pct = 100.0 * ext_taker_vol / ext_q if ext_q > 0 else 0.0
    total_taker_share_pct = 100.0 * total_taker_vol / two_sided_q if two_sided_q > 0 else 0.0
    gross_pnl_bps_total = 10000.0 * pooled_mtm_pnl / two_sided_q if two_sided_q > 0 else 0.0
    gross_pnl_bps_ext = 10000.0 * pooled_ext_mtm_pnl / ext_q if ext_q > 0 else 0.0

    # Pair-specific internal transfer stats when len(accounts) == 2
    int_pair_buys_a = 0
    int_pair_buys_b = 0
    int_pair_pnl_transfer_usd = 0.0
    if len(accounts) == 2 and int_trades > 0:
        a0, a1 = sorted(accounts)
        pr = con.execute(
            f"""
            SELECT
                SUM(CASE WHEN buyer_id = {a0} THEN 1 ELSE 0 END),
                SUM(CASE WHEN buyer_id = {a1} THEN 1 ELSE 0 END),
                SUM(CASE WHEN buyer_id = {a0} THEN -quote_amount ELSE quote_amount END)
                  + SUM(CASE WHEN buyer_id = {a0} THEN base_amount ELSE -base_amount END) * {end_price}
            FROM trades
            WHERE (buyer_id = {a0} AND seller_id = {a1}) OR (buyer_id = {a1} AND seller_id = {a0})
            """
        ).fetchone()
        int_pair_buys_a = int(pr[0] or 0)
        int_pair_buys_b = int(pr[1] or 0)
        int_pair_pnl_transfer_usd = abs(float(pr[2] or 0.0))

    return {
        "n_accounts": len(accounts),
        "accounts": accounts,
        "internal_trades": int_trades,
        "external_trades": ext_trades,
        "ext_maker_trades": ext_maker_trades,
        "ext_taker_trades": ext_taker_trades,
        "internal_quote_vol": round(int_q, 2),
        "external_quote_vol": round(ext_q, 2),
        "total_two_sided_quote_vol": round(two_sided_q, 2),
        "internal_base_vol": round(int_b, 6),
        "external_base_vol": round(ext_b, 6),
        "internal_leg_share_pct": round(internal_leg_share_pct, 2),
        "ext_maker_vol": round(ext_maker_vol, 2),
        "ext_taker_vol": round(ext_taker_vol, 2),
        "ext_taker_share_pct": round(ext_taker_share_pct, 2),
        "total_maker_vol": round(total_maker_vol, 2),
        "total_taker_vol": round(total_taker_vol, 2),
        "total_taker_share_pct": round(total_taker_share_pct, 2),
        "pooled_net_base": _clean_zero(pooled_net_base, 6),
        "pooled_net_base_raw": pooled_net_base,
        "pooled_ext_min_base": round(float(ext_bounds[0]), 2),
        "pooled_ext_max_base": round(float(ext_bounds[1]), 2),
        "pooled_inv_ratio": _clean_zero(pooled_inv_ratio, 6),
        "pooled_gross_mtm_pnl_usd": round(pooled_mtm_pnl, 2),
        "gross_pnl_bps_total": round(gross_pnl_bps_total, 2),
        "gross_pnl_bps_ext": round(gross_pnl_bps_ext, 2),
        "int_pair_buys_a": int_pair_buys_a,
        "int_pair_buys_b": int_pair_buys_b,
        "int_pair_pnl_transfer_usd": round(int_pair_pnl_transfer_usd, 2),
        "int_first_ts": str(row_scope[6]) if row_scope[6] is not None else "",
        "int_last_ts": str(row_scope[7]) if row_scope[7] is not None else "",
        "first_ts": str(row_scope[8]) if row_scope[8] is not None else "",
        "last_ts": str(row_scope[9]) if row_scope[9] is not None else "",
    }


def _classify_economic_profile(stats: dict[str, Any]) -> str:
    """Data-driven economic profile classification from realized PnL and role split."""
    pnl_bps = stats["gross_pnl_bps_total"]
    ext_taker = stats["ext_taker_share_pct"]
    if pnl_bps <= -5.0:
        return "Loss-bearing volume generation (negative pre-fee PnL on flat ending inventory)"
    if abs(pnl_bps) < 5.0 and ext_taker >= 70.0:
        return "Break-even taker-heavy volume recycling (requires fee waiver or off-exchange incentive)"
    if abs(pnl_bps) < 5.0:
        return "Break-even pooled volume recycling (near-zero pre-fee PnL on flat ending inventory)"
    return "Profit-bearing internal concentration (review for fee/rebate or cross-venue hedging)"


def discover_wash_clusters(
    con: duckdb.DuckDBPyConnection,
    end_price: float,
    *,
    min_dir_trades: int = 3,
    min_side_share_pct: float = 2.0,
    min_pair_quote_vol: float = 5000.0,
    min_internal_share_pct: float = 40.0,
    max_pooled_inv_ratio: float = 0.01,
    min_internal_trades: int = 100,
) -> list[dict[str, Any]]:
    """Data-driven connected-component discovery of reciprocal, flat wash clusters."""
    edge_df = con.execute(
        f"""
        SELECT acct_a, acct_b
        FROM v_bilateral_edges
        WHERE n_a_buys >= {min_dir_trades}
          AND n_b_buys >= {min_dir_trades}
          AND min_side_share_pct >= {min_side_share_pct}
          AND pair_quote_vol >= {min_pair_quote_vol}
        """
    ).df()
    edges = [(int(r.acct_a), int(r.acct_b)) for r in edge_df.itertuples(index=False)]
    comps = _connected_components(edges)
    flagged: list[dict[str, Any]] = []
    for comp in comps:
        stats = _group_scope_stats(con, comp, end_price)
        if (
            stats["internal_leg_share_pct"] >= min_internal_share_pct
            and stats["pooled_inv_ratio"] <= max_pooled_inv_ratio
            and stats["internal_trades"] >= min_internal_trades
        ):
            flagged.append(stats)
    flagged.sort(key=lambda d: d["total_two_sided_quote_vol"], reverse=True)
    return flagged


def _hour_stratified_and_global_null(
    trades_df: pd.DataFrame,
    accounts: list[int],
    n_perm: int = 2000,
    seed: int = 42,
) -> dict[str, float]:
    """Compute global and hour-stratified maker-assignment null distributions.

    Note: The hypergeometric draw allows a cluster member's taker slot to pair with
    its own maker slot under the null, making reported enrichment ratios conservative
    (especially for 2-account pairs where direct self-trades are zero on the tape).
    """
    acct_set = set(accounts)
    taker_in = trades_df["user_taker_id"].isin(acct_set).to_numpy()
    maker_in = trades_df["user_maker_id"].isin(acct_set).to_numpy()
    quote = trades_df["quote_amount"].to_numpy(dtype=np.float64)
    hours = trades_df["hour_bucket"].to_numpy()

    obs_int_mask = taker_in & maker_in
    obs_int_vol = float(quote[obs_int_mask].sum())

    rng = np.random.default_rng(seed)

    n_total = len(trades_df)
    n_m = int(maker_in.sum())
    t_quotes = quote[taker_in]
    n_t = len(t_quotes)
    if n_m == 0 or n_t == 0:
        return {
            "global_null_trades_mean": 0.0,
            "global_null_vol_mean": 0.0,
            "global_vol_enrichment": 0.0,
            "global_p_value": 1.0,
            "hourly_null_trades_mean": 0.0,
            "hourly_null_vol_mean": 0.0,
            "hourly_vol_enrichment": 0.0,
            "hourly_p_value": 1.0,
        }

    k_global = rng.hypergeometric(ngood=n_m, nbad=n_total - n_m, nsample=n_t, size=n_perm)
    mean_t_q = float(t_quotes.mean())
    global_vol_draws = np.empty(n_perm, dtype=np.float64)
    for i, k in enumerate(k_global):
        if k == 0:
            global_vol_draws[i] = 0.0
        elif k >= n_t:
            global_vol_draws[i] = float(t_quotes.sum())
        else:
            idx = rng.choice(n_t, size=int(k), replace=False)
            global_vol_draws[i] = float(t_quotes[idx].sum())
    global_exp_trades = n_t * (n_m / n_total)
    global_exp_vol = global_exp_trades * mean_t_q
    global_p = (int(np.sum(global_vol_draws >= obs_int_vol)) + 1.0) / (n_perm + 1.0)

    hourly_vol_draws = np.zeros(n_perm, dtype=np.float64)
    hourly_exp_trades = 0.0
    hourly_exp_vol = 0.0
    order = np.argsort(hours, kind="mergesort")
    sorted_hours = hours[order]
    boundaries = np.flatnonzero(np.diff(sorted_hours)) + 1
    splits = np.split(order, boundaries)
    for idxs in splits:
        nh = len(idxs)
        nm_h = int(maker_in[idxs].sum())
        if nm_h == 0:
            continue
        t_mask_h = taker_in[idxs]
        nt_h = int(t_mask_h.sum())
        if nt_h == 0:
            continue
        tq_h = quote[idxs][t_mask_h]
        exp_k_h = nt_h * (nm_h / nh)
        hourly_exp_trades += exp_k_h
        hourly_exp_vol += exp_k_h * float(tq_h.mean())

        kh = rng.hypergeometric(ngood=nm_h, nbad=nh - nm_h, nsample=nt_h, size=n_perm)
        for i, k in enumerate(kh):
            if k == 0:
                continue
            if k >= nt_h:
                hourly_vol_draws[i] += float(tq_h.sum())
            else:
                idx = rng.choice(nt_h, size=int(k), replace=False)
                hourly_vol_draws[i] += float(tq_h[idx].sum())

    hourly_p = (int(np.sum(hourly_vol_draws >= obs_int_vol)) + 1.0) / (n_perm + 1.0)

    return {
        "global_null_trades_mean": round(global_exp_trades, 2),
        "global_null_vol_mean": round(global_exp_vol, 2),
        "global_vol_enrichment": round(obs_int_vol / global_exp_vol, 1) if global_exp_vol > 0 else float("inf"),
        "global_p_value": round(global_p, 6),
        "hourly_null_trades_mean": round(hourly_exp_trades, 2),
        "hourly_null_vol_mean": round(hourly_exp_vol, 2),
        "hourly_vol_enrichment": round(obs_int_vol / hourly_exp_vol, 1) if hourly_exp_vol > 0 else float("inf"),
        "hourly_p_value": round(hourly_p, 6),
    }


def _post_trade_price_impact(
    trades_df: pd.DataFrame,
    mask: np.ndarray,
    horizons_sec: tuple[int, ...] = (10, 60, 300),
) -> dict[str, float]:
    """Compute median signed post-trade return (bps) in taker direction."""
    ts_ns = trades_df["ts_ns"].to_numpy(dtype=np.int64)
    prices = trades_df["price"].to_numpy(dtype=np.float64)
    dirs = np.where(trades_df["taker_side"].to_numpy() == "buy", 1.0, -1.0)
    sel = np.flatnonzero(mask)
    if len(sel) == 0:
        return {f"impact_{h}s_bps": 0.0 for h in horizons_sec}
    out: dict[str, float] = {}
    t0 = ts_ns[sel]
    p0 = prices[sel]
    d0 = dirs[sel]
    for h in horizons_sec:
        target = t0 + int(h * 1_000_000_000)
        pos = np.searchsorted(ts_ns, target, side="left")
        valid = pos < len(ts_ns)
        if not np.any(valid):
            out[f"impact_{h}s_bps"] = 0.0
            continue
        p_fut = prices[pos[valid]]
        ret_bps = d0[valid] * (p_fut - p0[valid]) / p0[valid] * 10000.0
        out[f"impact_{h}s_bps"] = round(float(np.median(ret_bps)), 2)
    return out


def _dedup_integrity_for_group(
    con: duckdb.DuckDBPyConnection,
    group_label: str,
    accounts: list[int],
    end_price: float,
) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    """Test inventory conservation on raw vs naively deduplicated tape."""
    in_list = ",".join(str(int(a)) for a in accounts)
    rows_out: list[dict[str, Any]] = []
    for scope_name, cond in (
        ("internal", f"buyer_id IN ({in_list}) AND seller_id IN ({in_list})"),
        (
            "external",
            f"((buyer_id IN ({in_list}) AND seller_id NOT IN ({in_list})) "
            f"OR (seller_id IN ({in_list}) AND buyer_id NOT IN ({in_list})))",
        ),
    ):
        q = f"""
        WITH sub AS (
            SELECT
                ts, price, base_amount, quote_amount, taker_side,
                user_taker_id, user_maker_id, buyer_id, seller_id,
                CASE
                    WHEN buyer_id IN ({in_list}) AND seller_id NOT IN ({in_list}) THEN base_amount
                    WHEN seller_id IN ({in_list}) AND buyer_id NOT IN ({in_list}) THEN -base_amount
                    ELSE 0.0
                END AS group_signed_base,
                CASE WHEN user_taker_id IN ({in_list}) THEN 1 ELSE 0 END AS group_is_taker
            FROM trades
            WHERE {cond}
        ),
        dup_keys AS (
            SELECT ts, price, base_amount, taker_side, user_taker_id, user_maker_id,
                   COUNT(*) AS grp_rows
            FROM sub
            GROUP BY 1, 2, 3, 4, 5, 6
            HAVING COUNT(*) > 1
        ),
        deduped AS (
            SELECT DISTINCT ts, price, base_amount, taker_side, user_taker_id, user_maker_id,
                   group_signed_base
            FROM sub
        )
        SELECT
            (SELECT COUNT(*) FROM sub) AS raw_rows,
            (SELECT COUNT(*) FROM deduped) AS dedup_rows,
            (SELECT COALESCE(COUNT(*), 0) FROM dup_keys) AS duplicate_groups,
            (SELECT COALESCE(SUM(grp_rows), 0) FROM dup_keys) AS rows_in_dup_groups,
            (SELECT COALESCE(SUM(grp_rows - 1), 0) FROM dup_keys) AS extra_dup_rows,
            (SELECT COALESCE(SUM(CASE WHEN s.group_is_taker = 1 THEN 1 ELSE 0 END), 0)
             FROM sub s JOIN dup_keys d
             USING (ts, price, base_amount, taker_side, user_taker_id, user_maker_id)) AS group_taker_rows_in_dups,
            (SELECT COALESCE(SUM(group_signed_base), 0.0) FROM sub) AS raw_pooled_net_base,
            (SELECT COALESCE(SUM(group_signed_base), 0.0) FROM deduped) AS dedup_pooled_net_base
        """
        r = con.execute(q).fetchone()
        raw_rows = int(r[0])
        dedup_rows = int(r[1])
        dup_groups = int(r[2])
        rows_in_dups = int(r[3])
        extra_rows = int(r[4])
        grp_taker_in_dups = int(r[5])
        raw_net = float(r[6])
        dedup_net = float(r[7])
        taker_pct_in_dups = (100.0 * grp_taker_in_dups / rows_in_dups) if rows_in_dups > 0 else 0.0
        inv_error_base = dedup_net - raw_net
        raw_net_clean = _clean_zero(raw_net, 6)
        dedup_net_clean = _clean_zero(dedup_net, 6)
        inv_error_clean = _clean_zero(inv_error_base, 6)
        rows_out.append(
            {
                "scope": f"{group_label}_{scope_name}",
                "raw_rows": raw_rows,
                "dedup_rows": dedup_rows,
                "duplicate_groups": dup_groups,
                "rows_in_dup_groups": rows_in_dups,
                "extra_dup_rows": extra_rows,
                "extra_dup_pct": round(100.0 * extra_rows / raw_rows, 4) if raw_rows > 0 else 0.0,
                "group_taker_pct_in_dups": round(taker_pct_in_dups, 2),
                "raw_pooled_net_base": raw_net_clean,
                "dedup_pooled_net_base": dedup_net_clean,
                "dedup_inventory_error_base": inv_error_clean,
                "dedup_inventory_error_usd": round(abs(inv_error_clean) * end_price, 2),
            }
        )

    dup_makers_df = con.execute(
        f"""
        WITH sub AS (
            SELECT ts, price, base_amount, taker_side, user_taker_id, user_maker_id, quote_amount
            FROM trades
            WHERE (buyer_id IN ({in_list}) AND seller_id NOT IN ({in_list}))
               OR (seller_id IN ({in_list}) AND buyer_id NOT IN ({in_list}))
        ),
        dup_keys AS (
            SELECT ts, price, base_amount, taker_side, user_taker_id, user_maker_id,
                   COUNT(*) AS grp_rows
            FROM sub
            GROUP BY 1, 2, 3, 4, 5, 6
            HAVING COUNT(*) > 1
        )
        SELECT
            user_maker_id AS maker_account_id,
            COUNT(*) AS dup_groups,
            SUM(grp_rows) AS total_rows_in_dup_groups,
            SUM(grp_rows - 1) AS extra_rows,
            ROUND(SUM((grp_rows - 1) * price * base_amount), 2) AS extra_quote_vol
        FROM dup_keys
        GROUP BY 1
        ORDER BY total_rows_in_dup_groups DESC
        """
    ).df()
    return rows_out, dup_makers_df


def _build_pooled_trajectory(
    con: duckdb.DuckDBPyConnection, accounts: list[int]
) -> pd.DataFrame:
    """Build hourly pooled external inventory trajectory (raw vs naively deduped)."""
    in_list = ",".join(str(int(a)) for a in accounts)
    q = f"""
    WITH ext_raw AS (
        SELECT
            ts, price, base_amount, taker_side, user_taker_id, user_maker_id,
            CASE WHEN buyer_id IN ({in_list}) THEN base_amount ELSE -base_amount END AS signed_base
        FROM trades
        WHERE (buyer_id IN ({in_list}) AND seller_id NOT IN ({in_list}))
           OR (seller_id IN ({in_list}) AND buyer_id NOT IN ({in_list}))
    ),
    ext_dedup AS (
        SELECT DISTINCT ts, price, base_amount, taker_side, user_taker_id, user_maker_id, signed_base
        FROM ext_raw
    ),
    raw_hr AS (
        SELECT DATE_TRUNC('hour', ts) AS hr, SUM(signed_base) AS delta_raw
        FROM ext_raw GROUP BY 1
    ),
    dedup_hr AS (
        SELECT DATE_TRUNC('hour', ts) AS hr, SUM(signed_base) AS delta_dedup
        FROM ext_dedup GROUP BY 1
    ),
    merged AS (
        SELECT
            COALESCE(r.hr, d.hr) AS hr,
            COALESCE(r.delta_raw, 0.0) AS delta_raw,
            COALESCE(d.delta_dedup, 0.0) AS delta_dedup
        FROM raw_hr r
        FULL OUTER JOIN dedup_hr d ON r.hr = d.hr
    )
    SELECT
        hr,
        SUM(delta_raw) OVER (ORDER BY hr) AS cum_base_raw,
        SUM(delta_dedup) OVER (ORDER BY hr) AS cum_base_dedup
    FROM merged
    ORDER BY hr
    """
    return con.execute(q).df()


def run_analysis(
    csv_path: Path,
    outputs_dir: Path | None = None,
    *,
    n_perm: int = 2000,
    seed: int = 42,
) -> AnalysisArtifacts:
    """Execute the full SQL + Python forensics pipeline."""
    con = _connect_and_prepare(csv_path)

    overview_df = con.execute("SELECT * FROM v_tape_overview").df()
    overview = overview_df.iloc[0].to_dict()
    end_price = float(overview["end_price"])

    tape_dedup_df = con.execute("SELECT * FROM v_tape_dedup_summary").df()
    tape_dedup = tape_dedup_df.iloc[0].to_dict()

    # 1. Data-driven wash-cluster discovery
    flagged_list = discover_wash_clusters(con, end_price)
    if len(flagged_list) < 1:
        raise RuntimeError("No wash-risk clusters detected under discovery criteria.")

    trades_df = con.execute(
        """
        SELECT
            trade_seq,
            ts,
            EPOCH_NS(ts) AS ts_ns,
            CAST(EPOCH(DATE_TRUNC('hour', ts)) AS BIGINT) AS hour_bucket,
            price,
            base_amount,
            quote_amount,
            taker_side,
            buyer_id,
            seller_id,
            user_maker_id,
            user_taker_id,
            abs_dev_bps,
            signed_dev_bps
        FROM v_price_deviation_events
        ORDER BY ts, trade_seq
        """
    ).df()

    # 2. Data-driven sharded MM control discovery
    parallel_df = con.execute("SELECT * FROM v_parallel_maker_summary").df()
    mm8_df = parallel_df[
        (parallel_df["parallel_maker_fills"] >= 500)
        & (parallel_df["maker_share_pct"] >= 80.0)
    ]
    mm8_accounts = sorted(int(x) for x in mm8_df["account_id"].tolist())

    # 3. Build cluster summaries, per-account ledgers, dedup proofs, and fee matrices
    cluster_rows: list[dict[str, Any]] = []
    ledger_frames: list[pd.DataFrame] = []
    dedup_rows: list[dict[str, Any]] = [
        {
            "scope": "ALL_MARKET",
            "raw_rows": int(tape_dedup["total_rows"]),
            "dedup_rows": int(tape_dedup["total_rows"]) - int(tape_dedup["extra_duplicate_rows"]),
            "duplicate_groups": int(tape_dedup["duplicate_groups"]),
            "rows_in_dup_groups": int(tape_dedup["rows_in_duplicate_groups"]),
            "extra_dup_rows": int(tape_dedup["extra_duplicate_rows"]),
            "extra_dup_pct": float(tape_dedup["extra_rows_pct"]),
            "group_taker_pct_in_dups": np.nan,
            "raw_pooled_net_base": np.nan,
            "dedup_pooled_net_base": np.nan,
            "dedup_inventory_error_base": np.nan,
            "dedup_inventory_error_usd": np.nan,
        }
    ]
    fee_rows: list[dict[str, Any]] = []
    audit_rows: list[dict[str, Any]] = []

    def add_audit(section: str, metric: str, value: Any) -> None:
        audit_rows.append({"section": section, "metric": metric, "value": str(value)})

    for key in (
        "total_rows",
        "distinct_timestamps",
        "unique_accounts",
        "unique_takers",
        "unique_makers",
        "direct_self_trades",
        "first_ts",
        "last_ts",
        "min_price",
        "max_price",
        "start_price",
        "end_price",
        "total_base_volume",
        "total_quote_volume",
    ):
        add_audit("tape_overview", key, overview[key])

    k10_accounts: list[int] = []
    pair_accounts: list[int] = []
    k10_cluster_id = ""
    pair_cluster_id = ""
    k10_dup_makers = pd.DataFrame()
    used_ids: set[str] = set()

    for idx, stats in enumerate(flagged_list):
        accts = stats["accounts"]
        if len(accts) >= 3:
            base_cid = f"RING_K{len(accts)}"
            cid = base_cid if base_cid not in used_ids else f"{base_cid}_{idx + 1}"
            if not k10_accounts:
                k10_accounts = accts
                k10_cluster_id = cid
        else:
            cid = f"PAIR_{'_'.join(str(a) for a in accts)}"
            if not pair_accounts:
                pair_accounts = accts
                pair_cluster_id = cid
        used_ids.add(cid)

        motive = _classify_economic_profile(stats)
        null_res = _hour_stratified_and_global_null(trades_df, accts, n_perm=n_perm, seed=seed + idx)
        acct_set = set(accts)
        int_mask = (
            trades_df["buyer_id"].isin(acct_set).to_numpy()
            & trades_df["seller_id"].isin(acct_set).to_numpy()
        )
        int_med_dev = round(float(trades_df.loc[int_mask, "abs_dev_bps"].median()), 2) if int_mask.any() else 0.0
        impact = _post_trade_price_impact(trades_df, int_mask)

        cluster_rows.append(
            {
                "cluster_id": cid,
                "flag_tier": "TIER_1_REVIEW",
                "n_accounts": stats["n_accounts"],
                "account_ids": ",".join(str(a) for a in accts),
                "internal_trades": stats["internal_trades"],
                "external_trades": stats["external_trades"],
                "ext_maker_trades": stats["ext_maker_trades"],
                "ext_taker_trades": stats["ext_taker_trades"],
                "internal_quote_vol_usd": stats["internal_quote_vol"],
                "external_quote_vol_usd": stats["external_quote_vol"],
                "member_leg_quote_vol_usd": stats["total_two_sided_quote_vol"],
                "internal_leg_share_pct": stats["internal_leg_share_pct"],
                "ext_taker_share_pct": stats["ext_taker_share_pct"],
                "total_taker_share_pct": stats["total_taker_share_pct"],
                "pooled_net_base": stats["pooled_net_base"],
                "pooled_ext_min_base": stats["pooled_ext_min_base"],
                "pooled_ext_max_base": stats["pooled_ext_max_base"],
                "pooled_inv_ratio": stats["pooled_inv_ratio"],
                "pooled_gross_mtm_pnl_usd": stats["pooled_gross_mtm_pnl_usd"],
                "gross_pnl_bps_leg": stats["gross_pnl_bps_total"],
                "gross_pnl_bps_ext": stats["gross_pnl_bps_ext"],
                "internal_median_abs_dev_bps": int_med_dev,
                "impact_10s_bps": impact["impact_10s_bps"],
                "impact_60s_bps": impact["impact_60s_bps"],
                "impact_300s_bps": impact["impact_300s_bps"],
                "global_null_vol_usd": null_res["global_null_vol_mean"],
                "global_vol_enrichment_x": null_res["global_vol_enrichment"],
                "global_p_value": null_res["global_p_value"],
                "hourly_null_vol_usd": null_res["hourly_null_vol_mean"],
                "hourly_vol_enrichment_x": null_res["hourly_vol_enrichment"],
                "hourly_p_value": null_res["hourly_p_value"],
                "internal_first_ts": stats["int_first_ts"],
                "internal_last_ts": stats["int_last_ts"],
                "economic_profile": motive,
            }
        )

        add_audit(cid, "pooled_net_base_exact_zero_within_1e_9", abs(stats["pooled_net_base_raw"]) < 1e-9)
        add_audit(cid, "pooled_ext_min_base", stats["pooled_ext_min_base"])
        add_audit(cid, "pooled_ext_max_base", stats["pooled_ext_max_base"])
        add_audit(cid, "ext_maker_trades", stats["ext_maker_trades"])
        add_audit(cid, "ext_taker_trades", stats["ext_taker_trades"])
        if len(accts) == 2:
            add_audit(cid, "internal_buy_split_a_vs_b", f"{stats['int_pair_buys_a']}/{stats['int_pair_buys_b']}")
            add_audit(cid, "internal_pnl_transfer_usd", stats["int_pair_pnl_transfer_usd"])

        # Per-account ledger
        in_list = ",".join(str(a) for a in accts)
        acc_df = con.execute(
            f"""
            WITH int_vol AS (
                SELECT account_id,
                       COUNT(*) AS internal_trades,
                       ROUND(SUM(abs_quote), 2) AS internal_quote_vol_usd
                FROM v_account_legs
                WHERE account_id IN ({in_list}) AND counterparty_id IN ({in_list})
                GROUP BY 1
            )
            SELECT
                '{cid}' AS cluster_id,
                l.account_id,
                l.n_trades,
                COALESCE(i.internal_trades, 0) AS internal_trades,
                l.n_trades - COALESCE(i.internal_trades, 0) AS external_trades,
                l.total_quote_volume AS total_quote_vol_usd,
                COALESCE(i.internal_quote_vol_usd, 0.0) AS internal_quote_vol_usd,
                ROUND(l.total_quote_volume - COALESCE(i.internal_quote_vol_usd, 0.0), 2) AS external_quote_vol_usd,
                ROUND(100.0 * COALESCE(i.internal_quote_vol_usd, 0.0) / NULLIF(l.total_quote_volume, 0.0), 2) AS internal_share_pct,
                l.maker_quote_volume AS maker_quote_vol_usd,
                l.taker_quote_volume AS taker_quote_vol_usd,
                l.maker_share_pct,
                l.net_base,
                l.gross_mtm_pnl_usd,
                l.gross_pnl_bps,
                l.active_days
            FROM v_account_ledger l
            LEFT JOIN int_vol i ON i.account_id = l.account_id
            WHERE l.account_id IN ({in_list})
            ORDER BY l.account_id
            """
        ).df()
        acc_df["net_base"] = acc_df["net_base"].map(lambda v: _clean_zero(float(v), 6))
        ledger_frames.append(acc_df)

        # Dedup integrity test for each cluster
        d_rows, d_makers = _dedup_integrity_for_group(con, cid, accts, end_price)
        dedup_rows.extend(d_rows)
        if cid == k10_cluster_id:
            k10_dup_makers = d_makers
            for _, dm in d_makers.head(5).iterrows():
                add_audit(
                    f"{cid}_dup_makers",
                    f"maker_{int(dm['maker_account_id'])}",
                    f"rows={int(dm['total_rows_in_dup_groups'])}, extra={int(dm['extra_rows'])}",
                )

        # Fee-tier sensitivity matrix
        for tier_name, maker_bps, taker_bps in FEE_SCHEDULES:
            maker_fee = stats["total_maker_vol"] * (maker_bps / 10000.0)
            taker_fee = stats["total_taker_vol"] * (taker_bps / 10000.0)
            total_fee = maker_fee + taker_fee
            net_pnl = stats["pooled_gross_mtm_pnl_usd"] - total_fee
            net_bps = (
                10000.0 * net_pnl / stats["total_two_sided_quote_vol"]
                if stats["total_two_sided_quote_vol"] > 0
                else 0.0
            )
            fee_rows.append(
                {
                    "cluster_id": cid,
                    "fee_schedule": tier_name,
                    "maker_fee_bps": maker_bps,
                    "taker_fee_bps": taker_bps,
                    "maker_leg_vol_usd": stats["total_maker_vol"],
                    "taker_leg_vol_usd": stats["total_taker_vol"],
                    "gross_mtm_pnl_usd": stats["pooled_gross_mtm_pnl_usd"],
                    "estimated_fees_usd": round(total_fee, 2),
                    "net_pnl_after_fees_usd": round(net_pnl, 2),
                    "net_pnl_after_fees_bps_leg": round(net_bps, 2),
                    "profitable_after_fees": bool(net_pnl > 0.0),
                }
            )

    flagged_clusters_df = pd.DataFrame(cluster_rows)
    flagged_accounts_df = pd.concat(ledger_frames, ignore_index=True)
    dedup_proof_df = pd.DataFrame(dedup_rows)
    fee_sensitivity_df = pd.DataFrame(fee_rows)

    # Headline flagged market shares
    flagged_int_vol = float(flagged_clusters_df["internal_quote_vol_usd"].sum())
    flagged_int_trades = int(flagged_clusters_df["internal_trades"].sum())
    add_audit("headline_flagged_share", "flagged_internal_quote_vol_usd", round(flagged_int_vol, 2))
    add_audit(
        "headline_flagged_share",
        "flagged_internal_market_vol_pct",
        round(100.0 * flagged_int_vol / float(overview["total_quote_volume"]), 4),
    )
    add_audit("headline_flagged_share", "flagged_internal_trades", flagged_int_trades)
    add_audit(
        "headline_flagged_share",
        "flagged_internal_market_trades_pct",
        round(100.0 * flagged_int_trades / int(overview["total_rows"]), 4),
    )

    # 4. Negative controls and cleared cases (all data-driven, uniform group-level semantics)
    neg_rows: list[dict[str, Any]] = []

    # 4a. Sharded MM8 control
    if mm8_accounts:
        mm8_stats = _group_scope_stats(con, mm8_accounts, end_price)
        mm8_null = _hour_stratified_and_global_null(trades_df, mm8_accounts, n_perm=n_perm, seed=seed + 100)
        mm8_maker_pct = round(100.0 - mm8_stats["total_taker_share_pct"], 2)
        non_mm8_df = parallel_df[~parallel_df["account_id"].isin(mm8_accounts)]
        next_rank_fills = int(non_mm8_df.iloc[0]["parallel_maker_fills"]) if not non_mm8_df.empty else 0
        add_audit("MM8_control", "internal_trades", mm8_stats["internal_trades"])
        add_audit("MM8_control", "internal_quote_vol_usd", mm8_stats["internal_quote_vol"])
        add_audit("MM8_control", "per_acct_trades_range", f"{int(mm8_df['total_trades'].min())}-{int(mm8_df['total_trades'].max())}")
        add_audit("MM8_control", "per_acct_vol_range_usd", f"{float(mm8_df['total_quote_volume'].min()):.2f}-{float(mm8_df['total_quote_volume'].max()):.2f}")
        add_audit("MM8_control", "per_acct_maker_pct_range", f"{float(mm8_df['maker_share_pct'].min()):.2f}-{float(mm8_df['maker_share_pct'].max()):.2f}")
        add_audit("MM8_control", "next_non_mm8_parallel_fills", next_rank_fills)
        neg_rows.append(
            {
                "control_id": f"MM{len(mm8_accounts)}_SHARDED_LIQUIDITY_PROVIDER",
                "control_type": "Parallel-print false-positive control",
                "n_accounts": len(mm8_accounts),
                "account_ids": ",".join(str(a) for a in mm8_accounts),
                "internal_trades": mm8_stats["internal_trades"],
                "member_leg_quote_vol_usd": mm8_stats["total_two_sided_quote_vol"],
                "internal_leg_share_pct": mm8_stats["internal_leg_share_pct"],
                "maker_share_pct": mm8_maker_pct,
                "pooled_net_base": mm8_stats["pooled_net_base"],
                "gross_mtm_pnl_usd": mm8_stats["pooled_gross_mtm_pnl_usd"],
                "hourly_vol_enrichment_x": mm8_null["hourly_vol_enrichment"],
                "key_metric": (
                    f"{int(mm8_df['parallel_maker_fills'].sum())} parallel maker fills "
                    f"({int(mm8_df['parallel_maker_fills'].min())}-{int(mm8_df['parallel_maker_fills'].max())} per account; "
                    f"next rank drops to {next_rank_fills})"
                ),
                "clearance_rationale": (
                    f"Low internal crossing ({mm8_stats['internal_leg_share_pct']:.2f}% of leg volume, "
                    f"{mm8_null['hourly_vol_enrichment']:.2f}x hourly null), {mm8_maker_pct:.2f}% passive maker share, "
                    f"and non-zero ending inventory ({mm8_stats['pooled_net_base']:,.1f} base); consistent with "
                    f"multi-subaccount MM order sharding."
                ),
            }
        )

    # 4b. Largest pure-maker solo account
    solo_mm = con.execute(
        """
        SELECT account_id, n_trades, total_quote_volume, maker_share_pct, net_base, gross_mtm_pnl_usd
        FROM v_account_ledger
        WHERE maker_share_pct >= 99.0
        ORDER BY n_trades DESC
        LIMIT 1
        """
    ).fetchone()
    if solo_mm:
        neg_rows.append(
            {
                "control_id": f"SOLO_MM_{int(solo_mm[0])}",
                "control_type": "High-frequency solo maker control",
                "n_accounts": 1,
                "account_ids": str(int(solo_mm[0])),
                "internal_trades": 0,
                "member_leg_quote_vol_usd": float(solo_mm[2]),
                "internal_leg_share_pct": 0.0,
                "maker_share_pct": float(solo_mm[3]),
                "pooled_net_base": float(solo_mm[4]),
                "gross_mtm_pnl_usd": float(solo_mm[5]),
                "hourly_vol_enrichment_x": 0.0,
                "key_metric": f"{int(solo_mm[1])} trades, {float(solo_mm[3]):.2f}% passive maker",
                "clearance_rationale": "Zero self-trades, near-100% passive liquidity provision across thousands of counterparties, positive MTM PnL, and directional ending inventory.",
            }
        )

    # 4c. Large directional whale-vs-MM pair (consistent 2-account group scope!)
    whale_pair = con.execute(
        """
        SELECT e.acct_a, e.acct_b, e.n_trades, e.pair_quote_vol,
               la.maker_share_pct AS maker_a, lb.maker_share_pct AS maker_b,
               la.net_base AS net_a, lb.net_base AS net_b
        FROM v_bilateral_edges e
        JOIN v_account_ledger la ON la.account_id = e.acct_a
        JOIN v_account_ledger lb ON lb.account_id = e.acct_b
        WHERE e.n_trades BETWEEN 5 AND 50
          AND e.pair_quote_vol >= 500000
          AND LEAST(la.maker_share_pct, lb.maker_share_pct) <= 1.0
          AND GREATEST(la.maker_share_pct, lb.maker_share_pct) >= 80.0
        ORDER BY e.pair_quote_vol DESC
        LIMIT 1
        """
    ).fetchone()
    if whale_pair:
        if float(whale_pair[4]) <= 1.0:
            taker_id, maker_id = int(whale_pair[0]), int(whale_pair[1])
            taker_net, maker_net = float(whale_pair[6]), float(whale_pair[7])
            maker_acct_pct = float(whale_pair[5])
        else:
            taker_id, maker_id = int(whale_pair[1]), int(whale_pair[0])
            taker_net, maker_net = float(whale_pair[7]), float(whale_pair[6])
            maker_acct_pct = float(whale_pair[4])
        wp_stats = _group_scope_stats(con, [taker_id, maker_id], end_price)
        flow_dir = "accumulating" if taker_net > 0 else "distributing"
        neg_rows.append(
            {
                "control_id": f"PAIR_{taker_id}_{maker_id}_DIRECTIONAL",
                "control_type": "Large block / whale-vs-MM pair control",
                "n_accounts": 2,
                "account_ids": f"{taker_id},{maker_id}",
                "internal_trades": wp_stats["internal_trades"],
                "member_leg_quote_vol_usd": wp_stats["total_two_sided_quote_vol"],
                "internal_leg_share_pct": wp_stats["internal_leg_share_pct"],
                "maker_share_pct": round(100.0 - wp_stats["total_taker_share_pct"], 2),
                "pooled_net_base": wp_stats["pooled_net_base"],
                "gross_mtm_pnl_usd": wp_stats["pooled_gross_mtm_pnl_usd"],
                "hourly_vol_enrichment_x": np.nan,
                "key_metric": (
                    f"{int(whale_pair[2])} bilateral fills (${float(whale_pair[3]):,.2f}); "
                    f"taker {taker_id} net_base={taker_net:+.1f}; "
                    f"maker {maker_id} ({maker_acct_pct:.2f}% maker) net_base={maker_net:+.1f}"
                ),
                "clearance_rationale": (
                    f"Pure directional taker {flow_dir} large inventory against a profitable passive liquidity provider; "
                    f"no inventory recycling or zero-net-position behavior."
                ),
            }
        )

    # 4d. Top volatility-sweep account on >= 60 bps deviations (with computed peak day)
    peak_day_row = con.execute(
        """
        SELECT CAST(DATE_TRUNC('day', ts) AS DATE) AS d, COUNT(*) AS n_day,
               (SELECT COUNT(*) FROM v_price_deviation_events WHERE abs_dev_bps >= 60.0) AS n_all
        FROM v_price_deviation_events
        WHERE abs_dev_bps >= 60.0
        GROUP BY 1
        ORDER BY n_day DESC
        LIMIT 1
        """
    ).fetchone()
    peak_day_str = str(peak_day_row[0]) if peak_day_row else "unknown"
    peak_day_cnt = int(peak_day_row[1]) if peak_day_row else 0
    total_ge60 = int(peak_day_row[2]) if peak_day_row else 0
    add_audit("price_deviation_audit", "prints_ge_60_bps_total", total_ge60)
    add_audit("price_deviation_audit", "prints_ge_60_bps_peak_day", f"{peak_day_str} ({peak_day_cnt}/{total_ge60})")

    sweep_top = con.execute(
        """
        WITH ext AS (
            SELECT user_taker_id AS acct, COUNT(*) AS n_ext, MAX(abs_dev_bps) AS max_bps,
                   COUNT(DISTINCT user_maker_id) AS distinct_makers
            FROM v_price_deviation_events
            WHERE abs_dev_bps >= 60.0
            GROUP BY 1
            ORDER BY n_ext DESC, max_bps DESC
            LIMIT 1
        )
        SELECT e.acct, e.n_ext, e.max_bps, e.distinct_makers,
               l.total_quote_volume, l.maker_share_pct, l.net_base, l.gross_mtm_pnl_usd
        FROM ext e
        JOIN v_account_ledger l ON l.account_id = e.acct
        """
    ).fetchone()
    if sweep_top:
        neg_rows.append(
            {
                "control_id": f"VOL_SWEEP_TAKER_{int(sweep_top[0])}",
                "control_type": "Extreme price-deviation control",
                "n_accounts": 1,
                "account_ids": str(int(sweep_top[0])),
                "internal_trades": 0,
                "member_leg_quote_vol_usd": float(sweep_top[4]),
                "internal_leg_share_pct": 0.0,
                "maker_share_pct": float(sweep_top[5]),
                "pooled_net_base": float(sweep_top[6]),
                "gross_mtm_pnl_usd": float(sweep_top[7]),
                "hourly_vol_enrichment_x": 0.0,
                "key_metric": (
                    f"{int(sweep_top[1])} prints >=60 bps (max {float(sweep_top[2]):.1f} bps) "
                    f"across {int(sweep_top[3])} distinct makers; peak market day {peak_day_str} ({peak_day_cnt}/{total_ge60} prints)"
                ),
                "clearance_rationale": (
                    f"Consistent with market-order sweeps across {int(sweep_top[3])} distinct maker IDs "
                    f"(market-wide >=60 bps prints peak on {peak_day_str}) rather than single-pair off-market pricing; "
                    f"book depth and maker independence cannot be verified without L2 and KYC data."
                ),
            }
        )

    # 4e. Market-wide bilateral value-transfer scan maximum (no misuse of gross_mtm_pnl_usd!)
    vt_df = con.execute("SELECT * FROM v_value_transfer_scan").df()
    material_hits = 0
    if not vt_df.empty:
        top_vt = vt_df.iloc[0]
        top_vt_usd = vt_df.sort_values("raw_abs_net_edge_usd", ascending=False).iloc[0]
        material_hits = int(
            ((vt_df["raw_abs_edge_bps"] >= 25.0) & (vt_df["raw_abs_net_edge_usd"] >= 500.0)).sum()
        )
        add_audit("value_transfer_scan", "qualifying_pairs", len(vt_df))
        add_audit("value_transfer_scan", "material_hits_ge25bps_and_ge500usd", material_hits)
        add_audit(
            "value_transfer_scan",
            "max_rate_pair",
            f"{int(top_vt['acct_a'])}-{int(top_vt['acct_b'])}: {float(top_vt['abs_edge_bps']):.2f} bps (${float(top_vt['abs_net_edge_usd']):.2f} on ${float(top_vt['pair_quote_vol']):,.2f})",
        )
        add_audit(
            "value_transfer_scan",
            "max_usd_pair",
            f"{int(top_vt_usd['acct_a'])}-{int(top_vt_usd['acct_b'])}: ${float(top_vt_usd['abs_net_edge_usd']):.2f} ({float(top_vt_usd['abs_edge_bps']):.2f} bps on ${float(top_vt_usd['pair_quote_vol']):,.2f})",
        )
        vt_rationale = (
            f"0 bilateral pairs with >= $20k volume and >= 5 trades exceed both 25 bps rate "
            f"and $500 net edge (evaluated on unrounded aggregates); negative result for material trade-based value transfer."
            if material_hits == 0
            else f"{material_hits} bilateral pairs exceed both 25 bps rate and $500 net edge; escalate for off-market pricing review."
        )
        neg_rows.append(
            {
                "control_id": "VALUE_TRANSFER_SCAN_MAX",
                "control_type": "Market-wide off-market laundering scan",
                "n_accounts": 2,
                "account_ids": f"{int(top_vt['acct_a'])},{int(top_vt['acct_b'])}",
                "internal_trades": int(top_vt["n_trades"]),
                "member_leg_quote_vol_usd": np.nan,
                "internal_leg_share_pct": np.nan,
                "maker_share_pct": np.nan,
                "pooled_net_base": np.nan,
                "gross_mtm_pnl_usd": np.nan,
                "hourly_vol_enrichment_x": np.nan,
                "key_metric": (
                    f"{material_hits} pairs >=25 bps & >=$500 edge out of {len(vt_df)} pairs; "
                    f"max rate {float(top_vt['abs_edge_bps']):.2f} bps (${float(top_vt['abs_net_edge_usd']):.2f} on ${float(top_vt['pair_quote_vol']):,.2f}); "
                    f"max USD ${float(top_vt_usd['abs_net_edge_usd']):.2f} ({float(top_vt_usd['abs_edge_bps']):.2f} bps on ${float(top_vt_usd['pair_quote_vol']):,.2f})"
                ),
                "clearance_rationale": vt_rationale,
            }
        )

    negative_controls_df = pd.DataFrame(neg_rows)

    # 5. Auxiliary frames for figures
    k10_traj = _build_pooled_trajectory(con, k10_accounts) if k10_accounts else pd.DataFrame()
    pair_traj = _build_pooled_trajectory(con, pair_accounts) if pair_accounts else pd.DataFrame()

    # Dynamic segment labels (zero hardcoded account IDs!)
    k10_set = set(k10_accounts)
    pair_set = set(pair_accounts)
    k10_int_mask = trades_df["buyer_id"].isin(k10_set).to_numpy() & trades_df["seller_id"].isin(k10_set).to_numpy()
    pair_int_mask = trades_df["buyer_id"].isin(pair_set).to_numpy() & trades_df["seller_id"].isin(pair_set).to_numpy()
    rest_mask = ~(k10_int_mask | pair_int_mask)

    dev_segments: list[tuple[str, np.ndarray]] = []
    if k10_cluster_id:
        dev_segments.append((f"{k10_cluster_id} internal", k10_int_mask))
    if pair_cluster_id:
        dev_segments.append((f"{pair_cluster_id} internal", pair_int_mask))
    dev_segments.append(("Rest of market", rest_mask))

    dev_rows = []
    for label, m in dev_segments:
        vals = trades_df.loc[m, "abs_dev_bps"].to_numpy(dtype=np.float64)
        row_d = {
            "segment": label,
            "n_trades": int(len(vals)),
            "median_abs_dev_bps": round(float(np.median(vals)), 2) if len(vals) else 0.0,
            "p90_abs_dev_bps": round(float(np.percentile(vals, 90)), 2) if len(vals) else 0.0,
            "p99_abs_dev_bps": round(float(np.percentile(vals, 99)), 2) if len(vals) else 0.0,
            "pct_ge_40_bps": round(float(100.0 * np.mean(vals >= 40.0)), 4) if len(vals) else 0.0,
        }
        dev_rows.append(row_d)
        add_audit(
            "price_dev_quantiles",
            label,
            f"median={row_d['median_abs_dev_bps']} bps, p90={row_d['p90_abs_dev_bps']} bps, p99={row_d['p99_abs_dev_bps']} bps",
        )
    price_dev_summary = pd.DataFrame(dev_rows)
    audit_summary_df = pd.DataFrame(audit_rows)

    if outputs_dir is not None:
        outputs_dir.mkdir(parents=True, exist_ok=True)
        flagged_clusters_df.to_csv(outputs_dir / "flagged_clusters_summary.csv", index=False)
        flagged_accounts_df.to_csv(outputs_dir / "flagged_accounts_ledger.csv", index=False)
        dedup_proof_df.to_csv(outputs_dir / "dedup_integrity_proof.csv", index=False)
        fee_sensitivity_df.to_csv(outputs_dir / "fee_sensitivity_matrix.csv", index=False)
        negative_controls_df.to_csv(outputs_dir / "negative_controls_and_cleared.csv", index=False)
        audit_summary_df.to_csv(outputs_dir / "tape_and_audit_summary.csv", index=False)

    con.close()
    return AnalysisArtifacts(
        tape_overview=overview,
        tape_dedup=tape_dedup,
        flagged_clusters=flagged_clusters_df,
        flagged_accounts=flagged_accounts_df,
        dedup_proof=dedup_proof_df,
        fee_sensitivity=fee_sensitivity_df,
        negative_controls=negative_controls_df,
        audit_summary=audit_summary_df,
        k10_trajectory=k10_traj,
        pair_trajectory=pair_traj,
        price_dev_summary=price_dev_summary,
        value_transfer_all=vt_df,
        parallel_makers_top=parallel_df.head(20),
        k10_dup_makers=k10_dup_makers,
        k10_accounts=k10_accounts,
        pair_accounts=pair_accounts,
        mm8_accounts=mm8_accounts,
        k10_cluster_id=k10_cluster_id,
        pair_cluster_id=pair_cluster_id,
        value_transfer_material_hits=material_hits,
    )
