"""Point-in-time replay: would the screen have flagged a wallet before the
public knew?

Every other ranking in this study is computed after the event, on the whole
tape. A surveillance desk does not have the whole tape; it has the fills up to
now. This module truncates an event's tape at a cutoff, rebuilds every book
from the fills before it, scores them with the same function and exclusions
(cost floor, riskless, market-maker tag computed on the truncated books, so no
future information leaks in), and reports where a target wallet ranks.

The score uses no outcome information (signals.py), so it is computable at any
cutoff. Run it at a ladder of cutoffs ending at the event's public clock.

A step of final_rebuild.py, which writes replay.csv in the run folder.

Usage: python replay.py   (runs the configured cases, writes replay.csv in PM_DATA)
"""
import sys

import duckdb
import pandas as pd

import config as C
from books import correct_fee_rows, event_books, ladder_of, load_tapes, positions
from controls import tag_market_makers
from signals import score

H = 3600
D = 86400

# (label, event_id, population file, target wallet, public clock UTC,
#  cutoffs as offsets in seconds before the clock)
CASES = [
    # clock = when the information reached the market (data/public_clock.csv,
    # corrected 2026-10-26); the court's 03:45 is when Google caught the early
    # publication and was used here until 2026-10-29, when the plan moved it to the tape's clock.
    # Maduro: AP put the first explosions in Caracas at about 2 a.m. local (06:00 UTC); 05:50 keeps
    # every cutoff before that report (data/public_clock.csv)
    ("google_year_in_search", "59297", C.POPULATION_CSV,
     "0xee50a31c3f5a7c77824b12a941a54388a2827ed6", "2025-12-04T03:04:11Z",
     [42 * D, 35 * D, 28 * D, 21 * D, 14 * D, 7 * D, 3 * D, 2 * D, 1 * D, 6 * H, 1 * H, 60]),
    ("maduro_out_by", "16180", C.CANON / "calibration_population.csv",
     "0x31a56e9e690c621ed21de08cb559e9524cdb8ed9", "2026-01-03T05:50:00Z",
     [7 * D, 4 * D, 3 * D, 2 * D, 1 * D, 12 * H, 6 * H, 3 * H, 1 * H, 60]),
    ("microstrategy_650k", "69982", C.POPULATION_CSV,
     "0x98009921271623a77e967de26e9b2dc5da24532c", "2025-12-01T13:00:00Z",
     [14 * D, 10 * D, 7 * D, 3 * D, 1 * D, 60]),
]


def load_pop(path, eid):
    pop = pd.read_csv(path, dtype={"condition_id": str, "token_yes": str, "token_no": str,
                                   "event_id": str, "market_id": str})
    pop["neg_risk"] = pop["neg_risk"].astype(str).str.lower().eq("true")
    return pop[pop["event_id"] == eid]


def replay_case(con, label, eid, pop_path, target, clock, offsets):
    pe = load_pop(pop_path, eid)
    if pe.empty:  # the event closed outside this run's window
        print(f"  {label}: event {eid} not in {pop_path}; skipped", file=sys.stderr)
        return []
    tape, _ = correct_fee_rows(load_tapes(con, pe["condition_id"].dropna().tolist()))
    lad = None if bool(pe["neg_risk"].iloc[0]) else ladder_of(pe)  # as books.run
    t_clock = int(pd.Timestamp(clock).timestamp())
    rows = []
    for off in offsets:
        cut = t_clock - off
        tp = tape[tape["timestamp"] < cut]
        if tp.empty:
            continue
        bk = event_books(positions(tp), pe, tape=tp, ladder=lad)
        if bk.empty:
            continue
        bk["event_id"] = eid
        mm, _ = tag_market_makers(bk)
        ranked, full = score(bk, mm_tags=mm)
        hit = ranked[ranked["proxy_wallet"].str.lower() == target]
        tb = full[full["proxy_wallet"].str.lower() == target]
        rows.append({
            "case": label, "event_id": eid,
            "cutoff_utc": pd.Timestamp(cut, unit="s").strftime("%Y-%m-%d %H:%M"),
            "hours_before_clock": round(off / H, 1),
            "books_total": len(full), "books_qualifying": len(ranked),
            "target_rank": int(hit["rank"].iloc[0]) if len(hit) else None,
            "target_cost_usd": round(float(tb["cost_usd"].iloc[0]), 0) if len(tb) else 0.0,
            "target_score": round(float(hit["score"].iloc[0]), 3) if len(hit) else None,
            "target_excluded": tb["excluded"].iloc[0] if len(tb) and not len(hit) else "",
            "target_implied_p": round(float(tb["implied_p_best"].iloc[0]), 3) if len(tb) else None,
            "top1_wallet": ranked["proxy_wallet"].iloc[0][:12] if len(ranked) else "",
            "top1_score": round(float(ranked["score"].iloc[0]), 3) if len(ranked) else None,
        })
        r = rows[-1]
        print(f"  {label} {r['cutoff_utc']} (-{r['hours_before_clock']}h): target rank {r['target_rank']} of "
              f"{r['books_qualifying']} (cost ${r['target_cost_usd']:,.0f}) {r['target_excluded']}", file=sys.stderr)
    return rows


def main(only=None):
    con = duckdb.connect()
    path = C.DATA / "replay.csv"
    prior = pd.read_csv(path) if path.exists() else pd.DataFrame()
    for case in CASES:
        if only and case[0] not in only:
            continue
        rows = pd.DataFrame(replay_case(con, *case))
        # written per case, replacing that case's earlier rows, so a long run
        # that is stopped keeps every finished case
        if len(prior) and "case" in prior:
            prior = prior[prior["case"] != case[0]]
        prior = pd.concat([prior, rows], ignore_index=True)
        prior.to_csv(path, index=False)
    print(prior.to_string(index=False), file=sys.stderr)


if __name__ == "__main__":
    main(set(sys.argv[1:]) or None)
