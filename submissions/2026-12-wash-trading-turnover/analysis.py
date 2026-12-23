"""Screen the tape for offsetting turnover and linked accounts, and write the findings files."""

import argparse
from collections import deque
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

import case_checks
import linked_orders


SOURCE_SHA256 = "4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414"
SOURCE_COLUMNS = [
    "time_exchange", "price", "base_amount", "taker_side",
    "user_taker_id", "user_maker_id",
]
MATCH_COLUMNS = ["time_ns", "signed_size", "tick", "peer", "csv_line"]
HORIZONS = (10, 60, 300, 330)
BASE_SCALE = 10
PRICE_SCALE = 10_000
QUOTE_SCALE = BASE_SCALE * PRICE_SCALE
MIN_FILLS = 20
CASE_ACCOUNTS = (2199, 367, 679)
CASE_PAIRS = ((58, 8240), (2199, 6233), (367, 6233), (679, 7936))
REFERENCE_GROUP = case_checks.GROUPS["Ten accounts"]
COPY_GROUP = (367, 1434, 3533)
MIRROR_PAIR = (3044, 10228)


def load_tape(path):
    with path.open("rb") as stream:
        fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
    if fingerprint != SOURCE_SHA256:
        raise ValueError(f"Unexpected file digest: {fingerprint}. See README.md.")

    tape = pd.read_csv(path, parse_dates=["time_exchange"])
    if list(tape) != SOURCE_COLUMNS or tape.isna().any().any():
        raise ValueError("Unexpected columns or missing input values")
    if not tape.taker_side.isin(("BUY", "SELL")).all():
        raise ValueError("Invalid aggressor side")
    if not tape.time_exchange.is_monotonic_increasing:
        raise ValueError("The source file is out of exchange-time order")
    tape["csv_line"] = np.arange(2, len(tape) + 2)
    tape["time_ns"] = tape.time_exchange.astype("int64")
    # Use integer units for quantities and prices so partial matches stay exact.
    for source, name, scale in (
        ("base_amount", "size", BASE_SCALE), ("price", "tick", PRICE_SCALE)
    ):
        scaled = tape[source] * scale
        integer = scaled.round()
        if not np.isclose(scaled, integer, rtol=0, atol=1e-7).all() or not (integer > 0).all():
            raise ValueError(f"Unexpected value grid or nonpositive {source}")
        tape[name] = integer.astype("int64")
    taker_buys = tape.taker_side.eq("BUY")
    tape["buyer"] = np.where(taker_buys, tape.user_taker_id, tape.user_maker_id)
    tape["seller"] = np.where(taker_buys, tape.user_maker_id, tape.user_taker_id)
    # Use the lower ID first so the same pair is counted once in either direction.
    tape["a"] = np.minimum(tape.buyer, tape.seller)
    tape["b"] = np.maximum(tape.buyer, tape.seller)
    tape["value"] = tape["size"] * tape.tick
    return tape


def measure_offsets(rows, seconds, *, allow_ties=True, details=None):
    """Use the oldest unmatched quantity on the other side of each fill."""
    horizon = seconds * 1_000_000_000
    pending = {1: deque(), -1: deque()}
    matched_units = 0
    matched_quote = 0
    net_cash = 0
    same_price_quote = 0
    same_peer_quote = 0
    same_fill_size_quote = 0
    quantity_time_ns = 0
    same_timestamp_quote = 0
    for now, signed_size, tick, peer, csv_line in rows:
        direction = 1 if signed_size > 0 else -1
        fill_size = abs(signed_size)
        remaining = fill_size
        opposing = pending[-direction]
        while opposing and now - opposing[0][0] > horizon:
            opposing.popleft()
        while remaining and opposing:
            open_time, open_remaining, open_tick, open_peer, open_line, open_size = opposing[0]
            delay = now - open_time
            if not allow_ties and delay == 0:
                break
            matched = min(open_remaining, remaining)
            both_legs_quote = matched * (open_tick + tick)
            cashflow = matched * direction * (open_tick - tick)
            matched_units += matched
            matched_quote += both_legs_quote
            net_cash += cashflow
            quantity_time_ns += matched * delay
            same_price_quote += both_legs_quote * (open_tick == tick)
            same_peer_quote += both_legs_quote * (open_peer == peer)
            same_fill_size_quote += both_legs_quote * (matched == open_size == fill_size)
            same_timestamp_quote += both_legs_quote * (delay == 0)
            if details is not None:
                details.append({
                    "open_csv_line": open_line, "close_csv_line": csv_line,
                    "open_side": "SELL" if direction == 1 else "BUY",
                    "open_peer": open_peer, "close_peer": peer,
                    "open_price": open_tick / PRICE_SCALE, "close_price": tick / PRICE_SCALE,
                    "delay_seconds": delay / 1e9, "matched_base": matched / BASE_SCALE,
                    "both_legs_quote": both_legs_quote / QUOTE_SCALE,
                    "cashflow_before_fees": cashflow / QUOTE_SCALE,
                })
            open_remaining -= matched
            remaining -= matched
            if open_remaining:
                opposing[0] = (open_time, open_remaining, open_tick, open_peer, open_line, open_size)
            else:
                opposing.popleft()
        if remaining:
            pending[direction].append((now, remaining, tick, peer, csv_line, fill_size))
    return {
        "matched_units": matched_units,
        "matched_value": matched_quote,
        "matched_cash": net_cash,
        "same_price_value": same_price_quote,
        "same_peer_value": same_peer_quote,
        "same_fill_size_value": same_fill_size_quote,
        "delay_unit_ns": quantity_time_ns,
        "tied_value": same_timestamp_quote,
    }


def ratio(numerator, denominator):
    return numerator / denominator if denominator else np.nan


def summarize(group, *, allow_ties=True, horizons=HORIZONS, detail_at=None):
    rows = list(group[MATCH_COLUMNS].itertuples(index=False, name=None))
    gross = int(group.value.sum())
    abs_size = int(group.signed_size.abs().sum())
    net = int(group.signed_size.sum())
    taker_quote = group.loc[group.is_taker, "value"].sum()
    net_cash = -sum(signed_size * tick for _, signed_size, tick, _, _ in rows)
    out = {
        "fills": len(group), "distinct_times": group.time_ns.nunique(),
        "counterparties": group.peer.nunique(),
        "active_hours": group.time_exchange.dt.floor("h").nunique(),
        "gross_quote": gross / QUOTE_SCALE, "gross_base": abs_size / BASE_SCALE,
        "net_base": net / BASE_SCALE,
        "net_cashflow_before_fees": net_cash / QUOTE_SCALE,
        "taker_quote_share": ratio(taker_quote, gross),
        "span_seconds": (rows[-1][0] - rows[0][0]) / 1e9,
        "first_time": group.time_exchange.iloc[0],
        "last_time": group.time_exchange.iloc[-1],
    }
    details = []
    for horizon in horizons:
        result = measure_offsets(
            rows, horizon, allow_ties=allow_ties,
            details=details if horizon == detail_at else None,
        )
        matched_value = result["matched_value"]
        matched_units = result["matched_units"]
        out.update({
            f"offset_quote_{horizon}s": matched_value / QUOTE_SCALE,
            f"offset_share_{horizon}s": ratio(matched_value, gross),
            f"offset_base_share_{horizon}s": ratio(2 * matched_units, abs_size),
            f"same_peer_share_{horizon}s": ratio(result["same_peer_value"], matched_value),
            f"same_price_share_{horizon}s": ratio(result["same_price_value"], matched_value),
            f"same_fill_size_share_{horizon}s": ratio(result["same_fill_size_value"], matched_value),
            f"tie_share_{horizon}s": ratio(result["tied_value"], matched_value),
            f"mean_delay_{horizon}s": ratio(result["delay_unit_ns"], matched_units * 1e9),
            f"offset_cashflow_{horizon}s": result["matched_cash"] / QUOTE_SCALE,
            f"offset_return_bps_{horizon}s": ratio(result["matched_cash"] * 10_000, matched_value),
        })
    return out, details


def make_legs(tape):
    fields = ["time_ns", "time_exchange", "csv_line", "tick", "value"]
    legs = []
    for own, peer, direction in (("buyer", "seller", 1), ("seller", "buyer", -1)):
        side = tape[fields].copy()
        side["account"] = tape[own]
        side["peer"] = tape[peer]
        side["signed_size"] = tape["size"] * direction
        side["is_taker"] = tape[own].eq(tape.user_taker_id)
        legs.append(side)
    return pd.concat(legs, ignore_index=True).sort_values(
        ["time_ns", "csv_line"], kind="stable", ignore_index=True
    )


def make_pairs(tape):
    return tape.assign(
        signed_size=np.where(tape.buyer.eq(tape.a), tape["size"], -tape["size"]),
        peer=tape.b, is_taker=tape.a.eq(tape.user_taker_id),
    )


def screen(groups, keys):
    results = []
    for ids, group in groups:
        if len(group) < MIN_FILLS:
            continue
        if not isinstance(ids, tuple):
            ids = (ids,)
        metrics, _ = summarize(group)
        if keys == ["a", "b"]:
            signed = group.signed_size.to_numpy()
            blocks = len(signed) // 2
            exact = np.count_nonzero(signed[:2 * blocks:2] == -signed[1:2 * blocks:2])
            metrics.update(clip_blocks=blocks, exact_reverse_blocks=exact,
                           exact_reverse_share=exact / blocks)
        results.append(dict(zip(keys, ids)) | metrics)
    return pd.DataFrame.from_records(results)


def peer_comparison(accounts):
    """Pick accounts with similar turnover and trading activity."""
    rows = []
    for case_id in CASE_ACCOUNTS:
        case = accounts.loc[accounts.account.eq(case_id)].iloc[0]
        candidates = accounts.loc[
            accounts.account.ne(case_id)
            & accounts.counterparties.ge(10)
            & accounts.taker_quote_share.ge(0.95)
            & accounts.gross_quote.between(case.gross_quote / 5, case.gross_quote * 5)
            & accounts.distinct_times.between(case.distinct_times / 5, case.distinct_times * 5)
        ].copy()
        candidates["distance"] = (
            np.log(candidates.gross_quote / case.gross_quote).abs()
            + np.log(candidates.distinct_times / case.distinct_times).abs()
            + np.log(candidates.active_hours / case.active_hours).abs()
        )
        closest = candidates.nsmallest(20, ["distance", "account"])
        for _, peer in closest.iterrows():
            rows.append({
                "case_account": case_id, "peer_account": int(peer.account),
                "distance": peer.distance, "gross_quote": peer.gross_quote,
                "distinct_times": peer.distinct_times, "active_hours": peer.active_hours,
                "taker_quote_share": peer.taker_quote_share,
                "offset_share_10s": peer.offset_share_10s,
                "offset_share_60s": peer.offset_share_60s,
                "offset_share_300s": peer.offset_share_300s,
                "same_peer_share_60s": peer.same_peer_share_60s,
                "offset_return_bps_60s": peer.offset_return_bps_60s,
            })
    return pd.DataFrame(rows)


def capacity(group):
    """Compare offsets across all trades with offsets within each counterparty."""
    unrestricted = measure_offsets(group[MATCH_COLUMNS].itertuples(index=False, name=None), 60)
    bilateral_units = sum(
        measure_offsets(peer[MATCH_COLUMNS].itertuples(index=False, name=None), 60)["matched_units"]
        for _, peer in group.groupby("peer", sort=False)
    )
    unrestricted_units = unrestricted["matched_units"]
    total = int(group.signed_size.abs().sum())
    if bilateral_units > unrestricted_units:
        raise ValueError("Bilateral capacity exceeds unrestricted capacity")
    return {
        "gross_base": total / BASE_SCALE,
        "matched_legs_base_any_peer": 2 * unrestricted_units / BASE_SCALE,
        "matched_legs_base_same_peer": 2 * bilateral_units / BASE_SCALE,
        "unrestricted_base_share": ratio(2 * unrestricted_units, total),
        "bilateral_base_share": ratio(2 * bilateral_units, total),
        "minimum_cross_peer_share_of_offsets": ratio(
            unrestricted_units - bilateral_units, unrestricted_units
        ),
    }


def sell_buy_context(tape, output):
    # Exclude both roles so the case's own executions cannot set the reference.
    mask = tape.buyer.eq(2199) | tape.seller.eq(2199)
    subject = tape.loc[mask].copy()
    subject["net_base"] = np.where(subject.buyer.eq(2199), subject.base_amount, -subject.base_amount)
    subject["side"] = np.where(subject.net_base.gt(0), "BUY", "SELL")
    sweeps = subject.groupby(["time_exchange", "side"], sort=True).agg(
        fills=("csv_line", "size"), first_csv_line=("csv_line", "min"),
        last_csv_line=("csv_line", "max"), base_flow=("net_base", "sum"),
        quote_scaled=("value", "sum"),
    ).reset_index()
    sweeps["vwap"] = sweeps.pop("quote_scaled") / QUOTE_SCALE / sweeps.base_flow.abs()
    outside = tape.loc[
        ~mask & tape.time_exchange.between(
            subject.time_exchange.min() - pd.Timedelta(seconds=45),
            subject.time_exchange.max() + pd.Timedelta(seconds=45),
        )
    ]
    for index, sweep in sweeps.iterrows():
        nearby = outside.loc[
            (outside.time_exchange - sweep.time_exchange).abs().le(pd.Timedelta(seconds=1))
        ]
        sweeps.loc[index, "outside_fills_within_1s"] = len(nearby)
        sweeps.loc[index, "outside_median_within_1s"] = nearby.price.median()
    reference = outside.groupby(outside.time_exchange.dt.floor("s")).price.agg(
        fills="size", median_price="median", low_price="min", high_price="max"
    ).reset_index()
    between = tape.loc[tape.time_exchange.between(
        subject.time_exchange.min(), subject.time_exchange.max()
    )]
    sweeps["account_quote_share_over_reversal_window"] = subject.value.sum() / between.value.sum()
    csv(sweeps, output, "2199_sweeps")
    csv(reference, output, "2199_reference")
    return sweeps, reference


def clock_clip_check(pair_group):
    opening = pair_group.iloc[::2].reset_index(drop=True)
    closing = pair_group.iloc[1::2].reset_index(drop=True)
    opening = opening.iloc[:len(closing)]
    return pd.DataFrame({
        "first_csv_line": opening.csv_line, "second_csv_line": closing.csv_line,
        "first_time": opening.time_exchange, "second_time": closing.time_exchange,
        "gap_seconds": (closing.time_ns - opening.time_ns) / 1e9,
        "first_signed_base": opening.signed_size / BASE_SCALE,
        "second_signed_base": closing.signed_size / BASE_SCALE,
        "equal_size_reverse": opening.signed_size.eq(-closing.signed_size),
    })


def external_flow(tape, duplicate):
    """Pooled external position of the ten accounts, with and without repeated rows."""
    buys, sells = tape.buyer.isin(REFERENCE_GROUP), tape.seller.isin(REFERENCE_GROUP)
    outside = tape.loc[buys ^ sells]
    signed = outside["size"].where(buys, -outside["size"]) / BASE_SCALE
    flow = pd.DataFrame({
        "time_exchange": outside.time_exchange, "all_rows": signed.cumsum(),
        "repeats_removed": signed.where(~duplicate.reindex(outside.index), 0.0).cumsum(),
        "repeated_row": duplicate.reindex(outside.index),
    })
    return flow.round(1)


def check_reference_group(tape, accounts, duplicate, findings):
    members = accounts.loc[accounts.account.isin(REFERENCE_GROUP)]
    internal = tape.loc[tape.a.isin(REFERENCE_GROUP) & tape.b.isin(REFERENCE_GROUP)]
    rows = []
    for account, group in members.groupby("account", sort=True):
        inside = group.peer.isin(REFERENCE_GROUP)
        intra, _ = summarize(group.loc[inside], horizons=(60, 330))
        outside, _ = summarize(group.loc[~inside], horizons=(60, 330))
        rows.append({"account": account, **{f"internal_{k}": v for k, v in intra.items()},
                     **{f"external_{k}": v for k, v in outside.items()}})
    flows = pd.DataFrame(rows)
    ip = make_pairs(internal)
    internal_pair_60 = sum(
        summarize(group, horizons=(60,))[0]["offset_quote_60s"]
        for _, group in ip.groupby(["a", "b"])
    )
    pooled = external_flow(tape, duplicate)
    overview = pd.DataFrame([{
        "accounts": len(REFERENCE_GROUP),
        "internal_pairs": internal[["a", "b"]].drop_duplicates().shape[0],
        "internal_fills": len(internal),
        "internal_quote": internal.value.sum() / QUOTE_SCALE,
        "internal_same_pair_offset_quote_60s": internal_pair_60,
        "external_quote": flows.external_gross_quote.sum(),
        "external_net_base": round(flows.external_net_base.sum(), 1),
        "external_net_base_repeats_removed": pooled.repeats_removed.iloc[-1],
        "external_repeated_rows": int(pooled.repeated_row.sum()),
        "internal_repeated_rows": int(duplicate.reindex(internal.index).sum()),
        "external_net_low": pooled.all_rows.min(), "external_net_high": pooled.all_rows.max(),
        "external_absolute_member_net_base": flows.external_net_base.abs().sum(),
        "internal_member_offset_quote_share_60s": (
            flows.internal_offset_quote_60s.sum() / flows.internal_gross_quote.sum()
        ),
        "internal_member_offset_quote_share_330s": (
            flows.internal_offset_quote_330s.sum() / flows.internal_gross_quote.sum()
        ),
    }])
    csv(flows, findings, "reference_group_accounts")
    csv(overview, findings, "reference_group_overview")
    return flows, overview.iloc[0], pooled


def compare_makers(focal, background, keys):
    grouped = background.groupby(keys + ["user_maker_id"]).value.sum()
    totals = grouped.groupby(level=keys).sum().rename("market")
    eligible = focal.groupby(keys).value.sum().rename("focal").to_frame().join(
        totals, how="inner"
    )
    weighted = grouped.reset_index().merge(eligible.reset_index(), on=keys)
    # Divide before multiplying scaled notionals to stay within integer limits.
    expected = (weighted.focal / weighted.market * weighted.value).groupby(
        weighted.user_maker_id
    ).sum()
    covered = int(eligible.focal.sum())
    if not np.isclose(expected.sum(), covered, rtol=1e-12, atol=1):
        raise ValueError("Maker expectations do not reconcile to covered turnover")
    comparable = focal.merge(eligible.reset_index()[keys], on=keys).groupby("user_maker_id").value
    actual, covered_fills = comparable.sum(), comparable.size()
    all_observed = focal.groupby("user_maker_id").value.sum()
    all_fills = focal.groupby("user_maker_id").size()
    total = int(focal.value.sum())
    for maker, unfiltered in all_observed.items():
        amount = actual.get(maker, 0)
        comparison = expected.get(maker, 0.0)
        yield {
            "maker": maker, "focal_quote": total / QUOTE_SCALE,
            "quote_coverage": ratio(covered, total), "comparable_buckets": len(eligible),
            "all_fills": all_fills[maker], "covered_fills": covered_fills.get(maker, 0),
            "all_observed_quote": unfiltered / QUOTE_SCALE,
            "actual_covered_quote": amount / QUOTE_SCALE,
            "baseline_quote": comparison / QUOTE_SCALE,
            "actual_share_of_covered": ratio(amount, covered),
            "baseline_share_of_covered": ratio(comparison, covered),
            "observed_to_baseline": ratio(amount, comparison),
        }


def maker_baseline(tape, sessions, findings):
    """Compare maker shares of other takers' comparable turnover."""
    final = sessions.loc[sessions.account.eq(679)].iloc[-1]
    time_side = ["bucket", "taker_side"]
    time_side_size = [*time_side, "size_band"]
    rows = []
    for width in (10, 60, 300):
        timed = tape[["time_exchange", "taker_side", "user_maker_id",
                      "user_taker_id", "value"]].assign(
            bucket=tape.time_exchange.dt.floor(f"{width}s"),
            size_band=np.searchsorted(
                [10, 100, 1_000, 10_000], tape.base_amount, side="right"
            ),
        )
        for account in CASE_ACCOUNTS:
            taken = timed.loc[timed.user_taker_id.eq(account)]
            other_takers = timed.loc[timed.user_taker_id.ne(account)]
            scopes = {"week": taken}
            if account == 679:
                in_final = taken.time_exchange.between(final.first_time, final.last_time)
                scopes.update(final_burst=taken.loc[in_final], prior=taken.loc[~in_final])
                if width == 60:
                    # Compare the two baselines on the same fills with size peers.
                    market_strata = other_takers[time_side_size].drop_duplicates()
                    scopes["week_common_support"] = taken.merge(
                        market_strata, on=time_side_size, how="inner",
                    )
            for scope, focal in scopes.items():
                for size_matched, keys in ((False, time_side), (True, time_side_size)):
                    rows.extend(
                        {"account": account, "scope": scope, "bucket_seconds": width,
                         "size_matched": size_matched} | result
                        for result in compare_makers(focal, other_takers, keys)
                    )
    comparison = pd.DataFrame(rows)
    csv(comparison, findings, "maker_baseline")
    fills = tape.loc[
        tape.user_taker_id.eq(679) & tape.user_maker_id.eq(7936)
        & tape.time_exchange.between(final.first_time, final.last_time)
    ]
    csv(fills[["csv_line", *SOURCE_COLUMNS]], findings, "679_7936_final_burst")
    return comparison


def fast_takers(accounts):
    """Large taker accounts that reverse at least 80% of turnover inside a minute."""
    fast = accounts.loc[accounts.taker_quote_share.ge(0.95) & accounts.gross_quote.ge(100_000)
                        & accounts.offset_share_60s.ge(0.8)]
    return fast[["account", "gross_quote", "fills", "distinct_times", "counterparties", "offset_share_60s",
                 "offset_cashflow_60s", "offset_return_bps_60s"]].sort_values("offset_return_bps_60s")


def case_files(tape, events, burst, group, tests, units, findings):
    """Write one row per case, one per account and one per source trade."""
    taker, maker = tape.user_taker_id, tape.user_maker_id

    def between(ids):
        return taker.isin(ids) & maker.isin(ids)

    def either(ids):
        return taker.isin(ids) | maker.isin(ids)

    in_burst = taker.eq(679) & tape.time_exchange.between(burst.first_time, burst.last_time)
    mirror = linked_orders.mirrored_orders(events, *MIRROR_PAIR)
    in_mirror = (taker.eq(MIRROR_PAIR[1]) & tape.time_ns.isin(mirror.time_ns)) | (
        taker.eq(MIRROR_PAIR[0]) & tape.time_ns.isin(mirror.lead_ns))
    unit_window = taker.eq(5487) & tape["size"].eq(10)
    synchronized = case_checks.GROUPS["Ten synchronized takers"]
    makers = case_checks.GROUPS["Eight market makers"]
    lift = tests.set_index("group").lift_same_minute
    specs = (
        ("A", "58 8240", "High", "Possible prearranged trading", between([58, 8240]), "#1237",
         "237 of 237 two-fill blocks reverse the same quantity between the same IDs",
         "Scheduled rebalancing or an integration test",
         "Unrelated owners with independently placed orders"),
        ("B", " ".join(map(str, REFERENCE_GROUP)), "High", "Possible common control",
         between(REFERENCE_GROUP), "#1237, #1238",
         f"All 45 pairs trade, {lift['Ten accounts']:.1f} times the expected count. External net is {group.external_net_base:.1f} base, or "
         f"{group.external_net_base_repeats_removed:+.1f} with repeated rows removed",
         "One desk routing inventory across subaccounts", "Separate mandates and inventory books"),
        ("C", "679", "Medium", "End-of-week turnover", in_burst, "#1242",
         f"Two flat round trips, {burst.share_of_tape_quote:.0%} of tape turnover in the window, "
         f"cash flow {burst.cash_before_fees:,.0f}",
         "A hedge leg or execution error at another venue", "Matching hedge records"),
        ("D", "3044 10228", "Medium", "Mirrored orders through third parties", in_mirror, "#1241",
         f"{len(mirror)} opposite orders of equal size inside three seconds, none in shifted controls",
         "Hedging after a genuine fill", "Documented hedge instruction or separate owners"),
        ("E", " ".join(map(str, COPY_GROUP)), "Low for wash trading, review the link",
         "Copied orders on the same side", taker.isin(COPY_GROUP), "This report",
         "Two accounts repeat 367's side within three seconds and never take the other side",
         "Copy trading or one strategy on several accounts",
         "Opposite positions held elsewhere, or a volume incentive paid to 367"),
        ("F", "5487", "Low for wash trading, review order logs", "Rapid one-unit orders", unit_window, "#1237",
         f"{units.unit_orders} orders of one unit with {units.side_changes_within_5s} side changes "
         f"inside five seconds, net {units.net_base:.1f}",
         "A probe or a faulty execution script", "Cancelled orders or price moves timed to the sale"),
        ("G", " ".join(map(str, synchronized)), "Low for wash trading, review the link",
         "Synchronized takers", between(synchronized), "#1237, #1242",
         f"Internal trades are {lift['Ten synchronized takers']:.1f} times the expected count, and orders "
         "close in time are on the same side", "One bot or signal on several accounts",
         "Internal trades at times when the accounts disagree"),
        ("H", " ".join(map(str, makers)), "Low for wash trading, check self-trade prevention",
         "Market maker subaccounts", between(makers), "#1237, #1242",
         f"Internal trades are {lift['Eight market makers']:.2f} times the expected count",
         "One market maker quoting through eight accounts", "Internal trades above chance"),
        ("I", "5968 7572", "Low, check order records", "Two block trades", between([5968, 7572]), "#1237",
         "Two fills worth 1.36 million quote units against a maker active for 14 minutes",
         "A large order meeting a public resting order", "An agreement made before the orders"),
        ("J", "2199", "Closed", "Single profitable reversal", either([2199]), "This report",
         "One round trip in 22.7 seconds as the market fell", "Short-term trading", "Repeated round trips"),
    )
    total, rows, people, trades = tape.value.sum(), [], [], []
    for case, ids, priority, pattern, mask, source, evidence, benign, change in specs:
        chosen = tape.loc[mask]
        rows.append({
            "case": case, "accounts": ids, "priority": priority, "pattern": pattern,
            "first_time": chosen.time_exchange.iloc[0], "last_time": chosen.time_exchange.iloc[-1],
            "trades": len(chosen), "quote": chosen.value.sum() / QUOTE_SCALE,
            "share_of_tape_quote": chosen.value.sum() / total, "first_described_in": source,
            "main_evidence": evidence, "ordinary_explanation": benign, "would_change_the_view": change,
        })
        for account in map(int, ids.split()):
            own = tape.loc[either([account])]
            inside = chosen.user_taker_id.eq(account) | chosen.user_maker_id.eq(account)
            people.append({
                "account": account, "case": case, "priority": priority,
                "case_trades": int(inside.sum()), "case_quote": chosen.loc[inside, "value"].sum() / QUOTE_SCALE,
                "week_trades": len(own), "week_quote": own.value.sum() / QUOTE_SCALE,
                "week_net_base": own["size"].where(own.buyer.eq(account), -own["size"]).sum() / BASE_SCALE,
            })
        trades.append(chosen[["csv_line", *SOURCE_COLUMNS]].assign(case=case))
    cases = pd.DataFrame(rows)
    csv(cases, findings, "cases")
    csv(pd.DataFrame(people), findings, "flagged_accounts")
    csv(pd.concat(trades), findings, "flagged_trades")
    return cases


def csv(frame, output, name):
    frame.to_csv(output / f"{name}.csv", index=False, float_format="%.8f", lineterminator="\n")


def run(tape, output):
    findings = output / "findings"
    findings.mkdir(parents=True, exist_ok=True)
    duplicate = tape.duplicated(subset=SOURCE_COLUMNS)
    duplicate_lines = tape.loc[duplicate, "csv_line"]
    daily = tape.assign(
        date=tape.time_exchange.dt.date, duplicate=duplicate, self_trade=tape.a.eq(tape.b)
    ).groupby("date").agg(
        fills=("csv_line", "size"), distinct_times=("time_ns", "nunique"),
        gross_scaled=("value", "sum"), duplicate_rows=("duplicate", "sum"),
        self_trades=("self_trade", "sum"),
    ).reset_index()
    daily["gross_quote"] = daily.pop("gross_scaled") / QUOTE_SCALE
    csv(daily, findings, "daily")
    bilateral = tape.loc[tape.a.ne(tape.b)]
    accounts = make_legs(bilateral)
    pairs = make_pairs(bilateral)
    account_summary = screen(accounts.groupby("account", sort=True), ["account"])
    pair_summary = screen(pairs.groupby(["a", "b"], sort=True), ["a", "b"])
    csv(account_summary, findings, "accounts")
    csv(pair_summary, findings, "pairs")
    peers = peer_comparison(account_summary)
    csv(peers, findings, "matched_peers")
    account_groups = accounts.groupby("account", sort=False)
    pair_groups = pairs.groupby(["a", "b"], sort=False)
    sampled_accounts = sorted(set(CASE_ACCOUNTS) | set(peers.peer_account))
    limits = pd.DataFrame([
        {"account": account_id} | capacity(account_groups.get_group(account_id))
        for account_id in sampled_accounts
    ])
    csv(limits, findings, "account_capacity")
    gross = int(tape.value.sum())
    overview = pd.DataFrame([{
        "rows": len(tape), "unique_accounts": len(set(tape.buyer) | set(tape.seller)),
        "distinct_timestamps": tape.time_ns.nunique(),
        "duplicated_rows": int(duplicate.sum()),
        "duplicate_quote": tape.loc[duplicate, "value"].sum() / QUOTE_SCALE,
        "same_account_rows": int(tape.a.eq(tape.b).sum()),
        "gross_quote": gross / QUOTE_SCALE,
        "screened_accounts": len(account_summary), "screened_pairs": len(pair_summary),
        "screened_pair_quote": pair_summary.gross_quote.sum(),
        **{f"pair_offset_quote_{h}s": pair_summary[f"offset_quote_{h}s"].sum() for h in HORIZONS},
    }])
    csv(overview, findings, "overview")

    cases = []
    matched_rows = []
    for name, case_ids, grouping in (
        ("account", CASE_ACCOUNTS, account_groups),
        ("pair", CASE_PAIRS, pair_groups),
    ):
        for case_id in case_ids:
            label = "-".join(map(str, case_id)) if isinstance(case_id, tuple) else str(case_id)
            group = grouping.get_group(case_id)
            variants = [
                ("as_received", group, True),
                ("no_exact_duplicates", group.loc[~group.csv_line.isin(duplicate_lines)], True),
                ("strictly_later", group, False),
                ("reverse_tie_order", group.sort_values(
                    ["time_ns", "csv_line"], ascending=[True, False]
                ), True),
            ]
            if name == "account" and case_id == 367:
                largest_peer = group.groupby("peer").value.sum().idxmax()
                variants.append((
                    f"without_counterparty_{largest_peer}",
                    group.loc[group.peer.ne(largest_peer)], True,
                ))
            for variant, accepted, ties in variants:
                metrics, matched = summarize(
                    accepted, allow_ties=ties,
                    detail_at=(330 if name == "pair" else 60) if variant == "as_received" else None,
                )
                cases.append({"kind": name, "case": label, "variant": variant} | metrics)
                matched_rows.extend({"kind": name, "case": label} | item for item in matched)
    case_table = pd.DataFrame(cases)
    csv(case_table, findings, "case_sensitivity")
    csv(pd.DataFrame(matched_rows), findings, "case_offsets")

    sessions = []
    for account_id in CASE_ACCOUNTS:
        group = accounts.loc[accounts.account.eq(account_id)]
        breaks = group.time_ns.diff().gt(120 * 1e9).cumsum()
        for session_id, session in group.groupby(breaks):
            metrics, _ = summarize(session, horizons=(60,))
            sessions.append({"account": account_id, "session": session_id + 1} | metrics)
    session_table = pd.DataFrame(sessions)
    csv(session_table, findings, "case_sessions")
    clock = clock_clip_check(pair_groups.get_group((58, 8240)))
    csv(clock, findings, "58_8240_clip_check")
    sell_buy_context(tape, findings)
    group_flows, group, pooled = check_reference_group(bilateral, accounts, duplicate, findings)
    maker_baseline(bilateral, session_table, findings)

    events = linked_orders.order_events(tape)
    scan = linked_orders.follower_scan(events)
    links = linked_orders.describe_links(events, scan)
    csv(scan, findings, "follower_scan")
    csv(links, findings, "follower_links")
    csv(linked_orders.group_links(tape, events, links), findings, "follower_groups")
    csv(linked_orders.scan_sensitivity(tape, events), findings, "follower_sensitivity")
    context = linked_orders.order_context(tape, events)
    csv(context, findings, "order_context")
    leader = linked_orders.leader_orders(tape, events)
    csv(leader, findings, "367_orders")
    csv(pd.DataFrame([linked_orders.session_bootstrap(leader)]), findings, "367_price_move")
    burst_orders, burst = linked_orders.final_window(tape, events)
    csv(burst_orders, findings, "679_final_orders")
    csv(burst, findings, "679_final_window")
    big = linked_orders.large_orders(events)
    csv(big, findings, "large_orders")
    fast = fast_takers(account_summary)
    csv(fast, findings, "fast_takers")
    tests = case_checks.group_tests(tape, events)
    csv(tests, findings, "group_tests")
    csv(case_checks.mirror_orders_table(events), findings, "3044_10228_orders")
    csv(case_checks.outside_prints(tape), findings, "outside_prints")
    csv(case_checks.outside_prints_by_account(tape), findings, "outside_prints_accounts")
    units = case_checks.unit_orders(tape, events)
    csv(units, findings, "5487_unit_orders")
    csv(case_checks.block_trades(tape), findings, "5968_7572_blocks")
    case_files(tape, events, burst.iloc[0], group, tests, units.iloc[0], findings)

    from charts import draw_figures

    draw_figures(output / "figures", events, links, fast, context, burst_orders, burst.iloc[0], big,
                 pair_summary, clock, group, tests, group_flows, pooled)

    print(
        f"{len(tape):,} rows; {len(set(tape.buyer) | set(tape.seller)):,} accounts; "
        f"{duplicate.sum():,} repeat rows; "
        f"{tape.loc[duplicate, 'value'].sum() / QUOTE_SCALE:,.5f} repeat quote turnover."
    )
    print(f"Screened {len(account_summary):,} accounts and {len(pair_summary):,} pairs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    run(load_tape(args.data), args.out)
