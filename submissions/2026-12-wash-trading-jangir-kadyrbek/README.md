# Wash trading check for issue 1236

The report is in REPORT.md. The code is one file, analysis.py. It was run with Python 3.11.

The dataset is not included. Download it from the link in the issue, then run:

```
pip install -r requirements.txt
python analysis.py --data path/to/xms-challenge-data.csv --out .
```

It takes less than a minute and rewrites the files in findings and figures. The shuffles use a fixed seed, so the numbers come out the same every time.
