"""Inca Digital's 2025 wallet filter applied to this study's shortlist.

Inca's published screen ("Insider Detection on Polymarket", data to 1 November
2025) keeps wallets that traded 10 or fewer distinct markets in their lifetime
and realized more than $30,000. This script applies it, with a wider breadth cut
of 25 as a sensitivity, to the wallets with full histories (data/leads_profile.csv).
Those are the study's own shortlist, not the window's wallet population, so the
counts say how the two screens overlap, not how many wallets Inca's filter would
find.

Reads leads_profile.csv from data/, and evaluation.csv, ranked.csv and
ranked_peak.csv from the run folder. Output: inca_filter.csv in the run folder,
one row per profiled wallet, and the counts on stderr. final_rebuild.py runs it.

Usage: python inca_filter.py (run folder = config.DATA)
"""
import sys

import pandas as pd

import config as C

MIN_PROFIT = 30_000
CUTS = (10, 25)
TOP = (100, 500)


def best_ranks(name):
    r = pd.read_csv(C.DATA / name, dtype={"proxy_wallet": str}, usecols=["proxy_wallet", "rank"])
    r["proxy_wallet"] = r["proxy_wallet"].str.lower()
    return r.groupby("proxy_wallet")["rank"].agg(["min", "size"])


def reason(r, cut):
    out = []
    if pd.isna(r["realized_pnl_usd"]):
        out.append("no positions file (pnl unknown)")
    elif r["realized_pnl_usd"] <= MIN_PROFIT:
        out.append(f"pnl {r['realized_pnl_usd']:,.0f} <= 30k")
    if r["lifetime_markets"] > cut:
        out.append(f"{int(r['lifetime_markets'])} markets > {cut}")
    return "; ".join(out) or "pass"


def main():
    d = pd.read_csv(C.CANON / "leads_profile.csv", dtype={"wallet": str})
    d["wallet"] = d["wallet"].str.lower()
    ev = pd.read_csv(C.DATA / "evaluation.csv", dtype=str)
    ev = ev[ev["wallet"].notna()].assign(wallet=lambda x: x["wallet"].str.lower()).drop_duplicates("wallet")
    d = d.merge(ev[["wallet", "label", "class"]].rename(columns={"label": "eval_label", "class": "eval_class"}),
                on="wallet", how="left")
    end, peak = best_ranks("ranked.csv"), best_ranks("ranked_peak.csv")
    d["books_end"] = d["wallet"].map(end["size"])
    d["best_rank_end"] = d["wallet"].map(end["min"])
    d["best_rank_peak"] = d["wallet"].map(peak["min"])
    d["profit_gt30k"] = d["realized_pnl_usd"] > MIN_PROFIT
    for cut in CUTS:
        d[f"breadth_le{cut}"] = d["lifetime_markets"] <= cut
        d[f"inca_pass_{cut}"] = d[f"breadth_le{cut}"] & d["profit_gt30k"]
        d[f"inca_reason_{cut}"] = d.apply(lambda r: reason(r, cut), axis=1)
    for k in TOP:
        d[f"top{k}_end"] = d["best_rank_end"] <= k
        d[f"top{k}_peak"] = d["best_rank_peak"] <= k
    cols = ["label", "wallet", "eval_label", "eval_class", "lifetime_markets", "realized_pnl_usd", "profit_gt30k"]
    for cut in CUTS:
        cols += [f"breadth_le{cut}", f"inca_pass_{cut}", f"inca_reason_{cut}"]
    cols += ["books_end", "best_rank_end", "best_rank_peak"] + [f"top{k}_{m}" for k in TOP for m in ("end", "peak")]
    out = d[cols].sort_values(["inca_pass_10", "inca_pass_25", "best_rank_end"], ascending=[False, False, True])
    out.to_csv(C.DATA / "inca_filter.csv", index=False)
    print(f"{len(d)} profiled wallets; profit over $30k: {int(d['profit_gt30k'].sum())}", file=sys.stderr)
    for cut in CUTS:
        p = d[d[f"inca_pass_{cut}"]]
        print(f"breadth <= {cut}: {int(d[f'breadth_le{cut}'].sum())}; pass both: {len(p)}; with an end book: "
              f"{int(p['best_rank_end'].notna().sum())}; top 100/500 end: {int(p['top100_end'].sum())}/"
              f"{int(p['top500_end'].sum())}; top 100/500 peak: {int(p['top100_peak'].sum())}/"
              f"{int(p['top500_peak'].sum())}", file=sys.stderr)


if __name__ == "__main__":
    main()
