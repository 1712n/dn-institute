"""Render the six report figures from the exported findings."""

import matplotlib
matplotlib.use("Agg")

from matplotlib.colors import to_rgb
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import FuncFormatter, MultipleLocator, PercentFormatter
import numpy as np
import pandas as pd


BACKGROUND = "#0d1524"
PANEL = "#162235"
BORDER = "#2b4057"
INK = "#f2f6ff"
MUTED = "#b2c1d5"
GRID = "#33475f"
TRACK = "#293b53"
BLUE = "#82b3ff"
TEAL = "#5bdcc2"
AMBER = "#ffc479"
RED = "#ff919e"
GRAY = "#899fb7"

LEFT = (0.033, 0.046, 0.457, 0.662)
RIGHT = (0.510, 0.046, 0.457, 0.662)
FULL = (0.033, 0.046, 0.934, 0.662)
STYLE = {
    "font.family": "DejaVu Sans", "font.size": 12,
    "text.color": INK, "axes.labelcolor": MUTED, "axes.edgecolor": GRID,
    "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "axes.spines.bottom": False,
    "patch.linewidth": 0.8, "axes.unicode_minus": True,
}


def card(fig, bounds, fill, border=BORDER):
    x, y, w, h = bounds
    for dx, dy, color, edge, order in (
        (0.002, -0.006, "#0b1220", "none", -5),
        (0, 0, fill, border, -4),
    ):
        fig.add_artist(FancyBboxPatch(
            (x + dx, y + dy), w, h, transform=fig.transFigure,
            boxstyle="round,pad=0,rounding_size=0.015",
            facecolor=color, edgecolor=edge, linewidth=0.8, zorder=order,
            clip_on=False,
        ))


def dashboard(title, subtitle, metrics):
    fig = plt.figure(figsize=(14.4, 8.7), facecolor=BACKGROUND)
    background = fig.add_axes((0, 0, 1, 1), zorder=-10)
    mix = np.linspace(0, 0.72, 64)[:, None] + np.linspace(0.28, 0, 128)[None, :]
    low, high = np.array(to_rgb(BACKGROUND)), np.array(to_rgb("#1b2d43"))
    background.imshow(low + mix[..., None] * (high - low), origin="lower", aspect="auto")
    background.set_axis_off()

    fig.text(0.036, 0.961, title, va="top", fontsize=27, fontweight="bold")
    fig.text(0.037, 0.897, subtitle, va="top", fontsize=12, color=MUTED)

    gap = 0.014
    width = (0.934 - gap * (len(metrics) - 1)) / len(metrics)
    for index, (value, label, color) in enumerate(metrics):
        x = 0.033 + index * (width + gap)
        card(fig, (x, 0.740, width, 0.112), "#20304a")
        fig.text(x + 0.018, 0.809, value, color=color, va="center",
                 fontsize=25, fontweight="bold")
        fig.text(x + 0.019, 0.764, label, color=MUTED, va="center", fontsize=11.6)
    return fig


def panel(fig, bounds, title, subtitle=None):
    card(fig, bounds, PANEL)
    x, y, w, h = bounds
    fig.text(x + 0.019, y + h - 0.037, title, va="center",
             fontsize=15.5, fontweight="bold")
    if subtitle:
        fig.text(x + 0.020, y + h - 0.072, subtitle, va="center", fontsize=10.8, color=MUTED)


def plot_area(fig, bounds, area=(0.11, 0.19, 0.82, 0.63), **kwargs):
    x, y, w, h = bounds
    left, bottom, width, height = area
    return fig.add_axes((x + left * w, y + bottom * h, width * w, height * h),
                        facecolor="none", **kwargs)


def guide(ax, axis="x"):
    ax.grid(axis=axis, color=GRID, linewidth=0.7, alpha=0.75)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=6, labelsize=11.5)


def legend(fig, bounds, ax, columns=2, *, handles=None):
    x, y, w, _ = bounds
    if handles is None:
        handles, labels = ax.get_legend_handles_labels()
    else:
        labels = [handle.get_label() for handle in handles]
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(x + w / 2, y + 0.015),
               frameon=False, ncols=columns, labelcolor=MUTED, fontsize=10.2,
               handlelength=1.3, columnspacing=1.3, borderaxespad=0)


def marker(ax, x, y, color=BLUE):
    ax.scatter(x, y, s=290, marker="o", color=color, alpha=0.17,
               edgecolors="none", zorder=4)
    ax.scatter(x, y, s=103, marker="D", color=color,
               edgecolors=INK, linewidths=0.8, zorder=5)


def save(fig, output, name):
    fig.savefig(output / name, dpi=170, facecolor=BACKGROUND,
                metadata={"Software": "Matplotlib"}, pil_kwargs={"optimize": True})
    plt.close(fig)


def draw_controls(output, cases, peers, limits):
    ids = [2199, 367, 679]
    limit = limits.set_index("account").loc[ids]
    case = cases.loc[cases.kind.eq("account")].set_index("case")
    total = limit.loc[367]
    fig = dashboard(
        "Rapid turnover needs counterparty context",
        "Three accounts compared against active takers and their own 60-second offset capacity",
        [
            (f"{case.loc['367', 'offset_share_60s']:.1%}",
             "367 quote turnover offset within 60 s", BLUE),
            (f"{total.bilateral_base_share:.1%}",
             "367 base offset with the same counterparty", TEAL),
            (f"{total.minimum_cross_peer_share_of_offsets:.1%}",
             "Minimum share of offsets across counterparties", AMBER),
        ],
    )
    panel(fig, LEFT, "Quote turnover offset within 60 s",
          "Each gray point is one comparable active account")
    panel(fig, RIGHT, "Base quantity eligible for offsets",
          "Orange marks the extra share across counterparties")
    quote_ax = plot_area(fig, LEFT, (0.124, 0.20, 0.826, 0.60))
    base_ax = plot_area(fig, RIGHT, (0.061, 0.20, 0.888, 0.60), sharey=quote_ax)
    y_positions = np.arange(len(ids))[::-1]
    for y, account in zip(y_positions, ids):
        cohort = peers.loc[peers.case_account.eq(account), "offset_share_60s"].sort_values()
        share = case.loc[str(account), "offset_share_60s"]
        quote_ax.scatter(cohort, y + np.linspace(-0.13, 0.13, len(cohort)),
                         color=GRAY, alpha=0.72, s=37, edgecolors="none")
        marker(quote_ax, share, y)
        near_right = share > 0.9
        quote_ax.annotate(f"{share:.1%}", (share, y),
                          xytext=(-13 if near_right else 13, 10), textcoords="offset points",
                          ha="right" if near_right else "left", color=BLUE, fontweight="bold")
    handles = [
        Line2D([], [], marker="o", linestyle="none", color=GRAY, label="Comparable accounts"),
        Line2D([], [], marker="D", linestyle="none", color=BLUE, label="Case account"),
    ]
    legend(fig, LEFT, quote_ax, handles=handles)

    bilateral = limit.bilateral_base_share.to_numpy()
    unrestricted = limit.unrestricted_base_share.to_numpy()
    layers = (
        (bilateral, np.zeros(len(ids)), TEAL, "Same counterparty", BACKGROUND),
        (unrestricted - bilateral, bilateral, AMBER, "Across counterparties", BACKGROUND),
        (1 - unrestricted, unrestricted, TRACK, "Unmatched", INK),
    )
    for values, start, color, label, text_color in layers:
        base_ax.barh(y_positions, values, left=start, height=0.42, color=color,
                     edgecolor="none", label=label)
        for y, left, value in zip(y_positions, start, values):
            if value >= 0.12:
                base_ax.text(left + value / 2, y, f"{value:.1%}", ha="center", va="center",
                             color=text_color, fontweight="bold")
    quote_ax.set_yticks(y_positions, [str(account) for account in ids])
    base_ax.tick_params(labelleft=False)
    for ax in (quote_ax, base_ax):
        ax.set(xlim=(-0.025, 1.03), ylim=(-0.45, 2.54), xticks=np.linspace(0, 1, 6))
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        guide(ax)
    legend(fig, RIGHT, base_ax, columns=3)
    save(fig, output, "rapid_offsets.png")


def draw_context(output, sweeps, reference):
    buy = sweeps.loc[sweeps.side.eq("BUY")].iloc[0]
    sell = sweeps.loc[sweeps.side.eq("SELL")].iloc[0]
    elapsed = (buy.time_exchange - sell.time_exchange).total_seconds()
    gain = sell.base_flow * (buy.vwap - sell.vwap)
    turnover = (sweeps.base_flow.abs() * sweeps.vwap).sum()
    fig = dashboard(
        "2199 reversed as the market fell",
        "September 22 | Sell and buy batches against prices from the rest of the market",
        [
            (f"{elapsed:.3f} s", "Time between the two batches", TEAL),
            (f"{turnover:,.0f}", "Gross turnover in quote units", BLUE),
            (f"{gain:+,.0f}", "Cash flow before fees in quote units", TEAL),
        ],
    )
    panel(fig, FULL, "Trade prices and change in net base",
          "The shaded interval marks the time between 2199's batches")
    price = plot_area(fig, FULL, (0.075, 0.398, 0.888, 0.404))
    net = plot_area(fig, FULL, (0.075, 0.185, 0.888, 0.153), sharex=price)
    time = reference.time_exchange
    for ax in (price, net):
        ax.axvspan(sell.time_exchange, buy.time_exchange, color=TEAL, alpha=0.12)
        guide(ax, "y")
    price.fill_between(time, reference.low_price, reference.high_price, color=BLUE,
                       alpha=0.21, label="Other accounts, 1-second range")
    price.plot(time, reference.median_price, color="#c0d5eb", linewidth=2.0,
               label="Other accounts, 1-second median")
    for row, color in ((sell, RED), (buy, TEAL)):
        is_buy = row.side == "BUY"
        marker(price, row.time_exchange, row.vwap, color)
        price.annotate(f"{row.side.title()} {row.vwap:.4f}", (row.time_exchange, row.vwap),
                       xytext=(13, 13) if is_buy else (-15, 32),
                       textcoords="offset points", ha="left" if is_buy else "right",
                       color=color, fontweight="bold",
                       arrowprops={"arrowstyle": "-", "color": color, "lw": 1.0})
        for ax in (price, net):
            ax.axvline(row.time_exchange, color=color, linewidth=1, linestyle="--", alpha=0.65)
    price.tick_params(labelbottom=False)
    price.set_ylabel("Trade price")
    changes = pd.DatetimeIndex([time.iloc[0], *sweeps.time_exchange, time.iloc[-1]])
    position_change = np.r_[0.0, sweeps.base_flow.cumsum(), sweeps.base_flow.sum()]
    net.step(changes, position_change, where="post", color=BLUE, linewidth=2.5)
    net.set_ylabel("Net base\nflow")
    net.set_xlabel("Exchange time")
    net.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
    net.yaxis.set_major_locator(MultipleLocator(10_000))
    net.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1000:.0f}k" if v else "0"))
    legend(fig, FULL, price)
    save(fig, output, "market_context_2199.png")


def draw_sessions(output, cases, table):
    account = cases.loc[cases.kind.eq("account") & cases.case.eq("367")].iloc[0]
    sessions = table.loc[table.account.eq(367)]
    displayed = sessions.nlargest(10, "gross_quote")
    repeated = sessions.offset_share_60s.ge(0.8).sum()
    fig = dashboard(
        "367 repeated rapid reversals across sessions",
        "Ten sessions ranked by total turnover, with cash flow measured on matched buys and sells",
        [
            (f"{account.offset_quote_60s / 1e6:.2f}M", "Quote turnover offset within 60 s", BLUE),
            (f"{repeated} of {len(sessions)}", "Sessions with at least 80% offset", TEAL),
            (f"{account.offset_return_bps_60s:.2f} bps", "Matched cash flow before fees", RED),
        ],
    )
    panel(fig, LEFT, "Turnover by session", "The % label gives the share offset within 60 s")
    panel(fig, RIGHT, "Cash flow before fees", "Positive and negative results on matched fills")
    volume_ax = plot_area(fig, LEFT, (0.284, 0.19, 0.668, 0.62))
    cash_ax = plot_area(fig, RIGHT, (0.073, 0.19, 0.875, 0.62), sharey=volume_ax)
    y = np.arange(len(displayed))[::-1]
    quote = displayed.gross_quote / 1000
    closed = displayed.offset_quote_60s / 1000
    volume_ax.barh(y, quote, color=TRACK, edgecolor="none", height=0.6, label="Total")
    volume_ax.barh(y, closed, color=BLUE, edgecolor="none", height=0.6, label="Offset within 60 s")
    for pos, total, share in zip(y, quote, displayed.offset_share_60s):
        volume_ax.text(total + 4, pos, f"{share:.0%}", color=BLUE, va="center", fontsize=10.8)
    volume_ax.set(xlim=(0, quote.max() * 1.16), xlabel="Thousands of quote units",
                  ylim=(-0.6, len(displayed) - 0.4))
    volume_ax.set_yticks(y, displayed.first_time.dt.strftime("%b %d, %H:%M:%S"))
    legend(fig, LEFT, volume_ax)

    returns = displayed.offset_return_bps_60s
    colors = np.where(returns.lt(0), RED, TEAL)
    cash_ax.scatter(returns, y, color=colors, edgecolors="none", s=172, alpha=0.14, zorder=3)
    cash_ax.scatter(returns, y, color=colors, edgecolors=PANEL, linewidths=0.6, s=67, zorder=4)
    cash_ax.axvline(0, color=MUTED, linewidth=1.0, alpha=0.85)
    cash_ax.set_xlabel("Basis points of matched two-leg turnover")
    cash_ax.tick_params(labelleft=False)
    for ax in (volume_ax, cash_ax):
        guide(ax)
    save(fig, output, "sessions_367.png")


def draw_clock(output, pairs, clock):
    benchmark = pairs.loc[pairs.a.eq(58) & pairs.b.eq(8240)].iloc[0]
    comparables = pairs.loc[pairs.clip_blocks.ge(20) & ~(pairs.a.eq(58) & pairs.b.eq(8240))]
    fig = dashboard(
        "58 / 8240 reversed all 237 two-fill blocks",
        "The same quantity came back through the same pair, most often after about five minutes",
        [
            (f"{benchmark.exact_reverse_blocks:,} / {benchmark.clip_blocks:,}",
             "Two-fill blocks with an exact reversal", BLUE),
            (f"{clock.gap_seconds.median():.3f} s", "Median time from first fill to reversal", TEAL),
            (f"{comparables.exact_reverse_share.max():.1%}", "Next-highest exact reversal rate", AMBER),
        ],
    )
    panel(fig, LEFT, "Time to the equal-size reversal",
          "The teal band marks the 330-second window")
    panel(fig, RIGHT, "Exact reversal rate across pairs",
          "Pairs with at least 40 fills, measured in consecutive two-fill blocks")
    time_ax = plot_area(fig, LEFT, (0.13, 0.19, 0.82, 0.62))
    pairs_ax = plot_area(fig, RIGHT, (0.14, 0.19, 0.80, 0.62))

    gaps = clock.gap_seconds / 60
    window_minutes = 330 / 60
    time_ax.axhspan(0, window_minutes, color=TEAL, alpha=0.12)
    time_ax.axhline(window_minutes, color=TEAL, linewidth=1.1, linestyle="--", alpha=0.65)
    time_ax.scatter(clock.first_time, gaps, s=31,
                    color=np.where(gaps.le(window_minutes), TEAL, AMBER),
                    alpha=0.75, edgecolors="none", zorder=3)
    time_ax.set(ylabel="Minutes", ylim=(0, 32), yticks=[0, 5, 10, 15, 20, 25, 30])
    time_ax.xaxis.set_major_locator(mdates.HourLocator(interval=12))
    time_ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%H:%M"))
    guide(time_ax, "y")

    pairs_ax.scatter(comparables.clip_blocks, comparables.exact_reverse_share, s=23,
                     alpha=0.43, color=GRAY, edgecolors="none")
    marker(pairs_ax, benchmark.clip_blocks, benchmark.exact_reverse_share)
    pairs_ax.annotate("58 / 8240", (benchmark.clip_blocks, benchmark.exact_reverse_share),
                      textcoords="offset points", xytext=(13, 3), color=BLUE, fontweight="bold")
    pairs_ax.set_xscale("log")
    pairs_ax.set_xticks([20, 50, 100, 250, 500, 1_000, 2_000],
                       ["20", "50", "100", "250", "500", "1k", "2k"])
    pairs_ax.set(ylim=(-0.035, 1.10), xlabel="Two-fill blocks (log scale)",
                 ylabel="Equal-size reversal rate")
    pairs_ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    pairs_ax.tick_params(axis="x", which="minor", bottom=False)
    guide(pairs_ax, "y")
    save(fig, output, "bilateral_clock.png")


def draw_group(output, flows):
    internal_turnover = flows.internal_gross_quote.sum() / 2
    fast_share = flows.internal_offset_quote_60s.sum() / flows.internal_gross_quote.sum()
    external_net = round(flows.external_net_base.sum(), 1) or 0.0
    fig = dashboard(
        "Fast offsets explain part of the ten-account group's flow",
        "Members trade inside the group and also make substantial purchases and sales outside it",
        [
            (f"{internal_turnover / 1e6:.2f}M", "Internal turnover in quote units", BLUE),
            (f"{fast_share:.1%}", "Member-level internal offset within 60 s", AMBER),
            (f"{external_net:,.1f}", "Group net flow with outside IDs, base units", TEAL),
        ],
    )
    panel(fig, LEFT, "Net base flow by account",
          "How much each member ends up buying or selling")
    panel(fig, RIGHT, "Offsets in member-level internal fills",
          "Share of each member's quote turnover inside the group")
    flow_ax = plot_area(fig, LEFT, (0.15, 0.19, 0.80, 0.62))
    offset_ax = plot_area(fig, RIGHT, (0.072, 0.19, 0.87, 0.62), sharey=flow_ax)
    order = flows.sort_values("internal_net_base")
    y = np.arange(len(order))[::-1]
    flow_ax.barh(y + 0.17, order.internal_net_base / 1000, color=BLUE, height=0.27,
                 edgecolor="none", label="Within the group")
    flow_ax.barh(y - 0.17, order.external_net_base / 1000, color=TEAL, height=0.27,
                 edgecolor="none", label="With outside IDs")
    flow_ax.axvline(0, color=MUTED, linewidth=1.0)
    flow_ax.set_xlabel("Thousand base units, bought (+) or sold (-)")
    flow_ax.set_yticks(y, order.account.astype(str))
    flow_ax.set_ylim(-0.6, len(order) - 0.4)
    legend(fig, LEFT, flow_ax)

    for attr, color, shift, label in (
        ("internal_offset_share_60s", BLUE, 0.17, "Within 60 s"),
        ("internal_offset_share_330s", AMBER, -0.17, "Within 330 s"),
    ):
        offset_ax.barh(y + shift, order[attr], color=color, height=0.27,
                       edgecolor="none", label=label)
    offset_ax.set_xlabel("Share of member's internal quote turnover")
    offset_ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    offset_ax.tick_params(labelleft=False)
    legend(fig, RIGHT, offset_ax)
    for ax in (flow_ax, offset_ax):
        guide(ax)
    save(fig, output, "reference_group.png")


def draw_maker_baseline(output, comparison):
    group = comparison.loc[
        comparison.account.eq(679) & comparison.maker.eq(7936) & comparison.bucket_seconds.eq(60)
    ]
    week = group.loc[group.scope.eq("week")].sort_values("size_matched")
    common = group.loc[group.scope.eq("week_common_support")].sort_values("size_matched")
    final = group.loc[group.scope.eq("final_burst")].sort_values("size_matched")
    weekly_rows = pd.concat([week.iloc[:1], common.iloc[:1], common.iloc[1:]])
    initial_coverage, common_coverage = week.quote_coverage
    weekly_coverage = [initial_coverage, common_coverage, common_coverage]
    fig = dashboard(
        "Comparable fills change the 679 / 7936 assessment",
        "Most of the headline gap comes from fills outside the size comparison",
        [
            (f"{week.observed_to_baseline.iloc[0]:.1f}×", "Minute and side, initial coverage", AMBER),
            (f"{common.observed_to_baseline.iloc[0]:.2f}×", "Minute and side, restricted to size peers", BLUE),
            (f"{common.observed_to_baseline.iloc[1]:.2f}×", "Add size bands on those same fills", TEAL),
        ],
    )
    panel(fig, LEFT, "7936 share of comparable weekly turnover",
          "Coverage is the share of 679's weekly turnover")
    panel(fig, RIGHT, "Comparable turnover in the final burst",
          "Share of 679's turnover eligible for comparison")
    weekly_ax = plot_area(fig, LEFT, (0.289, 0.19, 0.641, 0.61))
    final_ax = plot_area(fig, RIGHT, (0.269, 0.19, 0.672, 0.61))
    weekly_y = np.array([2, 1, 0])
    weekly_labels = ["Minute and side", "Restrict the sample", "Add size band"]
    for column, color, shift, label in (
        ("actual_share_of_covered", BLUE, 0.16, "Observed"),
        ("baseline_share_of_covered", GRAY, -0.16, "Other takers"),
    ):
        values = weekly_rows[column]
        weekly_ax.barh(weekly_y + shift, values, color=color, height=0.24,
                       edgecolor="none", label=label)
        for pos, value in zip(weekly_y + shift, values):
            weekly_ax.text(value + 0.0065, pos, f"{value:.1%}", va="center",
                           color=INK, fontsize=11.3)
    weekly_ax.set_yticks(weekly_y, [
        f"{label}\n{coverage:.0%} coverage"
        for label, coverage in zip(weekly_labels, weekly_coverage)
    ])
    weekly_ax.set_xlim(0, 0.279)
    weekly_ax.set_ylim(-0.48, 2.48)
    legend(fig, LEFT, weekly_ax)

    y = np.array([1, 0])
    coverage = final.quote_coverage.to_numpy()
    final_ax.barh(y, coverage, color=TEAL, height=0.36, edgecolor="none", label="Comparable")
    final_ax.barh(y, 1 - coverage, left=coverage, color=TRACK, height=0.36,
                  edgecolor="none", label="No comparable fills")
    for pos, value in zip(y, coverage):
        final_ax.text(value / 2, pos, f"{value:.0%}", color=BACKGROUND,
                      ha="center", va="center", fontweight="bold", fontsize=11.3)
    final_ax.text(0.59, 0, "Four fills with 7936\nhave no size peers", color=INK, ha="center",
                  va="center", fontsize=10.8)
    final_ax.set_yticks(y, ["Minute and side", "Add size band"])
    final_ax.set_xlim(0, 1.018)
    final_ax.set_ylim(-0.48, 1.48)
    legend(fig, RIGHT, final_ax)
    for ax in (weekly_ax, final_ax):
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        guide(ax)
    save(fig, output, "maker_match_679.png")


def draw_figures(output, case_table, peers, limits, sessions, sweeps, reference,
                 pairs, clock, group_flows, comparison):
    output.mkdir(parents=True, exist_ok=True)
    primary = case_table.loc[case_table.variant.eq("as_received")]
    with plt.rc_context(STYLE):
        draw_controls(output, primary, peers, limits)
        draw_context(output, sweeps, reference)
        draw_sessions(output, primary, sessions)
        draw_clock(output, pairs, clock)
        draw_group(output, group_flows)
        draw_maker_baseline(output, comparison)
