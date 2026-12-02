"""Build the three book tables from the trade tapes.

  books.parquet       end state: the positions each wallet held at resolution
  books_peak.parquet  peak exposure: each wallet's fills up to its peak net cost
  books_clip.parquet  end state from fills inside the window only (fills before
                      2025-11-01 00:00 UTC dropped; the plan of 2026-10-29)

Books do not depend on the event labels (run_phase1.py re-derives every label
from the title), so the final rebuild reuses them rather than repeating this
step. The 2026-10-29 books in data/v3_provisional/ (935 events) were built
exactly this way in three passes; the five halftime-show events were built the
same way and appended (extend_population.py). On the study laptop the passes
took 2.6 hours (end), 4.2 hours (clip) and 6.8 hours (peak).

Usage: python build_books.py <out dir> [--population=<csv>] [--mode=end|peak|clip] [--events=<id>,<id>]
       (all three modes and every event in the population file by default)
"""
import sys
import time
from pathlib import Path

import pandas as pd

import books
import config as C

# epoch seconds of the window start; the clipped books drop fills before it
CLIP_START = int(pd.Timestamp(C.WINDOW_START).timestamp())
MODES = {"end": ("books.parquet", "end", None),
         "peak": ("books_peak.parquet", "peak", None),
         "clip": ("books_clip.parquet", "end", CLIP_START)}


def main(out_dir, pop_path=None, modes=("end", "peak", "clip"), events=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for m in modes:
        name, mode, clip = MODES[m]
        t0 = time.time()
        books.run(events, out_dir / name, pop_path, mode=mode, clip_start=clip)
        print(f"== {m} books done in {time.time() - t0:.0f} s -> {out_dir / name}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opts = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
    if not args:
        raise SystemExit(__doc__)
    main(args[0], opts.get("population"),
         tuple(opts["mode"].split(",")) if "mode" in opts else ("end", "peak", "clip"),
         opts["events"].split(",") if "events" in opts else None)
