"""Phase 1 end to end, from books.parquet to the ranked tables.

Steps, each written to data/ so the report can cite them:
  1. market-maker tags           data/market_makers.csv
  2. score every (wallet, event) with signals.score; placebo and MM exclusions
  3. within-event percentile rank and pooled rank      data/ranked.csv
  4. public-clock flag where a clock exists            (column after_public_clock:
     descriptive, the book's first fill of any kind at or after a dated clock;
     the stage-2 gate in tiers.py is stricter, a tier 1 or 2 clock before the
     first paying buy)
  5. per-event top-5 table                             data/top_by_event.csv
  6. calibration check                                 data/calibration.csv
  7. headline numbers for the report                   data/report_numbers.json
"""
import json
import sys

import pandas as pd

import config as C
import signals
from controls import load_out_of_scope, load_placebo, load_public_clock, tag_market_makers
from population import event_decider
from rank import CALIBRATION, sensitivity


def main(books_path=None, suffix=""):
    """suffix is appended to every output name, so a second book mode
    (for example peak exposure, suffix '_peak') does not overwrite the first."""
    books = signals.load_books(books_path or C.BOOKS / "books.parquet")
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    # books of events outside population.csv (the final run's window
    # correction) or labeled out of scope (final label set) are dropped
    # before anything is scored; neither changes a provisional run
    oos = load_out_of_scope()
    books["event_id"] = books["event_id"].astype(str)
    n0 = len(books)
    books = books[books["event_id"].isin(set(pop["event_id"])) & ~books["event_id"].isin(oos)].copy()
    if len(books) < n0:
        print(f"dropped {n0 - len(books):,} books of events outside population.csv or out of scope "
              f"({len(oos)} out-of-scope events)", file=sys.stderr)
    # event-level decider from the title, as the placebo list uses; books built
    # before 2026-10-28 carry the first market's label
    books["decider"] = event_decider(books["event_title"])
    placebo = load_placebo()
    clock = load_public_clock()

    mm_tags, mm_table = tag_market_makers(books)
    mm_table.to_csv(C.DATA / f"market_makers{suffix}.csv", index=False)

    ranked, full = signals.score(books, placebo=placebo, mm_tags=mm_tags)
    # within-event percentile: 1.0 = best book in its event
    ranked["event_rank"] = ranked.groupby("event_id")["score"].rank(ascending=False, method="first").astype(int)
    ranked["event_books"] = ranked.groupby("event_id")["score"].transform("size")
    ranked["event_percentile"] = 1.0 - (ranked["event_rank"] - 1) / ranked["event_books"]
    ranked["after_public_clock"] = ranked.apply(
        lambda r: bool(str(r["event_id"]) in clock and r["first_ts"] >= clock[str(r["event_id"])]), axis=1)
    ranked["has_public_clock"] = ranked["event_id"].astype(str).isin(clock)
    ranked.to_csv(C.DATA / f"ranked{suffix}.csv", index=False)

    top = (ranked.sort_values(["event_id", "event_rank"]).groupby("event_id").head(5)
           [["event_id", "event_title", "decider", "event_rank", "event_books", "proxy_wallet", "cost_usd",
             "n_positions", "n_fills", "span_days", "maker_share", "coherence", "implied_p_best", "leverage",
             "score", "after_public_clock", "won_best", "realized_pnl_usd"]])
    top.to_csv(C.DATA / f"top_by_event{suffix}.csv", index=False)

    cal = []
    for label, addr in CALIBRATION.items():
        m = ranked[ranked["proxy_wallet"] == addr]
        for _, r in m.iterrows():
            cal.append({"wallet": label, "event_id": r["event_id"], "event_rank": int(r["event_rank"]),
                        "event_books": int(r["event_books"]), "pooled_rank": int(r["rank"]), "score": r["score"]})
    pd.DataFrame(cal).to_csv(C.DATA / f"calibration{suffix}.csv", index=False)

    base, sens = sensitivity(books, placebo=placebo, mm_tags=mm_tags)
    sens.to_csv(C.DATA / f"sensitivity{suffix}.csv", index=False)

    excl = full["excluded"].str.split(";").explode()
    excl = excl[excl != ""].value_counts().to_dict()
    nums = {
        "events": int(pop["event_id"].nunique()),
        "markets": int(len(pop)),
        "books": int(len(books)),
        "wallets": int(books["proxy_wallet"].nunique()),
        "qualifying_books": int(len(ranked)),
        "excluded": excl,
        "market_makers_tagged": int(sum(mm_tags.values())),
        "placebo_events": int(len(placebo)),
        "winners_in_pooled_top20": int(ranked.head(20)["won_best"].fillna(False).sum()),
        "winners_in_pooled_top100": int(ranked.head(100)["won_best"].fillna(False).sum()),
        "win_rate_all_qualifying": float(ranked["won_best"].fillna(False).mean()),
        "calibration": cal,
    }
    (C.DATA / f"report_numbers{suffix}.json").write_text(json.dumps(nums, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in nums.items() if k != "calibration"}, indent=1), file=sys.stderr)
    print(pd.DataFrame(cal).to_string(index=False), file=sys.stderr)
    print("\npooled top 25:", file=sys.stderr)
    print(ranked.head(25)[["rank", "proxy_wallet", "event_title", "decider", "cost_usd", "coherence", "implied_p_best",
                           "leverage", "score", "event_rank", "after_public_clock", "won_best"]]
          .assign(proxy_wallet=lambda d: d["proxy_wallet"].str[:12], event_title=lambda d: d["event_title"].str[:38])
          .round(3).to_string(index=False), file=sys.stderr)
    return ranked


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None, sys.argv[2] if len(sys.argv) > 2 else "")
