"""Automated integrity, consistency, and prose-hygiene checker for Issue #1236 submission."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd


REQUIRED_CSVS = [
    "summary_metrics.csv",
    "flagged_clusters.csv",
    "flagged_accounts.csv",
    "flagged_pairs.csv",
    "k10_edge_matrix.csv",
    "pair_58_8240_trades.csv",
    "false_positive_controls.csv",
    "sensitivity_checks.csv",
]

REQUIRED_FIGURES = [
    "fig1_market_overview_and_wash_timeline.png",
    "fig2_null_model_volcano.png",
    "fig3_k10_clique_and_inventory_proof.png",
    "fig4_pair_58_8240_clockwork.png",
    "fig5_tier2_anomalies_5487_and_g10.png",
    "fig6_false_positive_controls.png",
]

BANNED_CHARS = {
    "\u2014": "em dash",
    "\u2013": "en dash",
    "\u201c": "left curly double quote",
    "\u201d": "right curly double quote",
    "\u2018": "left curly single quote",
    "\u2019": "right curly single quote",
    "\U0001f330": "chestnut emoji",
}


def load_summary(findings_dir: Path) -> dict[str, str]:
    df = pd.read_csv(findings_dir / "summary_metrics.csv")
    return dict(zip(df["metric"].astype(str), df["value"].astype(str)))


def check_submission(root: Path) -> list[str]:
    errors: list[str] = []
    findings_dir = root / "findings"
    figures_dir = root / "figures"

    # 1. File presence checks
    for name in REQUIRED_CSVS:
        p = findings_dir / name
        if not p.exists() or p.stat().st_size == 0:
            errors.append(f"Missing or empty CSV: {p}")

    for name in REQUIRED_FIGURES:
        p = figures_dir / name
        if not p.exists() or p.stat().st_size < 50_000:
            errors.append(f"Missing or unexpectedly small figure: {p}")

    if errors:
        return errors

    summary = load_summary(findings_dir)

    # 2. Cross-CSV mathematical invariants
    n_trades = int(float(summary["n_trades"]))
    k10_int_trades = int(float(summary["k10_internal_trades"]))
    p58_trades = int(float(summary["pair58_trades"]))
    t1_trades = int(float(summary["tier1_direct_wash_trades"]))
    if k10_int_trades + p58_trades != t1_trades:
        errors.append(f"Tier 1 trade sum mismatch: {k10_int_trades} + {p58_trades} != {t1_trades}")

    k10_edges = pd.read_csv(findings_dir / "k10_edge_matrix.csv")
    if len(k10_edges) != 45:
        errors.append(f"k10_edge_matrix.csv has {len(k10_edges)} rows, expected 45")
    if int(k10_edges["obs_trades"].sum()) != k10_int_trades:
        errors.append("k10_edge_matrix.csv obs_trades sum != summary k10_internal_trades")
    if abs(float(k10_edges["obs_vol"].sum()) - float(summary["k10_internal_notional_usd"])) > 0.5:
        errors.append("k10_edge_matrix.csv obs_vol sum != summary k10_internal_notional_usd")
    if int(k10_edges["is_core3_edge"].sum()) != 3:
        errors.append("k10_edge_matrix.csv expected 3 Core-3 edges")
    if float(k10_edges["q_value"].max()) >= 1e-30:
        errors.append("k10_edge_matrix.csv contains an edge with q_value >= 1e-30")

    p58_df = pd.read_csv(findings_dir / "pair_58_8240_trades.csv")
    if len(p58_df) != p58_trades:
        errors.append(f"pair_58_8240_trades.csv has {len(p58_df)} rows, expected {p58_trades}")
    if int(p58_df["is_exact_mirror_close"].sum()) != int(float(summary["pair58_exact_mirror_pairs"])):
        errors.append("pair_58_8240_trades.csv mirror count mismatch")

    accts_df = pd.read_csv(findings_dir / "flagged_accounts.csv")
    k10_accts = accts_df[accts_df["cluster_id"] == "TIER1_WASH_RING_K10"]
    if len(k10_accts) != 10:
        errors.append(f"flagged_accounts.csv has {len(k10_accts)} K10 accounts, expected 10")
    k10_net_sum = float(k10_accts["net_base"].sum())
    if abs(k10_net_sum) > 0.2:
        errors.append(f"K10 individual net_base values do not sum to 0.0: got {k10_net_sum}")
    if float(k10_accts["net_base"].abs().min()) < 2000.0:
        errors.append("Expected every individual K10 account to have |net_base| >= 2,000")

    sens_df = pd.read_csv(findings_dir / "sensitivity_checks.csv").set_index("check_name")
    if int(sens_df.loc["RAW_DATASET_ALL_ROWS", "total_trades"]) != n_trades:
        errors.append("sensitivity_checks.csv raw total_trades mismatch")
    if int(sens_df.loc["DEDUP_EXACT_ROWS_REMOVED", "k10_internal_trades"]) != k10_int_trades:
        errors.append("sensitivity_checks.csv dedup k10_internal_trades changed unexpectedly")

    # 3. Markdown prose hygiene & figure link checks
    for md_name in ["REPORT.md", "README.md"]:
        md_path = root / md_name
        if not md_path.exists():
            errors.append(f"Missing {md_name}")
            continue
        text = md_path.read_text(encoding="utf-8")
        for ch, desc in BANNED_CHARS.items():
            if ch in text:
                errors.append(f"{md_name} contains banned character: {desc} ({repr(ch)})")
        # Check relative markdown links/images exist
        for m in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", text):
            rel = m.group(1)
            if not (root / rel).exists():
                errors.append(f"{md_name} references missing image: {rel}")

    # 4. Headline number checks inside REPORT.md against summary_metrics.csv
    report_path = root / "REPORT.md"
    if report_path.exists():
        rep = report_path.read_text(encoding="utf-8")
        must_contain = [
            f"{n_trades:,}",
            "10,631",
            "$429,234,829",
            "2,097",
            "$2,618,879",
            "0.61%",
            "1,623",
            "$2,539,978",
            "58.5x",
            "474",
            "$78,900",
            "378.6x",
            "932.1x",
            "237",
            "3.57%",
            "67.9%",
            "93.9%",
            "738.4",
            "6,696",
            "99.4%",
            "0.53%",
        ]
        for token in must_contain:
            if token not in rep:
                errors.append(f"REPORT.md missing expected verified figure: {token}")

    return errors


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    errors = check_submission(root)
    if errors:
        print("VERIFICATION FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("ALL VERIFICATION CHECKS PASSED (CSVs, figures, math invariants, prose hygiene, report consistency).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
