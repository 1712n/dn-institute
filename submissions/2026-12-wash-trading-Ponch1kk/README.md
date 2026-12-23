# Wash Trading Investigation - Challenge #1236

Reproducible market surveillance investigation of 1 week of trade execution data (`2026-09-21` to `2026-09-27`) for Inca Digital Challenge [#1236](https://github.com/1712n/dn-institute/issues/1236).

## Structure

- `REPORT.md` - Full investigation report (methodology, findings, false positives, limitations).
- `code/run_analysis.py` - Deterministic Python pipeline generating all CSV findings and figures.
- `findings/` - Structured CSV outputs (`flagged_clusters.csv`, `suspicious_pairs.csv`, `flagged_accounts.csv`, `daily_summary.csv`).
- `figures/` - Publication-quality PNG visualizations.
- `requirements.txt` - Python dependencies.

## Quick Start

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -r requirements.txt

python code/run_analysis.py --data /path/to/trades.csv --out .
```
