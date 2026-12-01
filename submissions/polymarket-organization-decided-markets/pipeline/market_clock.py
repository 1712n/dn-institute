"""Market-derived information clock, per resolved market.

A sourced public clock exists for a handful of events and can be wrong in the
direction that matters. The SDNY complaint's 03:45 UTC for Google's Year in
Search is the time Google caught its early publication, not the time it went
live; the tape shows the information in the market from 03:04:11 UTC in all
four Year in Search events. So for every market whose winner was not already
the favorite, this module reads the moment the market learned:

  p_pre       winner's trade-weighted price over the last 50 taker fills that
              end 48 hours before t_cross (the market's belief before the move)
  t_cross     the first fill after the winner last traded below 0.5: the start
              of the final, sustained re-pricing (cf. #1230's t_event, which
              uses 0.8; 0.5 is the point the market changed its mind)
  t_jump      when the move began. Taker fills in the 72 hours before t_cross
              are read in 15-minute bins; the first bin with at least $200 of
              flow and a volume-weighted price above max(2 x p_pre,
              p_pre + 0.10) holds the move, and t_jump is its first fill
              above that level (t_cross if no bin qualifies)
  jump_size   1 - p_pre

t_jump is an upper bound on when the information became available to someone;
a sourced public clock later than t_jump is suspect, and buying after t_jump is
reaction, not anticipation. Outputs data/market_clock.csv.

2026-10-30: the Data API fee correction (books.correct_fee_rows) is applied to
the tape before the taker rows are read, as the plan of 2026-10-29 requires for the
rebuild; the clock files built before then used uncorrected prices. The placebo
column records the placebo list at build time only; consumers recompute it from
the current list. Usage: python market_clock.py [out_dir] [--no-fee-fix]
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

import config as C
from books import correct_fee_rows, load_tapes

H = 3600
BIN_S = 15 * 60
BIN_MIN_USD = 200.0
MIN_MARKET_VOLUME = 25_000.0


def clock_for_market(s):
    s = s.sort_values("timestamp")
    below = s[s["win_px"] < 0.5]
    if below.empty:
        return None  # winner never below 0.5: no surprise to time
    last_below = below["timestamp"].max()
    after = s[s["timestamp"] > last_below]
    if after.empty:
        return None
    t_cross = int(after["timestamp"].iloc[0])
    pre = s[s["timestamp"] < t_cross - 48 * H].tail(50)
    if pre.empty:
        pre = s[s["timestamp"] < t_cross].tail(50)
    p_pre = float((pre["win_px"] * pre["size"]).sum() / pre["size"].sum())
    # the move is read from 15-minute bins carrying at least BIN_MIN_USD of
    # taker flow, so a $1 fill at a silly price in a thin market cannot set
    # the clock (one wallet bought $1 of NO on eleven Netflix word markets in
    # two minutes, which a fill-level rule reads as eleven jumps)
    win = s[(s["timestamp"] >= t_cross - 72 * H) & (s["timestamp"] <= t_cross)].copy()
    win["bin"] = win["timestamp"] // BIN_S
    win["pxs"] = win["win_px"] * win["size"]
    win["usd"] = win["price"] * win["size"]
    b = win.groupby("bin").agg(pxs=("pxs", "sum"), sz=("size", "sum"), usd=("usd", "sum"))
    b["vwap"] = b["pxs"] / b["sz"]
    hot = b[(b["usd"] >= BIN_MIN_USD) & (b["vwap"] > max(2 * p_pre, p_pre + 0.10))]
    if len(hot):
        first_bin = win[win["bin"] == hot.index[0]]
        mover = first_bin[first_bin["win_px"] > max(2 * p_pre, p_pre + 0.10)]
        mover = mover if len(mover) else first_bin
        t_jump, first_mover = int(mover["timestamp"].iloc[0]), mover["proxy_wallet"].iloc[0]
    else:
        t_jump, first_mover = t_cross, after["proxy_wallet"].iloc[0]
    # surprise: the market did not already expect this winner 48 hours before
    # its final re-pricing. Favorites that dipped and recovered get a row
    # (they crossed 0.5) but no surprise; anticipation.py already keeps only
    # jump_size >= 0.5, which is the same cut (the plan of 2026-10-29, 2026-10-29)
    return {"p_pre": round(p_pre, 4), "surprise": bool(p_pre < 0.5), "t_cross": t_cross, "t_jump": t_jump,
            "jump_size": round(1 - p_pre, 4), "first_mover": first_mover,
            "lead_cross_minus_jump_min": round((t_cross - t_jump) / 60, 1)}


def market_series(tape, m):
    """Taker fills of one market with win_px, the price of its eventual winner."""
    s = tape[(tape["condition_id"] == m.name) & tape["is_taker"].astype(bool)]
    yes_px = s["price"].where(s["token_id"] == m["token_yes"], 1.0 - s["price"])
    return s.assign(win_px=yes_px if m["winner"] == "Yes" else 1.0 - yes_px)


def guard_canonical(out_given, allow):
    """Refuse to overwrite the provisional table in data/ by accident: a run
    without an output path writes to C.DATA, which is data/ unless PM_DATA
    points elsewhere (final_rebuild.py sets it). Review, 2026-10-30."""
    if not out_given and C.DATA == C.CANON and not allow:
        raise SystemExit("this would overwrite the provisional table in data/; pass an output path, "
                         "run under PM_DATA, or add --overwrite-canonical")


def main(out_dir=None, fee_fix=True, overwrite_canonical=False):
    guard_canonical(out_dir is not None, overwrite_canonical)
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    placebo = set(pd.read_csv(C.DATA / "placebo_events.csv", dtype=str)["event_id"])
    con = duckdb.connect()
    rows = []
    for eid, pe in pop.groupby("event_id"):
        pe = pe[pe["winner"].isin(["Yes", "No"])
                & (pd.to_numeric(pe["market_volume"], errors="coerce") >= MIN_MARKET_VOLUME)]
        if pe.empty:
            continue
        tape = load_tapes(con, pe["condition_id"].dropna().tolist())
        if tape.empty:
            continue
        if fee_fix:
            tape, _ = correct_fee_rows(tape)
        tape = tape[tape["is_taker"].astype(bool)]
        meta = pe.set_index("condition_id")
        for cid, s in tape.groupby("condition_id"):
            m = meta.loc[cid]
            yes_px = s["price"].where(s["token_id"] == m["token_yes"], 1.0 - s["price"])
            s = s.assign(win_px=yes_px if m["winner"] == "Yes" else 1.0 - yes_px)
            r = clock_for_market(s)
            if r is None:
                continue
            r.update({"event_id": eid, "event_title": m["event_title"], "decider": m["decider"],
                      "placebo": eid in placebo, "condition_id": cid, "question": m["question"],
                      "winner": m["winner"],
                      "t_jump_utc": pd.Timestamp(r["t_jump"], unit="s").strftime("%Y-%m-%d %H:%M:%S"),
                      "t_cross_utc": pd.Timestamp(r["t_cross"], unit="s").strftime("%Y-%m-%d %H:%M:%S")})
            rows.append(r)
    df = pd.DataFrame(rows)
    out = Path(out_dir) if out_dir else C.DATA
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "market_clock.csv", index=False)
    big = df[(df["jump_size"] >= 0.5) & ~df["placebo"]]
    print(f"markets with a timed surprise: {len(df)}; non-placebo with jump >= 0.5: {len(big)} "
          f"across {big['event_id'].nunique()} events", file=sys.stderr)
    pd.set_option("display.width", 250)
    print(big.sort_values("jump_size", ascending=False)[["event_title", "question", "p_pre", "t_jump_utc", "t_cross_utc"]]
          .assign(event_title=lambda d: d["event_title"].str[:35], question=lambda d: d["question"].str[:55])
          .head(60).to_string(index=False), file=sys.stderr)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    main(a[0] if a else None, fee_fix="--no-fee-fix" not in sys.argv,
         overwrite_canonical="--overwrite-canonical" in sys.argv)
