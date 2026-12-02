"""Wallet-level profile for shortlisted wallets, from their full Data API
history (collect_wallet.py output in data/wallets/).

The event-level screen cannot see breadth. A wallet that trades 1,700 markets
and wins two of them at 40% odds is a professional with a normal record, not a
lead. Inca's 2025 report used "10 or fewer distinct markets" as a hard filter
for this reason; here it is a reported profile, not a filter, so a broad
wallet with one anomalous campaign (the Google wallet traded 92 markets) is
still visible.

Columns per wallet: first activity, lifetime markets, lifetime fills, gross
notional, taker share, deposits and withdrawals (count and total), rebate rows
(maker or taker rebates mark professional flow), redemption count, lifetime
realized PnL from positions where available.
"""
import glob
import sys

import pandas as pd

import config as C


STATUS_ORDER = {"CLOSED": 0, "REDEEMABLE": 1, "OPEN": 2}


def dedup_positions(p):
    """One row per (token, condition, outcome). collect_wallet.py pulls the
    OPEN, REDEEMABLE and CLOSED lists, and the API returns a resolved position
    in more than one of them (429 of 507 files; the plan of 2026-10-29). Keep the
    CLOSED row where there is one: its realized_pnl is the final figure."""
    if p.empty:
        return p
    key = [c for c in ("token_id", "condition_id", "outcome") if c in p.columns]
    o = p["status"].map(STATUS_ORDER).fillna(9) if "status" in p.columns else 0
    return p.assign(_o=o).sort_values("_o", kind="stable").drop_duplicates(subset=key, keep="first").drop(columns="_o")


def profile(label):
    t = pd.read_parquet(C.WALLETS / f"{label}_trades.parquet")
    a = pd.read_parquet(C.WALLETS / f"{label}_activity.parquet")
    p_path = C.WALLETS / f"{label}_positions.parquet"
    p = dedup_positions(pd.read_parquet(p_path)) if p_path.exists() else pd.DataFrame()
    usd = (t["size"] * t["price"]) if len(t) else pd.Series(dtype=float)
    types = a["type"].value_counts().to_dict() if len(a) else {}
    dep = a[a["type"] == "DEPOSIT"] if len(a) else a
    wd = a[a["type"] == "WITHDRAWAL"] if len(a) else a
    return {
        "label": label,
        "wallet": (t["proxy_wallet"].iloc[0] if len(t) else a["proxy_wallet"].iloc[0]),
        "first_activity": pd.to_datetime(min(t["timestamp"].min() if len(t) else 1e12, a["timestamp"].min() if len(a) else 1e12), unit="s"),
        "lifetime_markets": int(t["condition_id"].nunique()) if len(t) else 0,
        "lifetime_fills": int(len(t)),
        "taker_share_fills": float(t["is_taker"].mean()) if len(t) else None,
        "gross_usd": float(usd.sum()),
        "deposits": int(len(dep)), "deposit_usd": float(pd.to_numeric(dep["usdc_size"], errors="coerce").sum()) if len(dep) else 0.0,
        "withdrawals": int(len(wd)), "withdrawal_usd": float(pd.to_numeric(wd["usdc_size"], errors="coerce").sum()) if len(wd) else 0.0,
        "redeems": int(types.get("REDEEM", 0)),
        "rebate_rows": int(types.get("MAKER_REBATE", 0) + types.get("TAKER_REBATE", 0)),
        "yield_rows": int(types.get("YIELD", 0)),
        "positions": int(len(p)),
        "realized_pnl_usd": float(pd.to_numeric(p["realized_pnl"], errors="coerce").sum()) if len(p) and "realized_pnl" in p else None,
        "read": "professional (breadth and rebates)" if (len(t) and t["condition_id"].nunique() >= 200 and types.get("MAKER_REBATE", 0) + types.get("TAKER_REBATE", 0) > 0) else "",
    }


def main():
    labels = sorted({f.split("\\")[-1].split("/")[-1].replace("_trades.parquet", "")
                     for f in glob.glob(str(C.WALLETS / "*_trades.parquet"))})
    rows = [profile(l) for l in labels]
    df = pd.DataFrame(rows)
    df.to_csv(C.DATA / "leads_profile.csv", index=False)
    pd.set_option("display.width", 250)
    print(df.drop(columns=["wallet"]).round(2).to_string(index=False), file=sys.stderr)


if __name__ == "__main__":
    main()
