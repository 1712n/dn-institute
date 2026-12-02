"""Explainable signals on event-level books, and a transparent score.

What the Google-event test showed (first stage, Google events): the adjudicated wallet
was 1st of 10,892 by capital, 3rd by edge, but 9,314th by coherence alone and
5,693rd by leverage alone, because tiny lottery books are perfectly coherent
and absurdly levered. Size, coherence and odds-against identify it only
together. So the score is a product, not a sum, and every factor is printed.

Pre-outcome signals per (wallet, event), all from books.parquet:
  size      log10(cost_usd / 1,000), floored at 0        (0 at $1k, 3 at $1M)
  coherence share of cost that pays under the best hypothesis (0..1)
  odds      1 - p_breakeven: the market's disbelief that the book covers its
            cost (0..1; pre-registered 2026-10-29, see odds_from for the
            older definitions kept as sensitivity rows). A missing price is
            set to 0.5 and flagged.
  asymmetry how much more than its cost the book pays if its story is
            right: (leverage - 1) / ASYM_FULL, capped at 1
  score     size * coherence * odds * asymmetry

Exclusions, applied before ranking and reported, never silent: cost below
the floor (default $5,000); riskless books; books with an inconsistent price
index; market-maker tag; placebo events.
Outcome-conditional columns (won_best, realized_pnl_usd) are carried through
for validation only and play no part in the score.
"""
import sys

import numpy as np
import pandas as pd

import config as C

COST_FLOOR = 5_000.0
ASYM_FULL = 0.25  # payoff premium over cost at which asymmetry saturates
RISKLESS_FLOOR = 0.90  # worst case returns at least this share of cost: excluded as riskless


ODDS_DEF = "breakeven"  # pre-registered primary, 2026-10-29; "peak" (old) and "effective" (a) are sensitivity rows


def load_books(path):
    """A book table in one row order, whatever order the file holds. Sums of
    floats and the order of tied books otherwise follow the file (2026-10-31:
    the same books in another file order moved tied books' ranks)."""
    return pd.read_parquet(path).sort_values(["event_id", "proxy_wallet"], ignore_index=True)


def odds_from(b, odds_def=ODDS_DEF):
    """The market's disbelief in the book's position, 0..1.
    breakeven: 1 - p_breakeven, the priced chance the book covers its cost
               (books.py); books whose price index is inconsistent are
               excluded by the caller, not silently scored
    peak:      1 - implied_p_best, the price of the peak-payoff story only
               (the definition used before 2026-10-29; mis-scores baskets)
    effective: 1 - cost / best payoff, a shape-only proxy with no prices
    Returns (odds, missing, definition actually used): books built before
    2026-10-29 have no p_breakeven column and fall back to peak, labeled so."""
    if odds_def == "breakeven" and "p_breakeven" in b.columns:
        missing = b["p_breakeven"].isna()
        odds = (1.0 - b["p_breakeven"].fillna(0.5)).clip(0.0, 1.0)
        used = "breakeven"
    elif odds_def == "effective":
        missing = b["leverage"].isna()
        odds = (1.0 - 1.0 / b["leverage"].fillna(1.0).clip(lower=1e-9)).clip(0.0, 1.0)
        used = "effective"
    else:
        missing = b["implied_p_best"].isna()
        odds = (1.0 - b["implied_p_best"].fillna(0.5)).clip(0.0, 1.0)
        used = "peak" if odds_def != "breakeven" else "peak (fallback: no p_breakeven column)"
    return odds, missing, used


def score(books, placebo=frozenset(), mm_tags=None, cost_floor=COST_FLOOR, riskless_floor=None,
          odds_def=ODDS_DEF):
    riskless_floor = RISKLESS_FLOOR if riskless_floor is None else riskless_floor
    b = books.copy()
    b["size"] = np.log10(b["cost_usd"].clip(lower=1.0) / 1_000.0).clip(lower=0.0)
    b["odds"], b["odds_missing"], used = odds_from(b, odds_def)
    b["odds_def"] = used
    # asymmetry: how much more than its cost the book pays if its story is
    # right, (leverage - 1) / ASYM_FULL, capped at 1. A book that shorts every
    # candidate at 99 cents pays about 1.05x if the leftovers win and scores
    # 0.2 here; anything paying 1.25x or more counts as full conviction. The
    # Google wallet's book paid 1.42x, the Maduro wallet's 13.4x: both 1.0.
    # Without this factor, large low-risk NO-farming books outrank real bets.
    b["asymmetry"] = ((b["leverage"].fillna(0.0) - 1.0) / ASYM_FULL).clip(lower=0.0, upper=1.0)
    b["score"] = b["size"] * b["coherence"].clip(0, 1) * b["odds"] * b["asymmetry"]
    b["excluded"] = ""
    b.loc[b["cost_usd"] < cost_floor, "excluded"] += "below_cost_floor;"
    # riskless books: the worst case across traded outcomes still returns at
    # least RISKLESS_FLOOR of cost. Negative-risk arbitrage (NO on every
    # candidate for less than n-1) and yield farming look like this; a
    # position on private information has a real downside if it is wrong.
    if "worst_leverage" in b.columns:
        b.loc[b["worst_leverage"].fillna(0.0) >= riskless_floor, "excluded"] += "riskless;"
    if odds_def == "breakeven" and "breakeven_inconsistent" in b.columns:
        b.loc[b["breakeven_inconsistent"].fillna(False).astype(bool), "excluded"] += "price_index_inconsistent;"
    if mm_tags:
        b.loc[b["proxy_wallet"].map(lambda w: mm_tags.get(w, False)), "excluded"] += "market_maker;"
    b.loc[b["event_id"].astype(str).isin(set(map(str, placebo))), "excluded"] += "placebo_event;"
    # equal scores go by wallet, then event: a rank never depends on row order,
    # and a position inside a tie means nothing (many books score exactly 0)
    ranked = (b[b["excluded"] == ""].sort_values(["score", "proxy_wallet", "event_id"], ascending=[False, True, True])
              .reset_index(drop=True))
    ranked["rank"] = ranked.index + 1
    return ranked, b


def main(books_path, out_path):
    books = load_books(books_path)
    from controls import load_placebo
    ranked, full = score(books, placebo=load_placebo())
    cols = ["rank", "proxy_wallet", "event_id", "event_title", "decider", "cost_usd", "n_positions", "n_fills",
            "span_days", "maker_share", "coherence", "implied_p_best", "odds_missing", "size", "odds", "score",
            "best_hypothesis", "best_payoff_usd", "edge_if_right_usd", "won_best", "realized_pnl_usd"]
    ranked[[c for c in cols if c in ranked.columns]].to_csv(out_path, index=False)
    print(f"scored {len(full)} books, ranked {len(ranked)} after exclusions, wrote {out_path}", file=sys.stderr)
    print(ranked.head(15)[["rank", "proxy_wallet", "event_title", "cost_usd", "coherence", "odds", "score", "won_best"]]
          .assign(proxy_wallet=lambda d: d["proxy_wallet"].str[:10], event_title=lambda d: d["event_title"].str[:40])
          .to_string(index=False), file=sys.stderr)
    return ranked


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else C.DATA / "books.parquet",
         sys.argv[2] if len(sys.argv) > 2 else C.DATA / "ranked.csv")
