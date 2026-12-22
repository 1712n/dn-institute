# Wash-trading investigation

See [report.md](report.md).

## Run
Python 3.13. Download the challenge dataset (not committed here).

    pip install -r requirements.txt
    python analyze.py path/to/xms-challenge-data.csv --out results
    python cycles3.py path/to/xms-challenge-data.csv

The random seed is fixed; `analyze.py` takes about a minute.
