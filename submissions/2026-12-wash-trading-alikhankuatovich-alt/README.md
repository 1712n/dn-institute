# Wash Trading Investigation Challenge (Issue #1236)

Independent market surveillance investigation for [DN Institute Issue #1236](https://github.com/1712n/dn-institute/issues/1236).

## Deliverables

- [REPORT.md](REPORT.md): Full investigation report covering methodology, tiered findings, false-positive controls, sensitivity checks, data limitations, and compliance escalation steps.
- [findings/cases_summary.csv](findings/cases_summary.csv): Executive registry of the 5 algorithmically discovered cases (2 Tier 1 wash-trading flags and 3 Tier 2 operational/watchlist cases).
- [findings/flagged_accounts.csv](findings/flagged_accounts.csv): Account-level behavioral, inventory, counterparty, and cadence metrics for all 35 case accounts and 10 non-flagged benchmark controls.
- [findings/flagged_pairs.csv](findings/flagged_pairs.csv): Pair-level STP-enforced stratified null test statistics, Benjamini-Hochberg FDR q-values, and bilateral ping-pong latency metrics.
- [findings/flagged_trades_evidence.csv](findings/flagged_trades_evidence.csv): Transaction-level audit trail for Tier 1 cases (`CASE_1_K10_RING`, `CASE_2_PAIR_58_8240`) and Tier 2 micro-churn (`CASE_3_MICRO_CHURN`).
- [findings/audit_and_sensitivity.csv](findings/audit_and_sensitivity.csv): Data quality audit, off-market price print negative check, deduplication sensitivity, split-week stability, and FDR cutoff robustness.
- `figures/`: Five PNG charts referenced in `REPORT.md`.

## Reproducing the Analysis

The raw 34.4 MB dataset (`xms-challenge-data.csv`) is excluded from git via `.gitignore` and downloaded directly from the Google Drive link in Issue #1236 with SHA-256 verification.

From this directory (`submissions/2026-12-wash-trading-alikhankuatovich-alt/`):

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 1. Download and verify dataset SHA-256
python src/download_data.py

# 2. Run vectorized investigation pipeline (~70 seconds for 500 STP-enforced permutations)
python src/run_investigation.py --perms 500 --seed 42

# 3. Generate all report charts
python src/make_charts.py

# 4. Run automated reconciliation, link, and style checks
python src/verify_outputs.py --check-all
```

## Directory Layout

```text
submissions/2026-12-wash-trading-alikhankuatovich-alt/
  .gitignore
  README.md
  REPORT.md
  requirements.txt
  src/
    download_data.py
    run_investigation.py
    make_charts.py
    verify_outputs.py
  findings/
    cases_summary.csv
    flagged_accounts.csv
    flagged_pairs.csv
    flagged_trades_evidence.csv
    audit_and_sensitivity.csv
  figures/
    fig1_market_overview_and_anomalies.png
    fig2_pair_null_model_and_multiscale.png
    fig3_k10_clique_and_pooled_inventory.png
    fig4_pingpong_microstructure.png
    fig5_controls_and_fleet8.png
```
