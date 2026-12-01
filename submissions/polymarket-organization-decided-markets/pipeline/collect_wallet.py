"""Pull one wallet's public history from the Data API v2 (up to about 400 pages per feed):
all trades (both sides, with is_taker flag), all activity including
deposits, withdrawals, redemptions and rewards, and current positions.

Usage: python collect_wallet.py <proxy_wallet_address> <label>
Writes data/wallets/<label>_trades.parquet, <label>_activity.parquet,
<label>_positions.parquet.
"""
import sys
import time

import pandas as pd
import requests

import config as C
from collect_trades import get, key


def pull(session, path, params):
    rows, cursor, pages = [], None, 0
    while True:
        p = dict(params)
        if cursor:
            p["cursor"] = cursor  # /v2/activity requires 'user' on every page
        j = get(session, f"{C.DATA_API}{path}", p)
        data = j.get("data") or []
        rows.extend(data)
        pages += 1
        cursor = (j.get("pagination") or {}).get("next_cursor")
        time.sleep(C.SLEEP)
        if not cursor or not data or pages > 400:
            break
    return rows


def main(addr, label):
    addr = addr.lower()
    C.WALLETS.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    s.headers["User-Agent"] = "polymarket-insider-study"

    allr = pull(s, "/v2/trades", {"user": addr, "start": 1, "limit": C.PAGE, "taker_only": "false"})
    tk = pull(s, "/v2/trades", {"user": addr, "start": 1, "limit": C.PAGE, "taker_only": "true"})
    df = pd.DataFrame(allr)
    if len(df):
        df["size"] = df["size"].astype(float)
        df["price"] = df["price"].astype(float)
        t = pd.DataFrame(tk)
        if len(t):
            t["size"] = t["size"].astype(float)
            t["price"] = t["price"].astype(float)
            df["is_taker"] = key(df).isin(set(key(t)))
        else:
            df["is_taker"] = False
        df = df.sort_values("timestamp").reset_index(drop=True)
    df.to_parquet(C.WALLETS / f"{label}_trades.parquet", index=False)

    act = pull(s, "/v2/activity", {"user": addr, "start": 1, "limit": 500,
                                   "exclude_deposits_withdrawals": "false"})
    adf = pd.DataFrame(act)
    adf.to_parquet(C.WALLETS / f"{label}_activity.parquet", index=False)

    pos = []
    for status in ("OPEN", "REDEEMABLE", "CLOSED"):
        pos.extend(pull(s, "/v2/positions", {"user": addr, "status": status, "limit": C.PAGE}))
    pdf = pd.DataFrame(pos)
    pdf.to_parquet(C.WALLETS / f"{label}_positions.parquet", index=False)

    usd = (df["size"] * df["price"]).sum() if len(df) else 0
    print(f"{label} {addr}: trades={len(df)} takers={int(df['is_taker'].sum()) if len(df) else 0} "
          f"markets={df['condition_id'].nunique() if len(df) else 0} gross_usd={usd:,.0f} "
          f"activity={len(adf)} types={adf['type'].value_counts().to_dict() if len(adf) else {}} "
          f"positions={len(pdf)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
