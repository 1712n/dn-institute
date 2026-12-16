"""Generate all 6 investigation figures from the raw trade data and the findings CSVs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from download_data import EXPECTED_SHA256, sha256_file
from run_investigation import (
    CHURN_SPLIT_UTC,
    GRID_NEAR_S,
    GRID_S,
    SMALL_CLIP_CONTROL_IDS,
    T1_MAX_Q,
    T1_MIN_LIFT,
    T1_MIN_RECIPROCITY,
    T1_MIN_TRADES,
    TWAP_CONTROL_IDS,
    WHALE_SWEEP_IDS,
    build_base_table,
    compute_role_aware_pairs,
    tier1_screen,
)

# Restraint institutional styling
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.8,
    "xtick.color": "#334155",
    "ytick.color": "#334155",
    "text.color": "#0F172A",
    "grid.color": "#E2E8F0",
    "grid.linewidth": 0.6,
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#FFFFFF",
})

C_SLATE = "#1E293B"
C_RED = "#DC2626"
C_AMBER = "#D97706"
C_BLUE = "#2563EB"
C_TEAL = "#0D9488"
C_GRAY = "#94A3B8"
C_LIGHT = "#CBD5E1"

# Cluster ids in findings/flagged_accounts.csv
K10_CLUSTER = "TIER1_RING_K10"
PAIR_CLUSTER = "TIER1_PAIR_58_8240"
G10_CLUSTER = "TIER2_SYNC_FLEET_G10"
CLONE8_CLUSTER = "CONTROL_CLONE8_MM"
CHURN_CLUSTER = "TIER2_SINGLE_ACCT_CHURN_5487"


def clean_spines(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def id_list(ids) -> str:
    return ",".join(map(str, ids))


def load_findings(findings_dir: Path) -> tuple[dict[str, list[int]], dict[str, str], pd.DataFrame]:
    """Cohorts by cluster id, summary metrics as strings, and the per-account table."""
    accts = pd.read_csv(findings_dir / "flagged_accounts.csv").sort_values(["cluster_id", "user_id"])
    cohorts = {cid: [int(u) for u in g["user_id"]] for cid, g in accts.groupby("cluster_id", sort=True)}
    summary = dict(pd.read_csv(findings_dir / "summary_metrics.csv", dtype=str).itertuples(index=False, name=None))
    return cohorts, summary, accts


def make_fig1_market_timeline(con: duckdb.DuckDBPyConnection, cohorts: dict, summary: dict, fig_dir: Path) -> None:
    k10_str = id_list(cohorts[K10_CLUSTER])
    a, b = cohorts[PAIR_CLUSTER]
    hr_df = con.execute(
        f"""
        SELECT
            hr,
            AVG(price) AS avg_px,
            SUM(notional) / 1e6 AS mkt_vol_m,
            SUM(CASE WHEN buyer IN ({k10_str}) AND seller IN ({k10_str}) THEN notional ELSE 0.0 END) / 1e3 AS k10_vol_k,
            SUM(CASE WHEN (buyer = {a} AND seller = {b}) OR (buyer = {b} AND seller = {a}) THEN notional ELSE 0.0 END) / 1e3 AS p58_vol_k,
            100.0 * SUM(CASE WHEN (buyer IN ({k10_str}) AND seller IN ({k10_str}))
                               OR (buyer = {a} AND seller = {b}) OR (buyer = {b} AND seller = {a})
                             THEN notional ELSE 0.0 END) / SUM(notional) AS t1_share_pct
        FROM trades
        GROUP BY 1
        ORDER BY 1
        """
    ).df()
    hr_df["hr"] = pd.to_datetime(hr_df["hr"])
    first_day, last_day = hr_df["hr"].min().normalize(), hr_df["hr"].max().normalize()

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10.5, 6.4), sharex=True, gridspec_kw={"height_ratios": [1.2, 1.0]})

    # Top panel: hourly market volume (bars) + price (line)
    ax1.bar(hr_df["hr"], hr_df["mkt_vol_m"], width=0.036, color=C_LIGHT, label="Hourly market volume ($M)", zorder=1)
    ax1.set_ylabel("Market Volume ($M / hr)", color="#475569")
    ax1.set_ylim(0, hr_df["mkt_vol_m"].max() * 1.18)
    ax1.grid(axis="y", linestyle="--", alpha=0.6)
    clean_spines(ax1)

    ax1b = ax1.twinx()
    ax1b.plot(hr_df["hr"], hr_df["avg_px"], color=C_SLATE, linewidth=1.6, label="Hourly average price", zorder=3)
    ax1b.set_ylabel("Price", color=C_SLATE)
    ax1b.spines["top"].set_visible(False)
    ax1b.spines["left"].set_visible(False)
    px_lo, px_hi = hr_df["avg_px"].min(), hr_df["avg_px"].max()
    ax1b.set_ylim(px_lo - 0.35 * (px_hi - px_lo), px_hi + 0.35 * (px_hi - px_lo))
    ax1.set_title(
        f"Market Price, Total Volume, and Tier 1 Flagged Volume "
        f"({first_day:%b %d} to {last_day:%b %d}, {last_day:%Y} UTC)"
    )

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1b.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper right", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.5)

    # Bottom panel: Tier 1 flagged volume ($k) + its share of the market (%)
    ax2.bar(hr_df["hr"], hr_df["k10_vol_k"], width=0.036, color=C_RED, alpha=0.85, label="K10 internal volume ($k)")
    ax2.bar(
        hr_df["hr"], hr_df["p58_vol_k"], bottom=hr_df["k10_vol_k"], width=0.036,
        color=C_AMBER, alpha=0.9, label=f"Pair {{{a}, {b}}} bilateral volume ($k)"
    )
    pair_days = pd.to_datetime(summary["pair58_bilateral_days"].split(";"))
    span_lo, span_hi = pair_days.min(), pair_days.max() + pd.Timedelta(days=1)
    ax2.axvspan(span_lo, span_hi, color=C_AMBER, alpha=0.08, zorder=0)
    t1_top = float((hr_df["k10_vol_k"] + hr_df["p58_vol_k"]).max())
    ax2.set_ylim(0, t1_top * 1.3)
    days_lbl = " and ".join(f"{d:%b %d}" for d in pair_days)
    ax2.text(
        span_lo + (span_hi - span_lo) / 2, t1_top * 1.12,
        f"Pair {{{a}, {b}}} bilateral trades: {days_lbl} only", ha="center", va="center",
        fontsize=8, color="#92400E", bbox=dict(boxstyle="round,pad=0.25", fc="#FEF3C7", ec="#F59E0B", lw=0.7)
    )
    ax2.set_ylabel("Tier 1 Flagged Volume ($k / hr)", color=C_RED)
    ax2.grid(axis="y", linestyle="--", alpha=0.6)
    clean_spines(ax2)

    ax2b = ax2.twinx()
    ax2b.plot(hr_df["hr"], hr_df["t1_share_pct"], color="#7C2D12", linewidth=1.2, alpha=0.8, label="Tier 1 share of hourly market (%)")
    ax2b.set_ylabel("Tier 1 Share (% of hourly volume)", color="#7C2D12")
    ax2b.set_ylim(0, hr_df["t1_share_pct"].max() * 1.3)
    ax2b.spines["top"].set_visible(False)
    ax2b.spines["left"].set_visible(False)

    peak_row = hr_df.loc[hr_df["t1_share_pct"].idxmax()]
    ax2b.annotate(
        f"Peak: {peak_row['t1_share_pct']:.2f}% of the hour\n({peak_row['hr']:%b %d %H:%M} UTC)",
        xy=(peak_row["hr"], peak_row["t1_share_pct"]),
        xytext=(70, -6), textcoords="offset points",
        arrowprops=dict(arrowstyle="->", color="#7C2D12", lw=0.9),
        fontsize=8, color="#7C2D12", ha="left", va="center",
    )

    h3, l3 = ax2.get_legend_handles_labels()
    h4, l4 = ax2b.get_legend_handles_labels()
    ax2.legend(h3 + h4, l3 + l4, loc="upper left", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.2)

    ax2.xaxis.set_major_locator(mdates.DayLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax2.set_xlabel(f"UTC Date ({last_day:%Y})")

    fig.tight_layout()
    fig.savefig(fig_dir / "fig1_market_overview_and_tier1_timeline.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def make_fig2_null_volcano(pairs_df: pd.DataFrame, cohorts: dict, findings_dir: Path, fig_dir: Path) -> None:
    k10_set = set(cohorts[K10_CLUSTER])
    g10_set = set(cohorts[G10_CLUSTER])
    c8_set = set(cohorts[CLONE8_CLUSTER])
    pair_set = set(cohorts[PAIR_CLUSTER])
    sweep_hub, *sweep_takers = WHALE_SWEEP_IDS

    df = pairs_df.sort_values(["u", "v"]).reset_index(drop=True)
    df["plot_size"] = np.clip(np.sqrt(df["obs_vol"].to_numpy() / 400.0), 10.0, 260.0)
    df["eligible"] = (df["obs_trades"] >= T1_MIN_TRADES) & (df["q_value"] < T1_MAX_Q)
    in_box = (df["trade_lift"] >= T1_MIN_LIFT) & (df["reciprocity"] >= T1_MIN_RECIPROCITY)

    # Every eligible pair inside the box must be a Tier 1 edge, and vice versa
    t1_edges, _ = tier1_screen(df)
    assert set(zip(df.loc[in_box & df["eligible"], "u"], df.loc[in_box & df["eligible"], "v"])) == set(zip(t1_edges["u"], t1_edges["v"]))

    def grp(r):
        u, v = int(r["u"]), int(r["v"])
        if {u, v} == pair_set:
            return "PAIR"
        if u in k10_set and v in k10_set:
            return "K10"
        if u in g10_set and v in g10_set:
            return "G10"
        if u in c8_set and v in c8_set:
            return "CLONE8"
        if sweep_hub in {u, v} and {u, v} & set(sweep_takers):
            return "SWEEP"
        return "BG"

    df["grp"] = df.apply(grp, axis=1)
    min_trades = int(df["obs_trades"].min())

    fig, ax = plt.subplots(figsize=(10.4, 6.2))

    bg_in = df[(df["grp"] == "BG") & ~df["eligible"]]
    ax.scatter(
        bg_in["trade_lift"], bg_in["reciprocity"], s=7, marker="x", color=C_GRAY, alpha=0.35, linewidths=0.5,
        label=f"Other pairs failing the trade-count or q gate (< {T1_MIN_TRADES} trades or q >= {T1_MAX_Q:.0e}), n={len(bg_in):,}", zorder=1,
    )
    bg_el = df[(df["grp"] == "BG") & df["eligible"]]
    ax.scatter(
        bg_el["trade_lift"], bg_el["reciprocity"], s=bg_el["plot_size"] * 0.45, color="#475569", alpha=0.55, edgecolors="none",
        label=f"Other pairs passing both gates, n={len(bg_el):,}", zorder=2,
    )

    c8 = df[df["grp"] == "CLONE8"]
    ax.scatter(c8["trade_lift"], c8["reciprocity"], s=45, color=C_TEAL, alpha=0.85, edgecolors="white", linewidth=0.5, label=f"Control: Clone-8 pairs (n={len(c8)})", zorder=3)

    sw = df[df["grp"] == "SWEEP"]
    ax.scatter(sw["trade_lift"], sw["reciprocity"], s=110, marker="s", color="#0F766E", alpha=0.9, edgecolors="white", linewidth=0.6, label=f"Control: {sweep_hub} sweep pairs (n={len(sw)})", zorder=4)

    g10 = df[df["grp"] == "G10"]
    g10_lift = g10["obs_trades"].sum() / g10["exp_trades"].sum()
    ax.scatter(g10["trade_lift"], g10["reciprocity"], s=42, color=C_BLUE, alpha=0.8, edgecolors="white", linewidth=0.4, label=f"Tier 2: G10 pairs (n={len(g10)}, aggregate {g10_lift:.1f}x)", zorder=4)

    k10 = df[df["grp"] == "K10"]
    ax.scatter(k10["trade_lift"], k10["reciprocity"], s=k10["plot_size"] * 0.9, color=C_RED, alpha=0.88, edgecolors="#7F1D1D", linewidth=0.6, label=f"Tier 1: K10 pairs (n={len(k10)}, {k10['trade_lift'].min():.0f}x-{k10['trade_lift'].max():.0f}x)", zorder=5)

    p58 = df[df["grp"] == "PAIR"]
    pr = p58.iloc[0]
    ax.scatter(p58["trade_lift"], p58["reciprocity"], s=210, marker="*", color=C_AMBER, edgecolors="#78350F", linewidth=0.9, label=f"Tier 1: Pair {{{int(pr['u'])}, {int(pr['v'])}}} ({pr['trade_lift']:.1f}x, recip {pr['reciprocity']:.3f})", zorder=6)

    ax.axvline(1.0, color="#64748B", linestyle=":", linewidth=1.0, zorder=2)
    ax.axvline(T1_MIN_LIFT, color=C_RED, linestyle="--", linewidth=0.9, alpha=0.65, zorder=2)
    ax.axhline(T1_MIN_RECIPROCITY, color=C_RED, linestyle="--", linewidth=0.9, alpha=0.65, zorder=2)

    ax.text(1.06, 1.025, "Null expectation (lift = 1x)", fontsize=8, color="#475569")
    ax.text(
        T1_MIN_LIFT * 1.08, T1_MIN_RECIPROCITY - 0.025,
        f"Tier 1 region: above and right of the dashed lines\n(lift >= {T1_MIN_LIFT:g}x, recip >= {T1_MIN_RECIPROCITY:g});\n"
        f"Tier 1 also needs >= {T1_MIN_TRADES} trades and q < {T1_MAX_Q:.0e}",
        fontsize=7.6, color=C_RED, va="top",
    )

    ax.annotate(
        f"Pair {{{int(pr['u'])}, {int(pr['v'])}}}\n{int(pr['obs_trades'])} trades, ${pr['obs_vol'] / 1e3:.1f}k\n"
        f"{pr['trade_lift']:.1f}x lift\nlog10 p = {pr['log10_p']:.1f}",
        xy=(pr["trade_lift"], pr["reciprocity"]), xytext=(25, -35), textcoords="offset points",
        arrowprops=dict(arrowstyle="->", color="#92400E", lw=1.0),
        fontsize=7.4, fontweight="bold", color="#92400E", ha="right", va="top",
        bbox=dict(boxstyle="round,pad=0.3", fc="#FEF3C7", ec=C_AMBER, lw=0.8),
    )
    edges = pd.read_csv(findings_dir / "k10_edge_matrix.csv").sort_values(["u", "v"])
    core3 = edges[edges["is_core3_edge"] == 1]
    core3_ids = sorted(set(core3["u"]) | set(core3["v"]))
    c3_anchor = core3.loc[core3["trade_lift"].idxmin()]
    ax.annotate(
        f"K10 Core-3\n{{{', '.join(map(str, core3_ids))}}}\n"
        f"{core3['trade_lift'].min():.0f}x-{core3['trade_lift'].max():.0f}x, recip >= {core3['reciprocity'].min():.2f}",
        xy=(c3_anchor["trade_lift"], c3_anchor["reciprocity"]), xytext=(8.0, 0.87),
        arrowprops=dict(arrowstyle="->", color="#991B1B", lw=0.9),
        fontsize=7.8, color="#991B1B",
        bbox=dict(boxstyle="round,pad=0.25", fc="#FEE2E2", ec=C_RED, lw=0.7),
    )
    sw_anchor = sw.loc[sw["reciprocity"].idxmax()]
    ax.annotate(
        f"{sweep_hub} <-> {'/'.join(map(str, sweep_takers))}\n(recip {sw['reciprocity'].min():.2f}-{sw['reciprocity'].max():.2f}, "
        f"but only\n{sw['trade_lift'].min():.1f}x-{sw['trade_lift'].max():.1f}x role-aware lift)",
        xy=(sw_anchor["trade_lift"], sw_anchor["reciprocity"]), xytext=(0.06, 1.005),
        arrowprops=dict(arrowstyle="->", color="#0F766E", lw=0.8),
        fontsize=7.7, color="#0F766E", va="top",
        bbox=dict(boxstyle="round,pad=0.22", fc="#F0FDFA", ec=C_TEAL, lw=0.7),
    )

    ax.set_xscale("log")
    ax.set_xlim(df["trade_lift"].min() / 1.6, df["trade_lift"].max() * 1.8)
    ax.set_ylim(-0.04, 1.10)
    ax.set_xlabel("Hourly Role-Aware Trade Lift (Observed / Expected Trades, log scale)")
    ax.set_ylabel("Bilateral Volume Reciprocity: min(u->v, v->u) / max(u->v, v->u)")
    ax.set_title(
        f"Role-Aware Null Model Screen: All {len(df):,} Counterparty Pairs With >= {min_trades} Trades\n"
        f"({int(df['eligible'].sum()):,} pass the trade-count and q gates; {len(t1_edges)} of them fall in the Tier 1 region)"
    )
    ax.grid(True, which="major", linestyle="--", alpha=0.5)
    clean_spines(ax)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.11), ncol=2, frameon=True, facecolor="white", framealpha=0.95, fontsize=7.6)

    fig.tight_layout()
    fig.savefig(fig_dir / "fig2_null_model_volcano.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def make_fig3_k10_clique_and_inventory(con: duckdb.DuckDBPyConnection, cohorts: dict, summary: dict, findings_dir: Path, fig_dir: Path) -> None:
    k10_ids = cohorts[K10_CLUSTER]
    k10_str = id_list(k10_ids)
    edges = pd.read_csv(findings_dir / "k10_edge_matrix.csv").sort_values(["u", "v"])
    core3 = edges[edges["is_core3_edge"] == 1]
    core3_ids = sorted(set(core3["u"]) | set(core3["v"]))
    order = core3_ids + [u for u in k10_ids if u not in core3_ids]
    n = len(order)

    # Left panel: trade count matrix ordered with Core-3 first
    idx_map = {uid: i for i, uid in enumerate(order)}
    mat = np.zeros((n, n), dtype=int)
    for u, v, cnt in edges[["u", "v", "obs_trades"]].itertuples(index=False):
        i, j = idx_map[int(u)], idx_map[int(v)]
        mat[i, j] = mat[j, i] = int(cnt)
    n_pairs = n * (n - 1) // 2
    n_trading = int((mat[np.triu_indices(n, 1)] > 0).sum())

    # Right panel: individual cumulative net base per leg vs pooled sum per trade
    inv_df = con.execute(
        f"""
        WITH legs AS (
            SELECT ts, tid, buyer AS uid, amt AS d_amt FROM trades WHERE buyer IN ({k10_str})
            UNION ALL
            SELECT ts, tid, seller AS uid, -amt AS d_amt FROM trades WHERE seller IN ({k10_str})
        )
        SELECT ts, tid, uid, d_amt FROM legs ORDER BY ts, tid, uid
        """
    ).df()
    inv_df["ts"] = pd.to_datetime(inv_df["ts"])
    inv_df["cum"] = inv_df.groupby("uid")["d_amt"].cumsum()
    # Net each trade first: an internal K10 trade moves the pooled sum by zero
    pooled = inv_df.groupby(["ts", "tid"], sort=True)["d_amt"].sum().cumsum().reset_index()
    pool_min, pool_max = round(float(pooled["d_amt"].min()), 1), round(float(pooled["d_amt"].max()), 1)
    assert pool_min == float(summary["k10_min_cum_base"]) and pool_max == float(summary["k10_max_cum_base"])
    final_pooled = round(float(pooled["d_amt"].iloc[-1]), 1) + 0.0
    final_totals = inv_df.groupby("uid")["d_amt"].sum()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.4), gridspec_kw={"width_ratios": [1.0, 1.25]})

    masked = np.ma.masked_where(np.eye(n, dtype=bool), mat)
    vmax = int(mat.max())
    im = ax1.imshow(masked, cmap="Reds", vmin=0, vmax=vmax, aspect="equal")
    ax1.set_xticks(range(n))
    ax1.set_yticks(range(n))
    labels = [f"{u}*" if u in core3_ids else str(u) for u in order]
    ax1.set_xticklabels(labels, rotation=45, ha="right", fontsize=8.5)
    ax1.set_yticklabels(labels, fontsize=8.5)
    for i in range(n):
        for j in range(n):
            if i == j:
                ax1.text(j, i, "-", ha="center", va="center", color="#94A3B8", fontsize=8)
            else:
                val = mat[i, j]
                ax1.text(j, i, str(val), ha="center", va="center", color="white" if val >= 0.57 * vmax else "#0F172A",
                         fontsize=7.8, fontweight="bold" if val >= 0.6 * vmax else "normal")
    ax1.add_patch(plt.Rectangle((-0.5, -0.5), len(core3_ids), len(core3_ids), fill=False, edgecolor="#7F1D1D", linewidth=2.2))
    ax1.set_title(
        f"A. K10 Internal Trades per Pair ({n_trading}/{n_pairs} pairs trade)\n"
        f"*Core-3 {{{', '.join(map(str, core3_ids))}}}: avg {summary['k10_core3_avg_trades_per_pair']} "
        f"vs {summary['k10_other42_avg_trades_per_pair']} for the other pairs"
    )
    cbar = fig.colorbar(im, ax=ax1, fraction=0.044, pad=0.04)
    cbar.set_label("Internal trades per pair", fontsize=8.5)

    cmap_lines = plt.get_cmap("tab10")
    for k, uid in enumerate(order):
        acct = inv_df[inv_df["uid"] == uid]
        ax2.step(acct["ts"], acct["cum"], where="post", color=cmap_lines(k % 10), linewidth=0.9, alpha=0.6,
                 label=f"{uid} ({final_totals[uid]:+,.1f})")
    ax2.step(pooled["ts"], pooled["d_amt"], where="post", color="#0F172A", linewidth=1.8,
             label=f"{n}-account sum (final {final_pooled:.1f})", zorder=10)
    ax2.axhline(0.0, color="#64748B", linestyle=":", linewidth=0.9)
    i_min = int(pooled["d_amt"].idxmin())
    ax2.plot(pooled["ts"].iloc[i_min], pool_min, "o", color="#0F172A", markersize=4, zorder=11)

    ax2.annotate(
        f"Single accounts range {inv_df['cum'].min():+,.1f} to {inv_df['cum'].max():+,.1f} tokens;\n"
        f"the pooled sum stays within {pool_min:+,.1f} to {pool_max:+,.1f}\nand ends at {final_pooled:.1f}",
        xy=(pooled["ts"].iloc[i_min], pool_min), xytext=(0.02, 0.80), textcoords="axes fraction", va="top",
        arrowprops=dict(arrowstyle="->", color="#0F172A", lw=1.0),
        fontsize=8.0, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.3", fc="#F8FAFC", ec="#0F172A", lw=0.8),
    )

    ax2.set_title(f"B. K10 Cumulative Net Base, Every Trade ({inv_df['tid'].nunique():,} trades touch K10)")
    ax2.set_ylabel("Cumulative Net Base Position (tokens)")
    ax2.set_xlabel(f"UTC Date ({pooled['ts'].iloc[-1]:%Y})")
    ax2.xaxis.set_major_locator(mdates.DayLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax2.grid(True, linestyle="--", alpha=0.5)
    clean_spines(ax2)
    ax2.legend(loc="upper left", ncol=3, fontsize=6.8, frameon=True, facecolor="white", framealpha=0.92)
    y_lo, y_hi = inv_df["cum"].min(), inv_df["cum"].max()
    ax2.set_ylim(y_lo - 0.05 * (y_hi - y_lo), y_hi + 0.8 * (y_hi - y_lo))

    fig.tight_layout()
    fig.savefig(fig_dir / "fig3_k10_clique_and_pooled_inventory.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def make_fig4_pair_58_8240(con: duckdb.DuckDBPyConnection, cohorts: dict, summary: dict, findings_dir: Path, fig_dir: Path) -> None:
    a, b = cohorts[PAIR_CLUSTER]
    daily = con.execute(
        f"""
        WITH legs AS (
            SELECT day, buyer AS uid, seller AS cp, notional FROM trades WHERE buyer IN ({a}, {b})
            UNION ALL
            SELECT day, seller AS uid, buyer AS cp, notional FROM trades WHERE seller IN ({a}, {b})
        ),
        grid AS (
            SELECT d.day, u.uid FROM (SELECT DISTINCT day FROM trades) d CROSS JOIN (VALUES ({a}), ({b})) u(uid)
        )
        SELECT
            g.day, g.uid,
            COALESCE(SUM(CASE WHEN l.cp IN ({a}, {b}) THEN l.notional END), 0.0) / 1e3 AS pair_vol_k,
            COALESCE(SUM(CASE WHEN l.cp NOT IN ({a}, {b}) THEN l.notional END), 0.0) / 1e3 AS ext_vol_k
        FROM grid g LEFT JOIN legs l ON l.day = g.day AND l.uid = g.uid
        GROUP BY 1, 2 ORDER BY 1, 2
        """
    ).df()
    daily["day"] = pd.to_datetime(daily["day"])
    campaign = pd.to_datetime(summary["pair58_bilateral_days"].split(";"))
    for uid in (a, b):
        off = daily[(daily["uid"] == uid) & ~daily["day"].isin(campaign)]
        assert round(off["ext_vol_k"].sum() * 1e3, 2) == round(float(summary[f"pair58_{uid}_ext_noncampaign_notional_usd"]), 2)

    p58_df = pd.read_csv(findings_dir / "pair_58_8240_trades.csv").sort_values("seq_idx")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.1), gridspec_kw={"width_ratios": [1.1, 1.0]})

    # Left panel: daily bilateral vs external volume, per account
    days = sorted(daily["day"].unique())
    x = np.arange(len(days))
    w = 0.38
    for k, (uid, hatch) in enumerate(((a, None), (b, "//"))):
        d = daily[daily["uid"] == uid].set_index("day").loc[days]
        xs = x + (k - 0.5) * w
        ax1.bar(xs, d["pair_vol_k"], width=w * 0.95, color=C_AMBER, hatch=hatch, edgecolor="white", label=f"{uid}: bilateral with {b if uid == a else a}")
        ax1.bar(xs, d["ext_vol_k"], bottom=d["pair_vol_k"], width=w * 0.95, color=C_LIGHT, hatch=hatch, edgecolor="white", label=f"{uid}: all other counterparties")
        for xi, pv, ev in zip(xs, d["pair_vol_k"], d["ext_vol_k"]):
            if pv > 0:
                ax1.text(xi, pv + ev, f"{100.0 * pv / (pv + ev):.0f}%", ha="center", va="bottom", fontsize=7.4, fontweight="bold", color="#92400E")
    top = float((daily["pair_vol_k"] + daily["ext_vol_k"]).max())
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{pd.Timestamp(d):%b %d}" for d in days])
    ax1.set_ylabel("Daily Volume per Account ($k)")
    ax1.set_ylim(0, top * 1.35)
    ax1.set_title(f"A. Accounts {a} and {b}: Daily Volume per Account\n(% = bilateral share of that account's day)")
    ax1.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax1)
    ax1.legend(loc="upper left", fontsize=7.6, frameon=True, facecolor="white", ncol=2)

    # Right panel: offset from the clock grid
    offs = p58_df["offset_from_5m_grid_s"].to_numpy()
    n = len(offs)
    bins = np.arange(np.floor(offs.min()) - 0.5, np.ceil(offs.max()) + 1.0, 1.0)
    ax2.axvspan(-GRID_NEAR_S, GRID_NEAR_S, color=C_AMBER, alpha=0.07, zorder=0, label=f"+/-{GRID_NEAR_S:g} s band")
    counts, _, _ = ax2.hist(offs, bins=bins, color=C_AMBER, edgecolor="#92400E", alpha=0.88)
    ax2.axvline(0.0, color=C_SLATE, linestyle="--", linewidth=1.1)
    ax2.axhline(n / GRID_S, color=C_RED, linestyle=":", linewidth=1.2, label=f"Uniform expectation ({n / GRID_S:.2f} trades per 1 s bin)")
    ax2.set_xlim(bins[0] - 1.5, bins[-1] + 1.5)
    ax2.set_ylim(0, counts.max() * 1.75)
    ax2.set_xlabel(f"Offset From the Nearest {GRID_S // 60}-Minute UTC Mark (seconds)")
    ax2.set_ylabel(f"Trade Count (of {n} bilateral trades)")
    ax2.set_title(f"B. Bilateral Trade Times vs the {GRID_S // 60}-Minute Grid")
    ax2.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax2)
    ax2.legend(loc="upper left", fontsize=7.8, frameon=True, facecolor="white")

    mirror = p58_df[p58_df["is_exact_mirror_close"] == 1]["base_amount"]
    n10 = int(summary["pair58_within_10s_grid"])
    summary_box = (
        f"{n} bilateral trades on {len(campaign)} days\n"
        f"{n10} / {n} ({100.0 * n10 / n:.1f}%) within +/-{GRID_NEAR_S:g} s\n"
        f"all within {offs.min():+.3f} s to {offs.max():+.3f} s\n"
        f"median offset {float(summary['pair58_grid_offset_median_s']):+.3f} s\n"
        f"{summary['pair58_exact_mirror_pairs']} mirror pairs ({mirror.min():.1f}-{mirror.max():.1f} tokens)\n"
        f"Net base {float(summary['pair58_net_base']):.1f} | cash diff ${float(summary['pair58_net_cash_usd']):.2f}\n"
        f"Role-aware trade lift {float(summary['pair58_trade_lift']):.1f}x"
    )
    ax2.text(
        0.98, 0.97, summary_box, transform=ax2.transAxes,
        va="top", ha="right", fontsize=7.6,
        bbox=dict(boxstyle="round,pad=0.32", fc="#FFFBEB", ec=C_AMBER, lw=0.8),
    )

    fig.tight_layout()
    fig.savefig(fig_dir / "fig4_pair_58_8240_clockwork.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def make_fig5_tier2_anomalies(con: duckdb.DuckDBPyConnection, cohorts: dict, summary: dict, fig_dir: Path) -> None:
    (uid,) = cohorts[CHURN_CLUSTER]
    burst_start = pd.Timestamp(summary["acct5487_burst_start_utc"])
    sell1_end = pd.Timestamp(summary["acct5487_sell_burst1_end_utc"])
    split = pd.Timestamp(CHURN_SPLIT_UTC)
    win_lo = burst_start.floor("min") - pd.Timedelta(minutes=2)
    win_hi = sell1_end.ceil("min") + pd.Timedelta(minutes=1)

    # Panel A: per-minute buy and sell fills of the churn account, with the market price
    df_a = con.execute(
        f"""
        WITH mkt AS (
            SELECT DATE_TRUNC('minute', ts) AS min_ts, AVG(price) AS mkt_px
            FROM trades WHERE ts >= $lo AND ts < $hi GROUP BY 1
        ),
        a AS (
            SELECT DATE_TRUNC('minute', ts) AS min_ts,
                   SUM(CASE WHEN buyer = {uid} THEN 1 ELSE 0 END) AS buy_n,
                   SUM(CASE WHEN seller = {uid} THEN 1 ELSE 0 END) AS sell_n
            FROM trades
            WHERE (buyer = {uid} OR seller = {uid}) AND ts >= $lo AND ts < $hi
            GROUP BY 1
        )
        SELECT m.min_ts, m.mkt_px, COALESCE(a.buy_n, 0) AS buy_n, COALESCE(a.sell_n, 0) AS sell_n
        FROM mkt m LEFT JOIN a USING (min_ts)
        ORDER BY 1
        """,
        {"lo": win_lo.to_pydatetime(), "hi": win_hi.to_pydatetime()},
    ).df()
    df_a["min_ts"] = pd.to_datetime(df_a["min_ts"])
    churn_amt, sell_px_lo, sell_px_hi = con.execute(
        f"""
        SELECT MEDIAN(CASE WHEN ts < $split THEN amt END),
               MIN(CASE WHEN ts >= $split AND seller = {uid} THEN price END),
               MAX(CASE WHEN ts >= $split AND seller = {uid} THEN price END)
        FROM trades WHERE buyer = {uid} OR seller = {uid}
        """,
        {"split": split.to_pydatetime()},
    ).fetchone()

    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(15.6, 5.2), gridspec_kw={"width_ratios": [1.55, 0.8, 0.8]})

    bar_w = 0.6 / (24 * 60)  # 0.6 minute in day units
    ax1.bar(df_a["min_ts"], df_a["buy_n"], width=bar_w, align="edge", color=C_TEAL, alpha=0.85, label=f"{uid} buy fills / min")
    ax1.bar(df_a["min_ts"], -df_a["sell_n"], width=bar_w, align="edge", color=C_RED, alpha=0.85, label=f"{uid} sell fills / min (shown negative)")
    ax1.axhline(0, color="#64748B", linewidth=0.8)
    ax1.axvline(split, color=C_SLATE, linestyle="--", linewidth=1.2, label=f"Phase split {split:%H:%M:%S} (fixed)")
    y_top = max(int(df_a["buy_n"].max()), int(df_a["sell_n"].max()))
    ax1.set_ylim(-y_top * 1.35, y_top * 1.65)
    ax1.text(
        burst_start + (split - burst_start) * 0.62, y_top * 1.3,
        f"{summary['acct5487_burst_trades']} alternating fills (median {churn_amt:g} token) from {burst_start:%H:%M:%S}\n"
        f"({summary['acct5487_churn_trades']} over the {summary['acct5487_churn_span_min']}-min churn phase,\n"
        f"net cash {float(summary['acct5487_churn_cashflow_usd']):+.2f} USD)",
        ha="center", va="center", fontsize=7.8,
        bbox=dict(boxstyle="round,pad=0.25", fc="#F1F5F9", ec="#64748B", lw=0.7),
    )
    sell_peak = df_a.loc[df_a["sell_n"].idxmax()]
    ax1.annotate(
        f"After the fixed split: sells\n"
        f"{float(summary['acct5487_sell_burst1_amt']):,.1f} tokens to {sell1_end:%H:%M:%S};\n"
        f"{float(summary['acct5487_dump_sell_amt']):,.1f} in total after the split\n(fills {sell_px_lo:.2f}-{sell_px_hi:.2f})",
        xy=(sell_peak["min_ts"] + pd.Timedelta(seconds=18), -sell_peak["sell_n"]),
        xytext=(-150, -12), textcoords="offset points", va="center",
        arrowprops=dict(arrowstyle="->", color=C_RED, lw=0.9),
        ha="center", fontsize=7.6, color="#991B1B",
        bbox=dict(boxstyle="round,pad=0.24", fc="#FEE2E2", ec=C_RED, lw=0.7),
    )
    ax1.set_xlim(win_lo, win_hi)
    ax1.set_ylabel(f"Account {uid} Fills per Minute (+Buy / -Sell)")
    ax1.set_xlabel(f"UTC Time on {split:%b %d, %Y}")
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax1.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax1)

    ax1b = ax1.twinx()
    ax1b.plot(df_a["min_ts"] + pd.Timedelta(seconds=30), df_a["mkt_px"], color=C_SLATE, linewidth=1.8, label="Market price (1-min average)")
    ax1b.set_ylabel("Market Price", color=C_SLATE)
    px_lo, px_hi = df_a["mkt_px"].min(), df_a["mkt_px"].max()
    ax1b.set_ylim(px_lo - 0.25 * (px_hi - px_lo), px_hi + 0.6 * (px_hi - px_lo))
    ax1b.spines["top"].set_visible(False)
    ax1b.spines["left"].set_visible(False)
    ax1.set_title(f"A. Account {uid}: Alternating Small Fills, Then Net Selling")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1b.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2, fontsize=7.4, frameon=True, facecolor="white")

    # Panels B and C: cohort comparison, one unit per axis
    cohorts_lbl = [
        f"Control: Clone-8\n({len(cohorts[CLONE8_CLUSTER])} accounts)",
        f"Tier 2: G10\n({len(cohorts[G10_CLUSTER])} accounts)",
        f"Tier 1: K10\n({len(cohorts[K10_CLUSTER])} accounts)",
    ]
    int_share = [float(summary[k]) for k in ("clone8_internal_vol_pct", "g10_internal_vol_pct", "k10_internal_share_of_gross_pct")]
    role_lift = [float(summary[k]) for k in ("clone8_agg_trade_lift", "g10_agg_trade_lift", "k10_agg_trade_lift")]
    colors = [C_TEAL, C_BLUE, C_RED]
    x = np.arange(len(cohorts_lbl))

    b1 = ax2.bar(x, int_share, width=0.6, color=colors, alpha=0.9)
    for bar, val in zip(b1, int_share):
        ax2.text(bar.get_x() + bar.get_width() / 2, val + max(int_share) * 0.02, f"{val:.2f}%", ha="center", va="bottom", fontsize=8, fontweight="bold")
    ax2.annotate(
        f"G10: {float(summary['g10_co_ms_same_side_pct']):.2f}% of same-ms\nco-fires are on the same side;\n"
        f"combined net base {float(summary['g10_combined_net_base']):+,.1f}",
        xy=(1, int_share[1] + max(int_share) * 0.07), xytext=(0.5, max(int_share) * 0.55),
        arrowprops=dict(arrowstyle="->", color=C_BLUE, lw=0.9),
        fontsize=7.6, color="#1E40AF", ha="center",
        bbox=dict(boxstyle="round,pad=0.25", fc="#EFF6FF", ec=C_BLUE, lw=0.7),
    )
    ax2.set_xticks(x)
    ax2.set_xticklabels(cohorts_lbl, fontsize=8.2)
    ax2.set_ylim(0, max(int_share) * 1.15)
    ax2.set_ylabel("Internal Share of Group Gross Volume (%)")
    ax2.set_title("B. Internal Volume Share")
    ax2.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax2)

    b2 = ax3.bar(x, role_lift, width=0.6, color=colors, alpha=0.9)
    for bar, val in zip(b2, role_lift):
        ax3.text(bar.get_x() + bar.get_width() / 2, val * 1.08, f"{val:.2f}x", ha="center", va="bottom", fontsize=8, fontweight="bold")
    ax3.axhline(1.0, color="#64748B", linestyle=":", linewidth=1.0)
    ax3.set_yscale("log")
    ax3.set_ylim(min(role_lift) / 2.0, max(role_lift) * 3.0)
    ax3.set_xticks(x)
    ax3.set_xticklabels(cohorts_lbl, fontsize=8.2)
    ax3.set_ylabel("Aggregate Role-Aware Trade Lift (x, log scale)")
    ax3.set_title("C. Aggregate Trade Lift")
    ax3.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax3)

    fig.tight_layout()
    fig.savefig(fig_dir / "fig5_tier2_anomalies_5487_and_g10.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def make_fig6_false_positive_controls(con: duckdb.DuckDBPyConnection, pairs_df: pd.DataFrame, cohorts: dict, summary: dict, accts: pd.DataFrame, fig_dir: Path) -> None:
    # Panel A: trades by second of minute, split out the three largest one-way TWAP takers
    twap3 = TWAP_CONTROL_IDS[:3]
    sec_df = con.execute(
        f"""
        SELECT
            EXTRACT(SECOND FROM ts)::INT AS sec,
            COUNT(*) AS total_n,
            SUM(CASE WHEN taker IN ({id_list(twap3)}) THEN 1 ELSE 0 END) AS twap3_n
        FROM trades
        GROUP BY 1 ORDER BY 1
        """
    ).df()
    sec_df["other_n"] = sec_df["total_n"] - sec_df["twap3_n"]
    spikes = sorted(sec_df.nlargest(2, "total_n")["sec"].astype(int))
    spike_rows = sec_df[sec_df["sec"].isin(spikes)]
    base_mean = float(sec_df[~sec_df["sec"].isin(spikes)]["total_n"].mean())
    spike_twap = int(spike_rows["twap3_n"].sum())
    assert spike_twap == int(summary["twap_1141_listed_twap_trades"])
    excess_share = 100.0 * spike_twap / (float(spike_rows["total_n"].sum()) - 2.0 * base_mean)
    inv = accts[accts["user_id"].isin(twap3)]["inv_ratio"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.0), gridspec_kw={"width_ratios": [1.15, 1.0]})

    ax1.bar(sec_df["sec"], sec_df["other_n"] / 1000.0, color=C_LIGHT, width=0.8, label="All other takers")
    ax1.bar(sec_df["sec"], sec_df["twap3_n"] / 1000.0, bottom=sec_df["other_n"] / 1000.0, color=C_TEAL, width=0.8,
            label=f"{len(twap3)} one-way TWAP takers ({', '.join(map(str, twap3))})")
    ax1.axhline(base_mean / 1000.0, color=C_SLATE, linestyle="--", linewidth=1.0,
                label=f"Mean of other seconds ({base_mean / 1000.0:.2f}k trades)")
    pcts = [100.0 * (float(r["total_n"]) / base_mean - 1.0) for _, r in spike_rows.iterrows()]
    y_max = float(sec_df["total_n"].max()) / 1000.0
    lbl_xy = (30, y_max * 1.13)
    ax1.annotate(
        f":{spikes[0]:02d} and :{spikes[1]:02d} spikes ({pcts[0]:+.1f}% and {pcts[1]:+.1f}% vs mean);\n"
        f"the {len(twap3)} TWAP takers fill {spike_twap:,} of those trades,\n"
        f"{excess_share:.0f}% of the excess over two average seconds\n(inv ratio {inv.min():.3f}-{inv.max():.3f})",
        xy=(spikes[0], float(spike_rows.iloc[0]["total_n"]) / 1000.0), xytext=lbl_xy,
        arrowprops=dict(arrowstyle="->", color="#0F766E", lw=1.0),
        fontsize=7.8, color="#0F766E", fontweight="bold", ha="center", va="center",
        bbox=dict(boxstyle="round,pad=0.25", fc="#F0FDFA", ec=C_TEAL, lw=0.7),
    )
    ax1.annotate(
        "", xy=(spikes[1], float(spike_rows.iloc[1]["total_n"]) / 1000.0), xytext=(lbl_xy[0] + 6, y_max * 1.06),
        arrowprops=dict(arrowstyle="->", color="#0F766E", lw=1.0),
    )
    ax1.set_xlabel("Second of Minute (0 to 59)")
    ax1.set_ylabel("Trades (thousands)")
    ax1.set_ylim(0, y_max * 1.3)
    ax1.set_title(f"A. Control: Market-Wide :{spikes[0]:02d} / :{spikes[1]:02d} Spike and One-Way TWAP Flow")
    ax1.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax1)
    ax1.legend(loc="lower right", fontsize=7.6, frameon=True, facecolor="white")

    # Panel B: volume lift vs role-aware trade lift for the small-clip control pairs and the flagged cohorts
    sc = set(SMALL_CLIP_CONTROL_IDS)
    rows = [
        (f"{int(r['u'])} <-> {int(r['v'])}\n(small-clip control)", float(r["vol_lift"]), float(r["trade_lift"]), C_TEAL)
        for _, r in pairs_df[pairs_df["u"].isin(sc) & pairs_df["v"].isin(sc)].sort_values(["u", "v"]).iterrows()
    ]
    for cid, lbl, col in ((G10_CLUSTER, "G10 aggregate\n(Tier 2)", C_BLUE), (K10_CLUSTER, "K10 aggregate\n(Tier 1)", C_RED), (PAIR_CLUSTER, None, C_AMBER)):
        ids = set(cohorts[cid])
        sub = pairs_df[pairs_df["u"].isin(ids) & pairs_df["v"].isin(ids)]
        if lbl is None:
            lbl = f"Pair {{{', '.join(map(str, cohorts[cid]))}}}\n(Tier 1)"
        rows.append((lbl, float(sub["obs_vol"].sum() / sub["exp_vol"].sum()), float(sub["obs_trades"].sum() / sub["exp_trades"].sum()), col))
    labels, v_lifts, t_lifts, cols = map(list, zip(*rows))

    y = np.arange(len(labels))
    h = 0.36
    ax2.barh(y + h / 2, v_lifts, height=h, color=cols, alpha=0.45, edgecolor=cols, hatch="//", label="Hourly role-aware VOLUME lift (x)")
    ax2.barh(y - h / 2, t_lifts, height=h, color=cols, alpha=0.92, label="Hourly role-aware TRADE lift (x)")
    for yi, vl, tl in zip(y, v_lifts, t_lifts):
        ax2.text(vl * 1.12, yi + h / 2, f"{vl:.1f}x", va="center", fontsize=7.4, color="#334155")
        ax2.text(tl * 1.12, yi - h / 2, f"{tl:.2f}x" if tl < 1 else f"{tl:.1f}x", va="center", fontsize=7.6, fontweight="bold", color="#0F172A")
    ax2.axvline(1.0, color="#64748B", linestyle=":", linewidth=1.0)

    ax2.set_xscale("log")
    ax2.set_xlim(min(v_lifts + t_lifts) / 1.5, max(v_lifts + t_lifts) * 6.0)
    ax2.set_yticks(y)
    ax2.set_yticklabels(labels, fontsize=7.8)
    ax2.invert_yaxis()
    ax2.set_xlabel("Lift vs Hourly Role-Aware Null (log scale)")
    ax2.set_title("B. Volume Lift vs Trade Lift: Small-Clip Controls and Flagged Groups")
    ax2.grid(axis="x", linestyle="--", alpha=0.5)
    clean_spines(ax2)
    ax2.legend(loc="upper right", fontsize=7.4, frameon=True, facecolor="white")

    fig.tight_layout()
    fig.savefig(fig_dir / "fig6_false_positive_controls.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    default_csv = root / "raw_data" / "xms-challenge-data.csv"
    parser = argparse.ArgumentParser(description="Generate Issue #1236 investigation charts")
    parser.add_argument("--input", type=Path, default=default_csv, help="Path to xms-challenge-data.csv")
    parser.add_argument("--out-dir", type=Path, default=root, help="Submission root directory")
    args = parser.parse_args()

    csv_path = args.input
    if not csv_path.exists():
        raise SystemExit(f"Dataset not found at {csv_path}; pass --input or run code/download_data.py first")
    digest = sha256_file(csv_path)
    if digest != EXPECTED_SHA256:
        raise RuntimeError(f"Unexpected input dataset SHA-256: {digest} != {EXPECTED_SHA256}")

    fig_dir = args.out_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    findings_dir = args.out_dir / "findings"
    cohorts, summary, accts = load_findings(findings_dir)

    con = duckdb.connect()
    con.execute("SET threads TO 1")
    build_base_table(con, csv_path, dedup=False)
    pairs_df = compute_role_aware_pairs(con, min_trades=5).sort_values(["u", "v"]).reset_index(drop=True)

    make_fig1_market_timeline(con, cohorts, summary, fig_dir)
    make_fig2_null_volcano(pairs_df, cohorts, findings_dir, fig_dir)
    make_fig3_k10_clique_and_inventory(con, cohorts, summary, findings_dir, fig_dir)
    make_fig4_pair_58_8240(con, cohorts, summary, findings_dir, fig_dir)
    make_fig5_tier2_anomalies(con, cohorts, summary, fig_dir)
    make_fig6_false_positive_controls(con, pairs_df, cohorts, summary, accts, fig_dir)

    print("Generated 6 figures in", fig_dir)
    for p in sorted(fig_dir.glob("*.png")):
        print(f"  {p.name}: {p.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
