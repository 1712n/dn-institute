# Wash Trading Investigation Challenge (Issue #1236)

Submission for [issue #1236](https://github.com/1712n/dn-institute/issues/1236). The report is in `REPORT.md`. CSV outputs live in `findings/`, charts in `figures/`, and the analysis code in `code/`.

## Reproducing the analysis

Python 3.12 or newer is required by the pinned packages; the committed outputs were produced on Python 3.13. The packages are pinned in `code/requirements.txt`. From this folder (`submissions/2026-12-wash-trading-investigation/`):

```bash
pip install -r code/requirements.txt
python code/download_data.py
python code/run_investigation.py
python code/permutation_null.py
python code/make_charts.py
python code/verify_outputs.py
```

`download_data.py` fetches the challenge CSV from the Google Drive link in issue #1236 into `raw_data/xms-challenge-data.csv` (gitignored). It checks the size (34,417,375 bytes) and SHA-256 (`4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`) before replacing the target file.

If the CSV is elsewhere, pass `--input /path/to/xms-challenge-data.csv` to `run_investigation.py`, `permutation_null.py` and `make_charts.py`. If the input file is missing, `run_investigation.py` stops with an error unless `--download` is passed, in which case it downloads the file first. All three scripts check the dataset hash before running.

`run_investigation.py` runs single-threaded in DuckDB with a fixed random seed (42), so repeated runs reproduce 9 of the 10 files in `findings/` byte for byte. It takes about 25 seconds. `permutation_null.py` writes the tenth, `findings/permutation_null.csv`, single-threaded with its own fixed seed (1236), in about 3 minutes. The CSVs are written with LF line endings on every platform. `make_charts.py` regenerates the 6 figures in `figures/`, reading cohorts and numbers from `findings/`.

`verify_outputs.py` checks that the CSVs agree with each other (Tier 1 trade totals, the K10 edge matrix, the pooled K10 net position, the pair {58, 8240} trade file, the deduplication rows, the base row of the gate table, the permutation draw count and seed), that the six figures exist and are PNG files, that `REPORT.md` quotes the headline metrics as they appear in `findings/summary_metrics.csv`, and that every number in `REPORT.md` matches a value in the summary-level CSVs at the precision printed. A short allowlist in the script covers method parameters such as the Tier 1 gates. The number check shows that each number exists in the CSVs, not that it sits next to the right claim. It prints each number it cannot trace.

## File manifest

Code:
- `code/requirements.txt`: pinned Python dependencies.
- `code/download_data.py`: downloads `xms-challenge-data.csv` and verifies its size and SHA-256.
- `code/run_investigation.py`: data checks, the hourly role-aware and side-aware null model (with event-level and 5-minute and 1-minute variants), the Tier 1 screen, cluster discovery, pooled inventory tests, churn detection, false-positive controls and deduplication checks.
- `code/permutation_null.py`: permutation check of the event-level, 1-minute null, shuffling makers within each stratum.
- `code/make_charts.py`: regenerates the 6 figures in `figures/`.
- `code/verify_outputs.py`: consistency checks across the CSVs, figures and `REPORT.md`.

Findings (CSV):
- `findings/summary_metrics.csv`: dataset, cluster, control and robustness metrics cited in `REPORT.md`.
- `findings/flagged_clusters.csv`: Tier 1 and Tier 2 cohorts with evidence and alternative explanations.
- `findings/flagged_accounts.csv`: account-level metrics for the 12 Tier 1 accounts, 14 Tier 2 accounts and 29 control accounts.
- `findings/flagged_pairs.csv`: Tier 1, Tier 2, control and background pairs under the hourly role-aware null, with Poisson p-values and Benjamini-Hochberg q-values (ranking scores).
- `findings/k10_edge_matrix.csv`: the 45 edges of the K10 group, with the Core-3 flag.
- `findings/pair_58_8240_trades.csv`: the 474 bilateral trades of pair {58, 8240} with 5-minute grid offsets and mirror-pair flags.
- `findings/false_positive_controls.csv`: five trading archetypes that trip single-metric wash rules, with the benign explanation for each.
- `findings/sensitivity_checks.csv`: raw tape against deduplicated tape, and the 5-minute and 1-minute null strata.
- `findings/gate_sensitivity.csv`: the Tier 1 screen with one gate changed at a time, edges kept and other pairs admitted.
- `findings/permutation_null.csv`: largest pair lift across 1,000 maker permutations, against the weakest Tier 1 edge at the same unit and strata.

Figures:
- `figures/fig1_market_overview_and_tier1_timeline.png`: seven-day price, market volume and Tier 1 share of hourly notional.
- `figures/fig2_null_model_volcano.png`: role-aware trade lift against reciprocity for pairs with at least 5 trades.
- `figures/fig3_k10_clique_and_pooled_inventory.png`: K10 edge matrix and individual against pooled inventory.
- `figures/fig4_pair_58_8240_clockwork.png`: daily campaign and 5-minute clock offsets for {58, 8240}.
- `figures/fig5_tier2_anomalies_5487_and_g10.png`: account 5487 churn-to-sale timeline and the Clone-8, G10 and K10 comparison.
- `figures/fig6_false_positive_controls.png`: TWAP explanation of the :11/:41 spike and volume lift against trade lift for small-clip pairs.
