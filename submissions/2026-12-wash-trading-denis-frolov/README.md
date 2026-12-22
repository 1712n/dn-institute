# Reproduce the execution study

Read the [investigation](REPORT.md) for [issue 1236](https://github.com/1712n/dn-institute/issues/1236). The input is the organizer's [xms-challenge-data.csv](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view). Download the original 34,417,375-byte file without opening and resaving it in a spreadsheet. The analysis verifies SHA-256 `4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`. No credentials or network calls are needed to analyze it.

From this directory with Python 3.13 (tested on 3.13.3), install the pinned packages in an isolated environment. Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe analysis.py C:\path\to\xms-challenge-data.csv --out replay
```

Linux or macOS:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python analysis.py /path/to/xms-challenge-data.csv --out replay
```

Compare the generated CSVs under `replay/findings` and `replay/sensitivity` to the corresponding directories here. The default output is the script directory. Figures are generated with the non-interactive Agg backend and may render slightly differently across platforms. The report is written separately. Seeds are fixed in the script.

## How to audit a finding

- Source references use physical CSV lines with the header on line 1. `time` uses the full exchange timestamp. No time zone conversion is made. Buyer is the taker on BUY and the maker on SELL. Quote value is base amount times price. Both are positive. Net changes are buys less sells.
- [Ledger](findings/ledger.csv) rows describe overlapping subsets. `repeated` counts extra copies beyond the first. `accounts` includes counterparties. `market_pct` is a percentage of one-sided tape quote turnover.
- `role_*.csv` contains accounts with at least ten grouped observations in each role. Fields ending in `_size` count groups, `_mean` is a fraction with a matching row, and `score` is the lower of the two rates. `support` is the smaller count. [Screen stability](findings/screen_stability.csv) gives denominators for each threshold.
- [Anchored rows](findings/anchored_rows.csv) gives the first matching outside line where available. A blank means this particular fill has no outside match. [Direct rows](findings/direct_rows.csv) records the signed base movement and running bilateral change of the lower ID. [Mirror events](findings/mirror_events.csv) gives all constituent source lines separated by pipes. Packet times are milliseconds from September 21 midnight. Signed packet quantities are in tenths of a base unit. `gap_pct` divides by the larger size, while `offset_pct` uses their sum. `cost_bps` uses sell VWAP as the denominator.
- [Affected minutes](findings/affected_minutes.csv) lists only minutes with an affected fill. The retained range excludes all four IDs, the mirror range excludes only the paired taker packets. One tick here means 0.0001 price units for arithmetic, without assuming the venue's minimum price increment.
- [Core edges](findings/core_edges.csv) lists each link once. `share` is the share of the first ID's passive quote volume taken by the second ID and `reverse` is the converse. [Core rows](findings/core_rows.csv) uses the full taker packet for `packet_quote`. [External rows](findings/external_rows.csv) records signed flow in tenths of a base unit from the member's perspective. [Aggregated flows](findings/external_flow_5m.csv) and [account balances](findings/core_accounts.csv) use base units. Offset and maker/taker share columns are fractions.
- [Sensitivity](sensitivity/) keeps the first copy of each identical six-field row and reruns the same screens and controls. The original source line numbers are retained.

## Scope and disclosure

This is an exploratory reconstruction from the challenge tape. Other public submission summaries were inspected for overlap before the analysis. Several account IDs recur in those summaries. The investigation here tests simultaneous outside price matches, the sensitivity of market extrema to removing specific fills, and timing alignment after internal trades are stripped out. AI assistance was used for analysis, code, figures and drafting.
