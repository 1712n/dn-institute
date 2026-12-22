"""Execution surveillance, issue 1236. Run with the unmodified challenge CSV."""
import argparse
import hashlib
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DIGEST = "4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414"
BLOCK = ["ms", "side", "price_tick"]
SPLIT = 3 * 86400000
REPS = 9999


def read_tape(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Input differs from the original CSV. Check the download and line endings.")
    x = pd.read_csv(path)
    assert list(x) == ["time_exchange", "price", "base_amount", "taker_side",
                       "user_taker_id", "user_maker_id"]
    assert not x.isna().any().any()
    x.columns = ["time", "price", "qty", "side", "taker", "maker"]
    x["line"] = np.arange(2, len(x) + 2)
    x["repeated"] = x.duplicated(list(x.columns[:6]))
    dt = pd.to_datetime(x.time, format="%Y-%m-%dT%H:%M:%S.%f")
    assert dt.is_monotonic_increasing and (dt.dt.microsecond % 1000 == 0).all()
    assert x.time.str.endswith("0000").all()
    x["ms"] = (dt - dt.iloc[0].normalize()) // pd.Timedelta(milliseconds=1)
    x["day"] = x.time.str[:10]
    assert set(x.side) == {"BUY", "SELL"} and (x[["price", "qty"]] > 0).all().all()
    for col, field, scale in [("price", "price_tick", 10000), ("qty", "lots", 10)]:
        x[field] = (x[col] * scale).round().astype("int64")
        assert (x[field] / scale == x[col]).all()
    x["quote"] = x.price_tick * x.lots / 100000
    x["buy"] = np.where(x.side == "BUY", x.taker, x.maker)
    x["sell"] = np.where(x.side == "SELL", x.taker, x.maker)
    x["signed"] = np.where(x.side == "BUY", x.lots, -x.lots)
    return x


def role_screen(x):
    # Inclusion-exclusion: require a single other execution with BOTH roles changed.
    def count(cols):
        return x.groupby(cols, sort=False).line.transform("size")

    tagged = x.assign(hit=(count(BLOCK) - count(BLOCK + ["taker"])
                           - count(BLOCK + ["maker"]) + count(BLOCK + ["taker", "maker"])) > 0)
    def rate(role):
        groups = tagged.groupby([role, "ms", "side"], sort=False).hit.max()
        return groups.groupby(level=0).agg(["size", "mean"]).add_prefix(role + "_")

    result = rate("maker").join(rate("taker"), how="inner").rename_axis("account")
    result["score"] = result[["maker_mean", "taker_mean"]].min(axis=1)
    result["support"] = result[["maker_size", "taker_size"]].min(axis=1)
    return result.sort_values("score", ascending=False, kind="stable")


def maker_core(x, floor):
    # Edge i-j requires mutual dependence on the other as a taker.
    f = x.groupby(["maker", "taker"]).quote.sum()
    f = f / f.groupby(level=0).transform("sum")
    reverse = f.swaplevel().rename_axis(["maker", "taker"])
    edges = pd.concat([f.rename("share"), reverse.rename("reverse")], axis=1, join="inner")
    assert np.allclose(edges.reverse, f.reindex(edges.index.swaplevel()).to_numpy())
    edges = edges[edges[["share", "reverse"]].ge(floor).all(axis=1)].reset_index()
    while len(edges):
        degree = edges.groupby("maker").size()
        keep = degree[degree >= 5].index
        trimmed = edges[edges.maker.isin(keep) & edges.taker.isin(keep)]
        if len(trimmed) == len(edges):
            break
        edges = trimmed
    return set(edges.maker), edges[edges.maker < edges.taker].copy()


def packets(x):
    return x.groupby(["ms", "taker", "side"], sort=True).agg(
        signed=("signed", "sum"), quote=("quote", "sum"), fills=("line", "size"),
        makers=("maker", "nunique"), first_line=("line", "first"),
        lines=("line", lambda s: "|".join(map(str, s)))).reset_index()


def lag_pairs(p, left, right, seconds):
    # Keep only isolated time matches, before comparing signs or sizes.
    a = p.index[p.taker == left].to_numpy()
    b = p.index[p.taker == right].to_numpy()
    clock = p.ms.to_numpy()
    i, j = np.nonzero(np.abs(clock[a, None] - clock[b]) <= seconds * 1000)
    isolated = (np.bincount(i)[i] == 1) & (np.bincount(j)[j] == 1)
    return a[i[isolated]], b[j[isolated]]


def near_reverse(u, v, tolerance):
    return (np.sign(u) != np.sign(v)) & (np.abs(u + v) <= tolerance * np.maximum(abs(u), abs(v)))


def permutation_counts(ms, qty, i, j, labels, tol, seed):
    # Block permutations retain the event clock, each sign and each day's size mix.
    rng = np.random.default_rng(seed)
    sim = np.tile(qty, (REPS, 1))
    keys = pd.DataFrame(dict(day=ms // 86400000, direction=np.sign(qty), account=labels))
    for ix in keys.groupby(list(keys.columns)).indices.values():
        sim[:, ix] = rng.permuted(sim[:, ix], axis=1)
    return near_reverse(sim[:, i], sim[:, j], tol).sum(axis=1)


def investigate(x, export, seed=1236):
    screen_log, core_log = [], []
    for period, tape in [("first_3d", x[x.ms < SPLIT]), ("last_4d", x[x.ms >= SPLIT]), ("week", x)]:
        scores = role_screen(tape)
        for min_count in (10, 20, 40):
            eligible = scores[scores.support >= min_count]
            high = eligible[eligible.score >= .90]
            screen_log.append(dict(period=period, min_per_role=min_count, eligible=len(eligible),
                                   selected="|".join(map(str, sorted(high.index))),
                                   highest_other=eligible[eligible.score < .90].score.max()))
            if period == "first_3d" and min_count == 20:
                selected = sorted(high.index)
        export("role_" + period, scores[scores.support >= 10].reset_index())
        for floor in (.01, .02, .03, .04, .05):
            members, edges = maker_core(tape, floor)
            core_log.append(dict(period=period, floor=floor, n=len(members), edges=len(edges),
                                 members="|".join(map(str, sorted(members)))))
            if period == "first_3d" and floor == .02:
                group = sorted(members)
            if period == "week" and floor == .02:
                export("core_edges", edges)
    export("screen_stability", pd.DataFrame(screen_log))
    export("core_stability", pd.DataFrame(core_log))
    assert len(selected) == 4 and len(group) == 10 and set(group).isdisjoint(selected)
    special = x.taker.isin(selected) | x.maker.isin(selected)
    kept = x[~special]
    sample = x[special].copy()
    other = kept.groupby(BLOCK).line.first()
    sample = sample.join(other.rename("outside_line"), on=BLOCK)
    sample["outside_line"] = sample.outside_line.astype("Int64")
    witness_log = []
    for role in ["maker", "taker"]:
        hits = sample[sample[role].isin(selected)].groupby([role, "ms", "side"]).outside_line.count()
        for account, h in hits.groupby(level=0):
            witness_log.append(dict(account=account, role=role, packets=len(h), anchored=(h > 0).sum()))
    export("outside_witnesses", pd.DataFrame(witness_log))
    export("anchored_rows", sample[["line", "time", "taker", "maker", "side", "price", "qty", "outside_line"]])
    p = packets(sample[sample.taker.isin(selected)])
    scans = []
    for left, right in combinations(selected, 2):
        direct = sample[sample.taker.isin([left, right]) & sample.maker.isin([left, right])]
        i, j = lag_pairs(p, left, right, 5)
        qty = p.signed.to_numpy()
        valid = near_reverse(qty[i], qty[j], .005)
        scans.append(dict(left=left, right=right, direct=len(direct), isolated=len(i),
                          mirrored=valid.sum(), quote_direct=direct.quote.sum()))
    pairs = pd.DataFrame(scans)
    export("six_pairs", pairs)
    l, r = map(int, pairs.loc[pairs.direct.idxmax(), ["left", "right"]])
    direct = x[x.taker.isin([l, r]) & x.maker.isin([l, r])].copy()
    signed = np.where(direct.buy == l, direct.lots, -direct.lots)
    assert direct.ms.is_unique
    first = np.arange(0, len(direct)-1, 2)
    second = first + 1
    rev = signed[first] == -signed[second]
    delay = np.diff(direct.ms.to_numpy())[::2] / 1000
    direct["round"] = np.arange(len(direct)) // 2 + 1
    direct["account_left"] = l
    direct["account_right"] = r
    direct["flow_left"] = signed / 10
    direct["cumulative_left"] = signed.cumsum() / 10
    export("direct_rows", direct[["line", "time", "round", "account_left", "account_right", "buy", "sell", "taker", "maker",
                                  "price", "qty", "quote", "flow_left", "cumulative_left"]])
    direct_sim = permutation_counts(direct.ms.to_numpy(), signed, first, second, l, 0, seed)
    left, right = map(int, pairs.loc[pairs.mirrored.idxmax(), ["left", "right"]])
    p = p[p.taker.isin([left, right])].reset_index(drop=True)
    qty = p.signed.to_numpy()
    sens = []
    for window in (2, 5, 10, 30):
        i, j = lag_pairs(p, left, right, window)
        for tol in (0, .0025, .005, .01, .02):
            ok = near_reverse(qty[i], qty[j], tol)
            sens.append(dict(window_s=window, tolerance=tol, candidates=len(i), matches=ok.sum()))
    export("timing_sensitivity", pd.DataFrame(sens))
    i, j = lag_pairs(p, left, right, 5)
    lag_sim = permutation_counts(p.ms.to_numpy(), qty, i, j, p.taker.to_numpy(), .005, seed+1)
    ok = near_reverse(qty[i], qty[j], .005)
    a = p.loc[i[ok]].reset_index(drop=True)
    b = p.loc[j[ok]].reset_index(drop=True)
    events = pd.concat([a.add_prefix("left_"), b.add_prefix("right_")], axis=1)
    events["lag_s"] = (b.ms - a.ms) / 1000
    events["gap_pct"] = 100 * (a.signed + b.signed).abs() / np.maximum(a.signed.abs(), b.signed.abs())
    events["gross_quote"] = a.quote + b.quote
    events["offset_pct"] = 100 * (1 - (a.signed + b.signed).abs() / (a.signed.abs() + b.signed.abs()))
    events["day"] = pd.Timestamp("2026-09-21") + pd.to_timedelta(a.ms // 86400000, unit="D")
    # Quote cost of buying back the smaller leg at observed packet VWAPs.
    # This excludes any unmatched position and all fees.
    vwap_a = a.quote / (a.signed.abs() / 10)
    vwap_b = b.quote / (b.signed.abs() / 10)
    events["buy_vwap"] = np.where(a.signed > 0, vwap_a, vwap_b)
    events["sell_vwap"] = np.where(a.signed < 0, vwap_a, vwap_b)
    events["matched_base"] = np.minimum(a.signed.abs(), b.signed.abs()) / 10
    events["cross_cost"] = (events.buy_vwap - events.sell_vwap) * events.matched_base
    events["cost_bps"] = 10000 * (events.buy_vwap / events.sell_vwap - 1)
    events["left_time"] = pd.Timestamp("2026-09-21") + pd.to_timedelta(a.ms, unit="ms")
    events["right_time"] = pd.Timestamp("2026-09-21") + pd.to_timedelta(b.ms, unit="ms")
    export("mirror_events", events)
    mirror_lines = {int(n) for lines in [*a.lines, *b.lines] for n in lines.split("|")}
    assert len(mirror_lines) == (a.fills + b.fills).sum()
    assert not mirror_lines.intersection(direct.line)
    mirror_removed = x[~x.line.isin(mirror_lines)]
    restricted = pd.concat([a, b], ignore_index=True)
    ix = np.arange(len(a))
    paired_only = permutation_counts(restricted.ms.to_numpy(), restricted.signed.to_numpy(),
                                     ix, ix + len(a), restricted.taker.to_numpy(), .005, seed + 2)
    sims = pd.DataFrame({"direct_reversals": direct_sim, "mirror_pairs": lag_sim, "matched_only": paired_only})
    export("shuffle_distribution", sims.value_counts().rename("replicates").reset_index())
    export("shuffle_summary", pd.DataFrame([dict(test=k, observed=n, replicates=REPS, mean=v.mean(),
                                                  q99=np.quantile(v, .99), maximum=v.max(), at_least=(v>=n).sum())
                                        for k, n, v in [("direct", rev.sum(), direct_sim), ("mirror", len(events), lag_sim),
                                                        ("matched_only", len(events), paired_only)]]))
    # Remove all four at once. Place each time bucket on the original exchange clock.
    impact = []
    for seconds in (1, 60, 300, 3600):
        def bars(frame):
            return frame.groupby(frame.ms // (seconds * 1000)).agg(
                low=("price_tick", "min"), high=("price_tick", "max"),
                quote=("quote", "sum"), lots=("lots", "sum"))

        full = bars(x)
        reduced = bars(kept).reindex(full.index)
        high = full.high > reduced.high
        low = full.low < reduced.low
        damage = (full.lots - reduced.lots) / full.lots
        impact.append(dict(bucket_seconds=seconds, buckets=len(full), lost=reduced.lots.isna().sum(),
                           affected=damage.gt(0).sum(), high_changed=high.sum(), low_changed=low.sum(),
                           either_changed=(high|low).sum(), max_removed_fraction=damage.max()))
        if seconds == 60:
            bars_1m = full.copy()
            bars_1m_reduced = reduced.copy()
            less = bars(mirror_removed).reindex(full.index)
            audit = pd.DataFrame(dict(full_quote=full.quote, kept_quote=reduced.quote,
                                      full_high=full.high/10000, full_low=full.low/10000,
                                      retained_high=reduced.high/10000, retained_low=reduced.low/10000,
                                      mirror_high=less.high/10000, mirror_low=less.low/10000,
                                      removed_base_share=damage, high_shift_ticks=full.high-reduced.high,
                                      low_shift_ticks=reduced.low-full.low))
            audit.index = pd.Timestamp("2026-09-21") + pd.to_timedelta(audit.index, unit="min")
            export("affected_minutes", audit[audit.removed_base_share > 0].rename_axis("minute").reset_index())
    export("bar_impact", pd.DataFrame(impact))

    inside = x.taker.isin(group) & x.maker.isin(group)
    outside = x.taker.isin(group) ^ x.maker.isin(group)
    external = x[outside].copy()
    external["member"] = np.where(external.taker.isin(group), external.taker, external.maker)
    external["flow"] = np.where(external.buy == external.member, external.lots, -external.lots)
    core = x[inside].copy()
    core["packet_quote"] = x.groupby(["ms", "taker", "side"]).quote.transform("sum").loc[inside]
    core["other_makers"] = x.groupby(["ms", "taker", "side"]).maker.transform("nunique").loc[inside] - 1
    export("core_rows", core[["line", "time", "taker", "maker", "side", "price", "qty",
                              "quote", "packet_quote", "other_makers"]])
    accounts = []
    for account in group:
        m = x.maker == account
        t = x.taker == account
        internal_net = core.loc[core.buy == account, "lots"].sum() - core.loc[core.sell == account, "lots"].sum()
        ext = external[external.member == account]
        accounts.append(dict(account=account, maker_internal_share=x.loc[m & inside, "quote"].sum()/x.loc[m, "quote"].sum(),
                            taker_internal_share=x.loc[t & inside, "quote"].sum()/x.loc[t, "quote"].sum(),
                            internal_net_base=internal_net/10, external_net_base=ext.flow.sum()/10,
                            total_net_base=(internal_net+ext.flow.sum())/10, external_gross_base=ext.lots.sum()/10))
    accounts = pd.DataFrame(accounts)
    export("core_accounts", accounts)
    # A row index lets reviewers audit the external-only test without joining identifiers.
    export("external_rows", external[["line", "time", "taker", "maker", "side",
                                      "member", "flow", "price", "qty"]])
    # Offset of third-party flows across members. Retain each member's hourly trajectory
    # up to a circular phase shift. Internal volume is excluded from both sides.
    risk = []
    for minutes in (1, 5, 15):
        width = 60 // minutes
        net = external.groupby([external.ms // (minutes * 60000), "member"]).flow.sum().unstack(fill_value=0)
        net = net.reindex(index=range(168 * width), columns=group, fill_value=0)
        flows = net.to_numpy().reshape(168, width, len(group))
        if minutes == 5:
            net.index = pd.Timestamp("2026-09-21") + pd.to_timedelta(net.index * minutes, unit="min")
            export("external_flow_5m", (net/10).rename_axis("start").reset_index())
        rng = np.random.default_rng(seed + minutes)
        obs = np.abs(flows.sum(axis=2)).sum()
        denom = np.abs(flows).sum()
        totals = []
        for _ in range(999):
            shift = rng.integers(0, width, (168, 1, len(group)))
            cols = (np.arange(width)[None, :, None] + shift) % width
            shuffled = np.take_along_axis(flows, cols, axis=1)
            totals.append(np.abs(shuffled.sum(axis=2)).sum())
        risk.append(dict(minutes=minutes, member_abs_base=denom/10, pooled_abs_base=obs/10,
                         offset=1-obs/denom, null_median=1-np.median(totals)/denom,
                         null_99=1-np.quantile(totals, .01)/denom,
                         null_at_least=int((np.array(totals)<=obs).sum()), replicates=len(totals)))
    export("external_offsets", pd.DataFrame(risk))
    # Contrast with a frequent pair chosen by the largest directed execution count.
    market = x.groupby(["taker","maker"]).size().idxmax()
    control = x[(x.taker.isin(market)) & (x.maker.isin(market))]
    slices = dict(tape=x, repeated=x[x.repeated], four_accounts=sample, direct=direct,
                  direct_external=sample[(sample.taker.isin([l,r])) ^ (sample.maker.isin([l,r]))],
                  mirror_all=x[x.taker.isin([left,right]) | x.maker.isin([left,right])],
                  core_internal=core, core_external=external, most_frequent_pair=control)
    ledger = []
    for name, f in slices.items():
        ledger.append(dict(sample=name, rows=len(f), timestamps=f.ms.nunique(), quote=f.quote.sum(),
                           base=f.lots.sum()/10, accounts=len(set(f.maker)|set(f.taker)),
                           repeated=f.repeated.sum(), market_pct=f.quote.sum()/x.quote.sum()*100))
    export("ledger", pd.DataFrame(ledger))
    daily = []
    for day, frame in x.groupby("day"):
        d = direct[direct.day == day]
        ev = events[events.day == pd.Timestamp(day)]
        daily.append(dict(day=day, rows=len(frame), quote=frame.quote.sum(), direct_rows=len(d),
                          direct_quote=d.quote.sum(), near_pairs=len(ev), near_quote=ev.gross_quote.sum(),
                          core_rows=(inside & x.day.eq(day)).sum(), core_quote=core.loc[core.day==day,"quote"].sum()))
    export("daily", pd.DataFrame(daily))
    ctrl_net = control.loc[control.buy==market[0],"lots"].sum() - control.loc[control.sell==market[0],"lots"].sum()
    maker_by_line = x.set_index("line").maker.to_dict()

    def maker_set(lines):
        return {maker_by_line[int(line)] for line in lines.split("|")}

    summary = dict(first=x.time.iloc[0], last=x.time.iloc[-1], self_trades=(x.taker==x.maker).sum(),
                   positive_cost=(events.cross_cost>0).sum(), total_cost=events.cross_cost.sum(),
                   median_cost_bps=events.cost_bps.median(),
                   changed_by_mirrors=((less.high < bars_1m.high) | (less.low > bars_1m.low)).sum(),
                   pairs=x.assign(lo=np.minimum(x.taker,x.maker),hi=np.maximum(x.taker,x.maker)).groupby(["lo","hi"]).ngroups,
                   direct_reversals=rev.sum(), direct_median_seconds=np.median(delay),
                   direct_offphase=(signed[1:-1:2]==-signed[2::2]).sum(),
                   direct_price_changes=(direct.price_tick.to_numpy()[first]!=direct.price_tick.to_numpy()[second]).sum(),
                   direct_other_trades_between=sum(((np.searchsorted(slices["direct_external"].ms, direct.ms.to_numpy()[second], side="left") -
                                                     np.searchsorted(slices["direct_external"].ms, direct.ms.to_numpy()[first], side="right"))>0)),
                   direct_left_quote_cash=-np.sum(signed * direct.price_tick.to_numpy())/100000,
                   direct_median_base=np.median(np.abs(signed))/10,
                   mirrored_events=len(events), mirrored_rows=(a.fills+b.fills).sum(),
                   mirrored_quote=events.gross_quote.sum(), median_lag_s=events.lag_s.median(),
                   min_lag_s=events.lag_s.min(), max_lag_s=events.lag_s.max(), median_gap_pct=events.gap_pct.median(),
                   left_first=(events.lag_s>0).sum(), left_buys=(a.signed>0).sum(),
                   shared_maker=sum(bool(maker_set(la) & maker_set(lb)) for la,lb in zip(a.lines,b.lines)),
                   mirror_equal=(events.gap_pct==0).sum(), uncovered_rows=sample.outside_line.isna().sum(),
                   core_external_net=external.flow.sum()/10, core_multi=(core.other_makers>0).sum(),
                   core_maker_fraction=core.quote.sum()/x.loc[x.maker.isin(group),"quote"].sum(),
                   core_taker_fraction=core.quote.sum()/x.loc[x.taker.isin(group),"quote"].sum(),
                   control_ids="|".join(map(str,market)), control_imbalance=abs(ctrl_net)/control.lots.sum())
    export("summary", pd.DataFrame([summary]))
    assert np.array_equal(less[["high", "low"]], bars_1m_reduced[["high", "low"]])
    assert len(direct) == 2 * rev.sum() and (direct.groupby("round").day.nunique() == 1).all()
    assert len(core) == core.ms.nunique()
    return scores, events, pd.DataFrame(risk), direct, accounts, summary


def draw(out, scores, events, risk, direct, accounts, summary):
    figdir = out / "figures"
    figdir.mkdir(exist_ok=True)
    ink, blue, rust, grid = "#173146", "#116e85", "#bb4b2d", "#dce6ea"
    plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":10, "text.color":ink,
                         "axes.labelcolor":ink, "axes.edgecolor":grid, "axes.titleweight":"bold",
                         "axes.titlepad":14, "xtick.color":ink, "ytick.color":ink,
                         "axes.spines.top":False, "axes.spines.right":False})

    def save(fig, name):
        fig.savefig(figdir / name, dpi=165, facecolor="white", bbox_inches="tight")
        plt.close(fig)

    eligible = scores[scores.support >= 20]
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(11.8, 4.3), layout="constrained")
    ax.scatter(eligible.support, 100*eligible.score, color=blue, alpha=.58, s=22)
    leads = eligible[eligible.score >= .9]
    ax.scatter(leads.support, 100*leads.score, color=rust, s=40)
    ax.annotate("58 and 8240 overlap", (leads.support.max(), 100),
                xytext=(12,-5), textcoords="offset points", color=rust, weight="bold")
    ax.annotate("3044 and 10228", (leads.support.min(), 100),
                xytext=(-32,-24), textcoords="offset points", color=rust, weight="bold")
    ax.set(xscale="log", xlabel="Fewer of the two role counts (log scale)",
           ylabel="Lower role overlap rate (%)", ylim=(-4,108))
    ax.set_title("Four accounts share a price anchor every time", loc="left")
    ax.grid(axis="y", color=grid)
    ax.set_axisbelow(True)
    day = pd.to_datetime(direct.time).dt.day
    days = np.arange(21,28)
    counts = day.value_counts().reindex(days,fill_value=0)
    other = events.day.dt.day.value_counts().reindex(days,fill_value=0)
    bx.bar(days-.18, counts/2, width=.36, color=blue, label="58 / 8240   exact returns")
    bx.bar(days+.18, other, width=.36, color=rust, label="3044 / 10228   opposite packets")
    bx.set(xticks=days, xlabel="September 2026, exchange date", ylabel="Episodes", ylim=(0,160))
    bx.set_title("Only one pair trades directly", loc="left")
    bx.legend(frameon=False, loc="upper right", fontsize=9)
    bx.grid(axis="y", color=grid)
    bx.set_axisbelow(True)
    for k in days:
        for xx, yy in [(k-.18,counts[k]/2),(k+.18,other[k])]:
            if yy:
                bx.text(xx, yy+2, str(int(yy)), ha="center", fontsize=9)
    save(fig, "screen.png")

    fig, (ax, bx) = plt.subplots(1, 2, figsize=(11.8, 4.5), layout="constrained")
    for is_buy, color, label in [(True, blue, "3044 buys first"), (False, rust, "3044 sells first")]:
        z = events[(events.left_signed > 0) == is_buy]
        ax.scatter(z.lag_s, z.gap_pct, color=color, alpha=.84, label=label, s=30)
    ax.set(xlabel="Time from 3044 to 10228 (seconds)", ylabel="Size difference / larger leg (%)",
           xlim=(0,5), ylim=(-.025,.55))
    ax.axhline(.5, color=ink, linestyle="--", linewidth=1)
    ax.set_title(f"Account 3044 leads all {len(events)} episodes", loc="left")
    ax.legend(loc="lower right", fontsize=9, framealpha=.92)
    bars = pd.read_csv(out / "findings" / "affected_minutes.csv")
    largest = bars.eval("high_shift_ticks + low_shift_ticks").idxmax()
    row = bars.loc[largest]
    for k, prefix, color in [(0,"full",rust),(1,"retained",blue)]:
        lo, hi = row[prefix+"_low"], row[prefix+"_high"]
        bx.plot([k,k],[lo,hi], lw=13, color=color, solid_capstyle="butt")
        for value in (lo,hi):
            bx.text(k+.08, value, f"{value:.3f}", va="center", ha="left", color=color, weight="bold")
    bx.set(xticks=[0,1], xticklabels=["Full tape","Four accounts removed"],
           xlim=(-.48,1.53), ylabel="Execution price (quote per base)",
           xlabel=str(row.minute) + "   /   one-minute range")
    bx.set_title("Largest change in a one-minute price range", loc="left")
    for axis in (ax,bx):
        axis.set_axisbelow(True)
        axis.grid(axis="y", color=grid)
    save(fig, "mirror.png")

    fig, (ax,bx) = plt.subplots(1,2,figsize=(11.8,4.7),layout="constrained")
    ordered = accounts.sort_values("external_net_base")
    ax.barh(ordered.account.astype(str), ordered.external_net_base,
            color=np.where(ordered.external_net_base > 0, blue, rust))
    ax.axvline(0,color=ink,lw=.8)
    ax.set(xlabel="Net base bought from third parties",ylabel="Account ID")
    ax.set_title("External flow nets to zero across the group", loc="left")
    ax.xaxis.set_major_formatter("{x:,.0f}")
    bx.set_title("Third-party flows offset within minutes", loc="left")
    pos = np.arange(len(risk))
    bx.bar(pos-.19,100*risk.offset,width=.38,color=blue,label="Observed")
    bx.bar(pos+.19,100*risk.null_median,width=.38,color="#a4bdcd",label="Shifted median")
    bx.scatter(pos+.19,100*risk.null_99,marker="_",s=340,color=ink,label="Shifted 99th percentile")
    bx.set(xticks=pos,xticklabels=risk.minutes.astype(str),xlabel="Bin width (minutes)",
           ylabel="Offset across accounts (%)",ylim=(0,75))
    bx.legend(frameon=False,fontsize=9)
    bx.grid(axis="y",color=grid)
    bx.set_axisbelow(True)
    save(fig, "offsets.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    x = read_tape(args.csv)
    for name, frame in [("findings", x), ("sensitivity", x[~x.repeated])]:
        target = args.out / name
        target.mkdir(parents=True, exist_ok=True)

        def export(stem, table):
            if name == "findings" or stem in {"ledger","summary","external_offsets","screen_stability","core_stability","six_pairs"}:
                table.to_csv(target / (stem + ".csv"), index=False, float_format="%.8f", lineterminator="\n")

        result = investigate(frame, export)
        if name == "findings":
            primary = result
        print(name, len(frame), result[-1])
    draw(args.out, *primary)


if __name__ == "__main__":
    main()
