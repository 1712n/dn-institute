"""Did MetaDAO sales before Solomon also surge at the close? (written 2026-10-28)

The token-sale specialist bought Solomon "over $40-80M" 32 hours before a closing
surge that the public running total did not show. If earlier MetaDAO sales ended
the same way, a specialist could have learned the pattern from public data. That
is the falsifier for the lead. Public Solana RPC only, read-only:
  1. list launchpad v0.5 and v0.6 program signatures before the cutoff (the
     specialist's first Solomon buy, 2025-11-17 10:37:45 UTC);
  2. sample one transaction per 12-hour window with activity; stablecoin
     accounts that receive money in two or more samples are sale vaults;
  3. per vault, read the absolute balance at ~60 evenly spaced vault transactions
     plus exactly at peak minus 3, 24 and 32 hours (vault_balance_sampler's
     method), and report how much of the peak arrived late.
Outputs: data/chain/solana/prior_program_sigs_<ver>.json, prior_vaults.json,
phase2/metadao_prior_sales_2026-10-28.csv. Log: data/metadao_prior_sales.log.
Cap: 3,000 RPC calls.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "pipeline"))
import config  # noqa: E402,F401  (tables are written with LF line endings)
import vault_balance_sampler as S  # noqa: E402

R = S.R
R.LOG = R.DATA / "metadao_prior_sales.log"
S.CAP = 3000
CUTOFF = pd.Timestamp("2025-11-17 10:37:45", tz="UTC").timestamp()
PROGRAMS = {"v0.5": "mooNhciQJi1LqHDmse2JPic2NqG2PXCanbE3ZYzP3qA", "v0.6": R.PROGRAMS["v0.6"]}
SOLOMON_VAULT = "B7w3V9K9EzaTT5CW6zq1jS61VNnZTPbrjgqJQAdPpeFf"
WINDOW_S, MAX_SAMPLES, MAX_PAGES = 12 * 3600, 300, 400


def result(method, params):
    for attempt in range(5):
        j = R.rpc(method, params)
        if "result" in j:
            return j["result"]
        R.log(f"{method} error, retry {attempt + 1}: {str(j.get('error'))[:200]}")
        R.time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"{method} failed 5 times")


def program_sigs(ver, program):
    p = R.OUT / f"prior_program_sigs_{ver}.json"
    if p.exists():
        return json.loads(p.read_text())
    before, keep, pages = None, [], 0
    while pages < MAX_PAGES:
        res = result("getSignaturesForAddress", [program, {"limit": 1000, **({"before": before} if before else {})}])
        pages += 1
        if not res:
            break
        keep += [{"sig": s["signature"], "t": s["blockTime"]} for s in res
                 if s.get("blockTime") and s["blockTime"] < CUTOFF and not s.get("err")]
        before = res[-1]["signature"]
    keep.sort(key=lambda s: s["t"])
    p.write_text(json.dumps(keep))
    span = f"{pd.to_datetime(keep[0]['t'], unit='s')} to {pd.to_datetime(keep[-1]['t'], unit='s')}" if keep else "none"
    R.log(f"{ver}: {pages} pages{' (page cap hit)' if pages >= MAX_PAGES else ''}; {len(keep)} ok signatures before cutoff, {span}")
    return keep


def discover(ver, program, sigs):
    windows = {}
    for s in sigs:
        windows.setdefault(s["t"] // WINDOW_S, s["sig"])  # first transaction in each window
    picks = list(windows.values())
    picks = picks[::max(1, len(picks) // MAX_SAMPLES)]
    seen, first, last, owner = Counter(), {}, {}, {}
    for sig in picks:
        tx = R.get_tx(sig)
        if not tx:
            continue
        row = R.compact(sig, tx, program)
        for acct, own, mint, d in row["d"]:
            if d > 0:
                seen[acct] += 1
                first.setdefault(acct, row["t"])
                last[acct] = row["t"]
                owner[acct] = own
    R.log(f"{ver}: {len(picks)} sampled transactions from {len(windows)} active 12-hour windows; "
          f"{sum(1 for c in seen.values() if c >= 2)} accounts received money in 2+ samples")
    return [{"version": ver, "vault": a, "owner": owner[a], "samples": c,
             "first_seen": str(pd.to_datetime(first[a], unit="s", utc=True)),
             "last_seen": str(pd.to_datetime(last[a], unit="s", utc=True))}
            for a, c in seen.most_common() if c >= 2]


def curve(v):
    name = f"prior_{v['vault'][:8]}"
    sigs = S.all_sigs(name, v["vault"])
    ok = [s for s in sigs if not s["err"]]
    times = [s["t"] for s in ok]
    bal = S.Balances(name, v["vault"])
    try:
        pts = []
        for s in ok[::max(1, len(ok) // 60)] + ok[-1:]:
            b = bal.after(s["sig"])
            if b is not None:
                pts.append((s["t"], b))
        if not pts:
            return {**v, "note": "no readable balances"}
        t_pk, pk = max(pts, key=lambda x: x[1])
        at = {h: S.balance_at(bal, ok, times, t_pk - h * 3600)[0] for h in (3, 24, 32)}
    finally:
        bal.save()
    pd.DataFrame(pts, columns=["t", "balance"]).assign(utc=lambda d: pd.to_datetime(d["t"], unit="s", utc=True)) \
        .to_csv(R.OUT / f"{name}_balance_samples.csv", index=False)
    share = {h: (None if at[h] is None or pk <= 0 else round(1 - at[h] / pk, 3)) for h in at}
    return {**v, "vault_sigs": len(sigs), "first_vault_tx": str(pd.to_datetime(ok[0]["t"], unit="s", utc=True)),
            "sampled_peak": round(pk, 2), "peak_utc": str(pd.to_datetime(t_pk, unit="s", utc=True)),
            "closed_before_cutoff": bool(t_pk < CUTOFF),
            "bal_32h_before_peak": at[32], "bal_24h_before_peak": at[24], "bal_3h_before_peak": at[3],
            "share_last_3h": share[3], "share_last_24h": share[24], "share_last_32h": share[32]}


def main():
    R.log(f"prior-sales check start; cutoff {pd.to_datetime(CUTOFF, unit='s', utc=True)}; cap {S.CAP} calls")
    p = R.OUT / "prior_vaults.json"
    if p.exists():
        vaults = json.loads(p.read_text())
    else:
        vaults = []
        for ver, prog in PROGRAMS.items():
            vaults += discover(ver, prog, program_sigs(ver, prog))
        vaults = [v for v in vaults if v["vault"] != SOLOMON_VAULT]
        p.write_text(json.dumps(vaults, indent=1))
    rows = []
    for v in vaults:
        r = curve(v)
        rows.append(r)
        R.log(f"{v['version']} {v['vault'][:8]}: peak {r.get('sampled_peak')} at {r.get('peak_utc')}; "
              f"last 3h {r.get('share_last_3h')}, last 24h {r.get('share_last_24h')}; calls {R.calls['n']}")
        pd.DataFrame(rows).to_csv(HERE / "metadao_prior_sales_2026-10-28.csv", index=False)
    R.log(f"prior-sales check done; {len(rows)} vaults; calls {R.calls['n']}, 429s {R.calls['429']}")


if __name__ == "__main__":
    main()
