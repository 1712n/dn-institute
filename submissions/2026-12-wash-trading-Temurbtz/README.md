# Wash trading investigation, issue [#1236](https://github.com/1712n/dn-institute/issues/1236)

[Report](REPORT.md) | [Findings](findings/) | [Original CSV](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view?usp=drive_link)

## Run

The analysis uses only the Python standard library. The included results were produced with Python 3.12.3. Download the CSV and run these commands from this directory, replacing the input path.

```sh
python3 -B -m unittest -v
python3 -B analysis.py /path/to/xms-challenge-data.csv
```

The default run replaces the 12 CSVs in `findings/` and the three charts. For a comparison run, use an empty directory.

```sh
python3 -B analysis.py /path/to/xms-challenge-data.csv --out /tmp/wash-check
diff -r findings /tmp/wash-check/findings
cmp coverage.svg /tmp/wash-check/coverage.svg
cmp sizing.svg /tmp/wash-check/sizing.svg
cmp permutations.svg /tmp/wash-check/permutations.svg
```

[tape.py](tape.py) checks the original file's SHA-256 before reading it. Re-saving the CSV can change the checksum and break the line references.

```text
4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414
```

## Checking a trade

The header counts as line 1. For example, look up 634851 in [batches.csv](findings/batches.csv). The batch includes lines 634851-634853 from the input. Only 634851 involves two members of the group. The other two trades add up to 8.9 base units. The prior reference is on lines 634847-634849, 1,451 milliseconds earlier.

Lists within a field use spaces. Times follow the exchange clock, with no time zone specified. Prices are stored in ten-thousandths and quantities in tenths. A buy increases the taker's base balance and decreases the maker's. A sell reverses the signs.

## Price comparisons

[analysis.py](analysis.py) groups fills by exact timestamp, taker and side, even when the rows are interleaved. Only September 21-23 determines membership. The late period covers September 24-27.

| File | Contents |
| --- | --- |
| [pairs.csv](findings/pairs.csv) | Early batches with multiple makers. Counts show how often each partner took from the other. Selection requires three meetings each way and a minimum partner share of 50%. |
| [accounts.csv](findings/accounts.csv) | Weekly gross and net quantities. Both participants report each internal fill, so halve the sum of internal gross to get traded volume. |
| [batches.csv](findings/batches.csv) | Every batch with a member as taker. The outside-to-internal ratio applies only when both quantities are positive. |
| [coverage.csv](findings/coverage.csv) | Cumulative price matches by period and number of distinct prices. Time limits exclude both endpoints. Searches can cross midnight. |
| [controls.csv](findings/controls.csv) | One row per late multi-price case. The first input line identifies each batch. A blank control line means no control qualified. A blank lag means no price match. |
| [triangles.csv](findings/triangles.csv) | Three-account cycles at one price within five seconds inclusive. Combinations can share fills. |

A price match requires one batch by a different taker on the same side. It can include extra prices. Rows involving the ten accounts cannot serve as references.

Control selection ignores the price match outcome. For each case in time order, choose the nearest unused late batch involving no group members. Break ties by first line. Match the taker side and number of distinct prices exactly. Keep batches 5 seconds to 30 minutes apart with quantities within a factor of 1.5 and recent activity within a factor of two.

Activity counts outside taker batches in the minute ending 2.5 seconds before the trade. Zero matches only zero. The five-second gap keeps a case and its control from sharing a search window. Different cases can still share an earlier trade.

## Volume and cash flows

[flow.py](flow.py) counts internal buys and sales separately for each account. It checks that internal timestamps are distinct, that every fill falls in a complete episode and that no episode crosses the September 24 cutoff.

| File | Contents |
| --- | --- |
| [episodes.csv](findings/episodes.csv) | Each return to balanced trade counts. Unmatched volume equals half the sum of absolute changes in member balances. |
| [permutations.csv](findings/permutations.csv) | Total unmatched volume divided by total internal volume over the late period. Larger episodes contribute in proportion to volume. |
| [bilateral.csv](findings/bilateral.csv) | Outside pairs with at least two exact offsets. Gross volume includes any unfinished sequence at week end. |
| [roles.csv](findings/roles.csv) | Weekly activity for the top three pairs. The most frequent size wins ties by first appearance. `modal_peers` counts counterparties at that size. |
| [reversals.csv](findings/reversals.csv) | The two source lines, taker IDs and sides of each reversal between 58 and 8240. |
| [cashflows.csv](findings/cashflows.csv) | Sales less purchases in quote units, with fees subtracted and rebates added. The distinct sample keeps one copy of each unique combination of the six input fields. |

Each permutation test uses 1,999 shuffles with seed 1236. Quantities move without replacement among trades sharing the listed attributes. Side means taker side. Clock intervals start at midnight. Only sets with multiple distinct quantities count towards `movable`. The chart shows inclusive 2.5th and 97.5th percentiles. The lower-tail fraction is the number of draws at or below the observed share plus one, divided by 2,000.

Holding the two accounts and side fixed within an episode would leave every account's total unchanged. The last test uses clock hours instead. Shuffling can break relationships between size, price and available liquidity. The windows and tests were chosen after examining the week. The date split checks persistence within that week, and the reported fractions have no adjustment for testing several designs.

One basis point equals 0.0001 times turnover. An internal trade counts once on each side for fees. The break-even rate divides pre-fee cash by total maker and taker turnover and converts to basis points. A negative rate requires a rebate. The field stays blank if the base position changed.

## Related submissions

[#1237](https://github.com/1712n/dn-institute/pull/1237), [#1238](https://github.com/1712n/dn-institute/pull/1238) and [#1241](https://github.com/1712n/dn-institute/pull/1241) also flag these accounts. The scripts here select both cases from the original CSV. The comparisons focus on earlier trades at the same prices, quantities left unmatched when trade counts balance, and which account takes liquidity first.
