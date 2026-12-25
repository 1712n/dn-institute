"""Synthetic unit tests for wash-trading accounting, dedup, value-transfer, and plotting."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src.pipeline import _connect_and_prepare, run_analysis
from src.plots import generate_figures


def _write_csv(path: Path, rows: list[dict]) -> Path:
    df = pd.DataFrame(rows)
    df.to_csv(path, index=False)
    return path


def test_dedup_breaks_inventory_conservation_on_legitimate_multifills(tmp_path: Path) -> None:
    """Prove that naive exact-row dedup destroys pooled zero-inventory balance when a
    ring sweeps equal-size resting maker clips at the same millisecond."""
    rows: list[dict] = []
    ts_base = pd.Timestamp("2026-09-21 00:00:00")

    for i in range(40):
        rows.append(
            {
                "time_exchange": (ts_base + pd.Timedelta(seconds=i)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                "price": 10.0,
                "base_amount": 5.0,
                "taker_side": "BUY" if i % 2 == 0 else "SELL",
                "user_taker_id": 500 + (i % 5),
                "user_maker_id": 600 + (i % 5),
            }
        )

    # Synthetic 3-account ring {1, 2, 3}: 120 internal trades at 10.0
    for i in range(120):
        a = [1, 2, 3][i % 3]
        b = [1, 2, 3][(i + 1) % 3]
        rows.append(
            {
                "time_exchange": (ts_base + pd.Timedelta(seconds=100 + i)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                "price": 10.0,
                "base_amount": 50.0,
                "taker_side": "BUY" if i % 2 == 0 else "SELL",
                "user_taker_id": a,
                "user_maker_id": b,
            }
        )

    # Ring buys 20 tokens via TWO identical-ms, identical-size fills of 10.0 from maker 900
    for _ in range(2):
        rows.append(
            {
                "time_exchange": "2026-09-21 00:10:00.123",
                "price": 10.0,
                "base_amount": 10.0,
                "taker_side": "BUY",
                "user_taker_id": 1,
                "user_maker_id": 900,
            }
        )
    # Ring sells exactly 20 tokens externally to close flat (0.000000)
    rows.append(
        {
            "time_exchange": "2026-09-21 00:12:00.000",
            "price": 10.0,
            "base_amount": 20.0,
            "taker_side": "SELL",
            "user_taker_id": 2,
            "user_maker_id": 901,
        }
    )

    csv_path = _write_csv(tmp_path / "synthetic_multifill.csv", rows)
    artifacts = run_analysis(csv_path, outputs_dir=tmp_path / "out", n_perm=100, seed=7)

    assert len(artifacts.flagged_clusters) == 1
    assert artifacts.k10_accounts == [1, 2, 3]

    ext_dedup = artifacts.dedup_proof[artifacts.dedup_proof["scope"].str.endswith("_external")].iloc[0]
    assert int(ext_dedup["extra_dup_rows"]) == 1
    assert float(ext_dedup["group_taker_pct_in_dups"]) == 100.0
    assert float(ext_dedup["raw_pooled_net_base"]) == pytest.approx(0.0, abs=1e-6)
    assert float(ext_dedup["dedup_pooled_net_base"]) == pytest.approx(-10.0, abs=1e-6)
    assert float(ext_dedup["dedup_inventory_error_base"]) == pytest.approx(-10.0, abs=1e-6)

    # Smoke-test figure generation on synthetic artifacts
    figs = generate_figures(artifacts, tmp_path / "figs")
    assert len(figs) >= 3
    for p in figs:
        assert p.exists() and p.stat().st_size > 1000


def test_value_transfer_scanner_catches_injected_off_market_laundering(tmp_path: Path) -> None:
    """Positive control: verify SQL value-transfer scanner detects an injected 80 bps
    off-market bilateral PnL transfer pair even on unsorted input rows."""
    rows: list[dict] = []
    ts_base = pd.Timestamp("2026-09-21 00:00:00")

    for i in range(80):
        rows.append(
            {
                "time_exchange": (ts_base + pd.Timedelta(seconds=i * 2)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                "price": 10.00,
                "base_amount": 50.0,
                "taker_side": "BUY" if i % 2 == 0 else "SELL",
                "user_taker_id": 200 + (i % 4),
                "user_maker_id": 300 + (i % 4),
            }
        )

    for i in range(10):
        rows.append(
            {
                "time_exchange": (ts_base + pd.Timedelta(seconds=30 + i * 5, milliseconds=500)).strftime(
                    "%Y-%m-%d %H:%M:%S.%f"
                )[:-3],
                "price": 9.92,
                "base_amount": 300.0,
                "taker_side": "BUY",
                "user_taker_id": 10,
                "user_maker_id": 20,
            }
        )

    # Inject 5 direct self-trades at 9.90 that MUST NOT be counted as bilateral value transfer
    for i in range(5):
        rows.append(
            {
                "time_exchange": (ts_base + pd.Timedelta(seconds=100 + i * 2)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                "price": 9.90,
                "base_amount": 2000.0,
                "taker_side": "BUY",
                "user_taker_id": 77,
                "user_maker_id": 77,
            }
        )

    csv_path = _write_csv(tmp_path / "synthetic_vt.csv", rows)
    con = _connect_and_prepare(csv_path)
    vt = con.execute("SELECT * FROM v_value_transfer_scan").df()
    con.close()

    pair = vt[(vt["acct_a"] == 10) & (vt["acct_b"] == 20)]
    assert len(pair) == 1
    assert float(pair.iloc[0]["abs_edge_bps"]) == pytest.approx(80.65, abs=0.5)
    assert float(pair.iloc[0]["net_edge_to_a_usd"]) == pytest.approx(240.0, abs=1.0)
    # Self-trades must be excluded from bilateral transfer scan
    assert len(vt[(vt["acct_a"] == 77) & (vt["acct_b"] == 77)]) == 0


def test_blank_taker_side_rejected_by_schema_validation(tmp_path: Path) -> None:
    """Blank/NULL taker_side must raise ValueError instead of corrupting buyer/seller IDs."""
    csv_path = _write_csv(
        tmp_path / "bad_side.csv",
        [
            {
                "time_exchange": "2026-09-21 00:00:00.000",
                "price": 10.0,
                "base_amount": 1.0,
                "taker_side": "",
                "user_taker_id": 2,
                "user_maker_id": 1,
            }
        ],
    )
    with pytest.raises(ValueError, match="malformed rows"):
        _connect_and_prepare(csv_path)


def test_fee_sensitivity_math_and_buyer_seller_mapping(tmp_path: Path) -> None:
    """Verify SELL taker mapping and exact non-zero maker/taker fee arithmetic."""
    rows: list[dict] = []
    ts_base = pd.Timestamp("2026-09-21 00:00:00")

    for i in range(30):
        rows.append(
            {
                "time_exchange": (ts_base + pd.Timedelta(seconds=i)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                "price": 10.0,
                "base_amount": 5.0,
                "taker_side": "BUY",
                "user_taker_id": 700 + (i % 3),
                "user_maker_id": 800 + (i % 3),
            }
        )

    # Pair {58, 8240}: 120 balanced internal trades ($1,000 each -> $120k maker + $120k taker)
    for i in range(120):
        t_id, m_id, side = (58, 8240, "BUY") if i % 2 == 0 else (58, 8240, "SELL")
        rows.append(
            {
                "time_exchange": (ts_base + pd.Timedelta(seconds=50 + i)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                "price": 10.0,
                "base_amount": 100.0,
                "taker_side": side,
                "user_taker_id": t_id,
                "user_maker_id": m_id,
            }
        )

    # External taker trades: buy 100 at 10.50 ($1,050), sell 100 at 9.50 ($950) -> -$100 gross loss
    # Total maker leg vol = $120,000; total taker leg vol = $122,000; total leg vol = $242,000
    rows.append(
        {
            "time_exchange": "2026-09-21 00:20:00.000",
            "price": 10.50,
            "base_amount": 100.0,
            "taker_side": "BUY",
            "user_taker_id": 58,
            "user_maker_id": 999,
        }
    )
    rows.append(
        {
            "time_exchange": "2026-09-21 00:21:00.000",
            "price": 9.50,
            "base_amount": 100.0,
            "taker_side": "SELL",
            "user_taker_id": 58,
            "user_maker_id": 999,
        }
    )

    csv_path = _write_csv(tmp_path / "synthetic_pair.csv", rows)
    artifacts = run_analysis(csv_path, outputs_dir=tmp_path / "out", n_perm=100, seed=11)

    assert len(artifacts.flagged_clusters) == 1
    row = artifacts.flagged_clusters.iloc[0]
    assert row["cluster_id"] == "PAIR_58_8240"
    assert float(row["pooled_net_base"]) == pytest.approx(0.0, abs=1e-6)
    assert float(row["pooled_gross_mtm_pnl_usd"]) == pytest.approx(-100.0, abs=1e-2)

    # Verify non-zero rebate schedule: -1.0 bps maker on $120k (-$12.00) + 1.5 bps taker on $122k (+$18.30) = $6.30
    rebate_tier = artifacts.fee_sensitivity[
        artifacts.fee_sensitivity["fee_schedule"] == "Deep institutional MM rebate"
    ].iloc[0]
    assert float(rebate_tier["estimated_fees_usd"]) == pytest.approx(6.30, abs=1e-2)
    assert float(rebate_tier["net_pnl_after_fees_usd"]) == pytest.approx(-106.30, abs=1e-2)
    assert bool(rebate_tier["profitable_after_fees"]) is False

    # Verify Standard Pro tier: +1.0 bps maker ($12.00) + 3.0 bps taker ($36.60) = $48.60
    pro_tier = artifacts.fee_sensitivity[
        artifacts.fee_sensitivity["fee_schedule"] == "Standard Pro tier"
    ].iloc[0]
    assert float(pro_tier["estimated_fees_usd"]) == pytest.approx(48.60, abs=1e-2)
    assert float(pro_tier["net_pnl_after_fees_usd"]) == pytest.approx(-148.60, abs=1e-2)
    assert float(pro_tier["net_pnl_after_fees_bps_leg"]) == pytest.approx(-148.60 / 242000.0 * 10000.0, abs=0.02)
