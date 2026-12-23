"""Put every suspicious group through the same questions, and check the single-account cases."""

import numpy as np
import pandas as pd

from linked_orders import SECOND, mirrored_orders


GROUPS = {
    "58 / 8240": (58, 8240),
    "Ten accounts": (248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189),
    "3044 / 10228": (3044, 10228),
    "367 and copies": (367, 1434, 3533),
    "8444 and copies": (8444, 116, 260, 341, 5339),
    "Ten synchronized takers": (1126, 1312, 2335, 3192, 4823, 8635, 8665, 9260, 10407, 10503),
    "Eight market makers": (273, 951, 1424, 1698, 5688, 6155, 6176, 8826),
}


def expected_trades(tape, members, seconds):
    """Trades between members if takers met makers at random within a time bucket and side."""
    keys = [(tape.time_ns // (seconds * SECOND)).rename("bucket"), tape.taker_side]
    total = tape.groupby(keys).size().rename("total").reset_index()
    taken = tape.loc[tape.user_taker_id.isin(members)].groupby(
        [*keys, tape.user_taker_id.rename("account")]).size().rename("taken").reset_index()
    made = tape.loc[tape.user_maker_id.isin(members)].groupby(
        [*keys, tape.user_maker_id.rename("account")]).size().rename("own_made").reset_index()
    group_made = made.groupby(["bucket", "taker_side"]).own_made.sum().rename("made").reset_index()
    table = taken.merge(group_made, on=["bucket", "taker_side"]).merge(
        total, on=["bucket", "taker_side"]).merge(
        made, on=["bucket", "taker_side", "account"], how="left").fillna({"own_made": 0})
    # An account cannot fill its own order, so its own maker volume is left out.
    others = (table.total - table.own_made).clip(lower=1)
    return (table.taken * (table.made - table.own_made) / others).sum()


def side_agreement(events, members, window=3):
    """Orders by different members at most `window` seconds apart, and the share on one side."""
    own = events.loc[events.account.isin(members)]
    times, account, side = own.time_ns.to_numpy(), own.account.to_numpy(), own.side.to_numpy()
    count = np.arange(len(own)) - np.searchsorted(times, times - window * SECOND, "left")
    later = np.repeat(np.arange(len(own)), count)
    earlier = later - (np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)) - 1
    different = account[later] != account[earlier]
    later, earlier = later[different], earlier[different]
    return len(later), (side[later] == side[earlier]).mean() if len(later) else np.nan


def group_tests(tape, events):
    rows = []
    for name, members in GROUPS.items():
        taker, maker = tape.user_taker_id.isin(members), tape.user_maker_id.isin(members)
        inside = taker & maker
        turnover = tape.value[taker].sum() + tape.value[maker].sum()
        net = [(tape["size"][tape.buyer.eq(a)].sum() - tape["size"][tape.seller.eq(a)].sum()) / 10
               for a in members]
        close, same = side_agreement(events, members)
        row = {
            "group": name, "accounts": " ".join(map(str, members)), "internal_trades": int(inside.sum()),
            "internal_quote": tape.value[inside].sum() / 100_000,
            "internal_share_of_turnover": 2 * tape.value[inside].sum() / turnover,
        }
        for label, seconds in (("hour", 3600), ("minute", 60), ("10s", 10)):
            expected = expected_trades(tape, members, seconds)
            row[f"expected_same_{label}"] = expected
            row[f"lift_same_{label}"] = inside.sum() / expected if expected else np.nan
        row |= {"order_pairs_within_3s": close, "same_side_share": same,
                "group_net_base": sum(net), "sum_of_member_net_base": sum(map(abs, net))}
        rows.append(row)
    return pd.DataFrame(rows)


def mirror_orders_table(events, leader=3044, follower=10228):
    """Each mirrored pair of orders, with what it cost a common owner."""
    price = (events.value / events["size"] / 10_000).rename("vwap")
    lookup = pd.concat([events[["account", "time_ns", "side", "time_exchange"]], price], axis=1)
    matched = mirrored_orders(events, leader, follower)
    first = lookup.loc[lookup.account.eq(leader)].assign(side=lambda x: -x.side)
    second = lookup.loc[lookup.account.eq(follower)]
    table = matched.merge(
        first.drop(columns="account").rename(columns={"time_ns": "lead_ns", "vwap": "first_vwap",
                                                      "time_exchange": "first_time"}),
        on=["lead_ns", "side"]).merge(
        second.drop(columns="account").rename(columns={"vwap": "second_vwap",
                                                       "time_exchange": "second_time"}),
        on=["time_ns", "side"])
    base = table[["size", "lead_size"]].min(axis=1) / 10
    return pd.DataFrame({
        "first_time": table.first_time, "second_time": table.second_time,
        "lag_seconds": (table.time_ns - table.lead_ns) / SECOND,
        "first_side": np.where(table.side.gt(0), "SELL", "BUY"),
        "first_base": table.lead_size / 10, "second_base": table["size"] / 10,
        "first_vwap": table.first_vwap, "second_vwap": table.second_vwap,
        "cost_before_fees": base * table.side * (table.second_vwap - table.first_vwap),
    })


def outside_prints(tape):
    """Share of order groups that have an unrelated trade at the same time, price and side."""
    keys = ["time_ns", "tick", "taker_side"]
    rows = []
    for name, members in (("58, 8240, 3044, 10228", (58, 8240, 3044, 10228)), *GROUPS.items()):
        touched = tape.user_taker_id.isin(members) | tape.user_maker_id.isin(members)
        outside = tape.loc[~touched, keys].drop_duplicates().assign(found=True)
        own = tape.loc[touched].merge(outside, on=keys, how="left")
        own["found"] = own.found.eq(True)
        parts = []
        for role in ("user_taker_id", "user_maker_id"):
            mine = own.loc[own[role].isin(members)]
            parts.append(mine.groupby([role, "time_ns", "taker_side"]).found.any())
        rows.append({"group": name, "order_groups": sum(map(len, parts)),
                     "with_outside_print": pd.concat(parts).mean()})
    return pd.DataFrame(rows)


def outside_prints_by_account(tape, minimum=100):
    """The same share for every account with at least `minimum` order groups."""
    keys = ["time_ns", "tick", "taker_side"]
    size = tape.groupby(keys).time_ns.transform("size")
    same_taker = tape.groupby([*keys, "user_taker_id"]).time_ns.transform("size")
    same_maker = tape.groupby([*keys, "user_maker_id"]).time_ns.transform("size")
    same_both = tape.groupby([*keys, "user_taker_id", "user_maker_id"]).time_ns.transform("size")
    # Rows at the same print where both the taker and the maker are different accounts.
    found = (size - same_taker - same_maker + same_both).gt(0)
    parts = []
    for role in ("user_taker_id", "user_maker_id"):
        part = tape.assign(found=found).groupby([role, "time_ns", "taker_side"]).found.any()
        parts.append(part.groupby(level=0).agg(["size", "sum"]))
    table = parts[0].add(parts[1], fill_value=0).rename_axis("account").reset_index()
    table = table.loc[table["size"].ge(minimum)]
    return pd.DataFrame({
        "account": table.account, "order_groups": table["size"].astype(int),
        "with_outside_print": table["sum"] / table["size"],
    }).sort_values(["with_outside_print", "account"], ascending=[False, True])


def unit_orders(tape, events, account=5487):
    """One-unit orders of 5487 and the sale around them."""
    own = events.loc[events.account.eq(account)]
    unit = own.loc[own["size"].eq(10)]
    gap = unit.time_ns.diff() / SECOND
    flips = unit.side.ne(unit.side.shift()) & gap.le(5)
    rest = own.loc[own["size"].ne(10) & own.time_exchange.between("2026-09-22 22:18", "2026-09-23 00:20")]
    makers = tape.loc[tape.user_taker_id.eq(account) & tape["size"].eq(10)].user_maker_id.value_counts()
    return pd.DataFrame([{
        "first_time": unit.time_exchange.iloc[0], "last_time": unit.time_exchange.iloc[-1],
        "unit_orders": len(unit), "net_base": (unit.side * unit["size"]).sum() / 10,
        "side_changes_within_5s": int(flips.sum()), "median_gap_seconds": gap[flips].median(),
        "makers": len(makers), "largest_maker_share": makers.iloc[0] / makers.sum(),
        "other_orders_sold_base": rest.loc[rest.side.lt(0), "size"].sum() / 10,
        "other_orders_bought_base": rest.loc[rest.side.gt(0), "size"].sum() / 10,
        "other_orders_last_time": rest.time_exchange.iloc[-1],
    }])


def block_trades(tape, taker=5968, maker=7572):
    """The two block trades, and who else was hitting the same maker just before."""
    rows = []
    for block in tape.loc[tape.user_taker_id.eq(taker) & tape.user_maker_id.eq(maker)].itertuples():
        order = tape.loc[tape.user_taker_id.eq(taker) & tape.time_ns.eq(block.time_ns)]
        before = tape.loc[tape.user_maker_id.eq(maker)
                          & tape.time_ns.between(block.time_ns - SECOND, block.time_ns - 1)]
        rows.append({
            "csv_line": block.csv_line, "time_exchange": block.time_exchange, "taker_side": block.taker_side,
            "price": block.price, "base_amount": block.base_amount, "order_base": order.base_amount.sum(),
            "other_takers_second_before": before.user_taker_id.nunique(),
            "other_takers_base": before.base_amount.sum(),
        })
    return pd.DataFrame(rows)
