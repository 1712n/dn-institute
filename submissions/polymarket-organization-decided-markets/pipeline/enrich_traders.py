"""traders_ranked.csv as the brief's ranking artifact: one row per wallet with
its tier and reason (tiers.py), plus the context a reviewer needs beside it.
Adds columns only; no tier, rank or reason changes.

  stage1_best_event_percentile  where the wallet's best-ranked book stands in
                                its own event (1.0 = top), from ranked.csv
  profiled, profile_*           lifetime breadth, first activity, deposits and
                                withdrawals, realized profit (de-duplicated
                                positions) for the wallets whose full history
                                was pulled (data/leads_profile.csv); blank for
                                the rest, which is stated, not imputed
  rebate_checked, rebate_rows_any, rebate_rows_in_window
                                maker-rebate coverage and counts
                                (tiers.maker_rebates; data/rebate_check.csv)
  lead_label, lead_status       the wallet's row in data/leads.csv, if any
  money_trace                   "yes" if the wallet appears in a bridge or
                                funding trace (phase2 money and Axiom traces),
                                with what the trace calls the counterparty

Usage: python enrich_traders.py (run folder = config.DATA; final_rebuild.py runs it).
"""
import re
import sys

import pandas as pd

import config as C
from tiers import maker_rebates

TRACES = ["money_trace_links_2026-10-28.csv", "axiom_links_2026-10-29.csv"]


def main():
    path = C.DATA / "traders_ranked.csv"
    t = pd.read_csv(path)
    w = t["proxy_wallet"].str.lower()
    r = pd.read_csv(C.DATA / "ranked.csv", usecols=["proxy_wallet", "rank", "event_percentile"])
    r["proxy_wallet"] = r["proxy_wallet"].str.lower()
    best = r.sort_values("rank").drop_duplicates("proxy_wallet").set_index("proxy_wallet")
    t["stage1_best_event_percentile"] = w.map(best["event_percentile"]).round(3)

    prof = pd.read_csv(C.CANON / "leads_profile.csv")
    prof["wallet"] = prof["wallet"].str.lower()
    prof = prof.drop_duplicates("wallet").set_index("wallet")
    t["profiled"] = w.isin(prof.index)
    for c in ("lifetime_markets", "first_activity", "deposits", "deposit_usd", "withdrawals", "withdrawal_usd",
              "realized_pnl_usd", "read"):
        t[f"profile_{c}"] = w.map(prof[c])

    checked = set(pd.read_csv(C.CANON / "rebate_check.csv").query("status == 'ok'")["proxy_wallet"].str.lower())
    # wallets whose full activity was pulled (rebate_rows.py lists them)
    profiled_act = set(pd.read_csv(C.CANON / "activity_wallets.csv", dtype=str)["proxy_wallet"])
    t["rebate_checked"] = w.isin(checked | profiled_act)
    t["rebate_rows_any"] = w.map(maker_rebates("full")["rebate_rows"]).fillna(0).astype(int)
    t["rebate_rows_in_window"] = w.map(maker_rebates("full_window")["rebate_rows"]).fillna(0).astype(int)

    leads = pd.read_csv(C.CANON / "leads.csv", dtype=str)
    # a cell can list several wallets, separated by semicolons
    leads = leads.assign(wallet=leads["wallet"].str.lower().str.split(";")).explode("wallet")
    leads["wallet"] = leads["wallet"].str.strip()
    leads = leads.drop_duplicates("wallet").set_index("wallet")
    t["lead_label"] = w.map(leads["label"])
    t["lead_status"] = w.map(leads["status"])

    notes = {}
    for name in TRACES:
        p = C.ROOT / "phase2" / name
        if not p.exists():
            continue
        x = pd.read_csv(p, dtype=str)
        for _, row in x.iterrows():
            for col in ("party", "sender", "recipient"):
                a = str(row.get(col) or "").lower()
                if a.startswith("0x"):
                    known = row.get("recipient_known_as") if col != "recipient" else row.get("sender_known_as")
                    if isinstance(known, str) and known:
                        # "ranked wallet (best ranked rank 21)": the rank is from the
                        # provisional run the trace used, not this run
                        known = re.sub(r"\s*\(best ranked rank \d+\)", "", known)
                    notes.setdefault(a, set()).add(str(known) if isinstance(known, str) and known else name[:-15])
    t["money_trace"] = w.map(lambda a: "yes: " + "; ".join(sorted(notes[a]))[:200] if a in notes else "")
    t.to_csv(path, index=False)
    print(f"traders_ranked.csv: {len(t):,} wallets; profiled {int(t['profiled'].sum())}; rebate-checked "
          f"{int(t['rebate_checked'].sum())}; in leads.csv {int(t['lead_label'].notna().sum())}; in a money trace "
          f"{int((t['money_trace'] != '').sum())}", file=sys.stderr)


if __name__ == "__main__":
    main()
