# Wash trading investigation, issue [#1236](https://github.com/1712n/dn-institute/issues/1236)

[Report](REPORT.md) | [Case register](findings/cases.csv) | [Original CSV](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view?usp=drive_link)

## Verify the submission

Use Python 3.12.3 and the standard library. Download the original CSV without re-saving it. From this directory, replace the path below with the location of the download.

```sh
python3 -B -m unittest -v
python3 -B analysis.py /path/to/xms-challenge-data.csv --check
```

[tape.py](tape.py) first checks the unmodified file against this SHA-256.

```text
4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414
```

The check reruns the analysis in a temporary directory. It reconciles source lines and totals, parses the tables and charts, checks local report links, then compares all 20 CSVs, five SVGs and the report byte for byte. A wrong input, missing or changed result, unexpected findings CSV or extra chart fails the check. It leaves the submission untouched. This verifies reproducibility on the specified input and interpreter. It cannot certify how the file was constructed.

For a separate build, run the following commands.

```sh
python3 -B analysis.py /path/to/xms-challenge-data.csv --out /tmp/wash-review
python3 -B analysis.py /path/to/xms-challenge-data.csv --check --out /tmp/wash-review
```

Running without either flag regenerates the results here, including REPORT.md. Edit the [report template](report.md.in) for prose or [report.py](report.py) for calculated fields. [validate.py](validate.py) defines the output inventory. The case dispositions and examples apply to this extract. The scripts stop if the selected accounts or key examples no longer agree with the text.

## Reading the evidence

The header is line 1. Lists in a field use spaces. The exchange clock has no stated time zone. Each market fill counts once. A buy adds base to the taker and subtracts it from the maker. Prices and quantities are represented in integer ten-thousandths and tenths, respectively. Quote turnover is price times base. No currency is assumed.

[cases.csv](findings/cases.csv) separates the two review priorities from two comparisons. Its volumes cover all mutual fills within each set. Only A and B enter the combined review volume. Each case includes a competing explanation, the next record to check and a pointer into the findings.

[analysis.py](analysis.py) groups exact timestamp, taker and taker side, even if rows are interleaved. Early means September 21-23 and late means September 24-27. The early screen fixes the accounts before calculating the late comparisons. The windows and thresholds were explored within this same week.

| File | Unit of observation |
| --- | --- |
| [pairs.csv](findings/pairs.csv) | Early pair with at least three multi-maker batches in each direction. Select if the partner supplied at least half each time. |
| [selection.csv](findings/selection.csv) | Sensitivity to minimum meetings, partner share, exact repeats removed from early data and a separate late screen. Shares are tested before rounding. |
| [accounts.csv](findings/accounts.csv) | Member exposure for the week. Each internal fill appears for both accounts. Halve summed internal gross for market volume. |
| [batches.csv](findings/batches.csv) | Group taker batch and nearest earlier qualifying outside rows. Blank lags indicate no match. Line 634851 belongs to a batch with two additional outside fills on lines 634852-634853. |
| [coverage.csv](findings/coverage.csv) | Batch counts by period, population and price count. Lag windows are strict and cumulative and may cross midnight. |
| [allocations.csv](findings/allocations.csv) | Multi-price batch with an earlier match under 2.5 seconds. The market comparison excludes targets touching the ten. The first line identifies the target. |
| [triangles.csv](findings/triangles.csv) | Same-price, three-account directed cycles within five seconds inclusive. Combinations can reuse rows. |

## Matching and dependence

An outside reference has a different taker, the same side and every target price in one batch after removing rows touching the group. Among equally near references the backward search takes the last qualifying batch in input order. Quantities do not influence that choice. For the allocation test, aggregate quantity at each price, normalize each batch separately, and take half the sum of absolute differences across the union of prices. Both thresholds also require identical price sets. All cutoff decisions use integer cross products.

[controls.py](controls.py) selects controls without looking at price matches. It visits late multi-price cases in time order. Candidate controls exclude all ten accounts, match side and number of distinct prices exactly and cannot be reused within a design. Break ties by time distance and then first source line.

| Design | Separation | Maximum size ratio | Maximum activity ratio | Preference |
| --- | --- | ---: | ---: | --- |
| Nearest | 5 s to 30 min | 1.5 | 2 | Closest time |
| Similarity | 5 s to 30 min | 1.5 | 2 | Smallest sum of squared relative differences in size and activity, each divided by the larger value before squaring |
| Local | 5 s to 5 min | 1.5 | 2 | Closest time |
| Wider | 5 s to 60 min | 2 | 3 | Closest time |
| Separate | 10 s to 30 min | 1.5 | 2 | Closest time with every selected case and control at least 10 s from all others |

Activity counts nonmember taker batches in the minute ending 2.5 seconds before each target. Zero matches only zero. The separate design ends that minute five seconds before the target. Use that design for disjoint five-second windows. In the other designs a five-second lookback can overlap the activity measurement.

- [controls.csv](findings/controls.csv) records baseline pairs and blanks for unmatched cases. [control_support.csv](findings/control_support.csv) gives successive candidate counts and the first failed condition. Other designs list their control line on the same row.
- [control_balance.csv](findings/control_balance.csv) profiles matched and unmatched batches. Standardized differences divide the difference in means by the square root of the average sample variance, using log quantity and log of one plus activity. Recovered cases lacked a baseline control but qualified under wider limits. Unresolved cases lacked both.
- [control_sensitivity.csv](findings/control_sensitivity.csv) shows earlier and later hits, the gap in percentage points and distinct earlier sources. For each date omission drop the whole pair if either target falls on that date. These ranges measure sensitivity with the assignments held fixed. They are not confidence intervals.

## Flows and timing

[flow.py](flow.py) uses distinct internal timestamps. It checks for an unfinished episode or one spanning the date split. Outside trades never reset the internal counts.

| File | Calculation |
| --- | --- |
| [episodes.csv](findings/episodes.csv) | Stop at the first return to balanced internal counts. Unmatched volume is half the sum of absolute changes in internal base. |
| [permutations.csv](findings/permutations.csv) | Sum unmatched base across late episodes and divide by gross internal volume. Larger episodes contribute in proportion to volume. |
| [pair_screen.csv](findings/pair_screen.csv) | Repeat the entire bilateral ranking in each interval. Counts restart on September 25 so an earlier sequence cannot finish in the later sample. |
| [bilateral.csv](findings/bilateral.csv) | Outside pairs with at least two exact offsets. Gross volume includes unfinished sequences. Opposing transfers at tied times exclude a pair for that interval. The coincident count covers mutual fills with another execution at the same time, price and taker side sharing neither account. Each mutual fill counts at most once. |
| [roles.csv](findings/roles.csv) | Weekly activity for the top three pairs. The first observed size wins ties for the most common size. |
| [reversals.csv](findings/reversals.csv) | Both lines, takers, sides and size of each reversal for the leading pair. |
| [timing.csv](findings/timing.csv) | [timing.py](timing.py) rounds each leg to the nearest five-minute mark, ties forward. Error is actual time minus mark. The references are the first outside lines at the same time, price and side. Distances to outside activity are absolute milliseconds. Missing skipped fields mean the next mark closed the reversal. |
| [cashflows.csv](findings/cashflows.csv) | Sales less purchases, subtracting fees and adding rebates. Distinct keeps one copy per unique combination of the six input fields. |

Each design makes 1,999 draws with seed 1236. Randomly reassign quantities without replacement within each combination of the listed attributes. Side means taker side. Clock intervals align to midnight. Only sets with distinct sizes contribute movable rows. The chart uses inclusive 2.5th and 97.5th percentiles. Add one to the count at or below the observation and divide by 2,000. Multiply by four and cap at one for the Bonferroni comparison. This covers the four specified quantity tests only. It does not correct the exploratory search across accounts, windows or metrics.

Holding both parties and side fixed within an episode preserves account totals by construction. The most restrictive test uses clock hours instead. Shuffling can break relationships between size, price and available liquidity.

One basis point is 0.0001 times turnover. Each internal fill counts once on each side for fees. Break-even fees divide pre-fee cash by combined maker and taker turnover in basis points. Negative rates require a rebate. The field stays blank for nonzero net base.

## Related submissions

[#1237](https://github.com/1712n/dn-institute/pull/1237), [#1238](https://github.com/1712n/dn-institute/pull/1238) and [#1241](https://github.com/1712n/dn-institute/pull/1241) also flag these IDs. The scripts here derive both cases from the original CSV. The investigation examines repeated volume shares at each price, quantity offsets within balanced sequences and outside trading at missed reversal times.
