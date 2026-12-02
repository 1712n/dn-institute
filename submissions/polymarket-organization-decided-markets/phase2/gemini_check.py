"""The charged Google wallet's Gemini release-date trading, from the committed tapes.

For every market of an event whose title names Gemini, the wallet's buys and sales,
and its buys split by the market clock of that market (data/v4/market_clock.csv,
every clocked market): before the market moved, after it moved, or in a market with
no recorded move. The report quotes the totals.

Reads the tapes, data/v4/population.csv and data/v4/market_clock.csv.
Writes phase2/gemini_campaign_2026-11-30.csv. Run from phase2/ with PM_DATA=../data/v4.
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pipeline"))
import config as C  # noqa: E402
from books import load_tapes  # noqa: E402

WALLET = "0xee50a31c3f5a7c77824b12a941a54388a2827ed6"
OUT = HERE / "gemini_campaign_2026-11-30.csv"


def main():
    pop = pd.read_csv(C.DATA / "population.csv", dtype=str)
    mc = pd.read_csv(C.DATA / "market_clock.csv", dtype=str)
    gem = pop[pop["event_title"].str.contains("Gemini", case=False, na=False)]
    tape = load_tapes(duckdb.connect(), gem["condition_id"].dropna().tolist())
    t = tape[tape["proxy_wallet"].str.lower() == WALLET].copy()
    t["usd"] = t["size"] * t["price"]
    clock = mc.set_index("condition_id")["t_jump"].astype(float)
    t["t_jump"] = t["condition_id"].map(clock)
    buy = t["side"] == "BUY"
    t["buy_before_move"] = t["usd"].where(buy & t["t_jump"].notna() & (t["timestamp"] < t["t_jump"]), 0.0)
    t["buy_after_move"] = t["usd"].where(buy & t["t_jump"].notna() & (t["timestamp"] >= t["t_jump"]), 0.0)
    t["buy_no_move"] = t["usd"].where(buy & t["t_jump"].isna(), 0.0)
    t["buys_usd"] = t["usd"].where(buy, 0.0)
    t["sales_usd"] = t["usd"].where(~buy, 0.0)
    q = gem.set_index("condition_id")[["event_id", "question"]]
    out = (t.groupby(["condition_id", "outcome"])
            .agg(first_fill_utc=("timestamp", "min"), buys_usd=("buys_usd", "sum"), sales_usd=("sales_usd", "sum"),
                 buy_before_move=("buy_before_move", "sum"), buy_after_move=("buy_after_move", "sum"),
                 buy_no_move=("buy_no_move", "sum"), market_clock=("t_jump", "first"))
            .reset_index().join(q, on="condition_id"))
    for c in ("first_fill_utc", "market_clock"):
        out[c] = pd.to_datetime(out[c], unit="s", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S")
    out = out[["event_id", "condition_id", "question", "outcome", "first_fill_utc", "market_clock", "buys_usd",
               "sales_usd", "buy_before_move", "buy_after_move", "buy_no_move"]].sort_values("first_fill_utc")
    out.round(2).to_csv(OUT, index=False)
    b = out["buys_usd"].sum()
    print(f"{len(out)} positions in {out['condition_id'].nunique()} markets; buys ${b:,.2f}, sales ${out['sales_usd'].sum():,.2f}")
    for c in ("buy_before_move", "buy_after_move", "buy_no_move"):
        print(f"  {c}: ${out[c].sum():,.2f} ({out[c].sum() / b:.0%})")


if __name__ == "__main__":
    main()
