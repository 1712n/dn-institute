# Which trades would change the picture?

Market surveillance note | 21-27 September 2026 | [Challenge 1236](https://github.com/1712n/dn-institute/issues/1236)

## Decision

Escalate accounts 58 and 8240 for possible prearranged trading. Their 474 direct fills form 237 consecutive, equal-size reversals. Check the provenance of the records before attributing intent. A separate pair, 3044 and 10228, never trade with each other, yet their synchronized trades against third parties account for every one-minute price extreme that changes when all four accounts are removed. A third lead is a group of ten accounts with unusually concentrated passive liquidity and synchronized external flows.

| Review queue | Executions | Gross quote value | What the evidence supports |
| --- | ---: | ---: | --- |
| 58 and 8240, direct | 474 | 78,900.30 | Strong mechanical reversal pattern. Highest priority for checking ownership and order origin. |
| 3044 and 10228, matched taker events | 668 | 468,640.03 | Strong evidence of a shared timing and sizing rule. Hedging and test-data construction remain credible. |
| Ten accounts, internal only | 1,623 | 2,539,978.39 | Strong evidence of interaction within a group. Investigate common execution infrastructure and self-match controls. |

These are review populations. No amount in the table is a loss estimate or a confirmed amount of wash trading. The units are those of the file. The venue, currency and time zone are unspecified. [Market totals](findings/ledger.csv) · [Event evidence](findings/mirror_events.csv) · [Daily totals](findings/daily.csv)

## First check the feed

The [provided CSV](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view) contains 634,866 executions, 10,631 accounts and 109,283 unordered trading pairs of accounts. The quote turnover is 429,234,828.54, counting each row once. There are zero same-ID executions. The first and last timestamps are 00:00:02.652 on September 21 and 23:59:10.774 on September 27. All times use the supplied clock. The code checks ordering, missing fields, positive amounts, side labels and price and quantity precision. Equal timestamps cannot establish execution order. [Checks](analysis.py) · [Summary](findings/summary.csv)

One way to find an unusual account is to ask whether its activity ever appears on its own. For each execution, look for a second row at the exact same millisecond, price and taker side with both a different maker and a different taker. Call that row an anchor. Common multi-fill orders can have many prices and many counterparties, so count one observation per account, role, timestamp and taker side. A group scores a hit if any of its rows has an anchor. This is a grouping convention, since the file contains no order IDs.

Calculate the hit rate separately as maker and taker. Screen accounts with at least 20 observations in each role and a lower rate of at least 90%. The first three days alone select four accounts out of 176. During those three days, 58 and 8240 have yet to trade directly with each other. In the following four days the same four accounts score 100% in each role. Across the week the next-highest lower rate is 8.65% among 245 eligible accounts. Minimum counts of 10 and 40 produce the same four names. The split is a retrospective stability check. The thresholds were explored on the supplied week. [First three days](findings/role_first_3d.csv) · [Next four days](findings/role_last_4d.csv) · [Thresholds](findings/screen_stability.csv)

![Full-week overlap by account and daily counts of the two kinds of episodes](figures/screen.png)

Remove all four IDs from the set of possible anchors. Every one of their 951 taker groups and 873 maker groups still has an outside price match. This holds at group level. Of 1,931 individual rows touching the four, 477 have no outside match at their particular price. All 1,345 timestamps survive removing the four accounts. That combination warrants checking timestamp assignment, record augmentation, allocation rules and any synthetic examples in this dataset before drawing conclusions about traders. The direction of copying, if any, is unknowable here. [Outside matches](findings/outside_witnesses.csv) · [Source lines and witness lines](findings/anchored_rows.csv)

## 58 and 8240 | Direct reversals

The pair traded only on September 24 and 25. Sort their mutual fills by time and take consecutive non-overlapping pairs starting at the first fill. All 237 pairs reverse the direction of the base transfer with exactly the same quantity, at different prices. The median time to reversal is 300.040 seconds. Shift the pairing by one trade and just 3 of 236 comparisons reverse exactly. The first example is at CSV lines 396323 and 396743. Account 58 sold 19.1 units at 9.2404 and bought back 19.1 at 9.2900. [All 474 fills](findings/direct_rows.csv)

Account 58's cumulative base change against 8240 returns to zero after each pair. Its gross cash flow against 8240 ends at +2.67417 quote units before fees, with the opposite cash flow for 8240. Both accounts also trade externally. In 33 episodes at least one of them trades with an outsider strictly between the two legs. The pair ledger cannot establish either account's full inventory or profitability. [Summary](findings/summary.csv)

A scheduled inventory transfer, affiliated desks rebalancing risk or a simulated trading exercise could generate regular timing. The exact two-fill resets across changing sizes make independent order flow less persuasive. As a counterexample to ranking by volume or frequency, accounts 6994 and 10416 have 13,406 direct executions, yet the magnitude of their bilateral net base change is 77.84% of gross base. [Ledger](findings/ledger.csv)

## 3044 and 10228 | The hidden cost of matching through others

For all six pairs of the four selected accounts, aggregate each taker's same-time, same-side fills across makers into a packet. Keep time matches within five seconds only if each packet has exactly one candidate from the other account in that window. Require opposite directions and an absolute quantity gap of at most 0.5% of the larger leg. This avoids reusing fills or choosing a convenient size out of several nearby orders. [All six comparisons](findings/six_pairs.csv)

For 3044 and 10228, 57 of 58 isolated opportunities pass. Account 3044 leads every time, buying first in 27 cases and selling first in 30. Account 10228 follows after 1.348 to 3.606 seconds, with a median of 2.497 seconds. The median size gap is 0.299%. Only one match is exact. A shared maker appears in 24 episodes. Neither account directly trades against the other. The first three days contain 44 episodes and the remaining four contain 13. [Time and fill references](findings/mirror_events.csv) · [Daily counts](findings/daily.csv)

If one owner controlled both accounts, the two legs would mostly cancel in base units. For each episode, multiply the smaller size by the buy VWAP less the sell VWAP. This measures the cost of the overlapping quantity alone. In 44 of 57 cases buying was more expensive. Total cost was 160.12 quote units before fees, with a median price difference of 3.74 basis points relative to the sell VWAP. A rapid hedge after a genuine fill could also incur this cost. The unpaired quantity, rebates and possible positions elsewhere prevent a strategy P&L inference.

![Direction, timing and size gaps, alongside a minute whose range is sensitive to those fills](figures/mirror.png)

One episode deserves a replay. On September 23 at 06:44:12.998, 3044 sold 552.3 units across 12 fills. At 06:44:16.054, 10228 bought 554.6 across ten fills. Removing those accounts' activity narrows that minute's price range from 10.342-10.513 to 10.392-10.427. Look at CSV lines 308299-308310 and 308316-308325. An examiner looking only for direct matches would miss this case.

Rebuilding the bars without the four accounts changes volume in 1,147 of 9,646 populated minutes and changes the high or low in 12. Removing just the 668 fills in the 57 matched episodes gives identical minute highs and lows to removing all 1,931 rows. At the one-second scale 60 ranges change under the four-account removal. This is a mechanical sensitivity calculation. Actual prices without those orders would also depend on how the rest of the market responded. [Minute audit](findings/affected_minutes.csv) · [Other time scales](findings/bar_impact.csv)

### Can ordinary size preferences explain either sequence?

Keep times and signs fixed and permute sizes within exchange day and direction. For direct trades the sign is from account 58's perspective. For the other pair shuffle each taker's packet sizes separately. A stricter variant permutes sizes only among the 114 selected legs, preserving their size distribution and directions. Each run uses 9,999 seeded shuffles. [Distribution](findings/shuffle_distribution.csv) · [Summary](findings/shuffle_summary.csv)

| Test | Observed | Shuffle mean | Shuffle maximum |
| --- | ---: | ---: | ---: |
| Exact direct reversals | 237 | 8.28 | 20 |
| Opposite packets within tolerance | 57 | 2.10 | 9 |
| Same test, selected legs only | 57 | 11.68 | 24 |

Size alignment is unusually strong even conditional on the observed clock. A shared execution algorithm or inventory target can violate the exchangeability assumption. The draws do not estimate a probability of misconduct. Tightening the quantity limit to 0.25% leaves 23 matches. Widening the time window to ten seconds retains 57, and at 30 seconds the isolation rule leaves 55. [Sensitivity grid](findings/timing_sensitivity.csv)

## The ten-account group | Test what happens outside the group

Start separately from passive liquidity. Link accounts if each provides at least 2% of the other's maker-side quote turnover as taker. Iteratively remove accounts with fewer than five surviving neighbours. This deliberately looks for dense groups and misses sparse chains. The first three days identify 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812 and 10189. The same ten survive in the last four days, with 44 of 45 possible links. At 5% the later set shrinks to nine. [Edges](findings/core_edges.csv) · [Thresholds](findings/core_stability.csv)

Internal executions account for 93.95% of the group's maker turnover and 53.21% of its taker turnover. In 1,086 of the 1,623 internal fills the same taker also traded with another maker at that timestamp and side. Genuine sweeps can therefore be part of the picture. Internal trades cancel by construction when pooled. For an independent check, discard them and study only the 6,317 trades with outsiders. [Internal fills](findings/core_rows.csv) · [Outside fills](findings/external_rows.csv)

For each five-minute bin calculate signed external base flow per member. Sum the absolute values over members and bins, then repeat after pooling members within each bin. Pooling reduces 232,243.2 base units of absolute changes to 142,149.6, an offset of 38.79%. To test whether the flows line up unusually closely, independently rotate each account's bins inside each clock hour, preserving each account's hourly total, pauses and cyclic ordering. In 999 randomizations the median offset was 28.93% and the 99th percentile was 31.86%. None reached the observed offset. The direction is consistent at one and fifteen minutes. Common responses to news or a shared liquidity strategy could synchronize these flows. [Five-minute flows](findings/external_flow_5m.csv) · [Shift controls](findings/external_offsets.csv)

![Individual external changes and observed versus time-shifted offsets](figures/offsets.png)

External flow sums to precisely zero over the week while individual external changes range from -6,071.1 to +5,911.6 base units. That endpoint is fragile. There are 6,696 rows identical to an earlier row across all six input columns. Without execution IDs these could be separate fills. Retaining only the first copy changes the group's external balance to +738.4. The five-minute offset stays at 38.78%, the same ten accounts survive at 2%, and the two earlier episode counts are unchanged. Give the timing result more weight than the zero endpoint. [Member balances](findings/core_accounts.csv) · [Deduplicated totals](sensitivity/summary.csv) · [Deduplicated offsets](sensitivity/external_offsets.csv)

## What would change the assessment?

1. Reconcile the four accounts' rows with execution IDs, source timestamps, sequence numbers and any challenge-data transformation log. If these are generated or allocated records, classify them separately before opening conduct cases.
2. For 58 and 8240, request beneficial ownership, parent orders, order entry times, cancellations and self-trade prevention settings. Unrelated owners with independently placed resting orders would weaken the wash hypothesis.
3. For 3044 and 10228, replay the 06:44 episode against book depth and hedge instructions. Test whether the second order responded to a documented inventory limit. Verify the matched executions against settlement records.
4. For the ten accounts, obtain the desk and subaccount map, liquidity-provider mandates, fee schedules and consolidated inventory across venues. The evidence supports a review of shared risk management. Establishing artificial volume requires evidence of common control and purpose.

The underlying records, scripts and field definitions are linked in the [reproduction guide](README.md).
