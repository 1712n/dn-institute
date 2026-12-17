#!/usr/bin/env python3
"""End-to-end self-check on a synthetic tape with planted wash trading.

Builds a 3-day tape: a few market makers, many random takers, plus
  * a wash PAIR (accounts 9001, 9002): one trade every ~5 min, size reversed next trade;
  * a wash RING (9101..9105): balanced circulation of ~100-unit lots among themselves;
  * a one-way BLOCK buyer (9201) sweeping one maker (legitimate, must not be flagged).
Runs the full pipeline and checks that exactly the planted wash accounts are flagged.

    python tests/synthetic_check.py [--keep DIR]
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_tape(path: str, seed: int = 1) -> None:
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp("2030-01-01")
    secs = 3 * 86400
    rows = []
    mms = np.arange(1, 6)
    mm_w = np.array([0.4, 0.25, 0.15, 0.12, 0.08])
    takers = np.arange(100, 700)
    tw = rng.pareto(1.2, len(takers)) + 1
    tw /= tw.sum()
    n = 60000
    ts = np.sort(rng.uniform(0, secs, n))
    price = 10 * np.exp(np.cumsum(rng.normal(0, 3e-4, n)))
    for i in range(n):
        tk = rng.choice(takers, p=tw)
        # most flow with MMs, some taker-to-taker (resting limit orders)
        mk = rng.choice(mms, p=mm_w) if rng.random() < 0.85 else rng.choice(takers, p=tw)
        if mk == tk:
            continue
        rows.append((ts[i], price[i], round(float(rng.lognormal(2.5, 1.0)), 1), rng.choice(["BUY", "SELL"]), tk, mk))
    P = lambda s: float(np.interp(s, ts, price))

    # planted wash pair: every ~300 s, size reversed on the next trade
    s, k = 3600.0, 0
    while s < secs - 3600:
        q = round(float(rng.uniform(15, 20)), 1)
        a, b = (9001, 9002) if k % 2 == 0 else (9002, 9001)
        rows.append((s, P(s), q, "BUY", a, b))
        rows.append((s + 300 + rng.normal(0, 3), P(s + 300), q, "SELL", a, b))
        s += 600 + rng.normal(0, 3)
        k += 1
    # the pair also trades a bit with the market
    for acc in (9001, 9002):
        for s in rng.uniform(0, secs, 150):
            rows.append((s, P(s), round(float(rng.lognormal(2.5, 0.8)), 1), rng.choice(["BUY", "SELL"]), acc,
                         rng.choice(mms, p=mm_w)))

    # planted wash ring: balanced circulation of ~100 lots
    ring = np.arange(9101, 9106)
    for s in np.sort(rng.uniform(0, secs, 700)):
        a, b = rng.choice(ring, 2, replace=False)
        q = round(float(rng.normal(120, 30)), 1)
        rows.append((s, P(s), abs(q), "BUY", a, b))
        rows.append((s + rng.uniform(5, 60), P(s + 30), abs(q), "SELL", a, b))  # a sells back to b
    for acc in ring:
        for s in rng.uniform(0, secs, 300):
            rows.append((s, P(s), round(float(rng.lognormal(2.8, 0.8)), 1), rng.choice(["BUY", "SELL"]), acc,
                         rng.choice(mms, p=mm_w)))

    # legitimate one-way block buyer sweeping maker 3
    for s in rng.uniform(0, secs, 4):
        for _ in range(8):
            rows.append((s, P(s), 400.0, "BUY", 9201, 3))

    d = pd.DataFrame(rows, columns=["s", "price", "base_amount", "taker_side", "user_taker_id", "user_maker_id"])
    d["time_exchange"] = (t0 + pd.to_timedelta(d.pop("s"), unit="s")).dt.strftime("%Y-%m-%dT%H:%M:%S.%f")
    d["price"] = d.price.round(4)
    d.sort_values("time_exchange")[["time_exchange", "price", "base_amount", "taker_side", "user_taker_id",
                                    "user_maker_id"]].to_csv(path, index=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", default=None, help="keep outputs in this directory")
    a = ap.parse_args()
    out = a.keep or tempfile.mkdtemp(prefix="washscan_synth_")
    os.makedirs(out, exist_ok=True)
    data = os.path.join(out, "synthetic.csv")
    make_tape(data)
    subprocess.run([sys.executable, os.path.join(ROOT, "run_all.py"), "--data", data, "--out", out], check=True)
    fa = pd.read_csv(os.path.join(out, "findings", "14_flagged_accounts.csv"))
    wash = set(fa[fa.verdict == "wash trading"].account.astype(int)) if len(fa) else set()
    planted = {9001, 9002, 9101, 9102, 9103, 9104, 9105}
    print("\nflagged as wash:", sorted(wash))
    print("planted        :", sorted(planted))
    ok = wash == planted
    print("RESULT:", "PASS" if ok else "FAIL",
          "| missed:", sorted(planted - wash), "| false positives:", sorted(wash - planted))
    if not a.keep:
        shutil.rmtree(out, ignore_errors=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
