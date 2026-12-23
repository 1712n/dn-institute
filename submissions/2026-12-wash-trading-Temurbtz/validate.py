"""Reconcile the generated evidence and compare it with a clean run."""

import csv
import re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

from tape import base, timestamp

TABLES = """accounts allocations batches bilateral cases cashflows control_balance
control_sensitivity control_support controls coverage episodes pair_screen pairs
permutations reversals roles selection timing triangles""".split()
CHARTS = ("coverage", "permutations", "sizing", "comparison", "allocations")


def read_rows(directory, name):
    with (directory / "findings" / f"{name}.csv").open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        if not rows or any(None in x or None in x.values() for x in rows):
            raise ValueError(f"Empty or malformed {name}.csv")
        return rows


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compare_outputs(fresh, target):
    """Compare files by content. Never repair a missing or stale submission during --check."""
    expected = {Path("REPORT.md"), *(Path(n + ".svg") for n in CHARTS),
                *(Path("findings", n + ".csv") for n in TABLES)}
    problems = []
    for path in sorted(expected):
        if not (fresh / path).is_file():
            problems.append(f"not generated: {path}")
        elif not (target / path).is_file():
            problems.append(f"missing: {path}")
        elif (fresh / path).read_bytes() != (target / path).read_bytes():
            problems.append(f"changed: {path}")
    for pattern in ("findings/*.csv", "*.svg"):
        for path in target.glob(pattern):
            if path.relative_to(target) not in expected:
                problems.append(f"unexpected: {path.name}")
    if problems:
        raise ValueError("Validation failed\n" + "\n".join(problems))
    print(f"Verified {len(expected)} files byte for byte in {target}")


def validate_outputs(dest, tape, members, pair):
    """Independent checks using source lines, including accounting for both sides."""
    for name in TABLES:
        read_rows(dest, name)
    for name in CHARTS:
        root = ElementTree.parse(dest / (name + ".svg")).getroot()
        require(root.tag == "{http://www.w3.org/2000/svg}svg" and len(root), f"Invalid {name}.svg")
    text = (dest / "REPORT.md").read_text(encoding="utf-8")
    for link in re.findall(r'\]\(([^)]+)\)', text):
        if not link.startswith("https://"):
            require((dest / link).is_file(), f"Broken report link: {link}")

    def fills(indices):
        numbers = [int(i) for i in indices.split()]
        require(numbers and all(2 <= i <= len(tape) + 1 for i in numbers),
                f"Invalid source lines: {indices}")
        return [tape[i - 2] for i in numbers]

    taker_lines = []
    for row in read_rows(dest, "batches"):
        group, source = fills(row["lines"]), fills(row["prior_lines"])
        x = group[0]
        taker_lines.extend(y.line for y in group)
        require(all(y.ms == x.ms and y.taker == x.taker and (y.qty > 0) == (x.qty > 0)
                    for y in group), f"Invalid batch at {x.line}")
        lag = x.ms - source[0].ms
        require(0 < lag < 2500 and lag == int(row["prior_ms"]) and
                all(y.ms == source[0].ms and y.taker == source[0].taker and
                    y.taker not in members and y.maker not in members and
                    (x.qty > 0) == (y.qty > 0) for y in source)
                and {y.price for y in group} <= {y.price for y in source},
                f"Invalid price reference at {x.line}")
    require(sorted(taker_lines) == [x.line for x in tape if x.taker in members],
            "Missing or duplicated member taker lines")

    internal = [x.line for x in tape if x.taker in members and x.maker in members]
    covered = []
    for row in read_rows(dest, "episodes"):
        block = fills(row["lines"])
        net = Counter()
        counts = Counter()
        for x in block:
            direction = 1 if x.qty > 0 else -1
            counts[x.taker] += direction
            counts[x.maker] -= direction
            require(any(counts.values()) == (x.line != block[-1].line), "Episode boundary mismatch")
            net[x.taker] += x.qty
            net[x.maker] -= x.qty
            covered.append(x.line)
        require(base(sum(abs(q) for q in net.values()) // 2) == row["unmatched_base"] and
                base(sum(abs(x.qty) for x in block)) == row["gross_base"], "Episode totals disagree")
    require(covered == internal, "Episode coverage mismatch")

    reversals = read_rows(dest, "reversals")
    timing = read_rows(dest, "timing")
    bilateral = [x for x in tape if x.taker in pair and x.maker in pair]
    require(len(bilateral) == 2 * len(reversals) == 2 * len(timing), "Incomplete reversals")
    for row, clock, x, y in zip(reversals, timing, bilateral[::2], bilateral[1::2]):
        require(abs(x.qty) == abs(y.qty) and (x.taker == y.taker) == (x.qty * y.qty < 0)
                and row["base"] == base(abs(x.qty)) and row["start"] == timestamp(x.ms),
                "Reversal mismatch")
        for side, leg in [("first", x), ("second", y)]:
            ref = fills(clock[side + "_reference"])[0]
            require(str(leg.line) == row[side + "_line"] == clock[side + "_line"]
                    and (leg.ms, leg.price, leg.qty > 0) == (ref.ms, ref.price, ref.qty > 0)
                    and not pair.intersection((ref.taker, ref.maker)), "Pair reference mismatch")

    for row in read_rows(dest, "cashflows"):
        if row["sample"] != "all":
            continue
        ids = members if row["cohort"] == "members" else pair
        external = [x for x in tape if (x.taker in ids) != (x.maker in ids)]
        exposure = [x.qty if x.taker in ids else -x.qty for x in external]
        cash = -sum(q * x.price for q, x in zip(exposure, external))
        require(base(sum(exposure)) == row["net_base"] and
                f"{cash / 100000:.5f}" == row["pre_fee_cash"], "External cash mismatch")
