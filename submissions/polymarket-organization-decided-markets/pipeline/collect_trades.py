"""Collect the complete, both-sided trade tape for every market in the
population from the Polymarket Data API v2.

For each condition id two feeds are pulled:
  taker_only=false  every fill row, maker rows included (the tape)
  taker_only=true   the taker rows only, used to flag which rows are takers
Rows are keyed on (transaction_hash, proxy_wallet, token_id, side, size, price)
to mark is_taker. One Parquet file per condition under data/tapes/, plus a
manifest with row counts, time span and a SHA-256 of each file.

Resumable: conditions already in the manifest are skipped.
"""
import hashlib
import sys
import time
from datetime import datetime, timezone

import pandas as pd
import requests

import config as C

COLS = ["proxy_wallet", "side", "token_id", "condition_id", "size", "price",
        "timestamp", "outcome", "outcome_index", "transaction_hash", "name",
        "pseudonym"]


def get(session, url, params):
    last = None
    for attempt in range(6):
        try:
            r = session.get(url, params=params, timeout=C.TIMEOUT)
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}: {r.text[:200]}"
            if r.status_code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            if 400 <= r.status_code < 500:
                break  # a client error will not improve with retries
        except requests.RequestException as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"failed: {url} {params} last={last}")


def pull_feed(session, condition_id, taker_only):
    rows, cursor, pages = [], None, 0
    while True:
        params = {"condition": condition_id, "limit": C.PAGE,
                  "taker_only": "true" if taker_only else "false"}
        if cursor:
            params["cursor"] = cursor
        j = get(session, f"{C.DATA_API}/v2/trades", params)
        data = j.get("data") or []
        rows.extend(data)
        pages += 1
        cursor = (j.get("pagination") or {}).get("next_cursor")
        time.sleep(C.SLEEP)
        if not cursor or not data:
            break
    return rows, pages


def key(df):
    return (df["transaction_hash"] + "|" + df["proxy_wallet"] + "|" + df["token_id"]
            + "|" + df["side"] + "|" + df["size"].astype(str) + "|" + df["price"].astype(str))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(first_events=(), pop_path=None):
    pop = pd.read_csv(pop_path or C.POPULATION_CSV, dtype=str)
    # calibration events first, then the rest by event volume descending
    pop["_prio"] = pop["event_id"].map(lambda e: 0 if e in set(first_events) else 1)
    pop["_vol"] = pd.to_numeric(pop["event_volume"], errors="coerce").fillna(0)
    pop = pop.sort_values(["_prio", "_vol"], ascending=[True, False])
    conds = pop["condition_id"].dropna().unique().tolist()
    C.TAPES.mkdir(parents=True, exist_ok=True)
    done = set()
    if C.MANIFEST.exists():
        done = set(pd.read_csv(C.MANIFEST, dtype=str)["condition_id"])
    todo = [c for c in conds if c not in done]
    print(f"conditions {len(conds)}, already done {len(done)}, to do {len(todo)}", file=sys.stderr)

    session = requests.Session()
    session.headers["User-Agent"] = "polymarket-insider-study"
    for i, cid in enumerate(todo, 1):
        t0 = time.time()
        all_rows, p_all = pull_feed(session, cid, taker_only=False)
        taker_rows, p_tk = pull_feed(session, cid, taker_only=True)
        if not all_rows:
            df = pd.DataFrame(columns=COLS + ["is_taker"])
        else:
            df = pd.DataFrame(all_rows)
            for c in COLS:
                if c not in df.columns:
                    df[c] = None
            df = df[COLS].copy()
            df["size"] = df["size"].astype(float)
            df["price"] = df["price"].astype(float)
            df["timestamp"] = df["timestamp"].astype("int64")
            tk = pd.DataFrame(taker_rows)
            if len(tk):
                tk["size"] = tk["size"].astype(float)
                tk["price"] = tk["price"].astype(float)
                df["is_taker"] = key(df).isin(set(key(tk)))
            else:
                df["is_taker"] = False
            df = df.sort_values(["timestamp", "transaction_hash"]).reset_index(drop=True)
        path = C.TAPES / f"{cid}.parquet"
        df.to_parquet(path, index=False)
        rec = {
            "condition_id": cid,
            "rows": len(df),
            "taker_rows": int(df["is_taker"].sum()) if len(df) else 0,
            "wallets": df["proxy_wallet"].nunique() if len(df) else 0,
            "first_ts": int(df["timestamp"].min()) if len(df) else None,
            "last_ts": int(df["timestamp"].max()) if len(df) else None,
            "pages_all": p_all,
            "pages_taker": p_tk,
            "sha256": sha256(path),
            "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        pd.DataFrame([rec]).to_csv(C.MANIFEST, mode="a", index=False,
                                   header=not C.MANIFEST.exists())
        print(f"{i}/{len(todo)} {cid[:12]} rows={len(df)} takers={rec['taker_rows']} "
              f"wallets={rec['wallets']} {time.time()-t0:.1f}s", file=sys.stderr)


if __name__ == "__main__":
    args = sys.argv[1:]
    pop_path = None
    if args and args[0].startswith("--pop="):
        pop_path, args = args[0].split("=", 1)[1], args[1:]
    main(first_events=tuple(args), pop_path=pop_path)
