"""Labeled evaluation: where the screen puts the cases we can label from
outside the data, under both book modes.

Positives (outside evidence that the wallet traded on non-public information):
  google_charged      charged: SDNY complaint and CFTC             event 59297
  p2p_team            admitted by the team (Cointelegraph, X post) event 270550
  axiom_known_case    press-alleged                               event 225752
  beast_games_panews  press-flagged by PANews; small dollars       event 151910
  halftime_covers     press-flagged by Covers (2026-02-09)        event 28829
                      (only once the halftime events are in the population)
  maduro_charged      charged (CFTC v. Van Dyke); event 16180 is outside the
                      slice, so its row is copied from the separate calibration
                      replay (replay.csv in the run folder, rank at its public clock)
Negatives (outside evidence that the early trade used public information):
  google_0304_sweeper  bought d4vd YES in 40-share clips from 03:04:11 UTC on
                       2025-12-04, at the first sweep in the tape, which sets the clock
  spotify_first_buyer  first large buyer at the 2025-12-01 19:43 UTC spike;
                       exposed-staging-file story (own tape read; T3 press)
  time_post_leak       every TIME Person of the Year book (event 28833) whose
                       first fill is after the market clock 21:39:04 UTC on
                       2025-12-10 (the leak was public by 22:01:13)
Placebo events: the events decided by public data or by nobody
(data/placebo_events.csv). With the placebo exclusion switched off, count the
placebo books in the pooled top K against the number expected from their share
of qualifying books. A ratio near 1 means the score alone does not tell
decider-controlled events from public-data ones and the exclusion list does
that work.
Reaction share: for the pooled top K, how many books sit in events with a
market clock (books_in_clocked_events), how many of those spent $1,000 or more
on paying tokens before the clock (books_with_1000_pre_clock: the books
data/anticipation.csv covers), and how many of those spent more after the clock
than before (mostly_after_clock) or not (mostly_before_clock). A book in a
clocked event with no anticipation row bought under $1,000 of paying tokens
before the clock: a late or losing book, counted in neither of the last two.
(Until 2026-10-30 the second column was named books_with_market_clock.)

Outputs: data/evaluation.csv (labeled books), data/evaluation_placebo.csv,
data/evaluation_reaction.csv. Usage: python evaluation.py
"""
import sys

import pandas as pd

import config as C
import signals
from controls import load_out_of_scope, load_placebo, load_public_clock

MODES = {"end": ("books.parquet", ""), "peak": ("books_peak.parquet", "_peak")}
TOP_K = (20, 100, 500, 1000)
CASES = [
    ("google_charged", "positive", "charged (SDNY, CFTC)", "0xee50a31c3f5a7c77824b12a941a54388a2827ed6", "59297"),
    ("p2p_team", "positive", "admitted by the team", "0xda2931cff103294e80e29e531f91ef2911d328e9", "270550"),
    ("axiom_known_case", "positive", "press-alleged", "0x1d9af60c679cd0b577c3c4ccb4b1a4be4174426d", "225752"),
    ("beast_games_panews", "positive", "press-flagged (PANews)", "0xa1f3cf8ba7410956a2955d5300a9be7ff1dbc07e", "151910"),
    # held out (the plan of 2026-10-29), present once the halftime events are added (extend_population.py)
    ("halftime_covers", "positive", "press-flagged (Covers, 2026-02-09)", "0x40d9ac81a425f14d2c490c41ac8969c0cbcfd472", "28829"),
    ("google_0304_sweeper", "negative", "first sweep at the leak (clock read from the tape)", "0x6b592c31f9a267ffeea69b889ab4b212320ad12a", "59297"),
    ("spotify_first_buyer", "negative", "public leak reader (own tape read; T3 press)", "0x668d85d791049bf0100e557a72c7ed4dc97297d2", "79118"),
]
TIME_EVENT, TIME_CLOCK = "28833", pd.Timestamp("2025-12-10T21:39:04Z").timestamp()


def mm_tags(suffix):
    mm = pd.read_csv(C.DATA / f"market_makers{suffix}.csv", dtype={"proxy_wallet": str})
    return dict(zip(mm["proxy_wallet"], mm["is_mm"].astype(bool)))


def ranked_with_events(books, placebo, mm):
    ranked, full = signals.score(books, placebo=placebo, mm_tags=mm)
    ranked["event_rank"] = ranked.groupby("event_id")["score"].rank(ascending=False, method="first").astype(int)
    ranked["event_books"] = ranked.groupby("event_id")["score"].transform("size")
    return ranked, full


def case_row(mode, label, cls, basis, wallet, eid, ranked, full, clock):
    base = {"mode": mode, "label": label, "class": cls, "basis": basis, "wallet": wallet, "event_id": eid}
    f = full[(full["proxy_wallet"] == wallet) & (full["event_id"].astype(str) == eid)]
    if f.empty:
        return {**base, "status": "no book in this mode"}
    f = f.iloc[0]
    r = ranked[(ranked["proxy_wallet"] == wallet) & (ranked["event_id"].astype(str) == eid)]
    row = {**base, "event_title": f["event_title"], "cost_usd": round(f["cost_usd"], 2), "score": round(f["score"], 4),
           "won_best": f.get("won_best"), "won_payoff": f.get("won_payoff"),
           "p_breakeven": round(f["p_breakeven"], 4) if "p_breakeven" in f and pd.notna(f["p_breakeven"]) else None,
           "realized_pnl_usd": round(f.get("realized_pnl_usd", float("nan")), 2),
           "first_fill_utc": pd.to_datetime(f["first_ts"], unit="s", utc=True).strftime("%Y-%m-%d %H:%M:%S"),
           "after_public_clock": bool(eid in clock and f["first_ts"] >= clock[eid])}
    if r.empty:
        return {**row, "status": "excluded: " + f["excluded"].strip(";").replace(";", ", ")}
    r = r.iloc[0]
    # the tied counts include the book itself: a position inside a tie is not a measurement
    return {**row, "status": "qualifying", "event_rank": int(r["event_rank"]), "event_books": int(r["event_books"]),
            "event_tied": int((ranked.loc[ranked["event_id"] == r["event_id"], "score"] == r["score"]).sum()),
            "pooled_rank": int(r["rank"]), "pooled_of": len(ranked), "pooled_tied": int((ranked["score"] == r["score"]).sum())}


def time_group(mode, ranked, full):
    g = full[(full["event_id"].astype(str) == TIME_EVENT) & (full["first_ts"] >= TIME_CLOCK)]
    q = ranked[(ranked["event_id"].astype(str) == TIME_EVENT) & (ranked["first_ts"] >= TIME_CLOCK)]
    excl = g.loc[g["excluded"] != "", "excluded"].str.split(";").explode()
    excl = excl[excl != ""].value_counts().to_dict()
    return {"mode": mode, "label": "time_post_leak", "class": "negative",
            "basis": "public leak readers: TIME books first filled after the 21:39:04 UTC market clock",
            "event_id": TIME_EVENT, "event_title": "Time 2025 Person of the Year",
            "status": f"{len(g)} books, {len(q)} qualifying; excluded: {excl}",
            "pooled_rank": int(q["rank"].min()) if len(q) else None, "pooled_of": len(ranked),
            "cost_usd": round(g["cost_usd"].sum(), 2),
            "group_in_top100": int((q["rank"] <= 100).sum()), "group_in_top500": int((q["rank"] <= 500).sum())}


def maduro_row():
    rp = pd.read_csv(C.DATA / "replay.csv")
    m = rp[rp["case"] == "maduro_out_by"].sort_values("hours_before_clock").iloc[0]
    return {"mode": "end (calibration replay)", "label": "maduro_charged", "class": "positive",
            "basis": "charged (CFTC v. Van Dyke); event outside the slice",
            "wallet": "0x31a56e9e690c621ed21de08cb559e9524cdb8ed9", "event_id": "16180",
            "event_title": "Maduro out by...?", "status": f"qualifying at cutoff {m['cutoff_utc']} (replay.csv)",
            "event_rank": int(m["target_rank"]), "event_books": int(m["books_qualifying"]),
            "cost_usd": m["target_cost_usd"], "score": m["target_score"]}


def placebo_rates(mode, books, placebo, mm):
    ranked, _ = signals.score(books, placebo=frozenset(), mm_tags=mm)
    is_pl = ranked["event_id"].astype(str).isin(set(map(str, placebo)))
    share = float(is_pl.mean())
    rows = []
    for k in TOP_K:
        obs = int(is_pl.head(k).sum())
        rows.append({"mode": mode, "top_k": k, "placebo_books_observed": obs, "expected_at_base_rate": round(k * share, 1),
                     "ratio": round(obs / (k * share), 2) if share else None,
                     "placebo_share_of_qualifying": round(share, 4), "qualifying_without_placebo_exclusion": len(ranked)})
    return rows


def clocked_events():
    """Events with at least one clock unit, as anticipation.py builds them: a
    jump of MIN_JUMP or more on a market that resolved YES (negative-risk
    events) or on any of the event's markets (independent binary markets)."""
    from anticipation import MIN_JUMP
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str).drop_duplicates("event_id")
    neg = dict(zip(pop["event_id"], pop["neg_risk"].astype(str).str.lower() == "true"))
    mc = pd.read_csv(C.DATA / "market_clock.csv", dtype={"event_id": str})
    mc = mc[(mc["jump_size"] >= MIN_JUMP) & mc["event_id"].isin(neg)]
    ok = mc[[(w == "Yes") if neg[e] else True for e, w in zip(mc["event_id"], mc["winner"])]]
    return set(ok["event_id"])


def reaction_share(mode, ranked):
    a = pd.read_csv(C.DATA / "anticipation.csv", dtype={"proxy_wallet": str, "event_id": str})
    if "std_row" in a.columns:  # 2026-10-30 file: the standard-clock rows only
        a = a[a["std_row"].astype(bool)]
    a = a.groupby(["proxy_wallet", "event_id"], as_index=False)[["paying_cost_pre", "paying_cost_post"]].sum()
    r = ranked.assign(event_id=ranked["event_id"].astype(str)).merge(a, on=["proxy_wallet", "event_id"], how="left")
    clocked_ev = clocked_events()
    rows = []
    for k in TOP_K:
        top = r[r["rank"] <= k]
        # an anticipation row means $1,000+ of paying tokens bought before the clock
        over_floor = top["paying_cost_pre"].notna()
        tot = (top["paying_cost_pre"] + top["paying_cost_post"]).where(over_floor)
        mostly_after = (top["paying_cost_post"] > 0.5 * tot) & over_floor
        rows.append({"mode": mode, "top_k": k,
                     "books_in_clocked_events": int(top["event_id"].isin(clocked_ev).sum()),
                     "books_with_1000_pre_clock": int(over_floor.sum()),
                     "mostly_after_clock": int(mostly_after.sum()),
                     "mostly_before_clock": int((over_floor & ~mostly_after).sum())})
    return rows


def main():
    placebo = load_placebo()
    clock = load_public_clock()
    cases, pl, react = [], [], []
    keep = set(pd.read_csv(C.POPULATION_CSV, dtype=str)["event_id"]) - load_out_of_scope()
    for mode, (path, suffix) in MODES.items():
        books = signals.load_books(C.BOOKS / path)
        books = books[books["event_id"].astype(str).isin(keep)]
        mm = mm_tags(suffix)
        ranked, full = ranked_with_events(books, placebo, mm)
        for label, cls, basis, wallet, eid in CASES:
            cases.append(case_row(mode, label, cls, basis, wallet, eid, ranked, full, clock))
        cases.append(time_group(mode, ranked, full))
        pl += placebo_rates(mode, books, placebo, mm)
        react += reaction_share(mode, ranked)
        print(f"{mode}: {len(books)} books, {len(ranked)} qualifying", file=sys.stderr)
    cases.append(maduro_row())
    ev, pl, react = pd.DataFrame(cases), pd.DataFrame(pl), pd.DataFrame(react)
    ev.to_csv(C.DATA / "evaluation.csv", index=False)
    pl.to_csv(C.DATA / "evaluation_placebo.csv", index=False)
    react.to_csv(C.DATA / "evaluation_reaction.csv", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 70)
    print(ev[["mode", "label", "class", "status", "event_rank", "event_books", "pooled_rank", "pooled_of", "cost_usd",
              "after_public_clock"]].to_string(index=False), file=sys.stderr)
    print(pl.to_string(index=False), file=sys.stderr)
    print(react.to_string(index=False), file=sys.stderr)


if __name__ == "__main__":
    main()
