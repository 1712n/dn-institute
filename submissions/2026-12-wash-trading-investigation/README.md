# Wash Trading Investigation Challenge (Issue #1236)

Submission for [issue #1236](https://github.com/1712n/dn-institute/issues/1236). The full investigation report is in `REPORT.md`. Structured CSV outputs live in `findings/`, charts live in `figures/`, and all reproducible analysis code lives in `code/`.

## Reproducing the analysis

Requires Python 3.10+ and the packages listed in `code/requirements.txt`. From this folder (`submissions/2026-12-wash-trading-investigation/`):

```bash
pip install -r code/requirements.txt
python code/download_data.py
python code/run_investigation.py
python code/make_charts.py
python code/verify_outputs.py
```

If you already have `xms-challenge-data.csv` downloaded locally, pass `--input /path/to/xms-challenge-data.csv` to `run_investigation.py` and `make_charts.py` instead of running `download_data.py`.

`download_data.py` fetches the official challenge CSV from the Google Drive link in issue #1236 into `raw_data/xms-challenge-data.csv` (gitignored) and checks its exact size (`34,417,375` bytes) and SHA-256 (`4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`).

`run_investigation.py` executes single-threaded in DuckDB with fixed random seed (`42`), so repeated runs reproduce all 8 files in `findings/` byte-for-byte in under 15 seconds. `make_charts.py` regenerates all 6 figures in `figures/`. `verify_outputs.py` checks cross-file math invariants, figure links, prose formatting rules, and headline numbers quoted in `REPORT.md`.

## File manifest

Code:
- `code/requirements.txt`: Python dependencies.
- `code/download_data.py`: Downloads and SHA-256 verifies `xms-challenge-data.csv`.
- `code/run_investigation.py`: Runs hygiene checks, hourly role-aware and side-aware null model, cluster discovery, pooled inventory tests, false-positive controls, and deduplication sensitivity checks.
- `code/make_charts.py`: Regenerates all 6 figures in `figures/`.
- `code/verify_outputs.py`: Runs automated consistency and integrity checks across CSVs, charts, and `REPORT.md`.

Findings (CSV):
- `findings/summary_metrics.csv`: Single-source-of-truth table of dataset, cluster, control, and statistical metrics cited in `REPORT.md`.
- `findings/flagged_clusters.csv`: Summary of Tier 1 wash-trading schemes and Tier 2 review cohorts with evidence and alternative explanations.
- `findings/flagged_accounts.csv`: Account-level metrics for all 12 Tier 1 accounts, 14 Tier 2 review accounts, and 29 false-positive control accounts (55 accounts total).
- `findings/flagged_pairs.csv`: Notable and statistically significant counterparty pairs under the hourly role-aware configuration null, with Poisson p-values and Benjamini-Hochberg FDR q-values.
- `findings/k10_edge_matrix.csv`: Complete 45-edge pairwise breakdown of the 10-account K10 clique, including the Core-3 sub-triangle flag.
- `findings/pair_58_8240_trades.csv`: All 474 bilateral trades of pair `{58, 8240}` with 5-minute clock grid offsets and exact mirror-pair flags.
- `findings/false_positive_controls.csv`: Five documented legitimate trading archetypes that trigger naive single-metric wash rules.
- `findings/sensitivity_checks.csv`: Side-by-side comparison of raw (634,866 rows) vs deduplicated (628,170 rows) trade tapes.

Figures:
- `figures/fig1_market_overview_and_wash_timeline.png`: Seven-day price, market volume, and Tier 1 direct wash share.
- `figures/fig2_null_model_volcano.png`: Role-aware trade lift vs bilateral reciprocity across all 18,416 pairs with >= 5 trades.
- `figures/fig3_k10_clique_and_inventory_proof.png`: K10 10x10 edge matrix and individual vs pooled inventory trajectories.
- `figures/fig4_pair_58_8240_clockwork.png`: Daily campaign switch-on and 5-minute clock offset histogram for `{58, 8240}`.
- `figures/fig5_tier2_anomalies_5487_and_g10.png`: Account 5487 churn-before-dump timeline and Clone-8 vs G10 vs K10 multi-account comparison.
- `figures/fig6_false_positive_controls.png`: One-way TWAP explanation of the `:11`/`:41` market spike and volume-lift vs trade-lift bias on small-clip pairs.
