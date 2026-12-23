"""Small standalone SVG plots, with no font or plotting package dependencies."""

from html import escape

from controls import STRATEGIES, WINDOWS
from validate import read_rows

INK, GRAY, GRID = "#142d43", "#42596e", "#dbe4ec"
TEAL, ORANGE = "#00796e", "#bd4b1c"


class Plot:
    def __init__(self, title, subtitle):
        self.elements = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="880" height="480" '
            'viewBox="0 0 880 480" role="img">',
            f'<title>{escape(title)}</title><desc>{escape(subtitle)}</desc>',
            '<rect width="880" height="480" fill="white"/>',
            '<g font-family="DejaVu Sans, sans-serif">',
        ]
        self.text(32, 42, title, 24, INK, bold=True)
        self.text(32, 72, subtitle)

    def text(self, x, y, value, size=16, color=GRAY, anchor="start", bold=False):
        weight = 700 if bold else 400
        self.elements.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{escape(str(value))}</text>'
        )

    def line(self, x1, y1, x2, y2, color=GRID, width=1):
        self.elements.append(
            f'<path d="M{x1},{y1} L{x2},{y2}" stroke="{color}" stroke-width="{width}"/>'
        )

    def save(self, path):
        path.write_text("\n".join(self.elements + ["</g></svg>", ""]), encoding="utf-8", newline="\n")


def sizing(dest, mixed):
    plot = Plot("Outside volume ranged from 5% to 50% of internal volume",
                f"Each dot is one of {len(mixed):,} batches where a group member traded with both sets of makers.")
    plot.text(78, 116, "Outside quantity (base)", color=INK, bold=True)
    for n in range(0, 301, 50):
        y = 409 - .9 * n
        plot.line(78, y, 798, y)
        plot.text(65, y + 5, n, anchor="end")
    for n in range(0, 601, 100):
        x = 78 + 1.2 * n
        plot.line(x, 139, x, 409)
        plot.text(x, 432, n, anchor="middle")
    plot.text(438, 463, "Internal quantity (base)", color=INK, anchor="middle", bold=True)
    for rate in (.05, .50):
        y = 409 - 540 * rate
        plot.line(78, 409, 798, y, ORANGE, 2)
        plot.text(807, y + 5, f"{rate:.0%}", color=ORANGE, bold=True)
    for _, q, r in mixed:
        plot.elements.append(f'<circle cx="{78 + .12*q:.2f}" cy="{409 - .09*r:.2f}" '
                             f'r="2.5" fill="{TEAL}" opacity=".48"/>')
    plot.save(dest / "sizing.svg")


def coverage(dest, counts):
    plot = Plot("Timing of trades at the same prices",
                "Sep 24-27. A single outside batch must cover every price on the same taker side.")
    plot.text(32, 122, "Outside batch", color=INK, bold=True)
    for x, label, color in [(302, "Ten accounts", TEAL), (606, "Other takers", GRAY)]:
        plot.text(x, 122, label, color=color, bold=True)
    plot.line(32, 137, 848, 137)
    for i, (key, label) in enumerate([(500, "< 0.5 s before"), (1000, "< 1 s before"),
                                      (2000, "< 2 s before"), ("prior", "< 2.5 s before"),
                                      ("future", "< 2.5 s after")]):
        y = 169 + 54 * i
        plot.text(32, y + 6, label, 17, INK)
        if key == "future":
            plot.line(32, y - 27, 848, y - 27)
        for x, cohort, color in [(302, "members", TEAL), (606, "others", GRAY)]:
            row = counts["late", cohort, "multi"]
            rate = row[key] / row["total"]
            plot.line(x, y, x + 158, y, GRID, 17)
            plot.line(x, y, x + 158 * rate, y, color, 17)
            plot.text(x + 237, y + 5, f"{rate:.2%}", 15, color, "end", bold=True)
    n = counts["late", "members", "multi"]["total"]
    m = counts["late", "others", "multi"]["total"]
    plot.text(32, 454, f"The ten accounts took at multiple prices in {n:,} batches. Other takers did so in {m:,}.")
    plot.save(dest / "coverage.svg")


def permutations(dest):
    results = read_rows(dest, "permutations")
    labels = {
        "episode_side": "Episode",
        "episode_side_taker": "Episode and taker",
        "five_minutes_side": "Five-minute interval",
        "hour_side_taker_maker": "Hour, taker and maker",
    }
    plot = Plot("Unmatched volume after shuffling trade sizes",
                "Sep 24-27. Bars show the middle 95% of the simulations. Dots mark the medians.")

    def point(share):
        return 263 + 3850 * float(share)

    plot.text(32, 124, "Held fixed with side", color=INK, bold=True)
    observed = float(results[0]["observed"])
    x = point(observed)
    plot.line(x, 137, x, 382, ORANGE, 2)
    plot.text(x, 124, f"Observed {observed:.2%}", 15, ORANGE, "middle", bold=True)
    for i in range(0, 15, 2):
        x = point(i / 100)
        plot.line(x, 137, x, 382)
        plot.text(x, 407, f"{i}%", 15, anchor="middle")
    for idx, row in enumerate(results):
        y = 169 + 61 * idx
        plot.text(32, y + 5, labels[row["strata"]], color=INK)
        plot.line(point(row["q025"]), y, point(row["q975"]), y, TEAL, 8)
        x = point(row["median"])
        plot.elements.append(f'<circle cx="{x}" cy="{y}" r="7" fill="{INK}"/>')
        plot.text(point(row["q975"]) + 12, y + 5, f'{float(row["median"]):.2%}', 15, INK)
    plot.text(32, 454, "Each shuffle reassigns sizes among fills with the same taker side and the listed attributes.")
    plot.save(dest / "permutations.svg")


def comparison(dest):
    rows = read_rows(dest, "control_sensitivity")
    by_key = {(r["strategy"], int(r["window_ms"])): r for r in rows}
    plot = Plot("Earlier price matches, group minus controls",
                "Percentage point gap by lookback period, September 24-27. Each row uses fixed pairs.")
    plot.text(32, 123, "Match rule", bold=True)
    plot.text(233, 123, "Pairs", anchor="end", bold=True)
    for i, ms in enumerate(WINDOWS):
        plot.text(310 + 116*i, 123, f"{ms / 1000:g} s", anchor="middle", bold=True)
    labels = ("Nearest in time", "Similar size/activity", "Within 5 minutes", "Wider limits", "No overlap")
    for j, (key, label) in enumerate(zip(STRATEGIES, labels, strict=True)):
        y = 163 + 55*j
        plot.text(32, y + 5, label, 15, INK)
        plot.text(233, y + 5, by_key[key, 2500]["pairs"], 15, INK, "end")
        for i, ms in enumerate(WINDOWS):
            gap = float(by_key[key, ms]["prior_gap_pp"])
            x = 310 + i * 116
            plot.elements.append(f'<rect x="{x-55}" y="{y-24}" width="110" height="48" '
                                 f'fill="{TEAL}" opacity="{abs(gap) / 100:.3f}"/>')
            plot.text(x, y + 6, f"{gap:.2f}", 17, "white" if gap > 70 else INK, "middle", True)
    plot.text(32, 451, "No overlap keeps all batch times at least 10 seconds apart.")
    plot.save(dest / "comparison.svg")


def allocation_chart(dest):
    rows = read_rows(dest, "allocations")
    plot = Plot("How often did the quantity split repeat?",
                "Sep 24-27. Both batches must use identical prices and have similar shares by price.")
    for i, (label, key) in enumerate([("Within 1%", "within_1pct"), ("Within 0.1%", "within_0_1pct")]):
        color = (TEAL, ORANGE)[i]
        plot.text(270 + i * 190, 118, label, 16, color, bold=True)
        groups = (("outside_only", "Only outside makers"), ("mixed", "Both kinds of maker"),
                  ("other_takers", "Other takers"))
        for j, (group, name) in enumerate(groups):
            data = [r for r in rows if r["period"] == "late" and r["group"] == group]
            n = sum(r[key] == "True" for r in data)
            y = 162 + j * 94 + 26 * i
            if i == 0:
                plot.text(32, y + 18, name, 16, INK)
            plot.line(240, y, 653, y, GRID, 17)
            plot.line(240, y, 240 + 413 * n / len(data), y, color, 17)
            plot.text(673, y + 5, f"{n}/{len(data)} ({n/len(data):.1%})", 15, color, bold=True)
    plot.text(32, 426, "The first two rows cover the ten accounts. The last excludes all ten from both sides.")
    plot.text(32, 452, "Only multi-price batches with a prior price match within 2.5 seconds enter this chart.")
    plot.save(dest / "allocations.svg")


def draw(dest, mixed, counts):
    sizing(dest, mixed)
    coverage(dest, counts)
    permutations(dest)
    comparison(dest)
    allocation_chart(dest)
