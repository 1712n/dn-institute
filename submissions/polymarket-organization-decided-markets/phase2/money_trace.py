"""Money trace for two flagged wallets (2026-10-28), using public data only.

Targets:
  lead_google_small  0x59d59ae47618f3b340482d175dfc8cf13b2ba273  (Google-only small wallet)
  top_aeb0462736     0xaeb0462736bf3bcd10fc9cc8f30b7ca4221672fc  (Gemini 3.0 watch wallet)
Known addresses of the charged Google wallet (from the SDNY complaint and its own transfers):
  proxy 0xee50a31c..., funder/intermediary 0x3d8375ac... (same address on Ethereum).

Steps:
  1. Each DEPOSIT and WITHDRAWAL hash from the Data API activity feed is looked
     up in Relay's public request records (api.relay.link/requests/v2?hash=).
     Relay is the cross-chain bridge Polymarket's deposit flow uses; a request
     gives the origin chain, the sender on that chain, and the recipient.
  2. Hashes with no Relay request are resolved from the proxy's saved Polygon
     USDC.e transfer list (data/chain/tokentx_<proxy>_137_1.json).
  3. Every distinct origin sender and withdrawal recipient is looked up in Relay
     (?user=) to list its other requests, and their recipients are checked
     against the charged wallet's addresses, the two targets, and every wallet
     in data/ranked.csv and data/ranked_peak.csv.

Raw responses are cached in data/chain/relay/; nothing needs a key. Output:
phase2/money_trace_2026-10-28.csv (one row per deposit or withdrawal) and
phase2/money_trace_links_2026-10-28.csv (other requests by the same senders).
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

CH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CH / "pipeline"))
import config  # noqa: E402  (wallet folder: data/wallets, or PM_WALLETS / pipeline/local_paths.json)

DATA = config.DATA  # the inputs this trace was built on (README: PM_DATA)
RELAY = config.CANON / "chain" / "relay"
WALLETS = config.WALLETS
TARGETS = {"lead_google_small": "0x59d59ae47618f3b340482d175dfc8cf13b2ba273",
           "top_aeb0462736": "0xaeb0462736bf3bcd10fc9cc8f30b7ca4221672fc"}
CHARGED = {"0xee50a31c3f5a7c77824b12a941a54388a2827ed6": "charged Google wallet (proxy)",
           "0x3d8375ac04ff4d0ab74e229e3796912652fb0aea": "charged Google wallet (funder/intermediary)"}


def relay_get(query, key):
    p = RELAY / f"{key}.json"
    if not p.exists():
        url = f"https://api.relay.link/requests/v2?{query}"
        for wait in (0, 5, 15, 45, 90):
            time.sleep(wait)
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research"}), timeout=30) as r:
                    p.write_bytes(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    raise
        else:
            raise RuntimeError(f"Relay API still rate-limited after retries: {query}")
        time.sleep(1.5)
    return json.loads(p.read_text(encoding="utf-8"))


def summarise(req):
    d = req.get("data", {})
    m = d.get("metadata", {}) or {}
    cin = (m.get("currencyIn") or {})
    cout = (m.get("currencyOut") or {})
    ins, outs = d.get("inTxs") or [], d.get("outTxs") or []
    return {"relay_id": req.get("id"), "relay_status": req.get("status"), "created": req.get("createdAt"),
            "sender": m.get("sender") or req.get("user"), "recipient": m.get("recipient") or req.get("recipient"),
            "in_chain": ins[0].get("chainId") if ins else None, "in_hash": ins[0].get("hash") if ins else None,
            "in_symbol": (cin.get("currency") or {}).get("symbol"), "in_usd": cin.get("amountUsd"),
            "in_amount": cin.get("amountFormatted"),
            "out_chain": outs[0].get("chainId") if outs else None, "out_hash": outs[0].get("hash") if outs else None,
            "out_symbol": (cout.get("currency") or {}).get("symbol"), "out_usd": cout.get("amountUsd")}


def main():
    known = dict(CHARGED)
    known.update({v: f"target {k}" for k, v in TARGETS.items()})
    for f in ("ranked.csv", "ranked_peak.csv"):
        r = pd.read_csv(DATA / f, usecols=["proxy_wallet", "rank"], dtype={"proxy_wallet": str})
        best = r.groupby(r["proxy_wallet"].str.lower())["rank"].min()
        for w, k in best.items():
            known.setdefault(w, f"ranked wallet (best {f.split('.')[0]} rank {k})")
    rows = []
    for label, addr in TARGETS.items():
        act = pd.read_parquet(WALLETS / f"{label}_activity.parquet")
        dw = act[act["type"].isin(["DEPOSIT", "WITHDRAWAL"])].sort_values("timestamp")
        tok = config.CANON / "chain" / f"tokentx_{addr}_137_1.json"
        tx = pd.DataFrame()
        if tok.exists():
            j = json.loads(tok.read_text(encoding="utf-8"))
            tx = pd.DataFrame((j.get("data") or j).get("result", []))
            if len(tx):
                tx["hash"] = tx["hash"].str.lower()
        for _, a in dw.iterrows():
            h = a["transaction_hash"].lower()
            reqs = relay_get(f"hash={h}", h).get("requests", [])
            row = {"wallet": label, "type": a["type"], "utc": pd.to_datetime(int(a["timestamp"]), unit="s", utc=True),
                   "usd": round(float(a["usdc_size"]), 2), "hash": h}
            if reqs:
                row.update(summarise(reqs[0]))
                row["route"] = "relay"
            elif len(tx):
                m = tx[tx["hash"] == h]
                cp = None
                if len(m):
                    t = m.iloc[0]
                    cp = t["from"].lower() if t["to"].lower() == addr else t["to"].lower()
                row.update({"route": "direct Polygon transfer", "sender" if a["type"] == "DEPOSIT" else "recipient": cp})
            rows.append(row)
    tr = pd.DataFrame(rows)
    tr.to_csv(CH / "phase2" / "money_trace_2026-10-28.csv", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 46)
    for label in TARGETS:
        t = tr[tr["wallet"] == label]
        print(f"\n== {label}: {len(t)} rows; routes {t['route'].value_counts().to_dict()}", file=sys.stderr)
        g = t.groupby(["type", "route", "in_chain", "out_chain", "sender", "recipient"], dropna=False).agg(
            n=("hash", "size"), usd=("usd", "sum"), first=("utc", "min"), last=("utc", "max"))
        print(g.round(0).to_string(), file=sys.stderr)
    # other requests by the same origin senders and withdrawal recipients
    parties = set(tr.loc[tr["type"] == "DEPOSIT", "sender"].dropna()) | set(tr.loc[tr["type"] == "WITHDRAWAL", "recipient"].dropna())
    parties -= set(TARGETS.values())
    links = []
    for p in sorted(parties):
        reqs = relay_get(f"user={p}&limit=50", f"user_{p}").get("requests", [])
        for q in reqs:
            s = summarise(q)
            rec = (s["recipient"] or "").lower()
            links.append({"party": p, **s, "recipient_known_as": known.get(rec, "")})
    lk = pd.DataFrame(links)
    lk.to_csv(CH / "phase2" / "money_trace_links_2026-10-28.csv", index=False)
    if len(lk):
        print(f"\nother Relay requests by {lk['party'].nunique()} parties: {len(lk)}", file=sys.stderr)
        print(lk.groupby(["party", "recipient", "recipient_known_as", "in_chain", "out_chain"], dropna=False)
              .agg(n=("relay_id", "size"), usd=("in_usd", lambda s: pd.to_numeric(s, errors="coerce").sum()),
                   first=("created", "min"), last=("created", "max")).round(0).to_string(), file=sys.stderr)
        hit = lk[lk["recipient_known_as"] != ""]
        print(f"\nrecipients matching a known wallet: {len(hit)}", file=sys.stderr)


if __name__ == "__main__":
    main()
