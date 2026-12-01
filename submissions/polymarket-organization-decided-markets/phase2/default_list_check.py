"""What Polymarket's default trade list shows of the charged Google wallet.

The default list shows the taker side of each fill only. The wallet's full trade
history from the Data API (both sides, data/side_wallets/google_charged_trades.parquet,
pulled 2026-10-26, people columns dropped) is compared with its taker rows:
rows, markets and dollars (shares times price).

Writes phase2/default_list_2026-11-30.csv. Run from phase2/ with
PM_WALLETS=../data/side_wallets.
"""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pipeline"))
import config as C  # noqa: E402

OUT = HERE / "default_list_2026-11-30.csv"


def main():
    t = pd.read_parquet(C.WALLETS / "google_charged_trades.parquet")
    t["usd"] = t["size"].astype(float) * t["price"].astype(float)
    rows = []
    for view, d in (("both sides (full history)", t), ("default list (taker rows)", t[t["is_taker"].astype(bool)])):
        rows.append({"view": view, "rows": len(d), "markets": d["condition_id"].nunique(), "usd": round(d["usd"].sum(), 2)})
    out = pd.DataFrame(rows)
    out.to_csv(OUT, index=False)
    print(out.to_string(index=False))
    a, k = out.iloc[0], out.iloc[1]
    print(f"default list leaves out {1 - k['rows'] / a['rows']:.0%} of rows and {1 - k['usd'] / a['usd']:.0%} of dollars")


if __name__ == "__main__":
    main()
