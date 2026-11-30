"""Anticipation versus reaction: when did a winning book buy, relative to the
moment the market learned?

For each event with a timed surprise in data/market_clock.csv (the winning
outcome traded below 0.5 and then re-priced), the event clock is the earliest
t_jump among its surprised winning markets. For every wallet, the fills that
pay under the actual outcome (YES on the winner, NO on the losers in a
negative-risk event; the winning token in a binary market) are split into
bought before the clock and bought after it.

  paying_cost_pre    USDC spent on paying tokens before the clock
  paying_cost_post   USDC spent on paying tokens after it
  pre_share          pre / (pre + post)
  lead_hours         clock minus the cost-weighted time of the pre-clock buys
  pre_vwap           average price paid before the clock

A book that is mostly bought before the clock, at a low price, by a wallet that
is not a professional, is a lead. A book bought after the clock is a reaction
and is reported as such, whatever it earned. Outputs data/anticipation.csv with
one row per (wallet, clock unit) with at least $1,000 of paying cost before the
clock: a negative-risk event is one unit, and each independent binary market
is its own unit, so a wallet can have several rows in one event.

Added 2026-10-30, for the final rebuild (none changes the columns above):
  - The Data API fee correction (books.correct_fee_rows) is applied to the
    tape, as pre-registration §5 requires; the 2026-10-28 file predates it.
  - Placebo events are no longer dropped here. placebo_at_build records the
    list at build time; tiers.py filters on the current list, so the file does
    not depend on the event labels.
  - Net columns (phase2/provisional-eval-2026-10-29.md §5): paying_cost_pre
    counts gross buys and ignores sales, so a wallet that bought and sold the
    same shares five times before the clock is credited five times.
    pre_shares_net and paying_cost_pre_net are the paying shares still held
    at the clock (per token: pre-clock buys minus pre-clock sells, floored at
    zero) and their cost at the pre-clock average buy price; sold_pre_usd is
    what the pre-clock sales of paying tokens fetched.
  - Self-clock columns (phase2/self_clock_check.py): when a wallet's own
    trade is the fill that sets t_jump, its clock is its own first buy and
    everything it buys counts as reaction. A wallet cannot react to its own
    trade, so for every party to the transactions at the clock fill (taker and
    makers) the clock is recomputed without that wallet's transactions
    (clock_loo_utc), and the pre/post split is repeated against it (_loo
    columns). For every other wallet the _loo columns equal the standard ones.
    selfclock_party marks the recomputed rows; loo_fallback marks parties for
    whom no clock exists without them, where t_cross is used instead.
  - A row is written when the standard OR the leave-one-out pre-clock cost
    reaches $1,000; std_row marks the rows the standard rule alone would keep,
    and net_row, loo_row, loo_net_row the same floor for each alternative
    definition, all on unrounded values.
  - Written to data/ only when asked (an output path, PM_DATA, or
    --overwrite-canonical), so the provisional table is not replaced by accident.

Usage: python anticipation.py [clock_csv] [out_csv] [--no-fee-fix]
"""
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

import config as C
from books import correct_fee_rows, load_tapes
from market_clock import clock_for_market
from population import decider

MIN_PRE_USD = 1000.0
MIN_JUMP = 0.5


def split(b, t_clock):
    """Per-wallet pre/post statistics of paying BUY and SELL fills against one
    clock. b: paying-token fills (both sides) with usd and timestamp."""
    pre = b["timestamp"] < t_clock
    buy = b["side"] == "BUY"
    x = b.assign(pre=pre, buy=buy)
    bp = x[x["buy"] & x["pre"]]
    g = bp.groupby("proxy_wallet").agg(usd_pre=("usd", "sum"), sz_pre=("size", "sum"),
                                       usd_t=("usd_t", "sum"), first_pre=("timestamp", "min"))
    g["usd_post"] = x[x["buy"] & ~x["pre"]].groupby("proxy_wallet")["usd"].sum()
    # net: per token, pre-clock buys minus pre-clock sells, floored at zero,
    # valued at the token's pre-clock average buy price
    tok_b = bp.groupby(["proxy_wallet", "token_id"]).agg(sh=("size", "sum"), usd=("usd", "sum"))
    sp = x[~x["buy"] & x["pre"]]
    tok_s = sp.groupby(["proxy_wallet", "token_id"]).agg(sh_s=("size", "sum"), usd_s=("usd", "sum"))
    t = tok_b.join(tok_s, how="left").fillna(0.0)
    t["held"] = (t["sh"] - t["sh_s"]).clip(lower=0.0)
    t["held_cost"] = t["held"] * (t["usd"] / t["sh"].where(t["sh"] > 0))
    n = t.groupby(level=0).agg(sh_net=("held", "sum"), usd_net=("held_cost", "sum"))
    g = g.join(n, how="left")
    g["sold_pre_usd"] = sp.groupby("proxy_wallet")["usd"].sum()
    return g.fillna({"usd_post": 0.0, "sh_net": 0.0, "usd_net": 0.0, "sold_pre_usd": 0.0})


def finish(g, t_clock, sfx=""):
    out = pd.DataFrame(index=g.index)
    out[f"_pre_raw{sfx}"] = g["usd_pre"]  # unrounded, for the $1,000 floors; dropped before writing
    out[f"_net_raw{sfx}"] = g["usd_net"]
    out[f"paying_cost_pre{sfx}"] = g["usd_pre"].round(0)
    out[f"paying_cost_post{sfx}"] = g["usd_post"].round(0)
    out[f"pre_share{sfx}"] = (g["usd_pre"] / (g["usd_pre"] + g["usd_post"])).round(3)
    out[f"pre_vwap{sfx}"] = (g["usd_pre"] / g["sz_pre"]).round(3)
    out[f"lead_hours{sfx}"] = ((t_clock - g["usd_t"] / g["usd_pre"]) / 3600).round(1)
    # to the second: tiers.py compares this with the public clock, and a minute
    # floor put a buy at 03:04:11 before a 03:04:11 clock (fixed 2026-11-14)
    out[f"first_pre_utc{sfx}"] = pd.to_datetime(g["first_pre"], unit="s").dt.strftime("%Y-%m-%d %H:%M:%S")
    out[f"pre_shares_net{sfx}"] = g["sh_net"].round(2)
    out[f"paying_cost_pre_net{sfx}"] = g["usd_net"].round(0)
    out[f"sold_pre_usd{sfx}"] = g["sold_pre_usd"].round(0)
    return out


def guard_canonical(out_given, allow):
    """Refuse to overwrite the provisional table in data/ by accident: a run
    without an output path writes to C.DATA, which is data/ unless PM_DATA
    points elsewhere (final_rebuild.py sets it). Review, 2026-10-30."""
    if not out_given and C.DATA == C.CANON and not allow:
        raise SystemExit("this would overwrite the provisional table in data/; pass an output path, "
                         "run under PM_DATA, or add --overwrite-canonical")


def main(clock_path=None, out_path=None, fee_fix=True, overwrite_canonical=False):
    guard_canonical(out_path is not None, overwrite_canonical)
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    mc = pd.read_csv(clock_path or C.DATA / "market_clock.csv", dtype={"event_id": str})
    mc = mc[mc["jump_size"] >= MIN_JUMP]
    # clock units. Negative-risk event: one unit, clocked by the market that
    # resolved YES (the surprise is that outcome winning; a loser's NO
    # re-pricing weeks earlier is a different piece of news), paying tokens
    # are that YES plus every loser's NO. Independent binary market: its own
    # unit, its own clock, its winning token.
    units = []
    for eid, pe in pop.groupby("event_id"):
        m_e = mc[mc["event_id"] == eid]
        if m_e.empty:
            continue
        if str(pe["neg_risk"].iloc[0]).lower() == "true":
            yes_win = m_e[m_e["winner"] == "Yes"]
            if yes_win.empty:
                continue
            paying = set(pe.loc[pe["winner"] == "Yes", "token_yes"]) | set(pe.loc[pe["winner"] == "No", "token_no"])
            r = yes_win.sort_values("t_jump").iloc[0]
            units.append((eid, pe, r, pe["condition_id"].dropna().tolist(), paying))
        else:
            for _, r in m_e.iterrows():
                m = pe[pe["condition_id"] == r["condition_id"]].iloc[0]
                tok = m["token_yes"] if m["winner"] == "Yes" else m["token_no"]
                units.append((eid, pe, r, [r["condition_id"]], {tok}))
    con = duckdb.connect()
    out = []
    n_party = n_fallback = 0
    for eid, pe, r, cids, paying in units:
        t_clock = int(r["t_jump"])
        tape = load_tapes(con, cids)
        if tape.empty:
            continue
        if fee_fix:
            tape, _ = correct_fee_rows(tape)
        b = tape[tape["token_id"].isin(paying)].copy()
        if b.empty or not (b["side"] == "BUY").any():
            continue
        b["usd"] = b["price"] * b["size"]
        b["usd_t"] = b["usd"] * b["timestamp"]
        std = finish(split(b, t_clock), t_clock)

        # leave-one-out clock for every party to the transactions at the clock fill
        cm = pe[pe["condition_id"] == r["condition_id"]].iloc[0]
        s_all = tape[tape["condition_id"] == r["condition_id"]]
        at = s_all[s_all["timestamp"] == t_clock]
        parties = set(at["proxy_wallet"])
        tk = s_all[s_all["is_taker"].astype(bool)]
        yes_px = tk["price"].where(tk["token_id"] == cm["token_yes"], 1.0 - tk["price"])
        tk = tk.assign(win_px=yes_px if cm["winner"] == "Yes" else 1.0 - yes_px)
        loo = std.copy()
        loo.columns = [f"{c}_loo" for c in loo.columns]
        loo["clock_loo_utc"] = pd.Timestamp(t_clock, unit="s").strftime("%Y-%m-%d %H:%M:%S")
        loo["selfclock_party"] = False
        loo["loo_fallback"] = False
        for p in parties:
            if p not in set(b["proxy_wallet"]):
                continue
            own_tx = set(s_all.loc[s_all["proxy_wallet"] == p, "transaction_hash"])
            res = clock_for_market(tk[~tk["transaction_hash"].isin(own_tx)])
            fallback = res is None
            t_loo = int(r["t_cross"]) if fallback else int(res["t_jump"])
            g_p = split(b[b["proxy_wallet"] == p], t_loo)
            if g_p.empty:
                g_p = pd.DataFrame([{"usd_pre": 0.0, "sz_pre": np.nan, "usd_t": 0.0, "first_pre": np.nan,
                                     "usd_post": float(b.loc[(b["proxy_wallet"] == p) & (b["side"] == "BUY"), "usd"].sum()),
                                     "sh_net": 0.0, "usd_net": 0.0, "sold_pre_usd": 0.0}], index=[p])
            f_p = finish(g_p, t_loo, "_loo")
            for c in f_p.columns:
                loo.loc[p, c] = f_p.loc[p, c]
            loo.loc[p, "clock_loo_utc"] = pd.Timestamp(t_loo, unit="s").strftime("%Y-%m-%d %H:%M:%S")
            loo.loc[p, "selfclock_party"] = True
            loo.loc[p, "loo_fallback"] = fallback
            n_party += 1
            n_fallback += int(fallback)
        g = std.join(loo, how="outer")
        g["std_row"] = g["_pre_raw"].fillna(0.0) >= MIN_PRE_USD
        # the same floor, unrounded, for each alternative definition (read by tiers.py)
        g["net_row"] = g["std_row"] & (g["_net_raw"].fillna(0.0) >= MIN_PRE_USD)
        g["loo_row"] = g["_pre_raw_loo"].fillna(0.0) >= MIN_PRE_USD
        g["loo_net_row"] = g["loo_row"] & (g["_net_raw_loo"].fillna(0.0) >= MIN_PRE_USD)
        g = g[g["std_row"] | g["loo_row"]].copy()
        g = g.drop(columns=["_pre_raw", "_pre_raw_loo", "_net_raw", "_net_raw_loo"])
        if g.empty:
            continue
        g = g.reset_index().rename(columns={"index": "proxy_wallet"})
        g["event_id"] = eid
        g["unit"] = eid if len(cids) > 1 else cids[0]
        g["event_title"] = pe["event_title"].iloc[0] if len(cids) > 1 else pe.loc[pe["condition_id"] == cids[0], "question"].iloc[0]
        g["decider"] = decider(pe["event_title"].iloc[0] or "")
        g["placebo_at_build"] = bool(r.get("placebo", False))
        g["clock_utc"] = pd.Timestamp(t_clock, unit="s").strftime("%Y-%m-%d %H:%M:%S")
        out.append(g)
        print(f"event {eid} {pe['event_title'].iloc[0][:45]!r}: clock {g['clock_utc'].iloc[0]}, "
              f"{int(g['std_row'].sum())} wallets with ${MIN_PRE_USD:,.0f}+ paying cost before it "
              f"(+{int((~g['std_row']).sum())} by the leave-one-out clock)", file=sys.stderr)
    a = pd.concat(out, ignore_index=True)
    lead = ["proxy_wallet", "event_id", "unit", "event_title", "decider", "clock_utc", "paying_cost_pre",
            "paying_cost_post", "pre_share", "pre_vwap", "lead_hours", "first_pre_utc"]
    a = a[lead + [c for c in a.columns if c not in lead]]
    out_path = Path(out_path) if out_path else C.DATA / "anticipation.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    a.to_csv(out_path, index=False)
    print(f"wrote {len(a)} rows ({int(a['std_row'].sum())} by the standard rule) -> {out_path}; "
          f"clock parties recomputed {n_party}, of which {n_fallback} fell back to t_cross", file=sys.stderr)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    main(a[0] if len(a) > 0 else None, a[1] if len(a) > 1 else None, fee_fix="--no-fee-fix" not in sys.argv,
         overwrite_canonical="--overwrite-canonical" in sys.argv)
