"""Report-to-data consistency check.

Every number the report quotes must come from a committed output. This script
reads REPORT.md, finds every figure written as {{name}} in the source
(REPORT.src.md) and substitutes it from data/report_numbers.json, which the
pipeline writes. It then verifies that REPORT.md equals the rendered source
byte for byte, and that the trade tapes match their manifests: every file in
data/tapes_manifest.csv has the SHA-256 it records (tapes as collected, one
file per market), or, for the committed copy (packed parts, package.py), every
part has the SHA-256 in data/tapes_parts.csv and every market the row count
in data/tapes_manifest.csv.

Why: a report that disagrees with its own committed results is the first thing
a reviewer can check, and on this challenge it has closed entries. This is the guard.

Usage: python check.py            verify
       python check.py --render   write REPORT.md from REPORT.src.md
       python check.py --deep     also recompute each market's content hash
                                  from the packed parts (data/tapes_markets.csv)
       python check.py --compare <new run folder> <reference run folder>
                                  compare a rebuild's outputs with a committed
                                  run, file by file, by SHA-256
"""
import hashlib
import json
import re
import sys
from pathlib import Path

import pandas as pd

import config as C
from books import PACKED_TAPES

# the report sits in submission/ while it is drafted and at the top of the
# submitted folder; the numbers come from the run folder (data/v4/ once final)
_REPORT_DIR = C.ROOT if (C.ROOT / "REPORT.src.md").exists() else C.ROOT / "submission"
REPORT_SRC = _REPORT_DIR / "REPORT.src.md"
REPORT = _REPORT_DIR / "REPORT.md"
NUMBERS = next((p for p in (C.DATA / "report_numbers.json", C.CANON / "v4" / "report_numbers.json") if p.exists()),
               C.DATA / "report_numbers.json")


def strip_notes(src):
    """HTML comments in the source are authoring notes (what goes in each
    section); they are not part of the report (added 2026-10-30)."""
    src = re.sub(r"\n?<!--.*?-->\n?", "\n", src, flags=re.S)
    return re.sub(r"\n{3,}", "\n\n", src)


def render():
    src = strip_notes(REPORT_SRC.read_text(encoding="utf-8"))
    nums = json.loads(NUMBERS.read_text(encoding="utf-8"))
    missing = []

    def sub(m):
        k = m.group(1)
        if k not in nums:
            missing.append(k)
            return m.group(0)
        return str(nums[k])
    out = re.sub(r"\{\{([a-zA-Z0-9_\.]+)\}\}", sub, src)
    if missing:
        raise SystemExit(f"report placeholders with no value: {sorted(set(missing))}")
    return out


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def content_sha256(frame):
    """A market's rows as committed (the packed columns, collected order),
    serialized as CSV: the hash a re-collected and cleaned tape can be checked
    against (package.py writes it to data/tapes_markets.csv)."""
    return hashlib.sha256(frame.to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest()


def verify_manifest(deep=False):
    tapes = C.need_dir(C.TAPES, "tape")
    m = pd.read_csv(C.MANIFEST, dtype=str)
    parts = sorted(tapes.glob(PACKED_TAPES))
    bad = []
    if not parts:
        for _, r in m.iterrows():
            p = tapes / f"{r['condition_id']}.parquet"
            if not p.exists():
                bad.append((r["condition_id"], "missing"))
            elif sha256(p) != r["sha256"]:
                bad.append((r["condition_id"], "sha256 mismatch"))
        return bad, f"{len(m)} tape files"
    import duckdb
    listed = pd.read_csv(C.CANON / "tapes_parts.csv", dtype=str)
    on_disk = {p.name for p in parts}
    for _, r in listed.iterrows():
        p = tapes / r["file"]
        if r["file"] not in on_disk:
            bad.append((r["file"], "missing"))
        elif sha256(p) != r["sha256"]:
            bad.append((r["file"], "sha256 mismatch"))
    for name in sorted(on_disk - set(listed["file"])):
        bad.append((name, "not in tapes_parts.csv"))
    markets = pd.read_csv(C.CANON / "tapes_markets.csv", dtype={"condition_id": str, "rows": int})
    con = duckdb.connect()
    files = ",".join(f"'{p.as_posix()}'" for p in parts)
    counts = con.execute(f"SELECT condition_id, count(*) AS n FROM read_parquet([{files}]) GROUP BY 1").df()
    counts = dict(zip(counts["condition_id"], counts["n"]))
    want = dict(zip(m["condition_id"], m["rows"].astype(int)))
    for _, r in markets.iterrows():
        cid = r["condition_id"]
        # a market with no trades has an empty tape file and nothing packed
        if counts.get(cid, 0) != r["rows"] or want.get(cid) != r["rows"]:
            bad.append((cid, f"rows: packed {counts.get(cid, 0)}, tapes_markets {r['rows']}, manifest {want.get(cid)}"))
    for cid in sorted(set(counts) - set(markets["condition_id"])):
        bad.append((cid, "packed but not in tapes_markets.csv"))
    if deep:  # one part at a time; every market sits whole in one part
        hashes = dict(zip(markets["condition_id"], markets["content_sha256"]))
        for part in parts:
            got = con.execute(f"SELECT * FROM read_parquet('{part.as_posix()}')").df()
            for cid, g in got.groupby("condition_id", sort=False):
                g = g.sort_values("tape_row").drop(columns="tape_row").reset_index(drop=True)
                if content_sha256(g) != hashes.get(cid):
                    bad.append((cid, "content hash mismatch"))
    return bad, f"{len(parts)} packed parts holding {len(markets)} markets"


def compare(new_run, ref_run):
    """Every output listed in the reference run's RUN_MANIFEST.json, compared
    with the same file in the new run by SHA-256."""
    new_run, ref_run = Path(new_run), Path(ref_run)
    ref = json.loads((ref_run / "RUN_MANIFEST.json").read_text(encoding="utf-8"))["outputs"]
    same, diff, missing = [], [], []
    for name, meta in sorted(ref.items()):
        p = new_run / name
        if not p.exists():
            missing.append(name)
        elif sha256(p) == meta["sha256"]:
            same.append(name)
        else:
            diff.append(name)
    print(f"{len(same)} of {len(ref)} outputs identical; differ: {diff or 'none'}; missing: {missing or 'none'}")
    return 0 if not diff and not missing else 1


def main(argv):
    if "--render" in argv:
        REPORT.write_text(render(), encoding="utf-8", newline="\n")
        print(f"rendered {REPORT}")
        return 0
    if "--compare" in argv:
        i = argv.index("--compare")
        return compare(argv[i + 1], argv[i + 2])
    ok = True
    if REPORT_SRC.exists() and NUMBERS.exists() and not REPORT.exists():
        print("REPORT.md has not been rendered yet; run check.py --render")
        ok = False
    elif REPORT_SRC.exists() and NUMBERS.exists():
        if REPORT.read_text(encoding="utf-8") != render():
            print("REPORT.md differs from the rendered source; run check.py --render")
            ok = False
        else:
            print("REPORT.md matches its data")
    else:
        print("report source or numbers file not present yet; skipping report check")
    bad, what = verify_manifest(deep="--deep" in argv)
    if bad:
        ok = False
        print(f"{len(bad)} tape problems ({what}): {bad[:5]}")
    else:
        print(f"all tapes match their manifests ({what})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
