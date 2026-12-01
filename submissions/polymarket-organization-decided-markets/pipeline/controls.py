"""False-positive controls for the event-book screen.

Every signal in signals.py must survive these before it is reported.

1. Placebo events. Markets decided by a public data release with no private
   lead time (a leaderboard flip, a market-cap ranking, a public vote count).
   A signal that fires as often on these as on the study events is measuring
   something other than private information. Placebo membership is declared in
   data/placebo_events.csv (event_id, reason) and committed.

2. Ordinary-day base rate. For each event, the same book features are computed
   on a shifted window that ends 7 days before the resolution. A wallet whose
   book looks the same a week early is a conviction trader, not a late insider.

3. Ladder collapse. Date and threshold ladders ("by Nov 15", "by Nov 22",
   "over $1B", "over $2B") are one prediction, not several. Positions across a
   ladder are collapsed to a single implied belief before scoring, and a wallet
   that bet several rungs and won one is scored on the whole ladder.

4. Market-maker exclusion. Wallets whose inventory is near-symmetric across
   both outcomes of a market (|net YES shares - net NO shares| small relative
   to gross) and whose maker share is very high are liquidity providers. They
   are tagged and reported separately, never dropped silently.

5. Public-clock test. The first public signal for each event is committed in
   data/public_clock.csv (event_id, first_public_utc, source_url, tier). A buy
   after that timestamp is not informed trading whatever its size.
"""
import pandas as pd

import config as C


def load_placebo():
    p = C.DATA / "placebo_events.csv"
    return set(pd.read_csv(p, dtype=str)["event_id"]) if p.exists() else set()


PLACEBO_REASONS = {
    "Public ranking (LMArena model leaderboard)": "decided by a continuously public leaderboard; no private lead time",
    "Public ranking (market capitalisation)": "decided by public market prices at a fixed time",
    "Public ranking (wealth index)": "decided by a public wealth index",
    "Price level (exclude)": "price-level market, out of scope",
    "Novelty (exclude)": "novelty market, out of scope",
    "Nobody (dormant coins)": "no decider; dormant-coin movement",
}


def build_placebo(population):
    """Write data/placebo_events.csv from the population's decider labels:
    every event whose decider is a public-data or no-decider category above.
    The 95-event list was compiled by hand from the same categories; this
    makes it reproducible for any population."""
    from population import decider
    # placebo status belongs to the event, so classify on the event title alone:
    # per-market labels use the question too, and "Will Google have the best AI
    # model" is labeled Google although the event is a public leaderboard
    pe = population.groupby("event_id").agg(event_title=("event_title", "first"),
                                            markets=("condition_id", "size")).reset_index()
    pe["decider"] = pe["event_title"].fillna("").map(decider)
    if C.LABEL_SET == "final":
        # final label set (config.py, 2026-10-30): every public-data label is a
        # control; out-of-scope events are listed apart and are neither ranked
        # nor counted as controls
        from population import decider_class
        pe["class"] = pe["decider"].map(decider_class)
        oos = pe[pe["class"] == "out-of-scope"]
        oos[["event_id", "event_title", "decider", "markets"]].to_csv(C.DATA / "out_of_scope_events.csv", index=False)
        pe = pe[pe["class"] == "public-data"].copy()
        pe["reason"] = pe["decider"].map(PLACEBO_REASONS).fillna(
            "public data: the outcome was observable while the market ran (the plan of 2026-10-29)")
    else:
        pe = pe[pe["decider"].isin(PLACEBO_REASONS)].copy()
        pe["reason"] = pe["decider"].map(PLACEBO_REASONS)
    pe[["event_id", "event_title", "decider", "markets", "reason"]].to_csv(C.DATA / "placebo_events.csv", index=False)
    return pe


def load_out_of_scope():
    """Event ids labeled out of scope (final label set only): not ranked, not
    tiered, not controls. Empty under the provisional labels."""
    p = C.DATA / "out_of_scope_events.csv"
    if C.LABEL_SET != "final" or not p.exists():
        return set()
    return set(pd.read_csv(p, dtype=str)["event_id"])


def load_public_clock():
    p = C.DATA / "public_clock.csv"
    if not p.exists():
        return {}
    df = pd.read_csv(p, dtype=str)
    out = {}
    for _, r in df.iterrows():
        eid, t = r.get("event_id"), r.get("first_public_utc")
        if not isinstance(eid, str) or not eid.strip() or not isinstance(t, str) or not t.strip():
            continue  # unknown clocks stay rows in the file but do not apply
        ts = pd.Timestamp(t)
        if pd.isna(ts):
            continue
        out[eid.strip()] = ts.timestamp()
    return out


def tag_market_makers(books, maker_min=0.8, two_sided_min=0.5):
    """books: books.parquet rows. A wallet is tagged a liquidity provider when,
    across its event books weighted by cost, at least maker_min of its fill
    dollars were resting orders and at least two_sided_min of its cost sits in
    markets where it holds both YES and NO. Returns wallet -> bool and the
    per-wallet table so the tag can be audited."""
    b = books[["proxy_wallet", "cost_usd", "maker_share", "two_sided_share"]].copy()
    b["w"] = b["cost_usd"].clip(lower=0.0)
    b["mw"] = b["maker_share"] * b["w"]
    b["tw"] = b["two_sided_share"] * b["w"]
    g = b.groupby("proxy_wallet").agg(mw=("mw", "sum"), tw=("tw", "sum"), w=("w", "sum"), events=("w", "size"))
    g["maker_share"] = (g["mw"] / g["w"].where(g["w"] > 0)).fillna(0.0)
    g["two_sided_share"] = (g["tw"] / g["w"].where(g["w"] > 0)).fillna(0.0)
    g["cost_usd"] = g["w"]
    g["is_mm"] = (g["maker_share"] >= maker_min) & (g["two_sided_share"] >= two_sided_min)
    g = g[["maker_share", "two_sided_share", "events", "cost_usd", "is_mm"]]
    return g["is_mm"].to_dict(), g.reset_index()


def collapse_ladders(population):
    """Return a mapping condition_id -> ladder_id. Markets in the same event
    whose questions differ only by a date or a threshold share a ladder."""
    import re
    lad = {}
    for eid, pe in population.groupby("event_id"):
        for _, r in pe.iterrows():
            q = str(r["question"])
            stem = re.sub(r"(\$?[\d,\.]+\s*[BMK]?|january|february|march|april|may|june|july|august|"
                         r"september|october|november|december|\d{1,2}(st|nd|rd|th)?|20\d\d)", "#", q, flags=re.I)
            lad[r["condition_id"]] = f"{eid}|{stem.strip().lower()}"
    return lad


def apply_public_clock(books, tapes_first_buy_ts, clock):
    """Flag books whose first buy on the best hypothesis came after the public
    clock. books: books.parquet rows; tapes_first_buy_ts: dict (wallet, event)
    -> first buy timestamp on the winning leg; clock: event_id -> epoch."""
    def after(row):
        t = tapes_first_buy_ts.get((row["proxy_wallet"], row["event_id"]))
        c = clock.get(str(row["event_id"]))
        return bool(t is not None and c is not None and t >= c)
    books = books.copy()
    books["after_public_clock"] = books.apply(after, axis=1)
    return books
