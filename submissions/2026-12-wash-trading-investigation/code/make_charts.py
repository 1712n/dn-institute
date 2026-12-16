"""Generate all 6 investigation figures directly from raw trade data and findings CSVs."""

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
from matplotlib.colors import LogNorm

from run_investigation import build_base_table, compute_role_aware_pairs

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

K10_IDS = [4476, 9812, 10189, 248, 1515, 1818, 2935, 6435, 6524, 7375]
CORE3_IDS = [4476, 9812, 10189]
G10_IDS = [1126, 1312, 2335, 3192, 4823, 8635, 8665, 9260, 10407, 10503]
CLONE8_IDS = [273, 951, 1424, 1698, 5688, 6155, 6176, 8826]


def clean_spines(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def make_fig1_market_timeline(con: duckdb.DuckDBPyConnection, fig_dir: Path) -> None:
    k10_str = ",".join(map(str, K10_IDS))
    hr_df = con.execute(
        f"""
        SELECT
            hr,
            AVG(price) AS avg_px,
            SUM(notional) / 1e6 AS mkt_vol_m,
            SUM(CASE WHEN buyer IN ({k10_str}) AND seller IN ({k10_str}) THEN notional ELSE 0.0 END) / 1e3 AS k10_vol_k,
            SUM(CASE WHEN (buyer = 58 AND seller = 8240) OR (buyer = 8240 AND seller = 58) THEN notional ELSE 0.0 END) / 1e3 AS p58_vol_k,
            100.0 * SUM(CASE WHEN (buyer IN ({k10_str}) AND seller IN ({k10_str}))
                               OR (buyer = 58 AND seller = 8240) OR (buyer = 8240 AND seller = 58)
                             THEN notional ELSE 0.0 END) / SUM(notional) AS wash_share_pct
        FROM trades
        GROUP BY 1
        ORDER BY 1
        """
    ).df()
    hr_df["hr"] = pd.to_datetime(hr_df["hr"])

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10.5, 6.2), sharex=True, gridspec_kw={"height_ratios": [1.2, 1.0]})

    # Top panel: Hourly market volume (bars) + price (line)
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
    ax1b.set_ylim(8.3, 11.2)
    ax1.set_title("Market Price, Total Volume, and Tier 1 Direct Wash Volume (Sep 21 to Sep 27, 2026 UTC)")

    # Combined legend for ax1
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1b.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper right", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.5)

    # Bottom panel: Direct Tier-1 wash volume ($k) + wash share of market (%)
    ax2.bar(hr_df["hr"], hr_df["k10_vol_k"], width=0.036, color=C_RED, alpha=0.85, label="K10 internal wash ($k)")
    ax2.bar(
        hr_df["hr"], hr_df["p58_vol_k"], bottom=hr_df["k10_vol_k"], width=0.036,
        color=C_AMBER, alpha=0.9, label="Pair {58, 8240} bilateral wash ($k)"
    )
    ax2.axvspan(pd.Timestamp("2026-09-24 00:00:00"), pd.Timestamp("2026-09-25 23:59:59"), color=C_AMBER, alpha=0.08, zorder=0)
    ax2.text(
        pd.Timestamp("2026-09-25 00:00:00"), 64.0,
        "Pair {58, 8240} 48h window\n(Sep 24-25 only)", ha="center", va="center",
        fontsize=8, color="#92400E", bbox=dict(boxstyle="round,pad=0.25", fc="#FEF3C7", ec="#F59E0B", lw=0.7)
    )
    ax2.set_ylabel("Direct Wash Volume ($k / hr)", color=C_RED)
    ax2.set_ylim(0, 118)
    ax2.grid(axis="y", linestyle="--", alpha=0.6)
    clean_spines(ax2)

    ax2b = ax2.twinx()
    ax2b.plot(hr_df["hr"], hr_df["wash_share_pct"], color="#7C2D12", linewidth=1.2, linestyle="-", alpha=0.8, label="Tier 1 share of hourly mkt (%)")
    ax2b.set_ylabel("Direct Wash Share (% of hr vol)", color="#7C2D12")
    ax2b.set_ylim(0, 4.4)
    ax2b.spines["top"].set_visible(False)
    ax2b.spines["left"].set_visible(False)

    peak_row = hr_df.loc[hr_df["wash_share_pct"].idxmax()]
    ax2b.annotate(
        f"Peak: {peak_row['wash_share_pct']:.2f}% of hr\n(Sep 24 12:00 UTC)",
        xy=(peak_row["hr"], peak_row["wash_share_pct"]),
        xytext=(pd.Timestamp("2026-09-26 03:00:00"), 3.85),
        arrowprops=dict(arrowstyle="->", color="#7C2D12", lw=0.9),
        fontsize=8, color="#7C2D12", ha="center",
    )

    h3, l3 = ax2.get_legend_handles_labels()
    h4, l4 = ax2b.get_legend_handles_labels()
    ax2.legend(h3 + h4, l3 + l4, loc="upper left", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.2)

    ax2.xaxis.set_major_locator(mdates.DayLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax2.set_xlabel("UTC Date (2026)")

    fig.tight_layout()
    fig.savefig(fig_dir / "fig1_market_overview_and_wash_timeline.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def make_fig2_null_volcano(pairs_df: pd.DataFrame, fig_dir: Path) -> None:
    k10_set = set(K10_IDS)
    g10_set = set(G10_IDS)
    c8_set = set(CLONE8_IDS)

    df = pairs_df.copy()
    df["plot_lift"] = np.clip(df["trade_lift"].to_numpy(), 0.05, 600.0)
    df["plot_size"] = np.clip(np.sqrt(df["obs_vol"].to_numpy() / 400.0), 10.0, 260.0)

    def grp(r):
        u, v = int(r["u"]), int(r["v"])
        if {u, v} == {58, 8240}:
            return "PAIR58"
        if u in k10_set and v in k10_set:
            return "K10"
        if u in g10_set and v in g10_set:
            return "G10"
        if u in c8_set and v in c8_set:
            return "CLONE8"
        if {u, v} & {544, 9543, 679} and 7936 in {u, v}:
            return "SWEEP7936"
        return "BG"

    df["grp"] = df.apply(grp, axis=1)

    fig, ax = plt.subplots(figsize=(10.0, 5.8))

    bg = df[df["grp"] == "BG"]
    ax.scatter(bg["plot_lift"], bg["reciprocity"], s=bg["plot_size"] * 0.45, color=C_GRAY, alpha=0.22, edgecolors="none", label=f"All other pairs >= 5 trades (n={len(bg):,})", zorder=1)

    c8 = df[df["grp"] == "CLONE8"]
    ax.scatter(c8["plot_lift"], c8["reciprocity"], s=45, color=C_TEAL, alpha=0.85, edgecolors="white", linewidth=0.5, label=f"Control: Clone-8 sharded MM pairs (n={len(c8)})", zorder=3)

    sw = df[df["grp"] == "SWEEP7936"]
    ax.scatter(sw["plot_lift"], sw["reciprocity"], s=110, marker="s", color="#0F766E", alpha=0.9, edgecolors="white", linewidth=0.6, label="Control: 7936 whale-sweep pairs (544, 9543, 679)", zorder=4)

    g10 = df[df["grp"] == "G10"]
    ax.scatter(g10["plot_lift"], g10["reciprocity"], s=42, color=C_BLUE, alpha=0.8, edgecolors="white", linewidth=0.4, label=f"Tier 2: G10 synchronized fleet (45 pairs, avg 4.2x)", zorder=4)

    k10 = df[df["grp"] == "K10"]
    ax.scatter(k10["plot_lift"], k10["reciprocity"], s=k10["plot_size"] * 0.9, color=C_RED, alpha=0.88, edgecolors="#7F1D1D", linewidth=0.6, label="Tier 1: K10 wash ring (all 45/45 pairs, 40x-114x)", zorder=5)

    p58 = df[df["grp"] == "PAIR58"]
    ax.scatter(p58["plot_lift"], p58["reciprocity"], s=210, marker="*", color=C_AMBER, edgecolors="#78350F", linewidth=0.9, label="Tier 1: Pair {58, 8240} (378.6x lift, recip 1.000)", zorder=6)

    ax.axvline(1.0, color="#64748B", linestyle=":", linewidth=1.0, zorder=2)
    ax.axvline(25.0, color=C_RED, linestyle="--", linewidth=0.9, alpha=0.65, zorder=2)
    ax.axhline(0.35, color=C_RED, linestyle="--", linewidth=0.9, alpha=0.65, zorder=2)

    ax.text(1.06, 1.025, "Random expectation (lift = 1.0x)", fontsize=8, color="#475569")
    ax.text(27.0, 0.37, "Tier 1 threshold (lift >= 25x, recip >= 0.35)", fontsize=8, color=C_RED)

    # Callouts for key points
    ax.annotate(
        "Pair {58, 8240}\n474 trades, $78.9k\n378.6x lift, p < 1e-300",
        xy=(378.62, 0.9999), xytext=(155, 0.78),
        arrowprops=dict(arrowstyle="->", color="#92400E", lw=1.0),
        fontsize=8.2, fontweight="bold", color="#92400E",
        bbox=dict(boxstyle="round,pad=0.3", fc="#FEF3C7", ec=C_AMBER, lw=0.8),
    )
    ax.annotate(
        "K10 Core-3\n{4476, 9812, 10189}\n81x-114x, recip >=0.96",
        xy=(81.1, 0.981), xytext=(8.0, 0.87),
        arrowprops=dict(arrowstyle="->", color="#991B1B", lw=0.9),
        fontsize=7.8, color="#991B1B",
        bbox=dict(boxstyle="round,pad=0.25", fc="#FEE2E2", ec=C_RED, lw=0.7),
    )
    ax.annotate(
        "7936 <-> 544/9543/679\n(high recip, but only 1.1x-6.0x\nrole-aware lift; 84-106 sweeps)",
        xy=(1.13, 0.943), xytext=(0.12, 1.005),
        arrowprops=dict(arrowstyle="->", color="#0F766E", lw=0.8),
        fontsize=7.7, color="#0F766E", va="top",
        bbox=dict(boxstyle="round,pad=0.22", fc="#F0FDFA", ec=C_TEAL, lw=0.7),
    )

    ax.set_xscale("log")
    ax.set_xlim(0.08, 650)
    ax.set_ylim(-0.04, 1.10)
    ax.set_xlabel("Hourly Role-Aware Trade Lift (Observed / Expected Trades, log scale)")
    ax.set_ylabel("Bilateral Volume Reciprocity: min(u->v, v->u) / max(u->v, v->u)")
    ax.set_title("Role-Aware Null Model Screen Across All 18,416 Counterparty Pairs (>= 5 Trades)")
    ax.grid(True, which="major", linestyle="--", alpha=0.5)
    clean_spines(ax)
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.95, fontsize=8.0)

    fig.tight_layout()
    fig.savefig(fig_dir / "fig2_null_model_volcano.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def make_fig3_k10_clique_and_inventory(con: duckdb.DuckDBPyConnection, fig_dir: Path) -> None:
    k10_str = ",".join(map(str, K10_IDS))
    # Left panel: 10x10 trade count matrix ordered with Core-3 first
    edge_df = con.execute(
        f"""
        SELECT LEAST(buyer, seller) AS u, GREATEST(buyer, seller) AS v, COUNT(*) AS n
        FROM trades
        WHERE buyer IN ({k10_str}) AND seller IN ({k10_str})
        GROUP BY 1, 2
        """
    ).df()
    idx_map = {uid: i for i, uid in enumerate(K10_IDS)}
    mat = np.zeros((10, 10), dtype=int)
    for _, r in edge_df.iterrows():
        i, j = idx_map[int(r["u"])], idx_map[int(r["v"])]
        mat[i, j] = int(r["n"])
        mat[j, i] = int(r["n"])

    # Right panel: Individual member cumulative net base vs pooled 10-account sum
    inv_df = con.execute(
        f"""
        WITH legs AS (
            SELECT ts, tid, buyer AS uid, amt AS d_amt FROM trades WHERE buyer IN ({k10_str})
            UNION ALL
            SELECT ts, tid, seller AS uid, -amt AS d_amt FROM trades WHERE seller IN ({k10_str})
        )
        SELECT ts, uid, d_amt FROM legs ORDER BY ts, tid
        """
    ).df()
    inv_df["ts"] = pd.to_datetime(inv_df["ts"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.2), gridspec_kw={"width_ratios": [1.0, 1.25]})

    # Heatmap
    masked = np.ma.masked_where(np.eye(10, dtype=bool), mat)
    im = ax1.imshow(masked, cmap="Reds", vmin=0, vmax=115, aspect="equal")
    ax1.set_xticks(range(10))
    ax1.set_yticks(range(10))
    labels = [f"{u}*" if u in CORE3_IDS else str(u) for u in K10_IDS]
    ax1.set_xticklabels(labels, rotation=45, ha="right", fontsize=8.5)
    ax1.set_yticklabels(labels, fontsize=8.5)
    for i in range(10):
        for j in range(10):
            if i == j:
                ax1.text(j, i, "-", ha="center", va="center", color="#94A3B8", fontsize=8)
            else:
                val = mat[i, j]
                txt_col = "white" if val >= 65 else "#0F172A"
                ax1.text(j, i, str(val), ha="center", va="center", color=txt_col, fontsize=7.8, fontweight="bold" if val >= 70 else "normal")
    # Box around Core-3
    rect = plt.Rectangle((-0.5, -0.5), 3, 3, fill=False, edgecolor="#7F1D1D", linewidth=2.2)
    ax1.add_patch(rect)
    ax1.set_title("A. K10 Full-Mesh Trade Matrix (45/45 Pairs)\n*Core-3 {4476, 9812, 10189}: avg 89.0 vs 32.3")
    cbar = fig.colorbar(im, ax=ax1, fraction=0.044, pad=0.04)
    cbar.set_label("Internal trades per pair", fontsize=8.5)

    # Cumulative inventory lines (resample hourly for clean curve, plus exact final point)
    inv_df["hr"] = inv_df["ts"].dt.floor("h")
    hourly_piv = inv_df.groupby(["hr", "uid"])["d_amt"].sum().unstack(fill_value=0.0).cumsum()
    # Add exact final timestamp row
    final_totals = inv_df.groupby("uid")["d_amt"].sum()
    final_ts = inv_df["ts"].max()
    hourly_piv.loc[final_ts] = final_totals

    cmap_lines = plt.get_cmap("tab10")
    for k, uid in enumerate(K10_IDS):
        ax2.plot(
            hourly_piv.index, hourly_piv[uid],
            color=cmap_lines(k), linewidth=1.05, alpha=0.65,
            label=f"{uid} ({final_totals[uid]:+.0f})"
        )
    pooled = hourly_piv.sum(axis=1)
    final_pooled = round(float(pooled.iloc[-1]), 1) + 0.0
    ax2.plot(pooled.index, pooled.values, color="#0F172A", linewidth=2.6, label=f"10-Account Sum (Final = {final_pooled:.1f})", zorder=10)
    ax2.axhline(0.0, color="#64748B", linestyle=":", linewidth=0.9)

    ax2.annotate(
        "Individual accounts drift\n-5,822 to +5,849 tokens,\nbut pooled sum = EXACT 0.0\n(0/200,000 random draws)",
        xy=(final_ts, 0.0), xytext=(pd.Timestamp("2026-09-23 14:00:00"), -4600),
        arrowprops=dict(arrowstyle="->", color="#0F172A", lw=1.1),
        fontsize=8.2, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.3", fc="#F8FAFC", ec="#0F172A", lw=0.8),
    )

    ax2.set_title("B. K10 Pooled Inventory Control Across All 7,940 Trades")
    ax2.set_ylabel("Cumulative Net Base Position (tokens)")
    ax2.set_xlabel("UTC Date (2026)")
    ax2.xaxis.set_major_locator(mdates.DayLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax2.grid(True, linestyle="--", alpha=0.5)
    clean_spines(ax2)
    ax2.legend(loc="upper left", ncol=2, fontsize=7.2, frameon=True, facecolor="white", framealpha=0.92)

    fig.tight_layout()
    fig.savefig(fig_dir / "fig3_k10_clique_and_inventory_proof.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def make_fig4_pair_58_8240(con: duckdb.DuckDBPyConnection, findings_dir: Path, fig_dir: Path) -> None:
    daily = con.execute(
        """
        WITH legs AS (
            SELECT day, buyer AS uid, seller AS cp, notional FROM trades WHERE buyer IN (58, 8240)
            UNION ALL
            SELECT day, seller AS uid, buyer AS cp, notional FROM trades WHERE seller IN (58, 8240)
        )
        SELECT
            day,
            SUM(CASE WHEN cp IN (58, 8240) THEN notional ELSE 0.0 END) / 2000.0 AS pair_vol_k,
            SUM(CASE WHEN cp NOT IN (58, 8240) THEN notional ELSE 0.0 END) / 2000.0 AS avg_ext_vol_k
        FROM legs
        GROUP BY 1 ORDER BY 1
        """
    ).df()
    daily["day_lbl"] = pd.to_datetime(daily["day"]).dt.strftime("%b %d")

    p58_df = pd.read_csv(findings_dir / "pair_58_8240_trades.csv")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.9), gridspec_kw={"width_ratios": [1.0, 1.15]})

    # Left panel: Daily bilateral vs external volume
    x = np.arange(len(daily))
    ax1.bar(x, daily["pair_vol_k"], color=C_AMBER, label="Bilateral {58 <-> 8240} ($k)", width=0.58)
    ax1.bar(x, daily["avg_ext_vol_k"], bottom=daily["pair_vol_k"], color=C_LIGHT, label="Avg external volume per acct ($k)", width=0.58)
    for i, r in daily.iterrows():
        if r["pair_vol_k"] > 0:
            pct = 100.0 * r["pair_vol_k"] / (r["pair_vol_k"] + r["avg_ext_vol_k"])
            ax1.text(i, r["pair_vol_k"] / 2.0, f"${r['pair_vol_k']:.1f}k\n({pct:.0f}%)", ha="center", va="center", fontsize=8, fontweight="bold", color="white")
        else:
            ax1.text(i, r["avg_ext_vol_k"] + 1.2, "0 pair", ha="center", va="bottom", fontsize=7.5, color="#64748B")
    ax1.set_xticks(x)
    ax1.set_xticklabels(daily["day_lbl"])
    ax1.set_ylabel("Daily Volume per Account ($k)")
    ax1.set_ylim(0, 68)
    ax1.set_title("A. Pair {58, 8240}: Sudden 48-Hour Campaign (Sep 24-25)")
    ax1.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax1)
    ax1.legend(loc="upper right", fontsize=8.2, frameon=True, facecolor="white")

    # Right panel: Offset from 5-minute clock grid
    offs = p58_df["offset_from_5m_grid_s"].to_numpy()
    bins = np.arange(-15.5, 16.5, 1.0)
    ax2.hist(offs, bins=bins, color=C_AMBER, edgecolor="#92400E", alpha=0.88)
    ax2.axvline(0.0, color=C_SLATE, linestyle="--", linewidth=1.1)
    ax2.axhline(474.0 / 300.0, color=C_RED, linestyle=":", linewidth=1.2, label="Uniform expectation (1.58 trades/sec)")
    ax2.set_xlim(-17, 17)
    ax2.set_ylim(0, 96)
    ax2.set_xlabel("Timing Offset from Exact 5-Minute UTC Boundary (:00, :05, :10, ...) [seconds]")
    ax2.set_ylabel("Trade Count (out of 474 bilateral trades)")
    ax2.set_title("B. 5-Minute Clockwork Schedule & Exact Mirror Sizing")
    ax2.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax2)
    ax2.legend(loc="upper left", fontsize=8.0, frameon=True, facecolor="white")

    summary_box = (
        "474 bilateral trades in 48h\n"
        "470 / 474 (99.2%) within +/-10s\n"
        "474 / 474 (100%) within [-12s, +11s]\n"
        "237 exact mirror pairs (16.0-19.6)\n"
        "Net base = 0.0 | Cash diff = $2.68\n"
        "Role lift = 378.6x (p < 1e-300)"
    )
    ax2.text(
        0.97, 0.96, summary_box, transform=ax2.transAxes,
        va="top", ha="right", fontsize=7.8,
        bbox=dict(boxstyle="round,pad=0.32", fc="#FFFBEB", ec=C_AMBER, lw=0.8),
    )

    fig.tight_layout()
    fig.savefig(fig_dir / "fig4_pair_58_8240_clockwork.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def make_fig5_tier2_anomalies(con: duckdb.DuckDBPyConnection, pairs_df: pd.DataFrame, fig_dir: Path) -> None:
    # Panel A: Account 5487 minute-by-minute buys vs sells & price on Sep 22 22:36 - 22:56
    df5487 = con.execute(
        """
        WITH mkt AS (
            SELECT DATE_TRUNC('minute', ts) AS min_ts, AVG(price) AS mkt_px
            FROM trades
            WHERE ts BETWEEN '2026-09-22 22:36:00' AND '2026-09-22 22:56:59'
            GROUP BY 1
        ),
        a AS (
            SELECT DATE_TRUNC('minute', ts) AS min_ts,
                   SUM(CASE WHEN taker_side = 'BUY' THEN 1 ELSE 0 END) AS buy_n,
                   SUM(CASE WHEN taker_side = 'SELL' THEN 1 ELSE 0 END) AS sell_n,
                   SUM(CASE WHEN taker_side = 'BUY' THEN amt ELSE 0.0 END) AS buy_amt,
                   SUM(CASE WHEN taker_side = 'SELL' THEN amt ELSE 0.0 END) AS sell_amt
            FROM trades
            WHERE (taker = 5487 OR maker = 5487)
              AND ts BETWEEN '2026-09-22 22:36:00' AND '2026-09-22 22:56:59'
            GROUP BY 1
        )
        SELECT m.min_ts, m.mkt_px,
               COALESCE(a.buy_n, 0) AS buy_n, COALESCE(a.sell_n, 0) AS sell_n,
               COALESCE(a.buy_amt, 0.0) AS buy_amt, COALESCE(a.sell_amt, 0.0) AS sell_amt
        FROM mkt m LEFT JOIN a USING (min_ts)
        ORDER BY 1
        """
    ).df()
    df5487["min_ts"] = pd.to_datetime(df5487["min_ts"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.0), gridspec_kw={"width_ratios": [1.18, 1.0]})

    # Panel A: 5487 churn vs dump (bar = net token flow / trade count annotation)
    ax1.bar(df5487["min_ts"], df5487["buy_n"], width=0.00055, color=C_TEAL, alpha=0.85, label="5487 buy fills / min")
    ax1.bar(df5487["min_ts"], -df5487["sell_n"], width=0.00055, color=C_RED, alpha=0.85, label="5487 sell fills / min (neg)")
    ax1.axhline(0, color="#64748B", linewidth=0.8)
    ax1.axvline(pd.Timestamp("2026-09-22 22:52:20"), color=C_SLATE, linestyle="--", linewidth=1.2)
    ax1.text(
        pd.Timestamp("2026-09-22 22:45:30"), 34,
        "13-min 1.0-token churn\n(610 fills, -$4.57 gross)", ha="center", fontsize=8,
        bbox=dict(boxstyle="round,pad=0.25", fc="#F1F5F9", ec="#64748B", lw=0.7),
    )
    ax1.annotate(
        "Immediate dump\n(2,994 tokens in 3 min;\n5,368 total @ 10.24-10.49)",
        xy=(pd.Timestamp("2026-09-22 22:53:00"), -46),
        xytext=(pd.Timestamp("2026-09-22 22:55:25"), -27),
        arrowprops=dict(arrowstyle="->", color=C_RED, lw=0.9),
        ha="center", fontsize=7.6, color="#991B1B",
        bbox=dict(boxstyle="round,pad=0.24", fc="#FEE2E2", ec=C_RED, lw=0.7),
    )
    ax1.set_xlim(pd.Timestamp("2026-09-22 22:36:30"), pd.Timestamp("2026-09-22 22:58:45"))
    ax1.set_ylim(-54, 46)
    ax1.set_ylabel("Account 5487 Fill Count (+Buy / -Sell)")
    ax1.set_xlabel("UTC Time on Sep 22, 2026")
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax1.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax1)

    ax1b = ax1.twinx()
    ax1b.plot(df5487["min_ts"], df5487["mkt_px"], color=C_SLATE, linewidth=1.8, label="Market price")
    ax1b.set_ylabel("Market Price", color=C_SLATE)
    ax1b.set_ylim(9.92, 10.42)
    ax1b.spines["top"].set_visible(False)
    ax1b.spines["left"].set_visible(False)
    ax1.set_title("A. Account 5487: Alternating 1.0-Token Churn Into Local Top Dump")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1b.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="lower left", fontsize=7.6, frameon=True, facecolor="white")

    # Panel B: Multi-account cohort comparison (Clone-8 vs G10 vs K10)
    c8_sub = pairs_df[pairs_df["u"].isin(set(CLONE8_IDS)) & pairs_df["v"].isin(set(CLONE8_IDS))]
    g10_sub = pairs_df[pairs_df["u"].isin(set(G10_IDS)) & pairs_df["v"].isin(set(G10_IDS))]
    k10_sub = pairs_df[pairs_df["u"].isin(set(K10_IDS)) & pairs_df["v"].isin(set(K10_IDS))]
    cohorts = ["Control: Clone-8\n(8 passive MM shards)", "Tier 2: G10\n(10 sync bot fleet)", "Tier 1: K10\n(10 wash ring)"]
    int_share = [0.53, 6.63, 67.94]
    role_lift = [
        float(c8_sub["obs_trades"].sum() / c8_sub["exp_trades"].sum()),
        float(g10_sub["obs_trades"].sum() / g10_sub["exp_trades"].sum()),
        float(k10_sub["obs_trades"].sum() / k10_sub["exp_trades"].sum()),
    ]
    colors = [C_TEAL, C_BLUE, C_RED]

    x = np.arange(len(cohorts))
    w = 0.35
    b1 = ax2.bar(x - w / 2, int_share, width=w, color=colors, alpha=0.9, label="Internal share of group gross vol (%)")
    b2 = ax2.bar(x + w / 2, role_lift, width=w, color=colors, alpha=0.45, hatch="//", edgecolor=colors, label="Aggregate role-aware trade lift (x)")

    for bar, val in zip(b1, int_share):
        ax2.text(bar.get_x() + bar.get_width() / 2, val + 1.2, f"{val:.2f}%", ha="center", va="bottom", fontsize=8, fontweight="bold")
    for bar, val in zip(b2, role_lift):
        ax2.text(bar.get_x() + bar.get_width() / 2, val + 1.2, f"{val:.1f}x", ha="center", va="bottom", fontsize=8)

    ax2.annotate(
        "G10 co-fires 99.4% SAME side\n& ends net short -4,375.5\n(incidental sibling crossing)",
        xy=(1, 10), xytext=(0.45, 36),
        arrowprops=dict(arrowstyle="->", color=C_BLUE, lw=0.9),
        fontsize=7.9, color="#1E40AF",
        bbox=dict(boxstyle="round,pad=0.25", fc="#EFF6FF", ec=C_BLUE, lw=0.7),
    )

    ax2.set_xticks(x)
    ax2.set_xticklabels(cohorts, fontsize=8.4)
    ax2.set_ylim(0, 79)
    ax2.set_ylabel("Percentage (%) / Lift Multiple (x)")
    ax2.set_title("B. Multi-Account Comparison: Sharded MM vs Sync Fleet vs Wash Ring")
    ax2.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax2)
    ax2.legend(loc="upper left", fontsize=7.8, frameon=True, facecolor="white")

    fig.tight_layout()
    fig.savefig(fig_dir / "fig5_tier2_anomalies_5487_and_g10.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def make_fig6_false_positive_controls(con: duckdb.DuckDBPyConnection, pairs_df: pd.DataFrame, fig_dir: Path) -> None:
    # Panel A: Second-of-minute trade histogram showing :11 and :41 spikes explained by one-way TWAP bots
    sec_df = con.execute(
        """
        SELECT
            EXTRACT(SECOND FROM ts)::INT AS sec,
            COUNT(*) AS total_n,
            SUM(CASE WHEN taker IN (1357, 9719, 4425) THEN 1 ELSE 0 END) AS twap3_n
        FROM trades
        GROUP BY 1 ORDER BY 1
        """
    ).df()
    sec_df["other_n"] = sec_df["total_n"] - sec_df["twap3_n"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8), gridspec_kw={"width_ratios": [1.15, 1.0]})

    ax1.bar(sec_df["sec"], sec_df["other_n"] / 1000.0, color=C_LIGHT, width=0.8, label="All other accounts")
    ax1.bar(sec_df["sec"], sec_df["twap3_n"] / 1000.0, bottom=sec_df["other_n"] / 1000.0, color=C_TEAL, width=0.8, label="3 one-way TWAP buyers (1357, 9719, 4425)")
    ax1.axhline(sec_df[~sec_df["sec"].isin([11, 41])]["total_n"].mean() / 1000.0, color=C_SLATE, linestyle="--", linewidth=1.0, label="Baseline mean (10.47k / sec)")
    ax1.annotate(
        ":11 & :41 spikes (+35%)\n100% explained by 3 one-way\nTWAP buyers (inv ratio 0.999-1.000)",
        xy=(11, 14.03), xytext=(26, 15.1),
        arrowprops=dict(arrowstyle="->", color="#0F766E", lw=1.0),
        fontsize=8, color="#0F766E", fontweight="bold", ha="center",
        bbox=dict(boxstyle="round,pad=0.25", fc="#F0FDFA", ec=C_TEAL, lw=0.7),
    )
    ax1.annotate(
        "", xy=(41, 13.59), xytext=(34.5, 14.6),
        arrowprops=dict(arrowstyle="->", color="#0F766E", lw=1.0),
    )
    ax1.set_xlabel("Second of Minute (0 to 59)")
    ax1.set_ylabel("Trades (thousands)")
    ax1.set_ylim(0, 17.2)
    ax1.set_title("A. Control: Market-Wide :11 / :41 Spike Is One-Way TWAP Flow")
    ax1.grid(axis="y", linestyle="--", alpha=0.5)
    clean_spines(ax1)
    ax1.legend(loc="lower right", fontsize=7.8, frameon=True, facecolor="white")

    # Panel B: Volume-lift bias vs Role-Aware Trade-lift across representative pairs
    rep_specs = [
        ("1131 <-> 10340\n(small-clip bias)", 1131, 10340, C_TEAL),
        ("8186 <-> 10340\n(small-clip bias)", 8186, 10340, C_TEAL),
        ("G10 Aggregate\n(sync fleet)", None, None, C_BLUE),
        ("K10 Aggregate\n(Tier 1 ring)", None, None, C_RED),
        ("Pair {58, 8240}\n(Tier 1 pair)", 58, 8240, C_AMBER),
    ]
    labels, v_lifts, t_lifts, cols = [], [], [], []
    k10_set = set(K10_IDS)
    g10_set = set(G10_IDS)
    for lbl, u, v, col in rep_specs:
        labels.append(lbl)
        cols.append(col)
        if u is not None:
            row = pairs_df[(pairs_df["u"] == min(u, v)) & (pairs_df["v"] == max(u, v))].iloc[0]
            v_lifts.append(float(row["vol_lift"]))
            t_lifts.append(float(row["trade_lift"]))
        elif "G10" in lbl:
            sub = pairs_df[pairs_df["u"].isin(g10_set) & pairs_df["v"].isin(g10_set)]
            v_lifts.append(float(sub["obs_vol"].sum() / sub["exp_vol"].sum()))
            t_lifts.append(float(sub["obs_trades"].sum() / sub["exp_trades"].sum()))
        else:
            sub = pairs_df[pairs_df["u"].isin(k10_set) & pairs_df["v"].isin(k10_set)]
            v_lifts.append(float(sub["obs_vol"].sum() / sub["exp_vol"].sum()))
            t_lifts.append(float(sub["obs_trades"].sum() / sub["exp_trades"].sum()))

    y = np.arange(len(labels))
    h = 0.35
    ax2.barh(y + h / 2, v_lifts, height=h, color=cols, alpha=0.45, edgecolor=cols, hatch="//", label="Hourly role-aware VOLUME lift (x)")
    ax2.barh(y - h / 2, t_lifts, height=h, color=cols, alpha=0.92, label="Hourly role-aware TRADE lift (x)")
    for yi, vl, tl in zip(y, v_lifts, t_lifts):
        ax2.text(vl * 1.12, yi + h / 2, f"{vl:.1f}x", va="center", fontsize=7.8, color="#334155")
        ax2.text(tl * 1.12, yi - h / 2, f"{tl:.1f}x", va="center", fontsize=8.0, fontweight="bold", color="#0F172A")

    ax2.set_xscale("log")
    ax2.set_xlim(1.0, 3500)
    ax2.set_yticks(y)
    ax2.set_yticklabels(labels, fontsize=8.2)
    ax2.set_xlabel("Lift vs Hourly Role-Aware Null (log scale)")
    ax2.set_title("B. Why Trade-Count Null Beats Volume-Only Null on Small Clips")
    ax2.grid(axis="x", linestyle="--", alpha=0.5)
    clean_spines(ax2)
    ax2.legend(loc="lower right", fontsize=7.6, frameon=True, facecolor="white")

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
        alt = root.parent.parent / "raw_data" / "xms-challenge-data.csv"
        if alt.exists():
            csv_path = alt
        else:
            raise FileNotFoundError(f"Dataset not found at {csv_path}; run code/download_data.py first.")

    fig_dir = args.out_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    findings_dir = args.out_dir / "findings"

    con = duckdb.connect()
    build_base_table(con, csv_path, dedup=False)
    pairs_df = compute_role_aware_pairs(con, min_trades=5)

    make_fig1_market_timeline(con, fig_dir)
    make_fig2_null_volcano(pairs_df, fig_dir)
    make_fig3_k10_clique_and_inventory(con, fig_dir)
    make_fig4_pair_58_8240(con, findings_dir, fig_dir)
    make_fig5_tier2_anomalies(con, pairs_df, fig_dir)
    make_fig6_false_positive_controls(con, pairs_df, fig_dir)

    print("Generated 6 figures in", fig_dir)
    for p in sorted(fig_dir.glob("*.png")):
        print(f"  {p.name}: {p.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
