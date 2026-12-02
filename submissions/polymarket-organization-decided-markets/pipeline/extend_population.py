"""Add the Super Bowl halftime-show events to the study (the plan of 2026-10-29:
"the halftime-props events added, if the sports-tag exception is one line";
the exception is config.TAG_EXCEPTION_TITLE, used by population.in_population).

Steps, each checked before the next:
  1. population  re-filter the keyset sweep with the exception; keep every
                 existing row as it is (population.py's reuse path) and fetch
                 only the new events' markets from Gamma ->
                 data/population_940.csv. Stops unless the only new events are
                 halftime-show events and no existing row changed.
  2. tapes       both-sided tapes for the new markets (collect_trades.py,
                 resumable; manifest rows appended to data/tapes_manifest.csv)
  3. books       end, peak and window-clipped books for the new events, with
                 the same code as the 2026-10-29 books, then combined with
                 them into <venv>/books_v4/ (outside the study folder; derived data)

data/population.csv and data/v3_provisional/ are not modified; the final
rebuild reads population_940.csv and books_v4/ when the decisions file names
them. Usage: python extend_population.py [--step population|tapes|books]
"""
import re
import sys

import pandas as pd

import books
import collect_trades
import config as C
import population

POP_OUT = C.CANON / "population_940.csv"
BOOKS_V3 = C.CANON / "v3_provisional"
BOOKS_V4 = C.WALLETS.parent / "books_v4"
CLIP = 1761955200  # 2025-11-01 00:00 UTC, as rebuild_v3prov_clip.py


def step_population():
    old = pd.read_csv(C.CANON / "population.csv", dtype=str)
    population.main(C.ROOT / "phase0" / "data" / "events_window_v2.jsonl", POP_OUT, None, C.CANON / "population.csv")
    new = pd.read_csv(POP_OUT, dtype=str)
    added = sorted(set(new["event_id"]) - set(old["event_id"]))
    titles = new.drop_duplicates("event_id").set_index("event_id").loc[added, "event_title"]
    bad = [t for t in titles if not re.search(C.TAG_EXCEPTION_TITLE, t, re.I)]
    if bad or set(old["event_id"]) - set(new["event_id"]):
        raise SystemExit(f"unexpected population change: added non-halftime {bad}; "
                         f"dropped {sorted(set(old['event_id']) - set(new['event_id']))}")
    kept = new[new["event_id"].isin(set(old["event_id"]))].sort_values(["event_id", "market_id"]).reset_index(drop=True)
    ref = old.sort_values(["event_id", "market_id"]).reset_index(drop=True)
    if not kept[ref.columns].fillna("").equals(ref.fillna("")):
        raise SystemExit("existing population rows changed; stopping")
    print(f"population: {old['event_id'].nunique()} -> {new['event_id'].nunique()} events "
          f"(+{len(added)}: {list(titles)}), {len(old)} -> {len(new)} markets; existing rows unchanged", file=sys.stderr)
    return added


def added_events():
    old = set(pd.read_csv(C.CANON / "population.csv", dtype=str)["event_id"])
    return sorted(set(pd.read_csv(POP_OUT, dtype=str)["event_id"]) - old)


def step_books():
    ev = added_events()
    BOOKS_V4.mkdir(parents=True, exist_ok=True)
    for name, mode, clip in (("books", "end", None), ("books_peak", "peak", None), ("books_clip", "end", CLIP)):
        part = books.run(ev, BOOKS_V4 / f"_new_{name}.parquet", POP_OUT, mode=mode, clip_start=clip)
        base = pd.read_parquet(BOOKS_V3 / f"{name}.parquet")
        if len(part):
            part = part[base.columns.intersection(part.columns)]
            comb = pd.concat([base, part], ignore_index=True)
        else:
            comb = base
        comb.to_parquet(BOOKS_V4 / f"{name}.parquet", index=False)
        print(f"{name}: {len(base):,} + {len(part):,} new-event books -> {BOOKS_V4 / (name + '.parquet')}", file=sys.stderr)


def main(only=None):
    if only in (None, "population"):
        step_population()
    if only in (None, "tapes"):
        collect_trades.main(pop_path=POP_OUT)
    if only in (None, "books"):
        step_books()


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0].split("=", 1)[1] if a and a[0].startswith("--step=") else None)
