"""Check support for the late multi-price batches before examining price matches."""

from bisect import bisect_left
from collections import defaultdict
from math import log, log1p, sqrt
from statistics import mean, median, variance
from typing import NamedTuple

from tape import DAY, SPLIT, base, timestamp, write_csv

WINDOWS = (500, 1000, 2000, 2500, 5000)
STRATEGIES = ("nearest", "similarity", "local", "wider", "separate")


class BatchInfo(NamedTuple):
    first_line: int
    ms: int
    qty: int
    activity: int
    levels: int
    buy: bool


def populations(groups, members, embargo):
    times = [g[0].ms for g in groups if g[0].taker not in members]
    cases = []
    pool = defaultdict(list)
    for group in groups:
        first = group[0]
        if first.ms < SPLIT:
            continue
        levels = len({x.price for x in group})
        if levels < 2:
            continue
        end = first.ms - embargo
        activity = bisect_left(times, end) - bisect_left(times, end - 60_000)
        item = BatchInfo(first.line, first.ms, sum(abs(x.qty) for x in group), activity,
                         levels, first.qty > 0)
        if first.taker in members:
            cases.append(item)
        elif all(x.maker not in members for x in group):
            pool[item.buy, levels].append(item)
    return cases, pool


def relative_gap(a, b):
    return (a - b) / max(a, b, 1)


def assign(cases, pool, strategy):
    """No price matches or reference identities enter selection."""
    span = {"local": 5, "wider": 60}.get(strategy, 30) * 60_000
    qty, activity = (2, 3) if strategy == "wider" else (1.5, 2)
    gap = 10_000 if strategy == "separate" else 5_000
    used = set()
    reserved = []

    for case in cases:
        peers = pool[case.buy, case.levels]
        nearby = [x for x in peers if gap <= abs(x.ms - case.ms) <= span]
        sized = [x for x in nearby if max(x.qty, case.qty) <= qty * min(x.qty, case.qty)]
        active = [x for x in sized
                  if max(x.activity, case.activity) <= activity * min(x.activity, case.activity)]
        free = [x for x in active if x.first_line not in used]
        if strategy == "separate":
            # Disjoint +/-5s searches prevent reuse of any reference across pairs.
            free = [x for x in free if all(abs(x.ms - t) >= gap and abs(case.ms - t) >= gap
                                            for t in reserved)]

        def distance(x):
            score = 0
            if strategy == "similarity":
                score = relative_gap(x.qty, case.qty)**2 + relative_gap(x.activity, case.activity)**2
            return score, abs(x.ms - case.ms), x.first_line

        control = min(free, key=distance, default=None)
        if control:
            used.add(control.first_line)
            if strategy == "separate":
                reserved.extend((case.ms, control.ms))
        yield case, control, (len(nearby), len(sized), len(active), len(free))


def match_controls(groups, members):
    """Original chronological nearest-neighbor assignments without replacement."""
    for case, control, _ in assign(*populations(groups, members, 2500), "nearest"):
        yield (case.buy, case.levels), case, control


def lag(refs, item, limit=2500):
    hit = refs.get(item.first_line)
    return hit[0] if hit and hit[0] < limit else None


def sensitivity(name, pairs, before, after):
    """Drop both sides of a pairing if either batch occurred on an omitted date."""
    dates = {x.ms // DAY for pair in pairs for x in pair}
    cases, controls = zip(*pairs)
    for limit in WINDOWS:
        def hit(x, refs=before):
            return int(lag(refs, x, limit) is not None)

        counts = [sum(hit(x, refs) for x in items) for refs in (before, after)
                  for items in (cases, controls)]
        anchors = {before[x.first_line][1] for x in cases if hit(x)}
        differences = [hit(x) - hit(y) for x, y in pairs]
        gaps = []
        for day in sorted(dates):
            left = [d for (x, y), d in zip(pairs, differences)
                    if x.ms // DAY != day and y.ms // DAY != day]
            if left:
                gaps.append(100 * sum(left) / len(left))
        yield (name, limit, len(pairs), *counts, f"{100 * sum(differences) / len(pairs):.2f}",
               len(anchors), f"{min(gaps):.2f}" if gaps else None, f"{max(gaps):.2f}" if gaps else None)


def standardized_difference(cases, controls, value):
    """Difference in means divided by the pooled within-group sample SD."""
    if len(cases) < 2:
        return None
    left, right = ([value(item) for item in items] for items in (cases, controls))
    scale = sqrt((variance(left) + variance(right)) / 2)
    return f"{(mean(left) - mean(right)) / scale:.5f}" if scale else None


def write_controls(groups, members, before, after, out):
    def fields(item):
        if item is None:
            return (None,) * 6
        return (item.first_line, timestamp(item.ms), base(item.qty), item.activity,
                lag(before, item), lag(after, item))

    def profile(name, items, smd=(None, None)):
        if items:
            balance.append((name, len(items), sum(x.buy for x in items),
                            median(x.levels for x in items), median(x.qty for x in items) / 10,
                            median(x.activity for x in items),
                            sum(lag(before, x) is not None for x in items),
                            sum(lag(after, x) is not None for x in items), *smd))

    cases, pool = populations(groups, members, 2500)
    designs = {name: list(assign(cases, pool, name)) for name in STRATEGIES if name != "separate"}
    designs["separate"] = list(assign(*populations(groups, members, 5000), "separate"))
    baseline = designs["nearest"]
    write_csv(out / "controls.csv",
              "side levels case_line case_time case_base case_activity case_prior_ms case_future_ms "
              "control_line control_time control_base control_activity control_prior_ms control_future_ms",
              [("BUY" if x.buy else "SELL", x.levels, *fields(x), *fields(y)) for x, y, _ in baseline])

    support, balance, results = [], [], []
    missed = defaultdict(list)
    for i, (x, y, sizes) in enumerate(baseline):
        reason = "matched"
        if y is None:
            reason = ("time", "size", "activity", "used")[sizes.index(0)]
            missed[reason].append(x)
        controls = [designs[s][i][1] for s in STRATEGIES]
        support.append((x.first_line, *sizes, reason, *(v.first_line if v else None for v in controls)))
    write_csv(out / "control_support.csv",
              "case_line within_time within_size within_activity available status "
              + " ".join(s + "_line" for s in STRATEGIES), support)

    unmatched = {x.first_line for x, y, _ in baseline if y is None}
    profile("unmatched", [x for x in cases if x.first_line in unmatched])
    for reason, items in sorted(missed.items()):
        profile("unmatched_" + reason, items)
    profile("unresolved", [x for x, y, _ in designs["wider"] if y is None and x.first_line in unmatched])
    for name in (*STRATEGIES, "recovered"):
        data = designs["wider" if name == "recovered" else name]
        pairs = [(x, y) for x, y, _ in data if y and (name != "recovered" or x.first_line in unmatched)]
        if pairs:
            targets, controls = zip(*pairs)
            smd = (standardized_difference(targets, controls, lambda x: log(x.qty)),
                   standardized_difference(targets, controls, lambda x: log1p(x.activity)))
            profile(name + "_cases", targets, smd)
            profile(name + "_controls", controls)
            results.extend(sensitivity(name, pairs, before, after))
    write_csv(out / "control_balance.csv",
              "group batches buys median_levels median_base median_activity prior_lt2500 future_lt2500 log_base_smd log1p_activity_smd",
              balance)
    write_csv(out / "control_sensitivity.csv",
              "strategy window_ms pairs case_prior control_prior case_future control_future "
              "prior_gap_pp case_prior_sources omit_date_min_pp omit_date_max_pp", results)
