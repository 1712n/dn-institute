"""Pull full histories for the top-N wallets of the pooled ranking so that
profile_leads.py can separate professionals from narrow, fresh wallets.

Usage: python collect_wallets_batch.py [N]   (default 200)
Labels are "top_<first 10 hex>" so the files are self-describing. Wallets with
files already present are skipped.
"""
import sys

import pandas as pd

import config as C
from collect_wallet import main as pull_one


def main(n=200):
    r = pd.read_csv(C.DATA / "ranked.csv", dtype=str)
    wallets = r["proxy_wallet"].drop_duplicates().head(n).tolist()
    C.WALLETS.mkdir(parents=True, exist_ok=True)
    existing = {p.name.replace("_trades.parquet", "") for p in C.WALLETS.glob("*_trades.parquet")}
    done_addrs = set()
    for lab in existing:
        try:
            t = pd.read_parquet(C.WALLETS / f"{lab}_trades.parquet", columns=["proxy_wallet"])
            if len(t):
                done_addrs.add(t["proxy_wallet"].iloc[0].lower())
        except Exception:
            pass
    todo = [w for w in wallets if w.lower() not in done_addrs]
    print(f"top {n}: {len(wallets)} wallets, {len(todo)} to pull", file=sys.stderr)
    for i, w in enumerate(todo, 1):
        try:
            pull_one(w, f"top_{w[2:12]}")
        except Exception as e:
            print(f"  {w[:12]} failed: {e}", file=sys.stderr)
        if i % 10 == 0:
            print(f"  {i}/{len(todo)}", file=sys.stderr)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 200)
