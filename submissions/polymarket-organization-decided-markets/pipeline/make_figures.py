"""Figures for the report, regenerated from the committed tapes and run outputs.

  fig1_calibration_case.png
      The charged wallet 0xee50a31c in the "#1 Searched Person on Google this
      year?" event. Top: the dollars it committed over seven weeks, maker
      fills (resting orders others hit) and taker fills separately. Bottom:
      the price of d4vd YES, the eventual winner, with the wallet's d4vd buys
      and the public clock (public_clock.csv in the run folder). The buys all
      sit under 20 cents, so an inset repeats them on a 0 to 0.20 price axis;
      the inset says so, and a box on the full chart marks the part it enlarges.
  fig2_default_feed.png
      What the Data API's default feed shows of the same wallet in the Year in
      Search events it traded, against both sides of every fill: rows and
      dollars, each split into the taker side (on the default feed) and the
      maker side (missing from it).

The shared look of every report figure is defined here: colors, type sizes,
date style and source lines. phase2/report_figures.py imports it, so figures 3
to 7 match. Each figure carries its source and the date its data was collected.
Amount axes start at zero; price axes span 0 to 1, except the inset, which says
so. In figure 1 the area of each dot is proportional to the dollars of the buy.
Run with PM_DATA set to the run folder whose population and clocks the figures
should use (data/v4/ for the report).

Usage: python make_figures.py [out dir]   (default: figures/ in the study folder)
"""
import json
import sys
import textwrap
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

import config as C  # noqa: E402
from books import correct_fee_rows, load_tapes  # noqa: E402

GOOGLE_WALLET = "0xee50a31c3f5a7c77824b12a941a54388a2827ed6"
GOOGLE_EVENT = "59297"

# Colors. Blue and orange are the two data colors in every figure (checked for
# color-blind separation on white: worst case delta E 26, above the 8 target).
# Blue: the maker side, money going in. Orange: the taker side, a wallet's buys,
# proceeds coming out, the High tier. Text never takes a data color.
INK = "#0b0b0b"         # titles and labels
INK2 = "#52514e"        # axis text, notes, source lines
MUTED = "#898781"       # reference lines (clocks)
AXIS = "#c3c2b7"        # axis lines and ticks
GRID = "#e8e7e1"        # gridlines
BLUE = "#2a78d6"
ORANGE = "#d9541e"
ORANGE_LIGHT = "#f2a27c"  # the Medium tier: a lighter step of the same orange
GRAY_DARK = "#8f8d86"     # the Low tier
GRAY_LIGHT = "#c3c2b7"    # the Explained tier
WASH_BLUE = "#eaf2fc"     # box fills in the diagrams
WASH_ORANGE = "#fbece5"
WASH_GRAY = "#f4f4f1"
PRICE = "#3d3c39"       # a market's trade price


def apply_style():
    """One look for every figure: thin axes, hairline grid, readable type."""
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 9,
        "axes.titlesize": 10.5, "axes.titlelocation": "left", "axes.titlecolor": INK, "axes.titlepad": 8,
        "axes.labelsize": 9.5, "axes.labelcolor": INK2, "axes.edgecolor": AXIS, "axes.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False,
        "xtick.color": AXIS, "ytick.color": AXIS, "xtick.labelcolor": INK2, "ytick.labelcolor": INK2,
        "xtick.labelsize": 9, "ytick.labelsize": 9, "xtick.major.size": 3, "ytick.major.size": 3,
        "legend.fontsize": 9, "legend.frameon": False, "legend.handlelength": 1.6,
        "grid.color": GRID, "grid.linewidth": 0.8, "grid.linestyle": "-",
        "figure.facecolor": "white", "savefig.facecolor": "white", "savefig.dpi": 200,
    })


def md(t):
    """Short month and day: Dec 4."""
    return f"{t:%b} {t.day}"


def mdy(t):
    """Short month, day and year: Dec 4, 2025."""
    return f"{t:%b} {t.day}, {t.year}"


def date_span(a, b):
    """Oct 26, 2026, or Oct 26 to 30, 2026, or Oct 26 to Nov 2, 2026."""
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    if a.date() == b.date():
        return mdy(a)
    if a.year != b.year:
        return f"{mdy(a)} to {mdy(b)}"
    return f"{md(a)} to {b.day}, {b.year}" if a.month == b.month else f"{md(a)} to {md(b)}, {b.year}"


DAY_TICKS = FuncFormatter(lambda x, _: md(mdates.num2date(x)))


def collected(cids):
    """When the tapes of these markets were collected, from data/tapes_manifest.csv."""
    m = pd.read_csv(C.CANON / "tapes_manifest.csv", dtype=str)
    d = pd.to_datetime(m[m["condition_id"].isin(set(cids))]["pulled_at"].str[:10])
    if d.empty:
        raise SystemExit("none of these markets is in data/tapes_manifest.csv")
    return date_span(d.min(), d.max())


def run_date(run_dir):
    """The UTC date the run in this folder started, from its RUN_MANIFEST.json."""
    man = json.loads((Path(run_dir) / "RUN_MANIFEST.json").read_text(encoding="utf-8"))
    return mdy(pd.Timestamp(man["started_utc"]))


def rel(path):
    """A path as it appears in the submission folder, such as data/v4/public_clock.csv."""
    return Path(path).resolve().relative_to(C.ROOT).as_posix()


def add_source(fig, text, width=128):
    """The source line under a figure, wrapped to fit. Returns the bottom margin it needs."""
    lines = textwrap.wrap(text, width)
    fig.text(0.012, 0.012, "\n".join(lines), fontsize=8, color=INK2, va="bottom", linespacing=1.4)
    return (len(lines) * 8 * 1.4 + 10) / (fig.get_figheight() * 72)


def fig_calibration(out_dir):
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    pe = pop[pop["event_id"] == GOOGLE_EVENT]
    cids = pe["condition_id"].dropna().tolist()
    tape, _ = correct_fee_rows(load_tapes(duckdb.connect(), cids))
    tape["t"] = pd.to_datetime(tape["timestamp"], unit="s", utc=True)
    w = tape[tape["proxy_wallet"].str.lower() == GOOGLE_WALLET].sort_values("timestamp").copy()
    w["usd"] = (w["size"] * w["price"]).where(w["side"] == "BUY", -(w["size"] * w["price"]))
    clock_csv = C.DATA / "public_clock.csv"
    clock = pd.Timestamp(pd.read_csv(clock_csv, dtype=str).set_index("event_id").loc[GOOGLE_EVENT, "first_public_utc"])
    d4vd = pe[pe["question"].str.contains("d4vd", case=False)].iloc[0]
    m = tape[tape["condition_id"] == d4vd["condition_id"]].copy()
    # YES price from either leg: a NO fill at p is a YES price of 1 - p
    m["yes_price"] = m["price"].where(m["outcome"].str.lower() == "yes", 1 - m["price"])
    m = m[m["is_taker"].astype(bool)].sort_values("timestamp")  # one row per fill
    wb = w[(w["condition_id"] == d4vd["condition_id"]) & (w["side"] == "BUY") & (w["outcome"].str.lower() == "yes")].copy()
    wb["usd"] = wb["size"] * wb["price"]
    area = wb["usd"] * (220 / wb["usd"].max())  # dot area in points squared, proportional to dollars

    fig = plt.figure(figsize=(8, 7.6))
    gs = fig.add_gridspec(2, 1, height_ratios=[1, 1.3], hspace=0.34)
    a, b = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])

    # Top: cumulative net dollars, maker and taker fills apart.
    for flag, label, colour in ((False, "maker fills", BLUE), (True, "taker fills", ORANGE)):
        s = w[w["is_taker"].astype(bool) == flag]
        a.step(s["t"], s["usd"].cumsum() / 1e6, where="post", color=colour, linewidth=2,
               label=f"{label}: {len(s):,} rows, net ${s['usd'].sum() / 1e6:.2f}M")
    a.set_ylim(bottom=0)
    a.set_xlim(right=clock + pd.Timedelta(days=8))  # room for the clock's label beside the line
    a.axvline(clock, color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
    a.annotate(f"public clock,\n{md(clock)}", (clock, a.get_ylim()[1] * 0.5), xytext=(6, 0),
               textcoords="offset points", ha="left", va="center", fontsize=8.5, color=INK2)
    a.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:.1f}M"))
    a.xaxis.set_major_formatter(DAY_TICKS)
    a.set_ylabel("net dollars committed")
    a.set_title("The charged wallet (0xee50a31c...) in the \"#1 searched\" event: net dollars by fill side")
    a.legend(loc="upper left")
    a.grid(axis="y")
    a.set_axisbelow(True)

    # Bottom: the winner's price with the wallet's buys, and an enlarged view of the buys.
    def draw(ax, dots):
        ax.plot(m["t"], m["yes_price"], color=PRICE, linewidth=1, label="d4vd YES, trade price")
        ax.scatter(wb["t"], wb["price"], s=dots, color=ORANGE, alpha=0.8, edgecolors="white", linewidths=0.6, zorder=3,
                   label=f"the wallet's d4vd YES buys:\n{len(wb)} fills, ${wb['usd'].sum():,.0f}")
        ax.axvline(clock, color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
        ax.xaxis.set_major_formatter(DAY_TICKS)

    draw(b, area)
    b.set_ylim(0, 1)
    b.set_ylabel("price (dollars per share)")
    b.set_title(f"The eventual winner, d4vd: price from its first trade ({md(m['t'].min())}), with the wallet's buys")
    b.annotate(f"public clock\n{md(clock)}, {clock:%H:%M:%S} UTC", (clock, 0.84), xytext=(7, 0), textcoords="offset points",
               ha="left", va="center", fontsize=8.5, color=INK2)
    b.legend(loc="upper left", bbox_to_anchor=(0.665, 0.68), borderaxespad=0)
    b.grid(axis="y")
    b.set_axisbelow(True)

    z = b.inset_axes([0.05, 0.36, 0.50, 0.56])
    draw(z, area)
    z.set_xlim(wb["t"].min() - pd.Timedelta(hours=14), clock + pd.Timedelta(hours=3))
    z.set_ylim(0, 0.20)
    z.xaxis.set_major_locator(mdates.DayLocator())
    z.tick_params(labelsize=8)
    z.grid(axis="y")
    z.set_axisbelow(True)
    z.set_facecolor("white")
    for side in ("top", "right"):
        z.spines[side].set_visible(True)
    z.set_title("enlarged: price 0 to 0.20", fontsize=8.5, color=INK2, pad=4)
    b.indicate_inset_zoom(z, edgecolor=INK2, alpha=0.7, linewidth=0.8)

    bottom = add_source(fig, f"Source: Polymarket Data API v2 trades, both sides (collected {collected(cids)}); public clock: "
                             f"{rel(clock_csv)}. The area of each dot is proportional to the dollars of the buy "
                             f"(largest ${wb['usd'].max():,.0f}).")
    fig.subplots_adjust(left=0.09, right=0.98, top=0.95, bottom=bottom + 0.06)
    path = Path(out_dir) / "fig1_calibration_case.png"
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}: {len(w):,} wallet rows; d4vd buys {len(wb)}, ${wb['usd'].sum():,.2f}, "
          f"largest ${wb['usd'].max():,.2f}, first {wb['t'].min()}", file=sys.stderr)


def fig_default_feed(out_dir):
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    pe = pop[pop["event_title"].fillna("").str.contains("Searched", case=False)
             & pop["event_title"].fillna("").str.contains("Google", case=False)]
    tape = load_tapes(duckdb.connect(), pe["condition_id"].dropna().tolist())
    w = tape[tape["proxy_wallet"].str.lower() == GOOGLE_WALLET].copy()
    w["usd"] = w["size"] * w["price"]
    is_taker = w["is_taker"].astype(bool)
    taker, maker = w[is_taker], w[~is_taker]
    n_events = pe[pe["condition_id"].isin(w["condition_id"])]["event_id"].nunique()
    share_rows, share_usd = len(taker) / len(w), taker["usd"].sum() / w["usd"].sum()

    fig, axes = plt.subplots(1, 2, figsize=(8, 3.3))
    panels = ((axes[0], "Fill rows", len(taker), len(maker), "{:,.0f}"),
              (axes[1], "Dollars traded", taker["usd"].sum() / 1e6, maker["usd"].sum() / 1e6, "${:.2f}M"))
    for ax, title, t_val, m_val, fmt in panels:
        # Both sides = taker part + maker part; the default feed is the taker part alone.
        ax.barh([1, 0], [t_val, t_val], height=0.42, color=ORANGE, edgecolor="white", linewidth=1.5)
        ax.barh([1], [m_val], left=[t_val], height=0.42, color=BLUE, edgecolor="white", linewidth=1.5)
        ax.annotate(fmt.format(t_val + m_val), (t_val + m_val, 1), xytext=(4, 0), textcoords="offset points",
                    va="center", fontsize=9, color=INK)
        ax.annotate(fmt.format(t_val), (t_val, 0), xytext=(4, 0), textcoords="offset points", va="center", fontsize=9, color=INK)
        ax.text(t_val + m_val / 2, 1, fmt.format(m_val), ha="center", va="center", fontsize=9, color="white")  # the maker part
        ax.set_xlim(0, (t_val + m_val) * 1.22)
        ax.set_ylim(-0.6, 1.6)
        ax.set_title(title)
        ax.xaxis.set_major_formatter(FuncFormatter((lambda v, _: f"{v:,.0f}") if "rows" in title else (lambda v, _: f"${v:.1f}M")))
        ax.grid(axis="x")
        ax.set_axisbelow(True)
    axes[0].set_yticks([1, 0], ["Both sides", "Default feed"])
    axes[1].set_yticks([1, 0], ["", ""])
    axes[1].tick_params(axis="y", length=0)
    fig.legend(handles=[Line2D([], [], color=ORANGE, linewidth=7, label="taker side: on the default feed"),
                        Line2D([], [], color=BLUE, linewidth=7, label="maker side: missing from it")],
               loc="upper left", bbox_to_anchor=(0.005, 0.915), ncol=2, handlelength=1.2)
    fig.suptitle(f"The default feed shows {share_rows:.1%} of the charged wallet's fill rows and {share_usd:.0%} of its dollars",
                 x=0.012, y=0.985, ha="left", fontsize=10.5, color=INK)
    bottom = add_source(fig, f"The charged wallet 0xee50a31c in the {n_events} Google Year in Search events it traded. Source: "
                             f"Polymarket Data API v2 trades, both sides (collected {collected(w['condition_id'].unique())}).")
    fig.subplots_adjust(left=0.13, right=0.97, top=0.74, bottom=bottom + 0.1, wspace=0.12)
    path = Path(out_dir) / "fig2_default_feed.png"
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}: {len(w):,} rows, {len(taker):,} taker ({share_rows:.2%}); ${w['usd'].sum():,.2f}, "
          f"taker ${taker['usd'].sum():,.2f} ({share_usd:.2%}); {n_events} events", file=sys.stderr)


def main(out_dir=None):
    out_dir = Path(out_dir) if out_dir else C.ROOT / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)
    apply_style()
    fig_calibration(out_dir)
    fig_default_feed(out_dir)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
