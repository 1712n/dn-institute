"""Collapse taker fills into order events and test which accounts follow each other."""

import numpy as np
import pandas as pd


SECOND = 1_000_000_000
MIN_ORDERS = 20
WINDOW = 3
SHIFT_STEP = 37
N_SHIFTS = 10
SIZE_TOLERANCE = 0.005
# (minimum matches, minimum share of the follower's orders)
GATES = {"same_side": (15, 0.50), "opposite_side": (15, 0.15), "opposite_equal_size": (10, 0.15)}
LEADER = 367
FOLLOWERS = (3533, 1434)
TIMER_ACCOUNTS = (367, 1434, 3533, 2802, 634, 9912)
WALL = 7936


def order_events(tape):
    """One row per taker, timestamp and side. The file has no order IDs."""
    rows = tape[["user_taker_id", "time_ns", "time_exchange", "taker_side", "size", "value",
                 "user_maker_id"]].copy()
    rows["wall_size"] = rows["size"].where(rows.user_maker_id.eq(WALL), 0)
    events = rows.groupby(["user_taker_id", "time_ns", "taker_side"], sort=False).agg(
        time_exchange=("time_exchange", "first"), size=("size", "sum"), value=("value", "sum"),
        fills=("size", "size"), makers=("user_maker_id", "nunique"), wall_size=("wall_size", "sum"),
    ).reset_index().rename(columns={"user_taker_id": "account"})
    events["side"] = np.where(events.taker_side.eq("BUY"), 1, -1)
    return events.sort_values(["time_ns", "account", "side"], ignore_index=True)


def neighbours(times, accounts, window, shift):
    """Index pairs where the leader traded up to `window` seconds before the follower."""
    low = np.searchsorted(times, times - shift - window * SECOND, "left")
    high = np.searchsorted(times, times - shift, "left")
    count = high - low
    follower = np.repeat(np.arange(len(times)), count)
    leader = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count) + np.repeat(low, count)
    keep = accounts[follower] != accounts[leader]
    return follower[keep], leader[keep]


def count_matches(events, codes, n_accounts, window, shift):
    times, side, size = (events[c].to_numpy() for c in ("time_ns", "side", "size"))
    follower, leader = neighbours(times, codes, window, shift)
    same = side[follower] == side[leader]
    gap = np.abs(size[follower] - size[leader])
    equal = gap <= SIZE_TOLERANCE * np.maximum(size[follower], size[leader])
    out = {}
    for mode, mask in (("same_side", same), ("opposite_side", ~same),
                       ("opposite_equal_size", ~same & equal)):
        # Count each follower order once per leader.
        once = np.unique(follower[mask].astype(np.int64) * n_accounts + codes[leader[mask]])
        pair = (once % n_accounts) * n_accounts + codes[once // n_accounts]
        out[mode] = pd.Series(*np.unique(pair, return_counts=True)[::-1])
    return out


def follower_scan(events, window=WINDOW, step=SHIFT_STEP):
    totals = events.account.value_counts()
    active = events.loc[events.account.isin(totals.index[totals.ge(MIN_ORDERS)])].reset_index(drop=True)
    ids, codes = np.unique(active.account, return_inverse=True)
    observed = count_matches(active, codes, len(ids), window, 0)
    shifts = [k * step * SECOND for k in range(-N_SHIFTS, N_SHIFTS + 1) if k]
    controls = [count_matches(active, codes, len(ids), window, shift) for shift in shifts]
    tables = []
    for mode, (minimum, share) in GATES.items():
        hits = observed[mode].loc[lambda s: s.ge(minimum)]
        control = pd.concat([c[mode].reindex(hits.index).fillna(0) for c in controls], axis=1)
        table = pd.DataFrame({
            "mode": mode, "leader": ids[hits.index // len(ids)], "follower": ids[hits.index % len(ids)],
            "matched_orders": hits.to_numpy(), "control_mean": control.mean(axis=1).to_numpy(),
            "control_max": control.max(axis=1).to_numpy(),
        })
        table["follower_orders"] = table.follower.map(totals)
        table["share_of_follower"] = table.matched_orders / table.follower_orders
        table["passes"] = (table.share_of_follower.ge(share)
                           & table.matched_orders.ge(3 * table.control_max.clip(lower=1)))
        tables.append(table)
    return pd.concat(tables, ignore_index=True).sort_values(
        ["mode", "passes", "matched_orders", "leader", "follower"],
        ascending=[True, False, False, True, True], ignore_index=True)


def match_orders(events, leader, follower, window=WINDOW):
    """Latest same-side leader order in the window before each follower order."""
    fields = ["time_ns", "side", "size"]
    lead = events.loc[events.account.eq(leader), fields].assign(row=lambda x: np.arange(len(x)))
    follow = events.loc[events.account.eq(follower), fields]
    matched = pd.merge_asof(follow, lead.rename(columns={"size": "lead_size"}), on="time_ns", by="side",
                            tolerance=window * SECOND, allow_exact_matches=False).dropna()
    # Unmatched rows turn joined columns into floats, which cannot hold nanosecond times exactly.
    matched["lead_ns"] = lead.time_ns.to_numpy()[matched.pop("row").astype(int)]
    return matched


def opposite_orders(events, leader, follower, window=20):
    """Follower orders with any opposite leader order in the window before them."""
    flipped = events.assign(side=events.side.where(events.account.ne(leader), -events.side))
    return len(match_orders(flipped, leader, follower, window))


def mirrored_orders(events, leader, follower):
    """Follower orders that take the other side of the leader at the same size."""
    flipped = events.assign(side=events.side.where(events.account.ne(leader), -events.side))
    matched = match_orders(flipped, leader, follower)
    larger = matched[["size", "lead_size"]].max(axis=1)
    return matched.loc[(matched["size"] - matched.lead_size).abs().le(SIZE_TOLERANCE * larger)]


def describe_links(events, scan):
    rows = []
    for link in scan.loc[scan["mode"].eq("same_side") & scan.passes].itertuples():
        matched = match_orders(events, link.leader, link.follower)
        lag = (matched.time_ns - matched.lead_ns) / SECOND
        ratio = matched["size"] / matched.lead_size
        rows.append({
            "leader": link.leader, "follower": link.follower, "matched_orders": link.matched_orders,
            "follower_orders": link.follower_orders, "control_max": link.control_max,
            "opposite_within_20s": opposite_orders(events, link.leader, link.follower),
            "median_lag_seconds": lag.median(), "lag_p10": lag.quantile(0.1), "lag_p90": lag.quantile(0.9),
            "median_size_ratio": ratio.median(),
            "share_within_10pct_of_ratio": (ratio / ratio.median() - 1).abs().le(0.1).mean(),
            "median_follower_base": matched["size"].median() / 10,
            "share_within_10pct_of_size": (matched["size"] / matched["size"].median() - 1).abs().le(0.1).mean(),
        })
    return pd.DataFrame(rows)


def group_links(tape, events, links):
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            x = parent[x]
        return x

    for link in links.itertuples():
        parent[root(link.follower)] = root(link.leader)
    groups = {}
    for account in sorted(parent):
        groups.setdefault(root(account), []).append(account)
    rows = []
    for members in groups.values():
        taken = tape.loc[tape.user_taker_id.isin(members)]
        flow = events.loc[events.account.isin(members)].assign(
            minute=lambda x: x.time_ns // (60 * SECOND), flow=lambda x: x.side * x["size"],
        ).groupby(["minute", "account"]).flow.sum()
        rows.append({
            "accounts": " ".join(map(str, members)), "members": len(members),
            "orders": int(events.account.isin(members).sum()),
            "taker_quote": taken.value.sum() / 100_000,
            "fills_between_members": int(taken.user_maker_id.isin(members).sum()),
            "cross_account_netting_60s": 1 - flow.groupby(level=0).sum().abs().sum() / flow.abs().sum(),
        })
    return pd.DataFrame(rows).sort_values(["members", "taker_quote"], ascending=False, ignore_index=True)


def scan_sensitivity(tape, events):
    unique_fills = order_events(tape.loc[~tape.duplicated(
        ["time_exchange", "price", "base_amount", "taker_side", "user_taker_id", "user_maker_id"])])
    rows = []
    for label, data, window, step in (
        ("main", events, 3, 37), ("window_2s", events, 2, 37), ("window_5s", events, 5, 37),
        ("shift_61s", events, 3, 61), ("repeats_removed", unique_fills, 3, 37),
    ):
        scan = follower_scan(data, window, step)
        kept = scan.loc[scan.passes]
        same = kept.loc[kept["mode"].eq("same_side")]
        equal = kept.loc[kept["mode"].eq("opposite_equal_size")]
        rows.append({
            "variant": label, "window_seconds": window, "shift_step_seconds": step,
            "same_side_links": len(same),
            "links_367": " ".join(map(str, sorted(same.loc[same.leader.eq(LEADER), "follower"]))),
            "equal_size_reversal_links": " ".join(f"{r.leader}-{r.follower}" for r in equal.itertuples()),
        })
    return pd.DataFrame(rows)


def trailing_range(tape):
    """Price range over the previous 60 seconds, in basis points, for every second."""
    second = tape.time_ns // SECOND
    bars = tape.groupby(second).tick.agg(["min", "max"]).reindex(range(second.min(), second.max() + 1))
    high = bars["max"].rolling(60, min_periods=1).max().shift(1)
    low = bars["min"].rolling(60, min_periods=1).min().shift(1)
    return (high / low - 1) * 10_000


def order_context(tape, events):
    spread = trailing_range(tape)
    cutoff = spread.iloc[60::60].quantile(0.95)
    volatile = spread.reindex(events.time_ns // SECOND).ge(cutoff).to_numpy()
    rows = [{"account": "all takers, orders of 100+ base", "orders": int(events["size"].ge(1_000).sum()),
             "share_in_top_5pct_minutes": volatile[events["size"].ge(1_000)].mean()}]
    for account in TIMER_ACCOUNTS:
        own = events.account.eq(account)
        gaps = events.loc[own, "time_ns"].diff().dropna() / SECOND
        rows.append({
            "account": account, "orders": int(own.sum()), "share_in_top_5pct_minutes": volatile[own].mean(),
            "gaps_under_120s": int(gaps.le(120).sum()), "gaps_24_to_29s": int(gaps.between(24, 29).sum()),
            "taker_quote": events.loc[own, "value"].sum() / 100_000,
        })
    return pd.DataFrame(rows).assign(volatile_cutoff_bps=cutoff)


def leader_orders(tape, events):
    """Account 367's orders with the price move before each one and the followers' lags."""
    own = events.loc[events.account.eq(LEADER)].copy()
    outside = tape.loc[~tape.user_taker_id.isin((LEADER, *FOLLOWERS))
                       & ~tape.user_maker_id.isin((LEADER, *FOLLOWERS))]
    times, ticks = outside.time_ns.to_numpy(), outside.tick.to_numpy()

    def median_price(start, stop):
        low, high = np.searchsorted(times, [start, stop])
        return np.median(ticks[low:high]) if high > low else np.nan

    position, opening, move = 0, [], []
    for order in own.itertuples():
        opening.append(position * order.side >= 0 or abs(position) < 0.1 * order.size)
        position += order.side * order.size
        now = order.time_ns
        before = median_price(now - int(31.5 * SECOND), now - int(28.5 * SECOND))
        move.append(order.side * (median_price(now - 3 * SECOND, now) / before - 1) * 10_000)
    own["session"] = own.time_ns.diff().gt(120 * SECOND).cumsum() + 1
    own["opens_position"] = opening
    own["signed_move_30s_bps"] = move
    for follower in FOLLOWERS:
        matched = match_orders(events, LEADER, follower).drop_duplicates("lead_ns").set_index("lead_ns")
        own[f"lag_{follower}"] = own.time_ns.map((matched.time_ns - matched.index) / SECOND)
    own["base"] = own["size"] / 10
    own["vwap"] = own.value / own["size"] / 10_000
    return own[["time_exchange", "session", "taker_side", "base", "vwap", "fills", "makers",
                "opens_position", "signed_move_30s_bps", *(f"lag_{f}" for f in FOLLOWERS)]]


def session_bootstrap(orders, draws=10_000, seed=1236):
    sample = orders.loc[orders.opens_position].dropna(subset=["signed_move_30s_bps"])
    grouped = sample.groupby("session").signed_move_30s_bps.agg(["sum", "size"]).to_numpy()
    picks = np.random.default_rng(seed).integers(0, len(grouped), (draws, len(grouped)))
    totals = grouped[picks].sum(axis=1)
    low, high = np.quantile(totals[:, 0] / totals[:, 1], [0.025, 0.975])
    return {"opening_orders": len(sample), "mean_signed_move_30s_bps": sample.signed_move_30s_bps.mean(),
            "ci_low": low, "ci_high": high}


def final_window(tape, events):
    """Account 679's last 29 minutes, from its first order after 23:00 on September 27."""
    orders = events.loc[events.account.eq(679)
                        & events.time_exchange.ge(pd.Timestamp("2026-09-27 23:00"))].copy()
    orders["position_after"] = (orders.side * orders["size"]).cumsum() / 10
    orders["base"] = orders["size"] / 10
    orders["vwap"] = orders.value / orders["size"] / 10_000
    orders["base_from_7936"] = orders.wall_size / 10
    beyond = []
    for order in orders.itertuples():
        fills = tape.loc[tape.user_taker_id.eq(679) & tape.time_ns.eq(order.time_ns)]
        wall = fills.loc[fills.user_maker_id.eq(WALL)]
        if wall.empty:
            beyond.append(np.nan)
            continue
        level = wall.loc[wall["size"].idxmax(), "tick"]
        beyond.append(fills.loc[(fills.tick - level) * order.side > 0, "size"].sum() / order.size)
    orders["share_filled_past_7936"] = beyond
    window = tape.loc[tape.time_ns.between(orders.time_ns.min(), orders.time_ns.max())]
    summary = pd.DataFrame([{
        "first_time": orders.time_exchange.iloc[0], "last_time": orders.time_exchange.iloc[-1],
        "orders": len(orders), "quote": orders.value.sum() / 100_000,
        "share_of_tape_quote": orders.value.sum() / window.value.sum(),
        "net_base": (orders.side * orders["size"]).sum() / 10,
        "cash_before_fees": -(orders.side * orders.value).sum() / 100_000,
        "share_from_7936": orders.wall_size.sum() / orders["size"].sum(),
    }])
    fields = ["time_exchange", "taker_side", "base", "vwap", "fills", "makers", "base_from_7936",
              "share_filled_past_7936", "position_after"]
    return orders[fields], summary


def large_orders(events, minimum=20_000):
    big = events.loc[events["size"].ge(minimum * 10) & events.account.ne(WALL)].copy()
    big["base"] = big["size"] / 10
    big["share_from_7936"] = big.wall_size / big["size"]
    return big[["time_exchange", "account", "taker_side", "base", "fills", "makers", "share_from_7936"]]
