# Wash Trading Investigation (Issue #1236) - Economic, Accounting, and Tape-Integrity Forensics

Reproducible DuckDB SQL and Python investigation of one week of spot trade executions (`xms-challenge-data.csv`) for [1712n/dn-institute#1236](https://github.com/1712n/dn-institute/issues/1236).

## Main deliverables

- [REPORT.md](REPORT.md): concise investigation report covering Tier 1 review flags (`RING_K10`, `PAIR_58_8240`), the tape-integrity deduplication proof, pre-fee and post-fee economics, the market-wide value-transfer negative result, cleared false-positive controls (`MM8`, 10416, directional whale flow, volatility sweeps), limitations, and exchange data requests.
- `sql/`: four readable DuckDB SQL scripts (`01_tape_integrity.sql`, `02_account_economics.sql`, `03_bilateral_and_value_transfer.sql`, `04_price_impact_and_controls.sql`) covering tape integrity, account ledgers, bilateral edges and value-transfer screening, and price deviations / parallel-maker controls with no hardcoded suspect IDs. Post-trade price impact (10s, 60s, 300s) and Monte Carlo null models run in `src/pipeline.py`.
- `outputs/`: six structured CSV tables regenerated deterministically from the raw tape:
  - `flagged_clusters_summary.csv`
  - `flagged_accounts_ledger.csv`
  - `dedup_integrity_proof.csv`
  - `fee_sensitivity_matrix.csv`
  - `negative_controls_and_cleared.csv`
  - `tape_and_audit_summary.csv`
- `figures/`: four PNG figures referenced in `REPORT.md`.
- `tests/test_pipeline.py`: synthetic unit tests verifying buyer/seller mapping, multi-fill deduplication failure, non-zero fee-tier math, figure generation, and positive-control detection of an injected 80 bps bilateral value-transfer pair.

## Setup and reproduction

Download `xms-challenge-data.csv` from the challenge issue link (`sha256: 4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`, 634,866 rows) and place it anywhere outside the repository (the raw 34 MB CSV is not committed).

Using `pip`:

```bash
cd submissions/2026-12-wash-trading-bestmark1
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
python -m src.run_all --data /path/to/xms-challenge-data.csv
```

Or using `uv`:

```bash
cd submissions/2026-12-wash-trading-bestmark1
uv run --extra dev pytest -q
uv run python -m src.run_all --data /path/to/xms-challenge-data.csv
```

## Reproducibility notes

- DuckDB runs single-threaded (`SET threads = 1`) over a sorted trade table (`ORDER BY ts, raw_seq`) and Monte Carlo null models use a fixed seed (`--seed 42`, `--n-perm 2000`), so repeated runs produce byte-identical CSV outputs.
- All discovery thresholds and economic labels are data-driven in `src/pipeline.py` and `src/plots.py`, with zero hardcoded suspect account IDs.
