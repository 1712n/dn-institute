"""Fast cross-check of the MetaDAO rebuild (written 2026-10-28).

Every transaction that touches a sale's vault records the vault's absolute
balance (meta.postTokenBalances), so the public running total at any moment is
the balance after the last vault transaction before it. One fetch per moment
replaces summing every commitment. Read-only, public Solana RPC, no key. Its helpers
are used, offline, by metadao_prior_sales.py; main() itself needs the network and
data/ranked.csv as it stood on Oct 28 (a copy is in data/provisional_2026-10-28/).

Per sale (vault from data/chain/solana/<sale>_launch.json; discovered with the
rebuild's own method if missing):
  - every signature on the vault (cheap: 1,000 per call), cached;
  - the balance at about 80 points spread evenly over those signatures, so the
    samples are densest where the money arrived, plus the last one;
  - the balance at each top-500 book's first fill on the event (end and peak).
The sampled peak is checked against the Polymarket threshold resolutions.
Outputs in data/chain/solana: <sale>_vault_allsigs.json, <sale>_balance_cache.json,
<sale>_balance_samples.csv, sampler_books.csv, sampler_summary.json.
Log: data/vault_sampler.log. Cap: 4,000 RPC calls per run.
"""
import bisect
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import metadao_rebuild as R  # noqa: E402  (shared RPC pacing, discovery, thresholds)

R.LOG = R.DATA / "vault_sampler.log"
CAP = 4000
POINTS = 80


def all_sigs(sale, vault):
    p = R.OUT / f"{sale}_vault_allsigs.json"
    if p.exists():
        return json.loads(p.read_text())
    before, sigs = None, []
    while True:
        # the public endpoint occasionally answers with a JSON-RPC error instead of a
        # result (Solomon, 2026-10-28 19:03); retry the same page before giving up
        for attempt in range(5):
            j = R.rpc("getSignaturesForAddress", [vault, {"limit": 1000, **({"before": before} if before else {})}])
            if "result" in j:
                break
            R.log(f"{sale}: signature page error, retry {attempt + 1}: {str(j.get('error'))[:200]}")
            R.time.sleep(5 * (attempt + 1))
        else:
            raise RuntimeError(f"{sale}: signature listing failed 5 times")
        res = j["result"]
        if not res:
            break
        sigs += [{"sig": s["signature"], "t": s.get("blockTime"), "err": bool(s.get("err"))} for s in res]
        before = res[-1]["signature"]
    sigs = sorted([s for s in sigs if s["t"]], key=lambda s: s["t"])
    p.write_text(json.dumps(sigs))
    R.log(f"{sale}: {len(sigs)} vault signatures in total")
    return sigs


class Balances:
    def __init__(self, sale, vault):
        self.p = R.OUT / f"{sale}_balance_cache.json"
        self.c = json.loads(self.p.read_text()) if self.p.exists() else {}
        self.vault = vault

    def after(self, sig):
        """Vault balance after this transaction, or None if unreadable."""
        if sig not in self.c:
            if R.calls["n"] >= CAP:
                raise RuntimeError(f"sampler call cap {CAP}")
            tx = R.get_tx(sig)
            bal = None
            if tx:
                keys = R.account_keys(tx)
                bal = next((float(b["uiTokenAmount"]["uiAmountString"]) for b in tx["meta"].get("postTokenBalances") or []
                            if keys[b["accountIndex"]] == self.vault), None)
            self.c[sig] = [tx.get("blockTime") if tx else None, bal]
        return self.c[sig][1]

    def save(self):
        self.p.write_text(json.dumps(self.c))


def balance_at(bal, ok, times, t):
    """Balance after the last readable vault transaction at or before t (0 before the vault existed)."""
    i = bisect.bisect_right(times, t) - 1
    for j in range(i, max(i - 4, -1), -1):
        b = bal.after(ok[j]["sig"])
        if b is not None:
            return b, ok[j]["t"]
    return (0.0, None) if i < 0 else (None, None)


def main():
    R.log("sampler start")
    books_out, summary = [], []
    ranked = {m: pd.read_csv(R.DATA / f, dtype={"event_id": str}) for m, f in (("end", "ranked.csv"), ("peak", "ranked_peak.csv"))}
    for sale, (eid, ver, a, b) in R.SALES.items():
        info = R.discover(sale)
        vault = info.get("launch")
        if not vault:
            R.log(f"{sale}: no vault found; skipped")
            continue
        sigs = all_sigs(sale, vault)
        ok = [s for s in sigs if not s["err"]]
        times = [s["t"] for s in ok]
        bal = Balances(sale, vault)
        try:
            rows = []
            for s in ok[::max(1, len(ok) // POINTS)] + ok[-1:]:
                rows.append({"utc": pd.to_datetime(s["t"], unit="s", utc=True), "sig": s["sig"], "balance": bal.after(s["sig"])})
            samp = pd.DataFrame(rows).drop_duplicates("sig").sort_values("utc")
            samp.to_csv(R.OUT / f"{sale}_balance_samples.csv", index=False)
            for mode, r in ranked.items():
                for k in r[(r["event_id"] == eid) & (r["rank"] <= 500)].itertuples():
                    v, at = balance_at(bal, ok, times, k.first_ts)
                    books_out.append({"sale": sale, "event_id": eid, "mode": mode, "rank": k.rank, "event_rank": k.event_rank,
                                      "proxy_wallet": k.proxy_wallet, "first_fill_utc": pd.to_datetime(k.first_ts, unit="s", utc=True),
                                      "vault_balance_at_first_fill": v,
                                      "balance_as_of_utc": pd.to_datetime(at, unit="s", utc=True) if at else None,
                                      "best_hypothesis": k.best_hypothesis, "implied_p_best": k.implied_p_best,
                                      "cost_usd": k.cost_usd, "won_best": k.won_best})
        finally:
            bal.save()
        lo, hi = R.thresholds(eid)
        good = samp.dropna(subset=["balance"])
        pk = good.loc[good["balance"].idxmax()]
        s = {"sale": sale, "vault": vault, "vault_sigs": len(sigs), "ok_sigs": len(ok), "samples": len(samp),
             "unreadable_samples": int(samp["balance"].isna().sum()),
             "sampled_peak": round(float(pk["balance"]), 2), "peak_utc": str(pk["utc"]),
             "first_vault_tx_utc": str(pd.to_datetime(ok[0]["t"], unit="s", utc=True)),
             "market_bracket": [lo, hi],
             "peak_within_bracket": bool((lo is None or pk["balance"] > lo) and (hi is None or pk["balance"] <= hi))}
        summary.append(s)
        R.log(f"{sale}: {s}; calls so far {R.calls['n']}, 429s {R.calls['429']}")
        # write after every sale, so a later failure keeps what is done
        pd.DataFrame(books_out).to_csv(R.OUT / "sampler_books.csv", index=False)
        (R.OUT / "sampler_summary.json").write_text(json.dumps(summary, indent=1, default=str))
    R.log(f"sampler done; calls {R.calls['n']}, 429s {R.calls['429']}")


if __name__ == "__main__":
    main()
