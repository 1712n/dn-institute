#!/usr/bin/env python3
"""Exact-size three-account cycles (A->B->C->A within 10 min). Usage: python cycles3.py trades.csv"""
import sys, numpy as np, pandas as pd
d = pd.read_csv(sys.argv[1])
ms = pd.to_datetime(d.time_exchange).values.astype("datetime64[ms]").astype(np.int64)
buy = (d.taker_side == "BUY").values
x = pd.DataFrame(dict(ms=ms, k=(d.base_amount * 10).round().astype(int),
    s=np.where(buy, d.user_maker_id, d.user_taker_id), b=np.where(buy, d.user_taker_id, d.user_maker_id)))
x = x[x.k >= 1000]; x = x[x.groupby("k").k.transform("size").between(3, 300)]
found = 0
for _, g in x.groupby("k"):
    r = list(g[["ms", "s", "b"]].itertuples(index=False)); by = {}; used = set()
    for i, e in enumerate(r): by.setdefault(e.s, []).append(i)
    for i, e in enumerate(r):
        if i in used: continue
        for j in by.get(e.b, []):
            f = r[j]
            if j <= i or j in used or f.ms - e.ms > 600_000 or f.b in (e.s, e.b): continue
            h = next((h for h in by.get(f.b, []) if h > j and h not in used and r[h].b == e.s and r[h].ms - e.ms <= 600_000), None)
            if h is not None: used |= {i, j, h}; found += 1; break
print("three-account cycles (size >= 100 units):", found)
