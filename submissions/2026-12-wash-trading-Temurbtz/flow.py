"""Test whether offsetting trade counts also offset quantities."""

from collections import Counter, defaultdict
from itertools import groupby
from random import Random
from statistics import median, quantiles

from timing import outside_prints, write_timing
from tape import DAY, SPLIT, base, lines, timestamp, write_csv


def transfer(row):
    """Return the buyer and seller of base units."""
    return (row.taker, row.maker) if row.qty > 0 else (row.maker, row.taker)


def episodes(rows):
    """End a segment at the first return to zero net fill counts for everyone."""
    counts = Counter()
    block = []
    for row in rows:
        buyer, seller = transfer(row)
        counts[buyer] += 1
        counts[seller] -= 1
        block.append(row)
        if not any(counts.values()):
            yield block
            block = []
    # A trailing incomplete segment never counts as a return.


def imbalance(block):
    """Unmatched base quantity, counting each transfer once."""
    net = Counter()
    for row in block:
        buyer, seller = transfer(row)
        net[buyer] += abs(row.qty)
        net[seller] -= abs(row.qty)
    return sum(value for value in net.values() if value > 0)


def shuffle_sizes(blocks, key, trials=1999, seed=1236):
    """Keep all directed transfers and their order. Randomize quantities within strata."""
    strata = defaultdict(list)
    slots = {}
    edges, sizes = [], []
    for j, block in enumerate(blocks):
        for row in block:
            # Separate inventory for each account in each episode.
            buyer, seller = transfer(row)
            plus = slots.setdefault((j, buyer), len(slots))
            minus = slots.setdefault((j, seller), len(slots))
            edges.append((plus, minus))
            strata[key(j, row)].append(len(sizes))
            sizes.append(abs(row.qty))
    pools = [idx for idx in strata.values() if len({sizes[i] for i in idx}) > 1]

    def measure(amounts):
        net = [0] * len(slots)
        for (plus, minus), amount in zip(edges, amounts):
            net[plus] += amount
            net[minus] -= amount
        return sum(map(abs, net)) // 2

    actual = measure(sizes)
    rng = Random(seed)
    results = []
    permuted = sizes.copy()
    for _ in range(trials):
        for idx in pools:
            values = [sizes[i] for i in idx]
            rng.shuffle(values)
            for i, value in zip(idx, values):
                permuted[i] = value
        results.append(measure(permuted))
    return actual, sum(map(len, pools)), results


def analyze_episodes(internal, out):
    if len({x.ms for x in internal}) != len(internal):
        raise ValueError("Internal times tie. Resolve event ordering before testing.")
    blocks = list(episodes(internal))
    late = [b for b in blocks if b[0].ms >= SPLIT]
    if sum(map(len, blocks)) != len(internal) or sum(map(len, late)) != sum(
            x.ms >= SPLIT for x in internal):
        raise ValueError("Incomplete or split-spanning episode in the challenge data")
    evidence = []
    for b in blocks:
        gross = sum(abs(x.qty) for x in b)
        remaining = imbalance(b)
        evidence.append((timestamp(b[0].ms), timestamp(b[-1].ms), len(b),
                         base(gross), base(remaining), f"{remaining / gross:.8f}",
                         lines(x.line for x in b)))
    write_csv(out / "episodes.csv",
              "start end fills gross_base unmatched_base unmatched_share lines", evidence)

    strata = {
        "episode_side": lambda j, x: (j, x.qty > 0),
        "episode_side_taker": lambda j, x: (j, x.qty > 0, x.taker),
        "five_minutes_side": lambda j, x: (x.ms // 300_000, x.qty > 0),
        "hour_side_taker_maker": lambda j, x: (x.ms // 3_600_000, x.qty > 0, x.taker, x.maker),
    }
    gross = sum(abs(x.qty) for b in late for x in b)
    summary = []
    for label, key in strata.items():
        observed, movable, draws = shuffle_sizes(late, key)
        tails = sum(x <= observed for x in draws)
        cuts = quantiles(draws, n=40, method="inclusive")
        rates = [observed, cuts[0], median(draws), cuts[-1]]
        tail = (tails + 1) / (len(draws) + 1)
        summary.append((label, len(late), sum(map(len, late)), movable, len(draws),
                        *(f"{x / gross:.8f}" for x in rates), tails,
                        f"{tail:.6f}", f"{min(1, len(strata) * tail):.6f}"))
    write_csv(out / "permutations.csv",
              "strata episodes fills movable trials observed q025 median q975 at_or_below tail_fraction bonferroni_4",
              summary)


def pair_resets(rows):
    """Count exact quantity offsets when the two accounts' event counts balance."""
    events = count = net = gross = closed = exact = exact_qty = 0
    for _, tied in groupby(rows, key=lambda x: x.ms):
        directions = Counter()
        for row in tied:
            directions[transfer(row)] += abs(row.qty)
        if len(directions) != 1:
            return None  # Cannot order opposite transfers at one timestamp.
        (buyer, seller), size = next(iter(directions.items()))
        sign = 1 if buyer < seller else -1
        events += 1
        count += sign
        net += sign * size
        gross += size
        if count == 0:
            closed += 1
            if net == 0:
                exact += 1
                exact_qty += gross
            net = gross = 0
    return events, closed, exact, exact_qty


def bilateral_screen(tape, members, out, references):
    pairs = defaultdict(list)
    for x in tape:
        if x.taker not in members and x.maker not in members and x.taker != x.maker:
            pairs[tuple(sorted((x.taker, x.maker)))].append(x)
    # Reset per-pair counts at the split. The suffix cannot complete an earlier sequence.
    ranking = []
    samples = [("full", 0, 7 * DAY), ("through_24", 0, 4 * DAY), ("from_25", 4 * DAY, 7 * DAY)]
    for label, start, end in samples:
        leaders = []
        ambiguous = total = 0
        for ids, rows in pairs.items():
            selected = rows if label == "full" else [x for x in rows if start <= x.ms < end]
            if not selected:
                continue
            total += 1
            stats = pair_resets(selected)
            if stats is None:
                ambiguous += 1
            elif stats[2] >= 2:
                leaders.append((*ids, *stats))
        leaders.sort(key=lambda r: (-r[4], r[0], r[1]))
        ranking.append((label, total, ambiguous, len(leaders), *leaders[0][:2], leaders[0][4],
                        leaders[1][4]))
        if label == "full":
            full = leaders
    write_csv(out / "pair_screen.csv",
              "period pairs ambiguous repeated a b exact_returns runner_up", ranking)
    results = []
    for a, b, events, closed, exact, offset in full:
        rows = pairs[a, b]
        gross = sum(abs(x.qty) for x in rows)
        results.append((a, b, events, closed, exact, base(offset), base(gross),
                        f"{offset / gross:.8f}", lines(x.line for x in rows),
                        len(rows), sum(x.line in references for x in rows)))
    write_csv(out / "bilateral.csv",
              "a b events count_returns exact_returns exact_base gross_base exact_share lines fills coincident", results)

    profiles(tape, results[:3], out)
    a, b = results[0][:2]
    write_reversals(pairs[a, b], results[0][4], out)
    return {a, b}


def profiles(tape, leaders, out):
    # Compare the most frequent case to the next two by the same rule.
    review = {account for row in leaders for account in row[:2]}
    peers = defaultdict(set)
    size_peers = defaultdict(set)
    sizes = defaultdict(Counter)
    taking = Counter()
    for x in tape:
        for a, b in ((x.taker, x.maker), (x.maker, x.taker)):
            if a in review:
                peers[a].add(b)
                sizes[a][abs(x.qty)] += 1
                size_peers[a, abs(x.qty)].add(b)
                taking[a] += a == x.taker
    write_csv(out / "roles.csv", "account peers fills taker_fills modal_base modal_fills modal_peers",
              [(a, len(peers[a]), sizes[a].total(), taking[a], base(q), n, len(size_peers[a, q]))
               for a in sorted(review) for q, n in sizes[a].most_common(1)])


def write_reversals(rows, exact, out):
    if len(rows) != 2 * exact:
        raise ValueError("The leading pair cannot be represented as two-fill reversals")
    evidence = []
    for x, y in zip(rows[::2], rows[1::2]):
        if abs(x.qty) != abs(y.qty) or transfer(x) != transfer(y)[::-1]:
            raise ValueError("Invalid two-fill reversal")
        evidence.append((x.line, y.line, timestamp(x.ms), timestamp(y.ms), base(abs(x.qty)),
                         x.taker, y.taker, "BUY" if x.qty > 0 else "SELL",
                         "BUY" if y.qty > 0 else "SELL"))
    write_csv(out / "reversals.csv",
              "first_line second_line start end base first_taker second_taker first_side second_side",
              evidence)


def ledger(tape, ids):
    """Pool members only as a scenario. Amounts are tenths of base and 1e-5 quote."""
    net = cash = taker = maker = internal = 0
    for x in tape:
        taking = x.taker in ids
        making = x.maker in ids
        if not (taking or making):
            continue
        notional = abs(x.qty) * x.price
        taker += taking * notional
        maker += making * notional
        internal += (taking and making) * notional
        change = (taking - making) * x.qty
        net += change
        cash -= change * x.price
    return net, cash, taker, maker, internal


def analyze_flows(tape, members, distinct, out):
    analyze_episodes([x for x in tape if x.taker in members and x.maker in members], out)
    references = outside_prints(tape)
    pair = bilateral_screen(tape, members, out, references)
    write_timing(tape, pair, out, references)
    rows = []
    for name, ids in [("members", members), ("pair", pair)]:
        for sample, data in [("all", tape), ("distinct", (x for group in distinct for x in group))]:
            net, cash, taker, maker, internal = ledger(data, ids)
            values = (internal, taker, maker, cash, cash - taker / 10000,
                      cash - (taker + maker) / 10000, cash - (taker - maker) / 10000)
            rows.append((name, sample, base(net), *(f"{v / 100000:.5f}" for v in values),
                         f"{10000 * cash / (taker + maker):.4f}" if net == 0 else None))
    write_csv(out / "cashflows.csv",
              "cohort sample net_base internal_quote taker_quote maker_quote pre_fee_cash "
              "taker_1bp both_1bp taker_1bp_maker_rebate_1bp break_even_bp", rows)
    return pair
