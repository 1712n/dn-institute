# Wash trading surveillance · September 2026

This [investigation for challenge #1236](https://github.com/1712n/dn-institute/issues/1236) examines 634,866 executions. Two patterns warrant review. Accounts 58 and 8240 completed 237 equal-size round trips. A separate ten-account network formed 29 directed loops within five minutes. The two groups account for 0.6112% of total base volume. The data do not establish intent or common ownership.

The [report](REPORT.md) explains the evidence and competing explanations. The [case ledger](findings/suspicious_transactions.csv) links all 2,097 selected executions to source rows.

## Reproduce

Use Python 3.12 with the original [`xms-challenge-data.csv`](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view?usp=drive_link) one directory above this folder. Run from this folder in a clean environment.

```bash
python -m pip install -r requirements.txt
python -m src.main
python -m unittest discover -s tests -v
```

The pipeline accepts `--data /path/to/xms-challenge-data.csv`. Tests expect the default placement. Input SHA-256 is `4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`. No network calls are made during analysis. Keep Python assertions enabled. The program overwrites analytical CSVs and charts. The written interpretation is specific to this extract. Assertions deliberately check the discovered cohort before running case-specific diagnostics. The two lead IDs are fixed in those follow-up tests. This is research code for this file.

## What to inspect

- [Summary](findings/investigation_summary.csv) gives single-count totals. Scopes overlap. Only pair plus network equals union. Each external scope counts executions crossing that cohort’s boundary.
- [Source profile](findings/profile.csv), [repeated terms](findings/repeated_terms.csv), [five-minute bars](findings/market_5min.csv) and [hourly bars](findings/market_h.csv) describe the tape. Bars include occupied intervals only. Range is 10,000 × (high / low − 1). The price chart leaves empty hours blank.
- [All accounts](findings/account_metrics.csv) and [review accounts](findings/suspicious_accounts.csv) use base units. Gross is buys plus sells, net is buys less sells, imbalance is net / gross. HHI sums squared counterparty volume fractions. Reciprocal is one less the sum of absolute bilateral nets divided by gross. Passive share uses maker rows. Repeat share counts rows after the first occurrence of the same account, price and size. Tied share counts zero gaps over all rows. Average gap includes ties. Review fields restrict flows to selected executions.
- [Pair table](findings/suspicious_account_pairs.csv) orders IDs numerically. Net refers to the lower ID. Seed indicates an edge passing the initial screen. The transaction ledger uses one-based file lines including the header. Block is the bilateral round number. Outside line identifies the first unrelated row sharing time, price and taker side for a lead execution. Clock error is signed distance to the nearest five-minute mark in seconds.
- [Clock slots](findings/clock_slots.csv) count distinct outside times around each mark. [Randomizations](findings/randomization.csv), [hourly permutations](findings/cycles.csv) and [local permutations](findings/cycles_local.csv) put observations in draw 0. [Loop detail](findings/loop_detail.csv) includes every consecutive directed closure regardless of duration. Filter seconds to 300 for the primary test. [Sensitivity](findings/sensitivity.csv) varies one criterion at a time.
- Change screening defaults in `src/network_analysis.py`, score weights in `src/risk_scoring.py` and the clock windows in `src/anomaly_detection.py`. Permutations use seed 1236. Pillow uses Arial where installed and a bundled fallback elsewhere.

## Related analyses

Other submissions discuss the [account network](https://github.com/1712n/dn-institute/pull/1237), [coincident executions](https://github.com/1712n/dn-institute/pull/1241) and [bilateral reversals](https://github.com/1712n/dn-institute/pull/1242). This analysis tests whether the pair skips scheduled trades when outside activity is sparse and how often directed loops persist after controlling for local timing and taker side.
