"""Crowd-pick check for the Google-only small wallet 0x59d59ae4... (lead google_only_small).

Question (the falsifier set 2026-10-28): did other wallets buy the same Year in Search
picks at the same prices before the information reached the market (03:04 UTC on
2025-12-04)? If they did, the wallet's four-for-four is a shared public read, not a lead.

Pass rule, fixed before this script was first run (2026-10-28):
  FAIL A (shared read): 5 or more other wallets bought YES on all four of the wallet's
         winning picks before the cutoff, each at an average price no more than 1.5x the
         wallet's own average on that pick.
  FAIL B (common hit rate): among wallets that bought long-shot YES (average under 35c)
         on 3 or more of the four events before the cutoff, 10% or more picked the winner
         on every event they bet.
  PASS if neither. Per-pick crowd figures are reported as description, not as the test.

Limits: YES-token buys only (a NO sale or a split/merge that ends long YES is not counted);
the cutoff is the study's market clock for the Year in Search reveal, also checked against
each event's own clock in data/market_clock.csv. Read-only; writes
phase2/crowd_pick_2026-10-28.csv and phase2/crowd_pick_wallets_2026-10-28.csv.
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import config as C  # noqa: E402
from books import load_tapes  # noqa: E402

W = "0x59d59ae47618f3b340482d175dfc8cf13b2ba273"
GOOGLE = "0xee50a31c3f5a7c77824b12a941a54388a2827ed6"
CUTOFF = pd.Timestamp("2025-12-04 03:04:00", tz="UTC")
# event id -> name fragment of the market the wallet bought (from data/leads.csv)
PICKS = {"59297": "d4vd", "63198": "Anora", "63211": "Crawford", "64121": "Kendrick"}
SIMILAR = 1.5      # FAIL A price band, as a multiple of the wallet's own average
LONG_SHOT = 0.35   # FAIL B long-shot threshold
OUT = Path(__file__).parent


def main():
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    pe = pop[pop["event_id"].isin(PICKS)].copy()
    tape = load_tapes(duckdb.connect(), pe["condition_id"].tolist())
    tok_yes = dict(zip(pe["token_yes"], pe["condition_id"]))
    tape = tape[tape["token_id"].astype(str).isin(tok_yes)]           # YES tokens only
    tape = tape.merge(pe[["condition_id", "event_id", "question", "winner"]], on="condition_id")
    tape["utc"] = pd.to_datetime(tape["timestamp"], unit="s", utc=True)
    tape["usd"] = tape["size"] * tape["price"]
    buys = tape[(tape["side"] == "BUY") & (tape["utc"] < CUTOFF)].copy()
    buys["pxs"] = buys["price"] * buys["size"]

    # per wallet, per market: pre-cutoff YES buying
    g = buys.groupby(["event_id", "condition_id", "question", "winner", "proxy_wallet"], as_index=False).agg(
        usd=("usd", "sum"), pxs=("pxs", "sum"), shares=("size", "sum"), first=("utc", "min"), last=("utc", "max"))
    g["vwap"] = g["pxs"] / g["shares"]

    # the wallet's own picks (all YES buys, so a loser it bought would show up here too)
    mine = g[g["proxy_wallet"] == W]
    print("== wallet's pre-cutoff YES buys on these four events", file=sys.stderr)
    print(mine[["event_id", "question", "winner", "usd", "vwap", "first", "last"]].round(3).to_string(index=False), file=sys.stderr)

    mc = pd.read_csv(C.DATA / "market_clock.csv", dtype=str)
    rows, pick_cids = [], {}
    for eid, frag in PICKS.items():
        m = mine[(mine["event_id"] == eid) & mine["question"].str.contains(frag, case=False)]
        if m.empty:
            print(f"!! no pre-cutoff buy by the wallet on {frag} ({eid})", file=sys.stderr)
            continue
        r = m.iloc[0]
        pick_cids[eid] = r["condition_id"]
        crowd = g[(g["condition_id"] == r["condition_id"]) & (g["proxy_wallet"] != W)]
        similar = crowd[crowd["vwap"] <= SIMILAR * r["vwap"]]
        before_last = crowd[crowd["first"] <= r["last"]]
        ranked = g[g["condition_id"] == r["condition_id"]].sort_values("usd", ascending=False).reset_index(drop=True)
        clk = mc[(mc["event_id"] == eid)]
        rows.append({
            "event_id": eid, "pick": r["question"], "winner": r["winner"],
            "wallet_usd": round(r["usd"], 2), "wallet_vwap": round(r["vwap"], 4),
            "wallet_first_utc": r["first"], "wallet_last_utc": r["last"],
            "other_wallets_pre": len(crowd), "other_usd_pre": round(crowd["usd"].sum(), 2),
            "other_wallets_similar_price": len(similar), "other_usd_similar_price": round(similar["usd"].sum(), 2),
            "other_wallets_started_before_wallet_last_buy": len(before_last),
            "wallet_rank_by_usd": int(ranked.index[ranked["proxy_wallet"] == W][0]) + 1,
            "wallet_share_pre": round(r["usd"] / (crowd["usd"].sum() + r["usd"]), 4),
            "event_clock_utc": ";".join(clk["t_jump_utc"].dropna().astype(str).unique()) if len(clk) else "",
        })
    per = pd.DataFrame(rows)
    per.to_csv(OUT / "crowd_pick_2026-10-28.csv", index=False)
    print("\n== per pick", file=sys.stderr)
    print(per.drop(columns=["pick"]).to_string(index=False), file=sys.stderr)

    # FAIL A: other wallets on all four winning picks at similar prices
    sim = g[g["proxy_wallet"] != W].copy()
    sim = sim[sim["condition_id"].isin(pick_cids.values())]
    band = {cid: SIMILAR * mine.loc[mine["condition_id"] == cid, "vwap"].iloc[0] for cid in pick_cids.values()}
    sim["similar"] = sim.apply(lambda x: x["vwap"] <= band[x["condition_id"]], axis=1)
    any_n = sim.groupby("proxy_wallet")["condition_id"].nunique()
    sim_n = sim[sim["similar"]].groupby("proxy_wallet")["condition_id"].nunique()
    a_all4 = int((sim_n == len(pick_cids)).sum())
    print(f"\n== FAIL A: other wallets with all {len(pick_cids)} picks at similar prices: {a_all4}"
          f" (any price: {int((any_n == len(pick_cids)).sum())}; 3+ similar: {int((sim_n >= 3).sum())};"
          f" 2+ similar: {int((sim_n >= 2).sum())})", file=sys.stderr)

    # FAIL B: hit rate among wallets with long-shot YES bets on 3+ of the four events
    ls = g[g["vwap"] < LONG_SHOT].copy()
    ls["hit"] = ls["winner"].astype(str).str.lower().isin(["yes", "1", "true"])
    # one row per (wallet, event): the market it put the most money on; a hit if that market won
    top = ls.sort_values("usd", ascending=False).drop_duplicates(["proxy_wallet", "event_id"])
    wb = top.groupby("proxy_wallet").agg(events=("event_id", "nunique"), hits=("hit", "sum"), usd=("usd", "sum")).reset_index()
    wb3 = wb[wb["events"] >= 3]
    perfect = wb3[wb3["hits"] == wb3["events"]]
    share = len(perfect) / len(wb3) if len(wb3) else float("nan")
    wb3.sort_values(["hits", "usd"], ascending=False).to_csv(OUT / "crowd_pick_wallets_2026-10-28.csv", index=False)
    print(f"== FAIL B: wallets with long-shot YES on 3+ events: {len(wb3)}; perfect: {len(perfect)} ({share:.1%})",
          file=sys.stderr)
    print(perfect.sort_values("usd", ascending=False).head(15).to_string(index=False), file=sys.stderr)
    print(f"   wallet in that set: {W in set(wb3['proxy_wallet'])}; wallet row: "
          f"{wb[wb['proxy_wallet'] == W].to_dict('records')}", file=sys.stderr)
    print("   hits distribution (3+ events):", wb3.groupby(["events", "hits"]).size().to_dict(), file=sys.stderr)
    print("   winner values seen:", sorted(ls["winner"].astype(str).unique()), file=sys.stderr)

    # Sensitivity (added after the first run; the verdict below still uses the fixed rule):
    # a "clean" hit means YES on the winner and no YES on any loser in that event, and the
    # long-shot line moves to 40c so the wallet's Crawford buy (35.3c average) counts.
    for line in (LONG_SHOT, 0.40):
        we = g.loc[g["vwap"] < line, ["proxy_wallet", "event_id"]].drop_duplicates()
        n_ev = we.groupby("proxy_wallet").size()
        we = we[we["proxy_wallet"].isin(n_ev[n_ev >= 3].index)]
        yes = g.groupby(["proxy_wallet", "event_id"])["winner"].agg(
            won=lambda s: (s == "Yes").any(), lost=lambda s: (s == "No").any()).reset_index()
        ev = we.merge(yes, on=["proxy_wallet", "event_id"])
        ev["clean"] = ev["won"] & ~ev["lost"]
        cw = ev.groupby("proxy_wallet").agg(events=("clean", "size"), clean=("clean", "sum"))
        perf = cw[cw["clean"] == cw["events"]]
        print(f"== sensitivity, long shot < {line:.2f}, clean hits: {len(cw)} wallets on 3+ events; "
              f"all clean: {len(perf)} ({len(perf) / len(cw):.1%}); "
              f"wallet: {cw.loc[W].to_dict() if W in cw.index else 'not in set'}; others all clean: "
              f"{[w[:10] for w in perf.index if w != W]}", file=sys.stderr)

    # crowd buying before the wallet's first buy on each pick (did it lead or follow?)
    for eid, cid in pick_cids.items():
        f0 = mine.loc[mine["condition_id"] == cid, "first"].iloc[0]
        c = buys[(buys["condition_id"] == cid) & (buys["proxy_wallet"] != W)]
        print(f"== {PICKS[eid]}: other wallets' YES before the wallet's first buy ({f0:%m-%d %H:%M}): "
              f"${c.loc[c['utc'] < f0, 'usd'].sum():,.0f} from {c.loc[c['utc'] < f0, 'proxy_wallet'].nunique()} wallets; "
              f"after it: ${c.loc[c['utc'] >= f0, 'usd'].sum():,.0f}", file=sys.stderr)

    fail_a, fail_b = a_all4 >= 5, share >= 0.10
    print(f"\n== VERDICT: {'FAIL' if (fail_a or fail_b) else 'PASS'} (A={'fail' if fail_a else 'pass'}, "
          f"B={'fail' if fail_b else 'pass'})", file=sys.stderr)
    print(f"   charged wallet {GOOGLE[:10]} pre-cutoff YES on these picks: "
          f"{g[(g['proxy_wallet'] == GOOGLE) & g['condition_id'].isin(pick_cids.values())][['question', 'usd', 'vwap', 'first']].round(3).to_dict('records')}",
          file=sys.stderr)


if __name__ == "__main__":
    main()
