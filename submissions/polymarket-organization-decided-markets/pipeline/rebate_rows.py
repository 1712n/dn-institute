"""Consolidate the maker-rebate rows into one table that can be committed.

The liquidity-provider gate (tiers.maker_rebates) counts MAKER_REBATE rows per
wallet. The rows come from two raw sources kept outside the repository:

  activity  the activity files of the wallets whose history was pulled (up to
            collect_wallet.py's page cap; see DATA-DICTIONARY.md)
            (collect_wallet.py; one file per wallet in the wallet folder)
  pulled    the rebate-only pulls for every other candidate
            (collect_rebates.py; <wallet folder>/../rebates/)

This step copies the four columns the gate reads from both sources into
data/maker_rebates.parquet, tagged by source and in the order the gate used to
read them (activity files, then pulled files, each sorted by file name), so
the gate's counts and sums are unchanged. It also lists the wallets that have
an activity file (data/activity_wallets.csv), which enrich_traders.py reports
as rebate-checked. No name, pseudonym or profile field is copied.

Usage: python rebate_rows.py
"""
import sys

import pandas as pd

import config as C

COLS = ["proxy_wallet", "type", "timestamp", "usdc_size"]
OUT = C.CANON / "maker_rebates.parquet"
WALLETS_OUT = C.CANON / "activity_wallets.csv"


def main():
    C.need_dir(C.WALLETS, "wallet")
    pulled_dir = C.need_dir(C.WALLETS.parent / "rebates", "rebate")
    rows, wallets = [], []
    for f in sorted(C.WALLETS.glob("*_activity.parquet")):
        a = pd.read_parquet(f, columns=COLS)
        if len(a):
            wallets.append((str(a["proxy_wallet"].iloc[0]).lower(), f.name))
        rows.append(a[a["type"] == "MAKER_REBATE"].assign(source="activity"))
    n_act = sum(len(r) for r in rows)
    for f in sorted(pulled_dir.glob("*.parquet")):
        rows.append(pd.read_parquet(f, columns=COLS).assign(source="pulled"))
    r = pd.concat(rows, ignore_index=True)
    # the numeric conversions the gate applies on read, done once here so the
    # file has one type per column (the gate repeats them; they are idempotent)
    r["timestamp"] = pd.to_numeric(r["timestamp"])
    r["usdc_size"] = pd.to_numeric(r["usdc_size"], errors="coerce")
    r.to_parquet(OUT, index=False)
    pd.DataFrame(wallets, columns=["proxy_wallet", "activity_file"]).to_csv(WALLETS_OUT, index=False)
    print(f"{OUT.name}: {len(r):,} rows ({n_act:,} from {len(wallets)} activity files, {len(r) - n_act:,} pulled); "
          f"{WALLETS_OUT.name}: {len(wallets)} files, {len(set(w for w, _ in wallets))} wallets", file=sys.stderr)


if __name__ == "__main__":
    main()
