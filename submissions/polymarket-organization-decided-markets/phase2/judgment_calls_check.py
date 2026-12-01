"""How much the tiers depend on three judgment calls, and who the original rules add. Changes no
input or run output; writes only its own two tables.

Rebuilds the final run's book table exactly as final_rebuild.py's tiers step does (data/v4,
the book tables, final labels, the decisions file's primary rules) and classifies it again
with one thing changed at a time:
  1. the #1 searched event's public clock moved from the tape's first sweep (03:04:11 UTC)
     to the moment the winner's price crossed the market-clock threshold (03:06:29 UTC);
  2. TIME 2025 Person of the Year (event 28833) treated as public data;
  3. Highest grossing movie in 2025 (event 16100) treated as public data.
For each it writes the tier counts, the held-out and design wallets' tiers, and every
wallet whose tier changes. It also lists the High wallets under the rules as
pre-registered (all three amendments reverted), marking those that were not High in the
first run (data/traders_ranked_v3prov_endonly.csv) and how their win was established.

Run from pipeline/: python ../phase2/judgment_calls_check.py ..
Needs the book tables (data/books, from build_books.py). Writes
phase2/judgment_calls_2026-11-30.csv and phase2/preregistered_high_2026-11-30.csv.
"""
import json
import os
import sys
from pathlib import Path

CH = Path(sys.argv[1]).resolve()
RUN = CH / "data" / "v4"
dec = json.loads((CH / "data" / "decisions_final.json").read_text(encoding="utf-8"))
books_dir = Path(dec["books_dir"])
if not books_dir.is_absolute():  # read from the study folder, as final_rebuild.py does
    books_dir = CH / books_dir
os.environ.update({"PM_DATA": str(RUN), "PM_BOOKS": str(books_dir), "PM_LABEL_SET": "final",
                   "PM_P2P_TEAM_DECIDED": "1" if dec.get("p2p_team_decided") else "0", "PYTHONIOENCODING": "utf-8"})
sys.path.insert(0, str(CH / "pipeline"))

import pandas as pd  # noqa: E402
import config as C  # noqa: E402
import tiers  # noqa: E402
from controls import load_out_of_scope, load_placebo  # noqa: E402

OUT_CALLS = CH / "phase2" / "judgment_calls_2026-11-30.csv"
OUT_PREREG = CH / "phase2" / "preregistered_high_2026-11-30.csv"
SEARCHED_1 = "59297"
JUMP = pd.Timestamp("2025-12-04 03:06:29", tz="UTC").timestamp()

primary = dict(dec["primary"])
primary["p2p_team"] = bool(dec.get("p2p_team_decided", False))
b, pk = str(books_dir / "books.parquet"), str(books_dir / "books_peak.parquet")
ant = pd.read_csv(C.DATA / "anticipation.csv", nrows=1)
defs = tiers.DEFS if "paying_cost_pre_loo" in ant.columns else ("gross",)
placebo = load_placebo()
pop_events = set(pd.read_csv(C.POPULATION_CSV, dtype=str)["event_id"]) - load_out_of_scope()
t, mm_tags = tiers.book_table(b, pk, None, defs, placebo, pop_events)
rebates = {c: tiers.maker_rebates(c) for c in ("profiled", "full", "full_window")}
clock, clocked = tiers.public_clock(), tiers.clocked_events(None, placebo)
base = {**tiers.RULES, **primary}


def run(clock_, placebo_, rules):
    return tiers.wallets(tiers.classify(t, mm_tags, rebates, placebo_, clock_, clocked, rules))


variants = {
    "final rules": (clock, placebo),
    "#1 searched clock at the 03:06:29 threshold crossing": ({**clock, SEARCHED_1: JUMP}, placebo),
    "TIME Person of the Year as public data": (clock, set(placebo) | {"28833"}),
    "Highest grossing movie in 2025 as public data": (clock, set(placebo) | {"16100"}),
}
cases = {name: a.lower() for name, a in tiers.CASES.items()}
res = {name: run(c, p, base) for name, (c, p) in variants.items()}
ref = res["final rules"].set_index("proxy_wallet")
rows = []
for name, w in res.items():
    wi = w.set_index("proxy_wallet")
    row = {"variant": name, **{k: int((w["tier"] == k).sum()) for k in tiers.ORDER}}
    for case, a in cases.items():
        hit = wi.index.str.lower() == a
        row[case] = f"{wi.loc[hit, 'tier'].iloc[0]} #{int(wi.loc[hit, 'tier_rank'].iloc[0])}" if hit.any() else "not ranked"
    j = ref[["tier", "tier_rank"]].join(wi[["tier", "tier_rank"]], rsuffix="_now", how="outer")
    moved = j[j["tier"] != j["tier_now"]]
    row["wallets_changing_tier"] = len(moved)
    row["changes"] = "; ".join(f"{a} {r['tier']} #{int(r['tier_rank'])} -> {r['tier_now']} #{int(r['tier_rank_now'])}"
                               for a, r in moved.iterrows())
    rows.append(row)
calls = pd.DataFrame(rows)
calls.to_csv(OUT_CALLS, index=False)
print(calls.drop(columns=["changes"]).to_string(index=False))
for _, r in calls.iterrows():
    if r["changes"]:
        print(f"{r['variant']}: {r['changes']}")

# the High wallets under the rules as pre-registered, against the first run's 83
prereg = {**base, **tiers.OPTION_ROWS["rules as pre-registered (all three amendments reverted)"]}
w = run(clock, placebo, prereg)
first = pd.read_csv(CH / "data" / "traders_ranked_v3prov_endonly.csv")
h83 = set(first.loc[first["tier"] == "High", "proxy_wallet"].str.lower())
hi = w[w["tier"] == "High"].copy()
hi["high_in_first_run"] = hi["proxy_wallet"].str.lower().isin(h83)
keep = ["tier_rank", "proxy_wallet", "best_event_id", "best_event_title", "pre_cost", "pre_share", "won", "won_source",
        "high_in_first_run"]
hi[[c for c in keep if c in hi.columns]].to_csv(OUT_PREREG, index=False)
new = hi[~hi["high_in_first_run"]]
print(f"rules as pre-registered: {len(hi)} High, {int(hi['high_in_first_run'].sum())} of them High in the first run, "
      f"{len(new)} new; how the new ones' wins were established: {new['won_source'].value_counts().to_dict()}")
