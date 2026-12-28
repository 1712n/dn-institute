# Bilateral execution review

[Investigation report](REPORT.md) for [DN Institute issue #1236](https://github.com/1712n/dn-institute/issues/1236). This directory contains the descriptive analysis, three findings tables and three figures.

## Run

Download [the original CSV from the challenge](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view?usp=drive_link) outside this directory. Keep the original file order and line endings. The script checks SHA-256 `4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414` before using line references.

Tested on Windows with Python 3.14.8. In a virtual environment, run these commands from this directory. Replace the input path with the location of your download.

```sh
python -m pip install -r requirements.txt
python analysis.py --input "/path/to/xms-challenge-data.csv"
```

The default run replaces the generated files under `findings/` and `figures/` beside the script. To write a separate copy, append `--output "/path/to/check"`. The script reads only the supplied CSV. It uses no notebook state, network services or random draws. Run with assertions enabled. Checks cover directions, partner totals, unique source lines, timing and cash reconciliation. The script prints the screen sizes, account flows, leading pairs and delay summaries.

## Read the outputs

- [pair_screening.csv](findings/pair_screening.csv) contains the eligible comparison set plus any threshold hits in either version of the tape. All pairs enter the initial calculation. IDs are sorted numerically. Each share uses the named account's gross base volume. The original filter uses executions. The separate comparison uses pair events. Rank 1 has the highest matched event share. Ties share the lowest applicable rank. The suffix `_dedup` indicates that only the first copy of each identical six-field record was retained.
- [round_trips.csv](findings/round_trips.csv) contains consecutive doublets for 58 and 8240. Each reference is a physical CSV line number with the header on line 1. These references are local to the specified file. The two legs have opposite buyers and equal base quantities. The lag is in seconds. Quote flows are signed before fees. Filter on `included_15m` to isolate the main matches. This consecutive construction reproduces the general matching count for this pair only.
- [case_summary.csv](findings/case_summary.csv) has one value per scenario, section, account if applicable, scope and metric. The screen section summarizes the entire tape and the eligible comparison. The market section contains the pair numerator and market denominator for the week and each active date. The account section separates mutual, external and total flows. Blank account IDs indicate aggregate rows.

Shares are fractions unless a metric ends in `_pct` (percent) or `_bp` (basis points). The account metrics `flat_1bp` and `maker_minus1_taker5` are net quote flows after hypothetical charges, in quote units. The second schedule credits one basis point of maker turnover and charges five on taker turnover. The zero-cost case is `net_quote`. No fee rounding is applied per fill. The timing metric `within_6s` is the fraction of unique timestamps within six seconds of a five-minute boundary. All times use the source clock.

The report discusses prior exploratory checks as a limitation. This code reproduces the descriptive findings and figures only. It makes no inferential claim. Account IDs identify records in the challenge, not verified owners.
