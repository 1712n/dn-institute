#!/usr/bin/env python3
"""Trade-level review of one case or of any accounts you name.

    python review_case.py --case G001                  # members read from findings/12_case_verdicts.csv
    python review_case.py --accounts 58 8240           # any accounts
    python review_case.py --accounts 58 8240 --data other.csv --out-root results/other --head 40
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from washscan.config import Config  # noqa: E402
from washscan.data import load_trades  # noqa: E402
from washscan.review import review_summary, review_table  # noqa: E402


def split_members(joined: str, lookup: dict) -> list[str]:
    """Undo the space-joined member list of 12_case_verdicts.csv; ids that contain spaces are rebuilt
    by joining tokens until they form a known id."""
    out, cur = [], None
    for tok in joined.split(" "):
        cur = tok if cur is None else cur + " " + tok
        if cur in lookup:
            out.append(cur)
            cur = None
    if cur is not None:
        sys.exit(f"cannot match member ids {joined!r} to the tape")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/xms-challenge-data.csv")
    ap.add_argument("--out-root", default=".", help="the --out used for run_all.py")
    ap.add_argument("--config", default=None)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--case", help="case id from findings/12_case_verdicts.csv")
    g.add_argument("--accounts", nargs="+", help="original account ids")
    ap.add_argument("--head", type=int, default=25, help="trades to print")
    a = ap.parse_args()

    cfg = Config.load(a.config)
    df, meta = load_trades(a.data, cfg)
    ids = meta["orig_ids"]
    oid = lambda x: ids[np.asarray(x, dtype=int)]
    lookup = {str(v): i for i, v in enumerate(ids)}
    if a.case:
        cv = pd.read_csv(os.path.join(a.out_root, "findings", "12_case_verdicts.csv"), dtype={"members": str})
        row = cv[cv.case_id == a.case]
        if row.empty:
            sys.exit(f"case {a.case} not found")
        orig = split_members(row.members.iloc[0], lookup)
        name = a.case
    else:
        orig, name = a.accounts, "accounts_" + "_".join(a.accounts)
    missing = [x for x in orig if str(x) not in lookup]
    if missing:
        sys.exit(f"unknown account ids: {missing}")
    members = [lookup[str(x)] for x in orig]
    name = re.sub(r"[^\w.-]", "_", name)          # an id like "desk/A" must not become a sub-folder
    t = review_table(df, members, oid)
    d = os.path.join(a.out_root, "findings", "case_reviews")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{name}_trades.csv")
    t.to_csv(path, index=False)
    print(json.dumps(review_summary(t), indent=2, default=str))
    with pd.option_context("display.width", 220, "display.max_columns", 30):
        print(t.head(a.head).to_string(index=False))
    print("\nfull table ->", path)


if __name__ == "__main__":
    main()
