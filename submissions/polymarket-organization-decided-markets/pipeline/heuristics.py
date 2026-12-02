"""heuristics.csv: the explained list of heuristics the brief asks for (task 2),
with how often each one fires.

One row per heuristic: what it measures, the threshold, why, where it comes
from (ours, one of Inca's nine from "Insider Detection on Polymarket", the
ACDC brief, or a competing PR), whether it was pre-registered, the module and
column that compute it, and its firing rate on:
  positives   the labeled insider cases with a book in the slice: the Google
              wallet (charged), the P2P team (admitted), the Axiom wallet, the Beast Games wallet and the halftime-show wallet
              (press; only once its events are in the population). The Maduro wallet's event is
              outside the slice.
  negatives   the Google 03:04 sweeper, the Spotify first buyer, and the TIME
              books first filled after the market clock (public-leak readers)
  controls    books in public-data events (the false-alarm group)
  treatment   books in organization-decided events
A heuristic that fires as often on controls as on treatment events does not
tell them apart; the ratio column says so. With four positives the positive
column is anecdotal, and is labeled so in the report.

Stage-1 rows are measured on every book at or above the $5,000 cost floor;
stage-2 rows on the books the tier stage considered (tier_books.csv, written by
tiers.py for the primary rules); profile rows are applied to shortlisted
wallets by hand and have no firing rate here.

Reads the run folder (config.DATA): tier_books.csv, market_makers.csv,
placebo_events.csv; and the end-mode books (config.BOOKS). Writes
heuristics.csv. Usage: python heuristics.py
"""
import sys

import numpy as np
import pandas as pd

import config as C
import signals
from controls import load_out_of_scope, load_placebo

POSITIVES = {
    "google (charged)": ("0xee50a31c3f5a7c77824b12a941a54388a2827ed6", "59297"),
    "p2p team (admitted)": ("0xda2931cff103294e80e29e531f91ef2911d328e9", "270550"),
    "axiom (press)": ("0x1d9af60c679cd0b577c3c4ccb4b1a4be4174426d", "225752"),
    "beast games (press)": ("0xa1f3cf8ba7410956a2955d5300a9be7ff1dbc07e", "151910"),
    "halftime (press)": ("0x40d9ac81a425f14d2c490c41ac8969c0cbcfd472", "28829"),
}
NEGATIVES = {
    "google 03:04 sweeper": ("0x6b592c31f9a267ffeea69b889ab4b212320ad12a", "59297"),
    "spotify first buyer": ("0x668d85d791049bf0100e557a72c7ed4dc97297d2", "79118"),
}
TIME_EVENT, TIME_CLOCK = "28833", pd.Timestamp("2025-12-10T21:39:04Z").timestamp()
INCA = "Inca Digital, Insider Detection on Polymarket (2025)"
ACDC = "ACDC, Insider Risks in Polymarket Political Markets (2026)"

# id, name, stage, role, definition, threshold, rationale, reference, status, source, fires(frame)
H = [
    ("H01", "Window: event resolved in the timeframe", "scope", "scope",
     "The event's Gamma closedTime falls inside the challenge timeframe; fills on its markets count whenever they occurred",
     "2025-11-01 <= closedTime < 2026-05-01", "The brief's timeframe; positions built before the window on a market that resolves inside it are in scope",
     "Challenge #1222; review of PR #1227 (markets outside the window)", "pre-registered 2026-10-29; applied to closedTime 2026-10-30",
     "final_rebuild.window_population", None),
    ("H02", "Who can know first (decider class)", "scope", "scope",
     "Each event is labeled by who decides its outcome: an organization (searched), public data (control) or out of scope",
     "label rules in config.py", "Insiders need a small group that knows the answer before the public",
     f"{INCA}, heuristic 4 (market nature and DCI); {ACDC} (outcome maker)", "pre-registered 2026-10-29 (families); label rules 2026-10-30",
     "population.decider, decider_class", None),
    ("H03", "Market maker", "1", "exclusion",
     "Wallet's fills are mostly resting orders and its cost sits in markets where it holds both sides",
     "maker share >= 0.8 and two-sided share >= 0.5", "Liquidity providers hold large books without a view on the outcome",
     "ours", "pre-registered", "controls.tag_market_makers",
     lambda b: b["is_mm"]),
    ("H04", "Riskless book", "1", "exclusion",
     "The book's worst case across the outcomes it traded still returns most of its cost",
     "worst payoff >= 0.90 x cost", "Arbitrage and yield books have no real downside; an informed bet does",
     "ours", "pre-registered", "books.worst_leverage",
     lambda b: b["worst_leverage"].fillna(0.0) >= signals.RISKLESS_FLOOR),
    ("H05", "Price index inconsistent", "1", "exclusion",
     "The market prices the book's paying outcomes at 99% or more, yet it pays more than 1.1x its cost",
     "p_breakeven >= 0.99 and best payoff > 1.1 x cost", "No odds definition applies; usually legs sold at a profit or a stale price",
     "ours", "pre-registered (deviation logged 2026-10-29)", "books.breakeven_inconsistent",
     lambda b: b["breakeven_inconsistent"].fillna(False).astype(bool)),
    ("H06", "Size", "1", "score factor",
     "Net cost committed to the event, on a log scale", "cost >= $25,000 (the High stake)",
     "Insiders who know tend to bet in size; small books are noise", "ours; " + ACDC + " ($2,500 longshot floor)",
     "pre-registered", "signals.score: size",
     lambda b: b["cost_usd"] >= 25_000),
    ("H07", "Coherence", "1", "score factor",
     "Share of the book's cost in legs that pay under its best story", "coherence >= 0.9",
     "An informed book bets one story; a hedged or market-making book spreads", "ours",
     "pre-registered", "books.coherence",
     lambda b: b["coherence"].fillna(0.0) >= 0.9),
    ("H08", "Long odds", "1", "score factor",
     "Market-priced chance that the book at least covers its cost", "p_breakeven <= 0.35",
     "Knowing the answer pays most where the market disagrees", f"cf. {INCA}, heuristic 7 (entry price); {ACDC} (longshot: price <= 0.35)",
     "pre-registered (option b, 2026-10-29)", "books.p_breakeven",
     lambda b: b["p_breakeven"].fillna(1.0) <= 0.35),
    ("H09", "Asymmetry", "1", "score factor",
     "How much more than its cost the book pays if its story is right", "best payoff >= 1.25 x cost",
     "Without it, large low-risk NO-farming books outrank real bets", "ours", "pre-registered", "books.leverage",
     lambda b: b["leverage"].fillna(0.0) >= 1.0 + signals.ASYM_FULL),
    ("H10", "Market clock", "2", "gate input",
     "The moment the market learned: first fill priced well above the pre-move price in the move that ends with the winner above 0.5",
     "t_jump (market_clock.py)", "Separates buying ahead of the information from buying after it",
     "ours; PR #1230 (t_event at 0.8)", "pre-registered", "market_clock.t_jump",
     lambda t: t["pre_share"].notna()),
    ("H11", "Bought before the move", "2", "gate",
     "Share of the book's paying cost bought before the market clock", "pre_share >= 0.5 (Medium), >= 0.9 (High)",
     "A reaction to news is not anticipation", f"ours; cf. {INCA}, heuristic 9 (post-entry price movement)", "pre-registered",
     "tiers: pre_share", lambda t: t["pre_share"].fillna(0.0) >= 0.9),
    ("H12", "Stake before the move", "2", "gate",
     "Dollars of paying tokens bought before the clock", "pre_cost >= $5,000 (Medium), >= $25,000 (High)",
     "Small early bets are common and cheap", "ours", "pre-registered", "tiers: pre_cost",
     lambda t: t["pre_cost"].fillna(0.0) >= 25_000),
    ("H13", "Lead time", "2", "gate",
     "Hours between the cost-weighted early buys and the clock", "lead >= 24 h (High)",
     "Buying minutes before a move is indistinguishable from a fast reader", f"ours; cf. {INCA}, heuristic 8 (timing relative to resolution)",
     "pre-registered", "tiers: lead_hours", lambda t: t["lead_hours"].fillna(0.0) >= 24),
    ("H14", "Won", "2", "gate",
     "The book covered its cost (end mode), or actually made money when it sold before the end (peak mode)",
     "realized payoff >= cost", "A wrong bet is not evidence of knowledge", f"ours; cf. {INCA}, heuristic 5 (profit-loss balance)",
     "pre-registered (2026-10-29; peak wording applied 2026-10-30)", "books.won_payoff, trading_pnl_usd",
     lambda t: t["won"].astype("boolean").fillna(False).astype(bool)),
    ("H15", "Public clock", "2", "gate",
     "A public signal (tier 1 or 2 in public_clock.csv; for the #1 searched event the time is read from the tape) came before the book's first paying buy", "first buy >= public clock",
     "Trading on a public leak is not insider trading", "ours", "pre-registered", "public_clock.csv",
     lambda t: t["after_public_clock"].astype(bool)),
    ("H16", "Repeat issuer books", "2", "gate",
     "Organization-decided books bought 90%+ before the move that won", ">= 3 books (Medium without the stake)",
     "One early win can be luck; several from the same pattern are not", "ours", "pre-registered", "tiers: n_issuer_books",
     lambda t: t["n_issuer_books"] >= 3),
    ("H17", "Upside before the move", "2", "gate (changed after the first run)",
     "What the early buys stood to gain if right: shares minus cost", "pre_upside >= the stake threshold",
     "A 97-cent NO bought early gains 3%; crowds buying near-certainties are not informed", "ours",
     "added after the first run", "tiers: pre_upside",
     lambda t: t["pre_upside"].fillna(0.0) >= 25_000),
    ("H18", "Liquidity provider (rebates)", "2", "gate",
     "The wallet received at least one maker rebate, or carries the market-maker tag", ">= 1 MAKER_REBATE row",
     "Professional flow, not a view", "ours", "pre-registered; coverage completed 2026-10-30", "tiers: liquidity_provider",
     lambda t: t["liquidity_provider"].astype(bool)),
    ("H19", "Breadth", "profile", "reported",
     "Lifetime distinct markets traded", "<= 10 markets (Inca's filter); reported, not a gate here",
     "A wallet in thousands of markets wins some long shots by chance", f"{INCA} (universe filter)", "pre-registered (reported)",
     "profile_leads.lifetime_markets", None),
    ("H20", "Fresh wallet", "profile", "reported",
     "Hours from the wallet's first activity to its first bet in the event", "reported", "Insiders often open a wallet for one bet",
     f"{INCA}, heuristic 6 (temporal: wallet creation and first bet)", "reported, weak on its own (2 of 24 fresh wallets won)",
     "profile_leads.first_activity", None),
    ("H21", "Funding trace", "profile", "reported",
     "Shared funders, withdrawal addresses or bridge routes between flagged wallets", "any shared address (artefacts removed)",
     "Clusters of fresh winners may be one person", "ours (money trace; Axiom cluster test)", "reported",
     "phase2/money_trace.py, axiom_trace.py", None),
    ("H22", "Track record", "profile", "reported",
     "Wins across a wallet's directional books against the wins its prices implied", "Poisson-binomial p < 0.01",
     "Consistent beating of the odds across events", "ours", "reported", "track_record.py", None),
]


def stage1_frame(placebo):
    books = signals.load_books(C.BOOKS / "books.parquet")
    keep = set(pd.read_csv(C.POPULATION_CSV, dtype=str)["event_id"]) - load_out_of_scope()
    books = books[books["event_id"].astype(str).isin(keep) & (books["cost_usd"] >= signals.COST_FLOOR)].copy()
    mm = pd.read_csv(C.DATA / "market_makers.csv", dtype={"proxy_wallet": str})
    books["is_mm"] = books["proxy_wallet"].map(dict(zip(mm["proxy_wallet"], mm["is_mm"].astype(bool)))).fillna(False)
    books["event_id"] = books["event_id"].astype(str)
    books["control"] = books["event_id"].isin(placebo)
    return books


def rate(frame, fires, mask):
    n = int(mask.sum())
    return (int(fires[mask].sum()), n)


def main():
    placebo = load_placebo()
    s1 = stage1_frame(placebo)
    s2 = pd.read_csv(C.DATA / "tier_books.csv", dtype={"event_id": str})
    s2["control"] = s2["decider_class"].eq("public-data")
    s2["treatment"] = s2["decider_class"].eq("issuer-decided")
    s1["treatment"] = ~s1["control"]
    first = pd.read_parquet(C.BOOKS / "books.parquet", columns=["proxy_wallet", "event_id", "first_ts"])
    first["event_id"] = first["event_id"].astype(str)
    late_time = set(first.loc[(first["event_id"] == TIME_EVENT) & (first["first_ts"] >= TIME_CLOCK), "proxy_wallet"])
    rows = []
    for hid, name, stage, role, definition, threshold, why, ref, status, source, fn in H:
        row = {"id": hid, "name": name, "stage": stage, "role": role, "definition": definition, "threshold": threshold,
               "rationale": why, "reference": ref, "status": status, "computed_by": source}
        if fn is None:
            row.update({"positives_firing": "n/a (applied per wallet)", "negatives_firing": "n/a",
                        "control_rate": None, "treatment_rate": None, "control_to_treatment": None})
            rows.append(row)
            continue
        f = s1 if stage == "1" else s2
        fires = fn(f).astype(bool)
        key = list(zip(f["proxy_wallet"], f["event_id"]))
        pos = [lab for lab, k in POSITIVES.items() if k in key and bool(fires[np.array([x == k for x in key])].any())]
        n_pos = sum(1 for k in POSITIVES.values() if k in key)
        neg_keys = {lab: k for lab, k in NEGATIVES.items() if k in key}
        neg = [lab for lab, k in neg_keys.items() if bool(fires[np.array([x == k for x in key])].any())]
        tm = (f["event_id"] == TIME_EVENT) & f["proxy_wallet"].isin(late_time)
        c_k, c_n = rate(f, fires, f["control"])
        t_k, t_n = rate(f, fires, f["treatment"])
        row.update({
            "positives_firing": f"{len(pos)} of {n_pos}" + (f" ({', '.join(pos)})" if pos else ""),
            "negatives_firing": f"{len(neg)} of {len(neg_keys)}" + (f" ({', '.join(neg)})" if neg else "")
                                + f"; TIME late readers {int(fires[tm].sum())} of {int(tm.sum())}",
            "control_rate": round(c_k / c_n, 4) if c_n else None,
            "treatment_rate": round(t_k / t_n, 4) if t_n else None,
            "control_to_treatment": round((c_k / c_n) / (t_k / t_n), 2) if c_n and t_n and t_k else None,
            "books_measured": len(f)})
        rows.append(row)
    out = pd.DataFrame(rows)
    out.to_csv(C.DATA / "heuristics.csv", index=False)
    print(f"wrote {len(out)} heuristics -> {C.DATA / 'heuristics.csv'}", file=sys.stderr)


if __name__ == "__main__":
    main()
