"""Build the case register and render the Markdown from the source and findings."""

from pathlib import Path

from flow import transfer
from tape import base, lines, write_csv
from validate import read_rows, require


def case_register(out, tape, members, pair, bilateral, market):
    # Dispositions are analyst judgments. Never attach one to an unexpected screen result.
    require(pair == {58, 8240} and members == {248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189},
            "Case membership changed. Revisit the dispositions.")
    rows = []
    for label, ids, signal, alternative, action, source in [
        ("A", members, "Low residual inventory and repeated price allocations",
         "Shared inventory management or simulated fills", "Reconcile exchange sequences and order origins", "batches.csv"),
        ("B", pair, "Exact reversals with consistent taker order",
         "Scheduled test or inserted trades", "Check parent orders, routing and common control", "reversals.csv"),
    ]:
        fills = [x for x in tape if x.taker in ids and x.maker in ids]
        qty = sum(abs(x.qty) for x in fills)
        quote = sum(abs(x.qty) * x.price for x in fills)
        rows.append((label, "escalate", lines(sorted(ids)), len(fills), base(qty),
                     f"{quote / 100000:.5f}", f"{qty/market:.9f}", signal, alternative, action, source))
    for row, ids, alternative in zip(bilateral[1:3], [(5487, 10416), (544, 3892)],
                                     ["Small repeated taker orders", "Standard maker lot across many peers"],
                                     strict=True):
        require((int(row["a"]), int(row["b"])) == ids, "Revisit comparison pairs")
        fills = [tape[int(i)-2] for i in row["lines"].split()]
        qty = sum(abs(x.qty) for x in fills)
        quote = sum(abs(x.qty) * x.price for x in fills)
        rows.append(("comparison", "defer pair escalation", lines(ids), len(fills), base(qty),
                     f"{quote / 100000:.5f}", f"{qty/market:.9f}", row["exact_returns"] + " exact offsets",
                     alternative, "Check concentration across counterparties", "bilateral.csv"))
    write_csv(out / "cases.csv", "case disposition accounts fills base quote market_base_share "
              "signal alternative next_check evidence", rows)


def write_report(dest, tape, members, pair, repeats, distinct_in_band):
    def read(name):
        return read_rows(dest, name)

    def take(name, **keys):
        return [r for r in read(name) if all(r[k] == v for k, v in keys.items())]

    def one(name, **keys):
        result, = take(name, **keys)
        return result

    market = sum(abs(x.qty) for x in tape)
    bilateral = read("bilateral")
    case_register(dest / "findings", tape, members, pair, bilateral, market)
    a, b, *_ = read("cases")
    reviewed = float(a["base"]) + float(b["base"])
    batches = read("batches")
    mixed = [r for r in batches if r["outside_over_internal"]]
    isolated = [r for r in batches if r["lines"] == r["internal_lines"]]
    require(len(isolated) + len(mixed) == int(a["fills"]), "Expected one internal fill per batch")
    ratios = [float(r["outside_base"]) / float(r["internal_base"])
              for r in mixed if r["time_exchange"] >= "2026-09-24"]
    coverage = take("coverage", takers="members", prices="multi")
    selections = read("selection")
    episodes = read("episodes")
    late = [r for r in episodes if r["start"] >= "2026-09-24"]
    offset_example = one("episodes", lines="15766 15855 15858")
    stats = read("permutations")
    sums = [sum(round(float(r[k])*10) for r in late) for k in ("gross_base", "unmatched_base")]
    require(all(abs(float(r["observed"]) - sums[1]/sums[0]) < 1e-8 for r in stats),
            "Permutation statistic disagrees with episodes")
    matches = {r["strategy"]: r for r in take("control_sensitivity", window_ms="2500")}
    balance = {r["group"]: r for r in read("control_balance")}
    cases = read("controls")
    support = read("control_support")
    require([r["case_line"] for r in support] == [r["case_line"] for r in cases] and
            all(r["nearest_line"] == c["control_line"] for r, c in zip(support, cases)),
            "Baseline matches disagree")
    for strategy, rec in matches.items():
        key = ("wider" if strategy == "recovered" else strategy) + "_line"
        chosen = [r[key] for r in support if r[key] and (strategy != "recovered" or not r["nearest_line"])]
        require(len(chosen) == len(set(chosen)) == int(rec["pairs"]), "Control count or reuse error")
        for side, column in [("cases", "case_prior"), ("controls", "control_prior")]:
            require(balance[strategy + "_" + side]["prior_lt2500"] == rec[column], "Hit count error")

    outside = take("allocations", period="late", group="outside_only")
    with_member = take("allocations", period="late", group="mixed")
    close = [r for r in outside if r["within_1pct"] == "True"]
    example = one("allocations", first_line="458724")
    example_lines = list(map(int, example["prior_lines"].split()))
    follower = one("batches", prior_lines=example["prior_lines"], taker="6435")
    require(len(close) == sum(r["base"] != r["prior_base"] for r in close), "Check total sizes")
    require(example["prior_lines"] == "458720 458721 458722 458723" and example["shared_makers"] == "0",
            "Check the four-level price example")
    triangle = one("triangles", lines="634850 634851 634854")
    cycle = [tape[int(line) - 2] for line in triangle["lines"].split()]
    require([transfer(x) for x in cycle] == [(4476, 9812), (10189, 4476), (9812, 10189)]
            and tape[634847 - 2].taker == 8671
            and [r["internal_lines"] for r in batches if r["prior_lines"] == "634847 634848 634849"]
            == triangle["lines"].split(), "Check the three-account cycle and its source")
    reversal = read("reversals")
    same = [r for r in reversal if r["first_taker"] == r["second_taker"]]
    switched = [r for r in reversal if r["first_taker"] != r["second_taker"]]
    require(all((r["first_side"], r["second_side"]) == ("BUY", "SELL") for r in same) and
            all((r["first_taker"], r["second_taker"]) == ("8240", "58") for r in switched),
            "Reversal order changed")
    timing = read("timing")
    delays = [r for r in timing if int(r["marks_apart"]) > 1]

    def near(prefix, seconds):
        return sum(bool(r[prefix]) and int(r[prefix]) <= seconds * 1000 for r in delays)

    def cash_row(label):
        row = one("cashflows", cohort=label, sample="all")
        require(float(row["net_base"]) == 0, "Pooled exposure changed")
        return " | ".join(f"{float(row[k]):+,.2f}" for k in ("pre_fee_cash", "taker_1bp", "both_1bp"))

    require(int(selections[0]["pairs"]) == sum(r["selected"] == "True" for r in read("pairs"))
            and all(r["accounts"] == a["accounts"] for r in selections[:7]),
            "Selection stability changed")
    require(len(mixed) == distinct_in_band and all(.05 <= float(r["outside_over_internal"]) <= .5 for r in mixed),
            "Recheck outside quantity limits")
    require(int(bilateral[0]["coincident"]) == len(timing) * 2 and all(r["prior_ms"] for r in batches) and
            all(r["first_reference"] and r["second_reference"] for r in timing), "Reference coverage changed")
    account = one("accounts", account="4476")
    dates = read("pair_screen")
    require(all((r["a"], r["b"]) == ("58", "8240") for r in dates), "Period leader changed")
    template = Path(__file__).with_name("report.md.in").read_text(encoding="utf-8")
    report = template.format(
        group_fills=int(a["fills"]), b=b, members=", ".join(a["accounts"].split()), market=market/10,
        executions=len(tape), accounts=len({v for x in tape for v in (x.maker, x.taker)}),
        self_matches=sum(x.maker == x.taker for x in tape), reviewed=reviewed,
        review_count=int(a["fills"]) + int(b["fills"]), share=reviewed*10/market,
        selection=selections, stricter=len(selections[7]["accounts"].split()), pairs=len(read("pairs")),
        g_base=float(a["base"]), p_base=float(b["base"]), repeats=repeats, mixed=len(mixed),
        isolated=len(isolated), late_mixed=len(ratios), low=min(ratios), high=max(ratios),
        max_net=max(abs(float(r["internal_net"])) / float(r["internal_base"]) for r in read("accounts")),
        account_volume=float(account["internal_base"]), internal=-float(account["internal_net"]),
        external=-float(account["external_net"]), triangle=triangle, cycles=len(read("triangles")),
        tied=len(take("triangles", timestamps="1")), span=int(triangle["span_ms"])/1000,
        batches=len(batches), multi=sum(int(r["batches"]) for r in coverage),
        future=sum(int(r["future_lt2500"]) for r in coverage),
        late_cases=len(cases), match=matches, profile=balance, example=example,
        example_start=example_lines[0], example_end=example_lines[-1],
        original=tape[example_lines[0]-2].taker, lag=int(example["lag_ms"])/1000,
        follower=follower["taker"], last_line=follower["lines"].split()[-1],
        mixed_fit=sum(r["within_1pct"] == "True" for r in with_member), mixed_n=len(with_member),
        short_gap=one("control_sensitivity", strategy="nearest", window_ms="500")["prior_gap_pp"],
        trio_sizes=", ".join(triangle["base_sizes"].split()), trio_lines=", ".join(triangle["lines"].split()),
        trials=int(stats[0]["trials"]), tail=float(stats[-1]["tail_fraction"]),
        adjusted=float(stats[-1]["bonferroni_4"]),
        distance=float(example["distance"]), close=len(close), outside=len(outside),
        no_overlap=sum(r["shared_makers"] == "0" for r in close),
        changed=sum(r["base"] != r["prior_base"] for r in close),
        strict=sum(r["within_0_1pct"] == "True" for r in close),
        episodes=len(episodes), late=len(late), gross=sums[0]/10, residual=sums[1]/10,
        offset_lines=", ".join(offset_example["lines"].split()), offset_example=offset_example,
        rate=sums[1]/sums[0], median=float(stats[0]["median"]), tight=float(stats[-1]["median"]),
        perm=stats, dates=dates, total_pairs=int(dates[0]["pairs"]), same=len(same), switched=len(switched),
        reversals=len(reversal), first=reversal[0], second=reversal[1],
        peer_count=len(bilateral)-1, peer_fills=sum(int(r["fills"]) for r in bilateral[1:]),
        peer_hits=sum(int(r["coincident"]) for r in bilateral[1:]),
        delayed=len(delays), next_mark=len(timing)-len(delays),
        offset=max(abs(int(r[k])) for r in timing for k in ("first_error_ms", "second_error_ms"))/1000,
        timing_table="\n".join(f"| {sec} s | " + " | ".join(str(near(key, sec)) for key in
                                ("skipped_same_ms", "close_same_ms", "skipped_opposite_ms", "close_opposite_ms"))
                                + " |" for sec in (5, 10, 15)),
        runner_share=float(bilateral[1]["exact_share"]), maker_share=float(bilateral[2]["exact_share"]),
        maker=one("roles", account="3892"), group_cash=cash_row("members"), pair_cash=cash_row("pair"),
        distinct_in_band=distinct_in_band, distinct=one("cashflows", cohort="members", sample="distinct"),
        fee=float(one("cashflows", cohort="members", sample="all")["break_even_bp"]))
    (dest / "REPORT.md").write_text(report, encoding="utf-8", newline="\n")
