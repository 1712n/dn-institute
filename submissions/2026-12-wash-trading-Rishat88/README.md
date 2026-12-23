# Wash trading investigation | One week of executions

[Challenge 1236](https://github.com/1712n/dn-institute/issues/1236) | 21-27 September 2026 | 634,866 executions | 10,631 account IDs

Start with accounts 58 and 8240. All 474 executions between them form 237 consecutive, equal-size reversals. The second priority is to establish how the file was assembled. Every timestamp involving either of those IDs or the two accounts in the second case has a striking parallel elsewhere in the tape.

These observations justify a review of ownership and order records. The tape alone cannot establish intent, control of multiple accounts or a reliable estimate of artificial volume.

![Four execution patterns and comparison distributions](results/evidence.png)

## Data and scope

Each execution contributes its base quantity once to the market total of 45,302,999.9. BUY makes the taker the buyer. SELL makes the maker the buyer. No row has the same ID in both roles. The file omits instrument, timezone, order IDs and execution IDs. I retained the 6,696 repeated rows beyond the first identical record because separate fills can have identical fields. [Group statistics](results/groups.csv) include net changes with and without repeats.

### 1. Direct reversals | 58 and 8240

Ordering mutual trades by time and pairing rows 1-2, 3-4 and so on yields [237 reversals](results/returns.csv) with no skipped rows. Each reverses buyer and seller for exactly the same quantity. The median holding interval is 300.04 seconds. Of 474 trades, 468 occurred within ten seconds of a five-minute boundary. The 8,461.2 units traded represent 0.0187% of weekly market volume. Source lines 396323 and 396743 show 19.1 units changing hands at 9.2404 and returning at 9.2900.

Scheduled execution could explain regular timing. The exact reversals against the same counterparty make this the strongest wash-trading candidate. The price difference also shows that both accounts bore some price risk.

### 2. Opposite orders through third parties | 3044 and 10228

The accounts never trade directly. I aggregated by taker, side and millisecond as an approximation of an aggressive order. Across the market I searched ordered pairs of different takers trading opposite sides within five seconds, each for at least 100 units and within 1% of the larger quantity.

[All 60 matches](results/opposite_events.csv) put 3044 first and use distinct events on both sides. The next highest pair count was nine. Across seven days the median lag was 2.5225 seconds, the largest size difference 0.477%, and combined volume 52,248.6 units. For example, the sale of 422.4 units starting at line 25400 was followed by a purchase of 421.0 at line 25419, 2.300 seconds later.

Shuffling 10228's sizes within day and side while fixing the event times produced a mean of 5.24 matches and a maximum of 12 over 1,000 trials. This measures size alignment conditional on timing. A hedging or execution arrangement remains plausible. Treat this as evidence of coordination, with substantially less certainty about manipulation.

Data provenance check. For each execution I searched for a second trade in the same millisecond at the same price and taker side with four distinct IDs. Across the market 2.49% of rows qualify. I then counted an account timestamp as covered if any of its fills qualified. Among accounts with at least 15 timestamps only 58, 8240, 3044 and 10228 had complete coverage. This could reflect preparation of the challenge data, timestamp batching or a reporting convention. Verify the raw feed before attributing these patterns to actual traders.

### 3. Circular flows | Group B

The ten IDs are 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812 and 10189. All 45 possible pairs traded. The 1,623 internal trades total 268,427.3 units, or 51.36% of volume involving any member. The group's weekly net change including external trades moves from zero to +738.4 after removing repeats. The exact zero is weak evidence.

Within this group I searched for simple directed seller-to-buyer cycles of length 3-10 spanning at most 300 seconds with a maximum-to-minimum size ratio of 1.10 or less. When cycles compete for a row the algorithm prefers longer cycles and then a smaller source-line span. The [73 disjoint cycles](results/circuits.csv) comprise 59 triangles, 11 four-account cycles and three five-account cycles. They cover 37,802.9 units already included in the group total.

Only 45 follow the direction of transfer in time. The remaining 28 describe closed paths around a graph without demonstrating a sequential transfer. Lines 85255, 85448, 85450 and 85460 trace 6524 -> 1515 -> 6435 -> 7375 -> 6524 over 93.048 seconds. Independently reversing each trade direction with probability 0.5 in 100 trials produced means of 15.37, 1.62 and 0.27 cycles for lengths three, four and five. This comparison breaks individual trading preferences and inventory constraints. Shared market-making strategies could also generate circular flows.

### 4. Simultaneous execution | Groups C and D

The [account lists](results/groups.csv) cover 12 IDs in C and eight in D. Group C traded 3.58% of its volume internally and D only 0.26%. In C, lines 109560 and 109563 show 1126 and 8665 buying 12 units from each other in the same millisecond at two prices.

For a [timing comparison](results/timing.csv), I retained one slot per taker, side and millisecond. Within each minute and side I randomly reassigned the observed number of group labels to existing slots without replacement. This preserves batching and the group's local activity. In 100 trials the maximum numbers of slots sharing a millisecond with another group slot were 1,985 for C and 1,916 for D. Observed counts were 5,704 and 4,931. The slot metric allows the same ID on opposite sides. The separate simultaneous column in groups.csv collapses sides and requires distinct IDs.

The timing suggests common infrastructure or signals. Shared scheduling, copy trading and inadvertent matches among market makers warrant consideration before escalating these IDs for manipulation.

## Interpretation and follow-up

The fixed groups reflect exploratory screening of this week for concentrated bilateral volume, graph connectivity and overlapping taker timestamps. The code reproduces the evidence for the selected groups and the market-wide timing and opposite-order screens. The controls are descriptive, with no adjustment for searching many accounts and thresholds. The cases use different units of analysis and their volumes should not be added together.

Request exchange sequence numbers, order histories, ownership links, self-match prevention settings, fee schedules and an independent week. Prioritize checking the provenance of parallel prints and whether the same operator controlled both sides of the direct reversals.

## Reproduce

Download the original CSV from the [issue's dataset link](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view) and keep it outside this directory. Run these commands from this directory with Python 3.12.

```sh
python -m pip install -r requirements.txt
python analyze.py ../trades.csv
```

The script verifies the input SHA-256 and writes five CSV files and one chart to results/. Line numbers are one-based including the header. Opposite-event line numbers identify the first fill of each aggregate. Positive signed quantities denote buys. Circuit rows list source lines and sellers in traversal order. The raw executions are excluded.

