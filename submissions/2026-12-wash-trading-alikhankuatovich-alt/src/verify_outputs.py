"""Automated reconciliation and quality check for issue #1236 deliverables."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
FINDINGS_DIR = BASE_DIR / "findings"
FIGURES_DIR = BASE_DIR / "figures"

EXPECTED_CSVS = [
    "cases_summary.csv",
    "flagged_accounts.csv",
    "flagged_pairs.csv",
    "flagged_trades_evidence.csv",
    "audit_and_sensitivity.csv",
]


def check_findings() -> list[str]:
    errors: list[str] = []
    for fname in EXPECTED_CSVS:
        p = FINDINGS_DIR / fname
        if not p.exists():
            errors.append(f"Missing CSV: {p}")
    if errors:
        return errors

    cases = pd.read_csv(FINDINGS_DIR / "cases_summary.csv")
    accs = pd.read_csv(FINDINGS_DIR / "flagged_accounts.csv")
    pairs = pd.read_csv(FINDINGS_DIR / "flagged_pairs.csv")
    ev = pd.read_csv(FINDINGS_DIR / "flagged_trades_evidence.csv")
    audit = pd.read_csv(FINDINGS_DIR / "audit_and_sensitivity.csv")

    if len(cases) != 5:
        errors.append(f"Expected 5 cases in cases_summary.csv, found {len(cases)}")

    # Reconcile account membership between cases_summary and flagged_accounts
    case_acc_ids: set[int] = set()
    for row in cases.itertuples(index=False):
        ids = {int(x) for x in str(row.account_ids).split(";") if x}
        if len(ids) != int(row.n_accounts):
            errors.append(f"{row.case_id}: n_accounts={row.n_accounts} != parsed {len(ids)}")
        case_acc_ids |= ids

    flagged_in_acc = set(accs.loc[accs["is_flagged_case"] == True, "account"].astype(int))
    if case_acc_ids != flagged_in_acc:
        errors.append(f"Account mismatch between cases_summary ({len(case_acc_ids)}) and flagged_accounts ({len(flagged_in_acc)})")

    ctrl_cnt = int((accs["is_flagged_case"] == False).sum())
    if ctrl_cnt < 6:
        errors.append(f"Expected at least 6 benchmark control accounts, found {ctrl_cnt}")

    # Reconcile trade-level evidence against cases_summary
    for cid in ["CASE_1_K10_RING", "CASE_2_PAIR_58_8240", "CASE_3_MICRO_CHURN"]:
        c_row = cases.loc[cases["case_id"] == cid].iloc[0]
        ev_sub = ev.loc[ev["case_id"] == cid]
        if len(ev_sub) != int(c_row["flagged_trades"]):
            errors.append(f"{cid}: evidence rows {len(ev_sub)} != cases_summary {c_row['flagged_trades']}")
        if abs(ev_sub["base_amount"].sum() - float(c_row["flagged_base_vol"])) > 0.05:
            errors.append(f"{cid}: evidence base sum {ev_sub['base_amount'].sum():.4f} != cases_summary {c_row['flagged_base_vol']}")

    # Reconcile K10 and Pair (58,8240) sums in flagged_pairs.csv
    for cid, expected_edges in [("CASE_1_K10_RING", 45), ("CASE_2_PAIR_58_8240", 1), ("CASE_4_MM_SUBACCOUNT_FLEET", 28)]:
        p_sub = pairs.loc[pairs["pair_group"] == cid]
        c_row = cases.loc[cases["case_id"] == cid].iloc[0]
        if len(p_sub) != expected_edges:
            errors.append(f"{cid}: expected {expected_edges} edges in flagged_pairs.csv, found {len(p_sub)}")
        if int(p_sub["trades"].sum()) != int(c_row["flagged_trades"]):
            errors.append(f"{cid}: flagged_pairs trades sum {p_sub['trades'].sum()} != cases_summary {c_row['flagged_trades']}")
        if abs(p_sub["base_vol"].sum() - float(c_row["flagged_base_vol"])) > 0.05:
            errors.append(f"{cid}: flagged_pairs base sum {p_sub['base_vol'].sum():.2f} != cases_summary {c_row['flagged_base_vol']}")

    # Verify STP unresolved == 0 in audit
    stp_notes = audit.loc[audit["metric"] == "stp_permutation_runs", "notes"].iloc[0]
    if "unresolved=0" not in str(stp_notes):
        errors.append(f"STP permutation null had unresolved self-matches: {stp_notes}")

    # Check zero direct self-trades in trade evidence
    if int((ev["user_taker_id"] == ev["user_maker_id"]).sum()) != 0:
        errors.append("Found direct self-trade in flagged_trades_evidence.csv")

    return errors


def check_report_and_figures() -> list[str]:
    errors: list[str] = []
    report_path = BASE_DIR / "REPORT.md"
    readme_path = BASE_DIR / "README.md"
    for p in [report_path, readme_path]:
        if not p.exists():
            errors.append(f"Missing markdown file: {p}")
            continue
        text = p.read_text(encoding="utf-8")
        if "\u2014" in text or "\u2013" in text:
            errors.append(f"Disallowed em/en dash found in {p.name}")
        # Check for non-ASCII emoji characters
        if re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", text):
            errors.append(f"Emoji character found in {p.name}")
        # Verify relative image and CSV links resolve
        for m in re.finditer(r"!?\[[^\]]*\]\(([^)]+)\)", text):
            target = m.group(1)
            if target.startswith("http://") or target.startswith("https://") or target.startswith("#"):
                continue
            resolved = (p.parent / target).resolve()
            if not resolved.exists():
                errors.append(f"Broken relative link in {p.name}: {target}")
    if not FIGURES_DIR.exists() or len(list(FIGURES_DIR.glob("*.png"))) < 4:
        errors.append(f"Expected at least 4 PNG figures in {FIGURES_DIR}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify reconciliation of findings and report style.")
    parser.add_argument("--check-all", action="store_true", help="Also validate REPORT.md, README.md, and figures/")
    args = parser.parse_args()

    errs = check_findings()
    if args.check_all:
        errs.extend(check_report_and_figures())

    if errs:
        print("VERIFICATION FAILED:")
        for e in errs:
            print(f"  - {e}")
        sys.exit(1)
    print("VERIFICATION PASSED: all CSV reconciliations" + (" and report/figure checks" if args.check_all else "") + " succeeded.")


if __name__ == "__main__":
    main()
