"""Track-record test: is a wallet's record of directional books better than
the market's own prices say it should be?

One book is one wallet's net position across one event (books.py). A book is
"directional" when it has a story (coherence >= 0.8), is not riskless, risks at
least $1,000, and pays at least 1.2x if the story is right. For each such book
the market priced the chance that it covers its cost at p_breakeven
(pre-registered 2026-10-29; implied_p_best for books built before then), so
under the null hypothesis that the wallet has no information, it wins (its
payoff covers its cost) with that probability, independently across events. The number of wins is then Poisson-binomial and
the p-value is P(wins >= observed).

This is the account-level skill test of Gomez-Cram et al. (2026) restricted to
event books in organization-decided markets, with the market's price as the
null instead of a coin. Two outputs:
  data/track_record.csv           every wallet with 2+ directional books
  data/decider_repeat.csv         wallets with 2+ winning books on one decider

A low p-value says "better than the prices"; it does not say why. Professionals
with many books can earn a low p-value honestly, which is why lifetime breadth
(profile_leads.py) is read next to it.
"""
import sys

import numpy as np
import pandas as pd

import config as C
from controls import load_out_of_scope
from population import event_decider
from signals import load_books

MIN_COST = 1000
MIN_COH = 0.8
MIN_LEV = 1.2
RISKLESS = 0.90


def poisson_binomial_sf(ps, k):
    """P(X >= k) for X = sum of independent Bernoulli(ps)."""
    dist = np.zeros(len(ps) + 1)
    dist[0] = 1.0
    for p in ps:
        dist[1:] = dist[1:] * (1 - p) + dist[:-1] * p
        dist[0] *= (1 - p)
    return float(dist[k:].sum())


def directional(books, placebo_ids):
    # pre-registered 2026-10-29: the null is "the book covers its cost with the
    # priced chance p_breakeven", and a win is a payoff that covers cost. The
    # old columns are the fallback for books built before the change.
    pcol = "p_breakeven" if "p_breakeven" in books.columns else "implied_p_best"
    wcol = "won_payoff" if "won_payoff" in books.columns else "won_best"
    b = books[(books["cost_usd"] >= MIN_COST) & (books["coherence"] >= MIN_COH)
              & (books["leverage"] >= MIN_LEV) & (books["worst_leverage"] < RISKLESS)
              & books[pcol].notna()
              & ~books["event_id"].astype(str).isin(placebo_ids)].copy()
    if "breakeven_inconsistent" in b.columns:
        b = b[~b["breakeven_inconsistent"].fillna(False).astype(bool)]
    b["p"] = b[pcol].clip(0.005, 0.995)
    b["won"] = b[wcol].fillna(False).astype(bool)
    return b


def main():
    books = load_books(C.BOOKS / "books.parquet")
    keep = set(pd.read_csv(C.POPULATION_CSV, dtype=str)["event_id"]) - load_out_of_scope()
    books = books[books["event_id"].astype(str).isin(keep)]
    books["decider"] = event_decider(books["event_title"])
    placebo = pd.read_csv(C.DATA / "placebo_events.csv", dtype=str)
    placebo_ids = set(placebo["event_id"])
    b = directional(books, placebo_ids)
    print(f"directional books: {len(b):,} of {len(books):,} across {b['proxy_wallet'].nunique():,} wallets", file=sys.stderr)

    rows = []
    for w, g in b.groupby("proxy_wallet"):
        if len(g) < 2:
            continue
        k = int(g["won"].sum())
        rows.append({
            "proxy_wallet": w, "books": len(g), "wins": k,
            "expected_wins": round(float(g["p"].sum()), 3),
            "p_value": poisson_binomial_sf(g["p"].to_numpy(), k),
            "cost_usd": round(float(g["cost_usd"].sum()), 0),
            "realized_pnl_usd": round(float(g["realized_pnl_usd"].sum()), 0),
            "mean_p_breakeven": round(float(g["p"].mean()), 3),
            "deciders": "; ".join(sorted(g["decider"].dropna().astype(str).unique())),
            "won_events": "; ".join(g.loc[g["won"], "event_title"].astype(str).str[:50]),
        })
    tr = pd.DataFrame(rows).sort_values("p_value")
    tr.to_csv(C.DATA / "track_record.csv", index=False)

    # Same decider, repeat winner: the Google wallet's shape (Year in Search
    # plus Gemini) generalised.
    w = b[b["won"]]
    rep = (w.groupby(["proxy_wallet", "decider"])
             .agg(wins=("event_id", "nunique"), cost_usd=("cost_usd", "sum"),
                  pnl_usd=("realized_pnl_usd", "sum"), mean_p=("p", "mean"),
                  events=("event_title", lambda s: "; ".join(s.astype(str).str[:45])))
             .reset_index())
    tries = b.groupby(["proxy_wallet", "decider"])["event_id"].nunique().rename("books").reset_index()
    rep = rep.merge(tries, on=["proxy_wallet", "decider"])
    rep = rep[rep["wins"] >= 2].sort_values(["wins", "pnl_usd"], ascending=False)
    rep.to_csv(C.DATA / "decider_repeat.csv", index=False)

    n = len(tr)
    print(f"wallets with 2+ directional books: {n:,}", file=sys.stderr)
    print(f"  p < 0.01: {(tr.p_value < 0.01).sum()}  p < 0.001: {(tr.p_value < 0.001).sum()}  "
          f"(about {n*0.01:.0f} and {n*0.001:.1f} expected by chance if prices were fair and books independent)", file=sys.stderr)
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 60)
    print(tr.head(30).drop(columns=["won_events"]).to_string(index=False), file=sys.stderr)
    print("\nsame-decider repeat winners:", file=sys.stderr)
    print(rep.head(30).to_string(index=False), file=sys.stderr)


if __name__ == "__main__":
    main()
