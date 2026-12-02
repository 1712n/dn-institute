"""Phantom-fill check: does PR #1233's data claim apply to our tapes? (2026-10-29)

The claim (PR #1233, REPORT.md "The detection finding"): a parser that reads raw
OrderFilled logs books the counterparties' fills (rows whose taker field is the wallet)
as the wallet's own. In mint/merge matches those rows carry the complementary token, so
the parser invents phantom buys and phantom sale receipts: +$6,080 and +$347,866 for the
Maduro calibration wallet 0x31a56e9e...

Our tapes are not built from raw logs. They come from the Data API v2 /trades feed
(pipeline/collect_trades.py), one row per wallet per order filled, with taker rows
flagged from a second pull. This script tests that feed in five parts:

  A. Maduro wallet: its Data API rows against its own USDC.e ledger from the Polygon
     explorer (data/chain/tokentx_0x31a56e9e..._all_trimmed.json), per transaction.
  B. Charged Google wallet: its rows in our tapes against its USDC.e ledger
     (data/chain/tokentx_0xee50a31c..._137_[1-5].json), per transaction, inside the
     ledger's time coverage. Page 5 (16 Nov to 2 Dec 2025) was fetched on 2026-10-29
     after the first run, which covered 1,522 of 3,360 transactions and passed; the rule
     below did not change.
  C. All tapes: (1) no wallet holds a taker row and a maker row in one transaction;
     (2) every maker row is the taker's token on the opposite side, or the complementary
     token on the same side; (3) taker shares equal maker shares per transaction and
     market; (4) taker cash equals the cash implied by the maker legs.
  D. Four settlement receipts, read from the explorer on 2026-10-29 and transcribed
     below as raw hex, tested against the tape rows of the same transactions.
  E. Books touched by the fee effect that C and D find, with the exact correction.

Rules. Part B's pass rule was fixed before B was first run (2026-10-29): 99% or more of
the in-coverage trade transactions match the ledger within $0.01 + 0.1%, and none shows
the API booking more cash than the ledger by more than that (the phantom direction).
Parts A, C and D were run first as exploration on 2026-10-29; their tolerance is the same
but was written after seeing them, so they are reported as description, not as a
pre-registered test.

Read-only on the tapes. Writes phase2/phantom_fill_ledger_2026-10-29.csv,
phase2/phantom_fill_markets_2026-10-29.csv and phase2/phantom_fill_books_2026-10-29.csv.
"""
import glob
import json
import sys
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import config as C  # noqa: E402

OUT = Path(__file__).parent
TAG = "2026-10-29"
MADURO = "0x31a56e9e690c621ed21de08cb559e9524cdb8ed9"
GOOGLE = "0xee50a31c3f5a7c77824b12a941a54388a2827ed6"
# USDC.e moving between a wallet and one of these inside a trade transaction is that
# trade's cash leg. The two fee contracts appear in 2026 receipts (part D): they hold the
# fee withheld at settlement and send back the part that is refunded.
SETTLE = {
    "0x4bfb41d5b3570defd03c39a9a4d8de6bd8b8982e",  # CTF Exchange
    "0xc5d563a36ae78145c45a50134d48a1215220f80a",  # NegRisk CTF Exchange
    "0xd91e80cf2e7be2e162c6513ced06f1dd0da35296",  # NegRisk adapter
    "0x4d97dcd97ec945f40cf65f87097ace5ea0476045",  # ConditionalTokens
    "0xe3f18acc55091e2c48d883fc8c8413319d4ab7b0",  # fee contract, CTF side
    "0xb768891e3130f6df18214ac804d4db76c2c37730",  # fee contract, neg-risk side
}
TOL_ABS, TOL_REL = 0.01, 1e-3
# Part D: values read from each transaction's receipt on Polygon (6-decimal hex).
#   BUY:  gross = shares the taker order filled (takerAmountFilled of its OrderFilled log),
#         fee = shares actually charged (last topic of the fee contract's event, after the
#         refund), cash = USDC.e the taker paid.
#   SELL: gross = shares sold, cash = USDC.e the maker paid, fee = USDC.e actually charged.
RECEIPTS = {
    "0xaa0458428f2da13f65d12b236f242fe11397bc74b0d7e02a7170c3cb150233ea":
        {"side": "BUY", "gross": "7ccc16f00", "fee": "7e83b200", "cash": "ef9c5500"},
    "0xb285f9527bdc69eedfff9fea159e8bc51740e6806aeb2ab5fe8246aa99b53678":
        {"side": "BUY", "gross": "bde7262", "fee": "2ffb2", "cash": "b2823d7"},
    "0xfdbc84fcf5a9312bbf77a321ec765fd4337ba67e69bb68e5896e1193aa62a215":
        {"side": "BUY", "gross": "19c6652", "fee": "59a1a", "cash": "98967f"},
    "0x71b38d222dd5da3cb6dad43223e81fad02c9cc47e8d6a088d57dd71d7a72b167":
        {"side": "SELL", "gross": "c28cb00", "fee": "e18c0", "cash": "4417a40"},
}


def close(a, b):
    return abs(a - b) <= TOL_ABS + TOL_REL * max(abs(a), abs(b))


def ledger(wallet, files):
    """Net USDC.e into the wallet per transaction, from settlement addresses only,
    and the (first, last) timestamp span each cached page covers."""
    rows, spans = [], []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            j = json.load(fh)
        res = j.get("result") or (j.get("data") or {}).get("result") or []
        if res:
            ts = [int(r["timeStamp"]) for r in res]
            spans.append((min(ts), max(ts)))
        rows += res
    led = {}
    for r in rows:
        fr, to, h = r["from"].lower(), r["to"].lower(), r["hash"].lower()
        if fr in SETTLE and to == wallet:
            v = int(r["value"]) / 1e6
        elif fr == wallet and to in SETTLE:
            v = -int(r["value"]) / 1e6
        else:
            continue
        led[h] = led.get(h, 0.0) + v
    return led, spans


def compare(name, wallet, api, files):
    """api: rows with transaction_hash, side, size, price, timestamp."""
    led, spans = ledger(wallet, files)
    a = api.assign(tx=api["transaction_hash"].str.lower(),
                   usd=api["size"] * api["price"] * api["side"].map({"BUY": -1.0, "SELL": 1.0}))
    g = a.groupby("tx").agg(api_usd=("usd", "sum"), ts=("timestamp", "min"), rows=("usd", "size"))
    g["covered"] = g["ts"].apply(lambda t: any(lo <= t <= hi for lo, hi in spans))
    g["ledger_usd"] = g.index.map(lambda h: led.get(h))
    g["match"] = g.apply(lambda r: r["ledger_usd"] is not None and pd.notna(r["ledger_usd"])
                         and close(r["api_usd"], r["ledger_usd"]), axis=1)
    g["api_larger"] = g.apply(lambda r: pd.notna(r["ledger_usd"]) and not r["match"]
                              and abs(r["api_usd"]) > abs(r["ledger_usd"]), axis=1)
    g.insert(0, "wallet", name)
    cov = g[g["covered"]]
    print(f"[{name}] API trade txs {len(g)}, inside ledger coverage {len(cov)}; "
          f"matched {int(cov['match'].sum())} ({cov['match'].mean():.2%}); "
          f"API larger than ledger {int(cov['api_larger'].sum())}; "
          f"no ledger cash leg {int(cov['ledger_usd'].isna().sum())}")
    buys = -a.loc[a["side"] == "BUY", "usd"].sum()
    sells = a.loc[a["side"] == "SELL", "usd"].sum()
    print(f"[{name}] API buys ${buys:,.2f}, sells ${sells:,.2f}")
    return g.reset_index()


def main():
    pd.set_option("display.width", 220)
    chain = C.CANON / "chain"
    con = duckdb.connect()
    con.execute("SET enable_progress_bar=false")
    con.execute("SET threads=1")  # a fixed summation order, so reruns match to the byte
    con.execute("SET TimeZone='UTC'")
    con.execute(f"""CREATE TABLE t AS SELECT lower(transaction_hash) tx, lower(proxy_wallet) w,
        condition_id c, token_id tok, side, size::DOUBLE size, price::DOUBLE price,
        timestamp::BIGINT ts, is_taker::BOOLEAN tk
        FROM read_parquet('{(C.TAPES / '*.parquet').as_posix()}', union_by_name=true)""")
    n_rows, n_tk = con.execute("SELECT count(*), sum(tk::INT) FROM t").fetchone()
    print(f"tapes: {n_rows:,} rows, {n_tk:,} taker rows")

    # ---- A. Maduro wallet: wallet feed (its markets are outside the study population) ----
    mad = pd.read_parquet(C.WALLETS / "maduro_charged_trades.parquet")
    la = compare("maduro", MADURO, mad,
                 [chain / f"tokentx_{MADURO}_137_all_trimmed.json"])

    # ---- B. Google wallet: its rows in our tapes (the rows the books are built from) ----
    gtape = con.execute(f"""SELECT tx AS transaction_hash, side, size, price, ts AS "timestamp"
                            FROM t WHERE w='{GOOGLE}'""").df()
    lb = compare("google_tapes", GOOGLE, gtape,
                 sorted(glob.glob(str(chain / f"tokentx_{GOOGLE}_137_[0-9].json"))))
    cov = lb[lb["covered"]]
    passed = cov["match"].mean() >= 0.99 and int(cov["api_larger"].sum()) == 0
    print(f"[google_tapes] PRE-REGISTERED RULE: {'PASS' if passed else 'FAIL'}")
    pd.concat([la, lb]).to_csv(OUT / f"phantom_fill_ledger_{TAG}.csv", index=False)

    # ---- C. All tapes: structure ----
    both = con.execute("""SELECT count(*) FROM (SELECT tx, w FROM t GROUP BY tx, w
                          HAVING bool_or(tk) AND bool_or(NOT tk))""").fetchone()[0]
    print(f"[C1] wallet with taker and maker rows in one tx: {both}")
    con.execute("""CREATE TABLE k AS SELECT tx, c, tok ttok, side tside, size tsh,
                   size*price tusd, ts FROM t WHERE tk AND (tx, c) IN
                   (SELECT tx, c FROM t WHERE tk GROUP BY 1, 2 HAVING count(*) = 1)""")
    con.execute("""CREATE TABLE k_w AS SELECT t.tx, t.c, t.w FROM t JOIN k USING (tx, c) WHERE t.tk""")
    multi = con.execute("""SELECT count(*) FROM (SELECT tx, c FROM t WHERE tk GROUP BY 1, 2
                           HAVING count(*) > 1)""").fetchone()[0]
    mk, ok = con.execute("""SELECT count(*), sum(CASE WHEN (m.tok = k.ttok AND m.side <> k.tside)
                              OR (m.tok <> k.ttok AND m.side = k.tside) THEN 1 ELSE 0 END)
                            FROM t m JOIN k USING (tx, c) WHERE NOT m.tk""").fetchone()
    print(f"[C2] maker rows consistent with their taker row: {int(ok):,} of {mk:,} "
          f"({multi} tx-market groups with two taker rows left out)")
    con.execute("""CREATE TABLE g AS SELECT k.tx, k.c, any_value(k.tside) tside,
          any_value(k.ts) ts, any_value(k.tsh) tsh, any_value(k.tusd) tusd,
          sum(m.size) msh,
          sum(CASE WHEN m.tok = k.ttok THEN m.size*m.price ELSE m.size*(1-m.price) END) implied
          FROM k JOIN t m ON m.tx = k.tx AND m.c = k.c AND NOT m.tk GROUP BY 1, 2""")
    def eq(a, b):
        return f"abs({a}-{b}) <= {TOL_ABS} + {TOL_REL}*greatest({a}, {b})"

    def gt(a, b):
        return f"{a} > {b} + {TOL_ABS} + {TOL_REL}*{b}"

    s = con.execute(f"""SELECT tside, count(*) n,
          sum(({eq('tsh', 'msh')})::INT) shares_equal,
          sum(({gt('tsh', 'msh')})::INT) taker_shares_larger,
          sum(({eq('tusd', 'implied')})::INT) cash_equal,
          sum(({gt('tusd', 'implied')})::INT) taker_cash_larger
          FROM g GROUP BY 1 ORDER BY 1""").df()
    print("[C3/C4] per transaction and market:\n" + s.to_string(index=False))
    con.execute(f"""CREATE TABLE fee AS SELECT * FROM g WHERE tside = 'BUY' AND msh > tsh
                    AND NOT ({eq('tsh', 'msh')})""")
    m = con.execute("""SELECT strftime(to_timestamp(min(ts)), '%Y-%m-%d %H:%M') first_utc,
                       strftime(to_timestamp(max(ts)), '%Y-%m-%d %H:%M') last_utc,
                       count(*) n, count(DISTINCT c) markets FROM fee""").df()
    print("[C] buy rows short of their makers:\n" + m.to_string(index=False))
    off = con.execute(f"""SELECT tside, count(*) n, sum(({gt('msh', 'tsh')})::INT) maker_sh_larger,
                          sum(({gt('implied', 'tusd')})::INT) implied_larger
                          FROM g WHERE (tx, c) NOT IN (SELECT tx, c FROM fee)
                          AND NOT ({eq('tsh', 'msh')} AND {eq('tusd', 'implied')}) GROUP BY 1""").df()
    print("[C] other mismatches (not the buy pattern):\n" + off.to_string(index=False))

    # ---- D. Receipts against the tape ----
    for tx, r in RECEIPTS.items():
        gross, fee, cash = (int(r[x], 16) / 1e6 for x in ("gross", "fee", "cash"))
        row = con.execute(f"SELECT tside, tsh, msh, tusd, implied FROM g WHERE tx = '{tx}'").fetchone()
        if row is None:
            print(f"[D] {tx[:10]}: not in the tapes")
            continue
        tside, tsh, msh, tusd, implied = row
        if r["side"] == "BUY":
            print(f"[D] {tx[:10]} BUY: on-chain gross {gross:,.6f} sh, fee {fee:,.6f} sh, "
                  f"net {gross - fee:,.6f} sh, paid ${cash:,.6f} | tape taker {tsh:,.6f} sh "
                  f"(gross-2*fee {gross - 2 * fee:,.6f}: {close(tsh, gross - 2 * fee)}), "
                  f"maker sh {msh:,.6f} (= gross: {close(msh, gross)}), "
                  f"tape taker ${tusd:,.6f}, maker-implied ${implied:,.6f} (= paid: {close(implied, cash)})")
        else:
            print(f"[D] {tx[:10]} SELL: on-chain {gross:,.6f} sh sold, gross ${cash:,.6f}, "
                  f"fee ${fee:,.6f}, received ${cash - fee:,.6f} | tape taker {tsh:,.6f} sh "
                  f"(= sold: {close(tsh, gross)}), tape taker ${tusd:,.6f} (= gross: {close(tusd, cash)})")

    # ---- E. Books touched ----
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)[["condition_id", "event_id", "question"]]
    fee = con.execute("""SELECT f.*, w.w FROM fee f JOIN k_w w USING (tx, c)""").df()
    fee = fee.merge(pop, left_on="c", right_on="condition_id", how="left")
    # correction, from part D: true net shares = maker shares - fee, and the tape row is
    # maker shares - 2*fee, so the tape is short by (msh - tsh)/2 shares; the taker paid
    # the maker-implied cash, so the tape is short by (implied - tusd) dollars
    fee["sh_fix"] = (fee["msh"] - fee["tsh"]) / 2
    fee["usd_fix"] = fee["implied"] - fee["tusd"]
    mk_fee = fee.groupby(["c", "event_id", "question"], as_index=False).agg(
        txs=("tx", "size"), first_ts=("ts", "min"), last_ts=("ts", "max"),
        sh_fix=("sh_fix", "sum"), usd_fix=("usd_fix", "sum"), tape_buy_usd=("tusd", "sum"))
    for col in ("first_ts", "last_ts"):
        mk_fee[col] = pd.to_datetime(mk_fee[col], unit="s", utc=True).dt.strftime("%Y-%m-%d %H:%M")
    mk_fee.to_csv(OUT / f"phantom_fill_markets_{TAG}.csv", index=False)

    # taker sells in the same markets and window: proceeds overstated by a fee the tape
    # cannot show. Cap: the fee withheld before any refund, 10% x min(p, 1-p) x shares in
    # all four receipts (an inference that it holds for every fee market)
    lo, hi = int(fee["ts"].min()), int(fee["ts"].max())
    cl = "', '".join(mk_fee["c"])
    sells = con.execute(f"""SELECT k_w.w, g.c, g.tusd, g.tsh FROM g JOIN k_w USING (tx, c)
                            WHERE g.tside = 'SELL' AND g.c IN ('{cl}') AND g.ts BETWEEN {lo} AND {hi}""").df()
    sells = sells.merge(pop, left_on="c", right_on="condition_id", how="left")
    p = sells["tusd"] / sells["tsh"]
    sells["fee_cap"] = 0.10 * p.where(p < 0.5, 1 - p) * sells["tsh"]

    bk = fee.groupby(["w", "event_id"], as_index=False).agg(
        fee_txs=("tx", "size"), sh_fix=("sh_fix", "sum"), usd_fix=("usd_fix", "sum"))
    sk = sells.groupby(["w", "event_id"], as_index=False).agg(
        fee_sell_txs=("tusd", "size"), sell_usd_unseen_fee=("tusd", "sum"), sell_fee_cap=("fee_cap", "sum"))
    bk = bk.merge(sk, on=["w", "event_id"], how="outer").fillna(
        {"fee_txs": 0, "sh_fix": 0.0, "usd_fix": 0.0, "fee_sell_txs": 0, "sell_usd_unseen_fee": 0.0,
         "sell_fee_cap": 0.0})
    cols = ["proxy_wallet", "event_id", "rank", "cost_usd", "gross_usd", "score", "event_title"]
    end = pd.read_csv(C.DATA / "ranked.csv", dtype={"event_id": str}, usecols=cols)
    peak = pd.read_csv(C.DATA / "ranked_peak.csv", dtype={"event_id": str},
                       usecols=["proxy_wallet", "event_id", "rank", "gross_usd"]).rename(
        columns={"rank": "rank_peak", "gross_usd": "gross_usd_peak"})
    bk = bk.rename(columns={"w": "proxy_wallet"}).merge(end, on=["proxy_wallet", "event_id"], how="left") \
           .merge(peak, on=["proxy_wallet", "event_id"], how="left")
    bk["usd_fix_share"] = (bk["usd_fix"] + bk["sell_fee_cap"]) / bk["gross_usd"].fillna(bk["gross_usd_peak"])
    bk = bk.sort_values("rank")
    bk.to_csv(OUT / f"phantom_fill_books_{TAG}.csv", index=False)

    ranked_b = bk[bk["rank"].notna() | bk["rank_peak"].notna()]
    print(f"[E] books with a short buy row or a fee-market sale: {len(bk):,}; "
          f"in the end ranking {int(bk['rank'].notna().sum()):,} of {len(end):,}, "
          f"in the peak ranking {int(bk['rank_peak'].notna().sum()):,} of {len(peak):,}")
    print(f"[E] tape short overall: {fee['sh_fix'].sum():,.0f} shares, ${fee['usd_fix'].sum():,.0f} "
          f"of buy cost (tape buy cost in those rows ${fee['tusd'].sum():,.0f}); "
          f"fee-market taker sale proceeds with an unseen fee ${sells['tusd'].sum():,.0f} "
          f"(fee cap ${sells['fee_cap'].sum():,.0f})")
    top = ranked_b[(ranked_b["rank"] <= 100) | (ranked_b["rank_peak"] <= 100)]
    print(f"[E] touched books in a top 100 (end or peak): {len(top)}")
    show = ["proxy_wallet", "event_title", "rank", "rank_peak", "gross_usd", "gross_usd_peak", "usd_fix",
            "sh_fix", "sell_usd_unseen_fee", "sell_fee_cap", "usd_fix_share"]
    if len(top):
        print(top[show].to_string(index=False))
    q = ranked_b["usd_fix_share"].dropna()
    print(f"[E] buy cost correction plus sale fee cap, as a share of the book's gross: "
          f"median {q.median():.3%}, 90th pct {q.quantile(0.9):.3%}, max {q.max():.3%}")
    leads = pd.read_csv(C.CANON / "leads.csv", dtype=str)
    lw = {x.strip().lower() for v in leads["wallet"] for x in v.split(";")}
    hit = bk[bk["proxy_wallet"].isin(lw)]
    print(f"[E] lead or case wallets touched: {len(hit)}")
    if len(hit):
        lab = {x.strip().lower(): r["label"] for _, r in leads.iterrows() for x in r["wallet"].split(";")}
        hit = hit.assign(label=hit["proxy_wallet"].map(lab))
        print(hit[["label", "event_id", "rank", "rank_peak", "gross_usd", "gross_usd_peak", "fee_txs",
                   "usd_fix", "sh_fix", "fee_sell_txs", "sell_usd_unseen_fee", "sell_fee_cap",
                   "usd_fix_share"]].to_string(index=False))


if __name__ == "__main__":
    main()
