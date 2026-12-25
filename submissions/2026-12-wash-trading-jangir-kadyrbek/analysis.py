"""Wash trading check for issue 1236: how much of what an account group trades comes back to the sender?

Usage: python analysis.py --data xms-challenge-data.csv --out .
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RING = [248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189]
PAIR = [58, 8240]
WINDOW, TOLERANCE, MAX_LEGS = 1800, 0.12, 6   # seconds, max size / min size - 1, accounts in a loop
BLUE, GREY, INK, MUTED = "#257de0", "#a3a3a3", "#191919", "#666666"


def load(path):
    d = pd.read_csv(path, parse_dates=["time_exchange"])
    d["quote"] = d.price * d.base_amount
    taker_buys = d.taker_side == "BUY"
    d["buyer"] = np.where(taker_buys, d.user_taker_id, d.user_maker_id)
    d["seller"] = np.where(taker_buys, d.user_maker_id, d.user_taker_id)
    d["sec"] = (d.time_exchange - d.time_exchange.iloc[0]).dt.total_seconds()
    return d


def between(d, accounts):
    return d[d.buyer.isin(accounts) & d.seller.isin(accounts)]


def screen_pairs(d):
    """Pairs that trade with each other far more than their total turnover would suggest."""
    lo, hi = np.minimum(d.buyer, d.seller), np.maximum(d.buyer, d.seller)
    g = d.assign(lo=lo, hi=hi).groupby(["lo", "hi"]).agg(trades=("quote", "size"), quote=("quote", "sum")).reset_index()
    turnover = d.groupby("buyer").quote.sum().add(d.groupby("seller").quote.sum(), fill_value=0)
    a, b = g.lo.map(turnover), g.hi.map(turnover)
    g["share_lo"], g["share_hi"] = g.quote / a, g.quote / b
    g["times_expected"] = g.quote / (a * b / (2 * d.quote.sum()))
    keep = (g.times_expected > 20) & (g.trades >= 10) & (g.quote > 10000) & (g[["share_lo", "share_hi"]].min(axis=1) > 0.03)
    return g[keep].sort_values("quote", ascending=False)


def connected(pairs):
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            x = parent[x]
        return x
    for a, b in zip(pairs.lo, pairs.hi):
        parent[root(a)] = root(b)
    groups = {}
    for x in list(parent):
        groups.setdefault(root(x), []).append(int(x))
    return sorted((sorted(g) for g in groups.values()), key=len, reverse=True)


def find_loops(seller, buyer, size, sec, window=WINDOW, tol=TOLERANCE, max_legs=MAX_LEGS, in_order=True):
    """Every closed path seller -> buyer -> ... -> first seller, legs of similar size, all inside the window.

    in_order: an account must receive the tokens before it passes them on. Without it the trades may come in any order."""
    found = []
    for i in range(len(size)):
        end = np.searchsorted(sec, sec[i] + window, side="right")
        j = np.arange(i + 1, end)
        j = j[np.maximum(size[j], size[i]) / np.minimum(size[j], size[i]) - 1 <= tol]
        out = {}
        for x in j:
            out.setdefault(seller[x], []).append(x)

        def walk(path, low, high, seen):
            for x in out.get(buyer[path[-1]], ()):
                if in_order and sec[x] < sec[path[-1]]:
                    continue
                a, b = min(low, size[x]), max(high, size[x])
                if b / a - 1 > tol:
                    continue
                if buyer[x] == seller[i]:
                    found.append((sec[max(path + [x])] - sec[i], b / a - 1, path + [x]))
                elif buyer[x] not in seen and len(path) < max_legs - 1:
                    walk(path + [x], a, b, seen | {buyer[x]})
        walk([i], size[i], size[i], {seller[i], buyer[i]})
    return found


def pick_loops(found, n):
    """Each trade may belong to one loop only. The quickest loops are taken first."""
    used, chosen = np.zeros(n, bool), []
    for duration, spread, path in sorted(found, key=lambda f: (f[0], f[1])):
        if not used[path].any():
            used[path] = True
            chosen.append((duration, spread, path))
    return used, chosen


def shuffle_nearby(sec, rng, hours=2):
    """Order that swaps trades only with others from the same two hours."""
    return np.lexsort((rng.random(len(sec)), sec // (hours * 3600)))


def shuffle_buyers(seller, buyer, sec, rng):
    """Each seller keeps its trades and gets a random buyer from the same two hours, never itself."""
    block, b = sec // 7200, buyer[shuffle_nearby(sec, rng)]
    for _ in range(20):
        for x in np.where(seller == b)[0]:
            y = rng.choice(np.where(block == block[x])[0])
            b[x], b[y] = b[y], b[x]
    return b


def returned_share(t, shuffles=20, seed=0, buyers_only=False, **kw):
    """Share of tokens inside closed loops, and the same after shuffling.

    Times and sizes stay where they were. By default the pair (seller, buyer) moves to another trade of the same
    two hours, so every pair keeps its number of trades. With buyers_only the pairs are broken up as well."""
    s, b, v, sec = t.seller.values, t.buyer.values, t.base_amount.values, t.sec.values
    used, chosen = pick_loops(find_loops(s, b, v, sec, **kw), len(t))
    rng, chance = np.random.default_rng(seed), []
    for _ in range(shuffles):
        if buyers_only:
            s2, b2 = s, shuffle_buyers(s, b, sec, rng)
        else:
            p = shuffle_nearby(sec, rng)
            s2, b2 = s[p], b[p]
        u, _ = pick_loops(find_loops(s2, b2, v, sec, **kw), len(t))
        chance.append((v * u).sum() / v.sum())
    return used, chance, chosen


def group_row(args):
    name, accounts, t, shuffles = args
    v, q = t.base_amount.values, t.quote.values
    used, chance, chosen = returned_share(t, shuffles)
    _, buyers, _ = returned_share(t, shuffles, buyers_only=True)
    loose, loose_chance, loose_chosen = returned_share(t, shuffles, in_order=False)
    return dict(group=name, accounts=" ".join(map(str, accounts)), internal_trades=len(t), internal_quote=round(q.sum()),
                returned_share=round((v * used).sum() / v.sum(), 4), returned_share_quote=round((q * used).sum() / q.sum(), 4),
                chance_mean=round(np.mean(chance), 4), chance_max=round(max(chance), 4), loops=len(chosen),
                buyers_only_chance_mean=round(np.mean(buyers), 4), buyers_only_chance_max=round(max(buyers), 4),
                any_order_share=round((v * loose).sum() / v.sum(), 4), any_order_chance_mean=round(np.mean(loose_chance), 4),
                any_order_chance_max=round(max(loose_chance), 4), any_order_loops=len(loose_chosen))


def sensitivity_row(args):
    t, window, tol = args
    used, chance, _ = returned_share(t, 5, window=window, tol=tol)
    share = (t.base_amount.values * used).sum() / t.base_amount.sum()
    return dict(window_min=window // 60, size_tolerance=tol, returned_share=round(share, 4), chance_mean=round(np.mean(chance), 4))


def style(ax, title):
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=12)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#d9d9d9")
    ax.tick_params(colors=MUTED, length=0)
    ax.set_axisbelow(True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    out = Path(a.out)
    (out / "findings").mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    d = load(a.data)
    total = d.quote.sum()
    print(f"{len(d)} trades, {pd.unique(d[['buyer', 'seller']].values.ravel()).size} accounts, {total:.0f} quote, "
          f"{d.duplicated(['time_exchange', 'price', 'base_amount', 'taker_side', 'user_taker_id', 'user_maker_id']).sum()} repeated rows, "
          f"{(d.buyer == d.seller).sum()} trades with itself")

    pairs = screen_pairs(d)
    pairs.round(4).to_csv(out / "findings/pair_screen.csv", index=False)
    groups = connected(pairs)
    print("groups from the screen:", groups)
    assert RING in groups and PAIR in groups

    turnover = d.groupby("buyer").quote.sum().add(d.groupby("seller").quote.sum(), fill_value=0).sort_values(ascending=False)
    named = set(pairs.lo) | set(pairs.hi) | {797, 1002}   # controls must not contain any account the screen or the report names
    ranked = [int(x) for x in turnover.index if x not in named]
    jobs = [("ring of ten", RING, between(d, RING), 200)]
    jobs += [("screen: " + " ".join(map(str, g)), g, between(d, g), 20) for g in groups if g not in (RING, PAIR) and len(g) > 2]
    jobs += [(f"control: accounts ranked {k + 1} to {k + 10} by turnover", ranked[k:k + 10], between(d, ranked[k:k + 10]), 20) for k in (10, 20, 30, 40)]
    ring = between(d, RING)
    grid = [(ring, w, tol) for tol in (0.02, 0.05, 0.12, 0.20) for w in (300, 600, 1200, 1800, 3600)]
    with ProcessPoolExecutor(4) as ex:
        res = pd.DataFrame(ex.map(group_row, jobs))
        sens = pd.DataFrame(ex.map(sensitivity_row, grid))
    res.to_csv(out / "findings/return_by_group.csv", index=False)
    sens.to_csv(out / "findings/sensitivity.csv", index=False)
    print(res.drop(columns="accounts").to_string())
    print(sens.pivot(index="window_min", columns="size_tolerance", values="returned_share"))
    print(sens.pivot(index="window_min", columns="size_tolerance", values="chance_mean"))

    # loops of the ring, leg by leg
    _, chosen = pick_loops(find_loops(ring.seller.values, ring.buyer.values, ring.base_amount.values, ring.sec.values), len(ring))
    rows = []
    for n, (duration, spread, path) in enumerate(sorted(chosen, key=lambda f: min(f[2])), 1):
        for leg, x in enumerate(path, 1):
            r = ring.iloc[x]
            rows.append([n, leg, len(path), r.time_exchange, r.seller, r.buyer, r.base_amount, r.price, round(duration, 1), round(spread, 4)])
    loops = pd.DataFrame(rows, columns="loop leg legs time seller buyer base_amount price loop_seconds size_spread".split())
    loops.to_csv(out / "findings/ring_loops.csv", index=False)
    print("tokens in loops: %.0f of %.0f" % (loops.base_amount.sum(), ring.base_amount.sum()))
    print("median loop: %.0f seconds, size spread %.1f%%" % (np.median([c[0] for c in chosen]), 100 * np.median([c[1] for c in chosen])))
    moved = {x: ring.base_amount[ring.buyer == x].sum() - ring.base_amount[ring.seller == x].sum() for x in RING}
    whole = {x: d.base_amount[d.buyer == x].sum() - d.base_amount[d.seller == x].sum() for x in RING}
    cases = pd.DataFrame([
        ["ring of ten", " ".join(map(str, RING)), len(ring), round(ring.base_amount.sum(), 1), round(ring.quote.sum()), round(100 * ring.quote.sum() / total, 3),
         "strong", "one firm moving stock between its own accounts through the order book", "account owners, order IDs, fee tier or rebate of each account"],
        ["pair", " ".join(map(str, PAIR)), len(between(d, PAIR)), round(between(d, PAIR).base_amount.sum(), 1), round(between(d, PAIR).quote.sum()), round(100 * between(d, PAIR).quote.sum() / total, 3),
         "strong", "a test of an execution script, or records added to the dataset", "account owners, order IDs, whether the same schedule ran in other weeks"],
        ["large swaps", "797 1002", len(between(d, [797, 1002])), round(between(d, [797, 1002]).base_amount.sum(), 1), round(between(d, [797, 1002]).quote.sum()), round(100 * between(d, [797, 1002]).quote.sum() / total, 3),
         "weak", "a fast trader hitting the same resting orders twice", "a longer period, only two episodes in this week"],
    ], columns="case accounts trades base quote percent_of_week_volume strength ordinary_explanation what_would_settle_it".split())
    cases.to_csv(out / "findings/cases.csv", index=False)
    print(cases.iloc[:, :7].to_string())
    pd.DataFrame(dict(account=RING, fills=[((d.buyer == x) | (d.seller == x)).sum() for x in RING],
                      quote=[turnover[x] for x in RING],
                      share_inside_ring=[ring.quote[(ring.buyer == x) | (ring.seller == x)].sum() / turnover[x] for x in RING],
                      net_base_inside_ring=list(moved.values()), net_base_all_trades=list(whole.values()))).round(3).to_csv(out / "findings/ring_accounts.csv", index=False)
    print("ring: base traded inside %.1f, left after netting %.1f, net of all trades %.1f" % (ring.base_amount.sum(), sum(abs(x) for x in moved.values()) / 2, sum(whole.values())))
    hour = d.groupby(d.time_exchange.dt.floor("h")).quote.sum()
    ring_hour = ring.groupby(ring.time_exchange.dt.floor("h")).quote.sum().reindex(hour.index, fill_value=0)
    print("ring share of volume: week %.2f%%, busiest hour %.1f%%" % (100 * ring.quote.sum() / total, 100 * (ring_hour / hour).max()))

    # the pair: consecutive trades taken two by two
    p = between(d, PAIR).reset_index(drop=True)
    one, two = p.iloc[::2].reset_index(drop=True), p.iloc[1::2].reset_index(drop=True)
    trips = pd.DataFrame(dict(open_time=one.time_exchange, close_time=two.time_exchange, seller=one.seller, buyer=one.buyer, base_amount=one.base_amount,
                              open_price=one.price, close_price=two.price, minutes=((two.sec - one.sec) / 60).round(2),
                              same_size=one.base_amount == two.base_amount, reversed=(one.seller == two.buyer)))
    trips["result_58"] = np.where(one.buyer == 58, 1, -1) * one.base_amount * (two.price - one.price)
    trips.round(4).to_csv(out / "findings/pair_round_trips.csv", index=False)
    off = (p.time_exchange.dt.minute * 60 + p.time_exchange.dt.second + p.time_exchange.dt.microsecond / 1e6 + 150) % 300 - 150
    print("pair: %d trades, %.0f quote, %d of %d couples same size and reversed, %.1f%% within 10 s of a 5 minute mark, result for account 58 %.2f, %s to %s" % (
        len(p), p.quote.sum(), (trips.same_size & trips.reversed).sum(), len(trips), 100 * (off.abs() <= 10).mean(), trips.result_58.sum(), p.time_exchange.min(), p.time_exchange.max()))
    print("pair share of volume %.3f%%" % (100 * p.quote.sum() / total))

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    show = res[res.group.str.startswith(("ring", "control"))].iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    y = np.arange(len(show))
    ax.hlines(y, show.chance_mean * 100, show.returned_share * 100, color="#d9d9d9", lw=2)
    ax.scatter(show.chance_mean * 100, y, s=70, color=GREY, label="same trades, pairs shuffled in time", zorder=3)
    ax.scatter(show.returned_share * 100, y, s=70, color=BLUE, label="observed", zorder=4)
    x, yy = show.returned_share.iloc[-1] * 100, y[-1]
    ax.annotate(f"{x:.0f}%", (x, yy), xytext=(8, -4), textcoords="offset points", color=INK)
    ax.annotate(f"{show.chance_mean.iloc[-1] * 100:.0f}%", (show.chance_mean.iloc[-1] * 100, yy), xytext=(0, 9), textcoords="offset points", ha="center", color=MUTED)
    ax.set_yticks(y, ["Ring of ten" if g.startswith("ring") else "Accounts ranked " + g.split("ranked ")[1].split(" by")[0] for g in show.group], color=INK)
    ax.set_xlim(0, 60); ax.set_ylim(-0.6, len(show) - 0.3); ax.grid(axis="x", color="#eeeeee")
    ax.set_xlabel("% of tokens traded inside the group that came back to the sender within 30 minutes", color=MUTED)
    ax.legend(frameon=False, loc="lower right", labelcolor=INK)
    style(ax, "In the ring, tokens come back far more often than by chance")
    fig.savefig(out / "figures/returned_share.png", dpi=160, bbox_inches="tight"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    for tol, color, name in ((0.20, "#8cbcf0", "sizes within 20%"), (0.12, BLUE, "sizes within 12%"), (0.05, "#0f4b91", "sizes within 5%")):
        z = sens[sens.size_tolerance == tol]
        ax.plot(z.window_min, z.returned_share * 100, color=color, lw=2, marker="o", ms=6)
        ax.annotate(name, (60, z.returned_share.iloc[-1] * 100), xytext=(8, 3 if tol == 0.05 else -4), textcoords="offset points", color=INK)
    z = sens[sens.size_tolerance == 0.20]
    ax.plot(z.window_min, z.chance_mean * 100, color=GREY, lw=2, marker="o", ms=6)
    ax.annotate("20%, shuffled", (60, z.chance_mean.iloc[-1] * 100), xytext=(8, -10), textcoords="offset points", color=MUTED)
    ax.set_xticks([5, 10, 20, 30, 60]); ax.set_xlim(3, 76); ax.set_ylim(0, 70); ax.grid(axis="y", color="#eeeeee")
    ax.set_xlabel("time allowed for the loop to close, minutes", color=MUTED); ax.set_ylabel("% of ring tokens in closed loops", color=MUTED)
    style(ax, "The loops show up only when small size differences are allowed")
    fig.savefig(out / "figures/sensitivity.png", dpi=160, bbox_inches="tight"); plt.close(fig)

    first = p[p.sec <= p.sec.iloc[0] + 6 * 3600]
    inv = (np.where(first.buyer == 58, 1, -1) * first.base_amount).cumsum()
    fig, ax = plt.subplots(figsize=(8.5, 3.2))
    ax.axhline(0, color="#d9d9d9", lw=1)
    ax.step(first.time_exchange, inv, where="post", color=BLUE, lw=2)
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M")); ax.grid(axis="y", color="#eeeeee")
    ax.set_xlabel("24 September 2026, time as in the file", color=MUTED); ax.set_ylabel("tokens received from 8240", color=MUTED)
    style(ax, "Account 58 hands every lot straight back to 8240")
    fig.savefig(out / "figures/pair_inventory.png", dpi=160, bbox_inches="tight"); plt.close(fig)


if __name__ == "__main__":
    main()
