"""Maker-rebate check for the stage-2 universe (2026-10-30).

The liquidity-provider test in tiers.py marks a wallet as a professional
market maker when its activity holds at least one MAKER_REBATE row. Activity
was pulled only for the 516 profiled wallets, so on the first run the rebate
half of the test covered 53 of 947 High and Medium wallets (pre-registration
§3, build note 4: a stated coverage limit). This script closes the gap without
changing the rule: for every wallet with an anticipation row it asks the Data
API for MAKER_REBATE activity only (/v2/activity?type=MAKER_REBATE, checked
2026-10-30 to filter server-side), in priority order:

  1. wallets High or Medium in the provisional tiers, or with $5,000+ of
     pre-clock paying cost in one event (the ones the rule can demote)
  2. wallets with three or more anticipation rows (the repeat route to Medium)
  3. every other wallet with an anticipation row

Writes data/rebate_check.csv (one row per attempt, zeros included, so coverage
is auditable; a retried wallet keeps its failed row beside the ok one) and, for
wallets with rebates, the raw rows to rebates/<wallet>.parquet beside the wallet
folder, which rebate_rows.py consolidates. At most MAX_PAGES pages of 500 rows per
wallet; a wallet that hits the cap is marked capped (the rule needs one row).
Resumable: wallets already checked are skipped. Read-only public API.

Usage: python collect_rebates.py [max_wallets] [--from=<anticipation.csv>[,<another>]]
"""
import sys
import time
from datetime import datetime, timezone

import pandas as pd
import requests

import config as C

OUT = C.CANON / "rebate_check.csv"  # shared by every run folder (tiers.py reads it here)
RAW = C.WALLETS.parent / "rebates"
MAX_PAGES = 4
LIMIT = 500


def targets(paths=None):
    """paths: early-buying files to take candidates from (default
    data/anticipation.csv). The final run's own file can be added, so wallets
    that only appear under the fee-corrected clock or in added events are
    checked too."""
    paths = paths or [C.CANON / "anticipation.csv"]
    a = pd.concat([pd.read_csv(p, dtype={"event_id": str}) for p in paths], ignore_index=True)
    if "std_row" in a.columns:
        a["paying_cost_pre"] = a["paying_cost_pre"].fillna(a.get("paying_cost_pre_loo"))
    a["proxy_wallet"] = a["proxy_wallet"].str.lower()
    g = a.groupby(["proxy_wallet", "event_id"])["paying_cost_pre"].sum().reset_index()
    big = set(g.loc[g["paying_cost_pre"] >= 5000, "proxy_wallet"])
    tiers_file = C.CANON / "traders_ranked_v3prov.csv"
    if tiers_file.exists():
        t = pd.read_csv(tiers_file, usecols=["proxy_wallet", "tier"])
        big |= set(t.loc[t["tier"].isin(["High", "Medium"]), "proxy_wallet"].str.lower())
    n_rows = g.groupby("proxy_wallet").size()
    rep = set(n_rows[n_rows >= 3].index)
    every = set(g["proxy_wallet"])
    order = sorted(big) + sorted(rep - big) + sorted(every - big - rep)
    prio = {w: 1 for w in big} | {w: 2 for w in rep - big} | {w: 3 for w in every - big - rep}
    return order, prio


def profiled():
    done = set()
    for f in C.WALLETS.glob("*_activity.parquet"):
        try:
            x = pd.read_parquet(f, columns=["proxy_wallet"])
        except Exception:
            continue
        if len(x):
            done.add(str(x["proxy_wallet"].iloc[0]).lower())
    return done


def pull(session, wallet):
    rows, cursor = [], None
    for page in range(MAX_PAGES):
        p = {"user": wallet, "type": "MAKER_REBATE", "limit": LIMIT}
        if cursor:
            p["cursor"] = cursor
        for attempt in range(5):
            try:
                r = session.get(f"{C.DATA_API}/v2/activity", params=p, timeout=C.TIMEOUT)
                if r.status_code == 200:
                    break
                if r.status_code == 429:
                    time.sleep(10 * (attempt + 1))
                    continue
            except requests.RequestException:
                pass
            time.sleep(2 * (attempt + 1))
        else:
            raise RuntimeError(f"HTTP failure for {wallet}")
        j = r.json()
        data = j.get("data") or []
        rows.extend(data)
        cursor = (j.get("pagination") or {}).get("next_cursor")
        time.sleep(C.SLEEP)
        if not cursor or not data:
            return rows, False
    return rows, True


def main(max_wallets=None, paths=None):
    order, prio = targets(paths)
    skip = profiled()
    # only successful checks count as done; a wallet whose pull failed is retried
    seen = set()
    if OUT.exists():
        prev = pd.read_csv(OUT, usecols=["proxy_wallet", "status"])
        seen = set(prev.loc[prev["status"] == "ok", "proxy_wallet"])
    todo = [w for w in order if w not in skip and w not in seen]
    if max_wallets:
        todo = todo[:max_wallets]
    print(f"targets {len(order)} (priority 1: {sum(1 for v in prio.values() if v == 1)}); "
          f"profiled already {len(skip & set(order))}; checked before {len(seen)}; to check now {len(todo)}",
          file=sys.stderr, flush=True)
    RAW.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    s.headers["User-Agent"] = "polymarket-insider-study"
    new_file = not OUT.exists()
    n_lp = 0
    for i, w in enumerate(todo, 1):
        try:
            rows, capped = pull(s, w)
            status = "ok"
        except Exception as e:
            rows, capped, status = [], False, f"error: {e}"
        usd = float(sum(float(x.get("usdcSize") or x.get("usdc_size") or 0) for x in rows))
        if rows:
            n_lp += 1
            pd.DataFrame(rows).astype(str).to_parquet(RAW / f"{w}.parquet", index=False)
        rec = pd.DataFrame([{"proxy_wallet": w, "priority": prio[w], "rebate_rows": len(rows), "rebate_usd": round(usd, 2),
                             "capped": capped, "status": status,
                             "checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}])
        rec.to_csv(OUT, mode="a", header=new_file, index=False)
        new_file = False
        if i % 100 == 0:
            print(f"  {i}/{len(todo)} checked; {n_lp} with rebates so far", file=sys.stderr, flush=True)
    print(f"done: {len(todo)} checked, {n_lp} with at least one MAKER_REBATE row -> {OUT}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--from=")]
    f = [x.split("=", 1)[1] for x in sys.argv[1:] if x.startswith("--from=")]
    main(int(a[0]) if a else None, [p for x in f for p in x.split(",")] or None)
