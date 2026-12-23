"""Draw the report figures from the tables built in analysis.py."""

import matplotlib
matplotlib.use("Agg")

from matplotlib.colors import to_rgb
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch
from matplotlib.ticker import FuncFormatter, PercentFormatter
import numpy as np
import pandas as pd

from linked_orders import match_orders


BACKGROUND, PANEL, TILE, BORDER = "#0d1524", "#162235", "#20304a", "#34496a"
INK, MUTED, GRID, GRAY = "#f2f6ff", "#bccadc", "#33475f", "#8299b3"
BLUE, TEAL, AMBER, RED = "#82b3ff", "#5bdcc2", "#ffc479", "#ff919e"
LEFT = (0.033, 0.040, 0.457, 0.660)
RIGHT = (0.510, 0.040, 0.457, 0.660)
STYLE = {
    "font.family": "DejaVu Sans", "font.size": 14, "text.color": INK, "axes.labelcolor": MUTED,
    "axes.labelsize": 13.5, "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.spines.bottom": False,
}


def card(fig, bounds, fill):
    x, y, w, h = bounds
    box = {"transform": fig.transFigure, "clip_on": False}
    # A few faint, growing layers read as a soft shadow.
    for step in range(6):
        grow = 0.0011 * step
        fig.add_artist(FancyBboxPatch(
            (x + 0.002 - grow, y - 0.007 - grow), w + 2 * grow, h + 2 * grow,
            boxstyle=f"round,pad=0,rounding_size={0.015 + grow}", facecolor="#050a14", edgecolor="none",
            alpha=0.16, zorder=-5, **box))
    fig.add_artist(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.015",
                                  facecolor=fill, edgecolor=BORDER, linewidth=0.9, zorder=-4, **box))


def dashboard(title, subtitle, metrics):
    fig = plt.figure(figsize=(14.4, 9), facecolor=BACKGROUND)
    background = fig.add_axes((0, 0, 1, 1), zorder=-10)
    mix = np.linspace(0, 0.72, 64)[:, None] + np.linspace(0.28, 0, 128)[None, :]
    low, high = np.array(to_rgb(BACKGROUND)), np.array(to_rgb("#1b2d43"))
    background.imshow(low + mix[..., None] * (high - low), origin="lower", aspect="auto")
    background.set_axis_off()
    fig.text(0.036, 0.968, title, va="top", fontsize=29, fontweight="bold")
    fig.text(0.037, 0.904, subtitle, va="top", fontsize=14.5, color=MUTED)
    width = (0.934 - 0.014 * (len(metrics) - 1)) / len(metrics)
    for index, (value, label, color) in enumerate(metrics):
        x = 0.033 + index * (width + 0.014)
        card(fig, (x, 0.727, width, 0.128), TILE)
        fig.text(x + 0.018, 0.808, value, color=color, va="center", fontsize=33, fontweight="bold")
        fig.text(x + 0.019, 0.753, label, color=MUTED, va="center", fontsize=13.5)
    return fig


def panel(fig, bounds, title, subtitle, area=(0.13, 0.19, 0.82, 0.62)):
    card(fig, bounds, PANEL)
    x, y, w, h = bounds
    fig.text(x + 0.019, y + h - 0.038, title, va="center", fontsize=17.5, fontweight="bold")
    fig.text(x + 0.020, y + h - 0.077, subtitle, va="center", fontsize=12.8, color=MUTED)
    left, bottom, width, height = area
    return fig.add_axes((x + left * w, y + bottom * h, width * w, height * h), facecolor="none")


def grid(ax, axis):
    ax.grid(axis=axis, color=GRID, linewidth=0.8, alpha=0.75)
    ax.set_axisbelow(True)
    ax.tick_params(which="both", length=0, pad=6, labelsize=13)


def legend(fig, bounds, handles):
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(bounds[0] + bounds[2] / 2, bounds[1] + 0.014),
               frameon=False, ncols=len(handles), labelcolor=MUTED, fontsize=12.8, handlelength=1.3,
               columnspacing=1.6, borderaxespad=0)


def dot(color, label, shape="o"):
    return Line2D([], [], marker=shape, linestyle="none", markersize=9, color=color, label=label)


def glow(ax, x, y, color, size=110, shape="o"):
    ax.scatter(x, y, s=size * 2.8, color=color, alpha=0.17, edgecolors="none", zorder=3)
    ax.scatter(x, y, s=size, marker=shape, color=color, edgecolors=INK, linewidths=0.8, zorder=4)


def save(fig, output, name):
    fig.savefig(output / name, dpi=150, facecolor=BACKGROUND, metadata={"Software": "Matplotlib"},
                pil_kwargs={"optimize": True})
    plt.close(fig)


def draw_followers(output, events, links):
    link = links.loc[links.leader.eq(367)].set_index("follower")
    first, second = link.loc[1434], link.loc[3533]
    fig = dashboard(
        "Two accounts copy 367 on the same side",
        "A wash trade needs an opposite side. These followers never take it.",
        [(f"{first.matched_orders:.0f} of {first.follower_orders:.0f}", "Orders of 1434 that follow 367", BLUE),
         (f"{second.matched_orders:.0f} of {second.follower_orders:.0f}", "Orders of 3533 that follow 367", AMBER),
         (f"{link.opposite_within_20s.sum()}", "Opposite orders within 20 seconds", TEAL)])
    tape = panel(fig, LEFT, "Seven orders in a row, September 22", "Base size above each marker",
                 (0.115, 0.19, 0.855, 0.62))
    start, stop = pd.Timestamp("2026-09-22 22:51:30"), pd.Timestamp("2026-09-22 22:54:20")
    for row, account in enumerate((1434, 3533, 367)):
        orders = events.loc[events.account.eq(account) & events.time_exchange.between(start, stop)]
        for side, color, shape in ((1, TEAL, "^"), (-1, RED, "v")):
            shown = orders.loc[orders.side.eq(side)]
            glow(tape, shown.time_exchange, np.full(len(shown), row), color, 150, shape)
        for order in orders.itertuples():
            tape.annotate(f"{order.size / 10:,.0f}" if order.size >= 100 else f"{order.size / 10:.1f}",
                          (order.time_exchange, row), xytext=(0, 17), textcoords="offset points",
                          ha="center", fontsize=12.5)
    tape.set(ylim=(-0.4, 2.6), xlim=(start, stop))
    tape.set_yticks([0, 1, 2], ["1434", "3533", "367"])
    tape.xaxis.set_major_locator(mdates.MinuteLocator())
    tape.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
    grid(tape, "x")
    legend(fig, LEFT, [dot(TEAL, "Buy", "^"), dot(RED, "Sell", "v")])

    copies = panel(fig, RIGHT, "Size of each copy against 367's order", "Base units, log scale",
                   (0.13, 0.215, 0.82, 0.595))
    handles = []
    for follower, color in ((1434, BLUE), (3533, AMBER)):
        matched = match_orders(events, 367, follower)
        copies.scatter(matched.lead_size / 10, matched["size"] / 10, s=52, color=color, alpha=0.8,
                       edgecolors=PANEL, linewidths=0.6, zorder=3)
        lag = ((matched.time_ns - matched.lead_ns) / 1e9).median()
        handles.append(dot(color, f"{follower}, median lag {lag:.2f} s"))
    copies.annotate(f"{first.median_size_ratio:.1%} of 367's size", (250, 60), color=BLUE,
                    fontweight="bold", ha="center")
    copies.annotate("About 1.2 units every time", (250, 2.1), color=AMBER, fontweight="bold", ha="center")
    copies.set(xscale="log", yscale="log", xlabel="Size of 367's order", ylabel="Size of the copy")
    for axis in (copies.xaxis, copies.yaxis):
        axis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    grid(copies, "both")
    legend(fig, RIGHT, handles)
    save(fig, output, "linked_orders.png")


def draw_fast_takers(output, fast, context):
    returns = fast.set_index("account").offset_return_bps_60s
    late = context.set_index("account").share_in_top_5pct_minutes
    fig = dashboard(
        "Fast reversal is not enough to call it wash trading",
        "Takers with 100,000+ quote turnover that reverse at least 80% of it inside a minute",
        [(f"{returns.gt(0).sum()} of {len(returns)}", "Fast takers that made money", TEAL),
         (f"{returns[367]:.1f} bps", "Result of 367 before fees", RED),
         (f"{late[367]:.0%} vs {late.iloc[0]:.0%}", "Orders after volatile minutes, 367 vs all", AMBER)])
    left = panel(fig, LEFT, "Result of the ten fast takers", "Basis points of matched two-leg turnover, before fees",
                 (0.125, 0.15, 0.825, 0.66))
    shown = fast.sort_values("offset_return_bps_60s", ascending=False)
    y = np.arange(len(shown))[::-1]
    leads = shown.account.isin((367, 2802))
    left.barh(y, shown.offset_return_bps_60s, height=0.6, color=np.where(leads, AMBER, BLUE))
    left.axvline(0, color=MUTED, linewidth=1)
    for position, value in zip(y, shown.offset_return_bps_60s):
        left.annotate(f"{value:+.1f}", (value, position), xytext=(5 if value > 0 else -5, 0),
                      textcoords="offset points", va="center", ha="left" if value > 0 else "right", fontsize=13)
    left.set_yticks(y, shown.account.astype(str))
    left.set(xlim=(-14, 35))
    grid(left, "x")
    legend(fig, LEFT, [Patch(color=AMBER, label="Leads a copy group"), Patch(color=BLUE, label="Other")])

    right = panel(fig, RIGHT, "Orders after the most volatile minutes", "Share sent after the top 5% of minutes by price range",
                  (0.19, 0.15, 0.76, 0.66))
    y = np.arange(len(late))[::-1]
    group = late.index.isin((367, 1434, 3533))
    right.barh(y, late, height=0.6, color=np.where(group, AMBER, BLUE))
    for position, value in zip(y, late):
        right.annotate(f"{value:.0%}", (value, position), xytext=(5, 0), textcoords="offset points",
                       va="center", fontsize=13)
    right.set_yticks(y, ["All takers" if isinstance(a, str) and not a.isdigit() else str(a) for a in late.index])
    right.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    right.set(xlim=(0, 0.88))
    grid(right, "x")
    legend(fig, RIGHT, [Patch(color=AMBER, label="367 and its copies"), Patch(color=BLUE, label="Other")])
    save(fig, output, "fast_takers.png")


def draw_final_window(output, orders, burst, big):
    late = big.loc[big.time_exchange.ge("2026-09-24")]
    own, others = late.loc[late.account.eq(679)], late.loc[late.account.ne(679)]
    level = own.nlargest(2, "base").share_from_7936.min()
    fig = dashboard(
        "679 ended the week with two flat round trips",
        "September 27, 23:27 to 23:56. The position returned to zero twice.",
        [(f"{burst.share_of_tape_quote:.0%}", "Of tape turnover in that window", AMBER),
         (f"{burst.cash_before_fees:,.0f}", "Cash flow before fees, quote units", RED),
         (f"{others.share_from_7936.ge(level).sum()} of {len(others)}", "Other big orders with as much from 7936", TEAL)])
    position = panel(fig, LEFT, "Position of 679", "Thousand base units", (0.10, 0.15, 0.85, 0.66))
    first, last = orders.time_exchange.iloc[0], orders.time_exchange.iloc[-1]
    times = [first - pd.Timedelta(minutes=2), *orders.time_exchange, last + pd.Timedelta(minutes=2)]
    held = np.r_[0, orders.position_after, orders.position_after.iloc[-1]] / 1000
    position.fill_between(times, held, step="post", color=BLUE, alpha=0.22, linewidth=0)
    position.step(times, held, where="post", color=BLUE, linewidth=2.8)
    position.annotate("51,246.8\nbought and sold", (pd.Timestamp("2026-09-27 23:35"), 25), ha="center", va="center")
    position.annotate("45,847.5\nbought and sold", (pd.Timestamp("2026-09-27 23:54:50"), 25), ha="right", va="center")
    position.xaxis.set_major_locator(mdates.MinuteLocator(byminute=range(0, 60, 10)))
    position.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    position.set(ylim=(0, 58))
    grid(position, "y")

    wall = panel(fig, RIGHT, "7936 fills other big orders too", "Its share of each order of 20,000+ units, September 24-27",
                 (0.12, 0.215, 0.83, 0.595))
    wall.scatter(others.base / 1000, others.share_from_7936, s=62, color=BLUE, alpha=0.65, edgecolors=PANEL,
                 linewidths=0.6, zorder=2)
    glow(wall, own.base / 1000, own.share_from_7936, AMBER, 130, "D")
    wall.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    wall.set(xlabel="Order size, thousand base units", ylim=(-0.04, 1.04))
    grid(wall, "both")
    legend(fig, RIGHT, [dot(AMBER, "679", "D"), dot(BLUE, "Other takers")])
    save(fig, output, "final_window_679.png")


def draw_clock(output, pairs, clock):
    case = pairs.a.eq(58) & pairs.b.eq(8240)
    others, own = pairs.loc[pairs.clip_blocks.ge(20) & ~case], pairs.loc[case].iloc[0]
    fig = dashboard(
        f"58 / 8240 reversed all {own.clip_blocks} two-fill blocks",
        "The same quantity came back through the same pair, most often after about five minutes",
        [(f"{own.exact_reverse_blocks} / {own.clip_blocks}", "Two-fill blocks with an exact reversal", AMBER),
         (f"{clock.gap_seconds.median():.3f} s", "Median time to the reversal", TEAL),
         (f"{others.exact_reverse_share.max():.1%}", "Next-highest rate among other pairs", BLUE)])
    gaps = panel(fig, LEFT, "Time until the quantity came back", "Minutes, one point per block", (0.095, 0.15, 0.86, 0.66))
    minutes = clock.gap_seconds / 60
    gaps.axhspan(0, 5.5, color=TEAL, alpha=0.10)
    gaps.scatter(clock.first_time, minutes, s=48, color=np.where(minutes.le(5.5), TEAL, AMBER), alpha=0.8,
                 edgecolors="none", zorder=3)
    gaps.set(ylim=(0, 32), yticks=range(0, 31, 5))
    gaps.xaxis.set_major_locator(mdates.HourLocator(byhour=(0, 12)))
    gaps.xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%H:%M"))
    grid(gaps, "y")

    rates = panel(fig, RIGHT, "Exact reversal rate across pairs", "Every pair with at least 40 fills",
                  (0.13, 0.185, 0.82, 0.625))
    rates.scatter(others.clip_blocks, others.exact_reverse_share, s=34, color=BLUE, alpha=0.4, edgecolors="none")
    glow(rates, own.clip_blocks, own.exact_reverse_share, AMBER, 150, "D")
    rates.annotate("58 / 8240", (own.clip_blocks, own.exact_reverse_share), xytext=(16, -5),
                   textcoords="offset points", color=AMBER, fontweight="bold", fontsize=15)
    rates.set(xscale="log", ylim=(-0.03, 1.1), xlabel="Two-fill blocks, log scale")
    rates.set_xticks([20, 100, 500, 2_000, 6_000], ["20", "100", "500", "2k", "6k"])
    rates.minorticks_off()
    rates.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    grid(rates, "y")
    save(fig, output, "bilateral_clock.png")


def draw_group(output, group, tests, flows, pooled):
    lift = tests.set_index("group").lift_same_minute["Ten accounts"]
    fig = dashboard(
        "Ten accounts trade mostly with each other",
        "All 45 pairs trade, and the members' outside positions nearly cancel",
        [(f"{group.internal_quote / 1e6:.2f}M", "Internal turnover, quote units", BLUE),
         (f"{lift:.1f}x", "Internal trades against chance", AMBER),
         (f"{pooled.repeats_removed.iloc[-1]:+,.1f}", "Net position without repeated rows", TEAL)])
    members = panel(fig, LEFT, "Net flow with outside accounts", "Thousand base units, bought (+) or sold (-)",
                    (0.145, 0.15, 0.81, 0.66))
    order = flows.sort_values("external_net_base")
    y = np.arange(len(order))[::-1]
    net = order.external_net_base / 1000
    members.barh(y, net, height=0.6, color=np.where(net > 0, TEAL, RED))
    members.axvline(0, color=MUTED, linewidth=1)
    members.set_yticks(y, order.account.astype(str))
    grid(members, "x")
    legend(fig, LEFT, [Patch(color=TEAL, label="Net buyer"), Patch(color=RED, label="Net seller")])

    path = panel(fig, RIGHT, "Pooled position of the ten accounts", "Base units, outside trades only",
                 (0.13, 0.15, 0.82, 0.66))
    for column, color in (("all_rows", BLUE), ("repeats_removed", AMBER)):
        path.step(pooled.time_exchange, pooled[column], where="post", color=color, linewidth=2)
        end = pooled[column].iloc[-1]
        path.annotate(f"{end:+,.1f}" if end else "0.0", (pooled.time_exchange.iloc[-1], end), xytext=(7, 0),
                      textcoords="offset points", va="center", color=color, fontweight="bold")
    path.axhline(0, color=MUTED, linewidth=1)
    path.set_xlim(pooled.time_exchange.iloc[0], pooled.time_exchange.iloc[-1] + pd.Timedelta(hours=28))
    path.xaxis.set_major_locator(mdates.DayLocator(interval=2))
    path.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    path.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    grid(path, "y")
    legend(fig, RIGHT, [Line2D([], [], color=BLUE, linewidth=3, label="All rows"),
                        Line2D([], [], color=AMBER, linewidth=3, label="Repeated rows removed")])
    save(fig, output, "ten_account_group.png")


def draw_figures(output, events, links, fast, context, burst_orders, burst, big, pairs, clock, group, tests,
                 flows, pooled):
    output.mkdir(parents=True, exist_ok=True)
    with plt.rc_context(STYLE):
        draw_followers(output, events, links)
        draw_fast_takers(output, fast, context)
        draw_final_window(output, burst_orders, burst, big)
        draw_clock(output, pairs, clock)
        draw_group(output, group, tests, flows, pooled)
