"""Widened on-chain check of the tapes, 2026-11-28.

Question: do the Data API tapes the study is built on match Polygon settlement,
in both directions, across both exchange types and inside the fee era?

Sample, fixed here before any fetch (seed 20261128):
  frame   = markets in data/v4/population.csv with >= 50 tape rows
  strata  = neg_risk "False" vs not, x fills outside vs inside the fee era
            (11 March 2026 00:00 UTC to 29 April 2026 00:00 UTC), 5 markets each = 20
  per market, 10 tape rows drawn at random from that market's fills in the
  stratum's period (a market needs >= 10 such rows to be eligible).
For each sampled row the transaction receipt is fetched (Etherscan API v2,
chainid 137) and every OrderFilled log in it is decoded. Two directions:
  API -> chain: is the sampled row's (tx, wallet, token, side) on chain, and do shares agree?
  chain -> API: is every user order filled in those transactions on this market's
                tokens present in the market's full tape?

Writes only phase2/chain_sample_*_2026-11-28.* files. Does not touch data/ or data/v4.
The key is read from ETHERSCAN_API_KEY and never written or printed. With the receipts file
present the script reruns offline, no key needed; it also needs the tapes of the 20 markets.
Run: <venv python> phase2/chain_sample20.py [--probe]
"""
import json
import os
import random
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import config as C  # noqa: E402
from books import correct_fee_rows, load_tapes  # noqa: E402  (load_tapes reads the packed parts)
import duckdb  # noqa: E402

TAG = "2026-11-28"
CACHE = HERE / f"chain_sample_receipts_{TAG}.json"  # every fetched receipt, transfer logs dropped
_cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
TOPIC = "0xd0a08e8c493f9c94f29311604c9de1b4e8c8d4c06bd0c789af57f2d65bfec0f6"
# Found on this run (2026-11-28): a second exchange, 0xe111180000d2663c0091e4f400237545b87b996b, emits a fill
# event with the same first five data words (makerAsset, takerAsset, makerAmount, takerAmount, fee).
TOPIC_NEW = "0xd543adfd945773f1a62f74f0ee55a5e3b9b1a28262980ba90b1a89f2ea84d8ee"
FILLS = {TOPIC, TOPIC_NEW}
# Fee rebate event (0xb608d2bf..., emitted by a fee module): topics[2] = wallet, data word 1 = shares returned.
REBATE = "0xb608d2bf"
SKIP = {"0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef", "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"}
FEE_LO, FEE_HI = 1773187200, 1777420800  # 2026-03-11, 2026-04-29 UTC
SEED, PER_STRATUM, ROWS_PER_MARKET = 20261128, 5, 10
KEY = os.environ.get("ETHERSCAN_API_KEY", "")


def redact(s):
    return str(s).replace(KEY, "<key>") if KEY else str(s)


def get_receipt(tx):
    if tx in _cache:
        return _cache[tx]
    if not KEY:
        raise RuntimeError(f"receipt {tx} not cached and ETHERSCAN_API_KEY is not set")
    q = urllib.parse.urlencode({"chainid": 137, "module": "proxy", "action": "eth_getTransactionReceipt",
                                "txhash": tx, "apikey": KEY})
    for attempt in range(4):
        try:
            with urllib.request.urlopen("https://api.etherscan.io/v2/api?" + q, timeout=30) as r:
                j = json.loads(r.read().decode())
        except Exception as e:  # report, never hide
            err = redact(e)
            time.sleep(2 * (attempt + 1))
            continue
        res = j.get("result")
        if isinstance(res, dict):
            keep = {"blockNumber": res["blockNumber"], "status": res.get("status"),
                    "logs": [{k: lg[k] for k in ("address", "topics", "data")} for lg in res["logs"]
                             if lg["topics"] and lg["topics"][0].lower() not in SKIP]}
            _cache[tx] = keep
            CACHE.write_text(json.dumps(_cache, sort_keys=True), encoding="utf-8")
            time.sleep(0.25)
            return keep
        err = redact(j.get("message", "")) + " | " + redact(res)
        if "rate limit" in err.lower():
            time.sleep(1.5)
            continue
        raise RuntimeError(err)
    raise RuntimeError("fetch failed after retries: " + err)


def w(data, i):
    b = data[2:]
    return int(b[64 * i:64 * (i + 1)], 16)


def decode(lg):
    t = lg["topics"]
    ma, ta = w(lg["data"], 0), w(lg["data"], 1)
    mam, tam = w(lg["data"], 2), w(lg["data"], 3)
    owner = "0x" + t[2][-40:].lower()
    if t[0].lower() == TOPIC_NEW:
        # new exchange: word 0 is the order side (0 BUY, 1 SELL), word 1 the outcome token,
        # word 2 what the owner gives, word 3 what it receives (checked on tx 0x1c42748b..., 2026-11-28)
        if ma == 0:
            side, token, shares, usd = "BUY", ta, tam / 1e6, mam / 1e6
        else:
            side, token, shares, usd = "SELL", ta, mam / 1e6, tam / 1e6
    elif ma == 0:  # owner pays collateral, receives outcome tokens
        side, token, shares, usd = "BUY", ta, tam / 1e6, mam / 1e6
    else:
        side, token, shares, usd = "SELL", ma, mam / 1e6, tam / 1e6
    return {"exchange": lg["address"].lower(), "owner": owner, "counterparty": "0x" + t[3][-40:].lower(),
            "side": side, "token": str(token), "shares": shares, "usd": usd, "fee": w(lg["data"], 4) / 1e6}


_con = duckdb.connect()


def draw_sample():
    pop = pd.read_csv(C.DATA / "v4" / "population.csv", dtype=str)
    man = pd.read_csv(C.MANIFEST, dtype={"condition_id": str})
    pop = pop.merge(man[["condition_id", "rows"]], on="condition_id")
    pop = pop[pop["rows"] >= 50]
    rng = random.Random(SEED)
    picks = []
    for nr in ["False", "other"]:
        sub = pop[pop["neg_risk"] == "False"] if nr == "False" else pop[pop["neg_risk"] != "False"]
        ids = sorted(sub["condition_id"].unique())
        rng.shuffle(ids)
        for fee in [False, True]:
            got = 0
            for cid in ids:
                if got == PER_STRATUM:
                    break
                if any(p["condition_id"] == cid for p in picks):
                    continue
                tape = load_tapes(_con, [cid])
                inside = tape["timestamp"].between(FEE_LO, FEE_HI - 1)
                pool = tape[inside] if fee else tape[~inside]
                if len(pool) < ROWS_PER_MARKET:
                    continue
                rows = pool.sample(ROWS_PER_MARKET, random_state=rng.randrange(2**31))
                q = sub[sub["condition_id"] == cid].iloc[0]
                picks.append({"condition_id": cid, "neg_risk": nr, "fee_era": fee, "question": q["question"],
                              "token_yes": q["token_yes"], "token_no": q["token_no"], "tape": tape, "rows": rows})
                got += 1
    return picks


def main():
    if "--probe" in sys.argv:
        t = pd.read_parquet(sorted(C.TAPES.glob("*.parquet"))[0])
        r = get_receipt(t["transaction_hash"].iloc[0].lower())
        print("probe ok: block", int(r["blockNumber"], 16), "fill logs", sum(lg["topics"][0].lower() in FILLS for lg in r["logs"]))
        return
    picks = draw_sample()
    pd.DataFrame([{k: p[k] for k in ["condition_id", "neg_risk", "fee_era", "question"]} for p in picks]).to_csv(
        HERE / f"chain_sample_markets_{TAG}.csv", index=False)
    a2c, c2a = [], []
    for p in picks:
        toks = {p["token_yes"], p["token_no"]}
        tape = p["tape"].copy()
        tape["k"] = tape["transaction_hash"].str.lower() + "|" + tape["proxy_wallet"].str.lower() + "|" + \
            tape["token_id"].astype(str) + "|" + tape["side"]
        tape_keys = set(tape["k"])
        corrected, _ = correct_fee_rows(p["tape"])
        corrected["k"] = corrected["transaction_hash"].str.lower() + "|" + corrected["proxy_wallet"].str.lower() + "|" + \
            corrected["token_id"].astype(str) + "|" + corrected["side"]
        for _, r in p["rows"].iterrows():
            tx = r["transaction_hash"].lower()
            rc = get_receipt(tx)
            fills = [decode(lg) for lg in rc["logs"] if lg["topics"][0].lower() in FILLS]
            rebate = sum(w(lg["data"], 1) / 1e6 for lg in rc["logs"] if lg["topics"][0].lower().startswith(REBATE)
                         and len(lg["topics"]) > 2 and "0x" + lg["topics"][2][-40:].lower() == r["proxy_wallet"].lower())
            mine = [d for d in fills if d["owner"] == r["proxy_wallet"].lower() and d["token"] == str(r["token_id"])
                    and d["side"] == r["side"]]
            onchain = sum(d["shares"] for d in mine)
            # net shares received on a BUY: gross minus the fee (taken in shares) plus any rebate
            net = onchain - sum(d["fee"] for d in mine) + rebate if r["side"] == "BUY" else onchain
            fixed = corrected[corrected["k"] == f"{tx}|{r['proxy_wallet'].lower()}|{r['token_id']}|{r['side']}"]["size"].sum()
            # all rows of this wallet/token/side in this tx, since one order can fill in several API rows
            api_same = tape[tape["k"] == f"{tx}|{r['proxy_wallet'].lower()}|{r['token_id']}|{r['side']}"]["size"].sum()
            a2c.append({"condition_id": p["condition_id"], "neg_risk": p["neg_risk"], "fee_era": p["fee_era"],
                        "tx": tx, "wallet": r["proxy_wallet"].lower(), "side": r["side"], "is_taker": bool(r["is_taker"]),
                        "api_shares": api_same, "chain_shares": onchain, "found": bool(mine),
                        "shares_match": bool(mine) and abs(onchain - api_same) < 1e-4,
                        "chain_net_shares": net, "pipeline_corrected_shares": fixed,
                        "net_match_after_correction": bool(mine) and (abs(onchain - fixed) < 1e-4 or abs(net - fixed) < 1e-4),
                        "chain_fee": sum(d["fee"] for d in mine), "rebate": rebate, "exchanges": ";".join(sorted({d["exchange"] for d in mine})),
                        "n_fill_logs_in_tx": len(fills)})
            for d in fills:
                if d["token"] not in toks or d["owner"] == d["counterparty"]:
                    continue
                k = f"{tx}|{d['owner']}|{d['token']}|{d['side']}"
                c2a.append({"condition_id": p["condition_id"], "neg_risk": p["neg_risk"], "fee_era": p["fee_era"],
                            "tx": tx, "owner": d["owner"], "side": d["side"], "exchange": d["exchange"],
                            "in_api": k in tape_keys})
    A, B = pd.DataFrame(a2c), pd.DataFrame(c2a).drop_duplicates(["tx", "owner", "side", "exchange"])
    A.to_csv(HERE / f"chain_sample_api_to_chain_{TAG}.csv", index=False)
    B.to_csv(HERE / f"chain_sample_chain_to_api_{TAG}.csv", index=False)
    g = ["neg_risk", "fee_era"]
    print("API -> chain (sampled rows):")
    print(A.groupby(g).agg(rows=("tx", "size"), found=("found", "sum"), raw_shares_match=("shares_match", "sum"),
                           match_after_fee_fix=("net_match_after_correction", "sum")).to_string())
    print("\nchain -> API (user orders filled in those txs on the market's tokens):")
    print(B.groupby(g).agg(orders=("tx", "size"), in_api=("in_api", "sum")).to_string())
    print("\nexchanges seen:", sorted(set(B["exchange"])))
    print("receipts cached:", len(_cache))


if __name__ == "__main__":
    main()
