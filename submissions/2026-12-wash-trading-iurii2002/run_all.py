#!/usr/bin/env python3
"""Run the full wash-trading investigation (plan.md) on a trade tape.

    python run_all.py --data data/xms-challenge-data.csv --out .
    python run_all.py --data other.csv --out results/other --config my_thresholds.json
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from washscan.config import Config  # noqa: E402
from washscan.pipeline import run  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/xms-challenge-data.csv", help="trade tape CSV")
    ap.add_argument("--out", default=".", help="output root; writes <out>/findings and <out>/report")
    ap.add_argument("--config", default=None, help="JSON file overriding thresholds in src/washscan/config.py")
    ap.add_argument("--permutations", type=int, default=None, help="override n_permutations (>= 100)")
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()
    try:
        cfg = Config.load(a.config)
    except KeyError as e:
        ap.error(f"{a.config}: {e}")
    if a.permutations is not None:
        if a.permutations < 100:
            ap.error("--permutations must be at least 100")
        cfg.n_permutations = a.permutations
    if a.seed is not None:
        cfg.seed = a.seed
    try:
        cfg.check()                       # after every override, so JSON values are checked too
    except ValueError as e:
        ap.error(str(e))
    run(a.data, a.out, cfg)


if __name__ == "__main__":
    main()
