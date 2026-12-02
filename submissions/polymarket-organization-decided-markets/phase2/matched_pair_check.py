"""High #5 and its counterparty on the Domino's earnings market (event 203678).

From the committed tapes: what each of the two wallets bought and sold on each
side, as maker and as taker, and in how many of High #5's transactions the other
wallet is also a party. The report reads the result as a matched pair with no
net bet on the outcome.

Writes phase2/matched_pair_2026-11-30.csv. Run from phase2/ with PM_DATA=../data/v4.
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pipeline"))
import config as C  # noqa: E402
from books import load_tapes  # noqa: E402

EVENT = "203678"
HIGH5 = "0xbd7081ea65c486038cdb2e07c695327e988ecaa4"
OTHER = "0xda1658af46c265cdeafcb7d49e54cf34a2c943c5"
OUT = HERE / "matched_pair_2026-11-30.csv"


def main():
    pop = pd.read_csv(C.DATA / "population.csv", dtype=str)
    ev = pop[pop["event_id"] == EVENT]
    side = {ev["token_yes"].iloc[0]: "YES", ev["token_no"].iloc[0]: "NO"}
    t = load_tapes(duckdb.connect(), ev["condition_id"].dropna().tolist())
    t = t[t["proxy_wallet"].str.lower().isin([HIGH5, OTHER])].copy()
    t["wallet"] = t["proxy_wallet"].str.lower().map({HIGH5: "High #5", OTHER: "counterparty"})
    t["token"] = t["token_id"].map(side)
    t["usd"] = t["size"] * t["price"]
    t["role"] = t["is_taker"].astype(bool).map({True: "taker", False: "maker"})
    out = (t.groupby(["wallet", "token", "side", "role"])
            .agg(fills=("usd", "size"), shares=("size", "sum"), usd=("usd", "sum"),
                 first_utc=("timestamp", "min"), last_utc=("timestamp", "max")).reset_index())
    for c in ("first_utc", "last_utc"):
        out[c] = pd.to_datetime(out[c], unit="s", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S")
    out.round(2).to_csv(OUT, index=False)
    print(out.round(0).to_string(index=False))
    tx = t[t["wallet"] == "High #5"]["transaction_hash"].unique()
    shared = t[(t["wallet"] == "counterparty") & t["transaction_hash"].isin(tx)]["transaction_hash"].nunique()
    print(f"High #5 transactions {len(tx)}; the counterparty is also a party in {shared}")


if __name__ == "__main__":
    main()
