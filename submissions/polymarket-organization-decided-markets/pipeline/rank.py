"""Ranking with stated weights and a sensitivity table.

The base score in signals.py is size * coherence * odds * asymmetry. This
module exposes the exponents as weights (default 1, 1, 1, 1), ranks, and then
reports how the top-N set changes when each weight moves by +-50%, when the
asymmetry saturation, the riskless floor or the cost floor move, and under
the older odds definitions. A ranking that reshuffles under small changes is
reported as fragile, in the table, not hidden.

Outputs: data/ranked.csv (base), data/sensitivity.csv (one row per variant
with overlap of the top-20 against the base top-20 and the ranks of the
calibration wallets).
"""
import sys

import numpy as np
import pandas as pd

import config as C
from controls import load_placebo
from signals import ASYM_FULL, COST_FLOOR, ODDS_DEF, RISKLESS_FLOOR, load_books, odds_from

CALIBRATION = {
    "google_charged": "0xee50a31c3f5a7c77824b12a941a54388a2827ed6",
    "maduro_charged": "0x31a56e9e690c621ed21de08cb559e9524cdb8ed9",
}


def rank(books, w_size=1.0, w_coh=1.0, w_odds=1.0, w_asym=1.0, asym_full=ASYM_FULL,
         cost_floor=COST_FLOOR, riskless_floor=RISKLESS_FLOOR, placebo=frozenset(), mm_tags=None,
         odds_def=ODDS_DEF):
    b = books.copy()
    if "worst_leverage" in b.columns:
        b = b[b["worst_leverage"].fillna(0.0) < riskless_floor]
    if odds_def == "breakeven" and "breakeven_inconsistent" in b.columns:
        b = b[~b["breakeven_inconsistent"].fillna(False).astype(bool)]
    b["size"] = np.log10(b["cost_usd"].clip(lower=1.0) / 1_000.0).clip(lower=0.0)
    b["odds"], _, b["odds_def"] = odds_from(b, odds_def)
    b["asymmetry"] = ((b["leverage"].fillna(0.0) - 1.0) / asym_full).clip(lower=0.0, upper=1.0)
    b["score"] = (b["size"] ** w_size) * (b["coherence"].clip(0, 1) ** w_coh) * (b["odds"] ** w_odds) * (b["asymmetry"] ** w_asym)
    keep = (b["cost_usd"] >= cost_floor) & (~b["event_id"].astype(str).isin(set(map(str, placebo))))
    if mm_tags:
        keep &= ~b["proxy_wallet"].map(lambda w: mm_tags.get(w, False))
    r = b[keep].sort_values(["score", "proxy_wallet", "event_id"], ascending=[False, True, True]).reset_index(drop=True)
    r["rank"] = r.index + 1
    return r


def sensitivity(books, placebo=frozenset(), mm_tags=None, top_n=20):
    base = rank(books, placebo=placebo, mm_tags=mm_tags)
    base_top = set(base.head(top_n)["proxy_wallet"] + "|" + base.head(top_n)["event_id"].astype(str))
    variants = {
        "base": {},
        "size x1.5": {"w_size": 1.5}, "size x0.5": {"w_size": 0.5},
        "coherence x1.5": {"w_coh": 1.5}, "coherence x0.5": {"w_coh": 0.5},
        "odds x1.5": {"w_odds": 1.5}, "odds x0.5": {"w_odds": 0.5},
        "asymmetry x1.5": {"w_asym": 1.5}, "asymmetry x0.5": {"w_asym": 0.5},
        "asym saturates at 1.10x": {"asym_full": 0.10}, "asym saturates at 1.50x": {"asym_full": 0.50},
        "riskless floor 0.80": {"riskless_floor": 0.80}, "riskless floor 0.95": {"riskless_floor": 0.95},
        "riskless floor 0.75": {"riskless_floor": 0.75}, "riskless floor 0.79": {"riskless_floor": 0.79},
        "floor $10k": {"cost_floor": 10_000.0}, "floor $2.5k": {"cost_floor": 2_500.0},
        "odds: peak-payoff story (pre-2026-10-29)": {"odds_def": "peak"},
        "odds: effective price, 1 - cost/payoff": {"odds_def": "effective"},
    }
    rows = []
    for name, kw in variants.items():
        r = rank(books, placebo=placebo, mm_tags=mm_tags, **kw)
        top = set(r.head(top_n)["proxy_wallet"] + "|" + r.head(top_n)["event_id"].astype(str))
        row = {"variant": name, "qualifying": len(r), f"top{top_n}_overlap_with_base": len(top & base_top)}
        for label, addr in CALIBRATION.items():
            m = r[r["proxy_wallet"] == addr]
            row[f"rank_{label}"] = int(m["rank"].min()) if len(m) else None
        rows.append(row)
    return base, pd.DataFrame(rows)


def main(books_path):
    books = load_books(books_path)
    base, sens = sensitivity(books, placebo=load_placebo())
    base.to_csv(C.DATA / "ranked.csv", index=False)
    sens.to_csv(C.DATA / "sensitivity.csv", index=False)
    print(sens.to_string(index=False), file=sys.stderr)
    return base, sens


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else C.DATA / "books.parquet")
