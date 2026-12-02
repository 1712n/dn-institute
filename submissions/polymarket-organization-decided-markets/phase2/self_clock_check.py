"""Self-clocking check (2026-10-30): how often is a market's information clock
set by the first mover's own buying, and what would that wallet's clock be if
its own fills were left out?

market_clock.py sets t_jump at the first fill priced above max(2 x p_pre,
p_pre + 0.10) in the first hot 15-minute bin. When an informed wallet's own
aggressive buying is that fill, its clock is its own first buy, and every buy
it makes counts as "after the market moved". A wallet cannot react to its own
trade, so this script recomputes, for each clocked market, the clock with the
first mover's fills removed (leave-one-out), and measures the first mover's
buys of the winning token between the two clocks.

Reads the tapes (fee correction applied) and data/market_clock.csv; writes
phase2/self_clock_2026-10-30.csv. Prints only; changes no pipeline table.
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import config as C  # noqa: E402
from books import correct_fee_rows, load_tapes  # noqa: E402
from market_clock import MIN_MARKET_VOLUME, clock_for_market  # noqa: E402

OUT = Path(__file__).resolve().parent / "self_clock_2026-10-30.csv"


def main():
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    mc = pd.read_csv(C.DATA / "market_clock.csv", dtype={"event_id": str})
    mc = mc[mc["jump_size"] >= 0.5]
    con = duckdb.connect()
    rows = []
    for eid, m_e in mc.groupby("event_id"):
        pe = pop[pop["event_id"] == eid]
        pe = pe[pe["winner"].isin(["Yes", "No"])
                & (pd.to_numeric(pe["market_volume"], errors="coerce") >= MIN_MARKET_VOLUME)]
        tape = load_tapes(con, pe["condition_id"].dropna().tolist())
        if tape.empty:
            continue
        tape, _ = correct_fee_rows(tape)
        meta = pe.set_index("condition_id")
        for _, r in m_e.iterrows():
            cid = r["condition_id"]
            m = meta.loc[cid]
            s_all = tape[tape["condition_id"] == cid]
            s = s_all[s_all["is_taker"].astype(bool)]
            yes_px = s["price"].where(s["token_id"] == m["token_yes"], 1.0 - s["price"])
            s = s.assign(win_px=yes_px if m["winner"] == "Yes" else 1.0 - yes_px)
            base = clock_for_market(s)
            if base is None:
                continue
            fm = base["first_mover"]
            loo = clock_for_market(s[s["proxy_wallet"] != fm])
            t_loo = loo["t_jump"] if loo else None
            win_tok = m["token_yes"] if m["winner"] == "Yes" else m["token_no"]
            b = s_all[(s_all["proxy_wallet"] == fm) & (s_all["side"] == "BUY") & (s_all["token_id"] == win_tok)]
            usd = b["price"] * b["size"]
            pre_std = float(usd[b["timestamp"] < base["t_jump"]].sum())
            pre_loo = float(usd[b["timestamp"] < t_loo].sum()) if t_loo else float("nan")
            rows.append({"event_id": eid, "event_title": m["event_title"], "condition_id": cid,
                         "question": m["question"], "winner": m["winner"], "first_mover": fm,
                         "t_jump": base["t_jump"], "t_jump_loo": t_loo,
                         "shift_hours": (t_loo - base["t_jump"]) / 3600 if t_loo else float("nan"),
                         "fm_win_buy_pre_std": round(pre_std, 2), "fm_win_buy_pre_loo": round(pre_loo, 2)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    big = df[df["fm_win_buy_pre_loo"] - df["fm_win_buy_pre_std"] >= 1000]
    print(f"clocked markets {len(df)}; leave-one-out clock later than the standard one: "
          f"{int((df['shift_hours'] > 0).sum())}; first movers gaining $1,000+ of pre-clock winning buys: "
          f"{len(big)} ({big['first_mover'].nunique()} wallets, {big['event_id'].nunique()} events)", file=sys.stderr)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 50)
    print(big.sort_values("fm_win_buy_pre_loo", ascending=False)
          [["event_title", "question", "first_mover", "shift_hours", "fm_win_buy_pre_std", "fm_win_buy_pre_loo"]]
          .head(40).to_string(index=False), file=sys.stderr)


if __name__ == "__main__":
    main()
