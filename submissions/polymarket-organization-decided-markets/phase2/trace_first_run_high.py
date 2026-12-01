"""Where did the first run's 83 High wallets go? Read-only.

Rebuilds the final run's book table exactly as final_rebuild.py's tiers step does (data/v4, books_v4,
final labels, the decisions file's primary), then classifies it under two rule sets without writing
anything: the final rules (must give 7 High) and "rules as pre-registered (all three amendments
reverted)" (must give 50). Each of the 83 High wallets of the first run (data/traders_ranked_v3prov_endonly.csv,
Oct 29) is then followed to where it lands, with the gate its first-run best book reaches now.
Run from the pipeline folder: python ../phase2/trace_first_run_high.py .. <out folder>. Writes only to that folder.
"""
import json
import os
import sys
from pathlib import Path

CH = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
RUN = CH / "data" / "v4"
dec = json.loads((CH / "data" / "decisions_final.json").read_text(encoding="utf-8"))
books_dir = Path(dec["books_dir"])
if not books_dir.is_absolute():  # read from the study folder, as final_rebuild.py does
    books_dir = CH / books_dir
os.environ.update({"PM_DATA": str(RUN), "PM_BOOKS": str(books_dir), "PM_LABEL_SET": "final",
                   "PM_P2P_TEAM_DECIDED": "1" if dec.get("p2p_team_decided") else "0", "PYTHONIOENCODING": "utf-8"})
sys.path.insert(0, str(CH / "pipeline"))

before = {p: p.stat().st_mtime_ns for p in RUN.rglob("*") if p.is_file()}

import pandas as pd  # noqa: E402
import config as C  # noqa: E402
import tiers  # noqa: E402
from controls import load_out_of_scope, load_placebo  # noqa: E402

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
prereg = {**base, **tiers.OPTION_ROWS["rules as pre-registered (all three amendments reverted)"]}
res = {}
for name, rules in (("final", base), ("prereg", prereg)):
    bk = tiers.classify(t, mm_tags, rebates, placebo, clock, clocked, rules)
    res[name] = (bk, tiers.wallets(bk))
    print(name, {k: int((res[name][1]["tier"] == k).sum()) for k in tiers.ORDER})

bk, w = res["prereg"]
first = pd.read_csv(CH / "data" / "traders_ranked_v3prov_endonly.csv", dtype={"best_event_id": str})
h83 = first[first["tier"] == "High"].copy()
assert len(h83) == 83, len(h83)

# the population and scope the first run had versus now
pop940 = set(pd.read_csv(CH / "data" / "population_940.csv", dtype=str)["event_id"])
oos = load_out_of_scope()
excl_path = RUN / "window_excluded_events.csv"
excl = set(pd.read_csv(excl_path, dtype=str)["event_id"]) if excl_path.exists() else set()

wi = w.set_index("proxy_wallet")
bki = bk.set_index(["proxy_wallet", "event_id"])
rows = []
for _, r in h83.iterrows():
    a, e = r["proxy_wallet"], r["best_event_id"]
    now = wi.loc[a] if a in wi.index else None
    if (a, e) in bki.index:
        x = bki.loc[(a, e)]
        x = x.iloc[0] if isinstance(x, pd.DataFrame) else x
        book_gate, book_tier = x["gate"], x["tier"]
        detail = {"pre_cost_now": x["pre_cost"], "pre_share_now": x["pre_share"], "lead_now": x["lead_hours"],
                  "won_now": x["won"], "won_source_now": x["won_source"], "rebate_rows_now": x["rebate_rows"],
                  "mm_tag_now": x["mm_tag"], "decider_class_now": x["decider_class"],
                  "after_public_clock_now": x["after_public_clock"]}
    else:
        if e in excl:
            book_gate = "event outside the window (dropped)"
        elif e in oos:
            book_gate = "event out of scope (dropped)"
        elif e not in pop_events:
            book_gate = "event not in the final population"
        else:
            book_gate = "book no longer considered"
        book_tier, detail = "", {}
    rows.append({"wallet": a, "first_event": e, "first_title": r["best_event_title"], "first_pre_cost": r["pre_cost"],
                 "first_pre_share": r["pre_share"], "first_rebate_rows": r["rebate_rows"],
                 "now_tier": now["tier"] if now is not None else "not considered",
                 "now_gate": now["gate"] if now is not None else "",
                 "now_best_event": now["event_id"] if now is not None else "",
                 "first_book_now_tier": book_tier, "first_book_now_gate": book_gate, **detail})
out = pd.DataFrame(rows)
out.to_csv(OUT / "trace_83.csv", index=False)

print()
print("the 83 under the pre-registered rules on the final data:")
print(out["now_tier"].value_counts().to_string())
print()
print("what their first-run best book reaches now:")
print(out["first_book_now_gate"].value_counts().to_string())
print()
print("crosstab now_tier x first-book gate:")
print(pd.crosstab(out["first_book_now_gate"], out["now_tier"]).to_string())

p50 = set(w.loc[w["tier"] == "High", "proxy_wallet"])
kept = p50 & set(h83["proxy_wallet"])
new = w[(w["tier"] == "High") & ~w["proxy_wallet"].isin(set(h83["proxy_wallet"]))]
print()
print(f"of the 50: {len(kept)} were in the 83; {len(new)} are new")
if len(new):
    fi = first.set_index("proxy_wallet")
    for _, n in new.iterrows():
        f = fi.loc[n["proxy_wallet"]] if n["proxy_wallet"] in fi.index else None
        print(" new:", n["proxy_wallet"][:10], n["event_id"], str(n["event_title"])[:45], round(n["pre_cost"]),
              "| first run:", (f["tier"], f["gate"], f["best_event_id"]) if f is not None else "not considered")

after = {p: p.stat().st_mtime_ns for p in RUN.rglob("*") if p.is_file()}
print()
print("data/v4 unchanged:", before == after)
