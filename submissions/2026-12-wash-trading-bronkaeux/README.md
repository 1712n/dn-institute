# Wash Trading Investigation

Submission for issue [#1236](https://github.com/1712n/dn-institute/issues/1236).

Start with **[REPORT.md](REPORT.md)**: method, findings and conclusions.

## Files

| File | What is inside |
|---|---|
| `REPORT.md` | The report |
| `wash_trading.ipynb` | The main analysis, step by step |
| `extra_checks.ipynb` | Extra checks that gave nothing new or confirmed case 1 |
| `findings/findings.csv` | One row per case |
| `findings/flagged_accounts.csv` | The accounts of each case |
| `findings/flagged_trades.csv` | All trades between these accounts. `source_row` is the line number in the original file |
| `figures/` | Charts used in the report |

## How to run

1. Install Python 3.11 or newer and the libraries: `pip install -r requirements.txt`
2. Download [the challenge dataset](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view?usp=drive_link) and save it as `data/xms-challenge-data.csv` in this folder. The file is about 34 MB, so it is not included here.
3. Start Jupyter with `jupyter notebook`, open `wash_trading.ipynb` and choose **Run > Run All Cells**.

The notebook creates the files in `findings/` and `figures/` again.

## Use of AI

I used an AI assistant (Claude) for coding, checking and the English text. The two main ideas are mine: measuring the volume behind each 1% price move, and building a report on the main partners of every account.
