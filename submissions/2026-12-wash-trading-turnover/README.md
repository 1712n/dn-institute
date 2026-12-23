# Short-horizon turnover investigation

Submission for [DN Institute challenge #1236](https://github.com/1712n/dn-institute/issues/1236). The [report](REPORT.md) covers venue-wide screening, account comparisons and cases for review.

## Reproduce

Use Python 3.13. Download `xms-challenge-data.csv` from the [challenge dataset](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view). From this submission directory, run:

```sh
python -m pip install -r requirements.txt
python analysis.py --data /path/to/xms-challenge-data.csv
```

The script checks the input SHA-256 (`4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`) and writes all CSVs and figures. Use `--out path/to/output` to reproduce them in a separate directory. The figures use Matplotlib's bundled font.

## Findings files

| File | Contents |
|---|---|
| [overview.csv](findings/overview.csv), [daily.csv](findings/daily.csv) | Data coverage, apparent duplicates, direct self-executions and market turnover. |
| [accounts.csv](findings/accounts.csv), [pairs.csv](findings/pairs.csv) | All accounts and pairs with at least 20 executions. Pair cash flow and net base use the perspective of the lower account ID (`a`). |
| [matched_peers.csv](findings/matched_peers.csv), [account_capacity.csv](findings/account_capacity.csv) | Case comparison cohorts and the maximum eligible base quantity with each account's offsets unrestricted or restricted to the same counterparty. |
| [case_sensitivity.csv](findings/case_sensitivity.csv), [case_sessions.csv](findings/case_sessions.csv) | Case outcomes with alternative data assumptions and session-level detail. |
| [case_offsets.csv](findings/case_offsets.csv) | Offset allocations at 60 seconds for accounts and 330 seconds for pairs. Open/close CSV line numbers are one-based physical lines, with the header on line 1. A partial fill can contribute to several allocations. |
| [2199_sweeps.csv](findings/2199_sweeps.csv), [2199_reference.csv](findings/2199_reference.csv) | Account 2199's two execution batches and the local price context excluding that account. |
| [58_8240_clip_check.csv](findings/58_8240_clip_check.csv) | Consecutive two-fill checks for the bilateral reference case, including source lines and elapsed seconds. |
| [reference_group_accounts.csv](findings/reference_group_accounts.csv), [reference_group_overview.csv](findings/reference_group_overview.csv) | Internal and external base flows for the ten-account reference group, plus rapid offsets on internal fills. |
| [maker_baseline.csv](findings/maker_baseline.csv), [679_7936_final_burst.csv](findings/679_7936_final_burst.csv) | Time- and side-matched maker comparisons with size-band sensitivity, and the four original source rows for the final 679 / 7936 cross. |

`offset_quote` counts each allocated quantity at both leg prices. `offset_base_share` uses twice the one-way matched quantity divided by total base turnover. `offset_return_bps` is matched cash flow divided by both-leg quote turnover, scaled by 10,000. Offset composition shares such as `same_peer_share` use offset quote turnover as the denominator. Empty ratios indicate an undefined denominator.

Exchange timestamps are used as supplied. Prices and cash flows are in quote units because the export does not label the quote currency. Account turnover is measured from each account's own legs. The pair tables count executions once at market level.

In the maker comparison, `all_observed_quote` includes all fills with the maker. `actual_covered_quote` includes only strata with background fills from other takers. `quote_coverage` is calculated across all of the case taker's quote turnover in the selected scope.

For account 679, `week_common_support` contains the same focal fills for both 60-second maker comparisons. Those fills account for 49.8% of its weekly turnover and have background trades in the same minute, side and size band. In `case_sensitivity.csv`, `without_counterparty_6233` reruns the 367 screen after excluding its largest counterparty.
