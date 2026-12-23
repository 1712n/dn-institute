# Fast turnover and copied orders

Submission for [challenge #1236](https://github.com/1712n/dn-institute/issues/1236). Start with the [report](REPORT.md).

## Run it

Python 3.13. Download `xms-challenge-data.csv` from the [challenge dataset](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view), then from this directory:

```sh
python -m pip install -r requirements.txt
python analysis.py --data /path/to/xms-challenge-data.csv
```

It takes about a minute. The script checks the SHA-256 of the input (`4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`) and rewrites `findings` and `figures`. Add `--out some/dir` to write elsewhere.

`analysis.py` loads the data, measures turnover and writes the case files. `linked_orders.py` groups fills into orders and runs the follower scan. `case_checks.py` runs the same tests on every group and checks the single-account cases. `charts.py` draws the figures.

## Findings

| File | Contents |
|---|---|
| [cases.csv](findings/cases.csv) | One row per case: priority, evidence, ordinary explanation, what would change the view. |
| [flagged_accounts.csv](findings/flagged_accounts.csv), [flagged_trades.csv](findings/flagged_trades.csv) | Accounts and source rows behind each case. |
| [follower_scan.csv](findings/follower_scan.csv), [follower_sensitivity.csv](findings/follower_sensitivity.csv) | Every tested pair with its shifted control, and the result under other settings. |
| [follower_links.csv](findings/follower_links.csv), [follower_groups.csv](findings/follower_groups.csv) | Lag and size of each same-side link that passed, and the groups they form. |
| [367_orders.csv](findings/367_orders.csv), [367_price_move.csv](findings/367_price_move.csv), [order_context.csv](findings/order_context.csv) | Orders of 367 with follower lags, the price move before them, and timing against volatile minutes. |
| [fast_takers.csv](findings/fast_takers.csv) | Large takers that reverse at least 80% of turnover in a minute. |
| [679_final_orders.csv](findings/679_final_orders.csv), [679_final_window.csv](findings/679_final_window.csv), [679_7936_final_burst.csv](findings/679_7936_final_burst.csv) | The last 29 minutes of 679, and its four last fills with 7936. |
| [large_orders.csv](findings/large_orders.csv), [maker_baseline.csv](findings/maker_baseline.csv) | Share of large orders filled by 7936, and maker shares against other takers by time, side and size. |
| [58_8240_clip_check.csv](findings/58_8240_clip_check.csv) | The 237 two-fill blocks. |
| [reference_group_overview.csv](findings/reference_group_overview.csv), [reference_group_accounts.csv](findings/reference_group_accounts.csv) | The ten accounts, with and without repeated rows. |
| [group_tests.csv](findings/group_tests.csv) | Every group on one scale: trades inside it, the expected count, and how often members take the same side. |
| [3044_10228_orders.csv](findings/3044_10228_orders.csv) | The 47 mirrored orders and what each pair cost. |
| [outside_prints.csv](findings/outside_prints.csv), [outside_prints_accounts.csv](findings/outside_prints_accounts.csv) | Share of orders with an unrelated trade at the same millisecond, price and side, by group and by account. |
| [5487_unit_orders.csv](findings/5487_unit_orders.csv), [5968_7572_blocks.csv](findings/5968_7572_blocks.csv) | The one-unit orders of 5487, and the two large fills between 5968 and 7572. |
| [2199_sweeps.csv](findings/2199_sweeps.csv), [2199_reference.csv](findings/2199_reference.csv) | Trades of 2199 and prices of other accounts around them. |
| [accounts.csv](findings/accounts.csv), [pairs.csv](findings/pairs.csv) | Turnover measures for accounts and pairs with at least 20 executions. |
| [case_sensitivity.csv](findings/case_sensitivity.csv), [case_sessions.csv](findings/case_sessions.csv), [case_offsets.csv](findings/case_offsets.csv) | The turnover cases under other assumptions, by session and by matched quantity. |
| [account_capacity.csv](findings/account_capacity.csv), [matched_peers.csv](findings/matched_peers.csv) | How much could be offset with the same counterparty, and similar accounts for comparison. |
| [overview.csv](findings/overview.csv), [daily.csv](findings/daily.csv) | Coverage and totals. |

## Units

Amounts called quote are price times base quantity. The file does not name the currency. Times are as supplied.

`offset_share` is matched turnover on both legs divided by the account's turnover. `offset_return_bps` is cash flow divided by matched turnover on both legs, so a full round trip costs about twice that relative to its one-way size. In the pair files each execution counts once and signs follow the lower account ID. `csv_line` is the line in the source file, with the header on line 1.

In `maker_baseline.csv`, `covered_fills` and `actual_covered_quote` count only fills with other takers in the same bucket. `week_common_support` applies both comparisons to the same fills.
