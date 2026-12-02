"""Follow the money for a wallet: where its deposits came from and where its
withdrawals went, one hop at a time, from explorer token-transfer listings.

Why this is possible: every Polymarket account is a proxy contract on Polygon;
its USDC.e inflows and outflows are ordinary ERC-20 transfers. The Data API's
/v2/activity feed already lists DEPOSIT and WITHDRAWAL rows with transaction
hashes (see collect_wallet.py). Joining those hashes to the proxy's ERC-20
transfer list gives the counterparty of every deposit and withdrawal. Repeating
the lookup on each counterparty gives the next hop.

Cache layout (data/chain/):
  tokentx_<address>_<chainid>_<n>.json   explorer "tokentx" responses
                                         (Etherscan v2 shape: data.result[] or result[])
  labels.csv                             address, chain, label, source, verified_on
Only addresses in the cache are traced; nothing is fetched here. Refreshing the
cache needs ETHERSCAN_API_KEY in the environment (never written to disk).

Address poisoning: only transfers of the real collateral contracts count.
Fake tokens with lookalike symbols are dropped by contract address, not symbol.
"""
import glob
import json
import sys

import pandas as pd

import config as C

COLLATERAL = {
    137: {"0x2791bca1f2de4661ed88a30c99a7a9449aa84174": "USDC.e",
          "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359": "USDC"},
    1: {"0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": "USDC"},
}


def load_transfers(address, chainid):
    rows = []
    for f in glob.glob(str(C.CHAIN / f"tokentx_{address.lower()}_{chainid}_*.json")):
        with open(f, encoding="utf-8") as fh:
            j = json.load(fh)
        res = j.get("result") if "result" in j else j.get("data", {}).get("result")
        rows.extend(res or [])
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df["contract"] = df["contractAddress"].str.lower()
    df = df[df["contract"].isin(COLLATERAL[chainid])].copy()
    df["usd"] = df["value"].astype(float) / 10 ** df["tokenDecimal"].astype(int)
    df["ts"] = df["timeStamp"].astype(int)
    df["from"] = df["from"].str.lower()
    df["to"] = df["to"].str.lower()
    df["hash"] = df["hash"].str.lower()
    return df.drop_duplicates(subset=["hash", "from", "to", "value"])


def load_labels():
    p = C.CHAIN / "labels.csv"
    if not p.exists():
        return {}
    df = pd.read_csv(p, dtype=str)
    return {(r["address"].lower(), int(r["chain"])): r["label"] for _, r in df.iterrows()}


def hop(address, chainid, min_usd=1000.0, labels=None):
    """Counterparties of real collateral transfers for one address."""
    labels = labels or {}
    t = load_transfers(address, chainid)
    if t.empty:
        return pd.DataFrame()
    a = address.lower()
    t["direction"] = t.apply(lambda r: "in" if r["to"] == a else "out", axis=1)
    t["counterparty"] = t.apply(lambda r: r["from"] if r["direction"] == "in" else r["to"], axis=1)
    t = t[t["usd"] >= min_usd]
    g = t.groupby(["direction", "counterparty"], as_index=False).agg(
        n=("hash", "count"), usd=("usd", "sum"), first_ts=("ts", "min"), last_ts=("ts", "max"))
    g["label"] = g["counterparty"].map(lambda c: labels.get((c, chainid), ""))
    g["address"] = a
    g["chain"] = chainid
    return g.sort_values(["direction", "usd"], ascending=[True, False])


def wallet_trace(label, min_usd=1000.0, depth=2):
    """Start from a calibration/flagged wallet's activity feed, resolve each
    DEPOSIT and WITHDRAWAL hash to a counterparty, then expand the largest
    counterparties up to `depth` hops on Polygon."""
    labels = load_labels()
    act = pd.read_parquet(C.WALLETS / f"{label}_activity.parquet")
    addr = act["proxy_wallet"].iloc[0].lower()
    dw = act[act["type"].isin(["DEPOSIT", "WITHDRAWAL"]) & (act["usdc_size"].astype(float) >= min_usd)].copy()
    tx = load_transfers(addr, 137)
    rows = []
    for _, r in dw.iterrows():
        h = r["transaction_hash"].lower()
        m = tx[tx["hash"] == h]
        if m.empty:
            rows.append({"type": r["type"], "ts": int(r["timestamp"]), "usd": float(r["usdc_size"]),
                         "hash": h, "counterparty": None, "label": "no cached transfer for this hash"})
            continue
        for _, t in m.iterrows():
            cp = t["from"] if t["to"] == addr else t["to"]
            rows.append({"type": r["type"], "ts": int(r["timestamp"]), "usd": float(t["usd"]), "hash": h,
                         "counterparty": cp, "label": labels.get((cp, 137), "")})
    first = pd.DataFrame(rows).sort_values("ts")
    out = {"hop1": first}
    frontier = [c for c in first["counterparty"].dropna().unique()]
    seen = {addr}
    for d in range(2, depth + 1):
        nxt = []
        for c in frontier:
            if c in seen:
                continue
            seen.add(c)
            h = hop(c, 137, min_usd, labels)
            if len(h):
                out[f"hop{d}_{c[:10]}"] = h
                nxt.extend(h["counterparty"].tolist())
        frontier = nxt
    return out


if __name__ == "__main__":
    label = sys.argv[1]
    res = wallet_trace(label)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_colwidth", 46)
    for k, v in res.items():
        print(f"\n== {k} ==")
        print(v.to_string(index=False))
