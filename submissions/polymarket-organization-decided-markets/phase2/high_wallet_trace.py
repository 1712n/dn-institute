"""First funder and cash-out destination for the seven High wallets of the final run
(2026-11-04), and the pass mark set in advance for making tracing a scored stage.
Public data only; nothing needs a key.

Wallets: tier == High in data/v4/traders_ranked.csv (seven). Two comparison wallets, not
High: 0x5188fa0e... (liquidity provider; a reading of 0x06ecb7e7...'s history suggested the two
probably share an operator; this script tests that from both wallets' own
records) and 0xda1658af... (the other side of High #5's matched trades; added
2026-11-04 after the first run, to test whether the pair share a funder). Known cases are reused, not redone (no new network calls for them):
  #1 0xee50a31c... (charged Google wallet): deposits/withdrawals resolved from the cached
     Polygon USDC.e transfer lists in data/chain/tokentx_0xee50..._137_*.json (the
     money_trace.py step 2 method); Relay only if a response is already cached.
  #6 0x1d9af60c... (Axiom): Relay responses cached by axiom_trace.py.

Method (same as money_trace.py / axiom_trace.py):
  1. Each wallet's /v2/activity feed: the local wallets folder (config.WALLETS) where a
     history exists; otherwise pulled with pipeline/collect_wallet.pull and cached in
     phase2/high_wallet_trace_activity/.
  2. Every DEPOSIT and WITHDRAWAL hash looked up in Relay's public request records
     (api.relay.link/requests/v2?hash=), cached in data/chain/relay/ (money_trace.relay_get:
     5 tries on HTTP 429 with 5/15/45/90 s waits, 1.5 s pause after each live call).
     Counterparty = the origin-chain sender for a deposit, the destination recipient for a
     withdrawal. Hashes Relay does not know stay unresolved; they were not looked up on
     a block explorer.
  3. Each counterparty's other Relay requests (?user=<address>&limit=50; first 50 only).

Rules, fixed before the run (2026-11-03):
  Hub: a counterparty is a hub, not a link, when (a) data/chain/labels.csv labels it an
       exchange, bridge, solver or pass-through service, or (b) its returned Relay
       requests involve 10 or more distinct other addresses (as sender or recipient,
       excluding itself).
  Link A: one non-hub counterparty shared by two or more of the High wallets, or by a
       High wallet and a comparison wallet.
  Link B: a counterparty, or a party in one of its other Relay requests, is a charged-
       wallet address (from the SDNY complaint and the wallet's own transfers), another High wallet,
       or any wallet in data/v4/traders_ranked.csv.
  Link C: a counterparty also appears as a counterparty in the earlier traces
       (phase2/money_trace_2026-10-28.csv, phase2/axiom_trace_2026-10-29.csv).
  Labels: any match against data/chain/labels.csv is reported.
  Pass mark (set before the run): the labelled address book
       (data/chain/labels.csv) must cover at least 90% of the flagged wallets'
       counterparties by dollar; otherwise tracing stays a manual tool.

Writes phase2/high_wallet_trace_2026-11-04.csv (one row per deposit or withdrawal),
phase2/high_wallet_links_2026-11-04.csv (counterparties' other Relay requests) and
phase2/high_wallet_counterparties_2026-11-04.csv (one row per counterparty).
"""
import json
import sys
import traceback
from pathlib import Path

import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(HERE))
import config as C  # noqa: E402
from collect_wallet import pull  # noqa: E402
import money_trace as MT  # noqa: E402

TAG = "2026-11-04"
ACT_DIR = HERE / "high_wallet_trace_activity"
CHAIN = ROOT / "data" / "chain"
USDCE = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"
CHAINS = {1: "Ethereum", 10: "Optimism", 56: "BNB Chain", 137: "Polygon", 8453: "Base",
          42161: "Arbitrum", 792703809: "Solana"}
CHARGED = "0xee50a31c3f5a7c77824b12a941a54388a2827ed6"
AXIOM = "0x1d9af60c679cd0b577c3c4ccb4b1a4be4174426d"
COMPARISON = "0x5188fa0e8a77e87bc6a58e6781fdfc4e165cc804"
PAIR = "0xda1658af46c265cdeafcb7d49e54cf34a2c943c5"
# from the SDNY complaint and the wallet's own transfers (see phase2/google_loop.py)
CHARGED_ADDRS = {
    CHARGED: "charged Google wallet (proxy)",
    "0x3d8375ac04ff4d0ab74e229e3796912652fb0aea": "charged Google wallet (intermediary Wallet-0x3D8)",
    "0xaf6ccd55faa9f977f13fbfab6f9ec81dc2028062": "charged Google wallet (funder Wallet-0xAf6)",
    "0x28b3a8fb53b741a8fd78c0fb9a6b2393d896a43d": "charged Google wallet funder's downstream (case study, unlabelled)",
    "0x6a000f20005980200259b80c5102003040001068": "charged Google wallet funder's downstream (case study, unlabelled)",
}
HUB_WORDS = ("exchange", "binance", "htx", "changenow", "fixedfloat", "bridge", "solver", "relay",
             "pass-through", "depository", "lifi", "li.fi", "synapse", "cow protocol", "aave", "polymarket")
HUB_DISTINCT = 10


def key(a):
    a = "" if a is None or (isinstance(a, float) and pd.isna(a)) else str(a)
    return a.lower() if a.startswith("0x") else a


def relay(query, cache_key, offline=False):
    """money_trace.relay_get, but offline-only for reused wallets, and errors recorded."""
    p = MT.RELAY / f"{cache_key}.json"
    if offline and not p.exists():
        return None, "not cached (reused wallet; no new lookup)"
    try:
        return MT.relay_get(query, cache_key), ""
    except Exception as e:  # recorded per row and counted, never hidden
        return None, f"{type(e).__name__}: {e}"


def activity(addr, session):
    for name in (f"top_{addr[2:12]}_activity.parquet", f"axc_{addr}_activity.parquet"):
        if (C.WALLETS / name).exists():
            return pd.read_parquet(C.WALLETS / name), f"local {name}"
    if addr == CHARGED:
        return pd.read_parquet(C.WALLETS / "google_charged_activity.parquet"), "local google_charged_activity.parquet"
    if addr == AXIOM:
        return pd.read_parquet(C.WALLETS / "axiom_known_activity.parquet"), "local axiom_known_activity.parquet"
    ACT_DIR.mkdir(exist_ok=True)
    p = ACT_DIR / f"{addr}_activity.parquet"
    if not p.exists():
        rows = pull(session, "/v2/activity", {"user": addr, "start": 1, "limit": 500,
                                              "exclude_deposits_withdrawals": "false"})
        pd.DataFrame(rows).to_parquet(p, index=False)
    return pd.read_parquet(p), f"pulled {p.name}"


def charged_tokentx():
    tx = {}
    for f in sorted(CHAIN.glob(f"tokentx_{CHARGED}_137_*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        res = j.get("result") if "result" in j else (j.get("data") or {}).get("result", [])
        for x in res or []:
            if x.get("contractAddress", USDCE).lower() != USDCE:
                continue
            tx.setdefault(x["hash"].lower(), []).append(x)
    return tx


def main():
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 60)
    pd.set_option("display.max_rows", 400)
    v4 = pd.read_csv(ROOT / "data" / "v4" / "traders_ranked.csv", dtype={"proxy_wallet": str})
    v4["w"] = v4["proxy_wallet"].str.lower()
    high = v4[v4["tier"] == "High"].sort_values("tier_rank")
    wallets = [(w, f"High #{int(k)}") for w, k in zip(high["w"], high["tier_rank"])]
    wallets.append((COMPARISON, "comparison (liquidity provider, not High)"))
    wallets.append((PAIR, "comparison (High #5's matched-pair counterparty, not High)"))
    role = dict(wallets)
    high_set = set(high["w"])

    labels = pd.read_csv(CHAIN / "labels.csv", dtype=str)
    label = {}
    for a, l in zip(labels["address"].str.lower(), labels["label"]):
        label.setdefault(a, l)
    known = {}
    for w, k, t in zip(v4["w"], v4["rank"], v4["tier"]):
        known[w] = f"v4 ranked wallet (rank {k}, {t})"
    for w, r in role.items():
        known[w] = r + (" (v4 rank " + str(int(v4.loc[v4['w'] == w, 'rank'].iloc[0])) + ")" if w in set(v4["w"]) else "")
    known.update(CHARGED_ADDRS)

    s = requests.Session()
    s.headers["User-Agent"] = "polymarket-insider-study"
    ctx = charged_tokentx()
    rows, sources = [], {}
    for w, r in wallets:
        a, src = activity(w, s)
        sources[w] = src
        reuse = w in (CHARGED, AXIOM, COMPARISON)
        dw = a[a["type"].isin(["DEPOSIT", "WITHDRAWAL"])].sort_values("timestamp")
        print(f"{r} {w}: {len(a)} activity rows ({src}); {len(dw)} deposits/withdrawals; "
              f"last row {pd.to_datetime(int(a['timestamp'].max()), unit='s', utc=True)}", flush=True)
        for _, x in dw.iterrows():
            h = x["transaction_hash"].lower()
            dep = x["type"] == "DEPOSIT"
            row = {"wallet": w, "role": r, "direction": x["type"],
                   "utc": pd.to_datetime(int(x["timestamp"]), unit="s", utc=True),
                   "amount_usd": round(float(x["usdc_size"]), 2), "tx_hash": h,
                   "resolution": "unresolved", "resolution_source": "", "chain_id": None, "chain": "",
                   "counterparty": "", "relay_id": None, "relay_status": None, "relay_created": None,
                   "in_symbol": None, "out_symbol": None, "in_hash": None, "out_hash": None, "error": ""}
            j, err = relay(f"hash={h}", h, offline=reuse)
            reqs = (j or {}).get("requests", [])
            if reqs:
                sm = MT.summarise(reqs[0])
                ch = sm["in_chain"] if dep else sm["out_chain"]
                row.update({"resolution": "relay", "resolution_source": f"api.relay.link ?hash= (cached data/chain/relay/{h}.json)",
                            "chain_id": ch, "chain": CHAINS.get(int(ch), str(int(ch))) if pd.notna(ch) else "",
                            "counterparty": sm["sender"] if dep else sm["recipient"],
                            "relay_id": sm["relay_id"], "relay_status": sm["relay_status"], "relay_created": sm["created"],
                            "in_symbol": sm["in_symbol"], "out_symbol": sm["out_symbol"],
                            "in_hash": sm["in_hash"], "out_hash": sm["out_hash"]})
            elif w == CHARGED and h in ctx:
                m = [t for t in ctx[h] if (t["to"].lower() == w if dep else t["from"].lower() == w)]
                if m:
                    t = m[0]
                    row.update({"resolution": "direct Polygon transfer",
                                "resolution_source": "cached Polygon USDC.e transfer list data/chain/tokentx_0xee50..._137_*.json",
                                "chain_id": 137, "chain": "Polygon",
                                "counterparty": t["from"] if dep else t["to"]})
                else:
                    row["error"] = "hash in transfer list but no USDC.e leg to/from the proxy"
            else:
                row["error"] = err or "no Relay request for this hash"
            rows.append(row)
    tr = pd.DataFrame(rows)
    tr["counterparty_key"] = tr["counterparty"].map(key)
    tr["counterparty_label"] = tr["counterparty_key"].map(lambda c: label.get(c, ""))
    tr["counterparty_known_as"] = tr["counterparty_key"].map(lambda c: known.get(c, ""))
    tr.to_csv(HERE / f"high_wallet_trace_{TAG}.csv", index=False)

    print("\n== Coverage (rows, USD) by wallet, direction, resolution")
    print(tr.groupby(["role", "direction", "resolution"])["amount_usd"].agg(["count", "sum"]).round(0).to_string())
    errs = tr[tr["error"].str.startswith(("HTTP", "URL", "Runtime", "Timeout", "Connection", "JSON"))]
    print(f"\nlookup errors (not 'no request'): {len(errs)}")
    if len(errs):
        print(errs["error"].value_counts().to_string())

    # counterparties' other Relay requests
    res = tr[tr["counterparty_key"] != ""]
    parties = sorted(set(res["counterparty"]) - set(role))
    links, perr = [], {}
    for p in parties:
        reuse_only = set(res.loc[res["counterparty"] == p, "wallet"]) <= {CHARGED, AXIOM}
        j, err = relay(f"user={p}&limit=50", f"user_{p}", offline=reuse_only)
        if j is None:
            perr[p] = err
            continue
        for q in j.get("requests", []):
            sm = MT.summarise(q)
            links.append({"party": p, "party_key": key(p), **sm,
                          "sender_known_as": known.get(key(sm["sender"]), ""),
                          "recipient_known_as": known.get(key(sm["recipient"]), ""),
                          "sender_label": label.get(key(sm["sender"]), ""),
                          "recipient_label": label.get(key(sm["recipient"]), "")})
    lk = pd.DataFrame(links)
    own = set(tr["tx_hash"]) | set(tr["in_hash"].dropna().str.lower()) | set(tr["out_hash"].dropna().str.lower())
    if len(lk):
        lk["is_own_flow"] = lk["in_hash"].fillna("").str.lower().isin(own) | lk["out_hash"].fillna("").str.lower().isin(own)
    lk.to_csv(HERE / f"high_wallet_links_{TAG}.csv", index=False)
    print(f"\ncounterparties: {len(parties)}; ?user= lookups failed or skipped: {len(perr)}")
    for p, e in perr.items():
        print(f"   {p}: {e}")

    # earlier traces' counterparties
    prior = {}
    for f, wc, cc in (("money_trace_2026-10-28.csv", "wallet", None), ("axiom_trace_2026-10-29.csv", "wallet", "counterparty")):
        d = pd.read_csv(HERE / f, dtype=str)
        cp = d[cc] if cc else d["sender"].where(d["type"] == "DEPOSIT", d["recipient"])
        for c, wl in zip(cp.fillna(""), d[wc]):
            if c:
                prior.setdefault(key(c), set()).add(f"{f.split('_20')[0]}:{wl}")

    # one row per counterparty
    cps = []
    for c, g in res.groupby("counterparty_key"):
        others = set()
        if len(lk):
            q = lk[lk["party_key"] == c]
            for a in list(q["sender"]) + list(q["recipient"]):
                if key(a) and key(a) != c:
                    others.add(key(a))
        lab = label.get(c, "")
        hub = (lab and any(wd in lab.lower() for wd in HUB_WORDS)) or len(others) >= HUB_DISTINCT
        # Link B hits in the counterparty's own requests (excluding its flows with our wallets)
        hits = []
        if len(lk):
            q = lk[(lk["party_key"] == c) & ~lk["is_own_flow"]]
            for _, z in q.iterrows():
                for side in ("sender", "recipient"):
                    kk = key(z[side])
                    if kk != c and known.get(kk):
                        hits.append(f"{side} {kk[:10]} = {known[kk]} ({z['created'][:10] if isinstance(z['created'], str) else ''})")
        cps.append({"counterparty": c, "wallets": ";".join(sorted(set(g["role"]))),
                    "n_wallets_high": len(set(g["wallet"]) & high_set),
                    "n_wallets_incl_comparison": g["wallet"].nunique(),
                    "directions": ";".join(sorted(set(g["direction"]))), "chains": ";".join(sorted(set(g["chain"].astype(str)))),
                    "rows": len(g), "usd": round(g["amount_usd"].sum(), 2),
                    "first": g["utc"].min(), "last": g["utc"].max(),
                    "label": lab, "known_as": known.get(c, ""),
                    "relay_requests_returned": int((lk["party_key"] == c).sum()) if len(lk) else 0,
                    "distinct_other_addresses_in_relay": len(others), "hub": bool(hub),
                    "link_b_hits": " | ".join(sorted(set(hits))), "in_earlier_traces": ";".join(sorted(prior.get(c, set())))})
    cpd = pd.DataFrame(cps).sort_values(["n_wallets_incl_comparison", "usd"], ascending=False)
    cpd.to_csv(HERE / f"high_wallet_counterparties_{TAG}.csv", index=False)

    print("\n== Counterparties per wallet (resolved rows)")
    print(res.groupby(["role", "direction", "chain", "counterparty_key"])["amount_usd"].agg(["count", "sum"]).round(0).to_string())

    print("\n== Link A: counterparties shared by 2+ wallets (High, or High with a comparison wallet)")
    sh = cpd[cpd["n_wallets_incl_comparison"] >= 2]
    print(sh[["counterparty", "wallets", "rows", "usd", "hub", "distinct_other_addresses_in_relay", "label"]].to_string(index=False) if len(sh) else "none")
    if len(sh):
        print(res[res["counterparty_key"].isin(sh["counterparty"])].groupby(["counterparty_key", "role", "direction"])["amount_usd"]
              .agg(["count", "sum", "min"]).round(0).to_string())
    print("\n== Link B: counterparty is, or transacts in Relay with, a charged / High / v4-ranked wallet")
    lb = cpd[(cpd["known_as"] != "") | (cpd["link_b_hits"] != "")]
    print(lb[["counterparty", "wallets", "known_as", "hub", "link_b_hits"]].to_string(index=False) if len(lb) else "none")
    print("\n== Link C: counterparty also in the earlier traces")
    lc = cpd[cpd["in_earlier_traces"] != ""]
    print(lc[["counterparty", "wallets", "in_earlier_traces", "hub"]].to_string(index=False) if len(lc) else "none")
    print("\n== Labelled counterparties")
    ll = cpd[cpd["label"] != ""]
    print(ll[["counterparty", "wallets", "usd", "label"]].to_string(index=False) if len(ll) else "none")

    print("\n== Pass mark: labelled share of counterparties by dollar, High wallets only")
    h7 = tr[tr["wallet"].isin(high_set)]
    tot = h7["amount_usd"].sum()
    resd = h7[h7["resolution"] != "unresolved"]["amount_usd"].sum()
    lab_usd = h7[h7["counterparty_label"] != ""]["amount_usd"].sum()
    print(f"all deposit+withdrawal USD {tot:,.2f}; resolved {resd:,.2f} ({resd / tot:.1%}); "
          f"counterparty labelled {lab_usd:,.2f} ({lab_usd / tot:.1%} of all; "
          f"{(lab_usd / resd if resd else 0):.1%} of resolved)")
    print(h7.groupby("role").apply(lambda g: pd.Series({
        "usd": g["amount_usd"].sum(), "resolved_usd": g.loc[g["resolution"] != "unresolved", "amount_usd"].sum(),
        "labelled_usd": g.loc[g["counterparty_label"] != "", "amount_usd"].sum(),
        "rows": len(g), "resolved_rows": int((g["resolution"] != "unresolved").sum())}), include_groups=False).round(0).to_string())
    print("\nactivity sources:")
    for w, src in sources.items():
        print(f"   {role[w]} {w}: {src}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
