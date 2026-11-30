"""Report figures 3 to 7, added 2026-11-28, redrawn 2026-11-29.

A side script, listed in phase2/ANALYSES.txt. It takes its colors, type sizes,
date style and source lines from pipeline/make_figures.py, so all seven figures
match. It reads only the committed run outputs in data/v4/ and, for figure 3,
the committed tapes.

  fig3_two_clocks.png
      The price of d4vd YES, the eventual winner, on Dec 4, 2025 from 02:30 to
      04:15 UTC. Two clocks are marked: the public clock read from the tape
      (data/v4/public_clock.csv, event 59297) and the time the SDNY complaint
      gives for Google catching the early release, "approximately 03:45 UTC"
      (phase0/sources/sdny_spagnuolo.txt, footnote 1). The buys of wallet
      0x6b592c31, which started at the public clock, are drawn on top, with
      their count, span and total computed from the tape.
  fig4_tier_counts.png
      Where the wallets of data/v4/traders_ranked.csv land: one bar per check
      that set a wallet's tier, in the order the checks run. Checks 1 and 2
      settle almost every wallet, so checks 3 to 5 get a panel of their own on
      a rescaled axis; the panel title says so.
  fig5_replay.png
      data/v4/replay.csv, case google_year_in_search: the charged wallet's
      Year in Search book, its bet-shape rank among the qualifying books of
      its event at fixed dates before the public clock. Rank 1 is at the top.
  fig6_money_loop.png
      phase2/google_loop_transfers_2026-11-28.csv (built by phase2/google_loop.py):
      the USDC that reached the charged wallet before its campaign and where the
      proceeds went. A diagram, not a chart: every count and total on it is
      summed from the table.
  fig7_method.png
      How the study goes from data to flags. A diagram; every number on it is
      read from data/v4/report_numbers.json.

Each figure carries its source and data dates. Count axes start at zero; the
price axis spans 0 to 1. Nothing is smoothed: in figure 3 each point is a fill
and the line joins consecutive fills; in figure 5 the cutoffs sit evenly on the
axis and the axis label says so.

Usage: python phase2/report_figures.py [out dir]   (default: figures/ in the study folder)
"""
import json
import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from books import correct_fee_rows, load_tapes  # noqa: E402
from make_figures import (AXIS, BLUE, GRAY_DARK, GRAY_LIGHT, INK, INK2, MUTED, ORANGE, ORANGE_LIGHT, PRICE,  # noqa: E402
                          WASH_BLUE, WASH_GRAY, WASH_ORANGE, add_source, apply_style, collected, date_span, md, mdy,
                          run_date)

V4 = ROOT / "data" / "v4"
GOOGLE_EVENT = "59297"
SWEEPER = "0x6b592c31f9a267ffeea69b889ab4b212320ad12a"
# SDNY complaint, footnote 1: the early release "was caught by Google at on or about December 4, 2025,
# at approximately 03:45 UTC". A time stated in a document, not a measurement.
COMPLAINT_CLOCK = pd.Timestamp("2025-12-04T03:45:00Z")
GATES = [  # (gate text in traders_ranked.csv, label on the chart, tier)
    ("1 explained: public-data event", "1. Explained: public-data event", "Explained"),
    ("1 explained: bought after the news was public", "1. Explained: bought after the news", "Explained"),
    ("1 explained: most money followed the market", "1. Explained: money followed the market", "Explained"),
    ("2 low: liquidity provider", "2. Low: liquidity provider", "Low"),
    ("2 low: small stake", "2. Low: small early stake", "Low"),
    ("3 high", "3. High", "High"),
    ("4 medium", "4. Medium", "Medium"),
    ("5 low: none of the above", "5. Low: everything else", "Low"),
]
TIER_COLOUR = {"High": ORANGE, "Medium": ORANGE_LIGHT, "Low": GRAY_DARK, "Explained": GRAY_LIGHT}
DASH = (0, (4, 3))


def all_tapes_collected():
    pop = pd.read_csv(V4 / "population.csv", dtype=str)
    return collected(pop["condition_id"].dropna())


def fig_two_clocks(out_dir):
    pop = pd.read_csv(V4 / "population.csv", dtype=str)
    pe = pop[pop["event_id"] == GOOGLE_EVENT]
    d4vd = pe[pe["question"].str.contains("d4vd", case=False)]
    if len(d4vd) != 1:
        raise SystemExit(f"expected one d4vd market in event {GOOGLE_EVENT}, found {len(d4vd)}")
    cid = d4vd.iloc[0]["condition_id"]
    tape, _ = correct_fee_rows(load_tapes(duckdb.connect(), [cid]))
    tape["t"] = pd.to_datetime(tape["timestamp"], unit="s", utc=True)
    clock = pd.Timestamp(pd.read_csv(V4 / "public_clock.csv", dtype=str).set_index("event_id").loc[GOOGLE_EVENT, "first_public_utc"])
    lo, hi = pd.Timestamp("2025-12-04T02:30:00Z"), pd.Timestamp("2025-12-04T04:15:00Z")
    win = tape[(tape["t"] >= lo) & (tape["t"] <= hi)].copy()
    # YES price from either leg: a NO fill at p is a YES price of 1 - p. One row per fill: the taker row.
    win["yes_price"] = win["price"].where(win["outcome"].str.lower() == "yes", 1 - win["price"])
    m = win[win["is_taker"].astype(bool)].sort_values("timestamp")
    sw = win[(win["proxy_wallet"].str.lower() == SWEEPER) & (win["side"] == "BUY") & (win["outcome"].str.lower() == "yes")]
    if sw.empty:
        raise SystemExit("no buys of wallet 0x6b592c31 in the window")
    gap_min = (COMPLAINT_CLOCK - clock).total_seconds() / 60
    first, last = sw["t"].min(), sw["t"].max()
    usd = (sw["size"] * sw["price"]).sum()

    fig, ax = plt.subplots(figsize=(8, 4.3))
    ax.axvspan(clock, COMPLAINT_CLOCK, color=ORANGE, alpha=0.07, linewidth=0, zorder=0)
    ax.plot(m["t"], m["yes_price"], color=PRICE, linewidth=0.9, marker=".", markersize=3, label=f"d4vd YES trades ({len(m):,} fills)")
    ax.scatter(sw["t"], sw["price"], s=16, color=ORANGE, edgecolors="white", linewidths=0.4, zorder=3,
               label="buys of wallet 0x6b592c31")
    for t, text, ha, dx in ((clock, f"public clock from the tape\n{clock:%H:%M:%S} UTC", "right", -6),
                            (COMPLAINT_CLOCK, "complaint: Google catches the\nearly release, approx. 03:45 UTC", "left", 6)):
        ax.axvline(t, color=MUTED, linewidth=1, linestyle=DASH)
        ax.annotate(text, (t, 0.66), xytext=(dx, 0), textcoords="offset points", ha=ha, va="center", fontsize=8.5, color=INK)
    # the gap between the clocks, as a span with its length
    ax.annotate("", xy=(COMPLAINT_CLOCK, 0.045), xytext=(clock, 0.045),
                arrowprops=dict(arrowstyle="<|-|>", color=INK2, linewidth=0.8, shrinkA=0, shrinkB=0, mutation_scale=8))
    ax.text(clock + (COMPLAINT_CLOCK - clock) / 2, 0.075, f"{gap_min:.0f} minutes", ha="center", va="bottom", fontsize=9, color=INK)
    # the wallet's burst of buys, with its count, span and total from the tape
    ax.annotate(f"wallet 0x6b592c31:\n{len(sw)} buys in {(last - first).total_seconds():.0f} seconds,\n"
                f"{first:%H:%M:%S} to {last:%H:%M:%S} UTC,\n${usd:,.0f} in all",
                xy=(first + (last - first) / 2, sw["price"].max() + 0.012), xytext=(pd.Timestamp("2025-12-04T02:33:00Z"), 0.33),
                ha="left", va="center", fontsize=8.5, color=INK,
                arrowprops=dict(arrowstyle="-", color=INK2, linewidth=0.8, shrinkA=2, shrinkB=3, connectionstyle="angle3,angleA=0,angleB=70"))
    ax.set_xlim(lo, hi)
    ax.set_ylim(0, 1)
    ax.set_ylabel("price (dollars per share)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz="UTC"))
    ax.set_xlabel(f"{mdy(clock)} (UTC)")
    ax.set_title("The winning long shot re-priced before the time given in the complaint")
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, 1.0))
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    bottom = add_source(fig, f"Source: Polymarket Data API v2 trades, both sides (collected {collected([cid])}); public clock: "
                             "data/v4/public_clock.csv; 03:45 UTC: SDNY complaint, footnote 1.")
    fig.subplots_adjust(left=0.08, right=0.97, top=0.92, bottom=bottom + 0.11)
    path = Path(out_dir) / "fig3_two_clocks.png"
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}: {len(m):,} fills in the window; sweeper {len(sw)} buys, ${usd:,.2f}, {first} to {last}; "
          f"clock {clock}; gap {gap_min:.1f} min", file=sys.stderr)


def fig_tier_counts(out_dir):
    t = pd.read_csv(V4 / "traders_ranked.csv", dtype=str)
    counts = t["gate"].value_counts()
    unknown = sorted(set(counts.index) - {g for g, _, _ in GATES})
    if unknown:
        raise SystemExit(f"gate values this figure does not know: {unknown}")
    rows = [(label, int(counts.get(g, 0)), tier) for g, label, tier in GATES]
    total = sum(n for _, n, _ in rows)
    if total != len(t):
        raise SystemExit(f"bars sum to {total}, table has {len(t)} wallets")
    tiers = {}
    for _, n, tier in rows:
        tiers[tier] = tiers.get(tier, 0) + n
    if "tier" in t.columns:  # the gate grouping must give the table's own tier counts
        own = t["tier"].str.strip().str.capitalize().value_counts().to_dict()
        if own != tiers:
            raise SystemExit(f"tier counts from the gates {tiers} differ from the tier column {own}")
    first, rest = rows[:5], rows[5:]
    left = total - sum(n for _, n, _ in first)

    fig = plt.figure(figsize=(8, 5.6))
    gs = fig.add_gridspec(2, 1, height_ratios=[6, 3], hspace=0.62)
    a, b = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])

    def bars(ax, rows, carry=None):
        labels = [r[0] for r in rows] + ([carry[0]] if carry else [])
        vals = [r[1] for r in rows] + ([carry[1]] if carry else [])
        y = list(range(len(labels)))[::-1]
        ax.barh(y[:len(rows)], vals[:len(rows)], height=0.6, color=[TIER_COLOUR[r[2]] for r in rows])
        if carry:  # the wallets that go on: an outline, since no tier is set yet
            ax.barh(y[-1], carry[1], height=0.6, facecolor="white", edgecolor=INK2, linewidth=0.9, linestyle=(0, (3, 2)))
        for yi, v, label in zip(y, vals, labels):
            ax.annotate(f"{v:,}", (v, yi), xytext=(4, 0), textcoords="offset points", va="center", fontsize=9, color=INK,
                        weight="bold" if label == "3. High" else "normal")
        ax.set_yticks(y, labels)
        ax.set_xlim(0, max(vals) * 1.12)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax.tick_params(axis="y", length=0, labelcolor=INK)
        ax.grid(axis="x")
        ax.set_axisbelow(True)

    bars(a, first, carry=("go on to checks 3 to 5", left))
    bars(b, rest)
    for lab in b.get_yticklabels():
        if lab.get_text() == "3. High":
            lab.set_fontweight("bold")
    a.set_title(f"Checks 1 and 2 settle {total - left:,} of the {total:,} wallets")
    b.set_title(f"Checks 3 to 5 sort the {left:,} that are left (axis rescaled)")
    b.set_xlabel("wallets")
    fig.suptitle(f"Where the {total:,} wallets land, in the order the checks run", x=0.012, y=0.985, ha="left", fontsize=10.5, color=INK)
    fig.legend(handles=[Patch(color=TIER_COLOUR[k], label=f"{k} {tiers[k]:,}") for k in ("High", "Medium", "Low", "Explained")],
               loc="upper left", bbox_to_anchor=(0.005, 0.95), ncol=4, handlelength=1.2, columnspacing=1.6)
    bottom = add_source(fig, f"Source: data/v4/traders_ranked.csv, final run of {run_date(V4)} on trades collected "
                             f"{all_tapes_collected()}. A wallet takes the tier of its best book; each bar counts the wallets "
                             "whose tier that check set.")
    fig.subplots_adjust(left=0.345, right=0.96, top=0.83, bottom=bottom + 0.09)
    path = Path(out_dir) / "fig4_tier_counts.png"
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}: " + "; ".join(f"{label} {n:,}" for label, n, _ in rows) + f"; tiers {tiers}", file=sys.stderr)


def _cutoff_label(hours):
    if hours >= 168 and hours % 168 == 0:
        n = int(hours // 168)
        return f"{n} week" + ("s" if n > 1 else "")
    return f"{hours:g} h" if hours >= 1 else "last minute"


def _ordinal(n):
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def fig_replay(out_dir):
    r = pd.read_csv(V4 / "replay.csv")
    r = r[r["case"] == "google_year_in_search"].copy()
    if r["target_rank"].isna().any():
        raise SystemExit("replay.csv has a cutoff with no rank for the charged wallet; the figure would hide it")
    r["t"] = pd.to_datetime(r["cutoff_utc"], utc=True)
    r = r.sort_values("t").reset_index(drop=True)
    x = list(range(len(r)))
    lo, hi = int(r["target_rank"].min()), int(r["target_rank"].max())

    fig, ax = plt.subplots(figsize=(8, 4.3))
    ax.plot(x, r["target_rank"], color=ORANGE, linewidth=2, marker="o", markersize=7, markeredgecolor="white",
            markeredgewidth=1.5, zorder=3)
    ranks = r["target_rank"].astype(int).tolist()
    for i, rank in enumerate(ranks):
        # a point lower on the chart than both neighbors gets its label underneath, clear of the lines
        nb = [ranks[j] for j in (i - 1, i + 1) if 0 <= j < len(ranks)]
        below = all(rank > v for v in nb)
        ax.annotate(f"{rank}", (i, rank), xytext=(0, -10 if below else 9), textcoords="offset points", ha="center",
                    va="top" if below else "bottom", fontsize=9, color=INK)
    ax.set_ylim(hi + 6, -3)  # rank 1 at the top
    ax.set_yticks([1] + list(range(5, hi + 5, 5)))
    ax.set_xticks(x, [f"{_cutoff_label(h)}\n{int(n)}" for h, n in zip(r["hours_before_clock"], r["books_qualifying"])])
    ax.tick_params(axis="x", labelsize=8.5)
    ax.set_xlim(-0.6, len(r) - 0.4)
    ax.set_ylabel("rank in its event (1 = top)")
    ax.set_xlabel("time before the public clock, with the number of qualifying books in the event under each\n"
                  "(cutoffs evenly spaced; the gaps between them are not equal)")
    ax.set_title(f"The charged wallet's book ranked between {_ordinal(lo)} and {_ordinal(hi)} in its event at every cutoff", pad=22)
    ax.text(0, 1.03, "Rank by bet-shape score among the event's qualifying books, using only the trades that existed at each cutoff",
            transform=ax.transAxes, fontsize=8.5, color=INK2, va="bottom")
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    bottom = add_source(fig, f"Source: data/v4/replay.csv, final run of {run_date(V4)}: {len(r)} cutoffs from "
                             f"{mdy(r['t'].min())} to one minute before the public clock ({md(r['t'].max())}, "
                             f"{r['t'].max():%H:%M} UTC).")
    fig.subplots_adjust(left=0.08, right=0.98, top=0.86, bottom=bottom + 0.21)
    path = Path(out_dir) / "fig5_replay.png"
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}: ranks " + ", ".join(f"{int(a)} of {int(b)}" for a, b in zip(r["target_rank"], r["books_qualifying"])), file=sys.stderr)


def _box(ax, x, y, w, h, text, face=WASH_GRAY, edge=INK2, size=9, weight="normal"):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.004,rounding_size=0.012",
                                facecolor=face, edgecolor=edge, linewidth=1))
    ax.text(x, y, text, ha="center", va="center", fontsize=size, color=INK, weight=weight, linespacing=1.4)


def _arrow(ax, a, b, colour=INK2, rad=0.0, width=1.4):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", color=colour, linewidth=width, mutation_scale=11,
                                                     connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=0))


def _span(d):
    t = pd.to_datetime(d["utc"])
    return date_span(t.min(), t.max())


def fig_money_loop(out_dir):
    src = HERE / "google_loop_transfers_2026-11-28.csv"
    t = pd.read_csv(src)
    leg = {k: v for k, v in t.groupby("leg")}
    need = ["0 eth_to_bridge", "1 bridge_in", "2 to_intermediary", "3 to_proxy", "4 back_to_funder", "5 bridge_out", "6 bridge_to_eth"]
    missing = [k for k in need if k not in leg]
    if missing:
        raise SystemExit(f"legs missing from {src.name}: {missing}")
    dec = {k: v[pd.to_datetime(v["utc"]) < pd.Timestamp("2026-01-01")] for k, v in leg.items()}
    late = leg["4 back_to_funder"][pd.to_datetime(leg["4 back_to_funder"]["utc"]) >= pd.Timestamp("2026-01-01")]

    def lab(d, noun):
        n = len(d)
        return f"{n} {noun}{'s' if n != 1 else ''}\n${d['usd'].sum():,.0f}\n{_span(d)}"

    fig, ax = plt.subplots(figsize=(8, 4.0))
    ax.set_xlim(0, 1)
    ax.set_ylim(0.085, 1)
    ax.axis("off")
    xs, y, w, h = [0.105, 0.37, 0.635, 0.895], 0.60, 0.19, 0.19
    names = ["0xaf6c...\non Ethereum", "0xaf6c...\non Polygon\n(the funding wallet)", "0x3d83...\nintermediary, first\nactive Oct 13, 2025",
             "0xee50a31c...\nthe charged wallet's\nPolymarket account"]
    for x, n in zip(xs, names):
        last = x == xs[-1]
        _box(ax, x, y, w, h, n, face=WASH_ORANGE if last else WASH_GRAY, edge=ORANGE if last else INK2)
    # money in: left to right along the top
    ins = [(dec["0 eth_to_bridge"], "bridge transfer"), (dec["2 to_intermediary"], "transfer"), (dec["3 to_proxy"], "transfer")]
    for i, (d, noun) in enumerate(ins):
        _arrow(ax, (xs[i] + w / 2 + 0.006, y), (xs[i + 1] - w / 2 - 0.006, y), colour=BLUE)
        ax.text((xs[i] + xs[i + 1]) / 2, y + 0.23, lab(d, noun), ha="center", va="center", fontsize=8.5, color=INK, linespacing=1.4)
    # proceeds out: right to left underneath
    out_long, out_short = dec["4 back_to_funder"], dec["6 bridge_to_eth"]
    _arrow(ax, (xs[3], y - h / 2 - 0.012), (xs[1] + 0.03, y - h / 2 - 0.012), colour=ORANGE, rad=-0.30)
    _arrow(ax, (xs[1] - 0.03, y - h / 2 - 0.012), (xs[0], y - h / 2 - 0.012), colour=ORANGE, rad=-0.45)
    ax.text((xs[3] + xs[1]) / 2 + 0.015, 0.25, lab(out_long, "transfer"), ha="center", va="center", fontsize=8.5, color=INK, linespacing=1.4)
    ax.text((xs[1] + xs[0]) / 2 + 0.01, 0.30, lab(out_short, "bridge transfer"), ha="center", va="center", fontsize=8.5, color=INK, linespacing=1.4)
    # keys: what the two arrow colors mean
    ax.add_line(Line2D([0.0, 0.035], [0.975, 0.975], color=BLUE, linewidth=2.2))
    ax.text(0.045, 0.975, "money in, before and during the campaign", fontsize=9, color=INK, va="center")
    ax.add_line(Line2D([0.0, 0.035], [0.115, 0.115], color=ORANGE, linewidth=2.2))
    ax.text(0.045, 0.115, "proceeds out, after the markets settled", fontsize=9, color=INK, va="center")
    if len(late):
        ax.text(1.0, 0.115, f"A further ${late['usd'].sum():,.0f} took the same way back on {_span(late)}.",
                ha="right", va="center", fontsize=8.5, color=INK2)
    bottom = add_source(fig, "Source: phase2/google_loop_transfers_2026-11-28.csv (USDC token transfers from Etherscan; each row "
                             "carries its transaction hash). Amounts are summed from the table.")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=bottom + 0.01)
    path = Path(out_dir) / "fig6_money_loop.png"
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}: " + "; ".join(f"{k} n={len(v)} ${v['usd'].sum():,.2f}" for k, v in leg.items()), file=sys.stderr)


def fig_method(out_dir):
    n = json.loads((V4 / "report_numbers.json").read_text(encoding="utf-8"))

    def g(key):
        v = n
        for part in key.split("."):
            v = v[part] if isinstance(v, dict) and part in v else None
            if v is None:
                break
        if v is None:
            v = n.get(key)
        if v is None:
            raise SystemExit(f"report_numbers.json has no {key}")
        return v if isinstance(v, str) else f"{v:,}"

    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    top, mid, low = 0.86, 0.50, 0.14
    _box(ax, 0.13, top, 0.23, 0.18, "Polymarket Data API\nboth sides of every fill", weight="bold")
    _box(ax, 0.47, top, 0.27, 0.18, f"Tapes\n{g('tapes.fills')} rows\n{g('events.in_window')} events, {g('markets.in_window')} markets")
    _box(ax, 0.83, top, 0.27, 0.18, f"Books\none per wallet per event\n{g('end.books_all')} books")
    _arrow(ax, (0.245, top), (0.333, top))
    _arrow(ax, (0.606, top), (0.694, top))
    _box(ax, 0.165, mid, 0.30, 0.21, f"Stage 1: bet-shape score\n{g('end.ranked_books')} books ranked\nshown beside each wallet,\nnot used by the tiers",
         face=WASH_BLUE, edge=BLUE)
    _box(ax, 0.555, mid, 0.33, 0.21, f"Stage 2: five checks in order\non early money: how much,\nhow early, in what kind of event\n{g('tiers.wallets')} wallets",
         face=WASH_ORANGE, edge=ORANGE)
    _arrow(ax, (0.725, top - 0.095), (0.29, mid + 0.11), colour=BLUE)
    _arrow(ax, (0.83, top - 0.095), (0.66, mid + 0.11), colour=ORANGE)
    ax.text(0.865, mid, f"Inputs to stage 2:\nmarket clock (from the tapes)\npublic clock (sourced)\n{g('events.control')} control events\nmarket-maker tags, rebates",
            ha="center", va="center", fontsize=8.5, color=INK2, linespacing=1.45)
    _arrow(ax, (0.748, mid), (0.726, mid), colour=INK2, width=1.1)
    _box(ax, 0.42, low, 0.47, 0.17, f"Tiers\n{g('tiers.high')} High, {g('tiers.medium')} Medium, {g('tiers.low')} Low, {g('tiers.explained')} Explained",
         face=WASH_ORANGE, edge=ORANGE)
    _box(ax, 0.86, low, 0.25, 0.17, "Read by hand\nwallet profile, money trail,\ninnocent readings")
    _arrow(ax, (0.53, mid - 0.105), (0.46, low + 0.085), colour=ORANGE)
    _arrow(ax, (0.655, low), (0.735, low))
    bottom = add_source(fig, f"Source: data/v4/report_numbers.json, final run of {run_date(V4)}. A diagram of the pipeline; "
                             "box sizes carry no meaning.")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=bottom + 0.01)
    path = Path(out_dir) / "fig7_method.png"
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}", file=sys.stderr)


def main(out_dir=None):
    out_dir = Path(out_dir) if out_dir else ROOT / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)
    apply_style()
    fig_two_clocks(out_dir)
    fig_tier_counts(out_dir)
    fig_replay(out_dir)
    fig_money_loop(out_dir)
    fig_method(out_dir)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
