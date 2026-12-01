"""The final rebuild (the plan of 2026-10-29), in its own folder.

The books (build_books.py, with option (b),
won_payoff, the fee correction and the SOLV and replay clocks) do not depend on
the event labels: run_phase1.py re-derives every label from the title. So the
final rebuild re-runs only what the decisions touch, in 45 to 70 minutes, most
of them the replay, and never overwrites a provisional table:

  1. run folder   data/v4/ (or data/v4_rehearsal/ with --rehearsal), holding
                  population.csv restricted to events whose Gamma closedTime
                  falls inside the window (the plan of 2026-10-29: "events whose
                  resolution date falls inside"; the 100 events that entered on
                  their scheduled endDate alone are listed with the reason in
                  window_excluded_events.csv) and public_clock.csv
  2. labels       the final label set (config.py) with the P2P choice:
                  placebo_events.csv and out_of_scope_events.csv
  3. market clock fee correction applied (market_clock.py)
  4. anticipation fee correction, net and own-trade columns (anticipation.py)
  5. phase 1      end, peak and window-clipped passes (run_phase1.py)
  6. tiers        primary rules from the decisions file, every sensitivity row
                  (tiers.py), for the end books with peak wins; heuristics.csv
  7. evaluation   point-in-time replay of the calibration cases (replay.py), then
                  labeled cases, placebo rates, reaction share; Inca's published
                  filter on the shortlist (inca_filter.py); track record
  8. manifest     RUN_MANIFEST.json: the decisions, every output with its
                  SHA-256, step timings

Each step runs as a subprocess with PM_DATA, PM_BOOKS, PM_LABEL_SET and
PM_P2P_TEAM_DECIDED set, so the modules read and write the run folder only.
Logs go to <run>/logs/. --rehearsal is sealed: this script prints step status
and file counts only, never a case result, so a rehearsal run before the
decisions are made cannot inform them.

decisions.json (population and books_dir are optional; the defaults are
data/population.csv and data/v3_provisional/; a relative books_dir is read from
the study folder, such as "data/books" after build_books.py data/books):
  {"population": "population_940.csv", "books_dir": "<local folder>/books_v4",
   "p2p_team_decided": false,
   "primary": {"upside_gate": true, "pre_cost_def": "net", "peak_won": "actual",
               "rebate_cover": "full"}}

Usage: python final_rebuild.py decisions.json [--rehearsal]
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import config as C

PY = sys.executable
HERE = Path(__file__).resolve().parent
BOOKS_DEFAULT = C.CANON / "v3_provisional"
BOOK_FILES = ("books.parquet", "books_peak.parquet", "books_clip.parquet")
SWEEP = C.ROOT / "phase0" / "data" / "events_window_v2.jsonl"


def window_population(run, source="population.csv"):
    """The population file (data/population.csv unless the decisions name
    another, such as population_940.csv with the halftime events) restricted to
    events whose Gamma closedTime is in the window; the rest are written to
    window_excluded_events.csv with the reason."""
    sweep = {}
    with C.open_text(SWEEP) as f:
        for line in f:
            if line.strip():
                e = json.loads(line)
                sweep[str(e["id"])] = e
    pop = pd.read_csv(C.CANON / source, dtype=str)
    ev = pop.drop_duplicates("event_id")[["event_id", "event_title", "event_end"]].copy()
    ev["closed_time"] = ev["event_id"].map(lambda i: sweep.get(i, {}).get("closedTime"))
    ev["in_by"] = ev["event_id"].map(lambda i: sweep.get(i, {}).get("in_by"))
    # format="ISO8601": the sweep mixes timestamps with and without microseconds,
    # and a single inferred format silently turns the others into NaT
    ct = pd.to_datetime(ev["closed_time"], utc=True, errors="coerce", format="ISO8601")
    w0, w1 = pd.Timestamp(C.WINDOW_START), pd.Timestamp(C.WINDOW_END)
    ev["in_window"] = ct.notna() & (ct >= w0) & (ct < w1)
    ev["reason"] = ""
    ev.loc[ct < w0, "reason"] = "closed before the window opened"
    ev.loc[ct >= w1, "reason"] = "closed after the window ended"
    ev.loc[ct.isna(), "reason"] = "no closedTime"
    ev[~ev["in_window"]].to_csv(run / "window_excluded_events.csv", index=False)
    keep = set(ev.loc[ev["in_window"], "event_id"])
    pop[pop["event_id"].isin(keep)].to_csv(run / "population.csv", index=False)
    return len(ev), len(keep)


def step(run, name, code, env, timings):
    t0 = time.time()
    with open(run / "logs" / f"{name}.log", "w", encoding="utf-8") as out:
        p = subprocess.run([PY, "-u", "-c", code], cwd=HERE, stdout=out, stderr=subprocess.STDOUT, env=env)
    timings[name] = round(time.time() - t0, 1)
    if p.returncode != 0:
        raise SystemExit(f"step {name} failed (exit {p.returncode}); see {run / 'logs' / (name + '.log')}")
    print(f"  {name}: done in {timings[name]:.0f} s", flush=True)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def portable(path):
    """A path as the manifest records it: relative to the study folder when
    inside it, else only its last part (the books' SHA-256 identify them)."""
    path = Path(path).resolve()
    if path == C.ROOT or C.ROOT in path.parents:
        return path.relative_to(C.ROOT).as_posix()
    return f"<outside the study folder>/{path.name}"


def input_hashes(dec):
    """SHA-256 of the shared inputs a run reads (paths relative to the study
    folder). The event sweep counts as itself or its gzipped copy."""
    from enrich_traders import TRACES
    paths = [C.CANON / dec.get("population", "population.csv")]
    paths += [C.CANON / n for n in ("public_clock.csv", "calibration_population.csv", "rebate_check.csv", "maker_rebates.parquet",
                                     "activity_wallets.csv", "leads.csv", "leads_profile.csv", "tapes_manifest.csv")]
    paths += [C.ROOT / "phase2" / n for n in TRACES]
    paths.append(SWEEP if SWEEP.exists() else SWEEP.with_name(SWEEP.name + ".gz"))
    return {p.relative_to(C.ROOT).as_posix(): sha256(p) if p.exists() else None for p in paths}


def main(decisions_path, rehearsal=False):
    dec = json.loads(Path(decisions_path).read_text(encoding="utf-8"))
    run = C.CANON / ("v4_rehearsal" if rehearsal else "v4")
    if run.exists() and not rehearsal and any(run.iterdir()):
        raise SystemExit(f"{run} is not empty; move it aside before a real final run")
    (run / "logs").mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    code = {p.name: sha256(p) for p in sorted(HERE.glob("*.py"))}  # the code this run uses
    books_dir = Path(dec.get("books_dir") or BOOKS_DEFAULT)
    if not books_dir.is_absolute():
        books_dir = C.ROOT / books_dir  # a relative books_dir is read from the study folder
    missing = [n for n in BOOK_FILES if not (books_dir / n).exists()]
    if missing:
        raise SystemExit(f"books not found in {books_dir}: {missing} (build them with build_books.py)")
    n_all, n_in = window_population(run, dec.get("population", "population.csv"))
    print(f"run folder {run}; population {n_in} of {n_all} events in the window "
          f"({n_all - n_in} listed in window_excluded_events.csv)", flush=True)
    shutil.copy2(C.CANON / "public_clock.csv", run / "public_clock.csv")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PM_DATA": str(run), "PM_BOOKS": str(books_dir),
           "PM_LABEL_SET": "final", "PM_P2P_TEAM_DECIDED": "1" if dec.get("p2p_team_decided") else "0"}
    # the P2P choice drives both the labels (stage 1, via PM_P2P_TEAM_DECIDED)
    # and the tier rule, so the sensitivity row shows the other choice
    prim = dict(dec.get("primary", {}))
    prim["p2p_team"] = bool(dec.get("p2p_team_decided", False))
    primary = json.dumps(prim)
    b, pk, cl = (str(books_dir / n) for n in BOOK_FILES)
    timings = {}
    step(run, "labels", "import pandas as pd, config as C; from controls import build_placebo; "
         "build_placebo(pd.read_csv(C.POPULATION_CSV, dtype=str))", env, timings)
    step(run, "market_clock", "import market_clock; market_clock.main()", env, timings)
    step(run, "anticipation", "import anticipation; anticipation.main()", env, timings)
    for suffix, path in (("", b), ("_peak", pk), ("_clip", cl)):
        step(run, f"phase1{suffix or '_end'}", f"import run_phase1; run_phase1.main(r'{path}', '{suffix}')", env, timings)
    step(run, "tiers", f"import json, tiers; tiers.main(r'{b}', '', r'{pk}', None, json.loads('{primary}'))",
         env, timings)
    step(run, "enrich_traders", "import enrich_traders; enrich_traders.main()", env, timings)
    step(run, "heuristics", "import heuristics; heuristics.main()", env, timings)
    step(run, "replay", "import replay; replay.main()", env, timings)
    step(run, "evaluation", "import evaluation; evaluation.main()", env, timings)
    step(run, "inca_filter", "import inca_filter; inca_filter.main()", env, timings)
    step(run, "track_record", "import track_record; track_record.main()", env, timings)
    step(run, "report_numbers", "import report_numbers; report_numbers.main()", env, timings)

    outputs = {p.name: {"bytes": p.stat().st_size, "sha256": sha256(p)}
               for p in sorted(run.iterdir()) if p.is_file() and p.name != "RUN_MANIFEST.json"}
    dec_rec = {k: v for k, v in dec.items() if not k.startswith("_")}  # "_" keys are working notes
    if "books_dir" in dec:
        dec_rec["books_dir"] = portable(books_dir)
    manifest = {"started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "rehearsal": rehearsal, "decisions": dec_rec, "books_dir": portable(books_dir),
                "books": {n: sha256(books_dir / n) for n in BOOK_FILES},
                "label_set": "final", "timings_s": timings, "outputs": outputs,
                # what produced the outputs: every pipeline module (hashed when
                # the run started) and every shared input the steps read
                "code": code,
                "code_changed_during_run": sorted(n for n in set(code) | {p.name for p in HERE.glob("*.py")}
                                                  if code.get(n) != (sha256(HERE / n) if (HERE / n).exists() else None)),
                "inputs": input_hashes(dec)}
    (run / "RUN_MANIFEST.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    print(f"done: {len(outputs)} files in {run}; total {sum(timings.values()) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], rehearsal="--rehearsal" in sys.argv)
