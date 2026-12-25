"""Generate 4 publication-quality figures directly from pipeline artifacts."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.pipeline import AnalysisArtifacts

plt.rcParams.update(
    {
        "figure.dpi": 160,
        "savefig.dpi": 180,
        "font.size": 10,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
    }
)


def generate_figures(artifacts: AnalysisArtifacts, figures_dir: Path) -> list[Path]:
    figures_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    if not artifacts.k10_trajectory.empty:
        paths.append(
            _fig1_k10_inventory_and_dedup(
                artifacts, figures_dir / "fig1_k10_pooled_inventory_and_dedup.png"
            )
        )
    if not artifacts.flagged_clusters.empty and not artifacts.fee_sensitivity.empty:
        paths.append(
            _fig2_individual_vs_pooled_pnl(
                artifacts, figures_dir / "fig2_individual_vs_pooled_pnl.png"
            )
        )
    if not artifacts.price_dev_summary.empty:
        paths.append(
            _fig3_price_deviation_and_value_transfer(
                artifacts, figures_dir / "fig3_price_deviation_and_value_transfer.png"
            )
        )
    if not artifacts.parallel_makers_top.empty and not artifacts.negative_controls.empty:
        paths.append(
            _fig4_sharded_mm_false_positive_control(
                artifacts, figures_dir / "fig4_sharded_mm_false_positive_control.png"
            )
        )
    return paths


def _fig1_k10_inventory_and_dedup(artifacts: AnalysisArtifacts, out_path: Path) -> Path:
    cid = artifacts.k10_cluster_id or "RING"
    traj = artifacts.k10_trajectory.copy()
    traj["hr"] = pd.to_datetime(traj["hr"])
    dedup_ext = artifacts.dedup_proof[
        artifacts.dedup_proof["scope"] == f"{cid}_external"
    ].iloc[0]
    err_base = float(dedup_ext["dedup_pooled_net_base"])
    extra_rows = int(dedup_ext["extra_dup_rows"])

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1.85, 1.0]}
    )

    ax1.axhline(0.0, color="#333333", linestyle="--", linewidth=1.0, alpha=0.8)
    ax1.plot(
        traj["hr"],
        traj["cum_base_raw"],
        color="#1f77b4",
        linewidth=2.0,
        label="Full tape (hourly path -> closes at 0.000000 base)",
    )
    ax1.plot(
        traj["hr"],
        traj["cum_base_dedup"],
        color="#d62728",
        linewidth=1.8,
        linestyle="-.",
        label=f"Naive dedup ({extra_rows} rows dropped -> closes at {err_base:+.1f} base)",
    )
    ax1.scatter([traj["hr"].iloc[-1]], [traj["cum_base_raw"].iloc[-1]], color="#1f77b4", s=45, zorder=5)
    ax1.scatter([traj["hr"].iloc[-1]], [traj["cum_base_dedup"].iloc[-1]], color="#d62728", s=45, zorder=5)
    ax1.annotate(
        "0.000000",
        xy=(traj["hr"].iloc[-1], 0.0),
        xytext=(-58, -22),
        textcoords="offset points",
        fontsize=9,
        fontweight="bold",
        color="#1f77b4",
        arrowprops={"arrowstyle": "->", "color": "#1f77b4", "lw": 1.0},
    )
    ax1.annotate(
        f"{err_base:+.1f} base\n(broken ledger)",
        xy=(traj["hr"].iloc[-1], err_base),
        xytext=(-165, 22),
        textcoords="offset points",
        fontsize=9,
        fontweight="bold",
        color="#d62728",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#d62728", "alpha": 0.9},
        arrowprops={"arrowstyle": "->", "color": "#d62728", "lw": 1.1},
    )
    y_min = min(float(traj["cum_base_raw"].min()), float(traj["cum_base_dedup"].min()), -100.0)
    y_max = max(float(traj["cum_base_raw"].max()), float(traj["cum_base_dedup"].max()), 100.0)
    pad = max(150.0, 0.15 * (y_max - y_min))
    ax1.set_ylim(y_min - pad, y_max + pad)
    ax1.set_title(f"A. {cid} Hourly Pooled External Base Inventory")
    ax1.set_ylabel("Cumulative Net Base Position (tokens)")
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax1.legend(loc="lower left", frameon=True, fontsize=8.5)

    makers = artifacts.k10_dup_makers.head(6).copy()
    makers["label"] = makers["maker_account_id"].astype(str)
    y = np.arange(len(makers))
    ax2.barh(y, makers["total_rows_in_dup_groups"], color="#4c78a8", alpha=0.85, label="Rows in dup groups")
    ax2.barh(y, makers["extra_rows"], color="#e45756", alpha=0.9, label="Extra rows dropped by dedup")
    ax2.set_yticks(y)
    ax2.set_yticklabels([f"Maker {m}" for m in makers["label"]])
    ax2.invert_yaxis()
    ax2.set_xlabel(f"Trade Rows (100% {cid} Taker Sweeps)")
    ax2.set_title(f"B. Counterparties on {cid} Duplicate-Row Fills")
    ax2.legend(loc="lower right", frameon=True, fontsize=8.5)

    fig.suptitle(
        f"Tape Integrity Proof: Exact-Row Duplicates in {cid} Are External Multi-Fills (0 Internal)",
        fontsize=12.3,
        fontweight="bold",
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def _fig2_individual_vs_pooled_pnl(artifacts: AnalysisArtifacts, out_path: Path) -> Path:
    acc = artifacts.flagged_accounts.copy()
    fc = artifacts.flagged_clusters.copy()
    ring_cid = artifacts.k10_cluster_id or fc.iloc[0]["cluster_id"]
    ring_row = fc[fc["cluster_id"] == ring_cid].iloc[0]
    ring_acc = acc[acc["cluster_id"] == ring_cid].sort_values("gross_mtm_pnl_usd")
    ring_pool_pnl = float(ring_row["pooled_gross_mtm_pnl_usd"])
    ring_ext_bps = float(ring_row["gross_pnl_bps_ext"])
    ring_leg_vol_m = float(ring_row["member_leg_quote_vol_usd"]) / 1e6

    fee_df = artifacts.fee_sensitivity.copy()
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(13.2, 5.0), gridspec_kw={"width_ratios": [1.1, 1.2]}
    )

    labels = [f"Acct {int(a)}" for a in ring_acc["account_id"]] + [f"{ring_cid} POOLED"]
    vals = ring_acc["gross_mtm_pnl_usd"].tolist() + [ring_pool_pnl]
    colors = ["#2ca02c" if v >= 0 else "#d62728" for v in vals[:-1]] + ["#1f77b4"]
    y = np.arange(len(labels))
    bars = ax1.barh(y, vals, color=colors, alpha=0.88)
    ax1.axvline(0.0, color="#333333", linewidth=1.0)
    ax1.set_yticks(y)
    ax1.set_yticklabels(labels)
    ax1.set_xlabel("Pre-Fee Gross MTM PnL (USD)")
    ax1.set_title(f"A. {ring_cid} Individual Dispersion vs Pooled Balance")
    bars[-1].set_edgecolor("#0b2c59")
    bars[-1].set_linewidth(1.5)
    pnl_sign = "+" if ring_pool_pnl >= 0 else "-"
    bps_sign = "+" if ring_ext_bps >= 0 else "-"
    ax1.annotate(
        f"{pnl_sign}${abs(ring_pool_pnl):.2f}\n({bps_sign}{abs(ring_ext_bps):.2f} bps ext)",
        xy=(ring_pool_pnl, y[-1]),
        xytext=(10, -4),
        textcoords="offset points",
        fontsize=8.5,
        fontweight="bold",
        color="#1f77b4",
        parse_math=False,
    )

    short_labels = [
        "Zero-fee\n(0 / 0)",
        "Deep MM\n(-1 / +1.5)",
        "Inst MM\n(-0.5 / +1.5)",
        "High VIP\n(0 / +1.5)",
        "Mid VIP\n(+0.5 / +2)",
        "Std Pro\n(+1 / +3)",
        "Retail\n(+2 / +5)",
    ]
    x = np.arange(len(short_labels))
    w = 0.36
    ax2.axhline(0.0, color="#333333", linewidth=1.0)

    ring_fees = fee_df[fee_df["cluster_id"] == ring_cid]["net_pnl_after_fees_usd"].to_numpy()
    if artifacts.pair_cluster_id and artifacts.pair_cluster_id != ring_cid:
        pair_cid = artifacts.pair_cluster_id
        pair_row = fc[fc["cluster_id"] == pair_cid].iloc[0]
        pair_leg_vol_m = float(pair_row["member_leg_quote_vol_usd"]) / 1e6
        pair_fees = fee_df[fee_df["cluster_id"] == pair_cid]["net_pnl_after_fees_usd"].to_numpy()
        ax2.bar(
            x - w / 2,
            ring_fees,
            width=w,
            color="#1f77b4",
            alpha=0.88,
            label=f"{ring_cid} (${ring_leg_vol_m:.2f}M leg vol)",
        )
        ax2.bar(
            x + w / 2,
            pair_fees,
            width=w,
            color="#ff7f0e",
            alpha=0.88,
            label=f"{pair_cid} (${pair_leg_vol_m:.2f}M leg vol)",
        )
        suptitle_right = f"vs Loss-Bearing Volume ({pair_cid})"
    else:
        ax2.bar(
            x,
            ring_fees,
            width=0.5,
            color="#1f77b4",
            alpha=0.88,
            label=f"{ring_cid} (${ring_leg_vol_m:.2f}M leg vol)",
        )
        suptitle_right = "Across CEX Fee Schedules"

    ax2.set_xticks(x)
    ax2.set_xticklabels(short_labels, fontsize=8.5)
    ax2.set_ylabel("Estimated Net PnL After Fees (USD)")
    ax2.set_title("B. Economic Viability Across CEX Fee Schedules")
    ax2.legend(loc="lower left", frameon=True, fontsize=8.5)

    fig.suptitle(
        f"Economic Anatomy: Break-Even Pooled Recycling ({ring_cid}) {suptitle_right}",
        fontsize=12.3,
        fontweight="bold",
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def _fig3_price_deviation_and_value_transfer(artifacts: AnalysisArtifacts, out_path: Path) -> Path:
    dev = artifacts.price_dev_summary.copy()
    vt_all = artifacts.value_transfer_all.copy()
    hits = int(artifacts.value_transfer_material_hits)

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(13.2, 4.8), gridspec_kw={"width_ratios": [1.0, 1.35]}
    )

    x = np.arange(len(dev))
    w = 0.28
    ax1.bar(x - w, dev["median_abs_dev_bps"], width=w, color="#4c78a8", label="Median |dev| (bps)")
    ax1.bar(x, dev["p90_abs_dev_bps"], width=w, color="#f58518", label="P90 |dev| (bps)")
    ax1.bar(x + w, dev["p99_abs_dev_bps"], width=w, color="#e45756", label="P99 |dev| (bps)")
    for i, r in dev.iterrows():
        ax1.text(i - w, r["median_abs_dev_bps"] + 0.35, f"{r['median_abs_dev_bps']:.2f}", ha="center", fontsize=8)
        ax1.text(i, r["p90_abs_dev_bps"] + 0.35, f"{r['p90_abs_dev_bps']:.1f}", ha="center", fontsize=8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(dev["segment"], fontsize=9)
    max_bar = float(dev["p99_abs_dev_bps"].max()) if not dev.empty else 25.0
    ax1.set_ylim(0, max(27.5, max_bar + 5.0))
    ax1.set_ylabel("Absolute Deviation from Local 61-Trade Median (bps)")
    ax1.set_title("A. Execution Pricing: Flagged Internal Prints Sit Near Market")
    ax1.legend(loc="upper right", frameon=True, fontsize=8.5)

    # Panel B: Plot ALL qualifying pairs (log x-axis) + BOTH materiality boundaries (25 bps & $500 curve)
    if not vt_all.empty:
        vols_m = vt_all["pair_quote_vol"].to_numpy(dtype=np.float64) / 1e6
        bps_arr = vt_all["abs_edge_bps"].to_numpy(dtype=np.float64)
        usd_arr = vt_all["abs_net_edge_usd"].to_numpy(dtype=np.float64)

        ax2.scatter(
            vols_m,
            bps_arr,
            s=np.clip(usd_arr / 10.0, 12, 160),
            color="#4c78a8",
            alpha=0.45,
            edgecolors="#1d3557",
            linewidths=0.4,
            label=f"All {len(vt_all):,} qualifying pairs (>=$20k, >=5 trades)",
        )
        # Shade materiality zone: >=25 bps AND >=$500 edge (bps >= 5.0 / vol_m)
        x_grid = np.geomspace(max(0.018, float(vols_m.min()) * 0.9), max(3.5, float(vols_m.max()) * 1.15), 250)
        y_500 = 5.0 / x_grid  # $500 / (vol_m * 1e6) * 10000 = 5.0 / vol_m
        y_floor = np.maximum(25.0, y_500)
        ax2.axhline(25.0, color="#d62728", linestyle="--", linewidth=1.1, label="Rate screen: 25 bps")
        ax2.plot(
            x_grid,
            np.minimum(y_500, 36.0),
            color="#9467bd",
            linestyle=":",
            linewidth=1.4,
            label="USD 500 net-edge curve (bps = 5 / vol M)",
        )
        ax2.fill_between(
            x_grid,
            np.minimum(y_floor, 34.0),
            34.0,
            where=(y_floor < 34.0),
            color="#d62728",
            alpha=0.10,
            label=f"Materiality zone: >=25 bps & >=$500 ({hits} hits)",
        )

        top_rate = vt_all.iloc[0]
        ax2.annotate(
            f"Max rate: {top_rate['abs_edge_bps']:.2f} bps\n(${top_rate['abs_net_edge_usd']:.0f} on ${top_rate['pair_quote_vol']/1e3:.0f}k)",
            xy=(top_rate["pair_quote_vol"] / 1e6, top_rate["abs_edge_bps"]),
            xytext=(18, -28),
            textcoords="offset points",
            fontsize=8.2,
            parse_math=False,
            bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "edgecolor": "#666666", "alpha": 0.92},
            arrowprops={"arrowstyle": "->", "color": "#333333", "lw": 0.9},
        )
        top_usd = vt_all.sort_values("abs_net_edge_usd", ascending=False).iloc[0]
        if int(top_usd["acct_a"]) != int(top_rate["acct_a"]) or int(top_usd["acct_b"]) != int(top_rate["acct_b"]):
            ax2.annotate(
                f"Max USD: ${top_usd['abs_net_edge_usd']:,.0f}\n({top_usd['abs_edge_bps']:.2f} bps on ${top_usd['pair_quote_vol']/1e6:.2f}M)",
                xy=(top_usd["pair_quote_vol"] / 1e6, top_usd["abs_edge_bps"]),
                xytext=(-135, 36),
                textcoords="offset points",
                fontsize=8.2,
                parse_math=False,
                bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "edgecolor": "#666666", "alpha": 0.92},
                arrowprops={"arrowstyle": "->", "color": "#333333", "lw": 0.9},
            )
        ax2.set_xscale("log")
        ax2.set_xlim(float(x_grid[0]), float(x_grid[-1]))
        ax2.set_ylim(0, 34)

    ax2.set_xlabel("Bilateral Pair Volume (USD Millions, log scale)")
    ax2.set_ylabel("Net Off-Market Edge Rate (bps of pair volume)")
    ax2.set_title("B. Bilateral Value-Transfer Scan (All Qualifying Pairs)")
    ax2.legend(loc="upper right", frameon=True, fontsize=7.8)

    fig.suptitle(
        "Price-Integrity Audit: At-Market Flagged Executions and Negative Result for Value Transfer",
        fontsize=12.1,
        fontweight="bold",
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def _fig4_sharded_mm_false_positive_control(artifacts: AnalysisArtifacts, out_path: Path) -> Path:
    top_par = artifacts.parallel_makers_top.head(14).copy()
    mm8_set = set(artifacts.mm8_accounts)

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(13.2, 4.9), gridspec_kw={"width_ratios": [1.2, 1.0]}
    )

    colors = ["#2a9d8f" if int(a) in mm8_set else "#adb5bd" for a in top_par["account_id"]]
    x = np.arange(len(top_par))
    ax1.bar(x, top_par["parallel_maker_fills"], color=colors, alpha=0.9)
    ax1.axhline(500, color="#d62728", linestyle="--", linewidth=1.1, label="Parallel-maker screen (500 fills)")
    ax1.set_xticks(x)
    ax1.set_xticklabels([str(int(a)) for a in top_par["account_id"]], rotation=45, ha="right", fontsize=8.5)
    ax1.set_ylabel("Identical-ms/Price/Size Parallel Maker Fills")
    ax1.set_title(f"A. Sharp Cliff Identifying the {len(mm8_set)}-Account Sharded MM")
    ax1.legend(loc="upper right", frameon=True, fontsize=8.5)

    fc = artifacts.flagged_clusters
    nc = artifacts.negative_controls
    groups: list[str] = []
    int_share: list[float] = []
    maker_share: list[float] = []

    for _, r in fc.iterrows():
        groups.append(f"{r['cluster_id']}\n(Review Flag)")
        int_share.append(float(r["internal_leg_share_pct"]))
        maker_share.append(round(100.0 - float(r["total_taker_share_pct"]), 2))

    mm_rows = nc[nc["control_id"].str.contains("SHARDED_LIQUIDITY_PROVIDER")]
    if not mm_rows.empty:
        r = mm_rows.iloc[0]
        groups.append(f"MM{int(r['n_accounts'])} Sharded\n(Control)")
        int_share.append(float(r["internal_leg_share_pct"]))
        maker_share.append(float(r["maker_share_pct"]))

    solo_rows = nc[nc["control_id"].str.startswith("SOLO_MM_")]
    if not solo_rows.empty:
        r = solo_rows.iloc[0]
        acct_label = str(r["account_ids"])
        groups.append(f"Solo MM {acct_label}\n(Control)")
        int_share.append(float(r["internal_leg_share_pct"]))
        maker_share.append(float(r["maker_share_pct"]))

    x2 = np.arange(len(groups))
    w = 0.35
    ax2.bar(x2 - w / 2, int_share, width=w, color="#e45756", alpha=0.9, label="Internal Leg Volume Share (%)")
    ax2.bar(x2 + w / 2, maker_share, width=w, color="#2a9d8f", alpha=0.9, label="Passive Maker Share (%)")
    for i in range(len(groups)):
        int_lbl = f"{int_share[i]:.2f}%" if 0 < int_share[i] < 1.0 else f"{int_share[i]:.1f}%"
        mk_lbl = f"{maker_share[i]:.2f}%" if 99.0 < maker_share[i] < 100.0 else f"{maker_share[i]:.1f}%"
        ax2.text(i - w / 2, int_share[i] + 1.5, int_lbl, ha="center", fontsize=8.3, fontweight="bold")
        ax2.text(i + w / 2, maker_share[i] + 1.5, mk_lbl, ha="center", fontsize=8.3)
    ax2.set_ylim(0, 115)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(groups, fontsize=8.8)
    ax2.set_ylabel("Share of Member Leg Volume (%)")
    ax2.set_title("B. Tier 1 Review Flags vs Cleared Liquidity Providers")
    ax2.legend(loc="upper center", frameon=True, fontsize=8.5)

    fig.suptitle(
        "False-Positive Control: Why Parallel-Print Detectors Flag Sharded Market Makers",
        fontsize=12.2,
        fontweight="bold",
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path
