"""Event-level books.

A single bet says little. A wallet's whole position across the outcomes of one
event says what it believes. This module turns a both-sided tape into one row
per (wallet, event) with features that need no knowledge of the outcome, plus a
few outcome-conditional columns kept separate and labeled.

Position accounting (per wallet, market, token):
  BUY adds shares at price, SELL removes shares; cost is the net USDC paid.
  A YES token on market m pays 1 per share if m resolves YES, else 0.
  A NO token pays the opposite.

Event payoff under a hypothetical winner (negative-risk events, where exactly
one market resolves YES): YES_m pays if m wins; NO_k pays for every k != m.
For events whose markets are independent (not negative-risk), each market is
its own book: hypotheticals are "YES wins" and "NO wins" per market.

Pre-outcome features per (wallet, event):
  cost_usd          net USDC committed to the book
  n_positions       number of distinct (market, token) legs held
  best_payoff_usd   payoff under the hypothetical that pays the most
  edge_if_right_usd best_payoff_usd - cost_usd
  leverage          best_payoff_usd / cost_usd
  implied_p_best    market-implied probability of that hypothetical. Negative
                    risk: the sum, over the tied hypotheses, of the wallet's
                    own entry price on that outcome (YES paid, or 1 - NO
                    paid), else the market's price around the wallet's first
                    fill in the event (0 if the market never traded). Ladders:
                    the bucket prices implied by the rungs. Independent
                    markets: the wallet's own entry price
  p_breakeven       market-priced chance the book pays at least its cost: the
                    sum of hypothesis prices (same rules as implied_p_best)
                    over hypotheses whose payoff covers cost. Option (b) of
                    phase2/preregistration-2026-10-29.md; the primary odds
                    input from 2026-10-29. For independent markets only the
                    best market's own outcome counts (breakeven_method flags
                    which rule applied; n_unpriced_breakeven counts hypotheses
                    with no price)
  coherence         share of cost sitting in legs that pay under the best
                    hypothetical (1.0 = the whole book bets one story)
  maker_share       share of this wallet's fill dollars on the maker side
  span_days         days from first to last fill in the event
  n_fills           fills
Outcome-conditional (labeled, used only for validation and for the
calibration wallets): realized_payoff_usd, realized_pnl_usd, won_best (the
actual outcome was the book's peak-payoff story) and won_payoff (realized
payoff covered cost; the pre-registered win definition from 2026-10-29).
"""
import re
import sys
from pathlib import Path

import duckdb
import pandas as pd

import config as C
from population import decider

# Hypotheses whose payoff is within this fraction of the best count as the same
# story (see event_books). 2% is wide enough to absorb dust legs and narrow
# enough that a real long position on one outcome stays unique.
TIE_TOL = 0.02


_MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                         "september", "october", "november", "december"], 1)}
_MULT = {"k": 1e3, "m": 1e6, "b": 1e9}


def _threshold(q):
    """'Over $6M committed', 'FDV above $750M', '>$2B', 'cost $1,500 or more'
    -> 6e6, 7.5e8, 2e9, 1500. None if the question is not a lower bound."""
    m = re.search(r"(?:over|above|>|greater than|more than)\s*\$?([\d,]+(?:\.\d+)?)\s*([kmb])?\b", q, re.I) \
        or re.search(r"\$([\d,]+(?:\.\d+)?)\s*([kmb])?\s*(?:\+|or more)", q, re.I)
    if not m:
        return None
    return float(m.group(1).replace(",", "")) * _MULT.get((m.group(2) or "").lower(), 1.0)


def _deadline(q, end_date):
    """'by November 22', 'by February 28, 2026', 'in 2025' -> a sortable
    date. The year, when the question omits it, comes from the market's end
    date. None if the question is not a deadline."""
    m = re.search(r"\bby\s+(january|february|march|april|may|june|july|august|september|october|november|december)"
                  r"\s+(\d{1,2})(?:,?\s*(20\d\d))?", q, re.I)
    if m:
        year = int(m.group(3)) if m.group(3) else (int(str(end_date)[:4]) if str(end_date)[:4].isdigit() else None)
        if year is None:
            return None
        return pd.Timestamp(year=year, month=_MONTHS[m.group(1).lower()], day=int(m.group(2)))
    m = re.search(r"\bin\s+(20\d\d)\b", q, re.I)
    if m:
        return pd.Timestamp(year=int(m.group(1)), month=12, day=31)
    return None


def ladder_of(pop_event):
    """For a non-negative-risk event whose markets are rungs of one quantity
    ('over $X' thresholds or 'by <date>' deadlines), return (kind, ordered
    condition ids). kind 'ge': YES iff value >= rung; 'by': YES iff the event
    happens by the rung date. None when the markets are not one ladder (word
    lists, top-5 lists, mixed questions); those stay independent markets."""
    if len(pop_event) < 2:
        return None
    th = {r["condition_id"]: _threshold(str(r["question"])) for _, r in pop_event.iterrows()}
    if all(v is not None for v in th.values()) and len(set(th.values())) == len(th):
        return "ge", [c for c, _ in sorted(th.items(), key=lambda kv: kv[1])]
    dl = {r["condition_id"]: _deadline(str(r["question"]), r.get("end_date")) for _, r in pop_event.iterrows()}
    if all(v is not None for v in dl.values()) and len(set(dl.values())) == len(dl):
        return "by", [c for c, _ in sorted(dl.items(), key=lambda kv: kv[1])]
    return None


# The committed copy of the tapes packs the per-market files into a few parts
# (package.py): the same rows without the name and pseudonym columns, each
# market in its own row group, with tape_row giving the collected row order.
PACKED_TAPES = "tapes_part_*.parquet"


def load_tapes(con, condition_ids):
    """The tape rows of these markets, market by market in the order given, each
    market's rows in collected order. Reads one Parquet file per market as
    collected, or the packed parts where those are what the tape folder holds."""
    tapes = C.need_dir(C.TAPES, "tape")
    parts = sorted(tapes.glob(PACKED_TAPES))
    if parts:
        ids = [str(c) for c in condition_ids]
        if not ids:
            return pd.DataFrame()
        bad = [c for c in ids if not re.fullmatch(r"0x[0-9a-fA-F]{64}", c)]
        if bad:
            raise SystemExit(f"unexpected condition id {bad[0]!r}")
        idl = ",".join(f"'{c}'" for c in ids)
        q = ("SELECT * EXCLUDE (tape_row) FROM read_parquet([" + ",".join(f"'{p.as_posix()}'" for p in parts)
             + f"]) WHERE condition_id IN ({idl}) ORDER BY list_position([{idl}], condition_id), tape_row")
        return con.execute(q).df()
    files = [str(tapes / f"{c}.parquet") for c in condition_ids if (tapes / f"{c}.parquet").exists()]
    if not files:
        return pd.DataFrame()
    q = "SELECT * FROM read_parquet([" + ",".join(f"'{f}'" for f in files) + "])"
    return con.execute(q).df()


def correct_fee_rows(tape):
    """Undo the Data API's fee double count (phase2/phantom-fill-check-2026-10-29.md,
    pre-registration §5). In fee-charging markets, 11 March to 28 April 2026, a
    taker BUY row carries gross shares minus twice the fee at the order price;
    on chain the fee is taken once and the taker paid what the maker legs
    imply. The rule is self-selecting: a transaction-market group with one
    taker BUY whose maker shares exceed the taker's by more than 0.1% + 0.01.
    Fix: taker shares = taker + half the gap; taker cost = the maker-implied
    cash. Taker SELL rows are left alone (their fee is a reported bound).
    Returns the corrected tape and the number of rows changed."""
    t = tape.reset_index(drop=True)
    key = t["transaction_hash"].str.lower() + "|" + t["condition_id"]
    tk = t[t["is_taker"].astype(bool)]
    one_taker = tk.groupby(key[tk.index]).size()
    one_taker = set(one_taker[one_taker == 1].index)
    tk = tk[key[tk.index].isin(one_taker) & (tk["side"] == "BUY")]
    if tk.empty:
        return t, 0
    mk = t[~t["is_taker"].astype(bool) & key.isin(set(key[tk.index]))].copy()
    mk["k"] = key[mk.index]
    tk_tok = dict(zip(key[tk.index], tk["token_id"]))
    mk["same"] = mk["token_id"] == mk["k"].map(tk_tok)
    mk["cash"] = (mk["size"] * mk["price"]).where(mk["same"], mk["size"] * (1.0 - mk["price"]))
    g = mk.groupby("k").agg(msh=("size", "sum"), implied=("cash", "sum"))
    tk = tk.assign(k=key[tk.index]).join(g, on="k")
    short = tk[tk["msh"] > tk["size"] * 1.001 + 0.01]
    if short.empty:
        return t, 0
    sh_fix = short["size"] + (short["msh"] - short["size"]) / 2.0
    t.loc[short.index, "size"] = sh_fix
    t.loc[short.index, "price"] = short["implied"] / sh_fix
    return t, int(len(short))


def positions(tape):
    """Net shares and net cost per (wallet, condition, token)."""
    t = tape.copy()
    t["signed_shares"] = t["size"].where(t["side"] == "BUY", -t["size"])
    t["signed_cost"] = (t["size"] * t["price"]).where(t["side"] == "BUY", -(t["size"] * t["price"]))
    t["usd"] = t["size"] * t["price"]
    t["maker_usd"] = t["usd"].where(~t["is_taker"].astype(bool), 0.0)
    g = t.groupby(["proxy_wallet", "condition_id", "token_id"], as_index=False).agg(
        shares=("signed_shares", "sum"),
        cost=("signed_cost", "sum"),
        gross_usd=("usd", "sum"),
        maker_usd=("maker_usd", "sum"),
        fills=("size", "size"),
        first_ts=("timestamp", "min"),
        last_ts=("timestamp", "max"),
        vwap=("price", lambda s: 0.0),  # placeholder, filled below
    )
    # volume-weighted average entry price on BUY fills only
    b = t[t["side"] == "BUY"].copy()
    b["pxs"] = b["price"] * b["size"]
    bs = b.groupby(["proxy_wallet", "condition_id", "token_id"], as_index=False).agg(pxs=("pxs", "sum"), sz=("size", "sum"))
    bs["vwap_buy"] = bs["pxs"] / bs["sz"].where(bs["sz"] > 0)
    buys = bs[["proxy_wallet", "condition_id", "token_id", "vwap_buy"]]
    g = g.drop(columns=["vwap"]).merge(buys, on=["proxy_wallet", "condition_id", "token_id"], how="left")
    return g


class PriceIndex:
    """Daily trade-weighted YES price per market, built once per event from the
    whole tape (every wallet). Lookup widens from the same day to +-7 and +-30
    days, then falls back to the market's overall VWAP. Used when a wallet never
    traded the market its book bets on, so it has no entry price of its own."""

    def __init__(self, tape, pop_event):
        yes_tok = dict(zip(pop_event["condition_id"], pop_event["token_yes"]))
        t = tape[["condition_id", "token_id", "price", "size", "timestamp"]].copy()
        t["yes_px"] = t["price"].where(t["token_id"] == t["condition_id"].map(yes_tok), 1.0 - t["price"])
        t["day"] = t["timestamp"] // 86400
        t["pxs"] = t["yes_px"] * t["size"]
        d = t.groupby(["condition_id", "day"], as_index=False).agg(pxs=("pxs", "sum"), sz=("size", "sum"))
        d["vwap"] = d["pxs"] / d["sz"].where(d["sz"] > 0)
        self.daily = {c: dict(zip(g["day"], g["vwap"])) for c, g in d.groupby("condition_id")}
        o = t.groupby("condition_id").agg(pxs=("pxs", "sum"), sz=("size", "sum"))
        self.overall = (o["pxs"] / o["sz"].where(o["sz"] > 0)).to_dict()

    def near(self, condition_id, ts):
        days = self.daily.get(condition_id)
        if not days:
            return float("nan")
        d0 = ts // 86400
        for radius in (0, 1, 7, 30):
            hits = [days[k] for k in range(d0 - radius, d0 + radius + 1) if k in days]
            if hits:
                return float(sum(hits) / len(hits))
        return float(self.overall.get(condition_id, float("nan")))


def event_books(pos, pop_event, tape=None, ladder=None):
    """pos: positions for one event; pop_event: population rows for that event;
    tape: the event's fills, used only for the market-price fallback;
    ladder: (kind, ordered condition ids) from ladder_of, or None."""
    is_yes = {}
    for _, r in pop_event.iterrows():
        is_yes[r["token_yes"]] = (r["condition_id"], True)
        is_yes[r["token_no"]] = (r["condition_id"], False)
    pos = pos[pos["token_id"].isin(is_yes)].copy()
    if pos.empty:
        return pd.DataFrame()
    pos["is_yes"] = pos["token_id"].map(lambda t: is_yes[t][1])
    neg_risk = bool(pop_event["neg_risk"].iloc[0]) if "neg_risk" in pop_event else False
    markets = pop_event["condition_id"].tolist()
    winners = {}
    for _, r in pop_event.iterrows():
        wi = r["winner_index"]
        winners[r["condition_id"]] = (float(wi) == 0.0) if pd.notna(wi) and str(wi) != "" else None
    prices = PriceIndex(tape, pop_event) if tape is not None else None
    traded_markets = [m for m in markets if tape is None or m in set(tape["condition_id"].unique())]
    if not traded_markets:
        return pd.DataFrame()

    rows = []
    for w, pw in pos.groupby("proxy_wallet"):
        held = pw[pw["shares"] > 1e-6]
        if held.empty:
            continue
        cost = float(held["cost"].sum())
        if cost <= 0:
            continue

        def payoff(hypo_yes):  # hypo_yes: dict condition -> True/False
            pay = 0.0
            for _, leg in held.iterrows():
                y = hypo_yes.get(leg["condition_id"])
                if y is None:
                    continue
                pays = (leg["is_yes"] and y) or ((not leg["is_yes"]) and (not y))
                if pays:
                    pay += leg["shares"]
            return pay

        if ladder:
            # a ladder is one quantity: the hypotheses are the buckets between
            # rungs, and a rung pays YES in every bucket on its side. Bucket k
            # for 'ge' means rungs 1..k resolve YES; for 'by', rungs k..n do.
            kind, rungs = ladder
            n_r = len(rungs)
            ks = range(0, n_r + 1) if kind == "ge" else range(1, n_r + 2)
            hypos = {f"bucket{k}": {c: ((i + 1) <= k if kind == "ge" else (i + 1) >= k) for i, c in enumerate(rungs)}
                     for k in ks}
        elif neg_risk:
            # only outcomes that ever traded are hypotheses: a placeholder
            # market with no book was never something a wallet could bet on,
            # and letting it be the "story" rewards shorting every real
            # candidate at 99 cents as if it were a long shot
            hypos = {m: {k: (k == m) for k in markets} for m in traded_markets}
        else:
            # independent markets: evaluate each market's own two hypotheticals
            hypos = {}
            for m in held["condition_id"].unique():
                hypos[m + "|YES"] = {m: True}
                hypos[m + "|NO"] = {m: False}
        pays = {h: payoff(hy) for h, hy in hypos.items()}
        if not pays:
            continue
        best = max(pays, key=pays.get)
        best_pay = pays[best]
        best_hypo = hypos[best]
        # worst case across traded outcomes: a book whose worst case still
        # returns its cost cannot lose and is arbitrage or yield farming, not
        # a position on private information
        worst_pay = min(pays.values())
        # every hypothesis that pays within 2% of the best: a book that shorts
        # favorites pays the same under every unshorted outcome, and a $5
        # token of one obscure candidate must not turn that into a 0.1% story.
        # The story is "one of these"; its probability is their sum.
        tied = [h for h, p in pays.items() if p >= best_pay * (1.0 - TIE_TOL)]
        legs_pay = held.apply(lambda l: ((l["is_yes"] and best_hypo.get(l["condition_id"]) is True)
                                         or ((not l["is_yes"]) and best_hypo.get(l["condition_id"]) is False)), axis=1)
        coherence = float(held.loc[legs_pay, "cost"].sum() / cost) if cost else 0.0
        coherence = min(1.0, max(0.0, coherence))  # sells can push the raw ratio a hair past 1
        # share of cost in markets where the wallet holds both YES and NO:
        # liquidity providers carry inventory on both sides, bettors do not
        both = held.groupby("condition_id")["is_yes"].nunique()
        two_sided_markets = set(both[both >= 2].index)
        two_sided_share = float(held[held["condition_id"].isin(two_sided_markets)]["cost"].sum() / cost) if cost else 0.0

        # implied probability of the best hypothetical at this wallet's entries:
        # for negative-risk, the wallet's own YES vwap on the best market if it
        # bought YES there, else 1 - vwap of NO it bought there, else NaN.
        n_unpriced = 0
        n_nan_rungs = 0
        if ladder:
            # P(bucket) from the rung prices around the wallet's first fill,
            # all from one price index so the differences are consistent:
            # 'ge': P(k) = p_k - p_(k+1); 'by': P(k) = p_k - p_(k-1)
            kind, rungs = ladder
            t0 = int(pw["first_ts"].min())
            px = [prices.near(c, t0) if prices is not None else float("nan") for c in rungs]
            n_nan_rungs = sum(1 for p_ in px if p_ != p_)  # rungs that never traded, priced 0 below
            px = [0.0 if p_ != p_ else min(1.0, max(0.0, p_)) for p_ in px]
            if kind == "ge":
                ext = [1.0] + px + [0.0]
                pb = {f"bucket{k}": max(0.0, ext[k] - ext[k + 1]) for k in range(0, len(rungs) + 1)}
            else:
                ext = [0.0] + px + [1.0]
                pb = {f"bucket{k}": max(0.0, ext[k] - ext[k - 1]) for k in range(1, len(rungs) + 2)}
            implied = min(1.0, sum(pb[h] for h in tied))
        elif neg_risk:
            # implied probability of the book's story = sum over the tied
            # hypotheses of each outcome's YES price: the wallet's own entry
            # price where it traded that market, else the market's price
            # around the wallet's first fill in the event
            implied = 0.0
            t0 = int(pw["first_ts"].min())
            for bm in tied:
                leg_yes = held[(held["condition_id"] == bm) & (held["is_yes"])]
                leg_no = held[(held["condition_id"] == bm) & (~held["is_yes"])]
                if len(leg_yes) and pd.notna(leg_yes["vwap_buy"].iloc[0]):
                    p_h = float(leg_yes["vwap_buy"].iloc[0])
                elif len(leg_no) and pd.notna(leg_no["vwap_buy"].iloc[0]):
                    p_h = 1.0 - float(leg_no["vwap_buy"].iloc[0])
                elif prices is not None:
                    p_h = prices.near(bm, t0)
                    if p_h != p_h:  # market never traded: priced as dead
                        p_h, n_unpriced = 0.0, n_unpriced + 1
                else:
                    p_h = float("nan")
                implied += p_h
            implied = min(1.0, implied) if implied == implied else float("nan")
        else:
            m, side = best.split("|")
            leg = held[(held["condition_id"] == m) & (held["is_yes"] == (side == "YES"))]
            implied = float(leg["vwap_buy"].iloc[0]) if len(leg) and pd.notna(leg["vwap_buy"].iloc[0]) else float("nan")

        # outcome-conditional
        real_hypo = {k: v for k, v in winners.items() if v is not None}
        realized = payoff(real_hypo) if real_hypo else float("nan")
        won_best = None
        if real_hypo:
            if ladder:
                actual = next((h for h, hy in hypos.items()
                               if all(hy[c] == real_hypo.get(c, hy[c]) for c in hy)), None)
                won_best = (actual in tied) if actual else None
            elif neg_risk:
                actual = next((k for k, v in real_hypo.items() if v), None)
                won_best = (actual in tied) if actual else None
            else:
                m, side = best.split("|")
                if m in real_hypo:
                    won_best = (real_hypo[m] == (side == "YES"))

        # option (b), pre-registered 2026-10-29 (phase2/preregistration-2026-10-29.md):
        # p_breakeven is the market-priced chance that the book pays at least
        # its cost, summed over the hypotheses whose payoff covers cost, each
        # priced by the same rules implied_p_best uses for the tied set. The
        # old definition read the peak-payoff bucket alone, which scored a
        # near-favorite basket as a long shot.
        t0 = int(pw["first_ts"].min())

        def price_of(h):
            if ladder:
                return pb.get(h, 0.0)
            if neg_risk:
                leg_yes = held[(held["condition_id"] == h) & (held["is_yes"])]
                leg_no = held[(held["condition_id"] == h) & (~held["is_yes"])]
                if len(leg_yes) and pd.notna(leg_yes["vwap_buy"].iloc[0]):
                    return float(leg_yes["vwap_buy"].iloc[0])
                if len(leg_no) and pd.notna(leg_no["vwap_buy"].iloc[0]):
                    return 1.0 - float(leg_no["vwap_buy"].iloc[0])
                if prices is not None:
                    p_h = prices.near(h, t0)
                    return p_h if p_h == p_h else None
                return None
            m, side = h.split("|")
            leg = held[(held["condition_id"] == m) & (held["is_yes"] == (side == "YES"))]
            other = held[(held["condition_id"] == m) & (held["is_yes"] != (side == "YES"))]
            if len(leg) and pd.notna(leg["vwap_buy"].iloc[0]):
                return float(leg["vwap_buy"].iloc[0])
            if len(other) and pd.notna(other["vwap_buy"].iloc[0]):
                return 1.0 - float(other["vwap_buy"].iloc[0])
            if prices is not None:
                p_h = prices.near(m, t0)
                if p_h == p_h:
                    return p_h if side == "YES" else 1.0 - p_h
            return None

        breakeven = [h for h, p in pays.items() if p >= cost]
        if ladder or neg_risk:
            # buckets and neg-risk winners are mutually exclusive: sum them
            priced = [price_of(h) for h in breakeven]
            n_unpriced_be = n_nan_rungs if ladder else sum(1 for p_ in priced if p_ is None)
            p_be = min(1.0, sum(p_ for p_ in priced if p_ is not None))
            be_method = "ladder" if ladder else "neg_risk"
        else:
            # independent markets: hypotheses of different markets are not
            # exclusive, so they cannot be summed. The best market's own
            # outcome must cover the whole cost; a multi-market book whose
            # legs only break even together is scored 0 and flagged
            if pays[best] >= cost:
                p_best_h = price_of(best)
                n_unpriced_be = 1 if p_best_h is None else 0
                p_be = min(1.0, p_best_h or 0.0)
            else:
                n_unpriced_be, p_be = 0, 0.0
            be_method = "independent"
        won_payoff = (realized >= cost) if realized == realized else None
        # a market cannot price a payoff of more than 1.1x cost at 99% or
        # above; when the index says so, a rung or outcome price is stale or
        # missing. Flagged, not silently scored.
        be_inconsistent = bool(p_be >= 0.99 and best_pay > 1.1 * cost)

        rows.append({
            "proxy_wallet": w,
            "event_id": pop_event["event_id"].iloc[0],
            "neg_risk": neg_risk,
            "cost_usd": cost,
            "gross_usd": float(pw["gross_usd"].sum()),
            "n_positions": int(len(held)),
            "n_fills": int(pw["fills"].sum()),
            "best_hypothesis": best,
            "n_tied_hypotheses": len(tied),
            "n_unpriced_hypotheses": n_unpriced,
            "best_payoff_usd": best_pay,
            "edge_if_right_usd": best_pay - cost,
            "leverage": best_pay / cost if cost else float("nan"),
            "worst_payoff_usd": worst_pay,
            "worst_leverage": worst_pay / cost if cost else float("nan"),
            "implied_p_best": implied,
            "p_breakeven": p_be,
            "n_breakeven_hypotheses": len(breakeven),
            "n_unpriced_breakeven": n_unpriced_be,
            "breakeven_method": be_method,
            "breakeven_inconsistent": be_inconsistent,
            "coherence": coherence,
            "maker_share": float(pw["maker_usd"].sum() / pw["gross_usd"].sum()) if pw["gross_usd"].sum() else 0.0,
            "two_sided_share": two_sided_share,
            "span_days": float((pw["last_ts"].max() - pw["first_ts"].min()) / 86400.0),
            "first_ts": int(pw["first_ts"].min()),
            "last_ts": int(pw["last_ts"].max()),
            "realized_payoff_usd": realized,
            "realized_pnl_usd": realized - cost if realized == realized else float("nan"),
            "won_best": won_best,
            "won_payoff": won_payoff,
            "ladder": ladder[0] if ladder else "",
        })
    return pd.DataFrame(rows)


def peak_tape(tape):
    """Each wallet's fills up to the moment its net cost in the event peaked.
    A wallet that buys on private information and sells before resolution
    (the P2P Protocol team account sold three minutes after its own
    disclosure) holds nothing at the end and has no end-state book; its book
    at peak exposure is what it believed while it held."""
    t = tape.sort_values(["timestamp", "transaction_hash"]).reset_index(drop=True)
    sc = (t["size"] * t["price"]).where(t["side"] == "BUY", -(t["size"] * t["price"]))
    cum = sc.groupby(t["proxy_wallet"]).cumsum()
    peak_idx = cum.groupby(t["proxy_wallet"]).idxmax()
    peak_ts = t.loc[peak_idx.values, ["proxy_wallet", "timestamp"]]
    peak_ts = dict(zip(peak_ts["proxy_wallet"], peak_ts["timestamp"]))
    return t[t["timestamp"] <= t["proxy_wallet"].map(peak_ts)]


def trading_pnl(tape, pop_event):
    """Actual profit per wallet: sells minus buys plus the resolution value of
    what it still held. The same whichever mode built the book."""
    pays = set(pop_event.loc[pop_event["winner"] == "Yes", "token_yes"]) | \
        set(pop_event.loc[pop_event["winner"] == "No", "token_no"])
    pos = positions(tape)
    pos["value"] = pos["shares"].clip(lower=0.0).where(pos["token_id"].isin(pays), 0.0)
    g = pos.groupby("proxy_wallet").agg(value=("value", "sum"), cost=("cost", "sum"))
    return (g["value"] - g["cost"]).to_dict()


def run(event_ids=None, out_path=None, pop_path=None, mode="end", clip_start=None, fee_fix=True):
    """mode: end (positions at resolution) or peak (at peak exposure).
    clip_start: epoch seconds; fills before it are dropped (the window-clipped
    variant of pre-registration §4). fee_fix: apply correct_fee_rows."""
    pop = pd.read_csv(pop_path or C.POPULATION_CSV,
                      dtype={"condition_id": str, "token_yes": str, "token_no": str,
                             "event_id": str, "market_id": str})
    if "neg_risk" in pop.columns:
        pop["neg_risk"] = pop["neg_risk"].astype(str).str.lower().eq("true")
    if event_ids:
        pop = pop[pop["event_id"].isin([str(e) for e in event_ids])]
    con = duckdb.connect()
    out = []
    n_fee_rows = 0
    for eid, pe in pop.groupby("event_id"):
        tape = load_tapes(con, pe["condition_id"].dropna().tolist())
        if tape.empty:
            continue
        if fee_fix:
            tape, n_fixed = correct_fee_rows(tape)
            n_fee_rows += n_fixed
        if clip_start is not None:
            tape = tape[tape["timestamp"] >= int(clip_start)]
            if tape.empty:
                continue
        lad = None if bool(pe["neg_risk"].iloc[0]) else ladder_of(pe)
        pos = positions(peak_tape(tape) if mode == "peak" else tape)
        bk = event_books(pos, pe, tape=tape, ladder=lad)
        if len(bk):
            if pe["winner"].notna().any():
                bk["trading_pnl_usd"] = bk["proxy_wallet"].map(trading_pnl(tape, pe))
            bk["event_title"] = pe["event_title"].iloc[0]
            bk["decider"] = decider(pe["event_title"].iloc[0] or "")
            out.append(bk)
        print(f"event {eid} {pe['event_title'].iloc[0][:50]!r}: wallets={len(bk)} fills={len(tape)}", file=sys.stderr)
    books = pd.concat(out, ignore_index=True) if out else pd.DataFrame()
    out_path = Path(out_path) if out_path else C.DATA / "books.parquet"
    if len(books):
        books["mode"] = mode + ("_clipped" if clip_start is not None else "")
        books.to_parquet(out_path, index=False)
        print(f"wrote {out_path} rows={len(books)} fee_rows_corrected={n_fee_rows} "
              f"clip_start={clip_start}", file=sys.stderr)
    return books


if __name__ == "__main__":
    args = sys.argv[1:]
    mode = "end"
    if args and args[0] in ("--peak", "--end"):
        mode, args = args[0][2:], args[1:]
    run(args or None, mode=mode)
