"""Reconcile the Data API tape against Polygon settlement logs.

Both Polymarket exchanges emit, for every fill:
  OrderFilled(bytes32 indexed orderHash, address indexed maker,
              address indexed taker, uint256 makerAssetId, uint256 takerAssetId,
              uint256 makerAmountFilled, uint256 takerAmountFilled, uint256 fee)
topic0 = 0xd0a08e8c493f9c94f29311604c9de1b4e8c8d4c06bd0c789af57f2d65bfec0f6
(observed on the settlement receipt of tx 0x2f20c6f8... on 2026-10-25).

Each matched order produces two OrderFilled logs: one for the taker order
(maker = the taker's proxy, taker = the exchange itself) and one per maker
order (maker = the maker's proxy, taker = the taker's proxy). Asset id 0 is
collateral (USDC.e); any other asset id is a CTF outcome token (the CLOB token
id in decimal).

Inputs: data/chain/logs_<exchange>_<maker|taker>_<wallet>_<fromblock>_<toblock>.json,
saved explorer getLogs responses filtered by the indexed maker (topic2) or taker
(topic3) address of a sampled wallet. Exchange-wide block-range dumps are not
used: the exchange settles roughly 400 fills per two-second block, so one hour
is about 675 pages of 1,000 logs. Per-wallet topic filters return only that
wallet's fills and test the maker side directly. Outputs: data/chain/reconciliation.csv
with, per condition in the sample, the count of on-chain fills on that market's
two tokens, the count of API rows, how many on-chain fills have a matching API
row and vice versa, by (wallet, token, side, size rounded to four decimal places).

Refreshing the cache needs ETHERSCAN_API_KEY in the environment; the key is
never written to disk. Without a key the script runs from the cache only.
"""
import glob
import json
import os
import sys
from pathlib import Path

import pandas as pd

import config as C

TOPIC_ORDER_FILLED = "0xd0a08e8c493f9c94f29311604c9de1b4e8c8d4c06bd0c789af57f2d65bfec0f6"
EXCHANGES = {
    "ctf": "0x4bfb41d5b3570defd03c39a9a4d8de6bd8b8982e",
    "negrisk": "0xc5d563a36ae78145c45a50134d48a1215220f80a",
}
USDC_DECIMALS = 6


def word(data_hex, i):
    body = data_hex[2:] if data_hex.startswith("0x") else data_hex
    return int(body[64 * i: 64 * (i + 1)], 16)


def decode(log):
    topics = log["topics"]
    if topics[0].lower() != TOPIC_ORDER_FILLED or len(topics) < 4:
        return None
    return {
        "tx": log["transactionHash"].lower(),
        "exchange": log["address"].lower(),
        "block": int(log["blockNumber"], 16) if isinstance(log["blockNumber"], str) else int(log["blockNumber"]),
        "order_hash": topics[1].lower(),
        "maker": "0x" + topics[2][-40:].lower(),
        "taker": "0x" + topics[3][-40:].lower(),
        "maker_asset": word(log["data"], 0),
        "taker_asset": word(log["data"], 1),
        "maker_amount": word(log["data"], 2),
        "taker_amount": word(log["data"], 3),
        "fee": word(log["data"], 4),
    }


def load_cache():
    rows = []
    for f in glob.glob(str(C.CHAIN / "logs_*.json")):
        with open(f, encoding="utf-8") as fh:
            j = json.load(fh)
        logs = j.get("result") or j.get("data", {}).get("result") or []
        for lg in logs:
            d = decode(lg)
            if d:
                rows.append(d)
    return pd.DataFrame(rows)


def fills_for_tokens(logs, token_yes, token_no):
    """On-chain fills touching this market's tokens, expressed from the
    *maker order's* point of view (the row whose maker is a user proxy)."""
    toks = {int(token_yes), int(token_no)}
    f = logs[(logs["maker_asset"].isin(toks)) | (logs["taker_asset"].isin(toks))].copy()
    # drop the exchange-as-taker rows (the taker order's own log); keep user-to-user legs
    f = f[~f["taker"].isin(EXCHANGES.values())]

    def side_and_size(r):
        # maker gives maker_asset, receives taker_asset
        if r["maker_asset"] == 0:
            # maker pays collateral, receives tokens: maker BUYS taker_asset
            return pd.Series({"maker_side": "BUY", "token": r["taker_asset"],
                              "shares": r["taker_amount"] / 10 ** USDC_DECIMALS,
                              "usd": r["maker_amount"] / 10 ** USDC_DECIMALS})
        else:
            # maker gives tokens, receives collateral: maker SELLS maker_asset
            return pd.Series({"maker_side": "SELL", "token": r["maker_asset"],
                              "shares": r["maker_amount"] / 10 ** USDC_DECIMALS,
                              "usd": r["taker_amount"] / 10 ** USDC_DECIMALS})
    if f.empty:
        return f
    extra = f.apply(side_and_size, axis=1)
    return pd.concat([f, extra], axis=1)


def reconcile(condition_id, token_yes, token_no, logs):
    tape_path = C.TAPES / f"{condition_id}.parquet"
    if not tape_path.exists():
        return None
    tape = pd.read_parquet(tape_path)
    chain = fills_for_tokens(logs, token_yes, token_no)
    if chain.empty:
        return {"condition_id": condition_id, "chain_fills": 0, "api_rows": len(tape),
                "note": "no cached logs for this market's blocks"}
    # match on (tx, maker wallet, token, side, shares) within tolerance
    tape["k"] = (tape["transaction_hash"].str.lower() + "|" + tape["proxy_wallet"].str.lower()
                 + "|" + tape["token_id"].astype(str) + "|" + tape["side"] + "|" + tape["size"].round(4).astype(str))
    chain["k"] = (chain["tx"] + "|" + chain["maker"] + "|" + chain["token"].astype(str)
                  + "|" + chain["maker_side"] + "|" + chain["shares"].round(4).astype(str))
    chain_in_api = chain["k"].isin(set(tape["k"]))
    # taker rows in the API correspond to the mirror of maker legs; check tx+wallet coverage
    api_tx_wallets = set(tape["transaction_hash"].str.lower() + "|" + tape["proxy_wallet"].str.lower())
    chain_tx_wallets = set(chain["tx"] + "|" + chain["maker"]) | set(chain["tx"] + "|" + chain["taker"])
    return {
        "condition_id": condition_id,
        "chain_fills": int(len(chain)),
        "chain_fills_matched_in_api": int(chain_in_api.sum()),
        "api_rows": int(len(tape)),
        "api_tx_wallets": len(api_tx_wallets),
        "chain_tx_wallets": len(chain_tx_wallets),
        "api_tx_wallets_on_chain": len(api_tx_wallets & chain_tx_wallets),
        "chain_tx_wallets_in_api": len(chain_tx_wallets & api_tx_wallets),
        "block_min": int(chain["block"].min()),
        "block_max": int(chain["block"].max()),
    }


def main(sample_conditions):
    logs = load_cache()
    print(f"cached OrderFilled logs: {len(logs)}", file=sys.stderr)
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    out = []
    for cid in sample_conditions:
        r = pop[pop["condition_id"] == cid]
        if r.empty:
            continue
        res = reconcile(cid, r["token_yes"].iloc[0], r["token_no"].iloc[0], logs)
        if res:
            res["question"] = r["question"].iloc[0]
            out.append(res)
            print(res, file=sys.stderr)
    df = pd.DataFrame(out)
    C.CHAIN.mkdir(parents=True, exist_ok=True)
    df.to_csv(C.CHAIN / "reconciliation.csv", index=False)
    return df


if __name__ == "__main__":
    main(sys.argv[1:])
