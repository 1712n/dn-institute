"""The charged Google wallet's funding loop as one table, 2026-11-28.

Question: which USDC.e transfers carried the money into the charged wallet
before its Year in Search campaign, and where did the proceeds go?

Reads the cached explorer responses in data/chain/ (Etherscan v2 tokentx,
chains 137 and 1, fetched 2026-10-26 to 2026-10-29) for three addresses:
  proxy         0xee50a31c...  the charged wallet's Polymarket account
  intermediary  0x3d8375ac...  first active 13 October 2025
  funder        0xaf6ccd55...  the wallet at both ends
and keeps only transfers of the real USDC.e contract (address poisoning uses
look-alike token symbols, so tokens are matched by contract address, never by
symbol). Seven legs are written, each row with its chain and transaction hash:
  0 eth_to_bridge   the funder's address on Ethereum pays USDC into the Polygon PoS bridge
                    (ERC20 predicate 0x40ec5b33...), 13 Oct to 29 Nov 2025
  1 bridge_in       mints to the funder on Polygon (from the zero address), same dates
  2 to_intermediary funder to intermediary
  3 to_proxy        intermediary to proxy
  4 back_to_funder  proxy to funder, from 4 December 2025
  5 bridge_out      burns by the funder (to the zero address), from 4 December 2025
  6 bridge_to_eth   the bridge pays the funder's address on Ethereum, from 4 December 2025
Legs 0 and 6 come from the funder's Ethereum page (chain 1, mainnet USDC), the rest from Polygon.

The cache files are not committed (they hold thousands of unrelated and spam
rows); the table is, and every row can be checked on a block explorer by its
hash. Writes phase2/google_loop_transfers_2026-11-28.csv. No network use.

Run: <venv python> phase2/google_loop.py
"""
import glob
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CHAIN = ROOT / "data" / "chain"
OUT = HERE / "google_loop_transfers_2026-11-28.csv"
USDCE = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"
USDC_MAINNET = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
PREDICATE = "0x40ec5b33f54e0e8a33a975908c5ba1c14e5bbbdf"  # Polygon PoS bridge, ERC20 predicate (Ethereum)
ZERO = "0x0000000000000000000000000000000000000000"
PROXY = "0xee50a31c3f5a7c77824b12a941a54388a2827ed6"
INTER = "0x3d8375ac04ff4d0ab74e229e3796912652fb0aea"
FUNDER = "0xaf6ccd55faa9f977f13fbfab6f9ec81dc2028062"
START = datetime(2025, 10, 13, tzinfo=timezone.utc)   # the intermediary's first activity
SETTLED = datetime(2025, 12, 4, tzinfo=timezone.utc)  # the Year in Search markets resolve


def load():
    rows = {}
    files = [f for a in (PROXY, INTER, FUNDER) for f in sorted(glob.glob(str(CHAIN / f"tokentx_{a}_137_*.json")))]
    if not files:
        raise SystemExit(f"no cached explorer responses in {CHAIN}; this table stands as made")
    for f in files:
        j = json.loads(Path(f).read_text(encoding="utf-8"))
        for r in j.get("data", j).get("result", []):
            if r.get("contractAddress", "").lower() != USDCE:
                continue
            key = (r["hash"].lower(), r["from"].lower(), r["to"].lower(), r["value"])
            rows[key] = int(r["timeStamp"])  # the same transfer appears in two wallets' pages
    return rows


def load_mainnet():
    rows = {}
    for f in sorted(glob.glob(str(CHAIN / f"tokentx_{FUNDER}_1_*.json"))):
        j = json.loads(Path(f).read_text(encoding="utf-8"))
        for r in j.get("data", j).get("result", []):
            if r.get("contractAddress", "").lower() == USDC_MAINNET:
                rows[(r["hash"].lower(), r["from"].lower(), r["to"].lower(), r["value"])] = int(r["timeStamp"])
    return rows


def main():
    out = []
    for (h, fr, to, val), ts in load_mainnet().items():
        t = datetime.fromtimestamp(ts, timezone.utc)
        if fr == FUNDER and to == PREDICATE and START <= t < SETTLED:
            leg = "0 eth_to_bridge"
        elif fr == PREDICATE and to == FUNDER and t >= SETTLED:
            leg = "6 bridge_to_eth"
        else:
            continue
        out.append({"leg": leg, "chain": "ethereum", "utc": t.strftime("%Y-%m-%d %H:%M:%S"), "from": fr, "to": to,
                    "usd": int(val) / 1e6, "tx": h})
    for (h, fr, to, val), ts in load().items():
        t = datetime.fromtimestamp(ts, timezone.utc)
        if t < START:
            continue
        if fr == ZERO and to == FUNDER and t < SETTLED:
            leg = "1 bridge_in"
        elif fr == FUNDER and to == INTER:
            leg = "2 to_intermediary"
        elif fr == INTER and to == PROXY:
            leg = "3 to_proxy"
        elif fr == PROXY and to == FUNDER and t >= SETTLED:
            leg = "4 back_to_funder"
        elif fr == FUNDER and to == ZERO and t >= SETTLED:
            leg = "5 bridge_out"
        else:
            continue
        out.append({"leg": leg, "chain": "polygon", "utc": t.strftime("%Y-%m-%d %H:%M:%S"), "from": fr, "to": to,
                    "usd": int(val) / 1e6, "tx": h})
    df = pd.DataFrame(out).sort_values(["leg", "utc", "tx"]).reset_index(drop=True)
    df.to_csv(OUT, index=False, lineterminator="\n")
    print(df.groupby("leg").agg(transfers=("usd", "size"), usd=("usd", "sum"), first=("utc", "min"), last=("utc", "max")).to_string(),
          file=sys.stderr)
    print(f"wrote {OUT}: {len(df)} rows", file=sys.stderr)


if __name__ == "__main__":
    main()
