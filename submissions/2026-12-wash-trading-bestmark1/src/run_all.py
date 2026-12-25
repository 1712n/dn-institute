"""CLI entry point to reproduce all CSV outputs and PNG figures in one command."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.pipeline import run_analysis
from src.plots import generate_figures


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run wash-trading economic and accounting forensics pipeline."
    )
    parser.add_argument(
        "--data",
        type=Path,
        required=True,
        help="Path to xms-challenge-data.csv",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Submission root directory where outputs/ and figures/ will be written.",
    )
    parser.add_argument(
        "--n-perm",
        type=int,
        default=2000,
        help="Number of Monte Carlo permutations for null models (default: 2000).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for deterministic null models (default: 42).",
    )
    args = parser.parse_args()

    if not args.data.exists():
        raise FileNotFoundError(f"Input dataset not found: {args.data}")

    outputs_dir = args.out_dir / "outputs"
    figures_dir = args.out_dir / "figures"

    artifacts = run_analysis(
        args.data,
        outputs_dir=outputs_dir,
        n_perm=args.n_perm,
        seed=args.seed,
    )
    fig_paths = generate_figures(artifacts, figures_dir)

    ov = artifacts.tape_overview
    print("=== TAPE OVERVIEW ===")
    print(
        f"Rows: {int(ov['total_rows']):,} | Accounts: {int(ov['unique_accounts']):,} | "
        f"Quote Vol: ${float(ov['total_quote_volume']):,.2f} | Direct Self-Trades: {int(ov['direct_self_trades'])}"
    )
    print("\n=== TIER 1 FLAGGED CLUSTERS ===")
    cols = [
        "cluster_id",
        "n_accounts",
        "internal_trades",
        "external_trades",
        "member_leg_quote_vol_usd",
        "internal_leg_share_pct",
        "ext_taker_share_pct",
        "pooled_net_base",
        "pooled_gross_mtm_pnl_usd",
        "hourly_vol_enrichment_x",
        "hourly_p_value",
    ]
    print(artifacts.flagged_clusters[cols].to_string(index=False))

    print("\n=== DEDUP INTEGRITY PROOF ===")
    print(artifacts.dedup_proof.to_string(index=False))

    print("\n=== NEGATIVE CONTROLS & CLEARED CASES ===")
    print(
        artifacts.negative_controls[
            ["control_id", "n_accounts", "member_leg_quote_vol_usd", "internal_leg_share_pct", "key_metric"]
        ].to_string(index=False)
    )

    print(f"\nWrote 6 CSVs to {outputs_dir} and {len(fig_paths)} PNGs to {figures_dir}.")


if __name__ == "__main__":
    main()
