# Reproduce the wash trading investigation

See the [report](REPORT.md) for the findings. The input is the original [CSV from issue #1236](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view?usp=drive_link). Download it without opening and re-saving it in a spreadsheet. Keep the raw file outside this directory.

The scripts use only the Python standard library and were tested with Python 3.12.3. From this directory, run the following commands, replacing the input path with the downloaded file.

```sh
python3 -B -m unittest -v
python3 -B analysis.py /path/to/xms-challenge-data.csv
```

The script checks the input SHA-256 before parsing it. The expected value is `4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`. It prints the market totals, split ranges and sensitivity checks and regenerates the five CSVs and two SVGs. To compare a fresh run with the included results without overwriting them, use an empty output directory.

```sh
python3 -B analysis.py /path/to/xms-challenge-data.csv --out /tmp/wash-check
diff -r findings /tmp/wash-check/findings
cmp coverage.svg /tmp/wash-check/coverage.svg
cmp sizing.svg /tmp/wash-check/sizing.svg
```

## How to read the files

Times use the source clock. No time zone is supplied. Input line numbers count the header as line 1. Lists within fields use spaces. The script counts each fill once for market totals and uses integer tenths of base and ten-thousandths of price. Quote volume is price times base with no currency assumed. A buy increases the taker's base balance and decreases the maker's. A sell reverses those signs.

| File | Unit and interpretation |
| --- | --- |
| [pairs.csv](findings/pairs.csv) | One eligible unordered pair in Sep 21-23. Counts refer to multi-maker batches in each taker direction. The minimum share is the smallest fraction supplied by the partner across both directions. Selected pairs define membership. |
| [accounts.csv](findings/accounts.csv) | One member over the full week, including maker and taker activity. Gross internal base appears on both participants' records, so halve its sum for market volume. Net fields are signed changes over the sample. |
| [batches.csv](findings/batches.csv) | One member taker, timestamp and side. Lines identify all fills and the internal subset. The ratio is blank unless both quantities are positive. Prior lines are the outside rows of the nearest qualifying earlier batch. Prior and future lags are positive milliseconds, blank if no match exists. |
| [coverage.csv](findings/coverage.csv) | Match counts by period, taker population and number of distinct prices. Early covers Sep 21-23 and late covers Sep 24-27. Single and multi sum to all. Windows are strict and cumulative. References can cross a date boundary. |
| [triangles.csv](findings/triangles.csv) | One combination of three same-price rows linking three distinct accounts in a directed seller-to-buyer cycle within 5,000 ms inclusive. Sizes follow source line order. Overlapping combinations can reuse fills. |

The analysis and report were prepared with AI assistance. Other submissions for this issue also identify the ten accounts. The focus here is the split of quantities across makers and the timing of complete price sets. The scripts derive membership directly from the challenge CSV.
