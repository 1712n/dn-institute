"""Draw figures from the frames exported to findings/."""

import matplotlib
matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter
import numpy as np
import pandas as pd


INK = "#13283a"
MUTED = "#52677a"
GRID = "#dee7ee"
PALE = "#edf3f7"
BLUE = "#23649d"
TEAL = "#137b72"
GOLD = "#bf7138"
RED = "#a84550"
GRAY = "#7f929f"

STYLE = {
    "font.family": "DejaVu Sans", "font.size": 10,
    "text.color": INK, "axes.labelcolor": MUTED, "axes.edgecolor": GRID,
    "axes.titlecolor": INK, "xtick.color": MUTED, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "axes.titleweight": "bold",
    "axes.titlepad": 10, "legend.labelcolor": MUTED,
}


def save(fig, output, name):
    fig.savefig(output / name, dpi=180, facecolor="white", metadata={"Software": "Matplotlib"})
    plt.close(fig)


def guide(ax, axis="x"):
    ax.grid(axis=axis, color=GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=5)


def heading(fig, title):
    fig.suptitle(title, x=0.02, ha="left", fontsize=18, fontweight="bold")


def draw_controls(output, cases, peers, limits):
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.1), sharey=True, layout="constrained")
    heading(fig, "Rapid turnover needs counterparty context")
    ids = [2199, 367, 679]
    ypos = np.arange(len(ids))[::-1]
    for y, account in zip(ypos, ids):
        cohort = peers.loc[peers.case_account.eq(account), "offset_share_60s"].sort_values()
        row = cases.loc[cases.kind.eq("account") & cases.case.eq(str(account))].iloc[0]
        share = row.offset_share_60s
        axes[0].scatter(cohort, y + np.linspace(-0.12, 0.12, len(cohort)),
                        color=GRAY, alpha=0.67, s=20, edgecolors="none")
        axes[0].scatter(share, y, marker="D", color=BLUE, edgecolors="white", s=83, zorder=4)
        axes[0].annotate(f"{share:.1%}", (share, y), xytext=(-7 if share > .9 else 7, 11),
                         textcoords="offset points", ha="right" if share > .9 else "left",
                         color=BLUE, fontweight="bold")
    axes[0].scatter([], [], color=GRAY, s=20, label="Matched active accounts")
    axes[0].scatter([], [], marker="D", color=BLUE, s=48, label="Case account")
    axes[0].set_title("Share of quote turnover offset within 60 s", loc="left")
    axes[0].legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=False,
                   handletextpad=0.3, columnspacing=1.2, fontsize=8)

    limits = limits.set_index("account").loc[ids]
    bilateral = limits.bilateral_base_share.to_numpy()
    unrestricted = limits.unrestricted_base_share.to_numpy()
    layers = [
        (bilateral, np.zeros(len(ids)), BLUE, "Possible within one counterparty", "white"),
        (unrestricted - bilateral, bilateral, GOLD, "Additional across IDs", "white"),
        (1 - unrestricted, unrestricted, PALE, "Unmatched", MUTED),
    ]
    for values, left, color, label, text_color in layers:
        axes[1].barh(ypos, values, left=left, color=color, height=0.43, label=label)
        for y, offset, value in zip(ypos, left, values):
            if value >= 0.12:
                axes[1].text(offset + value / 2, y, f"{value:.1%}", ha="center", va="center",
                             color=text_color, fontweight="bold", fontsize=8)
    axes[1].set_title("Share of base quantity eligible for offsets", loc="left")
    axes[1].legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=False,
                   handlelength=1.1, columnspacing=1.1, fontsize=8)
    axes[0].set_yticks(ypos, [str(i) for i in ids], fontweight="bold")
    for ax in axes:
        ax.set(xlim=(-0.02, 1.025), ylim=(-0.47, 2.57), xticks=np.linspace(0, 1, 6))
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        guide(ax)
    save(fig, output, "rapid_offsets.png")


def draw_context(output, sweeps, reference):
    fig, axes = plt.subplots(2, 1, figsize=(10.6, 5.7), height_ratios=[3.1, 1.2],
                             sharex=True, layout="constrained")
    heading(fig, "2199 reversed as the surrounding market fell")
    buy = sweeps.loc[sweeps.side.eq("BUY")].iloc[0]
    sell = sweeps.loc[sweeps.side.eq("SELL")].iloc[0]
    elapsed = (buy.time_exchange - sell.time_exchange).total_seconds()
    gain = sell.base_flow * (buy.vwap - sell.vwap)
    axes[0].set_title(f"September 22   |   {elapsed:.3f} seconds between batches   |   "
                     f"+{gain:,.0f} quote units before fees", loc="left", fontsize=10, color=MUTED)
    time = reference.time_exchange
    for ax in axes:
        ax.axvspan(sell.time_exchange, buy.time_exchange, color="#e9f5f1", alpha=0.8)
    axes[0].fill_between(time, reference.low_price, reference.high_price, color=PALE,
                         label="Other IDs, 1-second low to high")
    axes[0].plot(time, reference.median_price, color=GRAY, linewidth=1.7,
                 label="Other IDs, 1-second median")
    for row, color in ((sell, RED), (buy, TEAL)):
        axes[0].scatter(row.time_exchange, row.vwap, marker="D", s=70, color=color,
                        edgecolors="white", linewidths=0.8, zorder=4)
        axes[0].annotate(
            f"{row.side.title()} {abs(row.base_flow):,.1f} at {row.vwap:.4f}",
            (row.time_exchange, row.vwap), xytext=(8, 19) if row.side == "BUY" else (-12, 28),
            textcoords="offset points", ha="left" if row.side == "BUY" else "right",
            color=color, fontweight="bold",
            arrowprops={"arrowstyle": "-", "color": color, "linewidth": 1},
        )
        for ax in axes:
            ax.axvline(row.time_exchange, color=color, lw=0.8, ls="--", alpha=0.6)
    axes[0].set_ylabel("Price")
    axes[0].legend(frameon=False, loc="lower right", ncol=2, fontsize=8)
    changes = pd.DatetimeIndex([time.iloc[0], *sweeps.time_exchange, time.iloc[-1]])
    position_change = np.r_[0.0, sweeps.base_flow.cumsum(), sweeps.base_flow.sum()]
    axes[1].step(changes, position_change, where="post", color=BLUE, lw=2.2)
    axes[1].set_ylabel("Cumulative\nnet base flow")
    axes[1].set_xlabel("Exchange time")
    axes[1].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
    axes[1].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1000:.0f}k" if v else "0"))
    for ax in axes:
        guide(ax, "y")
    save(fig, output, "market_context_2199.png")


def draw_sessions(output, table):
    case = table.loc[table.account.eq(367)].nlargest(10, "gross_quote")
    y = np.arange(len(case))[::-1]
    fig, axes = plt.subplots(1, 2, figsize=(11.4, 5.1), sharey=True, layout="constrained")
    heading(fig, "367 repeated rapid reversals across sessions")
    labels = case.first_time.dt.strftime("%b %d, %H:%M:%S")
    quote = case.gross_quote / 1000
    closed = case.offset_quote_60s / 1000
    axes[0].barh(y, quote, color=PALE, height=0.57, label="Total")
    axes[0].barh(y, closed, color=BLUE, height=0.57, label="Offset within 60 s")
    for pos, total, share in zip(y, quote, case.offset_share_60s):
        axes[0].text(total + 4, pos, f"{share:.0%}", va="center", color=BLUE, fontsize=8)
    axes[0].set(xlim=(0, quote.max() * 1.2), xlabel="Thousands of quote units")
    axes[0].set_title("Ten largest sessions by turnover", loc="left")
    axes[0].set_yticks(y, labels)
    axes[0].legend(frameon=False, fontsize=8)
    returns = case.offset_return_bps_60s
    axes[1].scatter(returns, y, s=54, color=np.where(returns.lt(0), RED, TEAL),
                    edgecolors="white", linewidths=0.6, zorder=3)
    axes[1].axvline(0, color=GRAY, linewidth=1.0)
    axes[1].set_xlabel("Basis points of matched two-leg turnover")
    axes[1].set_title("Cash flow before fees", loc="left")
    for ax in axes:
        guide(ax)
    save(fig, output, "sessions_367.png")


def draw_clock(output, pairs, clock):
    fig, axes = plt.subplots(1, 2, figsize=(11.6, 4.25), layout="constrained")
    heading(fig, "58 / 8240 reversed every consecutive clip")
    gaps = clock.gap_seconds / 60
    axes[0].axhspan(0, 5.5, color="#e9f5f1", label="Inside 330 s test window")
    axes[0].scatter(clock.first_time, gaps, s=19, color=np.where(gaps.le(5.5), TEAL, GOLD),
                    alpha=0.76, edgecolors="none")
    axes[0].set_title("Time from first fill to equal-size reversal", loc="left")
    axes[0].set(ylabel="Minutes", ylim=(0, 32), yticks=[0, 5, 10, 15, 20, 25, 30])
    axes[0].xaxis.set_major_locator(mdates.HourLocator(interval=12))
    axes[0].xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%H:%M"))
    axes[0].legend(loc="upper right", frameon=False, fontsize=8)
    guide(axes[0], "y")

    benchmark = pairs.loc[pairs.a.eq(58) & pairs.b.eq(8240)].iloc[0]
    comparables = pairs.loc[pairs.clip_blocks.ge(20) & ~(pairs.a.eq(58) & pairs.b.eq(8240))]
    axes[1].scatter(comparables.clip_blocks, comparables.exact_reverse_share, s=15, alpha=0.36,
                    color=GRAY, edgecolors="none", label="Other pairs")
    axes[1].scatter(benchmark.clip_blocks, benchmark.exact_reverse_share, marker="D", s=76,
                    color=BLUE, edgecolors="white", zorder=4)
    axes[1].annotate("237 / 237", (benchmark.clip_blocks, benchmark.exact_reverse_share),
                     textcoords="offset points", xytext=(7, -13), fontweight="bold", color=BLUE)
    axes[1].set_xscale("log")
    axes[1].set(ylim=(-0.03, 1.08), xlabel="Consecutive two-fill blocks (log scale)",
                ylabel="Equal-size opposite blocks")
    axes[1].yaxis.set_major_formatter(PercentFormatter(1))
    axes[1].set_title("Exact reversals across eligible pairs", loc="left")
    guide(axes[1], "y")
    save(fig, output, "bilateral_clock.png")


def draw_group(output, flows):
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.3), sharey=True, layout="constrained")
    heading(fig, "Rapid offsets explain only part of the group's activity")
    order = flows.sort_values("internal_net_base")
    y = np.arange(len(order))[::-1]
    internal = order.internal_net_base / 1000
    external = order.external_net_base / 1000
    axes[0].barh(y + 0.16, internal, color=BLUE, height=0.28, label="Within the group")
    axes[0].barh(y - 0.16, external, color=TEAL, height=0.28, label="With outside IDs")
    axes[0].axvline(0, color=GRAY, lw=0.9)
    axes[0].set_xlabel("Net bought (+) or sold (-), thousand base units")
    axes[0].set_yticks(y, order.account.astype(str))
    axes[0].set_title("Net base flow per member", loc="left")
    axes[0].legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.15),
                   ncol=2, fontsize=8)
    for attr, color, offset, label in (
        ("internal_offset_share_60s", BLUE, 0.16, "Within 60 s"),
        ("internal_offset_share_330s", GOLD, -0.16, "Within 330 s"),
    ):
        axes[1].barh(y + offset, order[attr], color=color, height=0.28, label=label)
    axes[1].xaxis.set_major_formatter(PercentFormatter(1))
    axes[1].set_title("Offsets in each member's internal fills", loc="left")
    axes[1].set_xlabel("Share of member's internal quote turnover")
    axes[1].legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.15),
                   ncol=2, fontsize=8)
    for ax in axes:
        guide(ax)
    save(fig, output, "reference_group.png")


def draw_maker_baseline(output, comparison):
    group = comparison.loc[
        comparison.account.eq(679) & comparison.maker.eq(7936) & comparison.bucket_seconds.eq(60)
    ]
    week = group.loc[group.scope.eq("week")].sort_values("size_matched")
    final = group.loc[group.scope.eq("final_burst")].sort_values("size_matched")
    y = np.array([1, 0])
    labels = ["Minute and side", "Add size band"]
    fig, axes = plt.subplots(1, 2, figsize=(11.45, 3.65), layout="constrained")
    heading(fig, "679 / 7936 depends on what trades can be compared")
    for column, color, shift, label in (
        ("actual_share_of_covered", BLUE, 0.15, "Observed"),
        ("baseline_share_of_covered", GRAY, -0.15, "Other takers' baseline"),
    ):
        values = week[column]
        axes[0].barh(y + shift, values, color=color, height=0.25, label=label)
        for pos, value in zip(y + shift, values):
            axes[0].text(value + 0.007, pos, f"{value:.1%}", va="center", color=MUTED, fontsize=8)
    axes[0].set_title("7936 share of comparable weekly turnover", loc="left")
    axes[0].set_yticks(y, [
        f"{label}\n{coverage:.0%} coverage"
        for label, coverage in zip(labels, week.quote_coverage)
    ])
    axes[0].set_xlim(0, 0.275)
    axes[0].legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.19),
                   ncol=2, fontsize=8)

    coverage = final.quote_coverage
    axes[1].barh(y, coverage, height=0.38, color=TEAL, label="Other takers in matching strata")
    axes[1].barh(y, 1 - coverage, left=coverage, height=0.38, color=PALE, label="No comparable fills")
    for pos, value in zip(y, coverage):
        axes[1].text(value / 2, pos, f"{value:.0%}", ha="center", va="center",
                     color="white", fontweight="bold", fontsize=8)
    axes[1].text(0.59, 0, "All four 7936 fills\nlose comparability", ha="center", va="center",
                 color=MUTED, fontsize=8)
    axes[1].set_title("Coverage in the final burst", loc="left")
    axes[1].set_yticks(y, labels)
    axes[1].set_xlim(0, 1.015)
    axes[1].legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.19),
                   ncol=2, fontsize=8)
    for ax in axes:
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        ax.set_ylim(-0.45, 1.45)
        guide(ax)
    save(fig, output, "maker_match_679.png")


def draw_figures(output, case_table, peers, limits, sessions, sweeps, reference,
                 pairs, clock, group_flows, comparison):
    output.mkdir(parents=True, exist_ok=True)
    primary = case_table.loc[case_table.variant.eq("as_received")]
    with plt.rc_context(STYLE):
        draw_controls(output, primary, peers, limits)
        draw_context(output, sweeps, reference)
        draw_sessions(output, sessions)
        draw_clock(output, pairs, clock)
        draw_group(output, group_flows)
        draw_maker_baseline(output, comparison)
