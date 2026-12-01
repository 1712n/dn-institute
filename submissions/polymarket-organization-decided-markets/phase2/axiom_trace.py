"""Funding trace for the Axiom validation wallet and the early winners of its event
(2026-10-29). Public data only; nothing needs a key.

Event 225752, "Which crypto company will ZachXBT expose for insider trading?"; the
winner was Axiom. The validation wallet 0x1d9af60c... (press-alleged;
a held-out case) is one of a cluster the press counted at about a dozen wallets.

Cluster rule, fixed before any wallet beyond the validation wallet was pulled
(2026-10-29): books in data/ranked.csv for event 225752 whose best hypothesis is the
Axiom YES market, that won, whose first fill precedes the Axiom market's move
(t_jump in data/market_clock.csv, 2026-02-26 05:31:10 UTC), and that realised at
least $10,000.

Link rule, fixed at the same time: two cluster wallets are linked when a deposit
sender or a withdrawal recipient is the same address for both (Relay request records),
or when a counterparty's other Relay requests pay another cluster wallet or any wallet
in data/ranked.csv / ranked_peak.csv.

Steps: /v2/activity for each wallet (cached in the wallets folder, config.WALLETS, as
axc_<address>_activity.parquet); every DEPOSIT and WITHDRAWAL hash looked up in Relay
(?hash=), cached in data/chain/relay/; every counterparty's other Relay requests
(?user=). Writes phase2/axiom_trace_2026-10-29.csv (one row per deposit or withdrawal)
and phase2/axiom_links_2026-10-29.csv (counterparties and what else they paid).
"""
import sys
from pathlib import Path

import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pipeline"))
sys.path.insert(0, str(HERE))
import config as C  # noqa: E402
from collect_wallet import pull  # noqa: E402
import money_trace as MT  # noqa: E402

EVENT = "225752"
KNOWN = "0x1d9af60c679cd0b577c3c4ccb4b1a4be4174426d"
TAG = "2026-10-29"


def cluster():
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    ax = pop[(pop["event_id"] == EVENT) & pop["question"].str.contains("Axiom")].iloc[0]["condition_id"]
    mc = pd.read_csv(C.DATA / "market_clock.csv", dtype=str)
    jump = pd.Timestamp(mc.loc[mc["condition_id"] == ax, "t_jump_utc"].iloc[0], tz="UTC")
    r = pd.read_csv(C.DATA / "ranked.csv", dtype={"event_id": str})
    e = r[(r["event_id"] == EVENT) & (r["best_hypothesis"] == ax) & (r["won_best"] == True)  # noqa: E712
          & (r["first_ts"] < jump.timestamp()) & (r["realized_pnl_usd"] >= 10_000)]
    return e.sort_values("event_rank"), jump


def activity(addr, session):
    p = C.WALLETS / ("axiom_known_activity.parquet" if addr == KNOWN else f"axc_{addr}_activity.parquet")
    if not p.exists():
        rows = pull(session, "/v2/activity", {"user": addr, "start": 1, "limit": 500,
                                              "exclude_deposits_withdrawals": "false"})
        pd.DataFrame(rows).to_parquet(p, index=False)
    return pd.read_parquet(p)


def main():
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 46)
    pd.set_option("display.max_rows", 300)
    cl, jump = cluster()
    wallets = [w.lower() for w in cl["proxy_wallet"]]
    print(f"cluster: {len(wallets)} wallets (Axiom move began {jump})")
    s = requests.Session()
    s.headers["User-Agent"] = "polymarket-insider-study"

    known = {}
    for f in ("ranked.csv", "ranked_peak.csv"):
        r = pd.read_csv(C.DATA / f, usecols=["proxy_wallet", "rank"], dtype={"proxy_wallet": str})
        for w, k in r.groupby(r["proxy_wallet"].str.lower())["rank"].min().items():
            known.setdefault(w, f"ranked wallet (best {f.split('.')[0]} rank {k})")
    for w in wallets:
        known[w] = "cluster wallet"

    flows, profile = [], []
    for w in wallets:
        a = activity(w, s)
        a["when"] = pd.to_datetime(a["timestamp"], unit="s", utc=True)
        tr = a[a["type"] == "TRADE"]
        profile.append({"wallet": w, "first_activity": a["when"].min(), "last_activity": a["when"].max(),
                        "lifetime_markets": tr["condition_id"].nunique(), "trades": len(tr),
                        "deposits": int((a["type"] == "DEPOSIT").sum()),
                        "withdrawals": int((a["type"] == "WITHDRAWAL").sum()),
                        "rebate_or_reward_rows": int(a["type"].isin(["REWARD", "MAKER_REBATE", "YIELD"]).sum())})
        for _, x in a[a["type"].isin(["DEPOSIT", "WITHDRAWAL"])].sort_values("timestamp").iterrows():
            h = x["transaction_hash"].lower()
            reqs = MT.relay_get(f"hash={h}", h).get("requests", [])
            row = {"wallet": w, "type": x["type"], "utc": x["when"], "usd": round(float(x["usdc_size"]), 2), "hash": h,
                   "route": "relay" if reqs else "not in Relay"}
            if reqs:
                row.update(MT.summarise(reqs[0]))
            flows.append(row)
    fl = pd.DataFrame(flows)
    fl["counterparty"] = fl["sender"].where(fl["type"] == "DEPOSIT", fl["recipient"])
    fl["counterparty_key"] = fl["counterparty"].fillna("").map(lambda v: v.lower() if v.startswith("0x") else v)
    fl.to_csv(HERE / f"axiom_trace_{TAG}.csv", index=False)
    pf = pd.DataFrame(profile)
    print("\nWallet profiles:")
    print(pf.assign(first_activity=pf["first_activity"].dt.strftime("%Y-%m-%d"),
                    last_activity=pf["last_activity"].dt.strftime("%Y-%m-%d")).to_string(index=False))
    print(f"\nDeposits and withdrawals: {len(fl)}; routes {fl['route'].value_counts().to_dict()}")
    print(fl.groupby(["type", "route"])["usd"].agg(["count", "sum"]).round(0).to_string())

    # link test 1: one counterparty shared by two or more cluster wallets
    cp = fl[fl["counterparty_key"] != ""]
    shared = cp.groupby("counterparty_key")["wallet"].nunique()
    shared = shared[shared >= 2]
    print(f"\n[link 1] counterparties shared by 2+ cluster wallets: {len(shared)}")
    if len(shared):
        print(cp[cp["counterparty_key"].isin(shared.index)].groupby(["counterparty_key", "wallet", "type"])["usd"]
              .agg(["count", "sum"]).round(0).to_string())

    # link test 2: other Relay requests by every counterparty
    links = []
    for p in sorted(cp["counterparty"].unique()):
        for q in MT.relay_get(f"user={p}&limit=50", f"user_{p}").get("requests", []):
            sm = MT.summarise(q)
            rec = (sm["recipient"] or "")
            rk = rec.lower() if rec.startswith("0x") else rec
            snd = (sm["sender"] or "")
            sk = snd.lower() if snd.startswith("0x") else snd
            links.append({"party": p, **sm, "recipient_known_as": known.get(rk, ""), "sender_known_as": known.get(sk, "")})
    lk = pd.DataFrame(links)
    lk.to_csv(HERE / f"axiom_links_{TAG}.csv", index=False)
    own = set(fl["hash"])
    other = lk[~lk["in_hash"].str.lower().isin(own) & ~lk["out_hash"].fillna("").str.lower().isin(own)] if len(lk) else lk
    print(f"\n[link 2] counterparties: {cp['counterparty'].nunique()}; their Relay requests: {len(lk)}; "
          f"requests other than the cluster's own deposits/withdrawals: {len(other)}")
    hit = other[(other["recipient_known_as"] != "") | (other["sender_known_as"] != "")] if len(other) else other
    print(f"[link 2] of those, paying or paid by a cluster or ranked wallet: {len(hit)}")
    if len(hit):
        print(hit[["party", "created", "sender", "sender_known_as", "recipient", "recipient_known_as", "in_usd"]].to_string(index=False))
    if len(other):
        print("\nother requests by counterparty (count, USD in):")
        print(other.assign(in_usd=pd.to_numeric(other["in_usd"], errors="coerce"))
              .groupby("party")["in_usd"].agg(["count", "sum"]).round(0).to_string())


if __name__ == "__main__":
    main()
