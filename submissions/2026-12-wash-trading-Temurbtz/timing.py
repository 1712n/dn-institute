"""Compare outside activity at the first missed and actual closing marks."""

from bisect import bisect_left
from collections import defaultdict
from itertools import groupby

from tape import timestamp, write_csv

STEP = 300_000


def mark(ms):
    return ((ms + STEP // 2) // STEP) * STEP


def distance(times, target):
    """Absolute milliseconds to the closest print on either side of the mark."""
    i = bisect_left(times, target)
    neighbors = times[max(0, i - 1):i + 1]
    return min((abs(t - target) for t in neighbors), default=None)


def outside_prints(tape):
    """First same-time, same-price and same-side fill sharing neither participant."""
    references = {}
    for _, rows in groupby(tape, key=lambda x: x.ms):
        at_level = defaultdict(list)
        for x in rows:
            at_level[x.price, x.qty > 0].append(x)
        for group in at_level.values():
            if len(group) == 1:
                continue
            for x in group:
                ids = (x.taker, x.maker)
                for y in group:
                    if y.taker not in ids and y.maker not in ids:
                        references[x.line] = y.line
                        break
    return references


def write_timing(tape, pair, out, references):
    # The bilateral screen already checks that these are two-fill reversals.
    mutual = [x for x in tape if x.taker in pair and x.maker in pair]
    if len(mutual) % 2 or len({mark(x.ms) for x in mutual}) != len(mutual):
        raise ValueError("Expected complete reversals with distinct five-minute marks")

    times = {True: [], False: []}
    for row in tape:
        if row.taker in pair or row.maker in pair:
            continue
        times[row.qty > 0].append(row.ms)

    records = []
    for first, second in zip(mutual[::2], mutual[1::2]):
        start, end = mark(first.ms), mark(second.ms)
        side = second.qty > 0
        same, opposite = times[side], times[not side]
        # One comparison per delayed reversal, even if it missed several marks.
        missed = start + STEP
        skipped = (distance(same, missed), distance(opposite, missed)) if missed < end else (None, None)
        records.append((first.line, second.line, timestamp(start), timestamp(end),
                        (end - start) // STEP, first.ms - start, second.ms - end,
                        references.get(first.line), references.get(second.line),
                        *skipped, distance(same, end), distance(opposite, end)))
    write_csv(out / "timing.csv",
              "first_line second_line first_mark second_mark marks_apart first_error_ms second_error_ms "
              "first_reference second_reference skipped_same_ms skipped_opposite_ms close_same_ms "
              "close_opposite_ms", records)
