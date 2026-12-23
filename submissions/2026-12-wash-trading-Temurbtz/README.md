# Reproduce the wash trading investigation

Read the [report](REPORT.md) and download the [original CSV from issue #1236](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view?usp=drive_link). Keep it outside this directory and use the original bytes. The expected SHA-256 is `4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`.

The scripts use the Python standard library only. Python 3.12.3 was used for the included results. Run these commands from this directory, substituting the downloaded file's path.

```sh
python3 -B -m unittest -v
python3 -B analysis.py /path/to/xms-challenge-data.csv
```

The script verifies the input, prints totals and sensitivity checks, then regenerates 12 CSVs and three SVGs. To check the outputs without overwriting them, use an empty directory.

```sh
python3 -B analysis.py /path/to/xms-challenge-data.csv --out /tmp/wash-check
diff -r findings /tmp/wash-check/findings
cmp coverage.svg /tmp/wash-check/coverage.svg
cmp sizing.svg /tmp/wash-check/sizing.svg
cmp permutations.svg /tmp/wash-check/permutations.svg
```

## Conventions

[tape.py](tape.py) retains the exchange clock. The source specifies no time zone. Line 1 is the header. Spaces separate lists of line numbers, IDs or prices within a field. Prices are stored as integer ten-thousandths and base amounts as integer tenths. A buy increases the taker's base and decreases the maker's. A sell reverses these signs. Quote turnover is price times base, with no currency assumed. Market volume counts each execution once.

## Maker concentration and price comparisons

[analysis.py](analysis.py) treats rows with the same timestamp, taker and taker side as one batch, even if other rows intervene. Early means September 21-23 and late means September 24-27. Only early multi-maker batches determine group membership.

| File | Observation |
| --- | --- |
| [pairs.csv](findings/pairs.csv) | Each pair observed in at least three multi-maker batches each way. The smallest partner share across both directions determines selection at 50%. |
| [accounts.csv](findings/accounts.csv) | Gross and signed base by member for the week, across both roles. Divide summed internal gross by two for market volume. |
| [batches.csv](findings/batches.csv) | Every member taker batch. The ratio is blank unless both internal and outside quantities are positive. Prior lines identify the nearest earlier qualifying outside batch after member rows are removed. Lags use positive milliseconds and blanks indicate no match. |
| [coverage.csv](findings/coverage.csv) | Counts by period, taker population and number of distinct prices. Windows are strict, cumulative and can cross a date boundary. Single and multi sum to all. |
| [controls.csv](findings/controls.csv) | Each late multi-price case and its control, if available. Lines identify the first row of each batch. The prior and future columns give the same lag measures used in coverage. |
| [triangles.csv](findings/triangles.csv) | All combinations of three same-price rows linking three distinct accounts in a directed seller-to-buyer cycle within 5,000 ms inclusive. Combinations may reuse fills. |

The price comparison permits extra levels in one reference batch but never combines references. A reference needs a different taker and the same side. The activity comparison selects controls without consulting these match outcomes. For each case in chronological order, choose the nearest unused late batch involving no group members, breaking ties by first line. Require the same side and number of price levels, a separation of 5 seconds to 30 minutes, base quantities within a factor of 1.5 and activity within a factor of two. Activity counts batches with a nonmember taker from 62.5 seconds before the target up to but excluding 2.5 seconds before it. Zero activity matches only zero. The time gap prevents the case and its control from sharing a search window. Separate cases can share references or involve the same participant.

## Quantities, roles and cash

[flow.py](flow.py) uses the order of internal executions to define episodes. No two internal fills in this extract tie in time. The code checks that all internal fills belong to a complete episode and none crosses the early/late boundary. Outside transactions do not reset the internal counts.

| File | Observation |
| --- | --- |
| [episodes.csv](findings/episodes.csv) | Each first return to balanced internal counts across the group. Unmatched base is half the sum of absolute account changes in that episode. The share divides it by gross base. |
| [permutations.csv](findings/permutations.csv) | Four conditional comparisons on late fills. Observed and simulated shares divide total unmatched base across episodes by total gross base, with no averaging of episode percentages. |
| [bilateral.csv](findings/bilateral.csv) | Outside pairs with at least two exact quantity returns, ranked by their count. The gross denominator includes any unfinished tail. Lines include all mutual fills. |
| [roles.csv](findings/roles.csv) | All-week activity of each participant in the top three pairs. The modal size is the most frequent absolute fill size, with ties broken by first appearance. The modal_peers column counts distinct counterparties at this size. |
| [reversals.csv](findings/reversals.csv) | Each two-fill reversal for the leading pair, with both input lines, taker IDs and sides. |
| [cashflows.csv](findings/cashflows.csv) | Each pooled set before and after removing exact repeats across all six input fields. Taker and maker totals each include internal quote volume. One basis point is 0.0001 times the applicable turnover. |

Each simulation randomly reassigns absolute quantities without replacement inside the named strata. Side always means taker side. Clock intervals align to midnight. Each design uses 1,999 trials with seed 1236. Movable counts rows in strata containing more than one distinct quantity. The reported range uses inclusive empirical quantiles at 2.5% and 97.5%. The lower-tail fraction adds one to both the number at or below the observation and the trial count. These are exploratory comparisons without adjustment for trying different designs. The shuffles preserve the directed trading path but can break dependence on prices, liquidity and outside fills. Fixing both parties and side within the same episode would preserve every account's quantity total by construction, so the last comparison instead fixes the clock hour.

Pooled quote cash is sales less purchases. A fee is subtracted and a rebate added. The break-even column divides pre-fee cash by combined taker and maker turnover in basis points. A negative value means a net rebate would be required. The column is blank when the change in base is nonzero.

## Scope and attribution

Other submissions, including [#1237](https://github.com/1712n/dn-institute/pull/1237), [#1238](https://github.com/1712n/dn-institute/pull/1238) and [#1241](https://github.com/1712n/dn-institute/pull/1241), also flag these IDs. This analysis derives both cases from the challenge CSV. It examines quantity offsets at successive returns to balanced counts, earlier price sets, and the order of taker roles. AI assistance was used for the analysis, code, charts and writing.
