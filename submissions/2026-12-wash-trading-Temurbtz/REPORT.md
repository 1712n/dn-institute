# Wash trading review, September 21-27, 2026

## Executive summary

Request exchange records for [two cases](findings/cases.csv) covering 2,097 executions and 276,888.5 base units (0.611% of the week). Ten accounts nearly offset their internal trades. When trading with outsiders alone, they often repeated an earlier trader's split across prices. Accounts 58 and 8240 reversed every mutual trade. Both patterns warrant review for possible wash trading. Simulated executions could also explain the close correspondence with other trades. First verify that the orders reached a live book.

| Priority review | Internal fills | Base units | First check |
| --- | ---: | ---: | --- |
| A. Ten accounts | 1,623 | 268,427.3 | Reconcile repeated price and size patterns with book updates and execution IDs. |
| B. 58 and 8240 | 474 | 8,461.2 | Compare order entry times and routing for 237 exact reversals. |

The [original file](https://github.com/1712n/dn-institute/issues/1236) contains 634,866 executions, 10,631 account IDs and 45,302,999.9 base units. There were 0 same-ID self-matches. Without order IDs, ownership or quotes, the flagged volume cannot be treated as a measure of wash trading.

## A. Ten accounts trading at recently used prices

The accounts are 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189. For each one, the absolute net change in base from internal trades was at most 0.493% of its internal turnover. Account 4476 traded 71,912.5 units with the other nine and sold a net 3.5. It sold a net 5,429.2 to [everyone else](findings/accounts.csv).

The screen groups fills by taker, side and timestamp into a batch. A batch can include several orders. Each maker's share includes all its fills. During September 21-23, [339 pairs](findings/pairs.csv) met in at least three multi-maker batches in each taker direction. In 42 pairs the partner supplied at least half the quantity every time. Those links defined the ten accounts.

The account list stayed fixed for September 24-27. [Repeating the screen](findings/selection.csv) on those days alone found the same accounts through 24 links. Requiring five meetings each way kept 34 early links and all ten accounts but just 7 accounts in the later period. The result depends partly on activity.

### Prices and quantities

In [all 2,927 member taker batches](findings/batches.csv), a different taker had traded on the same side at every one of the batch's prices less than 2.5 seconds earlier. The search excluded simultaneous trades and removed all reference fills touching the group. One earlier batch had to cover all prices. Extra prices were allowed.

A single price can persist on a quiet book. Of [1,241 batches at multiple prices](findings/coverage.csv), all matched backward and only 6 matched forward. The chart shows the later period.

![Earlier and later matches for group members and all other takers.](coverage.svg)

The strongest reason to check the source records comes from trades with outsiders. On lines 458720-458723, account 9395 bought 80.9 units across four prices. Just 2.132 seconds later, account 6435 bought 68.5 units at those prices from entirely different makers (lines 458724-458727). The fraction of volume at each price barely changed.

To quantify this, take the closest earlier price match without looking at size. Require identical price sets and measure how much of the total volume share would have to move between levels to make the two distributions identical. This is half the sum of the absolute share differences by price. In the example it was 0.092%.

Of 253 late multi-price batches where a member took only from outsiders, [250 were within 1%](findings/allocations.csv). All 250 differed in total quantity and 93 had no maker in common. Tightening the tolerance to 0.1% left 236. That close fit largely disappeared when an internal fill was present. Only 14 of 234 such batches passed the 1% test. The chart conditions on an earlier price match. Its last row is a market comparison, separate from the matched sample below.

![Frequency of repeated volume shares by maker composition, with two tolerances.](allocations.svg)

Replenishment could let a second buyer trade at the same levels. It explains the repeated proportions less readily, especially with different makers. A strategy copying public trades or an extract built by scaling earlier executions could produce this pattern. These outside trades are evidence about the source of prices and sizes. They do not count toward the internal volume flagged above.

### Controls and cases without a match

The [baseline comparison](findings/controls.csv) paired 342 of 487 multi-price batches on September 24-27 with the nearest unused outside batch on the same side with as many distinct prices. Batches had to be 5 seconds to 30 minutes apart, within a factor of 1.5 in size and a factor of two in recent activity. Prior prices matched in 342 member batches and 5 controls. The gap ranged from 98.15 to 99.12 percentage points when dropping each date in turn.

Of the [145 unpaired cases](findings/control_support.csv), 10 lacked a candidate in the time window. Size ruled out the last candidate for 61, activity for 65 and previous use for 9. Median quantity was 198.4 versus 135.25 for paired cases. Recent activity was lower, with medians of 15 and 31.0 outside batches per minute.

[Wider limits](findings/control_balance.csv) recovered 116 cases, with 116 prior hits against 1 control hit. Size balance worsened. The standardized difference in log quantity rose from 0.07207 at baseline to 0.26945 for recovered cases. The 29 still unresolved had median size 300.5 across a median 5 levels. There is no paired estimate for them.

![Difference in earlier match rates across five control strategies and five lookback windows.](comparison.svg)

The baseline gap shrank from 98.54 points at 2.5 seconds to 23.10 at half a second. The 342 earlier matches used 332 distinct references. [Separating all target times](findings/control_sensitivity.csv) by at least ten seconds prevents shared search windows. This left 300 earlier hits among 300 cases versus 5 controls. Recurring accounts and exposure to the same market still make observations dependent.

### Internal quantity offsets

Of 1,623 batches with an internal trade, 537 contained only that fill. In the other 1,086, outside quantity stayed between 5% and 50% of internal quantity. The initial screen allowed up to 100%. The 395 mixed batches in the later period ranged from 5.05% to 49.84%.

![Quantity traded outside the group against internal quantity.](sizing.svg)

On September 27, lines 634850, 634851, 634854 show three internal transfers at 9.6909 in 1.417 seconds. Base moved from 9812 to 4476, then 10189, then back to 9812. The three sizes were 150.2, 137.1, 146.2 units in order. All three batches point back to 8671's trades on lines 634847-634849. Of the [8 three-account cycles](findings/triangles.csv) found market-wide at one price within five seconds, 4 had tied timestamps throughout. The file cannot establish their order.

Count each internal buy as +1 and sale as -1. End an episode when all members' counts return to zero. The [215 episodes](findings/episodes.csv) depend on trade counts alone. The volume left unmatched is the sum of positive net changes in base at each episode end, ignoring outside trades. For instance, the counts balanced on lines 15766, 15855, 15858, but 92.3 of 237.4 units remained unmatched.

Across 102 late episodes, 2,214.1 of 97,653.6 units remained unmatched (2.27%). Reassigning quantities within the same episode and taker side gave a median of 11.03%. Of [1,999 shuffles](findings/permutations.csv), 0 left as little unmatched or less.

![Observed unmatched share against the middle 95% of four conditional shuffle distributions.](permutations.svg)

Keeping the same counterparties, side and clock hour brought the median down to 2.75%. Just 25 of 577 sizes could move. There were 10 draws at or below the observation. The lower-tail fraction was 0.0055, or 0.022 after a Bonferroni adjustment for the four designs. This assumes quantities are interchangeable within each set. Shared inventory limits, available depth or linked outside fills could violate that assumption.

## B. Accounts 58 and 8240

The multi-maker screen missed these single-maker trades. Among 108,337 pairs outside the group, 50 had opposite transfers at a tied timestamp and were set aside. Combining same-direction transfers at each timestamp, [159 pairs](findings/bilateral.csv) balanced both trade counts and quantities exactly at least twice.

[Screening only through September 24](findings/pair_screen.csv) ranked 58 and 8240 first with 120 reversals. Restarting the counts on September 25 gave another 117, against 4 for the next pair. Every mutual fill belonged to [one of two sequences](findings/reversals.csv).

- Same taker, 131 reversals. The buy always came first, as on lines 396323 and 396743 for 19.1 units.
- Different takers, 106 reversals. Account 8240 always took first, as on lines 396908 and 397002 for 19.3 units.

The next pair over the full week, 5487 and 10416, had 13 exact offsets covering only 9.36% of mutual volume. Even a large share can mislead. Accounts 544 and 3892 offset 91.32%, but 3892 always made liquidity and filled its usual 55.6 units against [541 accounts](findings/roles.csv).

### When the second trade came late

All 474 fills fell within 11.844 seconds of distinct five-minute marks. Each coincided with another execution at the exact timestamp, price and taker side involving neither account. Across the other 158 pairs that passed the offset screen, only 70 of 3,834 fills had such a match. This comparison gives a sense of scale. The other pairs traded at different times and in different market conditions.

Of 237 reversals, 203 closed at the next mark. For the [34 delayed reversals](findings/timing.csv), compare the first missed mark to the actual closing mark, once per reversal. Side refers to the eventual closing taker. Counts show marks with at least one outside print on that side or its opposite.

| Window either side | Missed, same | Close, same | Missed, opposite | Close, opposite |
| --- | ---: | ---: | ---: | ---: |
| 5 s | 0 | 23 | 18 | 23 |
| 10 s | 4 | 33 | 25 | 29 |
| 15 s | 15 | 34 | 29 | 30 |

Within five seconds, the missed marks often had opposite-side activity but no prints on the eventual closing side. At fifteen seconds, both sides were active at some missed marks. General market inactivity alone looks insufficient. The eventual side was selected retrospectively, and the coincident execution makes activity at the close partly mechanical. That timing is compatible with a scheduled test, prearrangement or a trade generator sampling real executions. It supplies no independent evidence of common ownership.

## Cash flows and follow-up

Assume a common owner within each case. Internal payments cancel, but both parties may owe fees. Both sets ended with zero net change in base. The [cash changes](findings/cashflows.csv) include outside trades and use quote units. The fees are hypothetical.

| Accounts | Before fees | 1 basis point on takers | 1 basis point on both sides |
| --- | ---: | ---: | ---: |
| Ten accounts | +81.50 | -395.82 | -666.19 |
| 58 and 8240 | -1,927.33 | -1,943.11 | -1,960.23 |

The pair's pre-fee loss comes entirely from outside trades. The ten break even at a uniform 0.109 basis points. Removing 6,696 identical repeats leaves the ten long 738.4 units, though the same 42 pairs qualify and 1,086 mixed batches remain in range. Repeats could be distinct partial fills. Actual fees, rewards and hedges elsewhere are unknown.

Reconcile these records against exchange sequence numbers first. If the fills are live, check ownership links, parent orders, self-trade prevention and volume incentives. Independent inventory management would weaken the case. Repeated targeting of linked orders would strengthen it. The screens and windows were chosen after examining this week. The date splits test persistence within the sample. Neither the controls nor the adjusted tail fractions estimate the probability of misconduct.
