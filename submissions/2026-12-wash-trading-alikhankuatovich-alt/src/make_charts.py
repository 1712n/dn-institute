"""Generate publication-quality figures directly from raw trades and findings CSVs."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "xms-challenge-data.csv"
FINDINGS_DIR = BASE_DIR / "findings"
FIGURES_DIR = BASE_DIR / "figures"

# Consistent colorblind-friendly palette
C_K10 = "#C0392B"      # crimson
C_P58 = "#E67E22"      # amber-orange
C_5487 = "#8E44AD"     # purple
C_F8 = "#16A085"       # teal
C_C14 = "#2980B9"      # steel blue
C_CTRL = "#5D6D7E"     # slate gray
C_MKT = "#95A5A6"      # light gray

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": "#CCCCCC",
    "axes.grid": True,
    "grid.color": "#EAEAEA",
    "grid.linewidth": 0.7,
    "font.size": 9.5,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "legend.frameon": True,
    "legend.facecolor": "white",
    "legend.edgecolor": "#DDDDDD",
})


def load_inputs():
    df = pd.read_csv(DATA_PATH)
    df["ts"] = pd.to_datetime(df["time_exchange"])
    df["ts_ns"] = df["ts"].astype("int64")
    df["ts_s"] = df["ts_ns"] / 1e9
    df["quote_amount"] = df["price"] * df["base_amount"]
    df["hour"] = df["ts"].dt.floor("h")
    df["date"] = df["ts"].dt.strftime("%Y-%m-%d")
    df["u"] = np.minimum(df["user_taker_id"], df["user_maker_id"])
    df["v"] = np.maximum(df["user_taker_id"], df["user_maker_id"])

    cases = pd.read_csv(FINDINGS_DIR / "cases_summary.csv")
    accs = pd.read_csv(FINDINGS_DIR / "flagged_accounts.csv")
    pairs = pd.read_csv(FINDINGS_DIR / "flagged_pairs.csv")
    ev = pd.read_csv(FINDINGS_DIR / "flagged_trades_evidence.csv")
    ev["ts"] = pd.to_datetime(ev["time_exchange"])
    ev["hour"] = ev["ts"].dt.floor("h")
    return df, cases, accs, pairs, ev


def parse_case_members(cases: pd.DataFrame) -> dict[str, list[int]]:
    out = {}
    for row in cases.itertuples(index=False):
        out[row.case_id] = [int(x) for x in str(row.account_ids).split(";") if x]
    return out


def fig1_market_overview(df: pd.DataFrame, ev: pd.DataFrame, members: dict[str, list[int]]) -> None:
    hr = df.groupby("hour").agg(
        base_vol=("base_amount", "sum"),
        quote_vol=("quote_amount", "sum"),
    )
    hr["vwap"] = hr["quote_vol"] / hr["base_vol"]

    k10_hr = ev[ev["case_id"] == "CASE_1_K10_RING"].groupby("hour")["base_amount"].sum().reindex(hr.index, fill_value=0.0)
    p58_hr = ev[ev["case_id"] == "CASE_2_PAIR_58_8240"].groupby("hour")["base_amount"].sum().reindex(hr.index, fill_value=0.0)
    f8_set = set(members["CASE_4_MM_SUBACCOUNT_FLEET"])
    f8_intra = df[df["user_taker_id"].isin(f8_set) & df["user_maker_id"].isin(f8_set)]
    f8_hr = f8_intra.groupby("hour")["base_amount"].sum().reindex(hr.index, fill_value=0.0)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.5, 6.4), sharex=True, gridspec_kw={"height_ratios": [1.15, 1.0]})

    # Top: market volume bars + VWAP line
    ax1.bar(hr.index, hr["base_vol"] / 1e3, width=0.036, color="#D5DBDB", label="Hourly Market Volume (k base)")
    ax1.set_ylabel("Market Volume (k base)", color="#555555")
    ax1_r = ax1.twinx()
    ax1_r.grid(False)
    ax1_r.plot(hr.index, hr["vwap"], color="#1F4E78", linewidth=1.8, label="Hourly VWAP Price")
    ax1_r.set_ylabel("Price (quote units)", color="#1F4E78")
    ax1.set_title("Market Regime and Hourly Activity of Flagged Cases (Sep 21 - Sep 27, 2026)")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax1_r.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", fontsize=8.5)

    # Bottom: flagged hourly base volume
    ax2.bar(hr.index, k10_hr, width=0.036, color=C_K10, alpha=0.88, label="Case 1: K10 Ring Internal Volume (268.4k base)")
    ax2.bar(hr.index, p58_hr, width=0.036, bottom=k10_hr, color=C_P58, alpha=0.95, label="Case 2: Pair (58, 8240) Direct Volume (8.5k base, Sep 24-25)")
    ax2.bar(hr.index, f8_hr, width=0.036, bottom=k10_hr + p58_hr, color=C_F8, alpha=0.85, label="Case 4: Fleet-8 Incidental Cross-Fills (8.5k base, post-Sep 25)")

    # Annotate key timestamps cleanly outside legend box
    t_5487 = pd.Timestamp("2026-09-22 22:30:00")
    t_f8 = pd.Timestamp("2026-09-25 09:18:00")
    ymax = ax2.get_ylim()[1]
    ax2.axvline(t_5487, color=C_5487, linestyle="--", linewidth=1.1, alpha=0.8)
    ax2.text(t_5487 + pd.Timedelta(hours=1.5), ymax * 0.88, "Acct 5487\n1.0-clip burst", color=C_5487, fontsize=8, va="top", ha="left")
    ax2.axvline(t_f8, color=C_F8, linestyle="--", linewidth=1.1, alpha=0.8)
    ax2.text(t_f8 - pd.Timedelta(hours=1.5), ymax * 0.72, "Fleet-8 taker\nswitch (09:18)", color=C_F8, fontsize=8, va="top", ha="right")

    ax2.set_ylabel("Flagged Intra Volume (base)")
    ax2.set_xlabel("UTC Date")
    ax2.xaxis.set_major_locator(mdates.DayLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax2.legend(loc="upper right", fontsize=8.3)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "fig1_market_overview_and_anomalies.png", dpi=200)
    plt.close(fig)


def fig2_null_model_and_multiscale(pairs: pd.DataFrame, cases: pd.DataFrame) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.2), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Left: Observed vs Expected trades from STP-enforced 15m x taker_side permutation null
    p58_row = pairs[pairs["pair_group"] == "CASE_2_PAIR_58_8240"].iloc[0]
    styles = [
        ("CONTROL_HIGH_VOL_PAIR", C_CTRL, "o", 55, "High-Volume Control Pairs (n=10)"),
        ("CASE_4_MM_SUBACCOUNT_FLEET", C_F8, "s", 36, "Case 4: Fleet-8 Internal Pairs (n=28)"),
        ("CASE_5_SYNC_CLIP_FLEET", C_C14, "^", 44, "Case 5: C14 Sync Fleet Top Pairs (n=20)"),
        ("CASE_1_K10_RING", C_K10, "D", 44, "Case 1: K10 Ring Clique (45/45 edges)"),
        ("CASE_2_PAIR_58_8240", C_P58, "*", 190, f"Case 2: Pair (58, 8240) ({p58_row['lift_15m']:.0f}x lift)"),
    ]
    for grp, col, mk, sz, lbl in styles:
        sub = pairs[pairs["pair_group"] == grp]
        ax1.scatter(
            np.maximum(sub["exp_trades_15m"], 0.15),
            sub["trades"],
            c=col,
            marker=mk,
            s=sz,
            alpha=0.86,
            edgecolors="white",
            linewidths=0.5,
            label=lbl,
            zorder=4 if "CASE_1" in grp or "CASE_2" in grp else 3,
        )

    x_line = np.logspace(-0.8, 3.9, 200)
    ax1.plot(x_line, x_line, color="#7F8C8D", linestyle="-", linewidth=1.1, label="1x (Null expectation)")
    ax1.plot(x_line, 10 * x_line, color="#BDC3C7", linestyle="--", linewidth=1.0, label="10x lift")
    ax1.plot(x_line, 50 * x_line, color="#D5DBDB", linestyle=":", linewidth=1.0, label="50x lift")

    # Annotate top outlier pair
    p58 = pairs[pairs["pair_group"] == "CASE_2_PAIR_58_8240"].iloc[0]
    ax1.annotate(
        f"(58, 8240)\n474 vs {p58['exp_trades_15m']:.2f}",
        xy=(p58["exp_trades_15m"], p58["trades"]),
        xytext=(p58["exp_trades_15m"] * 3.8, p58["trades"] * 1.15),
        arrowprops={"arrowstyle": "->", "color": C_P58, "lw": 1.1},
        fontsize=8.5,
        color=C_P58,
        fontweight="bold",
    )

    ax1.set_xscale("log")
    ax1.set_yscale("log")
    ax1.set_xlim(0.2, 10000)
    ax1.set_ylim(3, 8000)
    ax1.set_xlabel("Expected Trades under STP-Enforced 15m x Side Null (log)")
    ax1.set_ylabel("Observed Pair Trades (log)")
    ax1.set_title("A. Bilateral Pair Screening: Observed vs. Null Expectation")
    ax1.legend(loc="lower right", fontsize=7.6)

    # Right: Multi-scale stratum lift decay (15m -> 1m -> 10s -> 1s)
    scales = ["null_lift_15m", "null_lift_1m", "null_lift_10s", "null_lift_1s"]
    x_labels = ["15 min", "1 min", "10 sec", "1 sec"]
    x = np.arange(len(scales))
    plot_cases = [
        ("CASE_2_PAIR_58_8240", "Case 2: Pair (58, 8240)", C_P58, "*"),
        ("CASE_1_K10_RING", "Case 1: K10 Ring (10 accts)", C_K10, "D"),
        ("CASE_5_SYNC_CLIP_FLEET", "Case 5: C14 Sync Fleet (14 accts)", C_C14, "^"),
        ("CASE_4_MM_SUBACCOUNT_FLEET", "Case 4: Fleet-8 MM (8 accts)", C_F8, "s"),
    ]
    label_offsets = {
        "CASE_2_PAIR_58_8240": [(1.22, "bottom", 0.0), (1.28, "bottom", 0.0), (0.70, "top", 0.0), (1.20, "bottom", 0.0)],
        "CASE_1_K10_RING": [(1.22, "bottom", 0.0), (0.72, "top", 0.0), (1.22, "bottom", 0.0), (1.22, "bottom", 0.0)],
        "CASE_5_SYNC_CLIP_FLEET": [(1.20, "bottom", 0.0), (1.20, "bottom", 0.0), (1.20, "bottom", 0.0), (1.03, "bottom", -0.22)],
        "CASE_4_MM_SUBACCOUNT_FLEET": [(0.74, "top", 0.0), (0.74, "top", 0.0), (0.74, "top", 0.0), (0.72, "top", 0.0)],
    }
    for cid, lbl, col, mk in plot_cases:
        row = cases[cases["case_id"] == cid].iloc[0]
        vals = [float(row[s]) for s in scales]
        ax2.plot(x, vals, marker=mk, markersize=7.5, linewidth=2.0, color=col, label=lbl)
        for xi, yi, (mult, va, dx) in zip(x, vals, label_offsets[cid]):
            ax2.text(xi + dx, yi * mult, f"{yi:.2f}x", ha="center", va=va, fontsize=7.8, color=col, fontweight="bold")

    ax2.axhline(1.0, color="#555555", linestyle="--", linewidth=1.1, label="Random matching baseline (1.0x)")
    ax2.set_yscale("log")
    ax2.set_ylim(0.12, 320)
    ax2.set_xticks(x)
    ax2.set_xticklabels(x_labels)
    ax2.set_xlabel("Time-Stratum Width (Preserving Taker Side & STP)")
    ax2.set_ylabel("Intra-Group Observed / Expected Lift (log)")
    ax2.set_title("B. Multi-Scale Null Test: Separating Affinity from Co-Timing")
    ax2.legend(loc="upper right", fontsize=7.8)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "fig2_pair_null_model_and_multiscale.png", dpi=200)
    plt.close(fig)


def fig3_k10_clique_and_inventory(pairs: pd.DataFrame, accs: pd.DataFrame, members: dict[str, list[int]]) -> None:
    k10_ids = sorted(members["CASE_1_K10_RING"])
    k10_pairs = pairs[pairs["pair_group"] == "CASE_1_K10_RING"]
    idx_map = {aid: i for i, aid in enumerate(k10_ids)}
    mat = np.zeros((len(k10_ids), len(k10_ids)), dtype=int)
    for r in k10_pairs.itertuples(index=False):
        i, j = idx_map[int(r.u)], idx_map[int(r.v)]
        mat[i, j] = int(r.trades)
        mat[j, i] = int(r.trades)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.2), gridspec_kw={"width_ratios": [1.08, 1.0]})

    # Left: 10x10 complete clique trade count heatmap
    im = ax1.imshow(mat, cmap="YlOrRd", aspect="equal")
    ax1.grid(False)
    ax1.set_xticks(range(len(k10_ids)))
    ax1.set_yticks(range(len(k10_ids)))
    ax1.set_xticklabels([str(x) for x in k10_ids], rotation=45, ha="right", fontsize=8.5)
    ax1.set_yticklabels([str(x) for x in k10_ids], fontsize=8.5)
    for i in range(len(k10_ids)):
        for j in range(len(k10_ids)):
            if i == j:
                ax1.text(j, i, "-", ha="center", va="center", color="#999999", fontsize=8)
            else:
                val = mat[i, j]
                txt_col = "white" if val >= 65 else "#222222"
                ax1.text(j, i, str(val), ha="center", va="center", color=txt_col, fontsize=7.8, fontweight="bold")
    cbar = fig.colorbar(im, ax=ax1, fraction=0.046, pad=0.04)
    cbar.set_label("Direct Pair Trades (Total = 1,623)", fontsize=8.5)
    ax1.set_title("A. Case 1 (K10 Ring): Complete 45/45 Edge Matrix")

    # Right: Individual vs Pooled Net Inventory
    sub_acc = accs[accs["role_group"] == "CASE_1_K10_RING"].sort_values("net_base")
    labels = [f"Acct {int(x)}" for x in sub_acc["account"]] + ["POOLED SUM\n(All 10 Accts)"]
    vals = list(sub_acc["net_base"].to_numpy()) + [float(sub_acc["net_base"].sum())]
    colors = [C_K10 if v < 0 else "#2471A3" for v in vals[:-1]] + ["#1E8449"]
    y = np.arange(len(labels))

    bars = ax2.barh(y, vals, color=colors, height=0.68, alpha=0.9)
    ax2.axvline(0.0, color="#333333", linewidth=1.0)
    ax2.set_yticks(y)
    ax2.set_yticklabels(labels, fontsize=8.5)
    ax2.set_xlabel("Week-End Net Base Position (units)")
    ax2.set_title("B. Individual Dispersion vs. Exact Zero Pooled Inventory")
    ax2.set_xlim(-7600, 7600)

    for yi, v in zip(y, vals):
        if yi == len(vals) - 1:
            ax2.text(250, yi, "0.00 base (100.00% flat)", va="center", ha="left", fontsize=8.5, fontweight="bold", color="#1E8449")
        else:
            ha = "left" if v >= 0 else "right"
            dx = 160 if v >= 0 else -160
            ax2.text(v + dx, yi, f"{v:+,.0f}", va="center", ha=ha, fontsize=8.0, color="#333333")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "fig3_k10_clique_and_pooled_inventory.png", dpi=200)
    plt.close(fig)


def fig4_pingpong_microstructure(df: pd.DataFrame, ev: pd.DataFrame, members: dict[str, list[int]]) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.9))

    # Left: Pair (58, 8240) sequential round-trip latency histogram
    p58 = ev[ev["case_id"] == "CASE_2_PAIR_58_8240"].sort_values("ts").copy()
    ts58 = p58["ts"].astype("int64").to_numpy() / 1e9
    n_seq = len(ts58) // 2
    seq_dt = ts58[1:2 * n_seq:2] - ts58[0:2 * n_seq:2]

    bins = np.arange(260, 660, 10)
    ax1.hist(np.clip(seq_dt, 260, 655), bins=bins, color=C_P58, edgecolor="white", alpha=0.9)
    ax1.axvline(300.0, color="#222222", linestyle="--", linewidth=1.2, label="300s (5-min clock)")
    ax1.axvline(600.0, color="#7F8C8D", linestyle=":", linewidth=1.2, label="600s (1 skipped slot)")
    ax1.set_xlabel("Sequential Round-Trip Latency dt (seconds, clipped at 655s)")
    ax1.set_ylabel("Matched Opposing Round-Trip Cycles")
    ax1.set_title("A. Case 2 Pair (58, 8240): 237/237 Exact 5-Min Ping-Pong")
    ax1.text(
        0.97, 0.72,
        f"237 / 237 cycles exact size\nMedian dt = {np.median(seq_dt):.2f}s\nIQR = {np.percentile(seq_dt,25):.1f}s - {np.percentile(seq_dt,75):.1f}s\nNet intra base = 0.00",
        transform=ax1.transAxes, ha="right", va="top", fontsize=8.3,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": "#FEF9E7", "edgecolor": C_P58},
    )
    ax1.legend(loc="upper right", fontsize=8.0)

    # Right: Account 5487 sub-second 1.0-unit round-trip latency distribution
    aid = members["CASE_3_MICRO_CHURN"][0]
    s5487 = ev[ev["case_id"] == "CASE_3_MICRO_CHURN"].sort_values("ts").copy()
    ts5 = s5487["ts"].astype("int64").to_numpy() / 1e9
    side5 = s5487["taker_side"].to_numpy()
    flip5 = side5[1:] != side5[:-1]
    dt5 = ts5[1:] - ts5[:-1]
    rt_dt5 = dt5[flip5 & (dt5 <= 10.0)]

    bins2 = np.arange(0.0, 3.2, 0.1)
    ax2.hist(rt_dt5[rt_dt5 <= 3.1], bins=bins2, color=C_5487, edgecolor="white", alpha=0.88)
    ax2.axvline(np.median(rt_dt5), color="#222222", linestyle="--", linewidth=1.2, label=f"Median = {np.median(rt_dt5):.2f}s")
    ax2.set_xlabel("Opposing 1.0-Unit Taker Reversal Latency dt (seconds)")
    ax2.set_ylabel("Consecutive Opposing Reversals")
    ax2.set_title(f"B. Case 3 Account {aid}: Sub-Second 1.0-Clip Micro-Churn")
    ax2.text(
        0.97, 0.72,
        f"611 exact 1.0-unit fills\n(305 BUY / 306 SELL)\n{len(rt_dt5)} flips <= 10s\nMedian dt = {np.median(rt_dt5):.2f}s\nGross PnL on 1.0 clips = -$1.41",
        transform=ax2.transAxes, ha="right", va="top", fontsize=8.3,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": "#F5EEF8", "edgecolor": C_5487},
    )
    ax2.legend(loc="upper right", fontsize=8.0)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "fig4_pingpong_microstructure.png", dpi=200)
    plt.close(fig)


def fig5_controls_and_fleet8(df: pd.DataFrame, accs: pd.DataFrame, members: dict[str, list[int]]) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.0), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Left: Behavioral separation scatter (Counterparty HHI vs Intra/Top1 Share, colored by group)
    # Use log-scale Effective Counterparties (x) vs Intra-Group or Top-1 Concentration (y)
    # Even cleaner: x = Effective Counterparties (log), y = Flatness, bubble size = log(gross_base)
    # Wait: x = Top-1 or Intra-Group Volume Share (%) vs y = Inventory Flatness (%)
    plot_groups = [
        ("CASE_1_K10_RING", C_K10, "D", 65, "Case 1: K10 Ring (intra share)"),
        ("CASE_2_PAIR_58_8240", C_P58, "*", 160, "Case 2: Pair (58, 8240) (intra share)"),
        ("CASE_3_MICRO_CHURN", C_5487, "P", 95, "Case 3: Acct 5487 (micro-churn)"),
        ("CASE_4_MM_SUBACCOUNT_FLEET", C_F8, "s", 55, "Case 4: Fleet-8 MM (8 sub-accts)"),
        ("CASE_5_SYNC_CLIP_FLEET", C_C14, "^", 55, "Case 5: C14 Sync Clip Fleet"),
        ("CONTROL_LEGIT_MM", C_CTRL, "o", 70, "Control: Top Legitimate MMs"),
        ("CONTROL_ACTIVE_TAKER", "#34495E", "v", 70, "Control: Active Taker (7244)"),
        ("CONTROL_BLOCK_WALL", "#7F8C8D", "X", 85, "Control: Block Liquidity Wall (7572)"),
        ("CONTROL_30S_TWAP", "#95A5A6", "d", 65, "Control: 30s Directional TWAPs"),
    ]
    for grp, col, mk, sz, lbl in plot_groups:
        sub = accs[accs["role_group"] == grp]
        if len(sub) == 0:
            continue
        # For cluster cases use intra_or_pattern_share, for controls use top1_cpty_share
        if grp in ("CASE_1_K10_RING", "CASE_2_PAIR_58_8240", "CASE_4_MM_SUBACCOUNT_FLEET", "CASE_5_SYNC_CLIP_FLEET"):
            y_val = sub["intra_or_pattern_share"] * 100.0
        else:
            y_val = sub["top1_cpty_share"] * 100.0
        x_val = sub["eff_n_cpty"]
        ax1.scatter(x_val, y_val, c=col, marker=mk, s=sz, alpha=0.88, edgecolors="white", linewidths=0.5, label=lbl, zorder=4)

    # Annotate key controls with zero overlap
    ann_specs = [
        (6233, "6233 (#1 MM)", (200, 18.0)),
        (10416, "10416 (MM)", (200, 30.0)),
        (7572, "7572 (2-hr block)", (4.8, 63.0)),
        (1357, "1357 (30s TWAP)", (32.0, 25.0)),
    ]
    for aid, txt, (tx, ty) in ann_specs:
        r = accs[accs["account"] == aid]
        if len(r) == 1:
            rx = float(r["eff_n_cpty"].iloc[0])
            ry = float(r["top1_cpty_share"].iloc[0]) * 100.0
            ax1.annotate(
                txt, xy=(rx, ry), xytext=(tx, ty),
                arrowprops={"arrowstyle": "->", "color": "#7F8C8D", "lw": 0.8},
                fontsize=7.6, color="#333333",
            )
    ax1.annotate(
        "Fleet-8 (8 MM sub-accts,\n0.52% intra share)",
        xy=(610, 0.52), xytext=(160, 41.0),
        arrowprops={"arrowstyle": "->", "color": C_F8, "lw": 0.9},
        fontsize=7.6, color=C_F8, fontweight="bold",
    )

    ax1.set_xscale("log")
    ax1.set_xlim(1.5, 900)
    ax1.set_ylim(-3, 84)
    ax1.set_xlabel("Effective Number of Counterparties exp(H) (log)")
    ax1.set_ylabel("Intra-Cluster Share (Cases) / Top-1 Partner Share (Controls) %")
    ax1.set_title("A. Behavioral Separation: Flagged Cases vs. Benign Controls")
    ax1.legend(loc="upper right", fontsize=7.1, ncol=1)

    # Right: Fleet-8 daily regime switch (Maker vs Taker vs Intra crosses)
    f8_set = set(members["CASE_4_MM_SUBACCOUNT_FLEET"])
    f8 = df[df["user_taker_id"].isin(f8_set) | df["user_maker_id"].isin(f8_set)].copy()
    f8["is_intra"] = f8["user_taker_id"].isin(f8_set) & f8["user_maker_id"].isin(f8_set)
    f8["is_ext_taker"] = f8["user_taker_id"].isin(f8_set) & (~f8["is_intra"])
    f8["is_ext_maker"] = f8["user_maker_id"].isin(f8_set) & (~f8["is_intra"])
    daily_f8 = f8.groupby("date").agg(
        ext_maker=("is_ext_maker", "sum"),
        ext_taker=("is_ext_taker", "sum"),
        intra=("is_intra", "sum"),
    )
    xd = np.arange(len(daily_f8))
    w = 0.28
    ax2.bar(xd - w, daily_f8["ext_maker"] / 1e3, width=w, color="#A3E4D7", edgecolor="#16A085", label="External Passive Maker (k trades)")
    ax2.bar(xd, daily_f8["ext_taker"] / 1e3, width=w, color=C_F8, label="External Aggressive Taker (k trades)")
    ax2_r = ax2.twinx()
    ax2_r.grid(False)
    ax2_r.plot(xd, daily_f8["intra"], color=C_K10, marker="o", linewidth=2.0, markersize=6.5, label="Internal Cross-Fills (exact count)")
    for xi, yi in zip(xd, daily_f8["intra"]):
        ax2_r.text(xi, yi + 8, str(int(yi)), ha="center", va="bottom", fontsize=8.2, color=C_K10, fontweight="bold")

    ax2.set_xticks(xd)
    ax2.set_xticklabels([d[5:] for d in daily_f8.index], fontsize=8.5)
    ax2.set_xlabel("Date (2026)")
    ax2.set_ylabel("External Trades (thousands)", color="#117864")
    ax2_r.set_ylabel("Internal Sub-Account Cross-Fills (count)", color=C_K10)
    ax2_r.set_ylim(-15, 250)
    ax2.set_title("B. Case 4 (Fleet-8 MM): Sep 25 Taker Switch & STP Gap")

    l1, lb1 = ax2.get_legend_handles_labels()
    l2, lb2 = ax2_r.get_legend_handles_labels()
    ax2.legend(l1 + l2, lb1 + lb2, loc="upper right", fontsize=7.6)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "fig5_controls_and_fleet8.png", dpi=200)
    plt.close(fig)


def main() -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    df, cases, accs, pairs, ev = load_inputs()
    members = parse_case_members(cases)
    fig1_market_overview(df, ev, members)
    fig2_null_model_and_multiscale(pairs, cases)
    fig3_k10_clique_and_inventory(pairs, accs, members)
    fig4_pingpong_microstructure(df, ev, members)
    fig5_controls_and_fleet8(df, accs, members)
    print(f"Generated 5 figures in {FIGURES_DIR}")


if __name__ == "__main__":
    main()
