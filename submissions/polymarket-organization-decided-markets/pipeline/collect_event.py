"""Collect one event outside the study population, for calibration only.

Usage: python collect_event.py <gamma_event_id>
Fetches the event's markets from Gamma, appends them to
data/calibration_population.csv (same columns as population.csv, decider set
to 'calibration'), and pulls each market's both-sided tape into data/tapes/
using the same code path as collect_trades.py. Manifest rows go to the shared
tapes manifest.
"""
import json
import sys
import time
from datetime import datetime, timezone

import pandas as pd
import requests

import config as C
from collect_trades import COLS, key, pull_feed, sha256


def main(event_id):
    s = requests.Session()
    s.headers["User-Agent"] = "polymarket-insider-study"
    e = s.get(f"{C.GAMMA}/events/{event_id}", timeout=C.TIMEOUT).json()
    rows = []
    for m in e.get("markets", []):
        outcomes = json.loads(m.get("outcomes") or "[]")
        prices = json.loads(m.get("outcomePrices") or "[]")
        tokens = json.loads(m.get("clobTokenIds") or "[]")
        win = next((k for k, p in enumerate(prices) if p == "1"), None)
        rows.append({
            "event_id": str(e["id"]), "event_slug": e.get("slug"), "event_title": e.get("title"),
            "event_volume": e.get("volume"), "event_end": e.get("endDate"), "neg_risk": e.get("negRisk"),
            "tags": ",".join(t.get("slug", "") for t in e.get("tags", [])), "decider": "calibration",
            "market_id": str(m["id"]), "question": m.get("question"), "condition_id": m.get("conditionId"),
            "token_yes": tokens[0] if tokens else None, "token_no": tokens[1] if len(tokens) > 1 else None,
            "outcome_0": outcomes[0] if outcomes else None, "outcome_1": outcomes[1] if len(outcomes) > 1 else None,
            "winner_index": win, "winner": outcomes[win] if win is not None and win < len(outcomes) else None,
            "market_volume": m.get("volumeNum"), "start_date": m.get("startDate"), "end_date": m.get("endDate"),
            "closed_time": m.get("closedTime"), "uma_end_date": m.get("umaEndDate"),
            "uma_status": m.get("umaResolutionStatus"), "gamma_version": m.get("version"),
            "resolution_source": m.get("resolutionSource"),
        })
    df = pd.DataFrame(rows)
    cp = C.DATA / "calibration_population.csv"
    if cp.exists():
        old = pd.read_csv(cp, dtype=str)
        df = pd.concat([old[old["event_id"] != str(e["id"])], df.astype(str)], ignore_index=True)
    df.to_csv(cp, index=False)
    print(f"event {e['id']} {e.get('title')!r}: {len(rows)} markets", file=sys.stderr)

    C.TAPES.mkdir(parents=True, exist_ok=True)
    done = set(pd.read_csv(C.MANIFEST, dtype=str)["condition_id"]) if C.MANIFEST.exists() else set()
    for r in rows:
        cid = r["condition_id"]
        if not cid or cid in done:
            continue
        t0 = time.time()
        all_rows, p_all = pull_feed(s, cid, taker_only=False)
        taker_rows, p_tk = pull_feed(s, cid, taker_only=True)
        tape = pd.DataFrame(all_rows)
        if len(tape):
            for c in COLS:
                if c not in tape.columns:
                    tape[c] = None
            tape = tape[COLS].copy()
            tape["size"] = tape["size"].astype(float)
            tape["price"] = tape["price"].astype(float)
            tape["timestamp"] = tape["timestamp"].astype("int64")
            tk = pd.DataFrame(taker_rows)
            if len(tk):
                tk["size"] = tk["size"].astype(float)
                tk["price"] = tk["price"].astype(float)
                tape["is_taker"] = key(tape).isin(set(key(tk)))
            else:
                tape["is_taker"] = False
            tape = tape.sort_values(["timestamp", "transaction_hash"]).reset_index(drop=True)
        else:
            tape = pd.DataFrame(columns=COLS + ["is_taker"])
        path = C.TAPES / f"{cid}.parquet"
        tape.to_parquet(path, index=False)
        rec = {"condition_id": cid, "rows": len(tape), "taker_rows": int(tape["is_taker"].sum()) if len(tape) else 0,
               "wallets": tape["proxy_wallet"].nunique() if len(tape) else 0,
               "first_ts": int(tape["timestamp"].min()) if len(tape) else None,
               "last_ts": int(tape["timestamp"].max()) if len(tape) else None,
               "pages_all": p_all, "pages_taker": p_tk, "sha256": sha256(path),
               "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        pd.DataFrame([rec]).to_csv(C.MANIFEST, mode="a", index=False, header=not C.MANIFEST.exists())
        print(f"  {cid[:12]} {r['question'][:50]!r} rows={len(tape)} takers={rec['taker_rows']} {time.time()-t0:.1f}s", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
