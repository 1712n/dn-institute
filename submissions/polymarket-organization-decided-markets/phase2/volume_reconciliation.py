"""What is Gamma's market volume? Reconciled against the trade tapes.

Aggregates every tape per market and sets Gamma's `market_volume` beside three
candidates: taker notional (size x price over taker rows), both-sided notional
(every row) and taker-side shares. The result: Gamma's figure is shares traded,
counted once, not dollars.
Taker shares match it within 1% in 96.2% of the 6,907 markets with both figures.

Reads the tapes as collected or the packed parts (one query over the tape
folder), data/v4/population.csv and data/tapes_manifest.csv. The tapes are the
raw Data API rows: no fee correction, because the question is what Gamma counted.

Output: phase2/volume_reconciliation_2026-10-29.csv, one row per market of the
final run's population with a tape. The first version, run ad hoc on 2026-10-29,
covered all 935 swept events; since 2026-10-31 this script covers the events
that closed inside the window, whose tapes are the ones packed, and the five
halftime events are added. Rows for the other events are unchanged.

Usage: python volume_reconciliation.py [out csv]
"""
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pipeline"))
import config as C  # noqa: E402

OUT = HERE / "volume_reconciliation_2026-10-29.csv"


def tape_aggregates():
    tapes = C.need_dir(C.TAPES, "tape")
    q = f"""SELECT condition_id, count(*) AS rows_, sum(is_taker::INT) AS taker_rows,
                   count(DISTINCT transaction_hash) AS n_tx, count(DISTINCT proxy_wallet) AS wallets,
                   sum(CASE WHEN is_taker THEN size * price END) AS taker_notional,
                   sum(size * price) AS both_sided_notional,
                   sum(CASE WHEN is_taker THEN size END) AS taker_shares,
                   min(timestamp) AS first_ts, max(timestamp) AS last_ts
            FROM read_parquet('{(tapes / '*.parquet').as_posix()}', union_by_name=true)
            GROUP BY condition_id"""
    con = duckdb.connect()
    con.execute("SET threads=1")  # a fixed summation order, so reruns match to the byte
    return con.execute(q).df().rename(columns={"rows_": "rows"})


def status(r):
    if r["rows"] == 0 and (pd.isna(r["market_volume"]) or r["market_volume"] == 0):
        return "no fills, no volume"
    if pd.isna(r["market_volume"]):
        return "gamma volume missing"
    if r["rows"] == 0:
        return "gamma volume > 0 but empty tape"
    if abs(r["ratio_taker_shares"] - 1) <= 0.01:
        return "fits shares (within 1%)"
    return "gamma > tape shares" if r["shares_minus_volume"] < 0 else "gamma < tape shares"


def main(out=OUT):
    pop = pd.read_csv(C.CANON / "v4" / "population.csv", dtype=str).drop_duplicates("condition_id")
    man = pd.read_csv(C.MANIFEST, dtype=str)[["condition_id", "pages_all"]]
    m = pop.merge(man, on="condition_id", how="inner").merge(tape_aggregates(), on="condition_id", how="left")
    for c in ("market_volume", "event_volume"):
        m[c] = pd.to_numeric(m[c], errors="coerce")
    m["pages_all"] = m["pages_all"].astype(int)
    m["rows"] = m["rows"].fillna(0).astype(int)
    ok = (m["rows"] > 0) & (m["market_volume"] > 0)
    for col, num in (("ratio_taker_notional", "taker_notional"), ("ratio_both_sided", "both_sided_notional"),
                     ("ratio_taker_shares", "taker_shares")):
        m[col] = np.where(ok, m[num] / m["market_volume"], np.nan)
    m["avg_taker_price"] = np.where(m["taker_shares"] > 0, m["taker_notional"] / m["taker_shares"], np.nan)
    m["shares_minus_volume"] = np.where(ok, m["taker_shares"] - m["market_volume"], np.nan)
    for ts, col in (("first_ts", "first_fill_utc"), ("last_ts", "last_fill_utc")):
        # convert only markets with fills: a NaN in the epoch column made pandas raise an
        # overflow on some runs and not others
        t = m[ts].dropna().astype("int64")
        m[col] = pd.to_datetime(t, unit="s", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S").reindex(m.index)
    m["shares_hypothesis"] = m.apply(status, axis=1)
    for c in ("taker_notional", "both_sided_notional", "taker_shares", "market_volume", "event_volume",
              "shares_minus_volume"):
        m[c] = m[c].round(2) + 0.0  # + 0.0 turns -0.0 into 0.0
    for c in ("avg_taker_price", "ratio_taker_notional", "ratio_both_sided", "ratio_taker_shares"):
        m[c] = m[c].round(4)
    cols = ["event_id", "event_title", "condition_id", "question", "neg_risk", "decider", "start_date", "closed_time",
            "event_volume", "market_volume", "rows", "taker_rows", "pages_all", "wallets", "n_tx", "taker_notional",
            "both_sided_notional", "taker_shares", "avg_taker_price", "ratio_taker_notional", "ratio_both_sided",
            "ratio_taker_shares", "shares_minus_volume", "first_fill_utc", "last_fill_utc", "shares_hypothesis"]
    m = m[cols].sort_values(["event_id", "condition_id"])
    m.to_csv(out, index=False)
    fit = m[ok.reindex(m.index)]
    print(f"{len(m):,} markets; {len(fit):,} with both figures; taker shares within 1%: "
          f"{(fit['ratio_taker_shares'].sub(1).abs() <= 0.01).sum():,}", file=sys.stderr)
    print(m["shares_hypothesis"].value_counts().to_string(), file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else OUT)
