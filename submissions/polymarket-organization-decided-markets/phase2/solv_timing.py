"""SOLV Energy IPO timing check for the lead solv_ipo_b (2026-10-29).

Event 199542, "SOLV Energy IPO Closing Market Cap": six brackets on the company's market
cap at the close of its first trading day, plus "no IPO before April". Winner: greater
than $5.4B. The lead's premise (data/leads.csv) was "IPO pricing is set by issuer and
bankers"; the check was to time its first bet against the price-range filing and pricing.

Clocks, all read 2026-10-29 (sources in data/public_clock.csv, event 199542):
  PRICED   2026-02-11 04:23 UTC  pricing release ($25.00, trading expected Feb 11)
  CLOSE    2026-02-11 21:00 UTC  first-day close, 16:00 ET ($30.67)
  ARTICLE  2026-02-12 11:50 UTC  first press piece read that states the cap ("$6 billion")
  JUMP     data/market_clock.csv  t_jump of the winning bracket (when its move began)
  RECROSS  data/market_clock.csv  t_cross of the winning bracket (final re-pricing above 0.5)
  RESOLVED 2026-02-16 08:53 UTC  UMA resolution after two disputes (Gamma)
After CLOSE the price was fixed. What remained open was the share count: Class A only
(112,273,571, per the 424B4) or Class A plus Class B (199,415,436).

Read-only. Writes phase2/solv_timing_2026-10-29.csv (per-wallet dollars by window and
by reading) and prints the price path and the share-count arithmetic. The committed table
used the ranks of 2026-10-29, when this event was searched. It is a control in the final
run, so a rerun on data/v4 keeps only the lead's row.
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import config as C  # noqa: E402
from books import load_tapes  # noqa: E402

EVENT = "199542"
OUT = Path(__file__).parent
LEAD = "0xecb14ac6e9ca447ce2f2912e6217b43d7b655da3"  # solv_ipo_b
CLOSE_PX = 30.67
CLASS_A, CLASS_A_OPT, CLASS_B = 112_273_571, 115_348_571, 87_141_865
CLOCKS = {
    "PRICED": pd.Timestamp("2026-02-11 04:23", tz="UTC"),
    "CLOSE": pd.Timestamp("2026-02-11 21:00", tz="UTC"),
    "ARTICLE": pd.Timestamp("2026-02-12 11:50:08", tz="UTC"),
    "RESOLVED": pd.Timestamp("2026-02-16 08:53:21", tz="UTC"),
}


def main():
    pd.set_option("display.width", 220)
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    ev = pop[pop["event_id"] == EVENT]
    hi = ev[ev["question"].str.contains("greater than")].iloc[0]
    lo = ev[ev["question"].str.contains("less than")].iloc[0]
    mc = pd.read_csv(C.DATA / "market_clock.csv", dtype=str)
    row = mc[mc["condition_id"] == hi["condition_id"]].iloc[0]
    CLOCKS["JUMP"] = pd.Timestamp(row["t_jump_utc"], tz="UTC")
    CLOCKS["RECROSS"] = pd.Timestamp(row["t_cross_utc"], tz="UTC")

    print("Share-count arithmetic at the $%.2f close:" % CLOSE_PX)
    for name, n in [("Class A only", CLASS_A), ("Class A only, option exercised", CLASS_A_OPT),
                    ("Class A + B", CLASS_A + CLASS_B), ("Class A + B, option exercised", CLASS_A_OPT + CLASS_B)]:
        print(f"  {name:32s} {n:>12,} shares  ${n * CLOSE_PX / 1e9:.3f}B")
    print(f"  close needed for >$5.4B on A+B: ${5.4e9 / (CLASS_A + CLASS_B):.2f}; "
          f"for >=$3.8B on A only: ${3.8e9 / CLASS_A:.2f}")

    rows = []
    con = duckdb.connect()
    for _, m in ev.iterrows():
        t = load_tapes(con, [m["condition_id"]])
        t["yes"] = t["token_id"] == m["token_yes"]
        t["bracket"] = "gt5.4" if m["condition_id"] == hi["condition_id"] else (
            "lt3.8" if m["condition_id"] == lo["condition_id"] else "other")
        rows.append(t)
    t = pd.concat(rows, ignore_index=True)
    t["when"] = pd.to_datetime(t["timestamp"], unit="s", utc=True)
    t["usd"] = t["size"] * t["price"]
    t["p_yes"] = t["price"].where(t["yes"], 1 - t["price"])
    # a buy backs the A+B reading if it is YES on >5.4B or NO on <3.8B, and the
    # Class-A-only reading if it is YES on <3.8B or NO on >5.4B
    buy = t["side"] == "BUY"
    t["reading"] = None
    t.loc[buy & (((t["bracket"] == "gt5.4") & t["yes"]) | ((t["bracket"] == "lt3.8") & ~t["yes"])), "reading"] = "A+B"
    t.loc[buy & (((t["bracket"] == "lt3.8") & t["yes"]) | ((t["bracket"] == "gt5.4") & ~t["yes"])), "reading"] = "A only"

    def window(ts):
        if ts < CLOCKS["PRICED"]:
            return "1 before pricing"
        if ts < CLOCKS["CLOSE"]:
            return "2 pricing to close"
        if ts < CLOCKS["RECROSS"]:
            return "3 close to re-pricing"
        return "4 after re-pricing"
    t["window"] = t["when"].map(window)
    print(f"\nwinning bracket: move began (t_jump) {CLOCKS['JUMP']}, final re-pricing (t_cross) {CLOCKS['RECROSS']}")

    print("\nEvent dollars by window (all fills, both sides of each trade):")
    print(t.groupby("window")["usd"].sum().round(0).to_string())

    print("\nWinning bracket (>5.4B) and <3.8B, YES price from taker fills, 30-minute bins:")
    k = t[t["is_taker"] & t["when"].between("2026-02-11 18:00", "2026-02-12 14:00", inclusive="left")
          & t["bracket"].isin(["gt5.4", "lt3.8"])]
    path = k.groupby([pd.Grouper(key="when", freq="30min"), "bracket"])[["p_yes", "size", "usd"]].apply(
        lambda d: pd.Series({"yes": (d["p_yes"] * d["size"]).sum() / d["size"].sum(), "usd": d["usd"].sum()}))
    print(path.unstack("bracket").round(3).to_string())

    ranked = pd.read_csv(C.DATA / "ranked.csv", dtype={"event_id": str})
    peak = pd.read_csv(C.DATA / "ranked_peak.csv", dtype={"event_id": str})
    re_, rp = ranked[ranked["event_id"] == EVENT], peak[peak["event_id"] == EVENT]
    close_ts = CLOCKS["CLOSE"].timestamp()
    jump_ts = CLOCKS["JUMP"].timestamp()
    for name, r in [("end", re_), ("peak", rp)]:
        early = r[r["first_ts"] < close_ts].sort_values("event_rank")
        print(f"\n{name}: {len(r)} ranked books; first fill after the move began (t_jump): "
              f"{int((r['first_ts'] >= jump_ts).sum())}; after the close: {int((r['first_ts'] >= close_ts).sum())}; "
              f"books starting before the close: "
              + "; ".join(f"rank {int(x.event_rank)} {x.proxy_wallet[:10]} ${x.cost_usd:,.0f} won={x.won_best} "
                          f"first {pd.Timestamp(x.first_ts, unit='s')}" for x in early.itertuples()))

    top = set(re_.nsmallest(5, "event_rank")["proxy_wallet"]) | set(rp.nsmallest(5, "event_rank")["proxy_wallet"]) | {LEAD}
    w = t[t["proxy_wallet"].str.lower().isin({x.lower() for x in top}) & buy]
    out = w.pivot_table(index="proxy_wallet", columns=["window", "reading"], values="usd", aggfunc="sum", fill_value=0.0)
    out.columns = [f"{a} | {b}" for a, b in out.columns]
    first = w.groupby("proxy_wallet")["when"].min().dt.strftime("%Y-%m-%d %H:%M:%S")
    out.insert(0, "first_buy_utc", first)
    out.insert(1, "event_rank_end", out.index.map(re_.set_index("proxy_wallet")["event_rank"]))
    out.insert(2, "event_rank_peak", out.index.map(rp.set_index("proxy_wallet")["event_rank"]))
    out = out.sort_values("first_buy_utc")
    out.round(2).to_csv(OUT / "solv_timing_2026-10-29.csv")
    print("\nTop books, buys in $ by window and reading:")
    print(out.round(0).to_string())

    lead = t[t["proxy_wallet"].str.lower() == LEAD].copy()
    lead["leg"] = lead["side"] + " " + lead["yes"].map({True: "YES", False: "NO"}) + " " + lead["bracket"]
    print(f"\nsolv_ipo_b: first fill {lead['when'].min()}; last {lead['when'].max()}; "
          f"bought before the close ${lead.loc[(lead['side'] == 'BUY') & (lead['when'] < CLOCKS['CLOSE']), 'usd'].sum():,.2f}; "
          "price paid per leg and window:")
    print(lead.groupby(["window", "leg"]).apply(lambda d: pd.Series({
        "usd": d["usd"].sum(), "min": d["price"].min(), "max": d["price"].max(),
        "vwap": (d["price"] * d["size"]).sum() / d["size"].sum()}), include_groups=False).round(3).to_string())
    print("clocks:", {k: str(v) for k, v in CLOCKS.items()})


if __name__ == "__main__":
    main()
