"""Reproduce the investigation from the original issue #1236 CSV (Python 3.12)."""

import argparse
import csv
import hashlib
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

from figures import draw

SHA256 = "4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414"
START = datetime(2026, 9, 21)
DAY = 86_400_000
SPLIT = 3 * DAY
WINDOW = 2500


class Fill(NamedTuple):
    line: int
    ms: int
    price: int  # 0.0001 quote per base
    qty: int  # signed taker change in tenths of a base unit
    taker: int
    maker: int


def read_tape(path):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA256:
            raise ValueError("Expected the unmodified issue #1236 CSV. See README.md.")
    tape = []
    with path.open(newline="") as f:
        rows = csv.reader(f)
        next(rows)
        for line, (stamp, price, size, side, taker, maker) in enumerate(rows, 2):
            delta = datetime.fromisoformat(stamp) - START
            ms = delta // timedelta(milliseconds=1)
            p, q = Decimal(price) * 10000, Decimal(size) * 10
            if (not stamp.endswith("0000") or ms < 0 or ms >= 7 * DAY
                    or (tape and ms < tape[-1].ms) or side not in ("BUY", "SELL")
                    or p != int(p) or q != int(q) or min(p, q) <= 0):
                raise ValueError(f"Unexpected data at line {line}")
            tape.append(Fill(line, ms, int(p), int(q) if side == "BUY" else -int(q),
                             int(taker), int(maker)))
    return tape


def batches(tape):
    # Rows for one taker need not be contiguous inside a timestamp.
    for _, rows in groupby(tape, key=lambda x: x.ms):
        groups = defaultdict(list)
        for x in rows:
            groups[x.taker, x.qty > 0].append(x)
        yield from groups.values()


def screen(groups, minimum=3, share=0.5):
    """Return both directions' evidence for every sufficiently active unordered pair."""
    counts = Counter()
    floors = defaultdict(lambda: 1.0)
    for group in groups:
        if group[0].ms >= SPLIT:
            break
        sizes = Counter()
        for x in group:
            sizes[x.maker] += abs(x.qty)
        if len(sizes) < 2:
            continue
        total = sizes.total()
        for maker, qty in sizes.items():
            edge = group[0].taker, maker
            counts[edge] += 1
            floors[edge] = min(floors[edge], qty / total)

    eligible = []
    members = set()
    for (a, b), n in sorted(counts.items()):
        if a < b and min(n, counts[b, a]) >= minimum:
            floor = min(floors[a, b], floors[b, a])
            selected = floor >= share
            eligible.append((a, b, n, counts[b, a], floor, selected))
            if selected:
                members.update((a, b))
    return eligible, members


def references(groups, members, direction):
    """Closest distinct-time batch covering all prices, with member rows removed."""
    index = defaultdict(deque)
    matches = {}
    for group in groups if direction == 1 else reversed(groups):
        first = group[0]
        side = first.qty > 0
        prices = {x.price for x in group}
        # A superset must contain the lowest price. Index references at every level.
        candidates = index[side, min(prices)]
        while candidates and direction * (first.ms - candidates[0][0]) >= WINDOW:
            candidates.popleft()
        for ms, taker, levels, lines in reversed(candidates):
            if ms != first.ms and taker != first.taker and prices <= levels:
                matches[first.line] = (abs(first.ms - ms), lines)
                break
        if first.taker not in members:
            outside = [x for x in group if x.maker not in members]
            levels = {x.price for x in outside}
            entry = (first.ms, first.taker, levels, tuple(x.line for x in outside))
            for p in levels:
                index[side, p].append(entry)
    return matches


def triangles(tape):
    """Every combination of three rows forming a directed cycle at one price in <=5 s."""
    recent = defaultdict(deque)
    for x in tape:
        seller, buyer = (x.maker, x.taker) if x.qty > 0 else (x.taker, x.maker)
        history = recent[x.price]
        while history and x.ms - history[0][0].ms > 5000:
            history.popleft()
        # The two earlier edges must connect buyer -> third -> seller in either order.
        starts, ends = defaultdict(list), defaultdict(list)
        for y, a, b in history:
            if a == buyer and b not in (seller, buyer):
                starts[b].append(y)
            if b == seller and a not in (seller, buyer):
                ends[a].append(y)
        for third in sorted(starts.keys() & ends.keys()):
            for y in starts[third]:
                for z in ends[third]:
                    yield tuple(sorted((y, z, x)))
        history.append((x, seller, buyer))


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns.split())
        writer.writerows(rows)


def lines(values):
    return " ".join(map(str, values))


def base(tenths):
    return f"{tenths / 10:.1f}"


def timestamp(ms):
    return (START + timedelta(milliseconds=ms)).isoformat(timespec="milliseconds")


def in_band(inside, outside):
    return 0 < outside * 2 <= inside <= outside * 20


def split_volume(group, members):
    internal = [x for x in group if x.maker in members]
    inside = sum(abs(x.qty) for x in internal)
    outside = sum(abs(x.qty) for x in group) - inside
    return internal, inside, outside


def investigate(groups, members, out):
    before = references(groups, members, 1)
    after = references(groups, members, -1)
    counts = defaultdict(Counter)
    evidence, mixed = [], []
    for group in groups:
        first = group[0]
        cohort = "members" if first.taker in members else "others"
        period = "early" if first.ms < SPLIT else "late"
        prices = sorted({x.price for x in group})
        prior, source = before.get(first.line, (None, ()))
        future, _ = after.get(first.line, (None, ()))
        for scope in ("all", "multi" if len(prices) > 1 else "single"):
            c = counts[period, cohort, scope]
            c["total"] += 1
            c["prior"] += prior is not None
            c["future"] += future is not None
            for limit in (500, 1000, 2000):
                c[limit] += prior is not None and prior < limit
        if first.taker not in members:
            continue
        internal, inside, outside = split_volume(group, members)
        if inside and outside:
            mixed.append((first.ms, inside, outside))
        evidence.append((timestamp(first.ms), first.taker, "BUY" if first.qty > 0 else "SELL",
                         lines(x.line for x in group), lines(x.line for x in internal),
                         lines(x.maker for x in internal), base(inside), base(outside),
                         f"{outside / inside:.6f}" if inside and outside else None,
                         lines(f"{p / 10000:.4f}" for p in prices), prior, lines(source), future))
    write_csv(out / "batches.csv",
              "time_exchange taker side lines internal_lines internal_makers internal_base "
              "outside_base outside_over_internal prices prior_ms prior_lines future_ms", evidence)
    write_csv(out / "coverage.csv",
              "period takers prices batches prior_lt500 prior_lt1000 prior_lt2000 prior_lt2500 future_lt2500",
              [(*key, c["total"], c[500], c[1000], c[2000], c["prior"], c["future"])
               for key, c in sorted(counts.items())])
    return mixed, counts


def summarize(tape, members, out):
    stats = defaultdict(Counter)
    accounts = set()
    for x in tape:
        accounts.update((x.taker, x.maker))
        if x.taker in members:
            stats[x.taker]["taker"] += 1
        for a, b, qty in ((x.taker, x.maker, x.qty), (x.maker, x.taker, -x.qty)):
            if a in members:
                key = "internal" if b in members else "external"
                stats[a][key] += abs(qty)
                stats[a][key + "_net"] += qty
    write_csv(out / "accounts.csv",
              "account taker_rows internal_base external_base internal_net external_net net_base",
              [(a, c["taker"], base(c["internal"]), base(c["external"]), base(c["internal_net"]),
                base(c["external_net"]), base(c["internal_net"] + c["external_net"]))
               for a, c in sorted(stats.items())])

    internal = [x for x in tape if x.taker in members and x.maker in members]
    external = [x for x in tape if (x.taker in members) != (x.maker in members)]
    print(f"{len(tape)} rows, {len(accounts)} accounts, {sum(x.taker == x.maker for x in tape)} self")
    for name, rows in [("market", tape), ("internal", internal), ("external", external)]:
        qty = sum(abs(x.qty) for x in rows)
        quote = sum(abs(x.qty) * x.price for x in rows)
        print(name, len(rows), base(qty), f"{quote / 100000:.5f}")


def write_triangles(tape, members, out):
    cycles = []
    for trio in triangles(tape):
        ids = {x.taker for x in trio} | {x.maker for x in trio}
        sizes = [abs(x.qty) for x in trio]
        cycles.append((lines(x.line for x in trio), lines(sorted(ids)), ids <= members,
                       len({x.ms for x in trio}), trio[-1].ms - trio[0].ms,
                       f"{trio[0].price / 10000:.4f}", lines(base(n) for n in sizes),
                       base(max(sizes) - min(sizes))))
    write_csv(out / "triangles.csv",
              "lines accounts all_members timestamps span_ms price base_sizes range_base", cycles)


def run(path, dest):
    tape = read_tape(path)
    groups = list(batches(tape))
    out = dest / "findings"
    out.mkdir(parents=True, exist_ok=True)
    pairs, members = screen(groups)
    write_csv(out / "pairs.csv", "a b a_takes_b b_takes_a minimum_maker_share selected",
              [(a, b, n, m, f"{floor:.8f}", flag) for a, b, n, m, floor, flag in pairs])
    summarize(tape, members, out)
    write_triangles(tape, members, out)
    mixed, counts = investigate(groups, members, out)
    for period, start, end in [("early", 0, SPLIT), ("late", SPLIT, 7 * DAY)]:
        data = [x for x in mixed if start <= x[0] < end]
        ratios = [r / q for _, q, r in data]
        print(period, len(data), min(ratios), max(ratios),
              "in band", sum(in_band(q, r) for _, q, r in data), "internal base",
              base(sum(q for _, q, _ in data)))
    draw(dest, mixed, counts)

    for n, threshold in [(3, 0.5), (5, 0.5), (3, 2/3)]:
        selected = [(a, b) for a, b, ab, ba, floor, _ in pairs
                    if min(ab, ba) >= n and floor >= threshold]
        print("minimum", n, "share", threshold, "pairs", len(selected),
              "accounts", sorted({a for pair in selected for a in pair}))

    # Any identical rows are in the same batch. Ignore only the source line number.
    distinct = [list({x[1:]: x for x in group}.values()) for group in groups]
    eligible, ids = screen(distinct)
    sizes = []
    for group in distinct:
        if group[0].taker in ids:
            _, q, r = split_volume(group, ids)
            if q and r:
                sizes.append(in_band(q, r))
    print("excess repeats", len(tape) - sum(map(len, distinct)))
    print("deduplicated pairs", sum(x[-1] for x in eligible), "accounts", sorted(ids),
          "mixed in band", sum(sizes), "/", len(sizes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    run(args.csv, args.out)
