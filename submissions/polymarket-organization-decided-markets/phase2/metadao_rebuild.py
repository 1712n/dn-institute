"""Rebuild the running commitment total of four MetaDAO sales from Solana,
using the public RPC only (no key). Its helpers (rpc, get_tx, account_keys) are
also used, offline, by metadao_prior_sales.py; running main() itself needs the
network and the run inputs data/ranked.csv and data/population.csv as they stood
on Oct 28 (copies are in data/provisional_2026-10-28/).

Per sale:
  1. discover: list the launchpad program's signatures inside the sale window,
     fetch a sample of 40 transactions, and take the sale vault as the stablecoin
     account with the most inflows (position-1 accounts were not consistent).
     Candidates are logged so the choice can be checked.
  2. list: every signature that touches the launch account, up to the horizon
     (latest first fill of any top-500 book on that event, plus 2 hours).
  3. fetch: each transaction body; keep a compact row (time, error, launchpad
     instruction tags, stablecoin balance changes per token account).
  4. summarise: the vault is the stablecoin account with the most inflows; the
     running total is its cumulative balance change. The final total is checked
     against the Polymarket threshold markets' resolutions for the same sale.
Outputs (compact, a few MB): data/chain/solana/<sale>_launch.json,
<sale>_sigs.json, <sale>_txs.jsonl, <sale>_running_total.csv, summary.json.
Caps: 120,000 RPC calls and 10 hours per run; resumable (rows already fetched
are skipped); a PAUSED.txt file in data/chain/solana stops it cleanly.
Usage: python metadao_rebuild.py [--discover-only sale]
"""
import ctypes
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

CH = Path(__file__).resolve().parents[1]
DATA = CH / "data"
OUT = DATA / "chain" / "solana"
LOG = DATA / "metadao_rebuild.log"
RPC = "https://api.mainnet-beta.solana.com"
PROGRAMS = {"v0.6": "MooNyh4CBUYEKyXVnjGYQ8mEiJDpGvJMdvrZx1iGeHV", "v0.7": "moontUzsdepotRGe5xsfip7vLPTJnVuafqdUWexVnPM"}
# order = most top-100 books first
SALES = {"ranger": ("139418", "v0.7", "2026-01-02", "2026-01-11"),
         "hurupay": ("190673", "v0.7", "2026-01-27", "2026-02-08"),
         "solomon": ("78989", "v0.6", "2025-11-10", "2025-11-19"),
         "p2p": ("270550", "v0.7", "2026-03-13", "2026-04-01")}
STABLES = {"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "USDT"}
MAX_CALLS, WALL_CAP_S, MIN_GAP_S, WORKERS = 120_000, 10 * 3600, 0.3, 3
T0 = time.time()
calls = {"n": 0, "429": 0}
_lock = threading.Lock()
_last = [0.0]


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def stop_reason():
    if (OUT / "PAUSED.txt").exists():
        return "PAUSED.txt present"
    if calls["n"] >= MAX_CALLS:
        return f"call cap {MAX_CALLS}"
    if time.time() - T0 > WALL_CAP_S:
        return "wall-time cap"
    return None


def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, body, {"Content-Type": "application/json", "User-Agent": "research"})
    for wait in (0, 2, 5, 10, 20, 40, 60):
        time.sleep(wait)
        with _lock:  # global pacing across workers
            gap = MIN_GAP_S - (time.time() - _last[0])
            if gap > 0:
                time.sleep(gap)
            _last[0] = time.time()
            calls["n"] += 1
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                j = json.loads(r.read())
            if "error" in j and j["error"].get("code") in (429, -32429):
                calls["429"] += 1
                continue
            return j
        except urllib.error.HTTPError as e:
            if e.code == 429:
                calls["429"] += 1
                continue
            if e.code >= 500:
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            continue
    raise RuntimeError(f"{method} failed after retries")


def ts(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()


def get_tx(sig):
    # The public endpoint sometimes returns a null result for a valid signature;
    # retry, and let fetch() count any that stay null (Ranger 2026-10-28 lost 7,
    # $3,538 against the vault's own balance, before this retry existed).
    for wait in (0, 3, 10):
        time.sleep(wait)
        tx = rpc("getTransaction", [sig, {"encoding": "json", "maxSupportedTransactionVersion": 0}]).get("result")
        if tx:
            return tx
    return None


def account_keys(tx):
    msg = tx["transaction"]["message"]
    keys = list(msg["accountKeys"])
    la = (tx.get("meta") or {}).get("loadedAddresses") or {}
    return keys + la.get("writable", []) + la.get("readonly", [])


def launchpad_ixs(tx, program):
    keys = account_keys(tx)
    msg = tx["transaction"]["message"]
    ixs = list(msg["instructions"])
    for inner in (tx.get("meta") or {}).get("innerInstructions") or []:
        ixs.extend(inner["instructions"])
    return [(ix, keys) for ix in ixs if keys[ix["programIdIndex"]] == program]


def discover(sale):
    p = OUT / f"{sale}_launch.json"
    if p.exists():
        return json.loads(p.read_text())
    eid, ver, a, b = SALES[sale]
    program = PROGRAMS[ver]
    start, end = ts(a), ts(b)
    before, inwin = None, []
    while True:
        res = rpc("getSignaturesForAddress", [program, {"limit": 1000, **({"before": before} if before else {})}])["result"]
        if not res:
            break
        inwin += [s for s in res if s.get("blockTime") and start <= s["blockTime"] < end and not s.get("err")]
        before = res[-1]["signature"]
        if res[-1].get("blockTime", 0) < start:
            break
    # The sale's vault is the stablecoin account that receives money in most
    # sampled transactions (Hurupay test 2026-10-28: 21 of 25 samples, matching
    # the commitment-type instructions). Position-1 accounts were not consistent.
    step = max(1, len(inwin) // 40)
    inflow, owner, n = Counter(), {}, 0
    for s in inwin[::step][:40]:
        tx = get_tx(s["signature"])
        if not tx:
            continue
        n += 1
        for acct, own, mint, d in compact(s["signature"], tx, program)["d"]:
            if d > 0:
                inflow[acct] += 1
                owner[acct] = own
    top = inflow.most_common(5)
    out = {"sale": sale, "event_id": eid, "program": program, "version": ver, "window": [a, b],
           "program_sigs_in_window": len(inwin), "samples": n,
           "vault_candidates": [[k, c, owner.get(k)] for k, c in top],
           "launch": top[0][0] if top else None}  # the vault: its signatures are listed next
    p.write_text(json.dumps(out, indent=1))
    log(f"{sale}: discover: {len(inwin)} program signatures in window; vault candidates "
        f"{[(k[:8], c) for k, c in top[:3]]} of {n} samples")
    return out


def horizon(eid, end):
    h = []
    for f in ("ranked.csv", "ranked_peak.csv"):
        r = pd.read_csv(DATA / f, usecols=["event_id", "rank", "first_ts"], dtype={"event_id": str})
        r = r[(r["event_id"] == eid) & (r["rank"] <= 500)]
        if len(r):
            h.append(float(r["first_ts"].max()))
    return min(max(h) + 7200, end) if h else end


def list_sigs(sale, launch, hz):
    p = OUT / f"{sale}_sigs.json"
    if p.exists():
        return json.loads(p.read_text())
    before, sigs = None, []
    while True:
        res = rpc("getSignaturesForAddress", [launch, {"limit": 1000, **({"before": before} if before else {})}])["result"]
        if not res:
            break
        sigs += [{"sig": s["signature"], "t": s.get("blockTime"), "err": bool(s.get("err"))} for s in res]
        before = res[-1]["signature"]
    sigs = sorted([s for s in sigs if s["t"] and s["t"] <= hz], key=lambda s: s["t"])
    p.write_text(json.dumps(sigs))
    log(f"{sale}: {len(sigs)} signatures touch the launch account up to the horizon")
    return sigs


def compact(sig, tx, program):
    meta = tx.get("meta") or {}
    keys = account_keys(tx)
    pre = {b["accountIndex"]: b for b in meta.get("preTokenBalances") or []}
    post = {b["accountIndex"]: b for b in meta.get("postTokenBalances") or []}
    deltas = []
    for i in set(pre) | set(post):
        b = post.get(i) or pre.get(i)
        if b["mint"] not in STABLES:
            continue
        d = int((post.get(i) or {}).get("uiTokenAmount", {}).get("amount", 0)) - int((pre.get(i) or {}).get("uiTokenAmount", {}).get("amount", 0))
        if d:
            deltas.append([keys[i], b.get("owner"), STABLES[b["mint"]], d / 10 ** b["uiTokenAmount"]["decimals"]])
    tags = sorted({ix.get("data", "")[:12] for ix, _ in launchpad_ixs(tx, program)})
    return {"sig": sig, "t": tx.get("blockTime"), "err": bool(meta.get("err")), "tags": tags, "d": deltas,
            "signer": keys[0]}


def fetch(sale, sigs, program):
    p = OUT / f"{sale}_txs.jsonl"
    done = set()
    if p.exists():
        done = {json.loads(l)["sig"] for l in p.open(encoding="utf-8")}
    todo = [s["sig"] for s in sigs if s["sig"] not in done and not s["err"]]
    log(f"{sale}: {len(done)} already fetched, {len(todo)} to fetch")
    n0, missing = len(done), 0
    with p.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(WORKERS) as ex:
        for i in range(0, len(todo), 60):
            why = stop_reason()
            if why:
                log(f"{sale}: stopping: {why}")
                return False
            batch = todo[i:i + 60]
            for sig, tx in zip(batch, ex.map(get_tx, batch)):
                if tx:
                    fh.write(json.dumps(compact(sig, tx, program)) + "\n")
                else:
                    missing += 1
            fh.flush()
            k = i + len(batch)
            if k % 600 < 60 or k == len(todo):
                rate = (len(done) + k - n0) / max(1, time.time() - T0)
                log(f"{sale}: {n0 + k}/{n0 + len(todo)} fetched; calls {calls['n']}, 429s {calls['429']}, ~{rate:.1f} tx/s")
    if missing:
        # not complete: a rerun fetches only these, since they are not in the jsonl
        log(f"{sale}: {missing} transactions came back null after retries; incomplete, rerun to fill")
        return False
    return True


def thresholds(eid):
    pop = pd.read_csv(DATA / "population.csv", dtype=str)
    e = pop[pop["event_id"] == eid]
    yes, no = [], []
    for q, w in zip(e["question"], e["winner"]):
        m = re.search(r"\$([\d.]+)\s*([KMB])", q, re.I)
        if not m or w not in ("Yes", "No"):
            continue
        v = float(m.group(1)) * {"K": 1e3, "M": 1e6, "B": 1e9}[m.group(2).upper()]
        (yes if w == "Yes" else no).append(v)
    return (max(yes) if yes else None, min(no) if no else None)


def summarise(sale):
    p = OUT / f"{sale}_txs.jsonl"
    rows = [json.loads(l) for l in p.open(encoding="utf-8")] if p.exists() else []
    d = pd.DataFrame([{"t": r["t"], "sig": r["sig"], "acct": a, "owner": o, "mint": m, "delta": x}
                      for r in rows if not r["err"] for a, o, m, x in r["d"]])
    if d.empty:
        return {"sale": sale, "rows": len(rows), "note": "no stablecoin movements"}
    inflows = d[d["delta"] > 0].groupby("acct").size()
    vault = inflows.idxmax()
    v = d[d["acct"] == vault].sort_values("t")
    v["running_total"] = v["delta"].cumsum()
    v["utc"] = pd.to_datetime(v["t"], unit="s", utc=True)
    v[["utc", "sig", "delta", "running_total"]].to_csv(OUT / f"{sale}_running_total.csv", index=False)
    lo, hi = thresholds(SALES[sale][0])
    peak = float(v["running_total"].max())
    return {"sale": sale, "tx_rows": len(rows), "vault": vault, "vault_mint": v["mint"].iloc[0],
            "commit_txs": int((v["delta"] > 0).sum()), "peak_total": round(peak, 2),
            "final_total": round(float(v["running_total"].iloc[-1]), 2),
            "market_bracket": [lo, hi], "peak_within_bracket": bool((lo is None or peak > lo) and (hi is None or peak <= hi)),
            "first_utc": str(v["utc"].min()), "last_utc": str(v["utc"].max())}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) > 2 and sys.argv[1] == "--discover-only":
        print(json.dumps(discover(sys.argv[2]), indent=1))
        return
    held = ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001) if sys.platform == "win32" else 0
    log(f"rebuild start; idle-sleep hold {'on' if held else 'NOT granted'}; caps {MAX_CALLS} calls, {WALL_CAP_S // 3600} h")
    summary = []
    for sale, (eid, ver, a, b) in SALES.items():
        if stop_reason():
            break
        info = discover(sale)
        if not info.get("launch"):
            log(f"{sale}: no launch account found; skipped")
            continue
        hz = horizon(eid, ts(b))
        sigs = list_sigs(sale, info["launch"], hz)
        complete = fetch(sale, sigs, info["program"])
        s = summarise(sale)
        s["complete"] = complete
        summary.append(s)
        log(f"{sale}: summary {s}")
        if not complete and stop_reason():
            break
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=str))
    why = stop_reason()
    log(f"rebuild {'stopped: ' + why if why else 'finished'}; calls {calls['n']}, 429s {calls['429']}, "
        f"{(time.time() - T0) / 60:.0f} min")
    if not why and len(summary) == len(SALES) and all(s.get("complete") for s in summary):
        (OUT / "DONE.txt").write_text(datetime.now(timezone.utc).isoformat())


if __name__ == "__main__":
    main()
