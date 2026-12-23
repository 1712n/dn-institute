# Wash Trading Investigation Challenge #1236 - ErickGlow

- Report: [REPORT.md](REPORT.md)
- Findings: [findings/](findings) - `findings_summary.csv` plus raw detector outputs for all accounts and pairs
- Figures: [figures/](figures)
- Code: [analysis.py](analysis.py)

## Run

```bash
pip install -r requirements.txt
python analysis.py --data /path/to/xms-challenge-data.csv --out .
```

The dataset is not committed (~ 34 MB). Download it from the link in issue #1236.
Python 3.10+; the run takes under a minute and regenerates `findings/` and `figures/`.
