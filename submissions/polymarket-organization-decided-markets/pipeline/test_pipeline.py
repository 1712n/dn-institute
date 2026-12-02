"""Tests of the rules everything else rests on, on small hand-built cases. No test
reads the study's data, so they run anywhere the requirements are installed.

Usage: python -m unittest test_pipeline     (from this folder)
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import duckdb
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

import books
import check
import config as C
import final_rebuild
import market_clock
import signals
import tiers

COND_A, COND_B, COND_C = ("0x" + c * 64 for c in "abc")
TAPE_COLS = ["proxy_wallet", "side", "token_id", "condition_id", "size", "price", "timestamp",
             "transaction_hash", "is_taker"]


def row(wallet, side, token, cond, size, price, ts, tx="0x1", taker=True):
    return dict(zip(TAPE_COLS, (wallet, side, token, cond, float(size), float(price), ts, tx, taker)))


class FeeCorrection(unittest.TestCase):
    def test_short_taker_buy_is_repaired_from_its_maker_legs(self):
        tape = pd.DataFrame([row("t", "BUY", "yes", COND_A, 99, 0.5, 1, "0xa", True),
                             row("m", "SELL", "yes", COND_A, 100, 0.5, 1, "0xa", False)])
        fixed, n = books.correct_fee_rows(tape)
        self.assertEqual(n, 1)
        taker = fixed[fixed["is_taker"]].iloc[0]
        self.assertAlmostEqual(taker["size"], 99.5)  # half the gap: the fee is taken once
        self.assertAlmostEqual(taker["size"] * taker["price"], 50.0)  # the cash the maker legs imply

    def test_complement_maker_leg_counts_its_cash_at_one_minus_price(self):
        tape = pd.DataFrame([row("t", "BUY", "yes", COND_A, 99, 0.4, 1, "0xa", True),
                             row("m", "BUY", "no", COND_A, 100, 0.6, 1, "0xa", False)])
        fixed, n = books.correct_fee_rows(tape)
        self.assertEqual(n, 1)
        taker = fixed[fixed["is_taker"]].iloc[0]
        self.assertAlmostEqual(taker["size"] * taker["price"], 40.0)

    def test_complete_fills_and_taker_sells_are_left_alone(self):
        whole = [row("t", "BUY", "yes", COND_A, 100, 0.5, 1, "0xa", True),
                 row("m", "SELL", "yes", COND_A, 100, 0.5, 1, "0xa", False)]
        sell = [row("t", "SELL", "yes", COND_A, 99, 0.5, 2, "0xb", True),
                row("m", "BUY", "yes", COND_A, 100, 0.5, 2, "0xb", False)]
        fixed, n = books.correct_fee_rows(pd.DataFrame(whole + sell))
        self.assertEqual(n, 0)
        self.assertEqual(fixed["size"].tolist(), [100.0, 100.0, 99.0, 100.0])


class Positions(unittest.TestCase):
    def test_net_shares_and_cost_after_a_partial_sale(self):
        tape = pd.DataFrame([row("w", "BUY", "yes", COND_A, 100, 0.2, 1, taker=False),
                             row("w", "SELL", "yes", COND_A, 40, 0.5, 2)])
        p = books.positions(tape).iloc[0]
        self.assertAlmostEqual(p["shares"], 60.0)
        self.assertAlmostEqual(p["cost"], 0.0)
        self.assertAlmostEqual(p["vwap_buy"], 0.2)  # entry price reads buys only
        self.assertAlmostEqual(p["maker_usd"], 20.0)

    def test_peak_tape_stops_where_the_wallet_held_most(self):
        tape = pd.DataFrame([row("w", "BUY", "yes", COND_A, 100, 0.5, 1, "0x1"),
                             row("w", "BUY", "yes", COND_A, 100, 0.5, 2, "0x2"),
                             row("w", "SELL", "yes", COND_A, 200, 0.9, 3, "0x3")])
        self.assertEqual(books.peak_tape(tape)["timestamp"].tolist(), [1, 2])


class EventBooks(unittest.TestCase):
    """A negative-risk event with three outcomes; A wins."""

    def setUp(self):
        self.pop = pd.DataFrame({
            "condition_id": [COND_A, COND_B, COND_C], "token_yes": ["ya", "yb", "yc"], "token_no": ["na", "nb", "nc"],
            "winner_index": [0.0, 1.0, 1.0], "winner": ["Yes", "No", "No"], "neg_risk": [True] * 3,
            "question": ["A?", "B?", "C?"], "end_date": ["2026-01-01"] * 3, "event_id": ["1"] * 3})

    def book(self, fills, tape_extra=()):
        tape = pd.DataFrame(list(fills) + list(tape_extra))
        pos = books.positions(tape[tape["proxy_wallet"] == "w"])
        return books.event_books(pos, self.pop, tape=tape).iloc[0]

    def test_long_shot_on_the_winner(self):
        b = self.book([row("w", "BUY", "ya", COND_A, 100, 0.2, 1)])
        self.assertAlmostEqual(b["cost_usd"], 20.0)
        self.assertAlmostEqual(b["best_payoff_usd"], 100.0)
        self.assertAlmostEqual(b["leverage"], 5.0)
        self.assertAlmostEqual(b["coherence"], 1.0)
        self.assertAlmostEqual(b["p_breakeven"], 0.2)  # the book covers its cost only if A wins
        self.assertTrue(b["won_payoff"])

    def test_no_on_two_favourites_is_scored_as_the_basket_it_is(self):
        """NO on B and C at 90 cents pays 200 if A wins, 100 otherwise, against a
        cost of 180: only A covers it, however likely a single NO looks."""
        b = self.book([row("w", "BUY", "nb", COND_B, 100, 0.9, 1), row("w", "BUY", "nc", COND_C, 100, 0.9, 1)],
                      [row("o", "BUY", "ya", COND_A, 10, 0.3, 1)])
        self.assertAlmostEqual(b["cost_usd"], 180.0)
        self.assertAlmostEqual(b["best_payoff_usd"], 200.0)
        self.assertAlmostEqual(b["p_breakeven"], 0.3)  # the market's price for A, which it never traded
        self.assertTrue(b["won_payoff"])

    def test_a_book_on_a_loser_does_not_win(self):
        b = self.book([row("w", "BUY", "yb", COND_B, 100, 0.2, 1)])
        self.assertFalse(b["won_payoff"])
        self.assertAlmostEqual(b["realized_payoff_usd"], 0.0)


class MarketClock(unittest.TestCase):
    H = 3600

    def series(self, moves):
        rows = [{"timestamp": t, "win_px": p, "size": s, "price": p, "proxy_wallet": w} for t, p, s, w in moves]
        return pd.DataFrame(rows)

    def test_the_clock_is_the_first_fill_of_the_first_bin_with_real_flow(self):
        t0 = 1_000 * 900  # a bin boundary
        calm = [(t0 - 60 * self.H + i * self.H, 0.10, 100, "x") for i in range(10)]
        dust = [(t0 - 6 * self.H, 0.60, 1, "dust")]  # above the level but under $200 of flow: not a move
        move = [(t0, 0.30, 1000, "mover"), (t0 + 60, 0.45, 1000, "y"), (t0 + 2 * self.H, 0.90, 1000, "z")]
        c = market_clock.clock_for_market(self.series(calm + dust + move))
        self.assertEqual(c["first_mover"], "mover")
        self.assertEqual(c["t_jump"], t0)
        self.assertEqual(c["t_cross"], t0 + 2 * self.H)
        self.assertAlmostEqual(c["p_pre"], 0.10)
        self.assertTrue(c["surprise"])

    def test_a_winner_never_below_one_half_has_no_clock(self):
        self.assertIsNone(market_clock.clock_for_market(self.series([(1, 0.7, 10, "a"), (2, 0.9, 10, "b")])))


class Score(unittest.TestCase):
    def frame(self, **over):
        base = {"proxy_wallet": ["w"], "event_id": ["1"], "cost_usd": [100_000.0], "coherence": [1.0],
                "p_breakeven": [0.2], "implied_p_best": [0.2], "leverage": [5.0], "worst_leverage": [0.0],
                "breakeven_inconsistent": [False]}
        return pd.DataFrame({**base, **over})

    def test_score_is_the_product_of_its_four_factors(self):
        ranked, _ = signals.score(self.frame())
        self.assertAlmostEqual(ranked["score"].iloc[0], 2.0 * 1.0 * 0.8 * 1.0)  # log10(100) x coherence x odds x asymmetry

    def test_a_near_riskless_short_scores_almost_nothing_on_asymmetry(self):
        ranked, _ = signals.score(self.frame(leverage=[1.05]))
        self.assertAlmostEqual(ranked["asymmetry"].iloc[0], 0.2)
        self.assertAlmostEqual(ranked["score"].iloc[0], 2.0 * 1.0 * 0.8 * 0.2)

    def test_exclusions_are_recorded_not_silent(self):
        for over, reason, kw in ((dict(cost_usd=[1_000.0]), "below_cost_floor", {}),
                                 (dict(worst_leverage=[0.95]), "riskless", {}),
                                 (dict(breakeven_inconsistent=[True]), "price_index_inconsistent", {}),
                                 ({}, "placebo_event", {"placebo": {"1"}}),
                                 ({}, "market_maker", {"mm_tags": {"w": True}})):
            ranked, full = signals.score(self.frame(**over), **kw)
            self.assertTrue(ranked.empty, reason)
            self.assertIn(reason, full["excluded"].iloc[0])

    def test_a_rank_does_not_depend_on_row_order(self):
        rows = (("b", "1", 1.0), ("a", "2", 1.0), ("a", "1", 1.0), ("c", "3", 5.0))  # leverage 1.0 scores exactly 0
        books = pd.concat([self.frame(proxy_wallet=[w], event_id=[e], leverage=[lev]) for w, e, lev in rows], ignore_index=True)
        first, _ = signals.score(books)
        self.assertEqual(list(first["proxy_wallet"] + first["event_id"]), ["c3", "a1", "a2", "b1"])
        for seed in range(8):
            again, _ = signals.score(books.sample(frac=1, random_state=seed))
            self.assertEqual(list(again["proxy_wallet"] + again["event_id"]), ["c3", "a1", "a2", "b1"])

    def test_book_tables_are_read_in_one_order(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "books.parquet"
            pd.DataFrame({"proxy_wallet": ["b", "a", "a"], "event_id": ["2", "2", "1"]}).to_parquet(p)
            got = signals.load_books(p)
        self.assertEqual(list(got["event_id"] + got["proxy_wallet"]), ["1a", "2a", "2b"])


class MakerRebates(unittest.TestCase):
    def test_duplicates_coverage_and_the_window(self):
        rows = [("0xAA", 1, 1.0, "activity"), ("0xaa", 1, 1.0, "pulled"),  # the same payment, pulled twice
                ("0xbb", 2, 2.0, "pulled"),
                ("0xcc", int(pd.Timestamp(C.WINDOW_END).timestamp()), 3.0, "pulled"),  # the window end is exclusive
                ("0xdd", int(pd.Timestamp(C.WINDOW_START).timestamp()), 4.0, "pulled")]
        r = pd.DataFrame(rows, columns=["proxy_wallet", "timestamp", "usdc_size", "source"]).assign(type="MAKER_REBATE")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(C, "CANON", Path(d)):
            r.to_parquet(Path(d) / "maker_rebates.parquet", index=False)
            pd.DataFrame({"proxy_wallet": ["0xaa"], "status": ["ok"]}).to_csv(Path(d) / "rebate_check.csv", index=False)
            self.assertEqual(tiers.maker_rebates("profiled")["rebate_rows"].to_dict(), {"0xaa": 1})
            self.assertEqual(tiers.maker_rebates("full").loc["0xaa", "rebate_rows"], 1)
            self.assertEqual(len(tiers.maker_rebates("full")), 4)
            self.assertEqual(set(tiers.maker_rebates("full_window").index), {"0xdd"})


class WindowRule(unittest.TestCase):
    def test_events_are_kept_on_their_close_time_in_any_timestamp_format(self):
        sweep = [{"id": "in_plain", "closedTime": "2026-01-01T00:00:00Z"},
                 {"id": "in_micro", "closedTime": "2026-01-01T00:00:00.123456Z"},  # once silently dropped
                 {"id": "before", "closedTime": "2025-10-30T15:35:49Z"},
                 {"id": "end_edge", "closedTime": C.WINDOW_END},  # the window end is exclusive
                 {"id": "open_edge", "closedTime": C.WINDOW_START}]
        pop = pd.DataFrame({"event_id": [e["id"] for e in sweep] + ["no_time"], "event_title": "t", "event_end": "x"})
        with tempfile.TemporaryDirectory() as d, mock.patch.object(C, "CANON", Path(d)), \
                mock.patch.object(final_rebuild, "SWEEP", Path(d) / "sweep.jsonl"):
            (Path(d) / "sweep.jsonl").write_text("\n".join(json.dumps(e) for e in sweep), encoding="utf-8")
            pop.to_csv(Path(d) / "population.csv", index=False)
            total, kept = final_rebuild.window_population(Path(d))
            self.assertEqual((total, kept), (6, 3))
            got = set(pd.read_csv(Path(d) / "population.csv", dtype=str)["event_id"])
            self.assertEqual(got, {"in_plain", "in_micro", "open_edge"})
            out = pd.read_csv(Path(d) / "window_excluded_events.csv", dtype=str).set_index("event_id")["reason"]
            self.assertEqual(out["no_time"], "no closedTime")
            self.assertEqual(out["end_edge"], "closed after the window ended")


class FirstBuyTime(unittest.TestCase):
    def test_a_buy_at_the_public_clock_second_is_not_before_it(self):
        import anticipation
        clock = pd.Timestamp("2025-12-04T03:04:11Z").timestamp()  # the Google event's public clock
        b = pd.DataFrame({"proxy_wallet": "w", "side": "BUY", "token_id": "yes", "size": 40.0, "usd": 2.0,
                          "timestamp": [clock, clock + 60], "usd_t": [2.0 * clock, 2.0 * (clock + 60)]})
        out = anticipation.finish(anticipation.split(b, clock + 3600), clock + 3600)
        first = out.loc["w", "first_pre_utc"]
        self.assertEqual(first, "2025-12-04 03:04:11")  # once floored to "03:04", which read as before the clock
        self.assertGreaterEqual(pd.Timestamp(first, tz="UTC").timestamp(), clock)


class TapeReader(unittest.TestCase):
    """The packed parts and the per-market files must read back the same."""

    def rows(self, cond, n, ts0):
        return pd.DataFrame({"proxy_wallet": [f"w{i}" for i in range(n)], "side": "BUY", "token_id": "yes",
                             "condition_id": cond, "size": np.arange(1.0, n + 1), "price": 0.5,
                             "timestamp": [ts0 - i for i in range(n)],  # newest first, as the API returns them
                             "transaction_hash": "0x1", "is_taker": True})

    def test_packed_parts_keep_market_order_and_collected_row_order(self):
        a, b = self.rows(COND_A, 3, 100), self.rows(COND_B, 2, 200)
        with tempfile.TemporaryDirectory() as d:
            whole, packed = Path(d) / "whole", Path(d) / "packed"
            whole.mkdir(), packed.mkdir()
            a.to_parquet(whole / f"{COND_A}.parquet", index=False)
            b.to_parquet(whole / f"{COND_B}.parquet", index=False)
            with pq.ParquetWriter(packed / "tapes_part_01.parquet",
                                  pa.Schema.from_pandas(a.assign(tape_row=0), preserve_index=False)) as w:
                for f in (b, a):  # one row group per market, not in the order asked for
                    w.write_table(pa.Table.from_pandas(f.assign(tape_row=range(len(f))), preserve_index=False))
            ids = [COND_A, COND_B, COND_C]  # a market with no trades is simply absent
            con = duckdb.connect()
            with mock.patch.object(C, "TAPES", whole):
                one = books.load_tapes(con, ids)
            with mock.patch.object(C, "TAPES", packed):
                two = books.load_tapes(con, ids)
            pd.testing.assert_frame_equal(one, two[one.columns], check_dtype=False)

    def test_a_missing_tape_folder_stops_the_run(self):
        with mock.patch.object(C, "TAPES", Path("no/such/folder")), self.assertRaises(SystemExit):
            books.load_tapes(duckdb.connect(), [COND_A])


class ReportCheck(unittest.TestCase):
    def test_authoring_notes_are_removed_and_the_step_is_idempotent(self):
        src = "a\n\n<!-- a note\nover two lines -->\n\nb\n\n\n\nc\n"
        self.assertEqual(check.strip_notes(src), "a\n\nb\n\nc\n")
        self.assertEqual(check.strip_notes(check.strip_notes(src)), "a\n\nb\n\nc\n")

    def test_content_hash_sees_row_order_and_values(self):
        f = pd.DataFrame({"a": [1, 2], "b": [0.5, None]})
        self.assertEqual(check.content_sha256(f), check.content_sha256(f.copy()))
        self.assertNotEqual(check.content_sha256(f), check.content_sha256(f.iloc[::-1].reset_index(drop=True)))


if __name__ == "__main__":
    unittest.main()
